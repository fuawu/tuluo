"""Web 安全回归测试：注入、XSS、CSRF、点击劫持。"""

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from core.models import Bookmark, Category, Event, User


@pytest.fixture
def category(db):
    return Category.objects.create(slug="ai", name="AI")


@pytest.fixture
def event(db, category):
    return Event.objects.create(
        title="正常事件", category=category, first_seen_at=timezone.now()
    )


@pytest.mark.django_db
def test_search_query_is_parameterized(client, event):
    # 如果字符串被拼进 SQL，这里要么 500，要么把整表查出来。
    resp = client.get(reverse("core:search"), {"q": "' OR 1=1 --"})
    assert resp.status_code == 200
    assert "正常事件" not in resp.content.decode()


@pytest.mark.django_db
def test_event_title_is_html_escaped(client, category):
    Event.objects.create(
        title="<script>alert(1)</script>",
        category=category,
        first_seen_at=timezone.now(),
    )
    body = client.get(reverse("core:home")).content.decode()
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body


@pytest.mark.django_db
def test_bookmark_post_without_csrf_token_is_rejected(event):
    user = User.objects.create_user("reader", "reader@example.com", "pw-123456")
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(user)

    resp = csrf_client.post(reverse("core:toggle_bookmark", args=[event.pk]))

    assert resp.status_code == 403
    assert not Bookmark.objects.filter(user=user, event=event).exists()


@pytest.mark.django_db
def test_security_headers(client):
    headers = client.get(reverse("core:home")).headers
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"
