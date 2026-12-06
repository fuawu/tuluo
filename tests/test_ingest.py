import re
from datetime import UTC, datetime, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from core.models import Article, Source
from ingest import pipeline
from ingest.sources import ADAPTERS, SOURCE_META
from ingest.sources.base import RawItem
from ingest.sources.html_list import items_from_html_list


class _FakeAdapter:
    SLUG = "fake"
    DISPLAY_NAME = "测试来源"
    KIND = "media"
    HOMEPAGE = ""
    FEED_URL = ""
    WEIGHT = 0.5

    @staticmethod
    def fetch(limit=10):
        return [
            RawItem(
                url="https://example.com/x",
                title="同一条新闻",
                excerpt="",
                published_at=timezone.now(),
            )
        ]


@pytest.fixture
def fake_adapter(monkeypatch):
    monkeypatch.setitem(pipeline.ADAPTERS, "fake", _FakeAdapter)
    return _FakeAdapter


@pytest.mark.django_db
def test_ingest_is_idempotent(fake_adapter):
    assert pipeline.ingest("fake") == (1, 0)
    assert pipeline.ingest("fake") == (0, 1)


@pytest.mark.parametrize("slug", sorted(ADAPTERS))
def test_adapter_declares_what_the_pipeline_needs(slug):
    """适配器少写一个常量，入库时才会炸；这里提前炸。"""
    adapter = ADAPTERS[slug]
    for attr in ("SLUG", "DISPLAY_NAME", "KIND", "HOMEPAGE", "FEED_URL", "WEIGHT"):
        assert getattr(adapter, attr), f"{slug} 缺少 {attr}"
    assert adapter.SLUG == slug
    assert adapter.KIND in {"official", "media", "aggregator"}
    assert 0 < adapter.WEIGHT <= 1
    assert callable(adapter.fetch)
    assert slug in SOURCE_META, f"{slug} 缺少 SOURCE_META"
    meta = SOURCE_META[slug]
    assert meta["lang"] in {"zh", "en"}
    assert isinstance(meta["daily_limit"], int)
    assert meta["daily_limit"] >= 0


class _DailyAdapter:
    SLUG = "daily"
    DISPLAY_NAME = "每日上限测试"
    KIND = "media"
    HOMEPAGE = ""
    FEED_URL = ""
    WEIGHT = 0.5

    @staticmethod
    def fetch(limit=10):
        return [
            RawItem(
                url=f"https://example.com/daily/{i}",
                title=f"第 {i} 条",
                excerpt="",
                published_at=timezone.now(),
            )
            for i in range(limit)
        ]


@pytest.mark.django_db
def test_daily_limit_caps_and_stops(monkeypatch):
    monkeypatch.setitem(pipeline.ADAPTERS, "daily", _DailyAdapter)
    monkeypatch.setitem(
        pipeline.SOURCE_META, "daily", {"lang": "en", "daily_limit": 2}
    )

    assert pipeline.ingest("daily", limit=10) == (2, 0)
    assert pipeline.ingest("daily", limit=10) == (0, 0)
    assert Article.objects.filter(source__slug="daily").count() == 2
    source = Source.objects.get(slug="daily")
    assert source.last_status == "capped"
    assert source.last_fetched_at is not None


@pytest.mark.django_db
def test_ingest_rejects_unknown_source():
    with pytest.raises(KeyError):
        pipeline.ingest("nope")


def test_source_interval_uses_kind_default_and_override(fake_adapter, monkeypatch):
    assert pipeline.source_interval_minutes("fake") == 120
    monkeypatch.setitem(
        pipeline.SOURCE_META,
        "fake",
        {"lang": "en", "daily_limit": 1, "interval_minutes": 7},
    )
    assert pipeline.source_interval_minutes("fake") == 7


def test_is_due_waits_for_interval(fake_adapter):
    now = timezone.now()
    source = Source(
        slug="fake", last_status="ok", last_fetched_at=now - timedelta(minutes=119)
    )
    assert not pipeline.is_due(source, "fake", now=now)
    source.last_fetched_at = now - timedelta(minutes=121)
    assert pipeline.is_due(source, "fake", now=now)
    assert pipeline.is_due(None, "fake", now=now)


def test_failed_source_retries_after_fifteen_minutes(fake_adapter):
    now = timezone.now()
    source = Source(
        slug="fake", last_status="failed", last_fetched_at=now - timedelta(minutes=5)
    )
    assert not pipeline.is_due(source, "fake", now=now)
    source.last_fetched_at = now - timedelta(minutes=16)
    assert pipeline.is_due(source, "fake", now=now)


@pytest.mark.django_db
def test_fetch_news_due_skips_recent_source(fake_adapter, monkeypatch):
    Source.objects.create(
        slug="fake",
        name="测试来源",
        kind="media",
        last_status="ok",
        last_fetched_at=timezone.now(),
    )
    called = []

    def fake_ingest(slug, limit=30):
        called.append(slug)
        return (0, 0)

    monkeypatch.setattr(
        "ingest.management.commands.fetch_news.ingest", fake_ingest
    )
    out = StringIO()
    call_command("fetch_news", source="fake", due=True, stdout=out)
    assert called == []
    assert "未到抓取时间" in out.getvalue()


@pytest.mark.django_db
def test_fetch_news_due_fetches_stale_source(fake_adapter, monkeypatch):
    Source.objects.create(
        slug="fake",
        name="测试来源",
        kind="media",
        last_status="ok",
        last_fetched_at=timezone.now() - timedelta(hours=3),
    )
    called = []

    def fake_ingest(slug, limit=30):
        called.append(slug)
        return (1, 0)

    monkeypatch.setattr(
        "ingest.management.commands.fetch_news.ingest", fake_ingest
    )
    out = StringIO()
    call_command(
        "fetch_news", source="fake", due=True, no_cluster=True, stdout=out
    )
    assert called == ["fake"]


def test_ai_filter_ignores_ai_inside_words():
    from ingest.sources.techcrunch import _looks_ai

    assert _looks_ai("OpenAI launches a new model", "")
    assert _looks_ai("Why LLMs are bad at math", "")
    # said / email 里也含 ai，但不是 AI 话题
    assert not _looks_ai("She said the email arrived", "")


def test_html_list_sorts_candidates_and_takes_limit(monkeypatch):
    html = """
    <a href="https://example.com/2026-12/01/a.html">A</a>
    <a href="https://example.com/2026-12/03/b.html">B</a>
    <a href="https://example.com/2026-12/02/c.html">C</a>
    """

    class _Response:
        encoding = "utf-8"

        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            return None

    monkeypatch.setattr(
        "ingest.sources.html_list.requests.get",
        lambda *args, **kwargs: _Response(html),
    )
    items = items_from_html_list(
        "https://example.com/",
        limit=2,
        lang="zh",
        link_re=re.compile(r"/2026-12/\d{2}/[a-z]\.html$"),
        date_pattern=re.compile(
            r"/(?P<year>\d{4})-(?P<month>\d{2})/(?P<day>\d{2})/"
        ),
        candidate_limit=3,
    )
    assert [item.title for item in items] == ["B", "C"]


def test_miit_keeps_only_engineering_titles():
    from ingest.sources.miit import _LINK_RE, _TITLE_RE

    assert _LINK_RE.search("/jgsj/kjs/jscx/bzgf/art/2026/art_abc123.html")
    assert not _LINK_RE.search("/jgsj/kjs/gzdt/index.html")
    assert _TITLE_RE.search("人形机器人电气安全要求")
    assert not _TITLE_RE.search("科技成果赋智企业深度行")
    assert not _TITLE_RE.search("行业标准制修订项目计划")


def test_html_list_filters_titles_before_fetching_detail_dates(monkeypatch):
    index_html = """
    <a href="/detail/1">AI 芯片新进展</a>
    <a href="/detail/2">体育比赛结果</a>
    """
    detail_html = '<meta name="PubDate" content="2026-12-05 22:33">'

    class _Response:
        encoding = "utf-8"

        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            return None

    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if url.endswith("index.html"):
            return _Response(index_html)
        return _Response(detail_html)

    monkeypatch.setattr("ingest.sources.html_list.requests.get", fake_get)
    items = items_from_html_list(
        "https://example.com/index.html",
        limit=5,
        lang="zh",
        link_re=re.compile(r"/detail/\d+$"),
        title_re=re.compile("AI"),
        detail_date_pattern=re.compile(
            r'(?P<date>\d{4}-\d{2}-\d{2} \d{2}:\d{2})'
        ),
        detail_tz_offset_hours=8,
        candidate_limit=5,
    )
    assert [item.title for item in items] == ["AI 芯片新进展"]
    assert items[0].published_at == datetime(2026, 12, 5, 14, 33, tzinfo=UTC)
    assert len(calls) == 2
