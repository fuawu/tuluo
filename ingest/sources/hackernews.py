"""Hacker News，走 Algolia 搜索 API。

选它当第一个源的理由：免费、无 key、返回 JSON、自带 points 和评论数。
后面的 engagement 打分直接能拿到，不用再爬一层页面。

它还有第二个用处：Algolia 支持按 created_at_i 过滤和翻页，所以只有它能
把"过去一个月"的历史数据捞回来，用来回放里程碑规则。RSS 源做不到这件事——
RSS 只给最新十几条，历史要另写爬虫。
"""

from datetime import UTC, datetime

import requests

from .base import RawItem

SLUG = "hackernews"
DISPLAY_NAME = "Hacker News"
KIND = "aggregator"
HOMEPAGE = "https://news.ycombinator.com/"
FEED_URL = "https://hn.algolia.com/api/v1/search_by_date?query=AI&tags=story"
WEIGHT = 0.3

API = "https://hn.algolia.com/api/v1/search_by_date"
# 翻页上限：防止某个查询在坏数据上无限翻页。
MAX_PAGES = 10


def _to_item(hit: dict) -> RawItem | None:
    title = (hit.get("title") or "").strip()
    if not title:
        return None
    # 有些帖子是纯讨论、没有外链，用 HN 自己的条目页兜底
    url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}"
    created = hit.get("created_at_i")
    published = (
        datetime.fromtimestamp(int(created), tz=UTC) if created else datetime.now(UTC)
    )
    return RawItem(url=url, title=title, excerpt="", published_at=published, lang="en")


def fetch(limit: int = 30) -> list[RawItem]:
    resp = requests.get(
        API,
        params={"query": "AI", "tags": "story", "hitsPerPage": limit},
        timeout=20,
    )
    resp.raise_for_status()

    items: list[RawItem] = []
    for hit in resp.json().get("hits", []):
        item = _to_item(hit)
        if item:
            items.append(item)
    return items


def fetch_range(start: datetime, end: datetime, limit: int = 100) -> list[RawItem]:
    """抓 [start, end) 区间内的帖子，用于回填历史。

    Algolia 的 created_at_i 是"提交时间"，不是文章发布时间，但对回放来说
    提交时间才是"我们什么时候能看到它"，正好是需要的语义。
    """
    items: list[RawItem] = []
    page = 0
    while len(items) < limit and page < MAX_PAGES:
        resp = requests.get(
            API,
            params={
                "query": "AI",
                "tags": "story",
                "numericFilters": (
                    f"created_at_i>={int(start.timestamp())},"
                    f"created_at_i<{int(end.timestamp())}"
                ),
                "hitsPerPage": 100,
                "page": page,
            },
            timeout=20,
        )
        resp.raise_for_status()
        hits = resp.json().get("hits", [])
        if not hits:
            break
        for hit in hits:
            item = _to_item(hit)
            if item:
                items.append(item)
        page += 1
    return items[:limit]
