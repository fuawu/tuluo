# 0014 跳过文章回收池与成员标题证据

- 日期：2026-12-06
- 状态：已采纳

## 背景

2026-12-06 库里有 831 篇 `cluster_skip=True` 的文章。它们原来属于没有命中任何标签的事件，事件被 `purge_untagged_events` 删除后，文章保留但不再参与聚类。

用户要求把这批文章重新过一遍分类/聚类，看能不能救回内容。先做了两项实测：

1. 只按每篇自己的标题、摘要和来源频道调用 `topics_for_event`，831 篇里只有 3 篇能命中标签：爱范儿「面壁智能周树峰：密度定律…」、TechCrunch「Jensen Huang’s affair…」、TechCrunch「Crusoe sells troubled Wyoming data center…」。
2. 来源分布高度偏 HN：hackernews 681 篇，其余是 stdaily 16、chinastarmarket 15、mydrivers 14、miit 11、qbitai 10、mit-engineering 10 等；语言 en 734 / zh 97。681 篇 HN 里大量是 Qwen 4、RAG vs MCP、Inference Engineering 这类标题，现有词表没有命中；也有游戏、八卦、生活噪声。

结论：把 831 篇原样放回，绝大部分会再次变成无标签事件，不能直接增加时间线内容。

## 决策

1. **不自动全量回收**。新增管理命令 `recycle_skipped_articles`，默认 dry-run：在事务里完整跑一遍“放回 → 聚类 → 分类 → 删除仍无标签的事件 → 重新跳过”，最后回滚，只打印会发生的数字；加 `--apply` 才写库。支持 `--source`、`--limit`、`--method`。
2. **分类器允许成员标题补专业证据，但只补 domain**。`topics_for_event(title, summary, source_slugs, extra_titles)` 对每个额外标题只提取 domain 规则；event / region / org 仍然只看事件标题。原因是事件标题可能是「AitherOS Stack and Mesh」这种泛标题，而成员标题里有「OpenAI ships GPT-5」；但反过来让成员标题决定“产品发布/IPO”会把不同文章的事件类型混进同一个事件。
3. **回收池保留为显式审计工具，不接入调度器**。调度器每轮自动跑回收会反复创建/删除事件，代价大且结果不稳定；需要时手动跑 dry-run 看数字。

## 结果

- dry-run 与 `--apply` 都是：831 篇放回，新建 814 个事件、归并 17 篇；删除 814 个无标签事件，重新跳过 830 篇；保留 1 个有标签事件，回收 1 篇文章。
- 回收后库里 3248 篇文章、2324 个事件、830 篇 `cluster_skip`；1 篇被救回。
- 成员标题证据上线后重算 2324 个事件：3170 个标签、2305 个事件有标签（99.2%），仍有 19 个无标签事件。19 个是这一轮新抓的 51 个事件里留下的，数量小，先保留观察，不自动删。
- 这个结果说明回收池的主要价值不是“救内容”，而是“证明剩下的是噪声”：830/831 确实没有可挂靠的有标签事件。

## 代价

- 全量回收一次要完整跑 embedding 聚类和全库分类，约数分钟；dry-run 也会真实计算，只是最后回滚。
- 成员标题补 domain 会提高召回，但也可能让一个泛标题事件因为某篇成员文章提到“AI”而拿到 AI 标签；只影响 domain，不影响事件类型/地区/组织，且 domain 上限仍是 4 个。
- 19 个无标签事件没有自动清理；如果后续持续增加，再跑 `purge_untagged_events`。

## 验证

- `tests/test_recycle.py`：dry-run 回滚、`--apply` 后文章挂到有标签事件且不重新跳过。
- `tests/test_topics.py`：成员标题只补 domain，不补 event 类型。
- SQLite 与 MySQL 8.4（3310）全量 pytest 通过；ruff、`manage.py check`、`makemigrations --check` 通过。

## 复现

```bash
uv run python manage.py recycle_skipped_articles                 # dry-run
uv run python manage.py recycle_skipped_articles --apply         # 真跑
uv run python manage.py recycle_skipped_articles --source hackernews --limit 100
uv run python manage.py classify_topics                          # 只重算标签
```
