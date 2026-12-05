# 手工写的迁移：把 UserInterest 从"类别"改成"主题"，并加主题标签与浏览记录。
#
# 为什么用 DeleteModel + CreateModel 而不是 RemoveField/AddField：
# UserInterest 这张表还没被真实用户写过（开发库里的行数为 0），
# 直接删表重建比"加一个非空外键再补默认值"干净，也不会在 MySQL 上卡住。
# 这是一个只能做一次的取舍：一旦线上有用户兴趣，就不能再这么改了。

import core.ids
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_article_embedding"),
    ]

    operations = [
        migrations.CreateModel(
            name="Topic",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        default=core.ids.next_id,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("slug", models.SlugField(max_length=64, unique=True)),
                ("name", models.CharField(max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name": "主题标签",
                "verbose_name_plural": "主题标签",
                "db_table": "topics",
            },
        ),
        migrations.CreateModel(
            name="EventTopic",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        default=core.ids.next_id,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "event",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="topic_links",
                        to="core.event",
                    ),
                ),
                (
                    "topic",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="event_links",
                        to="core.topic",
                    ),
                ),
            ],
            options={
                "verbose_name": "事件主题",
                "verbose_name_plural": "事件主题",
                "db_table": "event_topics",
            },
        ),
        migrations.AddConstraint(
            model_name="eventtopic",
            constraint=models.UniqueConstraint(
                fields=("event", "topic"), name="uniq_event_topic"
            ),
        ),
        migrations.AddField(
            model_name="event",
            name="topics",
            field=models.ManyToManyField(
                blank=True,
                related_name="events",
                through="core.EventTopic",
                to="core.topic",
            ),
        ),
        migrations.DeleteModel(name="UserInterest"),
        migrations.CreateModel(
            name="UserInterest",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        default=core.ids.next_id,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "topic",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="interests",
                        to="core.topic",
                    ),
                ),
                ("score", models.FloatField(default=1.0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "user",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="interests",
                        to="core.user",
                    ),
                ),
            ],
            options={
                "verbose_name": "用户兴趣",
                "verbose_name_plural": "用户兴趣",
                "db_table": "user_interests",
            },
        ),
        migrations.AddConstraint(
            model_name="userinterest",
            constraint=models.UniqueConstraint(
                fields=("user", "topic"), name="uniq_user_topic"
            ),
        ),
        migrations.CreateModel(
            name="EventView",
            fields=[
                (
                    "id",
                    models.BigIntegerField(
                        default=core.ids.next_id,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("first_seen_at", models.DateTimeField(auto_now_add=True)),
                ("last_seen_at", models.DateTimeField(auto_now=True)),
                ("view_count", models.PositiveIntegerField(default=1)),
                (
                    "event",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="views",
                        to="core.event",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        db_constraint=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="event_views",
                        to="core.user",
                    ),
                ),
            ],
            options={
                "verbose_name": "浏览记录",
                "verbose_name_plural": "浏览记录",
                "db_table": "event_views",
            },
        ),
        migrations.AddConstraint(
            model_name="eventview",
            constraint=models.UniqueConstraint(
                fields=("user", "event"), name="uniq_user_event_view"
            ),
        ),
    ]
