"""里程碑规则的测试：两段式判定要能分开验证。"""

from datetime import timedelta

import pytest
from django.utils import timezone

from core import milestones
from core.models import Article, Category, Event, MilestoneState, Source


@pytest.fixture
def category(db):
    return Category.objects.create(slug="ai", name="AI")


@pytest.fixture
def source(db):
    return Source.objects.create(slug="lab", name="实验室", kind="official", weight=1.0)


@pytest.fixture
def other_source(db):
    return Source.objects.create(slug="news", name="媒体", kind="media", weight=0.7)


def _event(
    category, source, title, when, salience=1.0, follow_up_hours=None, follow_up_source=None
):
    event = Event.objects.create(
        title=title, category=category, first_seen_at=when, salience=salience
    )
    Article.objects.create(
        source=source,
        event=event,
        url=f"https://e.example/{title}",
        title=title,
        published_at=when,
    )
    if follow_up_hours:
        follow_source = follow_up_source or source
        follow_domain = "f.example" if follow_source.pk != source.pk else "e.example"
        Article.objects.create(
            source=follow_source,
            event=event,
            url=f"https://{follow_domain}/{title}-follow",
            title=f"{title} 后续",
            published_at=when + timedelta(hours=follow_up_hours),
        )
    return event


def test_event_word_matches_chinese_and_english():
    assert milestones.has_event_word("OpenAI 发布 GPT-6")
    assert milestones.has_event_word("Anthropic launches Claude 5")
    assert milestones.has_event_word("Nvidia CEO resigns")
    assert milestones.has_event_word("California sues OpenAI")
    assert milestones.has_event_word("United Airlines bans AI bots")
    assert milestones.has_event_word("United Airlines Is Banning AI Bots")
    assert not milestones.has_event_word("英伟达财报超预期")
    assert not milestones.has_event_word("A bank issues a report")


def test_daily_quota_has_a_floor():
    assert milestones.daily_quota(0) == 0
    assert milestones.daily_quota(5) == milestones.MIN_PER_DAY
    assert milestones.daily_quota(1000) == 10


@pytest.mark.django_db
def test_mark_candidates_only_takes_top_and_needs_event_word(category, source):
    now = timezone.now()
    _event(category, source, "发布会推迟了", now, salience=9.0)
    _event(category, source, "OpenAI 发布 GPT-6", now, salience=8.0)
    _event(category, source, "无聊的日常新闻", now, salience=7.0)
    _event(category, source, "更不重要的事", now, salience=1.0)

    picked = milestones.mark_candidates(day=now.date())
    titles = [event.title for event in picked]

    # 只在当天前 3 名里挑；第 4 名再好也轮不到
    assert "无聊的日常新闻" not in titles
    assert "更不重要的事" not in titles
    assert "OpenAI 发布 GPT-6" in titles
    # 已知假阳性：'发布会推迟' 也含 '发布'，规则会把它当候选。
    # 这是故意的取舍——宁可多一个候选，也不漏掉真发布，靠 7 天追认兜底。
    assert "发布会推迟了" in titles


@pytest.mark.django_db
def test_multi_source_event_can_enter_outside_quota(
    category, source, other_source
):
    now = timezone.now()
    for index in range(4):
        _event(category, source, f"日常新闻 {index}", now, salience=10.0 - index)
    event = _event(
        category,
        source,
        "Nvidia CEO resigns after board vote",
        now,
        salience=1.0,
    )
    Article.objects.create(
        source=other_source,
        event=event,
        url="https://other.example/nvidia-second",
        title="Nvidia brings back Jensen Huang",
        published_at=now,
    )

    picked = milestones.mark_candidates(day=now.date())

    assert picked == [event]


@pytest.mark.django_db
def test_multi_source_gossip_without_event_word_is_not_candidate(
    category, source, other_source
):
    now = timezone.now()
    event = _event(
        category,
        source,
        "Jensen Huang accused of having another affair",
        now,
    )
    Article.objects.create(
        source=other_source,
        event=event,
        url="https://other.example/gossip-second",
        title="Jensen Huang affair reported again",
        published_at=now,
    )

    picked = milestones.mark_candidates(day=now.date())

    assert picked == []


@pytest.mark.django_db
def test_community_only_event_is_not_candidate(category):
    now = timezone.now()
    hn = Source.objects.create(
        slug="hackernews", name="Hacker News", kind="aggregator", weight=0.3
    )
    event = Event.objects.create(
        title="Show HN: OpenAI launches a toy",
        category=category,
        first_seen_at=now,
        salience=99.0,
    )
    Article.objects.create(
        source=hn,
        event=event,
        url="https://news.ycombinator.com/item?id=99",
        title="Show HN: OpenAI launches a toy",
        published_at=now,
    )

    picked = milestones.mark_candidates(day=now.date())

    assert picked == []
    event.refresh_from_db()
    assert event.milestone_state == MilestoneState.NONE


@pytest.mark.django_db
def test_two_sources_within_24_hours_confirm(category, source, other_source):
    old = timezone.now() - timedelta(days=8)
    event = _event(
        category,
        source,
        "Google gives Gemini the ability to use your Mac",
        old,
        follow_up_hours=2,
        follow_up_source=other_source,
    )
    event.milestone_state = MilestoneState.CANDIDATE
    event.save(update_fields=["milestone_state"])

    confirmed, demoted = milestones.confirm_old()

    assert event in confirmed
    assert demoted == []


@pytest.mark.django_db
def test_confirm_needs_a_new_source_after_24_hours(category, source, other_source):
    old = timezone.now() - timedelta(days=8)
    _event(
        category,
        source,
        "A 公司发布新模型",
        old,
        follow_up_hours=30,
        follow_up_source=other_source,
    )
    _event(category, source, "B 公司发布新模型", old)

    for event in Event.objects.all():
        event.milestone_state = MilestoneState.CANDIDATE
        event.save(update_fields=["milestone_state"])

    confirmed, demoted = milestones.confirm_old()

    assert [event.title for event in confirmed] == ["A 公司发布新模型"]
    assert [event.title for event in demoted] == ["B 公司发布新模型"]
    assert Event.objects.get(title="B 公司发布新模型").milestone_state == MilestoneState.NONE


@pytest.mark.django_db
def test_same_source_follow_up_does_not_confirm(category, source):
    old = timezone.now() - timedelta(days=8)
    _event(category, source, "C 公司发布新模型", old, follow_up_hours=30)
    Event.objects.update(milestone_state=MilestoneState.CANDIDATE)

    confirmed, demoted = milestones.confirm_old()

    assert confirmed == []
    assert [event.title for event in demoted] == ["C 公司发布新模型"]


@pytest.mark.django_db
def test_timeline_lists_only_confirmed(client, category, source):
    now = timezone.now()
    confirmed = _event(category, source, "已确认的里程碑", now)
    candidate = _event(category, source, "还只是候选", now)
    confirmed.milestone_state = MilestoneState.CONFIRMED
    confirmed.save(update_fields=["milestone_state"])
    candidate.milestone_state = MilestoneState.CANDIDATE
    candidate.save(update_fields=["milestone_state"])

    response = client.get("/timeline/")

    body = response.content.decode()
    assert response.status_code == 200
    assert "已确认的里程碑" in body
    assert "还只是候选" not in body
