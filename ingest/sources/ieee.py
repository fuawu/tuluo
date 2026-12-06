"""IEEE Spectrum 的 AI 频道。媒体源，权重 0.7。

它是工程界的老牌媒体，覆盖芯片、机器人、通信、能源等工科方向。
和聚合站不同，它有编辑把关，摘要可以直接作为事件摘要。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "ieee-spectrum"
DISPLAY_NAME = "IEEE Spectrum AI"
KIND = "media"
HOMEPAGE = "https://spectrum.ieee.org/artificial-intelligence"
FEED_URL = "https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
