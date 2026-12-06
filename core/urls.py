from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("briefing/", views.briefing, name="briefing"),
    path("search/", views.search, name="search"),
    path("timeline/", views.timeline, name="timeline"),
    path("events/<int:event_id>/", views.event_detail, name="event_detail"),
    path(
        "events/<int:event_id>/bookmark/",
        views.toggle_bookmark,
        name="toggle_bookmark",
    ),
    path("accounts/signup/", views.signup, name="signup"),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="core/login.html"),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("me/interests/", views.interests, name="interests"),
    path("me/bookmarks/", views.bookmarks, name="bookmarks"),
]
