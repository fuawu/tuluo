"""给所有事件重算主题标签。

用法：
    uv run python manage.py classify_topics

规则在 core/topics.py，改完规则直接重跑这个命令即可。命令是**全量重算**：
先删光 event_topics，再按当前规则重建。这样规则改动、事件二次合并之后，
标签都不会留下旧值。2600 个事件大约 1 秒。
"""

from django.core.management.base import BaseCommand

from core.models import Event, EventTopic, Topic
from core.topics import TOPICS, topics_for_text


class Command(BaseCommand):
    help = "按 core/topics.py 的关键词规则重算所有事件的主题标签"

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-size", type=int, default=2000, help="每批 bulk_create 多少条（默认 2000）"
        )

    def handle(self, *args, **options):
        topic_ids: dict[str, int] = {}
        new_topics = 0
        for slug, name, _ in TOPICS:
            topic, created = Topic.objects.get_or_create(
                slug=slug, defaults={"name": name}
            )
            if not created and topic.name != name:
                topic.name = name
                topic.save(update_fields=["name"])
            topic_ids[slug] = topic.pk
            new_topics += int(created)

        EventTopic.objects.all().delete()

        links: list[EventTopic] = []
        stats: dict[str, int] = {}
        event_count = 0
        for event in Event.objects.all().only("id", "title", "summary").iterator(
            chunk_size=500
        ):
            event_count += 1
            for slug in topics_for_text(f"{event.title}\n{event.summary}"):
                links.append(EventTopic(event_id=event.pk, topic_id=topic_ids[slug]))
                stats[slug] = stats.get(slug, 0) + 1
            if len(links) >= options["batch_size"]:
                EventTopic.objects.bulk_create(links, ignore_conflicts=True)
                links = []
        if links:
            EventTopic.objects.bulk_create(links, ignore_conflicts=True)

        if options["verbosity"] < 1:
            return
        tagged = sum(stats.values())
        self.stdout.write(
            f"[topic] {event_count} 个事件，{tagged} 个标签，"
            f"覆盖 {len(stats)}/{len(TOPICS)} 个主题（新建主题 {new_topics} 个）"
        )
        for slug, name, _ in TOPICS:
            self.stdout.write(f"  {name}: {stats.get(slug, 0)}")
