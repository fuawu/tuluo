"""把标题映射成可解释的多维标签。

目标变了：站点不再只做“泛 AI 资讯”，而是围绕 **AI + 工科专业** 收集内容。
因此 domain 维度不再放大模型/智能体这些 AI 子话题，而是：

    AI（单独一个标签，因为它足够重要）
    机械 / 电气 / 电子信息 / 通信 / 自动化 / 计算机 / 土木 / 化工 /
    材料 / 航空航天 / 能源 / 生物医学 / 环境 / 工业工程 / 机器人 /
    车辆 / 船舶与海洋 / 矿业 / 安全 / 农业 / 交通运输

一个事件仍然可以有多个维度：专业（domain）、内容类型（event）、地区（region）、
组织（org）。时间不重复做成标签：Event.first_seen_at 已经是字段，界面上按年月
筛选即可；给每个月建一个标签只会让标签表膨胀。

原则不变：专业证据可以来自标题、摘要和来源频道；内容类型/地区/组织只看标题；
宁缺毋滥；每个维度有上限；事件类型最多一个。
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

DOMAIN = "domain"
EVENT = "event"
REGION = "region"
ORG = "org"

KIND_LABELS: tuple[tuple[str, str], ...] = (
    (DOMAIN, "AI 与工科专业"),
    (EVENT, "内容类型"),
    (REGION, "地区"),
    (ORG, "组织"),
)

# 专业最多留 4 个（AI + 3 个专业）；内容类型只留 1 个；地区/组织是附加维度。
KIND_LIMITS: dict[str, int] = {
    DOMAIN: 4,
    EVENT: 1,
    REGION: 2,
    ORG: 2,
}
KIND_ORDER: tuple[str, ...] = tuple(kind for kind, _ in KIND_LABELS)
MAX_TAGS = 9


@dataclass(frozen=True)
class TopicRule:
    """一条标签规则。slug 是稳定标识，改展示名不影响历史数据。"""

    slug: str
    name: str
    kind: str
    keywords: tuple[str, ...]
    priority: int = 0
    # 命中这些词就不贴该标签（例如“发布会推迟”不是产品发布）。
    negatives: tuple[str, ...] = ()


TOPICS: tuple[TopicRule, ...] = (
    # ---- AI 与工科专业 ----
    TopicRule(
        "ai",
        "人工智能",
        DOMAIN,
        (
            "人工智能",
            "ai",
            "artificial intelligence",
            "machine learning",
            "机器学习",
            "深度学习",
            "deep learning",
            "neural network",
            "神经网络",
            "大模型",
            "llm",
            "生成式",
            "generative ai",
            "chatgpt",
            "openai",
            "anthropic",
            "hugging face",
            "huggingface",
            "nvidia",
            "英伟达",
            "claude",
            "gemini",
            "copilot",
            "智能体",
            "agentic",
            "computer vision",
            "计算机视觉",
            "自然语言处理",
            "nlp",
            "强化学习",
            "reinforcement learning",
            "多模态",
            "multimodal",
            "transformer",
            "aigc",
            "diffusion model",
            "foundation model",
            "基座模型",
        ),
        priority=100,
    ),
    TopicRule(
        "mechanical",
        "机械工程",
        DOMAIN,
        (
            "机械工程",
            "机械设计",
            "机械制造",
            "智能制造",
            "数控",
            "机床",
            "增材制造",
            "3d打印",
            "金属铸造",
            "焊接",
            "注塑模具",
            "齿轮",
            "轴承",
            "液压",
            "气动",
            "工程机械",
            "mechanical engineering",
            "mechanical design",
            "manufacturing",
            "machining",
            "cnc",
            "additive manufacturing",
            "3d printing",
            "metal casting",
            "welding",
            "injection mold",
            "gear",
            "bearing",
            "hydraulic",
            "pneumatic",
            "construction machinery",
        ),
    ),
    TopicRule(
        "electrical",
        "电气工程",
        DOMAIN,
        (
            "电气工程",
            "电气",
            "电力系统",
            "电网",
            "智能电网",
            "输配电",
            "特高压",
            "电机",
            "变压器",
            "发电机",
            "微电网",
            "充电桩",
            "电气化",
            "electrical engineering",
            "power system",
            "power grid",
            "smart grid",
            "power transformer",
            "electric motor",
            "electric generator",
            "microgrid",
            "charging station",
            "electrification",
        ),
    ),
    TopicRule(
        "electronics",
        "电子信息工程",
        DOMAIN,
        (
            "电子信息",
            "电子信息工程",
            "电子工程",
            "集成电路",
            "半导体",
            "芯片",
            "射频",
            "天线",
            "光通信",
            "信号处理",
            "雷达",
            "嵌入式系统",
            "electronic engineering",
            "electronics",
            "electronic device",
            "integrated circuit",
            "semiconductor",
            "chip",
            "radio frequency",
            "antenna",
            "optical communication",
            "signal processing",
            "radar",
            "embedded system",
        ),
    ),
    TopicRule(
        "communication",
        "通信工程",
        DOMAIN,
        (
            "通信工程",
            "通信技术",
            "移动通信",
            "卫星通信",
            "5g",
            "6g",
            "通信网络",
            "communication engineering",
            "telecommunications",
            "mobile communication",
            "satellite communication",
            "5g network",
            "6g network",
            "communication network",
        ),
    ),
    TopicRule(
        "automation",
        "自动化",
        DOMAIN,
        (
            "自动化",
            "自动控制",
            "控制系统",
            "工业控制",
            "过程控制",
            "运动控制",
            "plc",
            "scada",
            "dcs",
            "automation",
            "automatic control",
            "control system",
            "industrial control",
            "process control",
            "motion control",
        ),
    ),
    TopicRule(
        "computer",
        "计算机科学与技术",
        DOMAIN,
        (
            "计算机科学",
            "计算机工程",
            "计算机系统",
            "软件工程",
            "操作系统",
            "数据库",
            "编译器",
            "分布式系统",
            "云计算",
            "computer science",
            "computer engineering",
            "computer system",
            "quantum computing",
            "quantum computer",
            "software engineering",
            "operating system",
            "database",
            "compiler",
            "distributed system",
            "cloud computing",
        ),
    ),
    TopicRule(
        "civil",
        "土木工程",
        DOMAIN,
        (
            "土木工程",
            "土木",
            "建筑工程",
            "建筑施工",
            "桥梁",
            "隧道",
            "地铁",
            "结构工程",
            "岩土工程",
            "混凝土",
            "钢结构",
            "施工",
            "工地",
            "建筑信息模型",
            "bim",
            "civil engineering",
            "construction engineering",
            "construction site",
            "bridge",
            "tunnel",
            "structural engineering",
            "geotechnical",
            "concrete",
            "steel structure",
            "building information modeling",
        ),
    ),
    TopicRule(
        "chemical",
        "化学工程与工艺",
        DOMAIN,
        (
            "化学工程",
            "化工",
            "过程工业",
            "反应器",
            "催化",
            "精馏",
            "石化",
            "炼化",
            "制药工程",
            "chemical engineering",
            "process industry",
            "reactor",
            "catalysis",
            "distillation",
            "petrochemical",
            "refinery",
            "pharmaceutical engineering",
        ),
    ),
    TopicRule(
        "materials",
        "材料科学与工程",
        DOMAIN,
        (
            "材料科学",
            "材料工程",
            "材料科学与工程",
            "新材料",
            "合金",
            "高分子",
            "聚合物",
            "陶瓷",
            "复合材料",
            "纳米材料",
            "金属材料",
            "半导体材料",
            "电池材料",
            "超导材料",
            "materials science",
            "materials engineering",
            "materials",
            "alloy",
            "polymer",
            "ceramic",
            "composite material",
            "nanomaterial",
            "metal material",
            "semiconductor material",
            "battery material",
            "superconductor",
        ),
    ),
    TopicRule(
        "aerospace",
        "航空航天工程",
        DOMAIN,
        (
            "航空航天",
            "航空工程",
            "航天工程",
            "飞行器",
            "火箭",
            "卫星",
            "空间站",
            "探月",
            "火星探测",
            "航空发动机",
            "aerospace",
            "aviation",
            "spacecraft",
            "rocket",
            "satellite",
            "space station",
            "lunar",
            "mars exploration",
            "jet engine",
        ),
    ),
    TopicRule(
        "energy",
        "能源与动力工程",
        DOMAIN,
        (
            "能源与动力",
            "能源工程",
            "动力工程",
            "电池",
            "储能",
            "光伏",
            "风电",
            "核电",
            "氢能",
            "燃料电池",
            "内燃机",
            "锅炉",
            "汽轮机",
            "热力",
            "energy engineering",
            "power engineering",
            "battery",
            "batteries",
            "energy storage",
            "photovoltaic",
            "solar power",
            "wind power",
            "nuclear power",
            "hydrogen energy",
            "fuel cell",
            "internal combustion engine",
            "boiler",
            "steam turbine",
        ),
    ),
    TopicRule(
        "biomedical",
        "生物医学工程",
        DOMAIN,
        (
            "生物医学工程",
            "生物医学",
            "医疗器械",
            "医学影像",
            "医疗设备",
            "假肢",
            "可穿戴",
            "脑机接口",
            "药物发现",
            "蛋白质结构",
            "生物信息",
            "biomedical engineering",
            "medical device",
            "medical imaging",
            "prosthesis",
            "wearable",
            "brain-computer interface",
            "drug discovery",
            "protein structure",
            "bioinformatics",
        ),
    ),
    TopicRule(
        "environmental",
        "环境工程",
        DOMAIN,
        (
            "环境工程",
            "环境科学",
            "水处理",
            "废水处理",
            "污染治理",
            "大气污染",
            "固废",
            "碳捕集",
            "环保",
            "生态修复",
            "environmental engineering",
            "air quality",
            "wastewater",
            "water treatment",
            "pollution control",
            "air pollution",
            "solid waste",
            "carbon capture",
            "environmental protection",
            "ecological restoration",
        ),
    ),
    TopicRule(
        "industrial",
        "工业工程",
        DOMAIN,
        (
            "工业工程",
            "供应链",
            "物流工程",
            "生产调度",
            "精益生产",
            "运营管理",
            "库存管理",
            "仓储",
            "industrial engineering",
            "supply chain",
            "logistics",
            "production scheduling",
            "lean manufacturing",
            "operations management",
            "inventory management",
            "warehousing",
        ),
    ),
    TopicRule(
        "robotics",
        "机器人工程",
        DOMAIN,
        (
            "机器人工程",
            "机器人",
            "具身智能",
            "人形机器人",
            "机械臂",
            "移动机器人",
            "自主导航",
            "无人机",
            "robotics",
            "robot",
            "humanoid",
            "robotic arm",
            "mobile robot",
            "autonomous navigation",
            "drone",
            "embodied intelligence",
        ),
    ),
    TopicRule(
        "vehicle",
        "车辆工程",
        DOMAIN,
        (
            "车辆工程",
            "汽车工程",
            "新能源汽车",
            "整车",
            "底盘",
            "动力总成",
            "车载",
            "智能网联汽车",
            "vehicle engineering",
            "automotive engineering",
            "electric vehicle",
            "new energy vehicle",
            "chassis",
            "powertrain",
            "connected vehicle",
        ),
    ),
    TopicRule(
        "marine",
        "船舶与海洋工程",
        DOMAIN,
        (
            "船舶与海洋工程",
            "船舶工程",
            "海洋工程",
            "航运",
            "港口",
            "水下机器人",
            "潜艇",
            "naval architecture",
            "marine engineering",
            "shipbuilding",
            "ship design",
            "shipping",
            "seaport",
            "port engineering",
            "underwater robot",
            "submarine",
        ),
    ),
    TopicRule(
        "mining",
        "矿业工程",
        DOMAIN,
        (
            "矿业工程",
            "采矿工程",
            "矿山",
            "选矿",
            "矿井",
            "地质勘探",
            "mining engineering",
            "mining",
            "coal mine",
            "metal mine",
            "mineral processing",
            "mine shaft",
            "geological exploration",
        ),
    ),
    TopicRule(
        "safety-engineering",
        "安全工程",
        DOMAIN,
        (
            "安全工程",
            "安全生产",
            "职业安全",
            "风险评估",
            "应急管理",
            "safety engineering",
            "occupational safety",
            "risk assessment",
            "emergency management",
        ),
    ),
    TopicRule(
        "agricultural",
        "农业工程",
        DOMAIN,
        (
            "农业工程",
            "智慧农业",
            "农机",
            "农业机械",
            "精准农业",
            "agricultural engineering",
            "smart agriculture",
            "agricultural machinery",
            "precision agriculture",
            "agricultural robot",
        ),
    ),
    TopicRule(
        "transportation",
        "交通运输工程",
        DOMAIN,
        (
            "交通运输工程",
            "交通工程",
            "智能交通",
            "轨道交通",
            "道路工程",
            "transportation engineering",
            "traffic engineering",
            "intelligent transportation",
            "rail transit",
            "road engineering",
        ),
    ),
    # ---- 内容类型 ----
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
            "研究论文",
            "peer-reviewed",
            "preprint",
            "study finds",
            "new study",
        ),
        priority=20,
    ),
    TopicRule(
        "product",
        "产品与开源",
        EVENT,
        (
            "发布",
            "推出",
            "上线",
            "开售",
            "正式发布",
            "开源",
            "open-source",
            "open source",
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
        "产业与融资",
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
        "incident",
        "事故与安全",
        EVENT,
        (
            "事故",
            "宕机",
            "泄露",
            "漏洞",
            "崩溃",
            "故障",
            "outage",
            "leak",
            "breach",
            "incident",
            "accident",
            "failure",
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
            "故障诊断",
            "fault diagnosis",
            "predictive maintenance",
        ),
        priority=50,
    ),
    # ---- 地区 ----
    TopicRule(
        "cn",
        "中国",
        REGION,
        ("中国", "北京", "上海", "深圳", "杭州", "广州", "中方", "china", "beijing"),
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
    TopicRule("huawei", "华为", ORG, ("huawei", "华为")),
    TopicRule("siemens", "西门子", ORG, ("siemens", "西门子")),
    TopicRule("bosch", "博世", ORG, ("bosch", "博世")),
    TopicRule("catl", "宁德时代", ORG, ("catl", "宁德时代")),
    TopicRule("byd", "比亚迪", ORG, ("byd", "比亚迪")),
    TopicRule("toyota", "丰田", ORG, ("toyota", "丰田")),
    TopicRule("boeing", "波音", ORG, ("boeing", "波音")),
    TopicRule("airbus", "空客", ORG, ("airbus", "空客")),
    TopicRule("spacex", "SpaceX", ORG, ("spacex",)),
    TopicRule("dji", "大疆", ORG, ("dji", "大疆")),
)

TOPIC_NAMES: dict[str, str] = {rule.slug: rule.name for rule in TOPICS}
TOPIC_KINDS: dict[str, str] = {rule.slug: rule.kind for rule in TOPICS}
_RULES_BY_SLUG: dict[str, TopicRule] = {rule.slug: rule for rule in TOPICS}

# 旧版标签的迁移路径。classify_topics 会把用户兴趣搬过去，然后删掉旧标签。
LEGACY_TOPIC_MAP: dict[str, str] = {
    "llm": "ai",
    "agents": "ai",
    "chips": "ai",
    "safety": "ai",
    "open-source": "ai",
    "release": "product",
}

# 频道本身就是专业证据：MIT 机械工程频道发布的文章，即使标题没写“机械”，
# 也属于机械工程。只给专业频道加，不给综合科技媒体加，避免把“AI”盖到一切。
SOURCE_DOMAINS: dict[str, tuple[str, ...]] = {
    # MIT 的学科频道：标题不写专业名也算证据。
    "mit-biological": ("biomedical",),
    "mit-chemical": ("chemical",),
    "mit-materials": ("materials",),
    "mit-mechanical": ("mechanical",),
    # 行业媒体频道：只接整站只覆盖一个工科方向的源，避免综合媒体被当成专业。
    "constructiondive": ("civil",),
    "insideevs": ("vehicle",),
    "powermag": ("electrical",),
    "spacenews": ("aerospace",),
}

_ASCII_RE = re.compile(r"[a-z0-9][a-z0-9 \-]*")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _pattern_for(keyword: str) -> re.Pattern[str] | None:
    """英文/数字词用边界；中文词返回 None，表示直接做子串匹配。"""
    lowered = keyword.lower()
    if _ASCII_RE.fullmatch(lowered) is None:
        return None
    # 允许常见复数：robot/robots、material/materials、computer/computers。
    # 只对受控词表生效，不会把任意词干化。
    return re.compile(
        r"(?<![a-z0-9])" + re.escape(lowered) + r"(?:s|es)?(?![a-z0-9])"
    )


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


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower()


def _rules_by_kind(normalized: str) -> dict[str, list[TopicRule]]:
    by_kind: dict[str, list[TopicRule]] = {}
    for compiled in _COMPILED:
        rule = compiled.rule
        if any(_matches(word, pattern, normalized) for word, pattern in compiled.negatives):
            continue
        if not any(_matches(word, pattern, normalized) for word, pattern in compiled.keywords):
            continue
        by_kind.setdefault(rule.kind, []).append(rule)
    return by_kind


def _choose(by_kind: dict[str, list[TopicRule]]) -> set[str]:
    # 站点只收 AI 与工科专业相关内容。一条内容连专业维度都没有，就不该
    # 单独贴“产品/美国/OpenAI”，否则标签会把站外噪声也包装成主题。
    if not by_kind.get(DOMAIN):
        return set()

    chosen: list[str] = []
    for kind in KIND_ORDER:
        rules = sorted(by_kind.get(kind, []), key=lambda item: (-item.priority, item.slug))
        chosen.extend(rule.slug for rule in rules[: KIND_LIMITS[kind]])
    return set(chosen[:MAX_TAGS])


def topics_for_text(text: str) -> set[str]:
    """返回这段文字命中的标签 slug 集合。

    用于测试和“只有标题”的场景。返回结果已经按维度限量。
    """
    if not text:
        return set()
    return _choose(_rules_by_kind(_normalize(text)))


def topics_for_event(
    title: str, summary: str = "", source_slugs: Iterable[str] = ()
) -> set[str]:
    """给一个事件打标签。

    专业证据可以来自三处：标题、摘要、来源频道。标题通常很短，例如
    “Strange new materials…”，摘要里才出现 materials science；MIT 机械
    工程频道的文章，标题可能完全不提“机械”，但频道本身就是证据。
    内容类型、地区、组织仍然只看标题，避免摘要里的“发布/美国”把事件
    类型带偏。
    """
    by_kind = _rules_by_kind(_normalize(title))
    domain_rules = list(by_kind.get(DOMAIN, []))
    seen = {rule.slug for rule in domain_rules}

    if summary:
        for rule in _rules_by_kind(_normalize(summary)).get(DOMAIN, []):
            if rule.slug not in seen:
                domain_rules.append(rule)
                seen.add(rule.slug)

    for source_slug in source_slugs:
        for topic_slug in SOURCE_DOMAINS.get(source_slug, ()):
            rule = _RULES_BY_SLUG[topic_slug]
            if rule.slug not in seen:
                domain_rules.append(rule)
                seen.add(rule.slug)

    if domain_rules:
        by_kind[DOMAIN] = domain_rules
    return _choose(by_kind)
