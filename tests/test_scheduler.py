from io import StringIO

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_run_scheduler_once_delegates_to_due_fetch_news(monkeypatch):
    calls = []

    def fake_call_command(name, **kwargs):
        calls.append((name, kwargs))

    monkeypatch.setattr(
        "ingest.management.commands.run_scheduler.call_command", fake_call_command
    )
    out = StringIO()
    call_command("run_scheduler", once=True, source="fake", limit=1, stdout=out)

    assert [name for name, _ in calls] == ["fetch_news", "mark_milestones"]
    name, kwargs = calls[0]
    assert name == "fetch_news"
    assert kwargs["source"] == "fake"
    assert kwargs["limit"] == 1
    assert kwargs["due"] is True
