"""科创板日报：没有 RSS，抓首页详情链接并从文章页取日期。"""

import re

from .html_list import items_from_html_list

SLUG = "chinastarmarket"
DISPLAY_NAME = "科创板日报"
KIND = "media"
HOMEPAGE = "https://www.chinastarmarket.cn/"
FEED_URL = "https://www.chinastarmarket.cn/"
WEIGHT = 0.7

_LINK_RE = re.compile(r"/detail/\d+$")
_DETAIL_DATE_RE = re.compile(r"(?P<date>\d{4}-\d{2}-\d{2} \d{2}:\d{2})")


def fetch(limit: int = 20):
    return items_from_html_list(
        FEED_URL,
        limit=limit,
        lang="zh",
        link_re=_LINK_RE,
        detail_date_pattern=_DETAIL_DATE_RE,
        detail_tz_offset_hours=8,
        candidate_limit=30,
    )
