#!/usr/bin/env python
"""Django's command-line tool for the IMI platform. Start through ../scripts/run-django.sh so the private settings load."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "imi.settings")
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
