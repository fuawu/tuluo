"""Samsung 全球新闻室。"""

from .feed import items_from_feed

SLUG = "samsung"
DISPLAY_NAME = "Samsung Newsroom"
KIND = "official"
HOMEPAGE = "https://news.samsung.com/global/"
FEED_URL = "https://news.samsung.com/global/feed"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
