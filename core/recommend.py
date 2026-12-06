"""首页的个性化排序。

v0 刻意不用机器学习：兴趣匹配数、点击推断、随机一栏，全部是能讲清楚的规则。
等这些规则攒出真实的点击日志，再谈"训练一个小模型"——没有日志就没有训练数据。

三条硬规则：
1. "为你推荐"只放命中已选兴趣的事件；没命中宁可空着，也不拿最新充数。
2. "可能感兴趣"只放"用户点过、但没主动选"的主题——这是推断，不是既定兴趣。
3. "换换脑子"从兴趣之外随机抽，并且必须能看出它不属于任何已选兴趣（防茧房）。
"""

from __future__ import annotations

import random

from .models import EventView, Topic

# 点击推断只看专业维度；把"产品发布 / 美国 / 某个组织"当兴趣推，会很吵。
INFERABLE_KINDS = {"domain"}

# 排序池：最近 N 个事件。再往前翻意义不大，还会把一个月前的旧闻推上来。
CANDIDATE_LIMIT = 200
RECOMMEND_LIMIT = 10
POSSIBLE_LIMIT = 4
BUBBLE_SIZE = 2
LATEST_LIMIT = 8
INFERRED_LIMIT = 3


def interest_slugs(user) -> set[str]:
    return set(
        Topic.objects.filter(interests__user=user).values_list("slug", flat=True)
    )


def inferred_topic_slugs(user, interests: set[str], limit: int = INFERRED_LIMIT) -> list[str]:
    """从点击记录里推断"没主动选、但一直在看"的主题。

    只算最近 50 次浏览，按浏览次数加权。已经选过的兴趣不算推断。
    """
    counts: dict[str, int] = {}
    views = (
        EventView.objects.filter(user=user)
        .select_related("event")
        .prefetch_related("event__topics")
        .order_by("-last_seen_at")[:50]
    )
    for view in views:
        for topic in view.event.topics.all():
            if topic.kind not in INFERABLE_KINDS:
                continue
            slug = topic.slug
            if slug in interests:
                continue
            counts[slug] = counts.get(slug, 0) + max(1, view.view_count)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [slug for slug, _ in ranked[:limit]]


def _hits(event, interests: set[str], inferred: list[str]) -> tuple[int, int]:
    slugs = {topic.slug for topic in event.topics.all()}
    return len(slugs & interests), len(slugs & set(inferred))


def build_home(events: list, user, rng: random.Random | None = None) -> dict:
    """给定候选事件，算首页主栏和侧栏。events 必须已 prefetch_related("topics")。"""
    rng = rng or random
    interests = interest_slugs(user)
    inferred = inferred_topic_slugs(user, interests)

    recommended_all = sorted(
        (event for event in events if _hits(event, interests, inferred)[0] > 0),
        # 只按已选兴趣命中数排序；点击推断只进“可能感兴趣”，不把主栏推偏。
        key=lambda event: (
            _hits(event, interests, inferred)[0],
            event.salience,
            event.first_seen_at,
        ),
        reverse=True,
    )
    recommended = recommended_all[:RECOMMEND_LIMIT]
    # 首页分页要用完整列表；侧栏去重也要把所有命中兴趣的事件都算进去。
    shown = {event.pk for event in recommended_all}

    possible = sorted(
        (
            event
            for event in events
            if event.pk not in shown
            and _hits(event, interests, inferred)[0] == 0
            and _hits(event, interests, inferred)[1] > 0
        ),
        key=lambda event: (_hits(event, interests, inferred)[1], event.first_seen_at),
        reverse=True,
    )[:POSSIBLE_LIMIT]
    shown.update(event.pk for event in possible)

    bubble_pool = [
        event
        for event in events
        if event.pk not in shown and _hits(event, interests, inferred)[0] == 0
    ]
    bubble = rng.sample(bubble_pool, k=min(BUBBLE_SIZE, len(bubble_pool)))
    shown.update(event.pk for event in bubble)

    latest = [event for event in events if event.pk not in shown][:LATEST_LIMIT]
    interest_names = list(
        Topic.objects.filter(slug__in=interests).order_by("slug").values_list("name", flat=True)
    )
    inferred_names = list(
        Topic.objects.filter(slug__in=inferred).order_by("slug").values_list("name", flat=True)
    )
    return {
        "recommended": recommended,
        "recommended_all": recommended_all,
        "possible": possible,
        "bubble": bubble,
        "latest": latest,
        "interests": interest_names,
        "inferred": inferred_names,
    }
