"""Hacker News，走 Algolia 搜索 API。

选它当第一个源的理由：免费、无 key、返回 JSON、自带 points 和评论数。
后面的 engagement 打分直接能拿到，不用再爬一层页面。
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


def fetch(limit: int = 30) -> list[RawItem]:
    resp = requests.get(
        API,
        params={"query": "AI", "tags": "story", "hitsPerPage": limit},
        timeout=20,
    )
    resp.raise_for_status()

    items: list[RawItem] = []
    for hit in resp.json().get("hits", []):
        title = (hit.get("title") or "").strip()
        if not title:
            continue
        # 有些帖子是纯讨论、没有外链，用 HN 自己的条目页兜底
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}"
        created = hit.get("created_at_i")
        published = (
            datetime.fromtimestamp(int(created), tz=UTC)
            if created
            else datetime.now(UTC)
        )
        items.append(
            RawItem(url=url, title=title, excerpt="", published_at=published, lang="en")
        )
    return items
