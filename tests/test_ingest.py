import pytest
from django.utils import timezone

from ingest import pipeline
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


@pytest.mark.django_db
def test_ingest_rejects_unknown_source():
    with pytest.raises(KeyError):
        pipeline.ingest("nope")
