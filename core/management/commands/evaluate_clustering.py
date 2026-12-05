"""聚类评估：把"合并率"这种自嗨指标，换成可解释的精确率/召回率。

聚类没有标准答案。未标注时说"合并率从 1.5% 升到 2.1%"既可能是进步，也可能是
把不相干的文章糊在一起——只有人对着成对标题回一句"是不是同一件事"，才能算出
精确率。抽样的目的不是省事，是让几十条标注代替十几万对的全量比对。

三个模式：

    # 1. 诊断：重建聚类，打印簇规模、来源覆盖、改写合并等无标注指标
    uv run python manage.py evaluate_clustering --mode diagnostics --method embedding

    # 2. 出题：抽一份待标注队列，Excel 直接打开，label 列填 1（同一件事）/ 0（不是）
    uv run python manage.py evaluate_clustering --mode queue --size 80

    # 3. 判卷：读回填好的 CSV，算两种方法的 P/R/F1 和阈值扫描
    uv run python manage.py evaluate_clustering --mode score

注意：diagnostics 会重建事件表，里程碑状态会丢，回放要重跑一遍。
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

import numpy as np
from django.core.management.base import BaseCommand
from django.db.models import Count

from core import clustering, embeddings
from core.models import Article, Event
from core.normalize import jaccard, title_tokens

DEFAULT_QUEUE = "local/label_pairs.csv"


def cosine(right: Article, left: Article) -> float:
    a = embeddings.from_bytes(right.embedding)
    b = embeddings.from_bytes(left.embedding)
    na, nb = float((a * a).sum() ** 0.5), float((b * b).sum() ** 0.5)
    if na == 0 or nb == 0:
        return 0.0
    return float((a * b).sum() / (na * nb))


def confusion(rows: list[dict], key: str, threshold: float) -> dict:
    """rows 里每行要有 key 列的分数和 label 列（"1" / "0"，空表示未标注）。"""
    pairs = []
    for row in rows:
        if str(row.get("label", "")).strip() == "":
            continue
        pairs.append((float(row[key]) >= threshold, str(row["label"]).strip() == "1"))
    return confusion_from_pairs(pairs)


def confusion_from_pairs(pairs: list[tuple[bool, bool]]) -> dict:
    """pairs 是 (预测同一件事, 实际同一件事)，和阈值扫描共用同一套指标计算。"""
    tp = fp = fn = tn = 0
    for predicted, actual in pairs:
        if predicted and actual:
            tp += 1
        elif predicted and not actual:
            fp += 1
        elif not predicted and actual:
            fn += 1
        else:
            tn += 1

    def ratio(num: int, den: int) -> float:
        return num / den if den else 0.0

    precision = ratio(tp, tp + fp)
    recall = ratio(tp, tp + fn)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": ratio(2 * precision * recall, precision + recall),
        "accuracy": ratio(tp + tn, tp + fp + fn + tn),
    }


def has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text)


class Command(BaseCommand):
    help = "聚类评估：诊断 / 生成人工标注队列 / 计算精确率召回率"

    def add_arguments(self, parser):
        parser.add_argument(
            "--mode", choices=["diagnostics", "queue", "score"], default="diagnostics"
        )
        parser.add_argument("--method", choices=["auto", "jaccard", "embedding"], default="auto")
        parser.add_argument("--threshold", type=float, default=None)
        parser.add_argument("--size", type=int, default=80, help="队列里抽多少对")
        parser.add_argument("--seed", type=int, default=20261205, help="随机种子，保证可复现")
        parser.add_argument("--out", default=DEFAULT_QUEUE, help="队列/标注文件路径")
        parser.add_argument(
            "--labels",
            default="",
            help="单独存放的标注结果 CSV（pair,label）；队列文件可以保持空白、随时重抽",
        )
        parser.add_argument(
            "--linkage",
            choices=list(clustering.LINKAGES),
            default=clustering.DEFAULT_LINKAGE,
            help="和事件比相似度时比质心还是最近的成员",
        )
        parser.add_argument("--restore", default="auto", help="诊断后恢复哪种聚类")

    def handle(self, *args, **options):
        mode = options["mode"]
        if mode == "diagnostics":
            self._diagnostics(options)
        elif mode == "queue":
            self._queue(options)
        else:
            self._score(options)

    # ---------- 诊断：不需要人工标注 ----------

    def _diagnostics(self, options):
        method = clustering.resolve_method(options["method"])
        linkage = options["linkage"]
        created, attached, merged = clustering.rebuild(
            threshold=options["threshold"], method=method, linkage=linkage
        )
        total = created + attached
        self.stdout.write(
            f"[{method}/{linkage}] 事件 {created - merged} 个，归并 {attached} 篇（合并率 "
            f"{attached / total:.2%}，二次合并 {merged} 个事件）"
            if total
            else f"[{method}] 空库"
        )

        events = list(
            Event.objects.annotate(
                n=Count("articles"), s=Count("articles__source", distinct=True)
            )
        )
        sizes = [event.n for event in events]
        buckets = {"1": 0, "2": 0, "3-5": 0, "6-10": 0, ">10": 0}
        for size in sizes:
            if size == 1:
                key = "1"
            elif size == 2:
                key = "2"
            elif size <= 5:
                key = "3-5"
            elif size <= 10:
                key = "6-10"
            else:
                key = ">10"
            buckets[key] += 1
        self.stdout.write(f"  簇规模分布 {buckets}，最大簇 {max(sizes) if sizes else 0}")
        self.stdout.write(f"  有 ≥2 个来源的簇 {sum(1 for e in events if e.s >= 2)} 个")
        self.stdout.write(f"  跨语言的簇 {sum(1 for e in events if self._is_cross_language(e))} 个")

        rewrites = 0
        for event in events:
            if event.n < 2:
                continue
            titles = {article.title.strip() for article in event.articles.all()}
            if len(titles) > 1:
                rewrites += 1
        self.stdout.write(f"  合并了改写标题（不是完全同名）的簇 {rewrites} 个")

        restore = options["restore"]
        if restore != "none":
            target = clustering.resolve_method(restore)
            if target != method:
                recreated, reattached, remerged = clustering.rebuild(
                    method=target, linkage=linkage
                )
                self.stdout.write(
                    f"[restore:{target}] 事件 {recreated - remerged} 个，归并 {reattached} 篇"
                )

    def _is_cross_language(self, event) -> bool:
        flags = {has_cjk(article.title) for article in event.articles.all()}
        return len(flags) > 1

    # ---------- 队列：分层抽样，让人工标注的每一条都有信息量 ----------

    def _queue(self, options):
        rng = random.Random(options["seed"])
        size = options["size"]
        articles = list(Article.objects.select_related("source"))
        if not articles:
            self.stderr.write("库里没有文章")
            return
        by_event: dict[int, list[Article]] = {}
        for article in articles:
            by_event.setdefault(article.event_id, []).append(article)

        rows: list[dict] = []
        seen: set[tuple[int, int]] = set()
        half = size // 2

        # 1) 当前聚类判成同一件事的文章对：验证它是不是对的（测精确率的主力）
        groups = [members for members in by_event.values() if len(members) >= 2]
        rng.shuffle(groups)
        for members in groups[:half]:
            pair = rng.sample(members, 2)
            key = (min(pair[0].pk, pair[1].pk), max(pair[0].pk, pair[1].pk))
            if key in seen:
                continue
            seen.add(key)
            rows.append(self._row(pair, "same-cluster"))

        # 2) 刻意多抽"擦边对"，随机对几乎都是容易分对的，标了也没有信息量：
        #    0.78~0.85 是阈值下方最容易误判的区间，≥0.85 但被聚类判成不同事件的是真误判候选。
        marked = [article for article in articles if article.embedding]
        if marked:
            matrix = np.vstack([embeddings.from_bytes(a.embedding) for a in marked])
            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            matrix = matrix / np.maximum(norms, 1e-9)
            near: list[tuple[Article, Article]] = []
            above: list[tuple[Article, Article]] = []
            target_near, target_above = size * 3 // 10, size // 10
            # 随机乱抽命中"擦边对"的概率极低，改成以每篇文章为锚点扫它的最近邻
            anchors = list(range(len(marked)))
            rng.shuffle(anchors)
            for i in anchors:
                if len(near) >= target_near and len(above) >= target_above:
                    break
                left = marked[i]
                sims = matrix @ matrix[i]
                for j in np.argsort(-sims)[:20]:
                    j = int(j)
                    if i == j:
                        continue
                    right = marked[j]
                    if left.event_id == right.event_id:
                        continue
                    gap = abs((left.published_at - right.published_at).total_seconds())
                    if gap > 72 * 3600:
                        continue
                    score = float(sims[j])
                    key = (min(left.pk, right.pk), max(left.pk, right.pk))
                    if key in seen:
                        continue
                    if 0.78 <= score < 0.85 and len(near) < target_near:
                        near.append((left, right))
                    elif score >= 0.85 and len(above) < target_above:
                        above.append((left, right))
                    else:
                        continue
                    seen.add(key)
                    if len(near) >= target_near and len(above) >= target_above:
                        break
            rows += [self._row(pair, "near-miss") for pair in near]
            rows += [self._row(pair, "above-threshold-diff-event") for pair in above]

        # 3) 随机对照补满
        while len(rows) < size:
            left, right = rng.sample(articles, 2)
            if left.event_id == right.event_id:
                continue
            key = (min(left.pk, right.pk), max(left.pk, right.pk))
            if key in seen:
                continue
            seen.add(key)
            rows.append(self._row((left, right), "random"))

        path = Path(options["out"])
        path.parent.mkdir(parents=True, exist_ok=True)
        fields = [
            "pair", "origin", "a_id", "a_title", "a_source", "b_id", "b_title",
            "b_source", "jaccard", "cosine", "label",
        ]
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for index, row in enumerate(rows, start=1):
                row["pair"] = index
                writer.writerow(row)
        self.stdout.write(f"已写出 {len(rows)} 对到 {path}（label 列留空，人工填 1 / 0）")

    def _row(self, pair, origin: str) -> dict:
        left, right = pair
        score = ""
        if left.embedding and right.embedding:
            score = round(cosine(left, right), 4)
        return {
            "origin": origin,
            "a_id": left.pk,
            "a_title": left.title,
            "a_source": left.source.slug,
            "b_id": right.pk,
            "b_title": right.title,
            "b_source": right.source.slug,
            "jaccard": round(jaccard(title_tokens(left.title), title_tokens(right.title)), 4),
            "cosine": score,
            "label": "",
        }

    # ---------- 判卷 ----------

    def _score(self, options):
        path = Path(options["out"])
        if not path.exists():
            self.stderr.write(f"找不到标注文件 {path}，先跑 --mode queue")
            return
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

        # 标注可以单独存：队列每次重抽都换，人工标注不该跟着丢
        if options["labels"]:
            labels_path = Path(options["labels"])
            if not labels_path.exists():
                self.stderr.write(f"找不到标注文件 {labels_path}")
                return
            with labels_path.open(encoding="utf-8-sig", newline="") as handle:
                marks = {
                    str(line["pair"]).strip(): str(line["label"]).strip()
                    for line in csv.DictReader(handle)
                }
            for row in rows:
                if str(row["pair"]).strip() in marks:
                    row["label"] = marks[str(row["pair"]).strip()]

        rows = [row for row in rows if str(row.get("label", "")).strip()]

        if not rows:
            self.stderr.write("标注列还是空的：把 1（同一件事）/ 0（不是）填进 label 列再跑")
            return

        positives = sum(1 for row in rows if str(row["label"]).strip() == "1")
        self.stdout.write(
            f"已标注 {len(rows)} 对，其中同一件事 {positives} 对、不是 {len(rows) - positives} 对"
        )
        self.stdout.write("")

        for name, key, threshold in (
            ("jaccard", "jaccard", clustering.DEFAULT_THRESHOLD),
            ("embedding", "cosine", clustering.DEFAULT_EMBEDDING_THRESHOLD),
        ):
            usable = [row for row in rows if row.get(key, "") != ""]
            if not usable:
                continue
            result = confusion(usable, key, threshold)
            self.stdout.write(
                f"[{name} @ {threshold}] P={result['precision']:.2f} "
                f"R={result['recall']:.2f} F1={result['f1']:.2f} "
                f"acc={result['accuracy']:.2f}  "
                f"(TP={result['tp']} FP={result['fp']} FN={result['fn']} TN={result['tn']})"
            )

        self.stdout.write("")
        self.stdout.write("阈值扫描（F1 最高者不一定就是该选的，还要看误并的代价）：")
        for name, key, span in (
            ("jaccard", "jaccard", (0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6)),
            ("embedding", "cosine", (0.7, 0.75, 0.8, 0.85, 0.9, 0.95)),
        ):
            usable = [row for row in rows if row.get(key, "") != ""]
            if not usable:
                continue
            cells = []
            for threshold in span:
                result = confusion(usable, key, threshold)
                cells.append(
                    f"{threshold:.2f}: P={result['precision']:.2f} R={result['recall']:.2f} "
                    f"F1={result['f1']:.2f}"
                )
            self.stdout.write(f"  {name}  " + " | ".join(cells))

        # 端到端：不看两两余弦，直接看库里这两篇现在是不是同一个事件
        ids = {int(row["a_id"]) for row in rows} | {int(row["b_id"]) for row in rows}
        by_id = dict(Article.objects.filter(pk__in=ids).values_list("pk", "event_id"))
        if len(by_id) == len(ids):
            pairs = []
            for row in rows:
                left_event = by_id[int(row["a_id"])]
                right_event = by_id[int(row["b_id"])]
                pairs.append(
                    (
                        left_event is not None and left_event == right_event,
                        str(row["label"]).strip() == "1",
                    )
                )
            result = confusion_from_pairs(pairs)
            self.stdout.write("")
            self.stdout.write(
                f"[聚类结果（当前库）] P={result['precision']:.2f} "
                f"R={result['recall']:.2f} F1={result['f1']:.2f} "
                f"acc={result['accuracy']:.2f}  "
                f"(TP={result['tp']} FP={result['fp']} FN={result['fn']} TN={result['tn']})"
            )

        same = [float(row["cosine"]) for row in rows if row.get("cosine") and row["label"] == "1"]
        diff = [float(row["cosine"]) for row in rows if row.get("cosine") and row["label"] == "0"]
        if same and diff:
            self.stdout.write("")
            self.stdout.write(
                f"  余弦可分性：同一件事均值 {sum(same) / len(same):.3f}（n={len(same)}），"
                f"不同事件均值 {sum(diff) / len(diff):.3f}（n={len(diff)}）"
            )
