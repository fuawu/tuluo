"""Apple Newsroom。"""

from .feed import items_from_feed

SLUG = "apple"
DISPLAY_NAME = "Apple Newsroom"
KIND = "official"
HOMEPAGE = "https://www.apple.com/newsroom/"
FEED_URL = "https://www.apple.com/newsroom/rss-feed.rss"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
