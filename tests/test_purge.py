"""无标签事件清理：删 Event，保留 Article，并阻止下次聚类重建。"""

from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from core.models import Article, Category, Event, Source


@pytest.mark.django_db
def test_purge_untagged_events_keeps_articles_but_skips_clustering():
    category = Category.objects.create(slug="purge-test", name="清理测试")
    source = Source.objects.create(
        slug="purge-source", name="清理来源", kind="media", weight=0.7
    )
    event = Event.objects.create(
        title="没有合适标签的事件",
        category=category,
        first_seen_at=timezone.now(),
    )
    article = Article.objects.create(
        event=event,
        source=source,
        url="https://purge.example/1",
        title="没有合适标签的事件",
        published_at=timezone.now(),
    )

    out = StringIO()
    call_command("purge_untagged_events", "--apply", stdout=out)

    assert not Event.objects.filter(pk=event.pk).exists()
    article.refresh_from_db()
    assert article.event_id is None
    assert article.cluster_skip is True
    assert "删除 1 个无标签事件" in out.getvalue()
