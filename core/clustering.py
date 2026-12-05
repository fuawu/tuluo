"""文章 -> 事件聚类。

一件真正发生的事，会被好几家媒体各写一篇。所以时间线的单位是"事件"，
不是"文章"。这个模块负责把报道同一件事的文章归到一起。

两种做法，可以随时切：

- jaccard（v0，基线）：标题切成 token（中文二元组），算集合交集。
  好处是零依赖、可解释；坏处是只会比字面，跨语言、换说法就失效。
- embedding：标题编码成向量，算余弦相似度。同一个事件换种语言写，向量
  依然接近。模型见 core/embeddings.py。

默认 auto：装得上向量模型就用 embedding，装不上就退回 jaccard。**保留基线
不是怀旧**——没有基线的数字，说"我用了 embedding"没有任何意义，报告里要写
的是"合并率从 1.4% 到 X%"。同一个回放脚本跑两遍，就是对照实验。
"""

from __future__ import annotations

import math
from datetime import timedelta

import numpy as np
from django.db import transaction

from . import embeddings
from .models import Article, Category, Event
from .normalize import clean_title, jaccard, title_tokens

# 同一件事的多篇报道，发布时间一般不会差超过三天。
DEFAULT_WINDOW_HOURS = 72
# Jaccard 的阈值靠人工标定：先在真实数据上看聚类结果，再调这个数。
DEFAULT_THRESHOLD = 0.45
# 余弦阈值必须实测，不能照搬 Jaccard 的 0.45。bge-small-zh 上扫过 0.72/0.80/0.85/0.90：
# 0.72 把"Show HN:"开头的文章全糊进一个 106 篇的雪球；0.85 才只剩真正同一件事
# （同一场停飞、同一条禁令的不同写法）。这是标定结果，不是拍脑袋。
DEFAULT_EMBEDDING_THRESHOLD = 0.85
DEFAULT_CATEGORY_SLUG = "ai"
DEFAULT_METHOD = "auto"


def default_category() -> Category:
    """v0 还没有分类器，所有事件先挂在同一个主题下。"""
    category, _ = Category.objects.get_or_create(
        slug=DEFAULT_CATEGORY_SLUG, defaults={"name": "AI"}
    )
    return category


def resolve_method(method: str = DEFAULT_METHOD) -> str:
    if method == "auto":
        return "embedding" if embeddings.available() else "jaccard"
    if method not in {"jaccard", "embedding"}:
        raise ValueError(f"未知聚类方法 {method}，可选 jaccard / embedding / auto")
    return method


def _vectors_by_article_id() -> dict[int, np.ndarray]:
    vectors: dict[int, np.ndarray] = {}
    rows = Article.objects.exclude(embedding=None).values_list("pk", "embedding")
    for pk, raw in rows:
        vectors[pk] = embeddings.from_bytes(raw)
    return vectors


def _ensure_vectors(articles: list[Article], vectors: dict[int, np.ndarray]) -> None:
    """缺向量的补算并写回库。批量编码一次，比逐条快一个数量级。"""
    missing = [article for article in articles if article.pk not in vectors]
    if not missing:
        return
    encoded = embeddings.encode([clean_title(article.title) for article in missing])
    for article, vector in zip(missing, encoded, strict=True):
        article.embedding = embeddings.to_bytes(vector)
        article.save(update_fields=["embedding"])
        vectors[article.pk] = vector


def _event_vector(event: Event, vectors: dict[int, np.ndarray]) -> np.ndarray | None:
    members = [vectors[item.pk] for item in event.articles.all() if item.pk in vectors]
    if not members:
        return None
    return np.mean(members, axis=0)


def _cosine(left: np.ndarray, right: np.ndarray) -> float:
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    if denominator == 0:
        return 0.0
    return float(np.dot(left, right) / denominator)


def _match_event(
    article: Article,
    window_hours: int,
    threshold: float,
    method: str,
    vectors: dict[int, np.ndarray],
) -> Event | None:
    """在时间窗内找与这篇文章最像的事件。"""
    lower = article.published_at - timedelta(hours=window_hours)
    upper = article.published_at + timedelta(hours=window_hours)
    candidates = Event.objects.filter(
        first_seen_at__gte=lower, first_seen_at__lte=upper
    ).prefetch_related("articles")

    best: Event | None = None
    best_score = threshold

    if method == "embedding":
        article_vector = vectors[article.pk]
        for event in candidates:
            event_vector = _event_vector(event, vectors)
            if event_vector is None:
                continue
            score = _cosine(article_vector, event_vector)
            if score >= best_score:
                best, best_score = event, score
        return best

    tokens = title_tokens(article.title)
    for event in candidates:
        for member in event.articles.all():
            score = jaccard(tokens, title_tokens(member.title))
            if score >= best_score:
                best, best_score = event, score
    return best


def refresh_salience(event: Event) -> float:
    """重算一个事件的重要度。

    公式（v0）：log(1 + 各来源权重之和) + 0.5 * log(1 + 独立来源数)。
    - 权重和：官方一手 1.0 > 一线媒体 0.7 > 聚合 0.3
    - 独立来源数：三家媒体都报了，比一家媒体刷三篇更可信

    时间衰减 exp(-dt/48h) 暂时不加：时间线本来就按 first_seen_at 排序，
    加了反而让同一页上的分数不可比。等做"当日 TOP N"时再引入。
    """
    articles = list(event.articles.select_related("source"))
    if not articles:
        event.salience = 0.0
        event.save(update_fields=["salience"])
        return 0.0

    weight_sum = sum(article.source.weight for article in articles)
    source_count = len({article.source_id for article in articles})
    score = math.log(1 + weight_sum) + 0.5 * math.log(1 + source_count)
    event.salience = round(score, 4)
    event.save(update_fields=["salience"])
    return event.salience


@transaction.atomic
def cluster_articles(
    window_hours: int = DEFAULT_WINDOW_HOURS,
    threshold: float | None = None,
    method: str = DEFAULT_METHOD,
) -> tuple[int, int]:
    """把还没有归属事件的文章聚起来，返回 (新建事件数, 归并到已有事件数)。"""
    method = resolve_method(method)
    if threshold is None:
        threshold = (
            DEFAULT_EMBEDDING_THRESHOLD if method == "embedding" else DEFAULT_THRESHOLD
        )

    category = default_category()
    created = attached = 0
    touched: list[Event] = []
    vectors = _vectors_by_article_id() if method == "embedding" else {}

    pending = list(
        Article.objects.filter(event__isnull=True)
        .select_related("source")
        .order_by("published_at", "id")
    )
    if method == "embedding":
        _ensure_vectors(pending, vectors)

    for article in pending:
        event = _match_event(article, window_hours, threshold, method, vectors)
        if event is None:
            event = Event.objects.create(
                title=article.title,
                summary=article.excerpt[:500],
                category=category,
                first_seen_at=article.published_at,
            )
            created += 1
        else:
            attached += 1
            if article.published_at < event.first_seen_at:
                event.first_seen_at = article.published_at
                event.save(update_fields=["first_seen_at"])
        article.event = event
        article.save(update_fields=["event"])
        touched.append(event)

    for event in {event.pk: event for event in touched}.values():
        refresh_salience(event)
    return created, attached


def rebuild(
    threshold: float | None = None, method: str = DEFAULT_METHOD
) -> tuple[int, int]:
    """清空全部聚类结果后重算。只用于本地开发：Event 是派生数据，Article 才是事实。"""
    Article.objects.update(event=None)
    Event.objects.all().delete()
    return cluster_articles(threshold=threshold, method=method)
