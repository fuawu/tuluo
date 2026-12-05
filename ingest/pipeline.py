"""入库管道：抓取结果 -> Article 表。

唯一的硬要求是幂等：同一篇文章抓一百次，库里也只有一行。
去重键是 url 的 sha256，不是 url 本身——原因见 core/models.py 里
Article.save 的注释（MySQL 索引键长上限）。
"""

import hashlib

from core.models import Article, Source
from core.normalize import normalize_url

from .sources import ADAPTERS


def url_hash(url: str) -> str:
    return hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()


def _source_row(slug: str) -> Source:
    adapter = ADAPTERS[slug]
    source, _ = Source.objects.get_or_create(
        slug=slug,
        defaults={
            "name": adapter.DISPLAY_NAME,
            "kind": adapter.KIND,
            "homepage": adapter.HOMEPAGE,
            "feed_url": adapter.FEED_URL,
            "weight": adapter.WEIGHT,
        },
    )
    return source


def ingest_items(slug: str, items: list) -> tuple[int, int]:
    """把一批已经抓到的条目写进库，返回 (新增数, 已存在数)。

    抓取和入库分开，是为了让回填历史时能自己控制时间区间，而不用假装
    "最新 30 条"就是某个历史时段。
    """
    if slug not in ADAPTERS:
        raise KeyError(f"未知来源 {slug}，可选：{', '.join(ADAPTERS)}")

    source = _source_row(slug)
    created = existing = 0

    for item in items:
        _, was_created = Article.objects.get_or_create(
            url_hash=url_hash(item.url),
            defaults={
                "source": source,
                "url": item.url,
                "title": item.title,
                "excerpt": item.excerpt,
                "published_at": item.published_at,
                "lang": item.lang,
            },
        )
        if was_created:
            created += 1
        else:
            existing += 1

    return created, existing


def ingest(slug: str, limit: int = 30) -> tuple[int, int]:
    """把某个来源的最新条目写进库，返回 (新增数, 已存在数)。"""
    adapter = ADAPTERS[slug]
    return ingest_items(slug, adapter.fetch(limit=limit))
