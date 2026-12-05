#!/usr/bin/env python
"""Django 命令行入口。常用：python manage.py runserver / migrate / makemigrations"""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "没装 Django。先运行 uv sync，然后用 uv run python manage.py ..."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()