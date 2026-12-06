"""钛媒体 RSS。中文科技与商业媒体，补充产业侧报道。"""

from .feed import items_from_feed

SLUG = "tmtpost"
DISPLAY_NAME = "钛媒体"
KIND = "media"
HOMEPAGE = "https://www.tmtpost.com/"
FEED_URL = "https://www.tmtpost.com/rss.xml"
WEIGHT = 0.7


def fetch(limit: int = 30):
    return items_from_feed(FEED_URL, limit=limit, lang="zh")
