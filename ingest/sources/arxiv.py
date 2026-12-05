"""arXiv cs.AI 的最新论文。

一手来源：论文本身就是"发布"这个动作，不用等别人转述。
代价是量大、门槛高，所以它靠来源权重（1.0）拿到分量，而不是靠条数堆。
"""

import re
from dataclasses import replace

from .base import RawItem
from .feed import items_from_feed

SLUG = "arxiv"
DISPLAY_NAME = "arXiv cs.AI"
KIND = "official"
HOMEPAGE = "https://arxiv.org/list/cs.AI/recent"
FEED_URL = (
    "https://export.arxiv.org/api/query"
    "?search_query=cat:cs.AI&sortBy=submittedDate&sortOrder=descending&max_results=30"
)
WEIGHT = 1.0

_VERSION_RE = re.compile(r"v\d+$")


def fetch(limit: int = 30) -> list[RawItem]:
    items = items_from_feed(FEED_URL, limit=limit, lang="en")
    # arXiv 的 abs 链接带版本号（v1、v2），论文修订一次 URL 就变，
    # 会被当成"新文章"重复入库。去掉版本号，修订稿回到原来那一行。
    return [replace(item, url=_VERSION_RE.sub("", item.url)) for item in items]
