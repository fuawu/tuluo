"""InsideEVs 的电动车频道。媒体源，权重 0.7。

它只报道电动车、电池与充电基础设施，正好补车辆工程，不混入燃油车评测。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "insideevs"
DISPLAY_NAME = "InsideEVs"
KIND = "media"
HOMEPAGE = "https://insideevs.com/"
FEED_URL = "https://insideevs.com/rss/articles/all/"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
