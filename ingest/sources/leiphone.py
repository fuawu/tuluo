"""雷峰网 RSS。中文科技媒体，偏 AI 与前沿技术。"""

from .feed import items_from_feed

SLUG = "leiphone"
DISPLAY_NAME = "雷峰网"
KIND = "media"
HOMEPAGE = "https://www.leiphone.com/"
FEED_URL = "https://www.leiphone.com/feed"
WEIGHT = 0.7


def fetch(limit: int = 30):
    return items_from_feed(FEED_URL, limit=limit, lang="zh")
