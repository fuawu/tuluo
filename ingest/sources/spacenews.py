"""SpaceNews 的航天频道。媒体源，权重 0.7。

覆盖发射、卫星、航天政策与商业航天，补航空航天专业；不是天文科普。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "spacenews"
DISPLAY_NAME = "SpaceNews"
KIND = "media"
HOMEPAGE = "https://spacenews.com/"
FEED_URL = "https://spacenews.com/feed/"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
