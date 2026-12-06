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
    ieee_aerospace,
    ieee_energy,
    ieee_robotics,
    ieee_semiconductors,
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
    mydrivers,
    nasa,
    openai,
    powermag,
    qbitai,
    sciencedaily,
    sciencedaily_engineering,
    sciencedaily_materials,
    sciencedaily_robotics,
    spacenews,
    techcrunch,
    techxplore,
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
    ieee_aerospace.SLUG: ieee_aerospace,
    ieee_energy.SLUG: ieee_energy,
    ieee_robotics.SLUG: ieee_robotics,
    ieee_semiconductors.SLUG: ieee_semiconductors,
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
    mydrivers.SLUG: mydrivers,
    nasa.SLUG: nasa,
    openai.SLUG: openai,
    powermag.SLUG: powermag,
    qbitai.SLUG: qbitai,
    sciencedaily.SLUG: sciencedaily,
    sciencedaily_engineering.SLUG: sciencedaily_engineering,
    sciencedaily_materials.SLUG: sciencedaily_materials,
    sciencedaily_robotics.SLUG: sciencedaily_robotics,
    spacenews.SLUG: spacenews,
    techcrunch.SLUG: techcrunch,
    techxplore.SLUG: techxplore,
    theverge.SLUG: theverge,
    tmtpost.SLUG: tmtpost,
}

__all__ = ["ADAPTERS", "RawItem", "SOURCE_META"]
