"""把标题映射成可解释的多维标签。

标签不是越多越好。这里的原则是**宁缺毋滥**：

* 只从标题里找证据，不把摘要里的泛词也算上；
* 每个维度用受控词表，不用自由文本；
* 每条规则只收辨识度高的词（例如收"AI safety"不收单独的"安全"）；
* 每个维度有数量上限，事件类型最多一个。

维度：
    domain  领域（大模型 / 智能体 / 芯片……）
    theme   主题（开源）
    event   事件类型（发布 / 融资 / 政策 / 研究 / 事故）
    region  地区（中国 / 美国 / 欧盟……）
    org     组织（OpenAI / 英伟达……）

时间不在这里做标签：Event.first_seen_at 已经是字段，重复成"2026"标签
只会制造无用标签。Category 也不在这里：它是站点栏目（现在只有 ai），
不是事件属性。

规则改了以后跑 manage.py classify_topics 全量重算即可。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

DOMAIN = "domain"
THEME = "theme"
EVENT = "event"
REGION = "region"
ORG = "org"

KIND_LABELS: tuple[tuple[str, str], ...] = (
    (DOMAIN, "领域"),
    (THEME, "主题"),
    (EVENT, "事件类型"),
    (REGION, "地区"),
    (ORG, "组织"),
)

# 每个维度最多留几个。事件类型只留一个：一条新闻通常只有一个主类型。
KIND_LIMITS: dict[str, int] = {
    DOMAIN: 2,
    THEME: 1,
    EVENT: 1,
    REGION: 2,
    ORG: 2,
}
KIND_ORDER: tuple[str, ...] = tuple(kind for kind, _ in KIND_LABELS)
MAX_TAGS = 6


@dataclass(frozen=True)
class TopicRule:
    """一条标签规则。slug 是稳定标识，改展示名不影响历史数据。"""

    slug: str
    name: str
    kind: str
    keywords: tuple[str, ...]
    priority: int = 0
    # 命中这些词就不贴该标签（例如"发布会推迟"不是产品发布）。
    negatives: tuple[str, ...] = ()


TOPICS: tuple[TopicRule, ...] = (
    # ---- 领域 ----
    TopicRule(
        "llm",
        "大模型",
        DOMAIN,
        (
            "大模型",
            "语言模型",
            "基座模型",
            "生成式",
            "多模态",
            "llm",
            "llms",
            "gpt",
            "chatgpt",
            "claude",
            "gemini",
            "llama",
            "qwen",
            "deepseek",
            "mistral",
            "transformer",
            "multimodal",
        ),
    ),
    TopicRule(
        "agents",
        "智能体",
        DOMAIN,
        (
            "智能体",
            "多智能体",
            "工具调用",
            "ai agent",
            "ai agents",
            "agentic",
            "mcp",
            "multi-agent",
            "tool use",
            "tool calling",
        ),
    ),
    TopicRule(
        "chips",
        "芯片与算力",
        DOMAIN,
        (
            "芯片",
            "算力",
            "英伟达",
            "nvidia",
            "gpu",
            "gpus",
            "tpu",
            "cuda",
            "hbm",
            "半导体",
            "semiconductor",
            "晶圆",
        ),
    ),
    TopicRule(
        "robotics",
        "机器人与具身智能",
        DOMAIN,
        (
            "机器人",
            "具身",
            "人形",
            "自动驾驶",
            "无人机",
            "robot",
            "robots",
            "humanoid",
            "self-driving",
            "autonomous driving",
            "drone",
        ),
    ),
    TopicRule(
        "safety",
        "安全与对齐",
        DOMAIN,
        (
            "对齐",
            "幻觉",
            "越狱",
            "深伪",
            "ai 安全",
            "ai safety",
            "模型安全",
            "alignment",
            "jailbreak",
            "deepfake",
            "hallucination",
        ),
    ),
    # ---- 主题 ----
    TopicRule(
        "open-source",
        "开源",
        THEME,
        ("开源", "open-source", "open source", "开放权重", "open weights"),
    ),
    # ---- 事件类型 ----
    TopicRule(
        "release",
        "产品发布",
        EVENT,
        (
            "发布",
            "推出",
            "上线",
            "开售",
            "正式发布",
            "unveil",
            "unveils",
            "release",
            "releases",
            "released",
            "ships",
        ),
        priority=10,
        negatives=(
            "推迟",
            "延期",
            "取消",
            "传闻",
            "否认",
            "跳票",
            "delayed",
            "postponed",
            "spacex",
            "rocket",
            "satellite",
            "unreleased",
            "not released",
            "press release",
            "press releases",
            "records",
            "documents",
            "statement",
            "unsafe to release",
        ),
    ),
    TopicRule(
        "industry",
        "融资与并购",
        EVENT,
        (
            "融资",
            "收购",
            "并购",
            "估值",
            "上市",
            "财报",
            "营收",
            "裁员",
            "ipo",
            "funding",
            "seed round",
            "series a",
            "series b",
            "series c",
            "buyout",
            "acquisition",
            "acquires",
            "acquired",
            "valuation",
            "layoffs",
        ),
        priority=30,
    ),
    TopicRule(
        "policy",
        "政策与监管",
        EVENT,
        (
            "监管",
            "法案",
            "政策",
            "禁令",
            "诉讼",
            "版权",
            "合规",
            "白宫",
            "反垄断",
            "regulation",
            "lawsuit",
            "executive order",
            "antitrust",
            "ban",
            "bans",
        ),
        priority=40,
    ),
    TopicRule(
        "research",
        "研究与论文",
        EVENT,
        (
            "论文",
            "预印本",
            "arxiv",
            "benchmark",
            "sota",
            "neurips",
            "icml",
            "iclr",
            "研究显示",
            "研究发现",
            "研究团队",
        ),
        priority=20,
    ),
    TopicRule(
        "incident",
        "事故与故障",
        EVENT,
        (
            "事故",
            "宕机",
            "泄露",
            "漏洞",
            "崩溃",
            "outage",
            "leak",
            "breach",
            "incident",
        ),
        negatives=(
            "zero-leak",
            "zero leak",
            "leak-proof",
            "leakproof",
            "scanner",
            "incident-response",
            "incident response",
            "incident mitigation",
        ),
        priority=50,
    ),
    # ---- 地区 ----
    TopicRule(
        "cn",
        "中国",
        REGION,
        ("中国", "北京", "上海", "深圳", "杭州", "广州", "中方", "china", "chinese", "beijing"),
    ),
    TopicRule(
        "us",
        "美国",
        REGION,
        (
            "美国",
            "华盛顿",
            "白宫",
            "加州",
            "硅谷",
            "united states",
            "u.s.",
            "america",
            "washington",
            "california",
            "silicon valley",
        ),
    ),
    TopicRule(
        "eu",
        "欧洲",
        REGION,
        ("欧盟", "欧洲", "eu", "europe", "european union", "brussels", "布鲁塞尔"),
    ),
    TopicRule("jp", "日本", REGION, ("日本", "japan", "tokyo", "东京")),
    TopicRule("kr", "韩国", REGION, ("韩国", "south korea", "seoul", "首尔")),
    TopicRule(
        "uk", "英国", REGION, ("英国", "united kingdom", "britain", "british", "london", "伦敦")
    ),
    # ---- 组织 ----
    TopicRule("openai", "OpenAI", ORG, ("openai",)),
    TopicRule("nvidia", "英伟达", ORG, ("nvidia", "英伟达")),
    TopicRule("anthropic", "Anthropic", ORG, ("anthropic",)),
    TopicRule("google", "谷歌", ORG, ("google", "谷歌", "deepmind")),
    TopicRule("microsoft", "微软", ORG, ("microsoft", "微软")),
    TopicRule("meta", "Meta", ORG, ("meta", "facebook")),
    TopicRule("bytedance", "字节跳动", ORG, ("bytedance", "字节跳动")),
    TopicRule("alibaba", "阿里巴巴", ORG, ("alibaba", "阿里巴巴")),
    TopicRule("tencent", "腾讯", ORG, ("tencent", "腾讯")),
    TopicRule("deepseek", "深度求索", ORG, ("deepseek", "深度求索")),
    TopicRule("apple", "苹果", ORG, ("apple", "苹果")),
    TopicRule("tesla", "特斯拉", ORG, ("tesla", "特斯拉")),
    TopicRule("amazon", "亚马逊", ORG, ("amazon", "亚马逊", "aws")),
    TopicRule("xai", "xAI", ORG, ("xai", "x.ai")),
)

TOPIC_NAMES: dict[str, str] = {rule.slug: rule.name for rule in TOPICS}
TOPIC_KINDS: dict[str, str] = {rule.slug: rule.kind for rule in TOPICS}

_ASCII_RE = re.compile(r"[a-z0-9][a-z0-9 \-]*")


def _pattern_for(keyword: str) -> re.Pattern[str] | None:
    """英文词用边界；中文词返回 None，表示直接做子串匹配。"""
    lowered = keyword.lower()
    if _ASCII_RE.fullmatch(lowered) is None:
        return None
    return re.compile(r"(?<![a-z0-9])" + re.escape(lowered) + r"(?![a-z0-9])")


@dataclass(frozen=True)
class _CompiledRule:
    rule: TopicRule
    keywords: tuple[tuple[str, re.Pattern[str] | None], ...]
    negatives: tuple[tuple[str, re.Pattern[str] | None], ...]


_COMPILED: tuple[_CompiledRule, ...] = tuple(
    _CompiledRule(
        rule=rule,
        keywords=tuple((word, _pattern_for(word)) for word in rule.keywords),
        negatives=tuple((word, _pattern_for(word)) for word in rule.negatives),
    )
    for rule in TOPICS
)


def _matches(needle: str, pattern: re.Pattern[str] | None, text: str) -> bool:
    if pattern is None:
        return needle.lower() in text
    return pattern.search(text) is not None


def topics_for_text(text: str) -> set[str]:
    """返回这段文字命中的标签 slug 集合。

    只对标题使用，不要传摘要。返回结果已经按维度限量。
    """
    if not text:
        return set()
    normalized = unicodedata.normalize("NFKC", text).lower()

    by_kind: dict[str, list[TopicRule]] = {}
    for compiled in _COMPILED:
        rule = compiled.rule
        if any(_matches(word, pattern, normalized) for word, pattern in compiled.negatives):
            continue
        if not any(_matches(word, pattern, normalized) for word, pattern in compiled.keywords):
            continue
        by_kind.setdefault(rule.kind, []).append(rule)

    chosen: list[str] = []
    for kind in KIND_ORDER:
        rules = sorted(by_kind.get(kind, []), key=lambda item: (-item.priority, item.slug))
        chosen.extend(rule.slug for rule in rules[: KIND_LIMITS[kind]])
    return set(chosen[:MAX_TAGS])
