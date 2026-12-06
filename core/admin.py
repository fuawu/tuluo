from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Article,
    Bookmark,
    Category,
    Event,
    EventTopic,
    EventView,
    Source,
    Topic,
    User,
    UserInterest,
)


@admin.register(User)
class TuluoUserAdmin(UserAdmin):
    pass


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_at")
    search_fields = ("name", "slug")


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "kind")
    list_filter = ("kind",)
    search_fields = ("name", "slug")


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "lang", "daily_limit", "weight", "active", "last_status")
    list_filter = ("kind", "lang", "active")
    search_fields = ("name", "slug")


class EventTopicInline(admin.TabularInline):
    model = EventTopic
    extra = 0
    autocomplete_fields = ("topic",)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "salience", "milestone_state", "first_seen_at")
    list_filter = ("milestone_state", "category")
    search_fields = ("title",)
    date_hierarchy = "first_seen_at"
    ordering = ("-first_seen_at",)
    autocomplete_fields = ("category",)
    # topics 用的是显式 through 表，不能用 filter_horizontal，改用内联编辑
    inlines = (EventTopicInline,)


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "source",
        "publisher_domain",
        "is_community",
        "event",
        "published_at",
    )
    list_filter = ("source", "lang", "is_community")
    search_fields = ("title", "url")
    date_hierarchy = "published_at"
    ordering = ("-published_at",)


@admin.register(EventTopic)
class EventTopicAdmin(admin.ModelAdmin):
    list_display = ("event", "topic")
    list_filter = ("topic",)


@admin.register(UserInterest)
class UserInterestAdmin(admin.ModelAdmin):
    list_display = ("user", "topic", "score", "updated_at")
    list_filter = ("topic",)


@admin.register(EventView)
class EventViewAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "view_count", "last_seen_at")
    list_filter = ("user",)


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "created_at")
    list_filter = ("user",)
    search_fields = ("event__title",)
