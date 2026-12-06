"""IT之家 RSS。中文科技媒体，补充中文语料与跨语言对。"""

from .feed import items_from_feed

SLUG = "ithome"
DISPLAY_NAME = "IT之家"
KIND = "media"
HOMEPAGE = "https://www.ithome.com/"
FEED_URL = "https://www.ithome.com/rss/"
WEIGHT = 0.7


def fetch(limit: int = 30):
    return items_from_feed(FEED_URL, limit=limit, lang="zh")
