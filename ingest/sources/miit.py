"""工业和信息化部科技司：只保留与 AI、工科和产业相关的标题。"""

import re

from .html_list import items_from_html_list

SLUG = "miit"
DISPLAY_NAME = "工业和信息化部"
KIND = "official"
HOMEPAGE = "https://www.miit.gov.cn/"
FEED_URL = "https://www.miit.gov.cn/jgsj/kjs/index.html"
WEIGHT = 0.8

_LINK_RE = re.compile(
    r"/jgsj/kjs/(?:gzdt|wjfb|jscx|ghzc)/(?:[^/]+/)*art/\d{4}/art_[0-9a-f]+\.html$"
)
_TITLE_RE = re.compile(
    "人工智能|AI|大模型|算力|芯片|集成电路|半导体|通信|5G|6G|"
    "工业互联网|机器人|智能制造|新能源汽车|航空|航天|船舶|海洋工程|"
    "新材料|生物制造|脑机|量子|氢能|储能|高端装备|智能工厂|"
    "数字化转型|工业软件|网络安全|数据安全|传感器|稀土|钢铁|"
    "有色金属|石化化工|医药|医疗器械|机械|电气|电子|汽车|能源|"
    "环境工程|环境保护|生态环境|土木|水利|矿业"
)
_DETAIL_DATE_RE = re.compile(
    r'name="PubDate" content="(?P<date>\d{4}-\d{2}-\d{2} \d{2}:\d{2})"'
)


def fetch(limit: int = 20):
    items = items_from_html_list(
        FEED_URL,
        limit=limit * 2,
        lang="zh",
        link_re=_LINK_RE,
        title_re=_TITLE_RE,
        detail_date_pattern=_DETAIL_DATE_RE,
        detail_tz_offset_hours=8,
        candidate_limit=20,
    )
    unique = []
    seen = set()
    for item in items:
        if item.title in seen:
            continue
        seen.add(item.title)
        unique.append(item)
    return unique[:limit]
