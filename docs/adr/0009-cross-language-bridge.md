# 0009 跨语言聚类：否决全量换 E5，改用高精确的保守桥

- 日期：2026-12-06
- 状态：已采纳（B-strict，手动命令）

## 背景

bge-small-zh 的单语聚类在 0.83 下可用，但跨语言簇为 0：同一件事的中英标题余弦约 0.36，不相关的约 0.22，差距只有 0.14。2026-12-06 已接入 5 个中文源（qbitai、ithome、leiphone、tmtpost、ifanr），中文文章从 51 篇增到 71 篇，但相对 2892 篇英文仍然很少。

为判断是否值得全量换多语模型，做了三组实验：

1. **40 对跨语言标注**（18 正例 / 22 负例，local/cross_labels.csv）和 80 对同语言标注；
2. **前缀对比**：multilingual-e5-small / e5-base 的 none / query: / passage: 三种用法，在 40 对上看 AUC、F1、precision≥0.95 时的 recall；
3. **全库 A 方案**：把 Article.embedding 全部换成 e5-base 的 none 或 passage 向量，用与线上相同的 member 单遍分配 + 二次合并，扫 0.80~0.89。

## 实验结论

### 前缀对比（40 对跨语言，18 正 22 负）

| 模型/前缀 | AUC | F1 | P | R | 阈值 | p95 recall |
|---|---|---|---|---|---|---|
| bge-small-zh none | .811 | .757 | .737 | .778 | .527 | .167 |
| e5-small none | .823 | .780 | .696 | .889 | .798 | .222 |
| e5-small passage | .859 | .800 | .727 | .889 | .815 | .556 |
| e5-base none | .823 | .732 | .652 | .833 | .782 | .500 |
| e5-base passage | **.843** | **.788** | **.867** | .722 | .822 | **.556** |

e5-base passage 的跨语言排序最好，但同语言 F1 从 .962（none）掉到 .911；40 对里只有 18 个正例，差异落在噪声内，不能只凭这张表换线上模型。

### 全库 A 方案：没有可用的单一阈值

e5-base none（created / attached / merged / events / max）：

- 0.80：99 / 2864 / 64 / 35 / 2906
- 0.83：449 / 2514 / 296 / 153 / 2798
- 0.85：1065 / 1898 / 500 / 565 / 2360
- 0.87：1986 / 977 / 480 / 1506 / 1259，跨语言正例 7/18、负例误并 7/22
- 0.89：2589 / 374 / 100 / 2489 / 38，同语言正例 50/51、负例误并 5/29，跨语言 0

e5-base passage：

- 0.80~0.85 同样把大量事件并成雪球（0.85 时最大簇 2824）
- 0.87：跨语言正例 16/18、负例误并 14/22
- 0.89：最大簇 1020，跨语言 0

E5 的各向异性使整体相似度基线偏高：低阈值雪球，高阈值跨语言全丢。**A 方案不可行**，不是阈值没调好。

### B-strict：互为最近邻 + 共享实体

保留 bge 0.83 的单语聚类，只做一条窄桥：

- 中英文章发布时间差 ≤ 7 天；
- e5-base passage 编码，余弦 ≥ 0.84；
- 两篇必须互为最近邻（避免一篇中文吸收多个英文事件）；
- 两边标题必须共享一个非通用英文实体/型号 token（OpenAI、Anthropic、MiniMax 等），挡掉 Grok/Groq、AI daily、AI Coding 这类纯语义假阳性。

在 71 篇中文、1043 篇候选英文上：

- 只产生 **2 对**：MiniMax M4（0.8887）、OpenAI/Anthropic 密码学声明（0.8770）；
- 2 个跨语言事件组，合并 2 个事件；
- 40 对标注上跨语言正例 3/18（两个中文重复稿使分组命中 3）、负例误并 0/22；
- 同语言指标完全不变：正例 45/51、负例误并 2/29、最大簇 5。

**这是高精确、低召回的保守桥**：能证明跨语言合并可行，但召回只有 16.7%，不能当主聚类，也不该自动跑进每日抓取。

## 决策

1. 不替换 bge-small-zh，不改线上 0.83 / member / 二次合并。
2. 新增 core/cross_language.py 与 manage.py merge_cross_language，手动运行；默认建议先跑 --dry-run 看对子，确认后再写库。
3. 合并时保留最早事件为 canonical，文章和 EventTopic 一起搬过去，再重算 salience；命令默认合并后重跑 classify_topics。
4. 不在 fetch_news 里自动调用：模型加载和 1043 篇编码约 2 分钟，且当前只合 2 组，收益不足以每天付这个成本。
5. 模型名可用 CROSS_LANGUAGE_MODEL 覆盖；E5 权重约 1.1 GB，未缓存时首次运行会下载。

## 代价与后续

- 只共享拉丁实体，中文音译（黄仁勋 / Jensen Huang）和纯中文实体对会漏；下一步可加中英实体别名词典，而不是继续降阈值。
- 2 组/71 篇中文说明当前跨语言语料仍然太少；扩中文源比调模型更有效。
- 40 对标注是我人工判定，存在循环论证风险；需要用户独立盲标 20 对复核。
- 若以后中文量上来，可把 e5 向量缓存到 Article.cross_embedding，把桥接做成增量；现在不做，避免为 2 组合并增加一列和迁移。

## 追加（2026-12-06）：中文扩到 141 篇，桥未重跑

- 补入新华网科技、科技日报后，中文源共 8 个，库内中文从 71 篇增到 141 篇（3143 篇的 4.5%）。
- 跨语言桥的 2 组结论仍是在 71 篇中文上得到的；新增的 70 篇中文尚未重跑 `merge_cross_language`，因此“召回 16.7%”不能直接套到当前语料。
- 决策不变：B-strict 仍是手动命令，不进每日抓取；先用新增中文重跑一次 dry-run，看是否出现新的高置信对，再决定是否扩标注集。

## 复现

    DB_ENGINE=sqlite HF_HUB_OFFLINE=1 uv run python manage.py merge_cross_language --dry-run
    DB_ENGINE=sqlite HF_HUB_OFFLINE=1 uv run python manage.py merge_cross_language
    uv run pytest -q tests/test_cross_language.py

相关实验脚本在 local/（gitignored）：compare_models.py、trial_clustering.py、cross_bridge_sim.py、cross_bridge_mutual.py、cross_bridge_entity.py。
