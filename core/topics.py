"""把标题映射成主题标签。

这里刻意不用模型：v0 需要的是**可解释、可测试、改一行就重跑**的规则。
等标注数据够了，再把这份规则当 baseline，和向量分类器比。

规则只做一件事：在标题 + 摘要里找关键词，命中就贴一个标签，允许多贴。
中文按子串匹配，英文按词边界匹配（避免 "ai" 命中 "said" 这类事故）。
"""

from __future__ import annotations

import re
import unicodedata

# slug, 展示名, 关键词。slug 是稳定标识，改名不影响历史数据。
TOPICS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "llm",
        "大模型",
        (
            "大模型",
            "语言模型",
            "生成式",
            "多模态",
            "llm",
            "llms",
            "gpt",
            "chatgpt",
            "openai",
            "anthropic",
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
    (
        "agents",
        "智能体",
        ("智能体", "agent", "agents", "mcp", "工具调用", "autonomous", "multi-agent"),
    ),
    (
        "chips",
        "芯片与算力",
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
            "数据中心",
        ),
    ),
    (
        "open-source",
        "开源",
        ("开源", "open-source", "open source", "github", "hugging face", "huggingface", "权重"),
    ),
    (
        "research",
        "研究与论文",
        (
            "论文",
            "预印本",
            "研究",
            "学术",
            "paper",
            "papers",
            "arxiv",
            "benchmark",
            "sota",
            "neurips",
            "icml",
            "iclr",
        ),
    ),
    (
        "policy",
        "政策与监管",
        (
            "监管",
            "法案",
            "政策",
            "白宫",
            "欧盟",
            "版权",
            "诉讼",
            "禁令",
            "合规",
            "隐私",
            "lawsuit",
            "regulation",
            "executive order",
        ),
    ),
    (
        "robotics",
        "机器人与自动驾驶",
        (
            "机器人",
            "具身",
            "自动驾驶",
            "无人机",
            "robot",
            "robots",
            "humanoid",
            "autonomous driving",
            "self-driving",
            "drone",
        ),
    ),
    (
        "industry",
        "公司与资本",
        (
            "融资",
            "收购",
            "裁员",
            "营收",
            "估值",
            "上市",
            "财报",
            "ipo",
            "funding",
            "acquisition",
            "valuation",
            "layoffs",
        ),
    ),
    (
        "safety",
        "安全与对齐",
        (
            "对齐",
            "幻觉",
            "越狱",
            "深伪",
            "安全",
            "alignment",
            "jailbreak",
            "safety",
            "deepfake",
        ),
    ),
)

TOPIC_NAMES: dict[str, str] = {slug: name for slug, name, _ in TOPICS}

_ASCII_RE = re.compile(r"[a-z0-9][a-z0-9 \-]*")


def _pattern_for(keyword: str) -> re.Pattern[str] | None:
    """英文词用边界，中文词返回 None 表示直接子串匹配。"""
    lowered = keyword.lower()
    if _ASCII_RE.fullmatch(lowered) is None:
        return None
    return re.compile(r"(?<![a-z0-9])" + re.escape(lowered) + r"(?![a-z0-9])")


_COMPILED: tuple[tuple[str, tuple[tuple[str, re.Pattern[str] | None], ...]], ...] = tuple(
    (
        slug,
        tuple((keyword, _pattern_for(keyword)) for keyword in keywords),
    )
    for slug, _, keywords in TOPICS
)


def topics_for_text(text: str) -> set[str]:
    """返回这段文字命中的主题 slug 集合。"""
    if not text:
        return set()
    normalized = unicodedata.normalize("NFKC", text).lower()
    hits: set[str] = set()
    for slug, rules in _COMPILED:
        for keyword, pattern in rules:
            if pattern is not None:
                if pattern.search(normalized):
                    hits.add(slug)
                    break
            elif keyword in normalized:
                hits.add(slug)
                break
    return hits


def topics_for_event(event) -> set[str]:
    return topics_for_text(f"{event.title}\n{event.summary}")
