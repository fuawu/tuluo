"""TechCrunch 的 AI 频道。媒体源，权重 0.7。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "techcrunch"
DISPLAY_NAME = "TechCrunch AI"
KIND = "media"
HOMEPAGE = "https://techcrunch.com/category/artificial-intelligence/"
FEED_URL = "https://techcrunch.com/category/artificial-intelligence/feed/"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
