"""数据源注册表。

加一个新来源 = 在本目录新建一个模块，实现 SLUG/DISPLAY_NAME/KIND/
HOMEPAGE/FEED_URL/WEIGHT 和 fetch()，然后在 ADAPTERS 里加一行。
语言与每日上限集中在 meta.py，运营策略不写进抓取逻辑。
"""

from . import (
    arxiv,
    constructiondive,
    hackernews,
    ieee,
    ifanr,
    insideevs,
    ithome,
    leiphone,
    mit_ai,
    mit_biological,
    mit_chemical,
    mit_engineering,
    mit_materials,
    mit_mechanical,
    openai,
    powermag,
    qbitai,
    sciencedaily,
    spacenews,
    techcrunch,
    theverge,
    tmtpost,
)
from .base import RawItem
from .meta import SOURCE_META

ADAPTERS = {
    arxiv.SLUG: arxiv,
    constructiondive.SLUG: constructiondive,
    hackernews.SLUG: hackernews,
    ieee.SLUG: ieee,
    ifanr.SLUG: ifanr,
    insideevs.SLUG: insideevs,
    ithome.SLUG: ithome,
    leiphone.SLUG: leiphone,
    mit_ai.SLUG: mit_ai,
    mit_biological.SLUG: mit_biological,
    mit_chemical.SLUG: mit_chemical,
    mit_engineering.SLUG: mit_engineering,
    mit_materials.SLUG: mit_materials,
    mit_mechanical.SLUG: mit_mechanical,
    openai.SLUG: openai,
    powermag.SLUG: powermag,
    qbitai.SLUG: qbitai,
    sciencedaily.SLUG: sciencedaily,
    spacenews.SLUG: spacenews,
    techcrunch.SLUG: techcrunch,
    theverge.SLUG: theverge,
    tmtpost.SLUG: tmtpost,
}

__all__ = ["ADAPTERS", "RawItem", "SOURCE_META"]
