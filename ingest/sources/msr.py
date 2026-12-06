"""Microsoft Research 官方博客。"""

from .feed import items_from_feed

SLUG = "msr"
DISPLAY_NAME = "Microsoft Research"
KIND = "official"
HOMEPAGE = "https://www.microsoft.com/en-us/research/"
FEED_URL = "https://www.microsoft.com/en-us/research/feed/"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
