"""人人都是产品经理：标准 RSS，作为 AI 产品与商业内容的低权重补充。"""

from .feed import items_from_feed

SLUG = "woshipm"
DISPLAY_NAME = "人人都是产品经理"
KIND = "media"
HOMEPAGE = "https://www.woshipm.com/"
FEED_URL = "https://www.woshipm.com/feed"
WEIGHT = 0.5


def fetch(limit: int = 30):
    return items_from_feed(FEED_URL, limit=limit, lang="zh")
