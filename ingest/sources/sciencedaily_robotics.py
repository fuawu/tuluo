"""ScienceDaily 机器人频道，聚合源，权重 0.3。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "sciencedaily-robotics"
DISPLAY_NAME = "ScienceDaily Robotics"
KIND = "aggregator"
HOMEPAGE = "https://www.sciencedaily.com/news/computers_math/robotics/"
FEED_URL = "https://www.sciencedaily.com/rss/computers_math/robotics.xml"
WEIGHT = 0.3


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
