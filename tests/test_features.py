"""搜索、收藏与时间线过滤的集成测试。"""

import pytest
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
def test_interests_are_grouped_by_kind(client):
    user = User.objects.create_user("grouped", "grouped@example.com", "pw-123456")
    Topic.objects.create(slug="test-domain", name="测试领域", kind="domain")
    Topic.objects.create(slug="test-region", name="测试地区", kind="region")
    client.force_login(user)

    body = client.get(reverse("core:interests")).content.decode()
    assert "领域" in body
    assert "地区" in body
    assert body.index("领域") < body.index("地区")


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
    llm = Topic.objects.create(slug="llm", name="大模型")
    chips = Topic.objects.create(slug="chips", name="芯片与算力")
    hit = Event.objects.create(
        title="命中大模型的时间线事件",
        category=category,
        first_seen_at=timezone.now(),
        milestone_state=MilestoneState.CONFIRMED,
    )
    miss = Event.objects.create(
        title="芯片主题的时间线事件",
        category=category,
        first_seen_at=timezone.now(),
        milestone_state=MilestoneState.CONFIRMED,
    )
    plain = Event.objects.create(
        title="普通事件不该出现在时间线",
        category=category,
        first_seen_at=timezone.now(),
    )
    EventTopic.objects.create(event=hit, topic=llm)
    EventTopic.objects.create(event=miss, topic=chips)
    EventTopic.objects.create(event=plain, topic=llm)

    body = client.get(reverse("core:timeline")).content.decode()
    assert "命中大模型的时间线事件" in body
    assert "芯片主题的时间线事件" in body
    assert "普通事件不该出现在时间线" not in body

    body = client.get(reverse("core:timeline"), {"topic": "llm"}).content.decode()
    assert "命中大模型的时间线事件" in body
    assert "芯片主题的时间线事件" not in body
    assert "普通事件不该出现在时间线" not in body

    assert client.get(reverse("core:timeline"), {"topic": "nope"}).status_code == 404
