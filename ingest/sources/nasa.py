"""NASA 官方新闻，官方源，权重 0.8。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "nasa"
DISPLAY_NAME = "NASA"
KIND = "official"
HOMEPAGE = "https://www.nasa.gov/"
FEED_URL = "https://www.nasa.gov/rss/dyn/breaking_news.rss"
WEIGHT = 0.8


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
