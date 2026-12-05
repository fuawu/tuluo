"""给所有事件重算多维标签。

用法：
    uv run python manage.py classify_topics

规则在 core/topics.py，改完规则直接重跑这个命令即可。命令是**全量重算**：
先删光 event_topics，再按当前规则重建。这样规则改动、事件二次合并之后，
标签都不会留下旧值。2600 个事件大约 1 秒。

标签只从标题取证据，不读摘要；宁可少贴，也不把泛词当主题。
"""

from collections import Counter

from django.core.management.base import BaseCommand

from core.models import Event, EventTopic, Topic
from core.topics import KIND_LABELS, TOPIC_KINDS, TOPICS, topics_for_text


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

        links: list[EventTopic] = []
        stats: Counter[str] = Counter()
        kind_stats: Counter[str] = Counter()
        tagged_events = 0
        event_count = 0
        for event in Event.objects.all().only("id", "title").iterator(chunk_size=500):
            event_count += 1
            hits = topics_for_text(event.title)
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
            f"{tagged_events} 个事件有标签（{coverage:.1f}%），新建主题 {new_topics} 个"
        )
        for kind, label in KIND_LABELS:
            self.stdout.write(f"  {label}: {kind_stats[kind]} 个标签")
        for rule in TOPICS:
            self.stdout.write(f"  {rule.name}: {stats.get(rule.slug, 0)}")
