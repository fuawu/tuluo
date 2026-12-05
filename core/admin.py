from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Article, Category, Event, Source, User, UserInterest


@admin.register(User)
class TuluoUserAdmin(UserAdmin):
    pass


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_at")
    search_fields = ("name", "slug")


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "weight", "active")
    list_filter = ("kind", "active")
    search_fields = ("name", "slug")


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "salience", "milestone_state", "first_seen_at")
    list_filter = ("milestone_state", "category")
    search_fields = ("title",)
    date_hierarchy = "first_seen_at"
    ordering = ("-first_seen_at",)
    autocomplete_fields = ("category",)


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "source", "event", "published_at")
    list_filter = ("source", "lang")
    search_fields = ("title", "url")
    date_hierarchy = "published_at"
    ordering = ("-published_at",)


@admin.register(UserInterest)
class UserInterestAdmin(admin.ModelAdmin):
    list_display = ("user", "category", "score", "updated_at")
    list_filter = ("category",)
