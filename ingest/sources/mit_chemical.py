"""MIT News 化学工程频道。高校官方发布，权重 0.8。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "mit-chemical"
DISPLAY_NAME = "MIT News Chemical Engineering"
KIND = "official"
HOMEPAGE = "https://news.mit.edu/topic/chemical-engineering"
FEED_URL = "https://news.mit.edu/rss/topic/chemical-engineering"
WEIGHT = 0.8


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
