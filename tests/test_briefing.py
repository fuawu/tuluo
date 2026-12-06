"""今日简报页面的集成测试。"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from core.models import Article, Category, Event, EventTopic, Source, Topic


@pytest.fixture
def category(db):
    return Category.objects.create(slug="ai", name="AI")


@pytest.fixture
def source(db):
    return Source.objects.create(
        slug="test-media", name="测试媒体", kind=Source.KIND_MEDIA, weight=0.7
    )


def _event(category, title, *, salience=1.0, first_seen_at=None, summary=""):
    return Event.objects.create(
        title=title,
        summary=summary,
        category=category,
        salience=salience,
        first_seen_at=first_seen_at or timezone.now(),
    )


def _article(event, source, url, title, *, is_community=False):
    article = Article.objects.create(
        event=event,
        source=source,
        url=url,
        title=title,
        published_at=event.first_seen_at,
        publisher_domain="example.com",
        is_community=is_community,
    )
    # Article.save() 会按标题和 URL 重算 is_community，测试里要显式覆盖一次。
    if is_community:
        Article.objects.filter(pk=article.pk).update(is_community=True)
        article.is_community = True
    return article


@pytest.mark.django_db
def test_briefing_orders_by_salience_and_shows_links_and_tags(client, category, source):
    topic = Topic.objects.create(slug="ai", name="人工智能", kind="domain")
    low = _event(category, "低优先事件", salience=0.8)
    high = _event(
        category,
        "高优先事件",
        salience=2.0,
        summary="这是一条应该先读的事件摘要。",
    )
    for event in (low, high):
        _article(event, source, f"https://example.com/{event.pk}", event.title)
        EventTopic.objects.create(event=event, topic=topic)

    response = client.get(reverse("core:briefing"))
    body = response.content.decode()

    assert response.status_code == 200
    assert "今日简报" in body
    assert "今天有 2 件事" in body
    assert "重点解读" in body
    assert "过去 24 小时" in body
    assert body.index(high.title) < body.index(low.title)
    assert "这是一条应该先读的事件摘要。" in body
    assert "https://example.com/" in body
    assert "人工智能" in body
    assert "1 篇报道" in body
    assert "1 个原发域名" in body


@pytest.mark.django_db
def test_briefing_excludes_old_events_and_community_only_events(client, category, source):
    old = _event(
        category,
        "两天前的事件",
        first_seen_at=timezone.now() - timedelta(hours=48),
    )
    _article(old, source, "https://example.com/old", old.title)

    community_only = _event(category, "只有社区讨论的事件")
    _article(
        community_only,
        source,
        "https://example.com/community",
        community_only.title,
        is_community=True,
    )

    response = client.get(reverse("core:briefing"))
    body = response.content.decode()

    assert response.status_code == 200
    assert old.title not in body
    assert community_only.title not in body
    assert "还没有可展示的事件" in body


@pytest.mark.django_db
def test_briefing_shows_source_health_alert(client, category, source):
    source.last_status = "failed"
    source.save(update_fields=["last_status"])
    event = _event(category, "有新闻但来源失败的事件")
    _article(event, source, "https://example.com/news", event.title)

    body = client.get(reverse("core:briefing")).content.decode()

    assert "来源正常" in body
    assert "1 个来源最近一次抓取失败" in body
