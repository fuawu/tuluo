"""冒烟测试：保证项目能建表、能存数据、能渲染首页。

这三个测试失败，说明骨架坏了，此时不要往上加功能。
"""

import pytest
from django.utils import timezone

from core.ids import next_id
from core.models import Article, Category, Event, Source


def test_snowflake_ids_are_unique_and_monotonic():
    ids = [next_id() for _ in range(2000)]
    assert len(set(ids)) == 2000, "雪花 ID 出现重复"
    assert ids == sorted(ids), "雪花 ID 不是单调递增"


@pytest.mark.django_db
def test_can_create_event_and_article():
    cat = Category.objects.create(slug="ai", name="AI")
    src = Source.objects.create(slug="qbitai", name="量子位", kind=Source.KIND_MEDIA)
    event = Event.objects.create(title="测试事件", category=cat, first_seen_at=timezone.now())
    article = Article.objects.create(
        source=src,
        event=event,
        url="https://example.com/a",
        title="测试条目",
        published_at=timezone.now(),
    )

    assert event.id > 0
    assert event.salience == 0.0
    assert event.milestone_state == "none"
    assert article.event_id == event.id
    assert Article.objects.count() == 1


@pytest.mark.django_db
def test_home_page_renders(client):
    resp = client.get("/")
    assert resp.status_code == 200
