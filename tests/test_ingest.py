import pytest
from django.utils import timezone

from ingest import pipeline
from ingest.sources import ADAPTERS
from ingest.sources.base import RawItem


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


@pytest.mark.django_db
def test_ingest_rejects_unknown_source():
    with pytest.raises(KeyError):
        pipeline.ingest("nope")


def test_ai_filter_ignores_ai_inside_words():
    from ingest.sources.techcrunch import _looks_ai

    assert _looks_ai("OpenAI launches a new model", "")
    assert _looks_ai("Why LLMs are bad at math", "")
    # said / email 里也含 ai，但不是 AI 话题
    assert not _looks_ai("She said the email arrived", "")
