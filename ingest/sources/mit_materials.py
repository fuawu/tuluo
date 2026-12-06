"""MIT News 材料科学与工程频道。高校官方发布，权重 0.8。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "mit-materials"
DISPLAY_NAME = "MIT News Materials Science and Engineering"
KIND = "official"
HOMEPAGE = "https://news.mit.edu/topic/materials-science-and-engineering"
FEED_URL = "https://news.mit.edu/rss/topic/materials-science-and-engineering"
WEIGHT = 0.8


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
