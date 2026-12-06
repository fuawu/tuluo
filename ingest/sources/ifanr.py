"""爱范儿 RSS。中文科技媒体，覆盖全球 AI 与消费电子，补跨语言同事件对。"""

from .feed import items_from_feed

SLUG = "ifanr"
DISPLAY_NAME = "爱范儿"
KIND = "media"
HOMEPAGE = "https://www.ifanr.com/"
FEED_URL = "https://www.ifanr.com/feed"
WEIGHT = 0.7


def fetch(limit: int = 30):
    return items_from_feed(FEED_URL, limit=limit, lang="zh")
