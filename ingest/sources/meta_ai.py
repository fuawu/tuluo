"""Meta 官方新闻室。模块名避开 sources/meta.py 的来源元数据表。"""

from .feed import items_from_feed

SLUG = "meta"
DISPLAY_NAME = "Meta Newsroom"
KIND = "official"
HOMEPAGE = "https://about.fb.com/"
FEED_URL = "https://about.fb.com/feed/"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
