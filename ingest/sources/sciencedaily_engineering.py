"""ScienceDaily 工程频道，聚合源，权重 0.3。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "sciencedaily-engineering"
DISPLAY_NAME = "ScienceDaily Engineering"
KIND = "aggregator"
HOMEPAGE = "https://www.sciencedaily.com/news/matter_energy/engineering/"
FEED_URL = "https://www.sciencedaily.com/rss/matter_energy/engineering.xml"
WEIGHT = 0.3


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
