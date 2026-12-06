"""IEEE Spectrum 能源频道，工程媒体，权重 0.7。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "ieee-energy"
DISPLAY_NAME = "IEEE Spectrum Energy"
KIND = "media"
HOMEPAGE = "https://spectrum.ieee.org/energy"
FEED_URL = "https://spectrum.ieee.org/feeds/topic/energy.rss"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
