"""POWER Magazine 的电力行业频道。媒体源，权重 0.7。

覆盖发电、电网、输配电与电力项目，是电气工程少有的持续更新的英文来源。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "powermag"
DISPLAY_NAME = "POWER Magazine"
KIND = "media"
HOMEPAGE = "https://www.powermag.com/"
FEED_URL = "https://www.powermag.com/feed/"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
