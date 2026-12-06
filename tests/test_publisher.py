"""原发域名与社区帖的行为测试。

这些测试只验证外部行为：域名怎么归一、哪些 HN 帖子算社区讨论、
事件详情按什么口径数来源，以及社区帖不会混进新闻统计。
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from core.models import Article, Category, Event, MilestoneState, Source
from core.normalize import is_community_post, publisher_domain
from ingest import pipeline
from ingest.sources.base import RawItem


def test_publisher_domain_strips_www_and_port():
    assert publisher_domain("https://www.Example.com:443/news") == "example.com"
    assert publisher_domain("https://news.ycombinator.com/item?id=1") == (
        "news.ycombinator.com"
    )
    assert publisher_domain("") == ""
    assert publisher_domain("not a url") == ""


def test_is_community_post_recognizes_hn_forms():
    assert is_community_post(
        "Show HN: my tool", "https://github.com/a/b", "hackernews"
    )
    assert is_community_post("Ask HN: how", "https://example.com/x", "hackernews")
    assert is_community_post(
        "A normal story", "https://news.ycombinator.com/item?id=1", "hackernews"
    )
    assert not is_community_post(
        "A normal story", "https://nytimes.com/x", "hackernews"
    )
    assert not is_community_post(
        "A normal story", "https://example.com/x", "techcrunch"
    )


@pytest.mark.django_db
def test_article_save_derives_domain_and_community():
    now = timezone.now()
    hn = Source.objects.create(
        slug="hackernews", name="Hacker News", kind="aggregator", weight=0.3
    )
    community = Article.objects.create(
        source=hn,
        url="https://github.com/acme/tool",
        title="Show HN: acme tool",
        published_at=now,
    )
    news = Article.objects.create(
        source=hn,
        url="https://nytimes.com/story",
        title="OpenAI ships a new model",
        published_at=now,
    )
    discussion = Article.objects.create(
        source=hn,
        url="https://news.ycombinator.com/item?id=1",
        title="Ask HN: what now",
        published_at=now,
    )

    assert community.publisher_domain == "github.com"
    assert community.is_community is True
    assert community.publisher_label == "via HN · github.com"
    assert news.publisher_domain == "nytimes.com"
    assert news.is_community is False
    assert news.publisher_label == "via HN · nytimes.com"
    assert discussion.is_community is True


@pytest.mark.django_db
def test_ingest_records_domain_and_community(monkeypatch):
    class _HnAdapter:
        SLUG = "hackernews"
        DISPLAY_NAME = "Hacker News"
        KIND = "aggregator"
        HOMEPAGE = "https://news.ycombinator.com"
        FEED_URL = ""
        WEIGHT = 0.3

        @staticmethod
        def fetch(limit=10):
            return []

    monkeypatch.setitem(pipeline.ADAPTERS, "hackernews", _HnAdapter)
    now = timezone.now()
    created, existing = pipeline.ingest_items(
        "hackernews",
        [
            RawItem(
                url="https://github.com/acme/tool",
                title="Show HN: acme tool",
                excerpt="",
                published_at=now,
                lang="en",
            ),
            RawItem(
                url="https://nytimes.com/story",
                title="OpenAI ships a new model",
                excerpt="",
                published_at=now,
                lang="en",
            ),
        ],
    )

    assert (created, existing) == (2, 0)
    community = Article.objects.get(url="https://github.com/acme/tool")
    news = Article.objects.get(url="https://nytimes.com/story")
    assert community.publisher_domain == "github.com"
    assert community.is_community is True
    assert news.publisher_domain == "nytimes.com"
    assert news.is_community is False


@pytest.mark.django_db
def test_event_counts_use_domains_and_hide_community_only(client):
    now = timezone.now()
    category = Category.objects.create(slug="ai", name="AI")
    lab = Source.objects.create(slug="lab", name="实验室", kind="official", weight=1.0)
    hn = Source.objects.create(
        slug="hackernews", name="Hacker News", kind="aggregator", weight=0.3
    )
    event = Event.objects.create(
        title="OpenAI ships a new model", category=category, first_seen_at=now
    )
    for source, url in (
        (lab, "https://nytimes.com/a"),
        (hn, "https://nytimes.com/b"),
    ):
        Article.objects.create(
            source=source,
            event=event,
            url=url,
            title="OpenAI ships a new model",
            published_at=now,
        )
    Article.objects.create(
        source=hn,
        event=event,
        url="https://github.com/acme/tool",
        title="Show HN: acme tool",
        published_at=now,
    )

    community_only = Event.objects.create(
        title="Ask HN: what now", category=category, first_seen_at=now
    )
    Article.objects.create(
        source=hn,
        event=community_only,
        url="https://news.ycombinator.com/item?id=1",
        title="Ask HN: what now",
        published_at=now,
    )

    home = client.get("/")
    body = home.content.decode()
    assert event.title in body
    assert community_only.title not in body
    assert "2 篇报道" in body
    assert "1 个原发域名" in body

    detail = client.get(f"/events/{event.pk}/")
    detail_body = detail.content.decode()
    assert "2 篇报道 / 1 个原发域名" in detail_body
    assert "另有 1 条社区讨论" in detail_body
    assert "via HN · github.com" in detail_body

    community_detail = client.get(f"/events/{community_only.pk}/")
    assert community_detail.status_code == 200
    assert "0 篇报道 / 0 个原发域名" in community_detail.content.decode()


@pytest.mark.django_db
def test_same_publisher_domain_is_not_independent():
    from core import milestones

    now = timezone.now() - timedelta(days=8)
    category = Category.objects.create(slug="ai", name="AI")
    first = Source.objects.create(slug="lab", name="实验室", kind="official", weight=1.0)
    second = Source.objects.create(slug="news", name="媒体", kind="media", weight=0.7)
    event = Event.objects.create(
        title="D 公司发布新模型", category=category, first_seen_at=now
    )
    for source, url in (
        (first, "https://same.example/a"),
        (second, "https://same.example/b"),
    ):
        Article.objects.create(
            source=source,
            event=event,
            url=url,
            title="D 公司发布新模型",
            published_at=now,
        )
    event.milestone_state = MilestoneState.CANDIDATE
    event.save(update_fields=["milestone_state"])

    confirmed, demoted = milestones.confirm_old()

    assert confirmed == []
    assert demoted == [event]
