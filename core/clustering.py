"""文章 -> 事件聚类。

一件真正发生的事，会被好几家媒体各写一篇。所以时间线的单位是"事件"，
不是"文章"。这个模块负责把报道同一件事的文章归到一起。

v0 刻意用最笨的办法：标题 token 的 Jaccard 相似度 + 时间窗。
理由不是"简单"，而是——没有 baseline 的改进，没法证明它有用。
以后换 embedding 时，报告里才有"0.45 的 Jaccard 召回 X%，bge 召回 Y%"
这种能拿出去讲的对比。
"""

from __future__ import annotations

import math
from datetime import timedelta

from django.db import transaction

from .models import Article, Category, Event
from .normalize import jaccard, title_tokens

# 同一件事的多篇报道，发布时间一般不会差超过三天。
DEFAULT_WINDOW_HOURS = 72
# 阈值靠人工标定：先在真实数据上看聚类结果，再调这个数，别拍脑袋。
DEFAULT_THRESHOLD = 0.45
DEFAULT_CATEGORY_SLUG = "ai"


def default_category() -> Category:
    """v0 还没有分类器，所有事件先挂在同一个主题下。"""
    category, _ = Category.objects.get_or_create(
        slug=DEFAULT_CATEGORY_SLUG, defaults={"name": "AI"}
    )
    return category


def _match_event(article: Article, window_hours: int, threshold: float) -> Event | None:
    """在时间窗内找与这篇文章最像的事件。"""
    tokens = title_tokens(article.title)
    lower = article.published_at - timedelta(hours=window_hours)
    upper = article.published_at + timedelta(hours=window_hours)
    candidates = Event.objects.filter(
        first_seen_at__gte=lower, first_seen_at__lte=upper
    ).prefetch_related("articles")

    best: Event | None = None
    best_score = threshold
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
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[int, int]:
    """把还没有归属事件的文章聚起来，返回 (新建事件数, 归并到已有事件数)。"""
    category = default_category()
    created = attached = 0
    touched: list[Event] = []

    pending = list(
        Article.objects.filter(event__isnull=True)
        .select_related("source")
        .order_by("published_at", "id")
    )
    for article in pending:
        event = _match_event(article, window_hours, threshold)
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


def rebuild(threshold: float = DEFAULT_THRESHOLD) -> tuple[int, int]:
    """清空全部聚类结果后重算。只用于本地开发：Event 是派生数据，Article 才是事实。"""
    Article.objects.update(event=None)
    Event.objects.all().delete()
    return cluster_articles(threshold=threshold)
