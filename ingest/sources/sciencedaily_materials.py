"""ScienceDaily 材料科学频道，聚合源，权重 0.3。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "sciencedaily-materials"
DISPLAY_NAME = "ScienceDaily Materials Science"
KIND = "aggregator"
HOMEPAGE = "https://www.sciencedaily.com/news/matter_energy/materials_science/"
FEED_URL = "https://www.sciencedaily.com/rss/matter_energy/materials_science.xml"
WEIGHT = 0.3


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
