"""IEEE Spectrum 机器人频道，工程媒体，权重 0.7。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "ieee-robotics"
DISPLAY_NAME = "IEEE Spectrum Robotics"
KIND = "media"
HOMEPAGE = "https://spectrum.ieee.org/robotics"
FEED_URL = "https://spectrum.ieee.org/feeds/topic/robotics.rss"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
