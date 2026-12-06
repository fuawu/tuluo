"""首页推荐规则的测试。三条硬规则写成断言，改坏了会立刻红。"""

import random
from datetime import timedelta

import pytest
from django.utils import timezone

from core import recommend
from core.models import Category, Event, EventTopic, EventView, Topic, User


def _topic(slug, name):
    topic, _ = Topic.objects.get_or_create(slug=slug, defaults={"name": name})
    return topic


def _event(category, title, hours_ago, topics=(), salience=0.0):
    event = Event.objects.create(
        title=title,
        category=category,
        first_seen_at=timezone.now() - timedelta(hours=hours_ago),
        salience=salience,
    )
    for slug, name in topics:
        EventTopic.objects.create(event=event, topic=_topic(slug, name))
    return event


@pytest.fixture
def user(db):
    return User.objects.create_user("reader", "reader@example.com", "pw-123456")


@pytest.fixture
def category(db):
    return Category.objects.create(slug="ai", name="AI")


@pytest.mark.django_db
def test_recommendation_follows_three_rules(user, category):
    llm = ("llm", "大模型")
    _topic(*llm)
    _topic("agents", "智能体")
    _topic("chips", "芯片与算力")
    _topic("policy", "政策与监管")

    seen = _event(category, "智能体工具发布", 1, [("agents", "智能体")])
    interest_a = _event(category, "大模型发布", 2, [llm])
    interest_b = _event(category, "另一个大模型", 5, [llm])
    other_a = _event(category, "芯片新品", 3, [("chips", "芯片与算力")])
    other_b = _event(category, "监管新规", 4, [("policy", "政策与监管")])

    from core.models import UserInterest

    UserInterest.objects.create(user=user, topic=_topic(*llm))
    EventView.objects.create(user=user, event=seen)

    events = list(
        Event.objects.all().prefetch_related("topics").order_by("-first_seen_at")
    )
    result = recommend.build_home(events, user, rng=random.Random(0))

    assert set(result["recommended"]) == {interest_a, interest_b}
    assert result["interests"] == ["大模型"]
    assert result["possible"] == [seen]
    assert result["inferred"] == ["智能体"]
    assert len(result["bubble"]) == 2
    assert not ({event.pk for event in result["bubble"]} & {interest_a.pk, interest_b.pk})
    shown = {event.pk for event in result["recommended"] + result["possible"] + result["bubble"]}
    assert not ({event.pk for event in result["latest"]} & shown)
    assert set(result["bubble"]) <= {other_a, other_b}


@pytest.mark.django_db
def test_inferred_topic_does_not_reorder_recommended(user, category):
    """点击推断只影响侧栏，不能把主栏的已选兴趣排序推偏。"""
    interest = ("llm", "大模型")
    inferred = ("agents", "智能体")
    _topic(*interest)
    _topic(*inferred)

    high = _event(category, "大模型重大发布", 1, [interest], salience=0.9)
    low = _event(category, "大模型小更新", 2, [interest, inferred], salience=0.1)
    seen = _event(category, "智能体工具发布", 3, [inferred])

    from core.models import UserInterest

    UserInterest.objects.create(user=user, topic=_topic(*interest))
    EventView.objects.create(user=user, event=seen)

    events = list(
        Event.objects.all().prefetch_related("topics").order_by("-first_seen_at")
    )
    result = recommend.build_home(events, user, rng=random.Random(0))

    assert result["inferred"] == ["智能体"]
    assert result["recommended"] == [high, low]
    assert result["possible"] == [seen]


@pytest.mark.django_db
def test_without_interests_recommended_is_empty(user, category):
    _event(category, "大模型发布", 1, [("llm", "大模型")])
    events = list(Event.objects.all().prefetch_related("topics"))
    result = recommend.build_home(events, user, rng=random.Random(0))
    assert result["recommended"] == []
    assert result["possible"] == []
    assert result["interests"] == []
    assert len(result["bubble"]) == 1
