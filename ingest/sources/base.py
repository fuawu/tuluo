from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class RawItem:
    """一条还没入库的原始条目。

    published_at 必须是带时区的 UTC 时间。适配器负责把各家格式的
    pubDate / created_at_i 统一成本结构，后面的代码不再操心时区。
    """

    url: str
    title: str
    excerpt: str
    published_at: datetime
    lang: str = "zh"
