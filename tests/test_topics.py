"""多维标签规则的单元测试。

标签是首页推荐的地基。这里重点不是“能命中多少”，而是“泛词不能乱贴”。
"""

from core.topics import TOPIC_KINDS, topics_for_text


def test_multi_dimension_tags_coexist():
    hits = topics_for_text("OpenAI 发布 GPT-5 大模型")
    assert {"llm", "release", "openai"} <= hits
    assert TOPIC_KINDS["release"] == "event"
    assert TOPIC_KINDS["openai"] == "org"


def test_generic_words_do_not_create_tags():
    # 旧规则里 agent / research / 安全 这类泛词制造了大量误标。
    assert topics_for_text("Deterministic ~0.04ms pre-execution payout firewall") == set()
    assert topics_for_text("Show HN: Uikits.tech – 84 open-source UI Skill Packs") == {
        "open-source"
    }
    assert "research" not in topics_for_text("最新研究：失眠怕不是缺维D了")
    assert "policy" not in topics_for_text(
        "5-Yr-Old Can't Sleep as Microsoft's AI Data Center Runs"
    )


def test_region_and_policy_are_separate_dimensions():
    hits = topics_for_text("欧盟通过 AI 法案")
    assert {"policy", "eu"} <= hits
    assert TOPIC_KINDS["policy"] == "event"
    assert TOPIC_KINDS["eu"] == "region"


def test_release_negative_phrase_is_not_release():
    hits = topics_for_text("发布会推迟到明年")
    assert "release" not in hits


def test_chinese_substring_and_english_boundary():
    assert "llm" in topics_for_text("开源大模型发布")
    assert "llm" not in topics_for_text("the email said nothing about it")
    assert "chips" in topics_for_text("NVIDIA GPUs are sold out")


def test_limits_and_empty_text():
    hits = topics_for_text(
        "OpenAI 微软 谷歌 英伟达 发布 大模型 芯片 机器人 融资 欧盟 美国"
    )
    assert len(hits) <= 6
    assert sum(TOPIC_KINDS[slug] == "event" for slug in hits) <= 1
    assert topics_for_text("") == set()


def test_ambiguous_english_words_do_not_tag():
    # paper 可能是纸张，crash 可能是股市崩盘或预测任务，launch 可能是火箭。
    assert "research" not in topics_for_text("Why I went back to pen and paper")
    assert "incident" not in topics_for_text("Mistral to release crash prediction AI model")
    assert "incident" not in topics_for_text("Worse Than the Dot-Com Crash")
    assert "release" not in topics_for_text(
        "SpaceX is planning to launch $19 billion of chips into space"
    )
    assert "release" not in topics_for_text(
        "Z.ai clarifies GLM-5.5 has not been delayed, scheduled for December launch"
    )


def test_incident_still_matches_real_incident_words():
    assert "incident" in topics_for_text("The Hugging Face Incident Was an Industrial Accident")
    assert "incident" in topics_for_text("Service outage after a data breach")


def test_tools_about_incidents_are_not_incidents():
    assert "incident" not in topics_for_text(
        "Show HN: Sample-incident-response-agent, open-source AI agent from AWS CIRT"
    )
    assert "incident" not in topics_for_text(
        "Show HN: Stromboli Open-source AI SRE agent focused on fast incident mitigation"
    )
    assert "incident" not in topics_for_text("Show HN: Open-Source Vulnerability Scanner")


def test_release_negatives_cover_press_and_unreleased():
    assert "release" not in topics_for_text(
        "Anthropic and OpenAI employees fear unreleased AI models too unsafe to release"
    )
    assert "release" not in topics_for_text(
        "SEC filings suggest press releases and executive quotes increasingly using AI"
    )
    assert "release" not in topics_for_text(
        "More NYC records released show air quality aftermath of 9/11 attacks"
    )
