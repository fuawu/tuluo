"""Construction Dive 的土木与建筑频道。媒体源，权重 0.7。

覆盖工程承包、基建项目与建材，标题里往往不写“土木”，但频道本身就是证据。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "constructiondive"
DISPLAY_NAME = "Construction Dive"
KIND = "media"
HOMEPAGE = "https://www.constructiondive.com/"
FEED_URL = "https://www.constructiondive.com/feeds/news/"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
