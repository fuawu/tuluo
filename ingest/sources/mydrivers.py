"""快科技（mydrivers）中文科技媒体，覆盖硬件、汽车、AI 与消费电子。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "mydrivers"
DISPLAY_NAME = "快科技"
KIND = "media"
HOMEPAGE = "https://www.mydrivers.com/"
FEED_URL = "https://rss.mydrivers.com/rss.aspx?Tid=1"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="zh")
