"""两个聚类方法的对照实验。

同一件事，中文媒体一条、英文媒体一条，字面完全不同：Jaccard 认不出来，
embedding 应该认出来。这就是换表示的意义，也是报告里要写的对比。

测试里不真加载模型：monkeypatch 掉 encode，返回手写的向量。测试因此离线、
秒级、结果确定。真实阈值的标定另有一套（见 README）。
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest

from core import clustering, embeddings
from core.models import Article, Category, Event, Source

START = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
TITLE_ZH = "字节发布豆包新模型"
TITLE_EN = "ByteDance unveils Doubao model"
TITLE_OTHER = "OpenAI 发布 GPT 新版本"

VECTORS = {
    TITLE_ZH: [1.0, 0.0, 0.0],
    TITLE_EN: [0.98, 0.05, 0.0],
    TITLE_OTHER: [0.0, 1.0, 0.0],
}


@pytest.fixture
def source(db):
    return Source.objects.create(
        slug=f"test-{uuid4().hex[:8]}", name="测试源", kind="media", weight=0.7
    )


def _article(source, title, hours):
    return Article.objects.create(
        source=source,
        url=f"https://example.com/{uuid4().hex}",
        title=title,
        published_at=START + timedelta(hours=hours),
    )


def _fake_encode(texts):
    return np.array([VECTORS[text] for text in texts], dtype=np.float32)


def test_embedding_merges_cross_language(source, monkeypatch):
    monkeypatch.setattr(clustering.embeddings, "encode", _fake_encode)
    _article(source, TITLE_ZH, 0)
    _article(source, TITLE_EN, 5)
    _article(source, TITLE_OTHER, 10)

    created, attached = clustering.cluster_articles(method="embedding")

    assert (created, attached) == (2, 1)
    merged = Event.objects.get(title=TITLE_ZH)
    assert merged.articles.count() == 2
    # 向量要落库，第二次聚类不必重算
    assert Article.objects.exclude(embedding=None).count() == 3


def test_jaccard_cannot_merge_cross_language(source):
    _article(source, TITLE_ZH, 0)
    _article(source, TITLE_EN, 5)

    created, attached = clustering.cluster_articles(method="jaccard")

    assert (created, attached) == (2, 0)


def test_auto_uses_embedding_when_available(monkeypatch):
    monkeypatch.setattr(clustering.embeddings, "available", lambda: True)
    assert clustering.resolve_method("auto") == "embedding"


def test_auto_falls_back_to_jaccard(monkeypatch):
    monkeypatch.setattr(clustering.embeddings, "available", lambda: False)
    assert clustering.resolve_method("auto") == "jaccard"


def test_unknown_method_is_rejected():
    with pytest.raises(ValueError):
        clustering.resolve_method("magic")


def _event(category, title, hours):
    return Event.objects.create(
        title=title, category=category, first_seen_at=START + timedelta(hours=hours)
    )


def _vector(values):
    return np.array(values, dtype=np.float32)


@pytest.mark.django_db
def test_member_linkage_ignores_centroid_dilution(source):
    """一篇稿子和簇里某个成员几乎同题，但和"成员平均"差一截时，member 要能认出来。"""
    category = Category.objects.create(slug="ai", name="AI")
    event = _event(category, "同一个故事", 0)
    first = _article(source, "成员甲", 0)
    second = _article(source, "成员乙", 1)
    candidate = _article(source, "候选稿", 2)
    Article.objects.filter(pk__in=[first.pk, second.pk]).update(event=event)
    vectors = {
        first.pk: _vector([1.0, 0.0, 0.0]),
        # 两个成员隔得远：均值被拉向中间，候选稿只和其中一个成员像
        second.pk: _vector([0.2, 0.98, 0.0]),
        candidate.pk: _vector([1.0, 0.0, 0.0]),
    }

    matched = clustering._match_event(candidate, 72, 0.85, "embedding", vectors, "member")
    diluted = clustering._match_event(candidate, 72, 0.85, "embedding", vectors, "centroid")
    assert matched == event
    assert diluted is None


@pytest.mark.django_db
def test_merge_similar_events_joins_two_clusters(source):
    """两簇各有一篇很像的文章：逐篇分配时没机会相遇，二次合并要能并掉。"""
    category = Category.objects.create(slug="ai", name="AI")
    left = _event(category, "报道甲", 0)
    right = _event(category, "报道乙", 25)
    first = _article(source, "标题甲", 0)
    second = _article(source, "标题乙", 25)
    first.event = left
    first.embedding = embeddings.to_bytes(_vector([1.0, 0.0, 0.0]))
    first.save()
    second.event = right
    second.embedding = embeddings.to_bytes(_vector([0.99, 0.1, 0.0]))
    second.save()

    assert clustering.merge_similar_events(threshold=0.85) == 1
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.event_id == second.event_id
    assert Event.objects.count() == 1


@pytest.mark.django_db
def test_merge_similar_events_respects_window(source):
    """余弦再高，隔着 100 小时也不该并：那多半是"又发生了同类的事"，不是同一件。"""
    category = Category.objects.create(slug="ai", name="AI")
    left = _event(category, "报道甲", 0)
    right = _event(category, "报道乙", 100)
    first = _article(source, "标题甲", 0)
    second = _article(source, "标题乙", 100)
    first.event = left
    first.embedding = embeddings.to_bytes(_vector([1.0, 0.0, 0.0]))
    first.save()
    second.event = right
    second.embedding = embeddings.to_bytes(_vector([1.0, 0.0, 0.0]))
    second.save()

    assert clustering.merge_similar_events(threshold=0.85) == 0
    assert Event.objects.count() == 2
