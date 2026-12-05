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

from core import clustering
from core.models import Article, Event, Source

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
