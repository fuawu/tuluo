# 0011 定时抓取、按类型间隔与来源健康

- 日期：2026-12-06
- 状态：已采纳

## 背景

到 2026-12-06，项目已有 45 个来源（34 个英文 + 11 个中文），每日上限和失败状态都记在 `Source` 行上，但抓取只能手动跑 `fetch_news`。这带来两个问题：

1. **没有节奏**：所有源要么一起抓，要么不抓；聚合源和官方新闻室更新频率不同，用同一个频率会浪费请求。
2. **失败不可见**：一个源连续失败，只有下一次手动抓取才会在终端看到；`source_report` 也只有一行状态，没有结构告警。

`pyproject.toml` 早就声明了 `apscheduler>=3.10,<4`，ADR 0001 也选了 APScheduler（进程内），但仓库里一直没有实际调用。

## 决策

1. **用 APScheduler 的 `BlockingScheduler` 做独立管理命令**，不把调度塞进 Django 进程。命令是 `run_scheduler`，默认每 30 分钟检查一次；`--once` 只跑一轮后退出，方便 Windows 任务计划程序或 CI 调用。
2. **按来源类型决定检查间隔**，不做一个全局固定频率：
   - `aggregator`（Hacker News、ScienceDaily 等）：60 分钟；
   - `media`（TechCrunch、中文媒体等）：120 分钟；
   - `official`（公司新闻室、政府/机构）：240 分钟；
   - arXiv 单独覆盖为 360 分钟。
   具体值在 `ingest/sources/meta.py` 的 `KIND_INTERVAL_MINUTES`，单个源可以在 `SOURCE_META` 里写 `interval_minutes` 覆盖。
3. **到期判断不新增字段**：`ingest.pipeline.is_due(source, slug)` 比较 `last_fetched_at + 间隔` 和当前时间；没有 Source 行或没抓过的源立即到期。失败源只等 15 分钟就重试，避免一次网络抖动让源停一整天。
4. **每日额度用尽时记 `capped`**：`ingest()` 在 `_daily_remaining(source) <= 0` 时写 `last_status="capped"` 并直接返回，不再发网络请求。`capped` 是当天的正常状态，不是故障；第二天额度恢复后会被重新抓取。
5. **没有新文章就不重算**：`fetch_news` 记录本轮新增数；如果新增为 0，且没有 `event__isnull=True, cluster_skip=False` 的待聚类文章，就跳过 `cluster_articles` 和 `classify_topics`。这避免调度器每 30 分钟对 2275 个事件做一次全量标签重算。
6. **来源报告补结构视图**：`source_report` 增加抓取间隔列、按 kind 汇总、健康状态（ok / failed / capped / never）和三条告警：单源占比 >50%、中文占比 <10%、存在失败或从未抓取的源。
7. **每轮抓取后复核时间线**：`run_scheduler` 在 `fetch_news` 成功后调用 `mark_milestones`。这样满 7 天的候选不需要人再手动跑命令，下一次 30 分钟检查就会确认或降级；`fetch_news` 内部因无新文章跳过聚类时，这一步仍然执行。

## 后果

- 不需要数据库迁移：间隔由代码和 `SOURCE_META` 决定，状态复用现有字段。
- `last_fetched_at` 现在表示“最近一次尝试”，不保证成功；要看成功与否必须同时看 `last_status`。
- 调度器是单进程内的单实例；没有跨机器锁。两个调度器同时跑不会产生重复文章（入库幂等），但会重复发请求，所以部署时只开一个。
- 定时器只改变增量，不会把 Hacker News 已有的 2393 篇历史文章变少。判断来源结构是否改善，仍然要连续抓几天后看 `source_report`。
- 报告里的 `never` 只表示没有“增量抓取记录”，不等于没有文章：回放历史走 `ingest_items`，不会写 `last_fetched_at`。第一次完整调度会把这些源补上状态。
- 失败重试 15 分钟是固定值；如果以后有按来源区分的重试策略，再把它挪进 `SOURCE_META`。

## 验证

- `tests/test_ingest.py` 覆盖按 kind 的默认间隔、SOURCE_META 覆盖、成功源等待完整间隔、失败源 15 分钟重试、`capped` 状态，以及 `fetch_news --due` 的跳过与抓取；`tests/test_scheduler.py` 覆盖 `--once` 是否把参数正确交给 `fetch_news`，以及抓取成功后是否继续调用 `mark_milestones`。
- 同一组测试在 SQLite 和 MySQL 8.4（3310 端口）上通过；全量 `ruff`、`manage.py check`、`makemigrations --check` 通过。
- 真实单源验证：`run_scheduler --once --source sciencedaily-robotics --limit 2` 返回“新增 0 条，已存在 2 条”，随后因无新文章跳过聚类和标签重算；再跑同一命令输出“未到抓取时间，跳过”。SQLite 与 MySQL 各验证一次。
- 当前 `source_report`：45 个来源按类型为 aggregator 5 / media 22 / official 18，健康状态 ok 14 / failed 0 / capped 31 / never 0；告警为 HN 渠道占新闻 68.0%、中文新闻 9.1%，没有失败或从未抓取的源。

## 复现

```bash
uv run python manage.py fetch_news --due          # 手动跑一轮到期来源
uv run python manage.py run_scheduler --once      # 调度器的一轮，适合计划任务
uv run python manage.py run_scheduler             # 常驻，默认 30 分钟检查一次
uv run python manage.py source_report             # 看间隔、健康状态与结构告警
```

定时器默认用 SQLite；要用 MySQL，先按 README 的 `DB_ENGINE=mysql` 环境变量启动，再执行同样的命令。
