"""入库管道：抓取结果 -> Article 表。

唯一的硬要求是幂等：同一篇文章抓一百次，库里也只有一行。
去重键是 url 的 sha256，不是 url 本身——原因见 core/models.py 里
Article.save 的注释（MySQL 索引键长上限）。

每日上限只作用于 ingest()（增量抓取），不作用于 ingest_items()：
回填历史时应该按天自己控制区间，不能被今天的额度拦住。
"""

import hashlib

from django.utils import timezone

from core.models import Article, Source
from core.normalize import normalize_url

from .sources import ADAPTERS, SOURCE_META


def url_hash(url: str) -> str:
    return hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()


def _source_row(slug: str) -> Source:
    adapter = ADAPTERS[slug]
    meta = SOURCE_META.get(slug, {})
    source, _ = Source.objects.update_or_create(
        slug=slug,
        defaults={
            "name": adapter.DISPLAY_NAME,
            "kind": adapter.KIND,
            "homepage": adapter.HOMEPAGE,
            "feed_url": adapter.FEED_URL,
            "weight": adapter.WEIGHT,
            "lang": str(meta.get("lang", "en")),
            "daily_limit": int(meta.get("daily_limit", 0)),
        },
    )
    return source


def mark_source(slug: str, status: str, error: str = "") -> None:
    """记录一次抓取结果，供 source_report 查看健康度。"""
    Source.objects.filter(slug=slug).update(
        last_status=status,
        last_fetched_at=timezone.now(),
        last_error=error[:500],
    )


def _daily_remaining(source: Source) -> int:
    if not source.daily_limit:
        return 10**9
    used = Article.objects.filter(
        source=source, fetched_at__date=timezone.localdate()
    ).count()
    return max(0, source.daily_limit - used)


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
    if slug not in ADAPTERS:
        raise KeyError(f"未知来源 {slug}，可选：{', '.join(ADAPTERS)}")
    adapter = ADAPTERS[slug]
    source = _source_row(slug)

    remaining = _daily_remaining(source)
    if remaining <= 0:
        return (0, 0)
    effective_limit = min(limit, remaining)

    try:
        items = adapter.fetch(limit=effective_limit)
    except Exception as exc:
        mark_source(slug, "failed", str(exc))
        raise
    result = ingest_items(slug, items)
    mark_source(slug, "ok")
    return result
