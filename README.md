# 图洛（Tuluo）

AI 领域的高可信信息中转站。采集 → 筛成事件 → 存下来 → 按人推送，只把有影响力的事留下来，形成一条可以回溯的里程碑时间线。

当前阶段：骨架 + 采集 + 事件聚类（字面 / 向量两种方法）+ 里程碑规则。能建表、从 6 个数据源抓数据入库（幂等去重）、把报道同一件事的文章聚成一个事件、按来源权重算重要度、在首页列出事件并点进详情看全部报道，并有一条只有里程碑事件才进得去的时间线。重要度公式还是 v0，个性化推送还没写。

## 快速开始

前置：Python 3.12+、uv、Docker Desktop。

```bash
cp .env.example .env          # Windows 用 copy .env.example .env
docker compose up -d db       # 起 MySQL 8.4，第一次会拉镜像
uv sync                       # 建 .venv 并装依赖
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py fetch_news        # 抓一次真实数据，可反复跑；抓完自动聚成事件
uv run python manage.py cluster_events    # 单独重跑聚类（加 --rebuild 清空重算）
uv run python manage.py cluster_events --method jaccard   # 只用字面基线，做对照实验
uv run python manage.py mark_milestones   # 标今天的候选，并复核满 7 天的旧候选
uv run python manage.py backfill --days 30 --source hackernews   # 回放历史，不用等 7 天
uv run python manage.py runserver
```

然后打开 http://127.0.0.1:8000/ 看首页，http://127.0.0.1:8000/timeline/ 看里程碑时间线，http://127.0.0.1:8000/admin/ 看后台。

抓取是幂等的：同一篇文章抓十次，库里也只有一行（去重键是 url 的 sha256，不是 url 本身）。加一个新来源只需要在 ingest/sources/ 下新建一个模块，实现 fetch()，再去 sources/__init__.py 的 ADAPTERS 里登记一行。

入库前 url 会先归一化（统一 https、去掉 www. 和末尾斜杠、丢掉 utm_* 这类跟踪参数），所以同一篇文章被不同渠道转发也只会留一行。

## 聚类：字面基线 + 向量

两种实现，命令行用 `--method` 切换，默认 `auto`（向量模型可用就用向量，否则退回字面）：

- **jaccard**（基线）：标题切 token（中文按字二元组），72 小时窗口内相似度 ≥ 0.45 归并。
- **embedding**：标题编码成 512 维向量（`BAAI/bge-small-zh-v1.5`），与已有事件算余弦，≥ 0.85 归并。编码前去掉 `Show HN:` 这类版式前缀。"和事件怎么比"有两种方式（`--linkage`）：`centroid` 比成员均值，`member` 比最近的成员。默认 `member`——均值会被多篇报道稀释，同一件事的稿子可能掉到阈值下（实测 0.86 的对子对上均值只剩 0.80）。

阈值不是拍的，是在 2680 篇真实数据上扫出来的：

| 余弦阈值 | 归并篇数 | 现象 |
|---|---|---|
| 0.72 | 1340（50%） | 雪球：106 篇互不相干的 Show HN 并成一个事件 |
| 0.80 | 201 | 仍会误并 Show HN |
| **0.85** | **55** | 只剩真正同一件事的不同写法（同一场停飞、同一条禁令） |
| 0.90 | 29 | 偏保守，漏掉一部分改写 |

同一批数据、同样口径的对照：

| 方法 | 事件数 | 归并篇数 | 合并率 | 其中改写（标题不完全相同） |
|---|---|---|---|---|
| jaccard 0.45 | 2640 | 40 | 1.49% | 30 |
| embedding 0.85 | 2623 | 57 | 2.13% | 36 |

（embedding 行是加上"成员链接 + 二次合并"之后的数字；阈值表是更早用质心分配扫的，0.85 当时是 55 篇，阈值本身没变。）

向量抓到了字面抓不到的改写：`Claude's new Personal Finance tool aims to…` 和 `Claude can now analyze your spending…` 被并成一件事。

重要度 = log(1 + 来源权重之和) + 0.5 × log(1 + 独立来源数)。

**必须诚实的三点**：①这批语料 88% 是 Hacker News，英文标题本来就长得像，所以提升只有 1.5% → 2.1%；②跨语言合并在实测中是 0——bge-small-zh 是中文模型，同一件事的中英文标题余弦约 0.36（不相关的约 0.22），够不到 0.85，要跨语言得换多语模型；③换模型、换语料都要重新标阈值，0.85 只对当前模型和这批数据成立。

## 聚类评估：合并率不等于正确率

合并率高可能是"把不相干的也并了"。要回答对错，得拿标了答案的文章对来算：

```bash
uv run python manage.py evaluate_clustering --mode queue    # 抽 80 对到 local/label_pairs.csv
# 人工把每对的 label 填成 1（同一件事）/ 0（不是），存成 local/labels_lead.csv
uv run python manage.py evaluate_clustering --mode score --labels local/labels_lead.csv
```

抽样是分层的，不是纯随机：一半来自"当前被判成同一事件"的簇（测精确率），3/10 是余弦 0.78~0.85 的擦边对（阈值下方最容易漏的），1/10 是余弦 ≥0.85 却被判成不同事件的对（真误判候选），剩下的随机对照。纯随机会抽到大量一看就不相关的对，标了也没有信息量。

2026-12-05 的 80 对人工标注（51 对同一件事、29 对不同）结果：

| 方法 | 精确率 | 召回率 | F1 | 准确率 | TP / FP / FN / TN |
|---|---|---|---|---|---|
| jaccard 0.45（两两阈值） | 1.00 | 0.43 | 0.60 | 0.64 | 22 / 0 / 29 / 29 |
| embedding 0.85（两两阈值） | 0.95 | 0.78 | 0.86 | 0.84 | 40 / 2 / 11 / 27 |
| embedding 0.85（端到端聚类） | 0.95 | 0.82 | 0.88 | 0.86 | 42 / 2 / 9 / 27 |

两两阈值只回答"这一对会不会被并"，端到端还包含传递效应和二次合并，比前者更接近用户看到的结果。

阈值扫描（同一批标注）：jaccard 最好在 0.30，F1=0.78；embedding 在 0.80 时 F1=0.90（P=0.89、R=0.92），0.85 是 F1=0.86，0.90 掉到 0.58。0.80 看起来更好，但只差两三个对子，落在噪声里，所以线上仍用 0.85，等标注量上来再定。

2026-12-05 还查到一个 bug：有 4 对标注为"同一件事"的文章余弦都 ≥ 0.85，却没并到一起。原因是**质心稀释 + 事件之间从不互相比较**——文章 A 和事件 E 里某一篇余弦 0.8615，但和 E 的成员均值只有 0.8004，于是 A 另起了一个事件；两个事件此后各自生长，再没有相遇的机会。修法是两层：分配时改比最近的成员（`member`），全部聚完后跑一遍**二次合并**（全库文章两两余弦矩阵 + 并查集，跨事件且时间差 ≤72 小时就合并连通分量）。端到端召回从 0.75（质心）→ 0.78（成员）→ 0.82（加二次合并），精确率始终 0.95。代价是 rebuild 多几秒矩阵乘法，增量抓取不跑。

**别把这两个数字当成全库的精确率**：80 对是抽样且刻意多抽了难例（因此召回偏悲观、精确率偏乐观），标注只有一个人。写进报告时要连同抽样方式和样本量一起写，并且最好自己重标一遍再算。

里程碑走两段式，因为当天的热度会骗人：

1. **当天标候选**：当天重要度排名前 1%（数据量小时保底 3 条）且标题含「发布 / 开源 / 首次 / 打破 / launch / release」这类状态改变词的事件，标成候选。
2. **七天后追认**：候选在首发 24 小时之后还有新报道跟进 → 确认，进时间线；没人再提 → 降回普通事件。

"隔了几天还有人写" 比 "当天转发多" 难造假，这是规则设计的全部理由。已知缺陷：关键词会误伤（「发布会推迟了」也含「发布」），靠重要度排名和七天追认两道过滤兜底，后面换分类器时用同一批数据对比。

不想启 Docker 时可以先跑测试（自动走 SQLite，仅够冒烟）：

```bash
DB_ENGINE=sqlite uv run pytest
```

## 数据源

| slug | 来源 | 类型 | 权重 | 怎么接的 |
|---|---|---|---|---|
| arxiv | arXiv cs.AI | official | 1.0 | 官方 Atom API，按提交时间倒序 |
| openai | OpenAI News | official | 1.0 | 官方 RSS |
| techcrunch | TechCrunch AI | media | 0.7 | 频道 RSS |
| theverge | The Verge AI | media | 0.7 | 频道 RSS |
| qbitai | 量子位 | media | 0.7 | 全站 RSS |
| hackernews | Hacker News | aggregator | 0.3 | Algolia API，自带 points / comments |

试过但没接的：机器之心的 /rss 已失效（302 跳 HTML）；Google News RSS 从国内连不上。加新源只需要在本目录实现 fetch() 并登记一行。

**已知短板（2026-12-05 实测）**：2680 篇里 Hacker News 占 2373 篇（88%），TechCrunch 262，其余四个源各 10~15 篇。结果全库只有 **9 个事件有 2 个以上来源**，其中跨 24 小时的只有 2 个。里程碑要求"24 小时后有新来源跟进"，这样的语料结构喂不饱它——卡住时间线的是来源覆盖面，不是聚类算法。

## 回放：用过去一个月的数据验证规则

不用等 7 天，历史数据已经"发生过了"，可以当天回放一遍：

```bash
uv run python manage.py backfill --days 30 --source hackernews --per-day 80
uv run python manage.py backfill --days 30 --source techcrunch --per-day 100
```

它按天抓取历史 → 聚成事件 → 逐日重放规则（先标当天候选，再以"当天"的视角复核 7 天前的候选），最后清空旧状态从头重判。

**为什么必须逐日重放**：规则假设"当时只能看到当时的数据"。一次拿 30 天数据算完，等于让第一天的判定偷看了后面 30 天的事，这叫前视偏差（lookahead bias），算出来的准确率是假的。

**2026-12-05 实测**（30 天回放新增 2607 篇：Hacker News 2355 + TechCrunch 252；库里共 2680 篇、2640 个事件）：候选 7 个，**确认 0 个**。

0 不是规则坏了，是语料不够宽。确认要求"24 小时后有**新来源**再报同一件事"，而全库只有 9 个事件凑到过两个来源（跨 24 小时的只有 2 个）——见上一节的实测。换 embedding 后合并率从 1.49% 升到 2.05%，但语料没给它们足够的机会：2680 篇里 88% 来自同一个聚合站。

## 开关：双击 start.bat / stop.bat

- start.bat —— 启动本地服务并自动打开 http://127.0.0.1:8000/ ；已经开着就只打开页面。
- stop.bat —— 关掉服务，之后这个地址变回「无法访问」。

服务只在 start 和 stop 之间活着。它是**你电脑上的一个进程**，不是部署在互联网上的网站，所以别人打不开、你关机它也停。

## 目录结构

```
tuluo/
  config/            Django 配置（settings / urls / wsgi / asgi）
  core/              业务应用
    ids.py           雪花 ID 生成器
    models.py        User / Category / Source / Event / Article / UserInterest
    admin.py         后台注册（人工标注就用这里）
    normalize.py     URL / 标题归一化，聚类的前置
    clustering.py    文章聚成事件、算重要度（字面 / 向量两种方法）
    embeddings.py    标题向量化，懒加载 bge-small-zh
    management/commands/cluster_events.py  聚类命令
    views.py         首页 + 事件详情页
    templates/       页面模板
    static/          本地 CSS，不走 CDN
  ingest/            采集竖线
    sources/         数据源适配器，一个来源一个文件
    pipeline.py      去重入库，幂等
  tests/             冒烟、采集幂等、URL 归一化、聚类与页面测试
  docs/
    adr/             架构决策记录，改主意前先读
    contract.md      接口契约，三个人对齐格式就靠它
  docker-compose.yml 只起数据库
  .github/workflows/ CI
```

## 三个人怎么分工

**待定**——框架搭完之后再按实际需要划分（2026-12-05 决定）。下面是三条候选竖线，划分时参考。

按功能竖切，不按前后端横切。第 1–8 周每人负责一条能独立演示的竖线：

| 人 | 竖线 | 主要产出 |
|---|---|---|
| A | 采集与存储 | 抓取任务、Article 入库、去重、来源管理 |
| B | 事件与重要度 | 聚类成 Event、salience 公式、里程碑规则、标注后台 |
| C | 展示与推送 | 首页列表、详情页、用户兴趣、个性化排序 |

分布式实验（第 9–10 周）三个人一起做，谁的主线最闲谁当临时 owner。

## 协作约定

- 主干是 main，任何人不能直接推；一律开分支 + Pull Request。
- 一天至少一个小 PR，不攒三天大改。
- 提交信息用一句话说清「改了什么事」，不要求英文也不是表情符号比赛。
- 开 PR 后 CI 变绿才允许合并；红着不合并，也不许把 CI 改成永远绿。
- 任何接口字段变动，先改 docs/contract.md 再改代码。

## 文档索引

- docs/adr/0001-stack.md —— 为什么是这个技术栈，放弃了什么
- docs/adr/0002-sharding-readiness.md —— 为第 9 周分片准备的 8 条规则，红黄绿分级
- docs/adr/0003-embedding-clustering.md —— 为什么换成向量聚类，0.85 这个阈值怎么来的
- docs/adr/0004-cluster-linkage-and-merge.md —— 质心稀释导致的漏判，成员链接 + 二次合并
- docs/contract.md —— 接口契约
- AGENTS.md —— 给 AI 编程助手的硬规则（很重要，见下）

## 关于用 AI 写代码

三个人都主要靠 AI 写代码，这是现实。所以仓库根目录放了 AGENTS.md：把「不许用自增主键」「外键不许建约束」这类容易翻车的约定写死在里面，AI 生成代码时会读到。

但它只在部分工具里自动生效。真正靠谱的做法是 CI 兜底——规则能写成测试的，就写成测试。

## 明确不做的事

- 不做 React 前后端分离，页面走服务端渲染。
- 不做公开注册站点（大陆服务器挂域名需 ICP 备案，信息资讯类个人办不下来）。
- 不转载全文，只存标题 + 摘要 + 原文链接。
- 不做实时推送（WebSocket），本轮只做刷新可见。
