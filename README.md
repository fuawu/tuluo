# 图洛（Tuluo）

AI 领域的高可信信息中转站。采集 → 筛成事件 → 存下来 → 按人推送，只把有影响力的事留下来，形成一条可以回溯的里程碑时间线。

当前阶段：骨架 + 采集 + 事件聚类 + 里程碑规则。能建表、从 6 个数据源抓数据入库（幂等去重）、把报道同一件事的文章聚成一个事件、按来源权重算重要度、在首页列出事件并点进详情看全部报道，并有一条只有里程碑事件才进得去的时间线。重要度公式还是 v0，个性化推送还没写。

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
uv run python manage.py mark_milestones   # 标今天的候选，并复核满 7 天的旧候选
uv run python manage.py backfill --days 30 --source hackernews   # 回放历史，不用等 7 天
uv run python manage.py runserver
```

然后打开 http://127.0.0.1:8000/ 看首页，http://127.0.0.1:8000/timeline/ 看里程碑时间线，http://127.0.0.1:8000/admin/ 看后台。

抓取是幂等的：同一篇文章抓十次，库里也只有一行（去重键是 url 的 sha256，不是 url 本身）。加一个新来源只需要在 ingest/sources/ 下新建一个模块，实现 fetch()，再去 sources/__init__.py 的 ADAPTERS 里登记一行。

入库前 url 会先归一化（统一 https、去掉 www. 和末尾斜杠、丢掉 utm_* 这类跟踪参数），所以同一篇文章被不同渠道转发也只会留一行。

聚类是 v0 的笨办法：标题切成 token（中文按字二元组），算 Jaccard 相似度，72 小时窗口内相似度 ≥ 0.45 就归到同一个事件。重要度 = log(1 + 来源权重之和) + 0.5 × log(1 + 独立来源数)。**这两个阈值必须在真实数据上调**，现在是拍的，不是结论。以后换 embedding 时，这套 Jaccard 留着当 baseline，报告里才有可比的数字。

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

**已知短板**：中英文媒体报同一件事时，标题字面相似度接近 0，Jaccard 聚不到一起。跨语言聚类必须上 embedding，这正是第 3 阶段要证明的事。

## 回放：用过去一个月的数据验证规则

不用等 7 天，历史数据已经"发生过了"，可以当天回放一遍：

```bash
uv run python manage.py backfill --days 30 --source hackernews --per-day 80
uv run python manage.py backfill --days 30 --source techcrunch --per-day 100
```

它按天抓取历史 → 聚成事件 → 逐日重放规则（先标当天候选，再以"当天"的视角复核 7 天前的候选），最后清空旧状态从头重判。

**为什么必须逐日重放**：规则假设"当时只能看到当时的数据"。一次拿 30 天数据算完，等于让第一天的判定偷看了后面 30 天的事，这叫前视偏差（lookahead bias），算出来的准确率是假的。

**2026-12-05 实测**（30 天回放新增 2607 篇：Hacker News 2355 + TechCrunch 252；库里共 2680 篇、2640 个事件）：候选 7 个，**确认 0 个**。

0 不是规则坏了，是它说了实话。确认要求"24 小时后有**新来源**再报同一件事"，而 v0 用标题 Jaccard 聚不到跨来源、跨语言的文章（合并率 1.4%）。所以卡住时间线的是聚类，不是七天等待——换 embedding 聚类之后，同一个回放脚本能直接给出前后对比数字。这就是下一件事。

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
    clustering.py    文章聚成事件、算重要度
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
