"""测试必须离线、可重复。

默认把向量模型关掉：`auto` 方法在装了 sentence-transformers 的机器上会真的去
加载模型——首次要下 90 MB，没下过就卡在网络上，测试结果还会随"这台机器缓存里
有没有模型"变化。需要向量路径的测试自己 monkeypatch encode（见
test_clustering_methods.py），不依赖真模型。
"""

import pytest

from core import embeddings


@pytest.fixture(autouse=True)
def _offline_embeddings(monkeypatch):
    monkeypatch.setattr(embeddings, "available", lambda: False)
    monkeypatch.setattr(embeddings, "_model", None)
