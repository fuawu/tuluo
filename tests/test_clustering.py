"""聚类与展示的测试。

测行为，不测实现：同一件事的多篇报道必须归到一个事件里，
首页和详情页要能把事件和它的报道列出来。
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from core.clustering import cluster_articles
from core.models import Article, Source
from core.normalize import jaccard, normalize_url, title_tokens


def test_normalize_url_strips_tracking_and_www():
    raw = "https://www.Example.com/news/?utm_source=x&b=1#top"
    assert normalize_url(raw) == "https://example.com/news?b=1"


def test_title_tokens_ignore_case_and_width():
    assert title_tokens("OpenAI 发布 GPT-5") == title_tokens("openai 发布 gpt 5")


def test_jaccard_is_bounded():
    tokens = title_tokens("OpenAI 发布 GPT-5 模型")
    assert jaccard(tokens, tokens) == 1.0
    assert jaccard(tokens, frozenset()) == 0.0


def _story(now):
    """两篇同一件事的报道 + 一篇不相关报道。"""
    official = Source.objects.create(slug="lab", name="实验室", kind="official", weight=1.0)
    media = Source.objects.create(slug="media-a", name="媒体A", kind="media", weight=0.7)
    first = Article.objects.create(
        source=official,
        url="https://a.example/1",
        title="OpenAI 发布 GPT-5 模型",
        published_at=now,
    )
    second = Article.objects.create(
        source=media,
        url="https://b.example/2",
        title="OpenAI 正式发布 GPT-5 模型",
        published_at=now + timedelta(hours=2),
    )
    other = Article.objects.create(
        source=media,
        url="https://b.example/3",
        title="英伟达发布新一代显卡",
        published_at=now,
    )
    return first, second, other


@pytest.mark.django_db
def test_cluster_groups_reports_of_one_story():
    first, second, other = _story(timezone.now())

    created, attached = cluster_articles()
    assert (created, attached) == (2, 1)

    first.refresh_from_db()
    second.refresh_from_db()
    other.refresh_from_db()
    assert first.event_id == second.event_id
    assert other.event_id != first.event_id


@pytest.mark.django_db
def test_salience_rewards_independent_sources():
    first, _, _ = _story(timezone.now())
    cluster_articles()

    first.refresh_from_db()
    event = first.event
    # log(1 + 1.0 + 0.7) + 0.5 * log(1 + 2) = 0.9933 + 0.5493
    assert event.salience == pytest.approx(1.5426, abs=1e-3)
    assert event.articles.count() == 2


@pytest.mark.django_db
def test_pages_render_event_and_reports(client):
    first, _, _ = _story(timezone.now())
    cluster_articles()
    first.refresh_from_db()

    home = client.get("/")
    assert home.status_code == 200
    assert "OpenAI 发布 GPT-5 模型" in home.content.decode()

    detail = client.get(f"/events/{first.event_id}/")
    assert detail.status_code == 200
    body = detail.content.decode()
    assert "2 篇报道 / 2 个原发域名" in body
    assert "https://b.example/2" in body


@pytest.mark.django_db
def test_cluster_articles_skips_purged_articles():
    now = timezone.now()
    source = Source.objects.create(
        slug="purged-source", name="已清理来源", kind="media", weight=0.7
    )
    Article.objects.create(
        source=source,
        url="https://purged.example/1",
        title="这条内容已经被清理",
        published_at=now,
        cluster_skip=True,
    )

    assert cluster_articles() == (0, 0)
