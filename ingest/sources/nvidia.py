"""NVIDIA 官方新闻室。"""

from .feed import items_from_feed

SLUG = "nvidia"
DISPLAY_NAME = "NVIDIA Newsroom"
KIND = "official"
HOMEPAGE = "https://nvidianews.nvidia.com/"
FEED_URL = "https://nvidianews.nvidia.com/rss.xml"
WEIGHT = 0.8


def fetch(limit: int = 20):
    return items_from_feed(FEED_URL, limit=limit, lang="en")
