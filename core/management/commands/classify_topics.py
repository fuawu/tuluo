"""给所有事件重算多维标签。

用法：
    uv run python manage.py classify_topics

规则在 core/topics.py，改完规则直接重跑这个命令即可。命令是**全量重算**：
先删光 event_topics，再按当前规则重建。这样规则改动、事件二次合并之后，
标签都不会留下旧值。2600 个事件大约 1 秒。

专业标签可从标题、摘要、来源频道取证；内容类型/地区/组织只看标题。
宁可少贴，也不把泛词当主题。
"""

from collections import Counter

from django.core.management.base import BaseCommand

from core.models import Event, EventTopic, Topic, UserInterest
from core.topics import (
    KIND_LABELS,
    LEGACY_TOPIC_MAP,
    TOPIC_KINDS,
    TOPIC_NAMES,
    TOPICS,
    topics_for_event,
)


class Command(BaseCommand):
    help = "按 core/topics.py 的规则重算所有事件的多维标签"

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-size", type=int, default=2000, help="每批 bulk_create 多少条（默认 2000）"
        )

    def handle(self, *args, **options):
        topic_ids: dict[str, int] = {}
        new_topics = 0
        for rule in TOPICS:
            topic, created = Topic.objects.get_or_create(
                slug=rule.slug,
                defaults={"name": rule.name, "kind": rule.kind},
            )
            changed = []
            if not created and topic.name != rule.name:
                topic.name = rule.name
                changed.append("name")
            if not created and topic.kind != rule.kind:
                topic.kind = rule.kind
                changed.append("kind")
            if changed:
                topic.save(update_fields=changed)
            topic_ids[rule.slug] = topic.pk
            new_topics += int(created)

        EventTopic.objects.all().delete()

        # 旧标签（llm/agents/chips/...）不再属于新分类。先把用户兴趣搬到
        # 替代标签，避免清库时把人的选择一起删掉；再删掉所有计划外标签。
        retired = 0
        for old_slug, new_slug in LEGACY_TOPIC_MAP.items():
            old = Topic.objects.filter(slug=old_slug).first()
            if old is None:
                continue
            new = Topic.objects.get(slug=new_slug)
            for interest in UserInterest.objects.filter(topic=old):
                if UserInterest.objects.filter(user=interest.user, topic=new).exists():
                    interest.delete()
                else:
                    interest.topic = new
                    interest.save(update_fields=["topic"])
            old.delete()
            retired += 1
        stale = Topic.objects.exclude(slug__in=TOPIC_NAMES.keys())
        retired += stale.count()
        stale.delete()

        links: list[EventTopic] = []
        stats: Counter[str] = Counter()
        kind_stats: Counter[str] = Counter()
        tagged_events = 0
        event_count = 0
        events = (
            Event.objects.all()
            .only("id", "title", "summary")
            .prefetch_related("articles__source")
            .iterator(chunk_size=500)
        )
        for event in events:
            event_count += 1
            articles = list(event.articles.all())
            source_slugs = {
                article.source.slug for article in articles if article.source_id
            }
            extra_titles = [
                article.title for article in articles if article.title != event.title
            ]
            hits = topics_for_event(
                event.title, event.summary, source_slugs, extra_titles
            )
            if hits:
                tagged_events += 1
            for slug in hits:
                links.append(EventTopic(event_id=event.pk, topic_id=topic_ids[slug]))
                stats[slug] += 1
                kind_stats[TOPIC_KINDS[slug]] += 1
            if len(links) >= options["batch_size"]:
                EventTopic.objects.bulk_create(links, ignore_conflicts=True)
                links = []
        if links:
            EventTopic.objects.bulk_create(links, ignore_conflicts=True)

        if options["verbosity"] < 1:
            return
        coverage = tagged_events * 100 / event_count if event_count else 0
        self.stdout.write(
            f"[topic] {event_count} 个事件，{sum(stats.values())} 个标签，"
            f"{tagged_events} 个事件有标签（{coverage:.1f}%），新建主题 {new_topics} 个，"
            f"清理旧标签 {retired} 个"
        )
        for kind, label in KIND_LABELS:
            self.stdout.write(f"  {label}: {kind_stats[kind]} 个标签")
        for rule in TOPICS:
            self.stdout.write(f"  {rule.name}: {stats.get(rule.slug, 0)}")
