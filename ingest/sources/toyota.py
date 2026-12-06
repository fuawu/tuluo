"""Toyota 官方新闻室。"""

from .feed import items_from_feed

SLUG = "toyota"
DISPLAY_NAME = "Toyota Newsroom"
KIND = "official"
HOMEPAGE = "https://pressroom.toyota.com/"
FEED_URL = "https://pressroom.toyota.com/feed/"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
