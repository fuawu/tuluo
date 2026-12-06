"""MIT News 的 AI 频道。高校官方发布，权重 0.8。

一手性介于论文和媒体之间：它报道的是本校研究，但已经过宣传部门改写。
放在 official 维度，是为了压过普通转载，而不是等同于论文。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "mit-ai"
DISPLAY_NAME = "MIT News AI"
KIND = "official"
HOMEPAGE = "https://news.mit.edu/topic/artificial-intelligence2"
FEED_URL = "https://news.mit.edu/rss/topic/artificial-intelligence2"
WEIGHT = 0.8


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
