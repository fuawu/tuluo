"""arXiv 的 AI 与工科论文。

一手来源：论文本身就是"发布"这个动作，不用等别人转述。
查询覆盖 cs.AI / cs.LG / cs.RO / cs.CE / eess.SY：除了 AI，也把机器人、
计算工程和系统控制纳入站点范围。代价是量大、门槛高，所以它靠来源
权重（1.0）拿到分量，而不是靠条数堆。
"""

import re
from dataclasses import replace

from .base import RawItem
from .feed import items_from_feed

SLUG = "arxiv"
DISPLAY_NAME = "arXiv AI 与工科"
KIND = "official"
HOMEPAGE = "https://arxiv.org/list/cs.AI/recent"
FEED_URL = (
    "https://export.arxiv.org/api/query"
    "?search_query=cat:cs.AI+OR+cat:cs.LG+OR+cat:cs.RO+OR+cat:cs.CE+OR+cat:eess.SY"
    "&sortBy=submittedDate&sortOrder=descending&max_results=50"
)
WEIGHT = 1.0

_VERSION_RE = re.compile(r"v\d+$")


def fetch(limit: int = 30) -> list[RawItem]:
    items = items_from_feed(FEED_URL, limit=limit, lang="en")
    # arXiv 的 abs 链接带版本号（v1、v2），论文修订一次 URL 就变，
    # 会被当成"新文章"重复入库。去掉版本号，修订稿回到原来那一行。
    return [replace(item, url=_VERSION_RE.sub("", item.url)) for item in items]
