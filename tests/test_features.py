"""搜索、收藏与时间线过滤的集成测试。"""

from datetime import UTC, datetime

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import (
    Bookmark,
    Category,
    Event,
    EventTopic,
    MilestoneState,
    Topic,
    User,
)


@pytest.fixture
def category(db):
    return Category.objects.create(slug="ai", name="AI")


@pytest.fixture
def event(db, category):
    return Event.objects.create(
        title="大模型发布", category=category, first_seen_at=timezone.now()
    )


@pytest.mark.django_db
@override_settings(SHOW_TOPICS=True)
def test_interests_are_grouped_by_kind(client):
    user = User.objects.create_user("grouped", "grouped@example.com", "pw-123456")
    Topic.objects.create(slug="test-domain", name="测试领域", kind="domain")
    Topic.objects.create(slug="test-region", name="测试地区", kind="region")
    client.force_login(user)

    body = client.get(reverse("core:interests")).content.decode()
    assert "AI 与工科专业" in body
    assert "地区" in body
    assert body.index("AI 与工科专业") < body.index("地区")


@pytest.mark.django_db
def test_search_matches_title_and_summary(client, category, event):
    Event.objects.create(
        title="芯片出口新规",
        category=category,
        first_seen_at=timezone.now(),
    )
    Event.objects.create(
        title="普通标题",
        summary="量子计算突破",
        category=category,
        first_seen_at=timezone.now(),
    )

    body = client.get(reverse("core:search"), {"q": "芯片"}).content.decode()
    assert "芯片出口新规" in body
    assert "大模型发布" not in body

    body = client.get(reverse("core:search"), {"q": "量子"}).content.decode()
    assert "普通标题" in body
    assert "量子计算突破" in body


@pytest.mark.django_db
def test_search_without_query_shows_prompt(client):
    resp = client.get(reverse("core:search"))
    assert resp.status_code == 200
    assert "输入关键词开始搜索" in resp.content.decode()


@pytest.mark.django_db
def test_bookmark_requires_login(client, event):
    resp = client.post(reverse("core:toggle_bookmark", args=[event.pk]))
    assert resp.status_code == 302
    assert reverse("core:login") in resp.url
    assert Bookmark.objects.count() == 0


@pytest.mark.django_db
def test_bookmark_toggle_and_detail_button(client, event):
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    client.force_login(user)
    url = reverse("core:toggle_bookmark", args=[event.pk])

    assert client.get(url).status_code == 405

    resp = client.post(url)
    assert resp.status_code == 302
    assert Bookmark.objects.filter(user=user, event=event).exists()

    detail = client.get(reverse("core:event_detail", args=[event.pk]))
    assert detail.context["bookmarked"] is True
    assert "取消收藏" in detail.content.decode()

    client.post(url)
    assert not Bookmark.objects.filter(user=user, event=event).exists()
    detail = client.get(reverse("core:event_detail", args=[event.pk]))
    assert detail.context["bookmarked"] is False


@pytest.mark.django_db
def test_bookmark_ignores_external_next(client, event):
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    client.force_login(user)
    resp = client.post(
        reverse("core:toggle_bookmark", args=[event.pk]),
        {"next": "https://evil.example/phish"},
    )
    assert resp.status_code == 302
    assert resp.url == reverse("core:event_detail", args=[event.pk])


@pytest.mark.django_db
def test_bookmarks_list_only_shows_current_user(client, category):
    mine = Event.objects.create(
        title="我收藏的事件", category=category, first_seen_at=timezone.now()
    )
    others = Event.objects.create(
        title="别人收藏的事件", category=category, first_seen_at=timezone.now()
    )
    me = User.objects.create_user("me", "me@example.com", "pw-123456")
    other = User.objects.create_user("other", "other@example.com", "pw-123456")
    Bookmark.objects.create(user=me, event=mine)
    Bookmark.objects.create(user=other, event=others)

    client.force_login(me)
    body = client.get(reverse("core:bookmarks")).content.decode()
    assert "我收藏的事件" in body
    assert "别人收藏的事件" not in body


@pytest.mark.django_db
def test_timeline_filters_by_topic(client, category):
    ai = Topic.objects.create(slug="ai", name="人工智能")
    mechanical = Topic.objects.create(slug="mechanical", name="机械工程")
    hit = Event.objects.create(
        title="命中人工智能的时间线事件",
        category=category,
        first_seen_at=timezone.now(),
        milestone_state=MilestoneState.CONFIRMED,
    )
    miss = Event.objects.create(
        title="机械工程主题的时间线事件",
        category=category,
        first_seen_at=timezone.now(),
        milestone_state=MilestoneState.CONFIRMED,
    )
    plain = Event.objects.create(
        title="普通事件不该出现在时间线",
        category=category,
        first_seen_at=timezone.now(),
    )
    EventTopic.objects.create(event=hit, topic=ai)
    EventTopic.objects.create(event=miss, topic=mechanical)
    EventTopic.objects.create(event=plain, topic=ai)

    body = client.get(reverse("core:timeline")).content.decode()
    assert "命中人工智能的时间线事件" in body
    assert "机械工程主题的时间线事件" in body
    assert "普通事件不该出现在时间线" not in body

    body = client.get(reverse("core:timeline"), {"topic": "ai"}).content.decode()
    assert "命中人工智能的时间线事件" in body
    assert "机械工程主题的时间线事件" not in body
    assert "普通事件不该出现在时间线" not in body

    assert client.get(reverse("core:timeline"), {"topic": "nope"}).status_code == 404


@pytest.mark.django_db
def test_timeline_filters_by_period(client, category):
    Event.objects.create(
        title="十一月里程碑",
        category=category,
        first_seen_at=datetime(2026, 11, 5, 12, tzinfo=UTC),
        milestone_state=MilestoneState.CONFIRMED,
    )
    Event.objects.create(
        title="十二月里程碑",
        category=category,
        first_seen_at=datetime(2026, 12, 5, 12, tzinfo=UTC),
        milestone_state=MilestoneState.CONFIRMED,
    )

    body = client.get(reverse("core:timeline"), {"period": "2026-11"}).content.decode()
    assert "十一月里程碑" in body
    assert "十二月里程碑" not in body

    # 非法月份不报错，也不过滤：退回全部。
    body = client.get(reverse("core:timeline"), {"period": "2026-13"}).content.decode()
    assert "十一月里程碑" in body
    assert "十二月里程碑" in body
