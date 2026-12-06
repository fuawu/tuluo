"""回收跳过文章：能挂到有标签事件上的留下，其余重新跳过。"""

from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from core.models import Article, Category, Event, EventTopic, Source, Topic


@pytest.mark.django_db
def test_recycle_dry_run_rolls_back_then_apply_keeps_tagged_event():
    category = Category.objects.create(slug="recycle-test", name="回收测试")
    source = Source.objects.create(
        slug="recycle-source", name="回收来源", kind="media", weight=0.7
    )
    topic = Topic.objects.create(slug="ai", name="AI", kind="domain")
    event = Event.objects.create(
        title="OpenAI 发布 GPT-5",
        category=category,
        first_seen_at=timezone.now(),
    )
    EventTopic.objects.create(event=event, topic=topic)
    Article.objects.create(
        event=event,
        source=source,
        url="https://recycle.example/existing",
        title="OpenAI 发布 GPT-5",
        published_at=timezone.now(),
    )
    skipped = Article.objects.create(
        source=source,
        url="https://recycle.example/skipped",
        title="OpenAI 发布 GPT-5",
        published_at=timezone.now(),
        cluster_skip=True,
    )

    dry_out = StringIO()
    call_command("recycle_skipped_articles", method="jaccard", stdout=dry_out)
    skipped.refresh_from_db()
    assert skipped.cluster_skip is True
    assert "dry-run" in dry_out.getvalue()

    out = StringIO()
    call_command(
        "recycle_skipped_articles", "--apply", method="jaccard", stdout=out
    )
    skipped.refresh_from_db()
    assert skipped.cluster_skip is False
    assert skipped.event_id == event.pk
    assert Event.objects.filter(pk=event.pk).exists()
    assert "回收文章 1 篇" in out.getvalue()
