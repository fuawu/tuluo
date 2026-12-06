"""ScienceDaily 的 AI 频道。聚合站，权重 0.3。

它把各校新闻稿汇总成科普稿，覆盖面广但一手性弱；权重低是刻意的：
同样的研究，MIT News 或论文原文应该排在它前面。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "sciencedaily-ai"
DISPLAY_NAME = "ScienceDaily AI"
KIND = "aggregator"
HOMEPAGE = "https://www.sciencedaily.com/news/computers_math/artificial_intelligence/"
FEED_URL = "https://www.sciencedaily.com/rss/computers_math/artificial_intelligence.xml"
WEIGHT = 0.3


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
