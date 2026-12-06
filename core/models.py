"""数据模型。

这里能直接看到分片预埋的三条规则：
1. 所有主键都是雪花 ID（next_id），不是 AUTO_INCREMENT。
2. 所有外键都写了 db_constraint=False，数据库层面不存在 FOREIGN KEY。
3. 时间字段一律存 UTC（settings.USE_TZ = True）。

为什么这么做，见 docs/adr/0002-sharding-readiness.md。
"""

import hashlib

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models

from .ids import next_id
from .normalize import is_community_post, publisher_domain


class SnowflakeModel(models.Model):
    """把雪花主键做成抽象基类，免得每张表抄一遍。"""

    id = models.BigIntegerField(primary_key=True, default=next_id, editable=False)

    class Meta:
        abstract = True


class User(AbstractUser):
    """自定义用户表。

    必须在第一天就换掉 AUTH_USER_MODEL：Django 一旦建过表，
    再想换用户表几乎等于重建整个库。
    """

    id = models.BigIntegerField(primary_key=True, default=next_id, editable=False)

    class Meta:
        db_table = "users"
        verbose_name = "用户"
        verbose_name_plural = "用户"


class Category(SnowflakeModel):
    """主题（ai / chip / policy ...）。分片时配成广播表，每个分片存一份。"""

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "categories"
        verbose_name = "主题"
        verbose_name_plural = "主题"

    def __str__(self):
        return self.name


class TopicKind(models.TextChoices):
    """标签维度。同一个 Topic 表存多种维度，UI 按 kind 分组展示。"""

    DOMAIN = "domain", "领域"
    THEME = "theme", "主题"
    EVENT = "event", "事件类型"
    REGION = "region", "地区"
    ORG = "org", "组织"


class Topic(SnowflakeModel):
    """细粒度标签（大模型 / 芯片 / 政策 / 美国 / OpenAI ...）。

    Category 是站点栏目（现在只有 ai），Topic 才是用户真正选的兴趣。
    kind 把"领域 / 主题 / 事件类型 / 地区 / 组织"分开，避免把不同维度的
    词混成一个扁平列表。标签来自 core/topics.py 的规则，可全量重算。
    """

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=64)
    kind = models.CharField(
        max_length=16, choices=TopicKind.choices, default=TopicKind.DOMAIN, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "topics"
        verbose_name = "主题标签"
        verbose_name_plural = "主题标签"

    def __str__(self):
        return self.name


class Source(SnowflakeModel):
    """数据源。分片时同样配成广播表。"""

    KIND_OFFICIAL = "official"
    KIND_MEDIA = "media"
    KIND_AGGREGATOR = "aggregator"
    KIND_CHOICES = [
        (KIND_OFFICIAL, "一手官方"),
        (KIND_MEDIA, "一线媒体"),
        (KIND_AGGREGATOR, "聚合/个人"),
    ]

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_MEDIA)
    homepage = models.URLField(max_length=512, blank=True)
    feed_url = models.URLField(max_length=512, blank=True)
    weight = models.FloatField(
        default=0.7, help_text="salience 公式里的 w(source)：官方 1.0 / 媒体 0.7 / 聚合 0.3"
    )
    lang = models.CharField(
        max_length=8, default="en", db_index=True, help_text="源语言：zh / en"
    )
    daily_limit = models.PositiveIntegerField(
        default=0, help_text="每天最多入库多少条；0 表示不限"
    )
    active = models.BooleanField(default=True)
    last_status = models.CharField(max_length=16, blank=True)
    last_fetched_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    class Meta:
        db_table = "sources"
        verbose_name = "数据源"
        verbose_name_plural = "数据源"

    def __str__(self):
        return self.name


class MilestoneState(models.TextChoices):
    """里程碑是两段式判定的，所以存三态而不是一个布尔值。"""

    NONE = "none", "普通事件"
    CANDIDATE = "candidate", "候选里程碑"
    CONFIRMED = "confirmed", "已确认里程碑"


class Event(SnowflakeModel):
    """事件：时间线上的一个节点。

    分片表，分片键是 id（雪花 ID 哈希）。
    用 id 而不是时间做分片键的理由：发布时间会被修正，
    按时间分片意味着数据要在分片之间搬家；而 id 永远不变。
    """

    title = models.CharField(max_length=512)
    summary = models.TextField(blank=True)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, db_constraint=False, related_name="events"
    )
    first_seen_at = models.DateTimeField(db_index=True)
    salience = models.FloatField(default=0.0, db_index=True)
    milestone_state = models.CharField(
        max_length=16,
        choices=MilestoneState.choices,
        default=MilestoneState.NONE,
        db_index=True,
    )
    topics = models.ManyToManyField(
        Topic, through="EventTopic", related_name="events", blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "events"
        ordering = ["-first_seen_at"]
        indexes = [
            # 时间线查询：按时间倒序取一页。必须配合游标分页使用。
            models.Index(fields=["-first_seen_at"], name="idx_events_time"),
        ]
        verbose_name = "事件"
        verbose_name_plural = "事件"

    def __str__(self):
        return self.title[:60]


class EventTopic(SnowflakeModel):
    """事件 ↔ 主题。显式 through 表，避免自动 M2M 建出带约束的外键。"""

    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, db_constraint=False, related_name="topic_links"
    )
    topic = models.ForeignKey(
        Topic, on_delete=models.CASCADE, db_constraint=False, related_name="event_links"
    )

    class Meta:
        db_table = "event_topics"
        constraints = [
            models.UniqueConstraint(fields=["event", "topic"], name="uniq_event_topic"),
        ]
        verbose_name = "事件主题"
        verbose_name_plural = "事件主题"

    def __str__(self):
        return f"{self.event_id} -> {self.topic_id}"


class Article(SnowflakeModel):
    """原始条目：只追加，不改不删。

    它是所有派生结果（事件聚类、重要度、里程碑标记）的唯一事实来源。
    任何筛选都不许删除 Article，只能改 Event 或加标记——
    这样算法改进了可以全量重算。
    """

    event = models.ForeignKey(
        Event,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_constraint=False,
        related_name="articles",
    )
    # 无标签事件被清理后，原始文章保留但不应在下次增量聚类时又变成事件。
    cluster_skip = models.BooleanField(default=False, db_index=True)
    # 原发域名：聚合源（HN）只提供入口，真正写文章的是这个域名。
    publisher_domain = models.CharField(max_length=255, blank=True, db_index=True)
    # 社区讨论（Show HN / Ask HN / Tell HN / 无外链讨论页）保留但不进新闻统计。
    is_community = models.BooleanField(default=False, db_index=True)
    source = models.ForeignKey(
        Source, on_delete=models.PROTECT, db_constraint=False, related_name="articles"
    )
    # 唯一索引不建在 url 本身上：MySQL 索引键上限 3072 字节，
    # utf8mb4 下超过 768 字符的列建唯一索引会直接失败。
    url = models.URLField(max_length=2048)
    url_hash = models.CharField(max_length=64, unique=True, editable=False)
    title = models.CharField(max_length=512)
    excerpt = models.TextField(blank=True)
    published_at = models.DateTimeField(db_index=True)
    # 标题向量（float32 小端）。存库是为了第二次聚类不用重算，
    # 丢了也无所谓：删掉这一列的值，下次会重新编码。
    embedding = models.BinaryField(
        null=True,
        blank=True,
        editable=False,
        help_text="标题向量，聚类用；可以安全地清空后重算",
    )
    fetched_at = models.DateTimeField(auto_now_add=True)
    lang = models.CharField(max_length=8, default="zh")

    class Meta:
        db_table = "articles"
        ordering = ["-published_at"]
        verbose_name = "原始条目"
        verbose_name_plural = "原始条目"

    def save(self, *args, **kwargs):
        if not self.url_hash:
            self.url_hash = hashlib.sha256(self.url.encode("utf-8")).hexdigest()
        if not self.publisher_domain:
            self.publisher_domain = publisher_domain(self.url)
        if self._state.adding and self.source_id:
            try:
                source_slug = self.source.slug
            except Source.DoesNotExist:
                source_slug = ""
            self.is_community = is_community_post(self.title, self.url, source_slug)
        super().save(*args, **kwargs)

    @property
    def publisher_label(self) -> str:
        """列表里显示的"渠道 · 原发域名"，例如 via HN · nytimes.com。"""
        if self.source.kind == Source.KIND_AGGREGATOR:
            channel = "HN" if self.source.slug == "hackernews" else self.source.name
            if self.publisher_domain:
                return f"via {channel} · {self.publisher_domain}"
            return f"via {channel}"
        return self.source.name

    def __str__(self):
        return self.title[:60]


class UserInterest(SnowflakeModel):
    """用户主动选择的兴趣主题。分片表，分片键是 user_id。"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="interests",
    )
    topic = models.ForeignKey(
        Topic, on_delete=models.CASCADE, db_constraint=False, related_name="interests"
    )
    score = models.FloatField(default=1.0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_interests"
        constraints = [
            models.UniqueConstraint(fields=["user", "topic"], name="uniq_user_topic"),
        ]
        verbose_name = "用户兴趣"
        verbose_name_plural = "用户兴趣"

    def __str__(self):
        return f"{self.user} -> {self.topic}"


class EventView(SnowflakeModel):
    """用户打开过某个事件，是"点击推断兴趣"的原料。

    只记录"看过几次、最近一次什么时候"，不记录停留时长——那需要前端埋点，
    这一版刻意不做。
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="event_views",
    )
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, db_constraint=False, related_name="views"
    )
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    view_count = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "event_views"
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="uniq_user_event_view"),
        ]
        verbose_name = "浏览记录"
        verbose_name_plural = "浏览记录"

    def __str__(self):
        return f"{self.user} 看过 {self.event_id}"


class Bookmark(SnowflakeModel):
    """用户收藏的事件。分片表，分片键是 user_id。

    和 EventView 分开：浏览是隐式信号（用来推断兴趣），收藏是显式动作
    （用户明确说"这个我要留着"）。两者语义不同，不能合并。
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        db_constraint=False,
        related_name="bookmarks",
    )
    event = models.ForeignKey(
        Event, on_delete=models.CASCADE, db_constraint=False, related_name="bookmarks"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "bookmarks"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "event"], name="uniq_user_event_bookmark"),
        ]
        indexes = [
            # "我的收藏"按用户查、按收藏时间倒序，分片后只落一个分片。
            models.Index(fields=["user", "-created_at"], name="idx_bookmark_user_time"),
        ]
        verbose_name = "收藏"
        verbose_name_plural = "收藏"

    def __str__(self):
        return f"{self.user} 收藏 {self.event_id}"
