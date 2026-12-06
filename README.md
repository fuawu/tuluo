# 图洛（Tuluo）

AI 与工科领域的高可信信息中转站。采集 → 筛成事件 → 存下来 → 按人推送，只把有影响力的事留下来，形成一条可以回溯的里程碑时间线。

当前阶段：骨架 + 采集 + 事件聚类（默认向量 0.83，成员链接 + 二次合并）+ 里程碑规则 + 个性化首页 + 搜索、收藏、时间线筛选与今日简报 + 多维事件标签（AI + 18 个工科专业；安全、农业、交通运输暂不做）+ 安全基线测试。能建表、从 45 个数据源抓数据入库（幂等去重）、把报道同一件事的文章聚成一个事件、按来源权重算重要度、在首页列出事件并点进详情看全部报道，并有一条只有里程碑事件才进得去的时间线（2026-12-06 已有 8 条 confirmed，全部至少 2 个非社区原发域名；另有 5 条候选，最早 2026-12-07 23:00 UTC 满 7 天后自动追认）。登录用户可以选专业兴趣，首页主栏按兴趣和重要度分页列出"为你推荐"（每页 12 条），侧栏放点击推断的"可能感兴趣"和随机两条"换换脑子"；点开事件会记录浏览用于推断。推荐和事件标签目前都是规则，不是模型。

## 快速开始

前置：Python 3.12+、uv、Docker Desktop。MySQL 容器固定映射到本机 **3310**，把 3306 留给本机其他项目。

```bash
cp .env.example .env          # Windows 用 copy .env.example .env
docker compose up -d db       # 起 MySQL 8.4，第一次会拉镜像
uv sync                       # 建 .venv 并装依赖
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py fetch_news        # 抓一次真实数据，可反复跑；抓完自动聚成事件并重算主题
uv run python manage.py fetch_news --due  # 只抓已经到检查时间的来源（定时器用）
uv run python manage.py run_scheduler     # 常驻调度：每 30 分钟检查一次，Ctrl+C 停止
uv run python manage.py run_scheduler --once   # 只跑一轮，适合 Windows 任务计划程序
uv run python manage.py classify_topics   # 只重算事件标签（改完 core/topics.py 的规则就跑它）
uv run python manage.py cluster_events    # 单独重跑聚类（加 --rebuild 清空重算）
uv run python manage.py cluster_events --method jaccard   # 只用字面基线，做对照实验
uv run python manage.py merge_cross_language --dry-run    # 跨语言保守桥，先看对子；去掉 --dry-run 才写库
uv run python manage.py mark_milestones   # 标今天的候选，并复核满 7 天的旧候选
uv run python manage.py recycle_skipped_articles          # 831 篇跳过池：默认 dry-run
uv run python manage.py recycle_skipped_articles --apply  # 真跑，只保留能挂到有标签事件的
uv run python manage.py backfill --days 30 --source hackernews   # 回放历史，不用等 7 天
uv run python manage.py runserver
```

然后打开 http://127.0.0.1:8000/ 看首页，点右上角「注册」建一个账号，会先被带到兴趣选择页；选完之后首页就是主栏推荐 + 侧栏推断/随机。右上角有搜索框，登录后点进事件详情可以收藏，右上角「收藏」看自己的列表。http://127.0.0.1:8000/briefing/ 看过去 24 小时的今日简报（先看最多 3 条重点，下面按重要度列其余事件），http://127.0.0.1:8000/timeline/ 看里程碑时间线（顶部可按专业和年月筛），http://127.0.0.1:8000/admin/ 看后台。

抓取是幂等的：同一篇文章抓十次，库里也只有一行（去重键是 url 的 sha256，不是 url 本身）。加一个新来源只需要在 ingest/sources/ 下新建一个模块，实现 fetch()，再去 sources/__init__.py 的 ADAPTERS 里登记一行。

入库前 url 会先归一化（统一 https、去掉 www. 和末尾斜杠、丢掉 utm_* 这类跟踪参数），所以同一篇文章被不同渠道转发也只会留一行。

## 聚类：字面基线 + 向量

两种实现，命令行用 `--method` 切换，默认 `auto`（向量模型可用就用向量，否则退回字面）：

- **jaccard**（基线）：标题切 token（中文按字二元组），72 小时窗口内相似度 ≥ 0.45 归并。
- **embedding**：标题编码成 512 维向量（`BAAI/bge-small-zh-v1.5`），与已有事件算余弦，≥ 0.83 归并（阈值扫描见下）。编码前去掉 `Show HN:` 这类版式前缀。"和事件怎么比"有两种方式（`--linkage`）：`centroid` 比成员均值，`member` 比最近的成员。默认 `member`——均值会被多篇报道稀释，同一件事的稿子可能掉到阈值下（实测 0.86 的对子对上均值只剩 0.80）。

阈值不是拍的，是在 2913 篇真实数据上扫出来的（同一批向量；0.85 / 0.84 / 0.82 / 0.80 是质心对照，0.83 是成员链接 + 二次合并）：

| 余弦阈值 | 事件数 | 归并篇数 | 现象 |
|---|---|---|---|
| 0.85 | 2854 | 56（1.92%） | 漏掉 0.849 的加州起诉 OpenAI、Nvidia CEO 辞职等真重复 |
| 0.84 | 2839 | 72（2.47%） | 仍偏保守，多来源簇 13 个 |
| **0.83** | **2821** | **88（3.02%）** | **线上值；多来源簇 19 个，最大簇 5，没有雪球** |
| 0.82 | 2800 | 102（3.50%） | 开始误并：Fed 银行挤兑与两条 AI 代理游戏并成一簇 |
| 0.80 | 2726 | 164（5.63%） | 雪球，最大簇 25，3 个簇超过 10 篇 |

0.83 只比 0.84 多归并 16 篇，但多来源簇从 13 个增到 19 个；再往下掉精确率，所以停在 0.83。`--method jaccard` 的 0.45 仍是字面基线（早期 2680 篇上归并 40 篇、1.49%），用来做对照实验，不是线上默认。

2026-12-06 接入爱范儿后（当时 2963 篇）上 0.83 + member 为 2874 个新建事件、89 篇归并（3.00%）、4 个二次合并，最终 2870 个事件（应用跨语言桥后 2868），最大簇 5，跨语言簇 0。

同一天还用 multilingual-e5-base 做了全量 A 方案和保守桥 B 的对照：A 在 0.80~0.85 会把大量事件并成雪球，0.89 时同语言勉强可用但跨语言召回为 0，没有可用的单一阈值；B-strict 保留 bge 单语聚类，只对互为最近邻且共享实体的中英对做桥接。2026-12-06 深夜按 ADR 0015 重标 40 对后，旧 18 正/22 负重标为 8 正/32 负，B-strict 在 3248 篇、243 篇中文上重跑没有新增对，已有 2 个跨语言组命中 2/8 正例、1/32 负例误并；旧“3/18、0/22”只适用于 71 篇中文的旧快照，不能再引用。桥不自动跑，详见 ADR 0009 与 0016。

2026-12-06 晚用户独立盲标了从这 40 对里分层抽的 20 对：与原标注一致 16/20（80%，κ=0.60）；随后用户把剩余标签交给助手，按 ADR 0015 全量复核后 40 对只剩 8 个正例（旧 key 70.0%、κ=.362；用户 40 对 82.5%（C12 空，按 0 计）、κ=.557）。旧 40 对的 P/R/F1 不再作为调阈值依据，详见 ADR 0016。

向量抓到了字面抓不到的改写：`Claude's new Personal Finance tool aims to…` 和 `Claude can now analyze your spending…` 被并成一件事。

重要度 = log(1 + 新闻来源权重之和) + 0.5 × log(1 + 非社区原发域名数)。

**必须诚实的三点**：①这批语料中 Hacker News 渠道占 73.7%，其中 578 篇是社区帖，已从新闻和里程碑口径剔除（按新闻算是 68.0%），英文标题本来就长得像，字面基线 1.49%（2680 篇）到向量 3.00%（2963 篇时的实测）仍不算高；②跨语言合并在主聚类中仍是 0——bge-small-zh 是中文模型，同一件事的中英文标题余弦约 0.36（不相关的约 0.22），够不到 0.83；换 e5-base 的全量 A 方案被实测否决，手动 B-strict 在 71 篇中文旧快照只合 2 组，按 40 对修订标签命中 2/8（25%），当前 243 篇中文重跑没有新增对，不能当主聚类；③换模型、换语料都要重新标阈值，0.83 只对当前模型和这批数据成立。

## 聚类评估：合并率不等于正确率

合并率高可能是"把不相干的也并了"。要回答对错，得拿标了答案的文章对来算：

```bash
uv run python manage.py evaluate_clustering --mode queue    # 抽 80 对到 local/label_pairs.csv
# 人工把每对的 label 填成 1（同一件事）/ 0（不是），存成 local/labels_lead.csv
uv run python manage.py evaluate_clustering --mode score --labels local/labels_lead.csv
```

抽样是分层的，不是纯随机：一半来自"当前被判成同一事件"的簇（测精确率），3/10 是余弦 0.78~0.85 的擦边对（阈值下方最容易漏的），1/10 是余弦 ≥0.85 却被判成不同事件的对（真误判候选），剩下的随机对照。纯随机会抽到大量一看就不相关的对，标了也没有信息量。

2026-12-05 的 80 对人工标注（51 对同一件事、29 对不同）结果。这 80 对用来比较方法和找漏判；阈值后来在全库上复测（见上节），线上从 0.85 调到 0.83：

| 方法 | 精确率 | 召回率 | F1 | 准确率 | TP / FP / FN / TN |
|---|---|---|---|---|---|
| jaccard 0.45（两两阈值） | 1.00 | 0.43 | 0.60 | 0.64 | 22 / 0 / 29 / 29 |
| embedding 0.85（两两阈值） | 0.95 | 0.78 | 0.86 | 0.84 | 40 / 2 / 11 / 27 |
| embedding 0.85（端到端聚类） | 0.95 | 0.82 | 0.88 | 0.86 | 42 / 2 / 9 / 27 |

两两阈值只回答"这一对会不会被并"，端到端还包含传递效应和二次合并，比前者更接近用户看到的结果。

阈值扫描（同一批标注）：jaccard 最好在 0.30，F1=0.78；embedding 在 0.80 时 F1=0.90（P=0.89、R=0.92），0.85 是 F1=0.86，0.90 掉到 0.58。0.80 在 80 对上看起来更好，但只差两三个对子，落在噪声里；全库复测后线上用 0.83，等标注量上来再复核精确率。

2026-12-05 还查到一个 bug：有 4 对标注为"同一件事"的文章余弦都 ≥ 0.85，却没并到一起。原因是**质心稀释 + 事件之间从不互相比较**——文章 A 和事件 E 里某一篇余弦 0.8615，但和 E 的成员均值只有 0.8004，于是 A 另起了一个事件；两个事件此后各自生长，再没有相遇的机会。修法是两层：分配时改比最近的成员（`member`），全部聚完后跑一遍**二次合并**（全库文章两两余弦矩阵 + 并查集，跨事件且时间差 ≤72 小时就合并连通分量）。端到端召回从 0.75（质心）→ 0.78（成员）→ 0.82（加二次合并），精确率 0.95（这是 0.85 阈值下的 80 对结果；0.83 尚未重做标注，见上节）。代价是 rebuild 多几秒矩阵乘法，增量抓取不跑。

**别把这两个数字当成全库的精确率**：80 对是抽样且刻意多抽了难例（因此召回偏悲观、精确率偏乐观），标注只有一个人。写进报告时要连同抽样方式和样本量一起写，并且最好自己重标一遍再算。

里程碑走两段式，因为当天的热度会骗人：

1. **当天标候选**：标题含「发布 / 开源 / 首次 / 辞职 / 起诉 / 收购 / launch / resign / sue / IPO」这类结构性变化词，并且要么排在当天重要度前 1%（数据量小时保底 3 条），要么在 7 天内已经有两个独立原发域名（社区帖不计）。多来源不能单独让八卦进候选，标题仍要像"发生了结构性变化"。
2. **七天后追认**：候选在首发 24 小时之后还有新来源跟进（按原发域名判断），或者 7 天内已经有两个独立原发域名互相印证 → 确认，进时间线；没人再提 → 降回普通事件。

"隔了几天还有人写" 比 "当天转发多" 难造假，这是规则设计的全部理由。已知缺陷：关键词会误伤（「发布会推迟了」也含「发布」）；同一原发域名被 HN / TechCrunch 同时转发现在只算一个，但同一集团的不同域名仍可能被算成两家，人工合并仍可能漏。靠重要度排名、七天等待和原发域名去重兜底。2026-12-06 回放结果见下文。

不想启 Docker 时可以先跑测试（自动走 SQLite，仅够冒烟）：

```bash
DB_ENGINE=sqlite uv run pytest
```

## 数据源（45 个：34 个英文 + 11 个中文）

| slug | 来源 | 类型 | 权重 | 怎么接的 |
|---|---|---|---|---|
| arxiv | arXiv AI 与工科 | official | 1.0 | 官方 Atom API（cs.AI / cs.LG / cs.RO / cs.CE / eess.SY），按提交时间倒序 |
| openai | OpenAI News | official | 1.0 | 官方 RSS |
| anthropic | Anthropic News | official | 0.8 | HTML 列表（无 RSS），按文章页 datePublished 取日期 |
| apple | Apple Newsroom | official | 0.8 | 官方 RSS |
| deepmind | Google DeepMind | official | 0.8 | 官方 RSS；频道本身作为“AI”证据 |
| meta | Meta Newsroom | official | 0.8 | 官方 RSS |
| msr | Microsoft Research | official | 0.8 | 官方 RSS |
| nvidia | NVIDIA Newsroom | official | 0.8 | 官方 RSS |
| samsung | Samsung Newsroom | official | 0.8 | 官方 RSS |
| toyota | Toyota Newsroom | official | 0.8 | 官方 RSS |
| mit-ai | MIT News AI | official | 0.8 | 频道 RSS |
| mit-engineering | MIT News Engineering | official | 0.8 | 频道 RSS |
| mit-mechanical | MIT News Mechanical Engineering | official | 0.8 | 频道 RSS；频道本身作为“机械工程”证据 |
| mit-materials | MIT News Materials Science and Engineering | official | 0.8 | 频道 RSS；频道本身作为“材料”证据 |
| mit-chemical | MIT News Chemical Engineering | official | 0.8 | 频道 RSS；频道本身作为“化工”证据 |
| mit-biological | MIT News Biological Engineering | official | 0.8 | 频道 RSS；频道本身作为“生物医学”证据 |
| nasa | NASA | official | 0.8 | 官方 RSS；频道本身作为“航空航天”证据 |
| miit | 工业和信息化部 | official | 0.8 | HTML 列表（科技司），按标题只保留 AI/工科相关，中文 |
| ieee-spectrum | IEEE Spectrum AI | media | 0.7 | 频道 RSS |
| ieee-robotics | IEEE Spectrum Robotics | media | 0.7 | 频道 RSS；频道本身作为“机器人”证据 |
| ieee-energy | IEEE Spectrum Energy | media | 0.7 | 频道 RSS；频道本身作为“能源”证据 |
| ieee-aerospace | IEEE Spectrum Aerospace | media | 0.7 | 频道 RSS；频道本身作为“航空航天”证据 |
| ieee-semiconductors | IEEE Spectrum Semiconductors | media | 0.7 | 频道 RSS；频道本身作为“电子信息”证据 |
| techcrunch | TechCrunch AI | media | 0.7 | 频道 RSS |
| techxplore | Tech Xplore | media | 0.7 | 全站 RSS |
| theverge | The Verge AI | media | 0.7 | 频道 RSS |
| qbitai | 量子位 | media | 0.7 | 全站 RSS，中文 |
| mydrivers | 快科技 | media | 0.7 | 全站 RSS，中文；补硬件、汽车与消费电子 |
| ifanr | 爱范儿 | media | 0.7 | 全站 RSS，中文；补全球科技事件的中文标题 |
| ithome | IT之家 | media | 0.7 | 全站 RSS，中文 |
| leiphone | 雷峰网 | media | 0.7 | 全站 RSS，中文 |
| tmtpost | 钛媒体 | media | 0.7 | 全站 RSS，中文 |
| woshipm | 人人都是产品经理 | media | 0.5 | 全站 RSS，中文；产品/商业补充 |
| chinastarmarket | 科创板日报 | media | 0.7 | HTML 列表（无 RSS），详情页取日期，中文；硬科技融资/产业 |
| stdaily | 科技日报 | media | 0.8 | HTML 列表（无可用 RSS），日期从文章 URL 取，中文 |
| xinhua-tech | 新华网科技 | media | 0.8 | HTML 列表（无可用 RSS），日期从文章 URL 取，中文 |
| insideevs | InsideEVs | media | 0.7 | 全站 RSS；频道本身作为“车辆工程”证据 |
| constructiondive | Construction Dive | media | 0.7 | 新闻 RSS；频道本身作为“土木工程”证据 |
| powermag | POWER Magazine | media | 0.7 | 全站 RSS；频道本身作为“电气工程”证据 |
| spacenews | SpaceNews | media | 0.7 | 全站 RSS；频道本身作为“航空航天”证据 |
| sciencedaily-ai | ScienceDaily AI | aggregator | 0.3 | 频道 RSS |
| sciencedaily-engineering | ScienceDaily Engineering | aggregator | 0.3 | 频道 RSS |
| sciencedaily-robotics | ScienceDaily Robotics | aggregator | 0.3 | 频道 RSS；频道本身作为“机器人”证据 |
| sciencedaily-materials | ScienceDaily Materials Science | aggregator | 0.3 | 频道 RSS；频道本身作为“材料”证据 |
| hackernews | Hacker News | aggregator | 0.3 | Algolia API，自带 points / comments |

十七个专业频道的 slug 同时是专业证据：四个 MIT 学科频道（机械、材料、化工、生物医学）、四个单专业媒体（InsideEVs 车辆、Construction Dive 土木、POWER Magazine 电气、SpaceNews 航空航天）、四个 IEEE 工程频道（机器人、能源、航空航天、半导体）、两个 ScienceDaily 频道（机器人、材料）、NASA（航空航天），以及两个 AI 官方源（Anthropic、Google DeepMind）。即使标题没写“机械”，只要发在 MIT 机械频道，也会补上 mechanical 标签；综合科技媒体不享受这个待遇，否则 AI 会盖到所有专业上。

来源的语言、每日上限和抓取间隔集中在 `ingest/sources/meta.py`，不写进适配器：中文源 10~30 条/天，英文源 5~10 条/天（arXiv 与 Hacker News 各 20）。`Source` 表另存 `lang`、`daily_limit`、`last_status`、`last_fetched_at`、`last_error`。看完一次抓取后的来源结构用：

```bash
uv run python manage.py source_report   # 条数/占比/语言/上限/间隔/健康状态与告警
uv run python manage.py sync_sources    # 把 meta.py 的语言和上限同步到已有 Source 行
```

定时抓取默认按来源类型决定检查间隔：聚合源（HN 等）60 分钟，媒体 120 分钟，官方新闻室 240 分钟；arXiv 单独覆盖成 360 分钟。失败源 15 分钟后重试，不等完整间隔。`fetch_news --due` 只抓到期来源，`run_scheduler` 每 30 分钟检查一次；没有新文章且没有待聚类文章时，会跳过聚类和标签重算。`daily_limit` 用尽时来源状态记为 `capped`，当天不再发网络请求；它只限制每日新增，不影响 `backfill` 回放历史。抓取失败会写进 `last_error`，下一次成功再覆盖。每轮 `fetch_news` 成功后，`run_scheduler` 还会调用 `mark_milestones`，满 7 天的候选在下一次检查自动确认/降级；`fetch_news` 因没有新文章跳过聚类时，这一步仍执行。定时器只改变增量，不会改写已有文章的来源占比，所以判断结构变化仍然要连续看几天。

试过但没接的：36氪 /feed 返回 HTML 而不是 RSS；虎嗅与澎湃的 RSS 从本机连不上（SSL/连接异常）；机器之心的 /rss 已失效（302 跳 HTML）；Google News RSS 从国内连不上；MIT 的 civil-and-environmental-engineering、electrical-engineering-and-computer-science、aeronautics-and-astronautics、nuclear-science-and-engineering、industrial-and-systems-engineering 这几个频道都返回 404；Autoblog、ENR、New Civil Engineer 返回 403；GreenCarCongress 连不通；路透社没有公开 RSS（页面 401）；中国新闻网科技 RSS 返回空、HTML 页 403；IT时代网从本机连不上。加新源只需要在本目录实现 fetch() 并登记一行。

**已知短板（2026-12-06 原发域名口径）**：3248 篇里 HN 渠道 2393 篇（73.7%），但拆开是新闻 1815 + 社区 578；TechCrunch 266 篇（8.2%）。中文 243 篇（7.5%），按新闻算 243/2670=9.1%，差异来自 578 篇社区帖。本轮 3 个中文源进了 53 篇（人人 15、科创板 20、工信部 18），单次补源没有改变历史存量，要判断结构变化必须连续抓几天再看 `source_report`。当前 2324 个事件、3170 个标签、19 个无标签事件（99.2% 有标签）；domain 2545（AI 2058、工科 487）、event 170、region 80、org 375。此前累计删除 814 个无标签事件（747 + 39 + 28），830 篇文章仍标 `cluster_skip`；831 篇回收池试跑只救回 1 篇，说明剩下基本是噪声（ADR 0014）。里程碑 v1 只认"24 小时后有新来源跟进"，单源语料确认 0 条；加入"7 天内两个独立原发域名"后，时间线 8 条 confirmed（其中加州诉讼 3 条重复事件已合并为 1 条）；另有 5 条候选，最早 2026-12-07 23:00 UTC 满 7 天，调度器下一轮会自动确认/降级。单源事件仍然进不去，下一步是补中文历史归档和更多中文/工程源，不是放宽关键词。

## 原发域名与社区帖

从 2026-12-06 起，原文链接的 host 存进 `Article.publisher_domain`，HN 的 Show HN / Ask HN / Tell HN 和无外链讨论页标记 `Article.is_community`。首页、时间线、事件详情和里程碑里的"来源数"都改成**非社区原发域名去重**；同一篇 nytimes.com 报道被 HN 和 TechCrunch 同时转发只算一个域名。聚合来源在详情里显示 `via HN · nytimes.com`，社区帖单列，不删除。

迁移后：3248 篇 = 2670 新闻 + 578 社区（全是 HN）；HN 渠道 2393 篇，其中新闻 1815、社区 578；HN 占全部文章 73.7%，只占新闻 68.0%；中文 243 篇（7.5%）。2324 个事件里 1996 个至少有一篇新闻，328 个只含社区帖，不出现在首页/时间线；详情仍可按 ID 打开，并显示"社区讨论"。设计、代价和复现见 [ADR 0013](docs/adr/0013-publisher-domain-and-community.md)。

### 清理无标签事件

```bash
uv run python manage.py purge_untagged_events          # 只预览数量和前几条
uv run python manage.py purge_untagged_events --apply  # 真正删除
```

只删 `Event`，不删 `Article`：Event 是派生数据，Article 是原始层。被删事件的文章会保留，同时把 `Article.cluster_skip` 置为 `True`；`cluster_events` 和 `--rebuild` 都只处理 `cluster_skip=False` 的文章，所以下一次抓取不会把这些无标签事件又聚回来。以后规则改进、想重新评估它们，不要手动改 `cluster_skip` 再全量聚类；先跑 `recycle_skipped_articles` 看 dry-run：它在事务里放回 → 聚类 → 分类 → 删除仍无标签的事件 → 重新跳过，最后回滚；加 `--apply` 才写库。831 篇试跑只救回 1 篇，830 篇重新跳过，说明池子里基本是噪声（ADR 0014）。这个命令不会自动执行。


## 回放：用过去一个月的数据验证规则

不用等 7 天，历史数据已经"发生过了"，可以当天回放一遍：

```bash
uv run python manage.py backfill --days 30 --source hackernews --per-day 80
uv run python manage.py backfill --days 30 --source techcrunch --per-day 100
```

它按天抓取历史 → 聚成事件 → 逐日重放规则（先标当天候选，再以"当天"的视角复核 7 天前的候选），最后清空旧状态从头重判。

**为什么必须逐日重放**：规则假设"当时只能看到当时的数据"。一次拿 30 天数据算完，等于让第一天的判定偷看了后面 30 天的事，这叫前视偏差（lookahead bias），算出来的准确率是假的。

**2026-12-05 实测（v1 规则）**（30 天回放新增 2607 篇：Hacker News 2355 + TechCrunch 252；库里共 2680 篇、2640 个事件）：候选 7 个，**确认 0 个**。

**2026-12-06 回放（v2 规则 + 原发域名，2,273 个事件）**：合并 3 条重复的加州诉讼后重跑，共标候选 17 个、**8 条 confirmed**、仍在候选 5 个、降级 4 个（合并前是 19 个候选、10 个确认）。8 条每条至少 2 个非社区原发域名，时间线从 0 条变成 8 条。它们是 United Airlines 禁 AI 代理订票、Nvidia CEO 辞职、加州起诉 OpenAI（Hugging Face 等模型失控）、Anthropic IPO 定价、Nvidia CEO 回归、Tidal 下架 AI 生成音乐、Anthropic IPO 文件解读、瑞士首次确认 AI 代理网络攻击。

v1 的 0 不是数据没价值，是规则只认"24 小时后新来源"这一种证据；很多事件在首发当天就被两家媒体报道，v1 在候选阶段又只认"发布/上线"类标题，于是漏掉。v2 把"7 天内两个独立原发域名"作为第二种证据，但仍要求标题有结构性变化词，避免八卦和日常更新混进来。代价是研究/产品小更新会被漏掉，时间线宁缺毋滥。详见 ADR 0010；原发域名口径和重复合并见 ADR 0013。

## 分库分表实验（第 9–10 周）

2026-12-06 用 1000 万条合成事件（外加 2000 万条 event_topics）比较单机 MySQL 与 ShardingSphere Proxy 三片，单机和三个分片各存一份完整数据。**结论是现在不需要分片**：按 event_id 哈希三片行数为 3,333,333 / 3,333,334 / 3,333,333，分布很均匀；但点查、时间线首页和游标分页慢 4–5 倍，深 OFFSET 慢 34 倍，200 条一批的写入从 4,446.7 降到 833.4 events/s（慢 5.3 倍）。

topic JOIN 和全表聚合反而因三片并行快 1.5–2.2 倍，但这是并行扫描的收益，不是 JOIN 变简单；应用层两步查仍比 SQL JOIN 快两个数量级。按来源分片会让 80% 数据落到一片，已否定。将来真要分片，保留 event_id 哈希、游标分页、禁止深 OFFSET、列表查询用应用层拼装。完整数字、三问答案和复现命令见 [ADR 0012](docs/adr/0012-sharding-experiment.md)。

## 个性化：先规则，后模型

首页登录后是"主栏 + 侧栏"的简报布局，全部由 `core/recommend.py` 算：

| 区域 | 放什么 | 规则 |
|---|---|---|
| 主栏：为你推荐 | 命中已选兴趣的事件 | 只放命中，不拿最新充数；按（命中数、重要度、时间）排序；每页 12 条，页码在服务端从最近 200 个候选事件里分页，不把 OFFSET 推到数据库 |
| 侧栏：可能感兴趣 | 点过、但没主动选的主题 | 从最近 50 次浏览里按浏览次数加权推断；没有点击记录时这一栏不出现 |
| 侧栏：换换脑子 | 兴趣之外随机 2 条 | 从已选兴趣之外抽，固定一栏，防止越看越窄 |
| 主栏 fallback：最近的事件 | 没有命中兴趣时的事件 | 只在"为你推荐"为空时出现，已在前几栏出现的不重复 |

兴趣不是 Category。**Category 是站点栏目**（现在只有 `ai`），**Topic 才是用户选的兴趣**。Topic 现在按四个实际使用的维度组织（`Topic.kind`；模型里还保留 `theme` 枚举，但当前规则不产生 theme 标签）：

| 维度 | 内容 | 每事件上限 |
|---|---|---|
| `domain` 专业领域 | AI / 机械工程 / 电气工程 / 电子信息工程 / 通信工程 / 自动化 / 计算机 / 土木工程 / 化工 / 材料 / 航空航天 / 能源 / 生物医学 / 环境 / 工业工程 / 机器人 / 车辆工程 / 船舶与海洋 / 矿业 | 4 |
| `event` 事件类型 | 研究 / 产品 / 产业 / 政策 / 事故（按优先级只留一个） | 1 |
| `region` 地区 | 中国 / 美国 / 欧洲 / 日本 / 韩国 / 英国 | 2 |
| `org` 组织 | OpenAI / 英伟达 / Anthropic / 谷歌 / 微软…… | 2 |

Event 和 Topic 之间用显式的 `EventTopic` through 表，不生成自动 M2M——自动 M2M 会建出带数据库约束的外键，违反分片预埋规则。时间不做标签：`Event.first_seen_at` 已经是字段，再打一个“2026”只会制造无用标签。

事件标签来自关键词规则，不来自模型：

```bash
uv run python manage.py classify_topics
```

规则在 `core/topics.py`，全量重算（先删光再重建），改一行规则重跑即可。中文按子串匹配，英文按词边界匹配并允许常见复数（`robot` 也命中 `robots`，但 `email` 不会命中 `ai`）。**domain 的证据可以来自标题、摘要和来源频道；事件类型、地区、组织只读标题**：摘要里的泛词会把“提到发布”误判成“产品发布”。

**domain 是硬闸门**：一个事件没有命中任何专业证据，就一个标签都不贴，而不是贴“产品/美国/OpenAI”。本站只收 AI 与工科相关内容；连专业都判断不出来的，大概率是站外噪声。

当前 2324 个事件打出 3170 个标签，2305 个事件至少有一个标签（99.2%）；19 个新事件仍无标签，先保留观察。专业领域 2545、事件类型 170、地区 80、组织 375。专业领域里 AI 2058，其余工科合计 487；机械 20、电气 22、电子信息 87、通信 5、自动化 10、计算机 32、土木 20、化工 15、材料 36、航空航天 45、能源 29、生物医学 38、环境 6、工业 12、机器人 76、车辆 28、船舶 4、矿业 2。安全、农业、交通运输暂不纳入词表，所以没有计数。

宁可漏也不误标——不把 `pen and paper` 标成“研究与论文”、把 `crash prediction` 标成“事故”、把 `SpaceX launch` 标成“产品发布”。多义词 `paper`、`crash`、`launch` 已从关键词里删掉；`incident-response` 工具也不再算事故。没有专业证据的事件不再留在库里，所以早先清理后的 100% 是分母被缩小，不是规则突然变准；回收池后仍留下 19 个无标签事件，说明规则有盲区。规则的真实覆盖率看每轮清理前的比例，以及以后新增事件的无标签率。

**规则标签的天花板**：它读不懂反讽、否定和上下文。等人工标注攒够，再拿现在的规则结果当 baseline，比较 embedding 分类或小模型；没有 baseline 的“上模型”不算实验。

**为什么 v0 不上模型**：没有真实点击日志就没有训练数据，冷启动阶段任何"智能推荐"都是凭空猜。现在这套规则能解释、能测试、出错能定位；等 `EventView` 攒够几千条真实点击，再把现在的排序当 baseline，训练一个排序模型并和它比。这才是"练小模型"的顺序。

已知取舍：主栏只在最近 200 个候选事件里分页，更早的内容要从搜索或时间线进入；`bubble` 是纯随机，可能连续两天抽到同一条；推断只看最近 50 次浏览，长期兴趣会被短期点击盖住；推荐栏没有做同主题内的多样性约束。

## 暂不做安全、农业、交通运输三个专业（2026-12-06）

这三个方向暂时没有稳定来源，标签先不进入词表，也不在网页上出现：兴趣页不会列出，事件不会被打上这三个标签，其余专业标签正常显示。

代码里删掉的是 `core/topics.py` 的三条 `TopicRule`；以后有来源了，把规则加回去、重跑 `classify_topics` 就能恢复。数据库里的 `Topic` 行由 `classify_topics` 清理。

## 今日简报：过去 24 小时

/briefing/ 是一个不需要登录的公开概览页，和个性化首页分开：首页回答「现在适合我看什么」，简报只回答「过去 24 小时发生了什么」。

- **顶部**：北京时间日期和 24 小时窗口；三个数字分别是本期有新闻的事件数、重点条数（最多 3 条）和来源健康度（最近一次抓取未失败的活跃来源 / 活跃来源总数）。失败来源会单独提示，不混进「正常」。
- **列表**：按重要度 salience 从高到低取前 10 条，同分按首次出现时间倒序。前 3 条是完整卡片，其余是紧凑卡片；每条都有标题、摘要、报道数、原发域名数、重要度、最多 3 个原文链接和标签。标题点进事件详情，能看到全部报道。
- **口径**：只算至少有一篇非社区新闻的事件；只含 HN 等社区讨论的事件不进简报。超过 24 小时的事件也不进。页面不生成「为什么值得关注」这类编辑判断，只展示库里已有的标题、摘要、链接、标签和计算出的指标。
- **超出 10 条**：页面底部会写清「简报只列重要度最高的 10 条，共 N 条事件」，更多事件可回首页翻推荐页，或用搜索按关键词找。

对应代码在 core/views.py 的 briefing 视图、core/templates/core/briefing.html 和 core/templates/core/_brief_event.html；样式是 core/static/core/app.css 末尾的 .briefing-* / .brief-card 规则。

## 搜索、收藏与时间线筛选

三个轻量功能，都不引入新依赖：

- **搜索** `/search/?q=...`：只搜事件标题和摘要，不搜文章正文。中文按子串匹配，英文在 MySQL 的 `utf8mb4_unicode_ci` 下不区分大小写。每页 20 条，底部有页码，可以直接跳页。页码底层是 OFFSET；当前约 2.3k 个事件、页码深度很小，所以先以能跳页的体验为主。将来分片时按 ADR 0012 改成 `first_seen_at + id` 的游标分页。没有上全文索引：当前数据量 `icontains` 够用，等真慢了再换 MySQL FULLTEXT 或 Elasticsearch，那是第 9 周以后的事。
- **收藏**：登录后事件详情页有「收藏 / 取消收藏」按钮，`/me/bookmarks/` 看自己的列表。`Bookmark(user, event)` 有唯一约束，`created_at` 记录收藏时间。它和 `EventView` 分开：浏览是隐式信号（用来推断兴趣），收藏是用户的显式动作。只接受 POST；`next` 参数做同源校验，防止被人拿去做开放重定向。
- **时间线筛选**：`/timeline/?topic=ai`；专业筛选条正常显示。它只列「有已确认里程碑」的主题，不会给你一个点进去永远是空的标签。过滤在数据库里做，不把全部里程碑取回 Python 再筛。

收藏表是分片表，分片键是 `user_id`——「我的收藏」只落一个分片。这也是第 9 周分布式实验要量的查询之一。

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
    models.py        User / Category / Topic / Source / Event / Article / EventView / Bookmark
    admin.py         后台注册（人工标注就用这里）
    forms.py         注册表单（必须绑到自定义用户表）
    normalize.py     URL / 标题归一化，聚类的前置
    clustering.py    文章聚成事件、算重要度（字面 / 向量两种方法）
    embeddings.py    标题向量化，懒加载 bge-small-zh
    topics.py        事件 → 事件标签的关键词规则
    recommend.py     首页主栏排序、侧栏推断与随机内容
    management/commands/cluster_events.py  聚类命令
    management/commands/classify_topics.py 事件标签全量重算
    views.py         首页 / 搜索 / 时间线 / 详情 / 兴趣 / 收藏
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

## 安全：现在防住了什么，还缺什么

**SQL 注入**：全项目只用 Django ORM，没有 `.raw()`、`.extra()`、`RawSQL` 或 `cursor.execute()`；搜索的 `icontains` 由 ORM 参数化，用户输入不会被拼进 SQL。`tests/test_security.py` 用注入字符串搜一次，确认仍返回 200 且不泄露正常事件。

**XSS**：模板默认转义，全项目没有 `|safe`、`mark_safe` 或关闭 autoescape；标题里塞 `<script>` 的测试通过。**CSRF**：所有 POST 表单（登录、注册、收藏、退出、兴趣选择）都带 `{% csrf_token %}`；不带 token 的收藏 POST 返回 403。**点击劫持 / MIME 嗅探**：`XFrameOptionsMiddleware` 返回 `X-Frame-Options: DENY`，并带 `X-Content-Type-Options: nosniff`。**开放重定向**：收藏后的 `next` 参数用 `url_has_allowed_host_and_scheme` 做同源校验。

还没做，公开前必须补：登录限流与爆破防护、CSP/HSTS/HTTPS、生产环境的 `DEBUG=0` 和强 `SECRET_KEY`、依赖漏洞扫描、审计日志。当前 `DEBUG` 默认是 1，`SECRET_KEY` 有开发默认值，**只适合本地演示，不能直接暴露公网**。

## 文档索引

- docs/adr/0001-stack.md —— 为什么是这个技术栈，放弃了什么
- docs/adr/0002-sharding-readiness.md —— 为第 9 周分片准备的 8 条规则，红黄绿分级
- docs/adr/0003-embedding-clustering.md —— 为什么换成向量聚类，阈值从 0.85 调到 0.83 的过程
- docs/adr/0004-cluster-linkage-and-merge.md —— 质心稀释导致的漏判，成员链接 + 二次合并
- docs/adr/0005-personalized-home.md —— 为什么兴趣用 Topic 而不是 Category，为什么 v0 不上模型
- docs/adr/0006-multidimensional-topics.md —— 五维标签与每维限额（早期 9 个 AI 子标签，已被 0007 取代）
- docs/adr/0007-engineering-taxonomy.md —— 目标收窄为 AI + 18 个工科专业（安全、农业、交通运输暂不做），domain 硬闸门与来源频道证据
- docs/adr/0008-source-matrix.md —— 来源矩阵、语言元数据与每日上限，为什么先调来源而不是先换 embedding
- docs/adr/0009-cross-language-bridge.md —— 全量换 E5 为什么失败，以及只合 2 组的保守跨语言桥（旧指标见 0016）
- docs/adr/0010-milestone-corroboration.md —— 时间线从 0 到 6：多源印证作为第二种确认证据（后由 0013 扩到 8）
- docs/adr/0011-scheduled-fetch.md —— 定时抓取、按类型间隔、失败重试与来源健康告警
- docs/adr/0012-sharding-experiment.md —— 1000 万条合成事件的单机 vs 分片实验
- docs/adr/0013-publisher-domain-and-community.md —— 原发域名与社区帖：来源数不再等于渠道数
- docs/adr/0014-skipped-recycle-and-member-titles.md —— 831 篇回收池与成员标题只补 domain
- docs/adr/0015-event-granularity.md —— 同一事件=同一新闻由头；直接后果 72 小时内可并入，人物特写/评论不算
- docs/adr/0016-cross-language-relabel.md —— 40 对按 0015 重标：8 正/32 负，旧跨语言指标作废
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
