"""MIT News 的工程学院频道。高校官方发布，权重 0.8。

这是站点扩到“AI + 工科专业”后的关键来源：机械、材料、航空航天、
生物医学等专业的研究进展，不一定带 AI 关键词，但属于本站的覆盖范围。
"""

from .base import RawItem
from .feed import items_from_feed

SLUG = "mit-engineering"
DISPLAY_NAME = "MIT News Engineering"
KIND = "official"
HOMEPAGE = "https://news.mit.edu/topic/engineering"
FEED_URL = "https://news.mit.edu/rss/topic/engineering"
WEIGHT = 0.8


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")
