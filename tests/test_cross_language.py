"""跨语言桥的单元测试：不加载 E5 模型。"""

from datetime import timedelta

import numpy as np
import pytest
from django.utils import timezone

from core.cross_language import (
    entity_tokens,
    has_shared_entity,
    merge_event_members,
    mutual_best_indices,
)
from core.models import Article, Category, Event, EventTopic, Source, Topic


def test_entity_tokens_keep_real_entities_and_drop_generic_words():
    assert entity_tokens("AI daily news: OpenAI and Anthropic") == {"openai", "anthropic"}
    assert has_shared_entity("MiniMax M4 model", "Minimax M4 benchmarks")
    assert not has_shared_entity("Grok Build is here", "Groq API is free")
    assert not has_shared_entity("AI daily news", "AI news daily")


def test_mutual_best_requires_both_directions():
    scores = np.array([[0.9, 0.5], [0.8, 0.7]], dtype=np.float32)
    assert mutual_best_indices(scores, 0.84) == [(0, 0, pytest.approx(0.9))]

    scores = np.array([[0.9, 0.2], [0.3, 0.85]], dtype=np.float32)
    assert mutual_best_indices(scores, 0.84) == [
        (0, 0, pytest.approx(0.9)),
        (1, 1, pytest.approx(0.85)),
    ]


@pytest.mark.django_db
def test_merge_event_members_moves_articles_and_topics():
    category = Category.objects.create(slug="ai", name="AI")
    source = Source.objects.create(slug="test", name="Test")
    topic_a = Topic.objects.create(slug="a", name="A")
    topic_b = Topic.objects.create(slug="b", name="B")
    older = Event.objects.create(
        title="older", category=category, first_seen_at=timezone.now() - timedelta(hours=2)
    )
    newer = Event.objects.create(
        title="newer", category=category, first_seen_at=timezone.now() - timedelta(hours=1)
    )
    EventTopic.objects.create(event=older, topic=topic_a)
    EventTopic.objects.create(event=newer, topic=topic_b)
    article = Article.objects.create(
        event=newer,
        source=source,
        url="https://example.com/a",
        url_hash="hash-a",
        title="article",
        published_at=timezone.now(),
    )

    assert merge_event_members([older, newer]) == 1
    article.refresh_from_db()
    assert article.event_id == older.pk
    assert not Event.objects.filter(pk=newer.pk).exists()
    assert set(older.topic_links.values_list("topic__slug", flat=True)) == {"a", "b"}
