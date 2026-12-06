"""页面与登录流程的集成测试。"""

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import Category, Event, EventTopic, EventView, Topic, User, UserInterest


@pytest.fixture
def category(db):
    return Category.objects.create(slug="ai", name="AI")


@pytest.fixture
def event(db, category):
    return Event.objects.create(
        title="大模型发布", category=category, first_seen_at=timezone.now()
    )


def test_home_anonymous_shows_latest(client, event):
    resp = client.get(reverse("core:home"))
    assert resp.status_code == 200
    assert "最近的事件" in resp.content.decode()


@pytest.mark.django_db
@override_settings(SHOW_TOPICS=True)
def test_signup_logs_in_and_redirects_to_interests(client):
    resp = client.post(
        reverse("core:signup"),
        {
            "username": "newbie",
            "password1": "a-very-long-pass-1",
            "password2": "a-very-long-pass-1",
        },
    )
    assert resp.status_code == 302
    assert resp.url == reverse("core:interests")
    assert User.objects.filter(username="newbie").exists()
    assert client.session["_auth_user_id"]


@pytest.mark.django_db
def test_interests_require_login(client):
    resp = client.get(reverse("core:interests"))
    assert resp.status_code == 302
    assert reverse("core:login") in resp.url


@pytest.mark.django_db
def test_interests_are_hidden_by_default(client):
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    client.force_login(user)

    resp = client.get(reverse("core:interests"))
    assert resp.status_code == 302
    assert resp.url == reverse("core:home")


@pytest.mark.django_db
@override_settings(SHOW_TOPICS=True)
def test_interests_replace_selection(client, category):
    Topic.objects.create(slug="ai", name="人工智能")
    Topic.objects.create(slug="mechanical", name="机械工程")
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    client.force_login(user)

    resp = client.post(reverse("core:interests"), {"topics": ["ai"]})
    assert resp.status_code == 302
    assert list(UserInterest.objects.filter(user=user).values_list("topic__slug", flat=True)) == [
        "ai"
    ]

    client.post(reverse("core:interests"), {"topics": ["mechanical"]})
    assert list(UserInterest.objects.filter(user=user).values_list("topic__slug", flat=True)) == [
        "mechanical"
    ]


@pytest.mark.django_db
def test_event_detail_records_and_counts_views(client, event):
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    client.force_login(user)
    url = reverse("core:event_detail", args=[event.pk])

    assert client.get(url).status_code == 200
    view = EventView.objects.get(user=user, event=event)
    assert view.view_count == 1

    assert client.get(url).status_code == 200
    view.refresh_from_db()
    assert view.view_count == 2
    assert EventView.objects.filter(user=user, event=event).count() == 1


@pytest.mark.django_db
@override_settings(SHOW_TOPICS=True)
def test_home_personalized_renders_interests(client, event):
    topic = Topic.objects.create(slug="ai", name="人工智能")
    EventTopic.objects.create(event=event, topic=topic)
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    UserInterest.objects.create(user=user, topic=topic)
    client.force_login(user)

    resp = client.get(reverse("core:home"))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "为你推荐" in body
    assert "你的兴趣" in body
