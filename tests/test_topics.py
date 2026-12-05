"""主题关键词规则的单元测试。

规则是首页推荐的地基：贴错标签，"为你推荐"就会推错。
"""

from core.topics import topics_for_text


def test_chinese_substring_matches():
    hits = topics_for_text("OpenAI 发布新的大模型，支持多模态")
    assert "llm" in hits


def test_english_uses_word_boundary():
    # "email" 里的 ai 不算，避免把 "said" / "email" 误判成 AI 新闻
    assert "llm" not in topics_for_text("the email said nothing about it")
    assert "chips" in topics_for_text("NVIDIA GPUs are sold out")


def test_multiple_topics_can_coexist():
    hits = topics_for_text("开源大模型发布，训练用了三万块芯片")
    assert {"llm", "open-source", "chips"} <= hits


def test_empty_text_is_empty_set():
    assert topics_for_text("") == set()
