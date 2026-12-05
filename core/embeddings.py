"""标题向量化。

为什么不用 Jaccard：它只看字面。中文媒体写"字节发布豆包 2.0"，英文媒体写
"ByteDance unveils Doubao 2.0"，两边共有的 token 是 0，相似度也就是 0。人看
是一件事，算法看是两件事——这不是调阈值能解决的，是表示方式的问题。

模型选 bge-small-zh-v1.5：24M 参数，CPU 上一句几毫秒，中文好、英文可用。
只编码标题，不碰正文——正文有版权问题，标题也足够判断"是不是同一件事"。

模型是懒加载的：依赖没装、模型没下、断网，都会退化成 Jaccard 而不是崩掉。
论文要的是"换表示能提升多少"，做不到对比就老老实实退回基线。
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

MODEL_NAME = "BAAI/bge-small-zh-v1.5"

_model = None
_unavailable_reason: str | None = None


def _cache_root() -> Path:
    base = os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface")
    return Path(base) / "hub"


def _cached() -> bool:
    folder = "models--" + MODEL_NAME.replace("/", "--")
    return (_cache_root() / folder).exists()


def available() -> bool:
    """向量模型能不能用。第一次调用会加载（或失败），之后走缓存。"""
    global _model, _unavailable_reason
    if _model is not None:
        return True
    # 模型已经在本地时锁成离线：否则每次加载都会先去 huggingface.co 探一次更新，
    # 国内这步会卡在 TCP 超时上（实测能把 pytest 卡到分钟级）。
    if _cached():
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:  # 没装依赖
        _unavailable_reason = f"sentence-transformers 未安装：{exc}"
        return False
    try:
        _model = SentenceTransformer(MODEL_NAME)
    except Exception as exc:  # 下不到模型、显存/内存不够
        _unavailable_reason = f"加载模型失败：{exc}"
        return False
    return True


def reason_unavailable() -> str | None:
    return _unavailable_reason


def encode(texts: list[str]) -> np.ndarray:
    """把一批标题编码成单位向量（float32），余弦相似度就是点积。"""
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)
    if not available():
        raise RuntimeError(_unavailable_reason or "向量模型不可用")
    vectors = _model.encode(
        texts,
        batch_size=32,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return np.asarray(vectors, dtype=np.float32)


def to_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_bytes(raw: bytes) -> np.ndarray:
    return np.frombuffer(raw, dtype=np.float32)
