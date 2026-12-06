"""Tech Xplore 工程技术新闻，媒体源，权重 0.7。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "techxplore"
DISPLAY_NAME = "Tech Xplore"
KIND = "media"
HOMEPAGE = "https://techxplore.com/"
FEED_URL = "https://techxplore.com/rss-feed/"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
