"""Google DeepMind 官方博客。"""

from .feed import items_from_feed

SLUG = "deepmind"
DISPLAY_NAME = "Google DeepMind"
KIND = "official"
HOMEPAGE = "https://deepmind.google/"
FEED_URL = "https://deepmind.google/blog/rss.xml"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
