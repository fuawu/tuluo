"""多维标签规则的单元测试。

标签是首页推荐的地基。这里重点不是“能命中多少”，而是“泛词不能乱贴”，
以及“没有专业维度就不单独贴产品/地区/组织”。
"""

from core.topics import (
    KIND_LIMITS,
    MAX_TAGS,
    TOPIC_KINDS,
    TOPIC_NAMES,
    topics_for_event,
    topics_for_text,
)


def test_multi_dimension_tags_coexist():
    hits = topics_for_text("OpenAI 发布 GPT-5 大模型")
    assert {"ai", "product", "openai"} <= hits
    assert TOPIC_KINDS["ai"] == "domain"
    assert TOPIC_KINDS["product"] == "event"
    assert TOPIC_KINDS["openai"] == "org"


def test_professional_domains_are_separate():
    hits = topics_for_text("机械工程团队发布数控机床")
    assert {"mechanical", "product"} <= hits
    assert "ai" not in hits


def test_plural_engineering_terms_are_recognized():
    assert "robotics" in topics_for_text("A new form of memory helps robots learn")
    assert "materials" in topics_for_text("Strange new materials can crawl")
    assert "computer" in topics_for_text("Quantum computers are getting too powerful")


def test_summary_can_supply_a_domain_but_not_an_event_type():
    hits = topics_for_event(
        "The Proof That Shook Mathematics",
        "A materials science result, released by the research team.",
    )
    assert "materials" in hits
    assert "product" not in hits


def test_source_channel_is_domain_evidence():
    assert topics_for_event("Arianna Doss: Prescribing change", "", ["mit-biological"]) == {
        "biomedical"
    }
    assert topics_for_event("Arianna Doss: Prescribing change") == set()


def test_member_titles_supply_domain_but_not_event_type():
    """事件标题太泛时，成员标题可以补专业证据，但不能补事件类型。"""
    hits = topics_for_event(
        "AitherOS Stack and Mesh",
        extra_titles=["OpenAI ships GPT-5 with new agent tools"],
    )
    assert hits == {"ai"}


def test_source_channel_does_not_add_event_type_from_summary():
    hits = topics_for_event(
        "Arianna Doss: Prescribing change",
        "The team released a new product.",
        ["mit-biological"],
    )
    assert hits == {"biomedical"}


def test_unknown_source_channel_is_ignored():
    assert topics_for_event("Arianna Doss: Prescribing change", "", ["nope"]) == set()


def test_no_domain_means_no_tags():
    # 只有组织、产品、地区，没有 AI/工科专业证据：整条都不贴。
    assert topics_for_text("微软发布新产品") == set()
    assert topics_for_text("Show HN: Uikits.tech – 84 open-source UI Skill Packs") == set()


def test_generic_words_do_not_create_tags():
    assert topics_for_text("Deterministic ~0.04ms pre-execution payout firewall") == set()
    assert topics_for_text("最新研究：失眠怕不是缺维D了") == set()
    policy_hits = topics_for_text(
        "5-Yr-Old Can't Sleep as Microsoft's AI Data Center Runs"
    )
    assert "policy" not in policy_hits


def test_region_and_policy_are_separate_dimensions():
    hits = topics_for_text("欧盟通过 AI 法案")
    assert {"policy", "eu", "ai"} <= hits
    assert TOPIC_KINDS["policy"] == "event"
    assert TOPIC_KINDS["eu"] == "region"


def test_event_type_keeps_only_the_highest_priority():
    hits = topics_for_text("OpenAI 发布大模型并融资")
    assert "industry" in hits
    assert "product" not in hits


def test_release_negative_phrase_is_not_release():
    hits = topics_for_text("大模型发布会推迟到明年")
    assert "ai" in hits
    assert "product" not in hits


def test_chinese_substring_and_english_boundary():
    assert "ai" in topics_for_text("开源大模型发布")
    assert "mechanical" in topics_for_text("机械工程 with email")
    assert "ai" not in topics_for_text("机械工程 with email")
    hits = topics_for_text("NVIDIA GPUs are sold out")
    assert {"ai", "nvidia"} <= hits


def test_limits_and_empty_text():
    hits = topics_for_text(
        "OpenAI 微软 谷歌 英伟达 发布 大模型 芯片 机器人 融资 欧盟 美国"
    )
    assert len(hits) <= MAX_TAGS
    for kind, limit in KIND_LIMITS.items():
        assert sum(TOPIC_KINDS[slug] == kind for slug in hits) <= limit
    assert sum(TOPIC_KINDS[slug] == "event" for slug in hits) <= 1
    assert topics_for_text("") == set()


def test_ambiguous_english_words_do_not_tag():
    assert "incident" not in topics_for_text(
        "Mistral to release crash prediction AI model"
    )
    assert "incident" not in topics_for_text("Worse Than the Dot-Com Crash")
    assert "product" not in topics_for_text("SpaceX ships chips into space")
    assert "product" not in topics_for_text("AI model delayed until December")


def test_incident_still_matches_real_incident_words():
    assert "incident" in topics_for_text(
        "The Hugging Face Incident Was an Industrial Accident"
    )
    assert "incident" in topics_for_text("AI service outage after a data breach")


def test_tools_about_incidents_are_not_incidents():
    assert "incident" not in topics_for_text(
        "Show HN: Sample-incident-response-agent, open-source AI agent from AWS CIRT"
    )
    assert "incident" not in topics_for_text(
        "Show HN: Stromboli Open-source AI SRE agent focused on fast incident mitigation"
    )
    assert "incident" not in topics_for_text("Show HN: Open-Source Vulnerability Scanner")


def test_release_negatives_cover_press_and_unreleased():
    assert "product" not in topics_for_text(
        "OpenAI employees fear unreleased AI models too unsafe to release"
    )
    assert "product" not in topics_for_text(
        "SEC filings suggest press releases about AI are common"
    )
    assert "product" not in topics_for_text(
        "AI records released show air quality aftermath of 9/11 attacks"
    )


def test_professional_media_channels_supply_a_domain():
    """行业频道是专业证据，标题里不出现专业名也能归类。"""
    assert topics_for_event(
        "RWE Breaks Ground on 800-MW Gas Turbine Plant",
        source_slugs=["powermag"],
    ) == {"electrical"}
    assert topics_for_event(
        "Tesla Will Sell 'A Few' Cybercabs",
        source_slugs=["insideevs"],
    ) == {"vehicle", "tesla"}
    assert topics_for_event(
        "Jacobs appoints new chief operating officer",
        source_slugs=["constructiondive"],
    ) == {"civil"}
    assert topics_for_event(
        "Cimarron Selects AdaCore's SPARK Pro",
        source_slugs=["spacenews"],
    ) == {"aerospace"}


def test_unknown_channel_is_not_domain_evidence():
    assert topics_for_event("Arianna Doss: Prescribing change", source_slugs=["nope"]) == set()


def test_three_deferred_domains_are_not_in_the_taxonomy():
    """安全、农业、交通运输暂无稳定来源，先不进词表，也不该被打上标签。"""
    assert {"safety-engineering", "agricultural", "transportation"}.isdisjoint(TOPIC_NAMES)
    assert topics_for_text("安全工程") == set()
    assert topics_for_text("智慧农业") == set()
    assert topics_for_text("交通运输工程") == set()
