"""跨语言文章桥（B-strict）。

A 方案（全量换 multilingual-e5-base）在全库上失败：E5 的相似度基线整体偏高，
0.80~0.85 会把大量事件并成雪球，0.89 时同语言勉强可用但跨语言召回为 0；
没有任何单一全局阈值能同时满足两边。于是保留 bge-small-zh 做单语聚类，
只对中英文章做一条窄桥：

1. 只考虑发布时间相差 <= 7 天的中英文章；
2. 用 multilingual-e5-base 的 passage: 前缀算余弦；
3. 只保留互为最近邻、且分数 >= 0.84 的对；
4. 两边标题还必须共享一个非通用英文实体/型号 token（OpenAI、Anthropic、
   MiniMax 等）。这一步挡掉了纯语义模型把 Grok/Groq、AI daily 当成同一件事。

这是高精确、低召回的保守桥：旧快照（71 篇中文、1043 篇候选英文）只合 2 组；
2026-12-06 深夜在 243 篇中文、2715 篇候选英文上重跑没有新增对（见 ADR 0016）。
没有共享实体的跨语言对不会合并。它不替换主聚类，也不在每日抓取里自动跑。
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from django.db import transaction

from .models import Article, Event, EventTopic
from .normalize import clean_title

MODEL_NAME = os.getenv("CROSS_LANGUAGE_MODEL", "intfloat/multilingual-e5-base")
DEFAULT_THRESHOLD = 0.84
DEFAULT_WINDOW_DAYS = 7
PREFIX = "passage: "

# 只保留能指向具体组织/产品/型号/人物的拉丁 token。AI、GPT、news、daily
# 这类词每个标题都有，拿它们当桥会把整版新闻连成一片。
GENERIC_TOKENS = frozenset(
    {
        "ai", "api", "app", "apps", "artificial", "build", "chat", "code", "coding",
        "company", "crypto", "cryptography", "daily", "data", "device", "devices",
        "free", "from", "gpt", "internet", "intelligence", "market", "markets",
        "model", "models", "new", "news", "open", "report", "reports", "show",
        "source", "startup", "system", "systems", "tech", "the", "tool", "tools",
        "web", "year", "your", "and", "for", "with",
    }
)
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.#-]{2,}")

_model = None
_unavailable_reason: str | None = None


@dataclass(frozen=True)
class BridgePair:
    zh: Article
    en: Article
    score: float


def entity_tokens(text: str) -> set[str]:
    """提取可用于跨语言对齐的实体 token。"""
    return {
        match.group(0).casefold()
        for match in TOKEN_RE.finditer(clean_title(text))
        if match.group(0).casefold() not in GENERIC_TOKENS
    }


def has_shared_entity(left: str, right: str) -> bool:
    return bool(entity_tokens(left) & entity_tokens(right))


def mutual_best_indices(scores: np.ndarray, threshold: float) -> list[tuple[int, int, float]]:
    """返回互为最近邻且分数达到阈值的 (zh 行, en 列, 分数)。"""
    if scores.size == 0:
        return []
    best_en = scores.argmax(axis=1)
    best_zh = scores.argmax(axis=0)
    pairs: list[tuple[int, int, float]] = []
    for i, j in enumerate(best_en):
        j = int(j)
        if int(best_zh[j]) != i:
            continue
        score = float(scores[i, j])
        if score >= threshold:
            pairs.append((i, j, score))
    return pairs


def _cache_root() -> Path:
    base = os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface")
    return Path(base) / "hub"


def _cached() -> bool:
    folder = "models--" + MODEL_NAME.replace("/", "--")
    return (_cache_root() / folder).exists()


def available() -> bool:
    global _model, _unavailable_reason
    if _model is not None:
        return True
    if _cached():
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        _unavailable_reason = f"sentence-transformers 未安装：{exc}"
        return False
    try:
        _model = SentenceTransformer(MODEL_NAME)
    except Exception as exc:
        _unavailable_reason = f"加载跨语言模型失败：{exc}"
        return False
    return True


def reason_unavailable() -> str | None:
    return _unavailable_reason


def encode(texts: list[str]) -> np.ndarray:
    """编码标题；模型要求两侧都加 passage: 前缀（对称比较）。"""
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)
    if not available():
        raise RuntimeError(_unavailable_reason or "跨语言模型不可用")
    vectors = _model.encode(
        [PREFIX + clean_title(text) for text in texts],
        batch_size=32,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return np.asarray(vectors, dtype=np.float32)


def find_bridge_pairs(
    articles: Iterable[Article],
    threshold: float = DEFAULT_THRESHOLD,
    window_days: int = DEFAULT_WINDOW_DAYS,
    encoder=encode,
) -> list[BridgePair]:
    """在已有事件的文章里找保守的跨语言对；不写库。"""
    items = list(articles)
    zh = [article for article in items if article.lang == "zh"]
    en = [article for article in items if article.lang != "zh"]
    if not zh or not en:
        return []

    window = window_days * 86400
    times = {article.pk: article.published_at.timestamp() for article in items}
    candidates = [
        article
        for article in en
        if any(abs(times[article.pk] - times[other.pk]) <= window for other in zh)
    ]
    if not candidates:
        return []

    vectors = encoder([article.title for article in zh + candidates])
    if vectors.shape[0] != len(zh) + len(candidates):
        raise ValueError("编码器返回的向量数量与标题数量不一致")
    sims = vectors @ vectors.T
    block = sims[: len(zh), len(zh) :]

    pairs: list[BridgePair] = []
    for i, j, score in mutual_best_indices(block, threshold):
        zh_article = zh[i]
        en_article = candidates[j]
        if abs(times[zh_article.pk] - times[en_article.pk]) > window:
            continue
        if not has_shared_entity(zh_article.title, en_article.title):
            continue
        pairs.append(BridgePair(zh_article, en_article, score))
    return pairs


def merge_event_members(members: Iterable[Event]) -> int:
    """把一个事件组并按最早事件为准，搬文章和主题；返回合并掉的事件数。"""
    group = list(members)
    if len(group) < 2:
        return 0
    canonical = min(group, key=lambda event: event.first_seen_at)
    first_seen = canonical.first_seen_at
    merged = 0
    for event in group:
        if event.pk == canonical.pk:
            continue
        Article.objects.filter(event=event).update(event=canonical)
        for topic_id in EventTopic.objects.filter(event=event).values_list("topic_id", flat=True):
            EventTopic.objects.get_or_create(event=canonical, topic_id=topic_id)
        if event.first_seen_at < first_seen:
            first_seen = event.first_seen_at
        event.delete()
        merged += 1
    if first_seen != canonical.first_seen_at:
        canonical.first_seen_at = first_seen
        canonical.save(update_fields=["first_seen_at"])
    from .clustering import refresh_salience

    refresh_salience(canonical)
    return merged


@transaction.atomic
def merge_bridge_pairs(pairs: Iterable[BridgePair]) -> tuple[int, int]:
    """把已发现的桥接对按事件做并查集合并，返回 (事件组数, 合并掉的事件数)。"""
    pairs = list(pairs)
    if not pairs:
        return 0, 0

    parent: dict[int, int] = {}

    def find(pk: int) -> int:
        while parent.get(pk, pk) != pk:
            parent[pk] = parent.get(parent[pk], parent[pk])
            pk = parent[pk]
        return pk

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for pair in pairs:
        left, right = pair.zh.event_id, pair.en.event_id
        if left is not None and right is not None and left != right:
            union(left, right)

    groups: dict[int, list[Event]] = {}
    for event in Event.objects.filter(pk__in=set(parent) | set(parent.values())):
        groups.setdefault(find(event.pk), []).append(event)

    merged = 0
    for members in groups.values():
        merged += merge_event_members(members)
    return len(groups), merged


def merge_cross_language(
    threshold: float = DEFAULT_THRESHOLD,
    window_days: int = DEFAULT_WINDOW_DAYS,
    encoder=encode,
    dry_run: bool = False,
) -> tuple[int, int, int]:
    """运行跨语言桥，返回 (候选对数, 事件组数, 合并掉的事件数)。"""
    articles = list(
        Article.objects.exclude(event=None)
        .only("id", "title", "lang", "published_at", "event_id")
        .order_by("published_at", "id")
    )
    pairs = find_bridge_pairs(
        articles, threshold=threshold, window_days=window_days, encoder=encoder
    )
    if not pairs or dry_run:
        return len(pairs), 0, 0
    groups, merged = merge_bridge_pairs(pairs)
    return len(pairs), groups, merged
