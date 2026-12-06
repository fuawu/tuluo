# 0012 分库分表实验：1000 万条合成事件上的单机 vs ShardingSphere

- 日期：2026-12-06
- 状态：已采纳
- 相关：ADR 0002（分片预留规则）、ADR 0011（来源与调度）

## 背景

到 2026-12-06，业务库只有约 2.3k 个事件、3.2k 篇文章。这个量级放在一张 MySQL 表里绰绰有余，**现在不需要分片**。ADR 0002 已经写明：第 9–10 周的实验必须用约 1000 万条合成数据，否则测出来的只是小表噪声。

实验要回答三个问题：

1. 哪些查询变快了、哪些变慢了，为什么？
2. 分片键应该怎么选，换一个会怎样？
3. 跨分片 JOIN 怎么绕过去（冗余字段 / 应用层拼装 / 广播表）？

实验不是为了证明“分片更先进”。它要量的是分片的**代价**：单条查询多出来的解析、路由、网络和归并时间，以及换来的写入与容量扩展空间。

## 环境与数据

### 运行环境

| 组件 | 版本 / 位置 |
|---|---|
| 宿主机 | Windows，Docker Desktop（Linux 容器） |
| MySQL | 8.4.13，三个容器 db-node1 / db-node2-local / db-node3-local，端口 3306 / 3307 / 3308 |
| ShardingSphere Proxy | 5.5.3，逻辑库 tuluo_shard；首次实测用 3309，仓库默认改为 3311，避免和其他项目冲突 |
| Java | Temurin 17.0.21.1，D:/ss/tools/jdk-17.0.21.1+2 |
| 单机基线 | tuluo_single，db-node1:3306 |
| 分片物理库 | tuluo_shard0 / tuluo_shard1 / tuluo_shard2，分别在 3306 / 3307 / 3308 |
| 装载与基准脚本 | scripts/sharding/experiment.py |
| Proxy 配置 | scripts/sharding/global.yaml、scripts/sharding/database-tuluo.yaml（密码用 CHANGE_ME 占位） |

三个 MySQL 容器和 Proxy 都跑在同一台宿主机上，通过 Docker 网桥通信。因此下面的“分片开销”**不含真实跨机房网络延迟**，只包含 Proxy 的 SQL 解析、路由、结果归并和本机多一次连接的成本。

### 合成数据

物理表在 scripts/sharding/schema.sql：

- events：id、title、summary、category_id、first_seen_at、salience、milestone_state、source_id、created_at；索引覆盖时间线、salience、state、source、category。
- event_topics：id、event_id、topic_id、first_seen_at；event_id + topic_id 唯一，另有 topic 时间索引和 event 索引。
- 没有数据库外键，主键都是 64 位整数，和 ADR 0002 的规则一致。

每份拷贝写入 10,000,000 条 events 和 20,000,000 条 event_topics：

- 每个事件固定 2 个 topic；topic_id 在 1–55 之间循环。
- first_seen_at 从 2025-01-01 起每 3 秒递增，覆盖约 347 天；created_at 比 first_seen_at 晚 60 秒。
- 装载按时间递增顺序写入，避免把随机 B-tree 插入的成本误算成分片开销；第一次随机时间装载在 110 万条后明显降速，因此重装。
- milestone_state：约 1% confirmed、约 3% candidate、其余 none。
- **source_id 故意做成偏斜**：75% 来自 source 1，10% 来自 source 2，其余三个源各 5%。这不是为了模拟真实来源，而是为了回答“按 source_id 分片会怎样”。
- 事件 ID 从 7,000,000,000,000,000 开始递增；写入基准用 8,000,000,000,000,000 段，避免和装载数据冲突。

## 分片规则

Proxy 的逻辑库是 tuluo_shard，规则在 database-tuluo.yaml：

- events 按 id 哈希：INLINE ds_${id % 3}，三张物理表分别在三个节点。
- event_topics 按 event_id 哈希：INLINE ds_${event_id % 3}，保证同一事件的 event 和 topics 落在同一分片。
- bindingTables 声明 events,event_topics 绑定，减少关联查询时的广播。
- event_topics.event_id 和 events.id 的哈希结果必须一致；这是实验里最关键的约束。

这样切的结果是：按 event_id 点查只命中一个分片；按 topic_id 查、按时间线查、按 state 聚合都要访问三个分片并在 Proxy 归并。

## 方法

脚本有三个子命令：

- init：建库、建表、授权。
- load：生成并写入单机与三个分片；每批 5,000 个事件，单机先写，再按 id % 3 分发到三个分片。
- bench：用同一组 SQL 分别打单机库和 Proxy 逻辑库，输出 JSON。

基准统一用 pymysql，autocommit 打开，计时包含 execute 和 fetchall；每个查询先预热，再重复采样，报告 p50 和 p95。单机库和 Proxy 跑在同一台机器、同一批 MySQL 实例上，避免把硬件差异误算成架构差异。

覆盖的查询：

| 名称 | SQL 形状 | 想验证什么 |
|---|---|---|
| point_lookup | WHERE id = ? | 带分片键的点查，Proxy 只路由一个分片 |
| timeline_first_page | ORDER BY first_seen_at DESC, id DESC LIMIT 20 | 时间线首页，必须扫三个分片再归并 |
| timeline_cursor_page | WHERE first_seen_at < ? ... LIMIT 20 | 游标分页是否仍能只取少量行 |
| topic_join | event_topics JOIN events WHERE topic_id = ? LIMIT 20 | 跨分片 JOIN 的真实代价 |
| topic_two_step | 先查 event_id，再用 IN 查 events | 应用层拼装替代 JOIN |
| group_by_state | GROUP BY milestone_state | 全量聚合在分片下是否更慢 |
| deep_offset | LIMIT 20 OFFSET 100000 | 反例：深 OFFSET 在分片下会放大多少 |
| batch_write_200 | 一次写 200 条 events，再删除 | 写入路径的额外开销 |

deep_offset 是故意保留的反例，不是推荐写法；ADR 0002 的规则是列表一律游标分页。

## 结果

### 装载

- 每份拷贝 10,000,000 条 events + 20,000,000 条 event_topics；单机先写，再按 id % 3 写三个分片，每批 5,000 个事件。
- 完整装载耗时 1,390.7 秒，约 7,191 events/s；结束时单机、Proxy 都是 10,000,000 条事件。
- 第一次装载到 4,055,000 条时 Docker Desktop 被 electron 请求退出，单机与 shard0 的最后一个批次不一致；用 `--fresh` 从头重装，下面的数字全部来自重装后的完整数据。

| 拷贝 | events | event_topics |
|---|---:|---:|
| tuluo_single | 10,000,000 | 20,000,000 |
| tuluo_shard0 | 3,333,333 | 6,666,666 |
| tuluo_shard1 | 3,333,334 | 6,666,668 |
| tuluo_shard2 | 3,333,333 | 6,666,666 |
| tuluo_shard（Proxy） | 10,000,000 | 20,000,000 |

三片 events 的最大差是 1 条，event_topics 的最大差是 2 条；按 id 哈希没有出现热点。

### 查询

同一组 SQL 先打单机 `tuluo_single`，再打 Proxy 逻辑库 `tuluo_shard`；单位毫秒。

| 查询 | 单机 p50 / p95 | 分片 p50 / p95 | 分片/单机 p50 | 观察 |
|---|---:|---:|---:|---|
| point_lookup | 1.089 / 1.281 | 4.695 / 6.148 | 4.31× 慢 | 仍只命中一个分片，多出来的是解析、路由和网络 |
| timeline_first_page | 0.837 / 1.032 | 4.329 / 5.205 | 5.17× 慢 | 三个分片各取 20 条，再归并排序 |
| timeline_cursor_page | 0.923 / 1.059 | 4.002 / 4.640 | 4.34× 慢 | 游标仍要三片各取 20 条；比 OFFSET 好得多 |
| topic_join | 2,741.860 / 3,463.059 | 1,766.790 / 1,832.257 | 0.64×（快 1.55×） | 三分片并行 JOIN + 归并，单机只能串行扫 2000 万条 topics |
| topic_two_step | 2.316 / 2.672 | 8.384 / 9.155 | 3.62× 慢 | 应用层两步查；比 SQL JOIN 快两个数量级 |
| group_by_state | 1,295.502 / 1,310.194 | 581.123 / 590.768 | 0.45×（快 2.23×） | 三个分片并行 COUNT，再求和 |
| deep_offset | 78.862 / 80.386 | 2,665.987 / 2,774.618 | 33.8× 慢 | 每个分片都要跳过 10 万行，归并后再丢掉 |
| batch_write_200 | 44.977 / 46.164（4,446.7 rows/s） | 239.972 / 387.383（833.4 rows/s） | 5.34× 慢 | XA/Atomikos 加三片路由；这里只写 events，不含 topics |

`topic_join` 在两个库上都慢，是因为 topic_id=5 在 2000 万条 event_topics 里约有 36 万条；单机做串行 JOIN 和排序，Proxy 把三个分片的工作并行化，所以反而更快。这不是说 JOIN 应该保留：它在单机也要 2.7 秒，远超应用层两步查的 2.3 毫秒（单机）和 8.4 毫秒（分片）。

`group_by_state` 在分片上快，是因为 COUNT 可以下推到三个分片并行执行，Proxy 只做三次结果相加；它同样不代表所有聚合都会变快——如果聚合需要跨分片去重或 JOIN，代价会回到上表 `deep_offset` 那一类。

### 来源偏斜

合成数据把 75% 的事件放在 source 1：

| source_id | events |
|---|---:|
| 1 | 7,500,000 |
| 2 | 1,000,000 |
| 3 | 500,000 |
| 4 | 500,000 |
| 5 | 500,000 |

如果改按 `source_id % 3` 分片，三片行数会是 500,000 / 8,000,000 / 1,500,000：**80% 的数据落在同一个分片**。这直接否定了“按来源分片”的方案，也是 ADR 0002 选 event_id 哈希的原因之一。

结果 JSON 的生成时间是 2026-12-06T11:09:18+00:00；完整数值在 `local/sharding/results.json`。


## 结论

### 1. 哪些查询变快、哪些变慢

- **变慢**：单分片点查 4.31×、时间线首页 5.17×、游标分页 4.34×。即使点查只命中一个分片，也要经过 Proxy 的 SQL 解析、路由和一次额外网络往返；时间线和游标还要三个分片各取 20 条再归并。
- **变得最差**：深 OFFSET 慢 33.8×。Proxy 必须从每个分片取出 `OFFSET + LIMIT` 行，归并排序后再丢掉前 10 万行；分片越多，浪费越大。这是反例，不是可用写法。
- **写入变慢**：200 条一批从 4,446.7 events/s 降到 833.4 events/s，慢 5.34×。多出来的是 XA/Atomikos 事务和三片路由；这是分片最直接的代价。
- **反而变快**：`topic_join` 快 1.55×，`group_by_state` 快 2.23×。原因是三个分片并行扫描，单机只能串行扫 2000 万条 `event_topics` 或全表。**这是并行带来的，不是“分片让 JOIN 变简单”**；一旦需要跨片去重、二次聚合或更多分片，优势会消失。

所以分片不是整体加速，而是把“单机串行扫描”换成“多片并行扫描”，同时给点查、分页、写入和深 OFFSET 加上固定或放大的成本。

### 2. 分片键怎么选，换一个会怎样

- 选 **event_id 哈希**，和 ADR 0002 一致：三片 events 为 3,333,333 / 3,333,334 / 3,333,333，最大差 1 条；event_topics 最大差 2 条。写入均匀，ID 不变，扩容时不用按时间搬家。
- 代价是时间线必须扫全部分片再归并（本次 5.17× 慢）；这是选 event_id 而不是时间的直接后果。
- 按 **source_id** 分片不可行：合成数据里 80% 的事件会落到同一个分片（500,000 / 8,000,000 / 1,500,000）。真实语料同样长尾，Hacker News 一个源就占七成以上。
- 按 **first_seen_at / published_at 范围** 分片会让新数据永远落在最后一个分片，当前写入热点集中；历史查询能裁剪分片，但热点不可接受。
- 换分片键不是改一行配置：`events` 和 `event_topics` 必须同时按同一个 `event_id` 哈希，否则 `bindingTables` 失效，JOIN 会退化成广播。

### 3. 跨分片 JOIN 怎么绕

- 实测差距：SQL JOIN 在分片下 1,766.8ms、单机 2,741.9ms；应用层两步查在分片下 8.4ms、单机 2.3ms。**差 200–1000 倍**。
- 规则：列表查询不要写跨分片 JOIN。先查 `event_topics` 拿 `event_id`，再按 `event_id` 批量查 `events`；需要过滤/排序的字段（topic_id、first_seen_at、state）可以冗余到同一张表或同一个分片。
- 广播表只放极小、只读的字典（topics、categories），不要放大表；`bindingTables` 只保证事件和它的 topics 同片，不能消除按 topic_id 的跨片查询——topic_id 不是分片键。
- 当前项目里的 `EventTopic` 查询应保持两步拼装；不要为了“少一次查询”写 JOIN。

### 4. 现在要不要分片

**不要。** 当前业务库约 2.3k 个事件、3.2k 篇文章，单机点查和时间线都在 1ms 级，写入 4,446.7 events/s 远高于采集需求；分片只会让点查慢 4 倍、写入慢 5 倍，还引入 Proxy、Java 和跨库运维。

更划算的顺序是：索引和查询改写（两步查）→ 读副本 → 缓存 → 真到单表千万级、写入或时间线成为持续瓶颈时，再按 event_id 哈希、游标分页、应用层拼装做分片。这个阈值是下一轮评估的触发条件，不是现在就要达到的目标。

## 边界

- 所有容器在同一台宿主机，Proxy 的额外延迟主要来自 SQL 解析、路由、结果归并和连接开销；真实跨机房部署还要加网络 RTT，结论只会更保守。
- 合成数据是均匀时间 + 固定 2 个 topic + 故意偏斜的来源；真实语料有时间突发、来源长尾和跨语言合并，分片后的热点可能不同。
- 只测了 3 个分片、单机 MySQL 8.4、Proxy 5.5.3；没有测复制、读写分离、连接池调优和故障切换。
- 写入只测 200 条一批的短事务，没有测持续高并发写入；它回答的是“单次写入多花多少”，不是“系统吞吐上限”。
- 重查询只重复 3 次，p95 接近这 3 次的最大值；它用来判断数量级，不是 SLA。
- 当前业务库约 2.3k 个事件，和 1000 万条合成数据差三个数量级；实验结论不能反过来证明现在就该分片。

## 复现

准备三个 MySQL 节点和 Java 17 后：

```bash
export SHARDING_ROOT_PASSWORD='<mysql-root-password>'
export SHARDING_DB_PASSWORD='<ss-password>'

把 `<mysql-root-password>` 和 `<ss-password>` 换成三节点实际密码；仓库里的 `database-tuluo.yaml` 用 `CHANGE_ME` 占位，复制到 Proxy 的 `conf-tuluo/` 前先替换。

uv run python scripts/sharding/experiment.py init
uv run python scripts/sharding/experiment.py load --rows 10000000 --batch 5000 --fresh
uv run python scripts/sharding/experiment.py bench --rows 10000000 --out local/sharding/results.json
```

启动 Proxy：

```bash
cd D:/ss/apache-shardingsphere-5.5.3-shardingsphere-proxy-bin/bin
java -classpath '..;../lib/*;../ext-lib/*' \
  org.apache.shardingsphere.proxy.Bootstrap 3311 conf-tuluo
```

结果 JSON 写在 local/sharding/results.json（local/ 已被 gitignore）。README 的“分库分表实验”一节只放摘要，完整数字以本文件和 JSON 为准。

## 当前实现例外（2026-12-07）

搜索页现在用 Django Paginator 做页码分页：每页 20 条，URL 带 `page`，底层是 OFFSET。当前业务库约 2.3k 个事件、页码深度很小，这是为了能直接跳页的产品选择；它不改变本 ADR 的结论：分片后深 OFFSET 会放大代价，搜索列表在分片前要改成 `first_seen_at + id` 的游标分页。
