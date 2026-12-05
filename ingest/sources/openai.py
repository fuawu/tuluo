"""OpenAI 官方新闻。

官方博客是这件事本身的第一现场，所以 KIND=official、权重 1.0。
官方源少而准，媒体源多而杂——两者在重要度公式里的分量必须不一样。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "openai"
DISPLAY_NAME = "OpenAI News"
KIND = "official"
HOMEPAGE = "https://openai.com/news/"
FEED_URL = "https://openai.com/news/rss.xml"
WEIGHT = 1.0


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
