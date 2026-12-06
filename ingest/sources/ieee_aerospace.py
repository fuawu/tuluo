"""IEEE Spectrum 航空航天频道，工程媒体，权重 0.7。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "ieee-aerospace"
DISPLAY_NAME = "IEEE Spectrum Aerospace"
KIND = "media"
HOMEPAGE = "https://spectrum.ieee.org/aerospace"
FEED_URL = "https://spectrum.ieee.org/feeds/topic/aerospace.rss"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
