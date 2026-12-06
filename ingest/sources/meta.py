"""来源元数据：语言、每日入库上限与抓取间隔。

单独放一张表，而不是写进每个适配器：语言、限流和轮询节奏属于运营策略，
不是抓取逻辑。调整这些数字不应该改适配器代码。

daily_limit = 0 表示不限。回填历史（backfill）走 ingest_items，不受此限。
当前策略：中文媒体 30 条/天；英文综合源 10 条/天（arXiv 20，HN 20）；
权威中文站与官方公司新闻室各 20 / 5 条/天，避免单一来源刷屏。
目的是压低单一英文聚合源占比，让中文与工科来源有稳定输入。

interval_minutes 是可选覆盖；没有写时按适配器的 KIND 取默认值：
aggregator 60 分钟、media 120 分钟、official 240 分钟。
"""

KIND_INTERVAL_MINUTES = {"aggregator": 60, "media": 120, "official": 240}
DEFAULT_INTERVAL_MINUTES = 120

SOURCE_META: dict[str, dict[str, object]] = {
    "anthropic": {"lang": "en", "daily_limit": 5},
    "apple": {"lang": "en", "daily_limit": 5},
    "arxiv": {"lang": "en", "daily_limit": 20, "interval_minutes": 360},
    "chinastarmarket": {"lang": "zh", "daily_limit": 20},
    "constructiondive": {"lang": "en", "daily_limit": 10},
    "deepmind": {"lang": "en", "daily_limit": 5},
    "hackernews": {"lang": "en", "daily_limit": 20},
    "ieee-aerospace": {"lang": "en", "daily_limit": 10},
    "ieee-energy": {"lang": "en", "daily_limit": 10},
    "ieee-robotics": {"lang": "en", "daily_limit": 10},
    "ieee-semiconductors": {"lang": "en", "daily_limit": 10},
    "ieee-spectrum": {"lang": "en", "daily_limit": 10},
    "ifanr": {"lang": "zh", "daily_limit": 30},
    "insideevs": {"lang": "en", "daily_limit": 10},
    "ithome": {"lang": "zh", "daily_limit": 30},
    "leiphone": {"lang": "zh", "daily_limit": 30},
    "meta": {"lang": "en", "daily_limit": 5},
    "miit": {"lang": "zh", "daily_limit": 10},
    "mit-ai": {"lang": "en", "daily_limit": 10},
    "mit-biological": {"lang": "en", "daily_limit": 10},
    "mit-chemical": {"lang": "en", "daily_limit": 10},
    "mit-engineering": {"lang": "en", "daily_limit": 10},
    "mit-materials": {"lang": "en", "daily_limit": 10},
    "mit-mechanical": {"lang": "en", "daily_limit": 10},
    "msr": {"lang": "en", "daily_limit": 5},
    "mydrivers": {"lang": "zh", "daily_limit": 30},
    "nasa": {"lang": "en", "daily_limit": 10},
    "nvidia": {"lang": "en", "daily_limit": 5},
    "openai": {"lang": "en", "daily_limit": 10},
    "powermag": {"lang": "en", "daily_limit": 10},
    "qbitai": {"lang": "zh", "daily_limit": 30},
    "samsung": {"lang": "en", "daily_limit": 5},
    "sciencedaily-ai": {"lang": "en", "daily_limit": 10},
    "sciencedaily-engineering": {"lang": "en", "daily_limit": 10},
    "sciencedaily-materials": {"lang": "en", "daily_limit": 10},
    "sciencedaily-robotics": {"lang": "en", "daily_limit": 10},
    "spacenews": {"lang": "en", "daily_limit": 10},
    "stdaily": {"lang": "zh", "daily_limit": 20},
    "techcrunch": {"lang": "en", "daily_limit": 10},
    "techxplore": {"lang": "en", "daily_limit": 10},
    "theverge": {"lang": "en", "daily_limit": 10},
    "tmtpost": {"lang": "zh", "daily_limit": 30},
    "toyota": {"lang": "en", "daily_limit": 5},
    "woshipm": {"lang": "zh", "daily_limit": 15},
    "xinhua-tech": {"lang": "zh", "daily_limit": 20},
}
