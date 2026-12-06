# 0013 原发域名与社区帖：来源数不再等于渠道数

- 日期：2026-12-06
- 状态：已采纳
- 相关：ADR 0008（来源矩阵）、ADR 0010（里程碑印证）

## 背景

项目里一直用 `Article.source` 数“独立来源”，但这个口径把两件不同的事混在一起：

- Hacker News 是发现层，不是原发媒体。同一篇 nytimes.com 报道可以同时以 HN 和 TechCrunch 两条记录进库，按 `source_id` 会算成两个来源；
- Show HN / Ask HN / Tell HN 以及落到 `news.ycombinator.com/item?id=...` 的讨论页是社区内容，不是新闻报道，但它们仍然占文章数、事件数和里程碑判定。

2026-12-06 的库是 3196 篇文章、2275 个事件；HN 有 2393 篇（74.9%）。如果不拆开渠道和原发域名，来源偏科的讨论只能停留在“HN 太多”，无法回答“到底有多少家原发媒体在报道”。

## 决策

1. `Article` 增加两个字段：
   - `publisher_domain = CharField(max_length=255, blank=True, db_index=True)`：从 `Article.url` 的 host 提取，转小写、去 `www.` 和末尾点、去端口，解析失败留空；
   - `is_community = BooleanField(default=False, db_index=True)`：只有 HN 来源才可能为真，判定为标题匹配 `^(show|ask|tell)\s+hn\b`，或 URL 的域名是 `news.ycombinator.com`。
2. `Article.save()` 在新增时自动补这两个字段；`ingest_items()` 入库时也显式写入，避免依赖 save 的副作用。新增字段的迁移是 `core/migrations/0009_article_publisher_domain_article_is_community.py`，回填 3196 篇并按新口径重算所有事件的 salience。
3. 所有“来源数”改成“非社区原发域名数”：
   - 首页、时间线、事件详情的 `source_count` / “原发域名”；
   - `refresh_salience()` 的独立来源项；
   - 里程碑候选的 `source_count`、`_has_follow_up()`、`_has_independent_sources()`；
   - 统计命令 `source_report` 的域名榜和语言占比。
   同一域名被多个渠道转发只算一个；社区帖不参与任何计数。
4. 社区帖保留，不删除。只含社区帖的事件仍然可以按 ID 打开详情，但不出现在首页、时间线和“全球事件”统计里；详情页单列“社区讨论”。事件详情里聚合来源显示 `via HN · nytimes.com`，非聚合来源显示来源名。
5. 不重跑聚类。文章和事件的关系不变，改的是计数、salience 和里程碑口径；这样迁移可以回滚，也不会把 831 篇 `cluster_skip` 文章重新拉回来。

## 结果（2026-12-06）

迁移后 SQLite 与 MySQL 的计数一致：

- 文章 3196：新闻 2618 / 社区 578（578 全部来自 HN）；
- 事件 2273：至少 1 篇新闻的可见事件 1945，只含社区帖 328；
- HN 渠道 2393 = 新闻 1815 + 社区 578；HN 占全部文章 74.9%，但只占新闻 69.3%；
- 中文新闻 194 / 2618 = 7.4%（按全部文章算是 6.1%，容易把社区帖算进分母）；
- 标签 3094：domain 2489（AI 2039、工科 450）、event 161、region 74、org 370；无 AI 标签 234；
- 里程碑回放：合并前 19 个候选、10 个确认；把 3 条同一场加州起诉 OpenAI 的重复事件人工合并为 1 条后重跑，共标候选 17 个、**8 条 confirmed**、仍在候选 5 个、降级 4 个，事件 2273，`event_topics` 3094。

复现命令：

```bash
DB_ENGINE=sqlite uv run python manage.py migrate
DB_ENGINE=sqlite uv run python manage.py source_report
DB_ENGINE=sqlite uv run python manage.py backfill --skip-fetch --days 40 --method embedding
```

## 代价与边界

- `publisher_domain` 是 URL host，不是法律意义上的出版方。同一集团的不同域名仍可能被算成两个独立来源；同一域名下的转载/聚合也可能被算成一个，精确的“原发”需要文章级元数据或人工标注。
- `is_community` 目前只针对 HN。其他聚合源如果也有社区内容，需要各自补规则，不能假设所有 aggregator 都一样。
- 语言占比现在只算新闻；这会改变和旧报告的可比性，引用旧数字时必须说明是“全部文章”还是“新闻”口径。
- 迁移重算了 salience，因此历史事件的排序会和旧截图不同；这是有意的口径变更，不是随机波动。
- 社区帖仍占数据库体积，且只含社区帖的事件仍可按 ID 访问；如果以后要彻底从事件层剥离，需要另做数据迁移。
- 人工合并重复事件不在自动流水线里。加州诉讼的 3 条事件是靠事件标题和同一天时间窗识别的，后续仍需要实体级去重或审核队列。

## 验证

- `uv run ruff check .` 通过；
- `uv run python manage.py makemigrations --check --dry-run` 无变更；
- 全量 `pytest`：SQLite 145 passed；MySQL 145 passed；
- 覆盖域名归一、HN 社区判定、入库字段、首页/详情域名计数、社区帖不候选、同域名不算独立来源；
- SQLite 与 MySQL 均成功应用 0009。
