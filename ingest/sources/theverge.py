"""The Verge 的 AI 频道。媒体源，权重 0.7。"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "theverge"
DISPLAY_NAME = "The Verge AI"
KIND = "media"
HOMEPAGE = "https://www.theverge.com/ai-artificial-intelligence"
FEED_URL = "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"
WEIGHT = 0.7


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
