"""Shared connection handling for scripts that write to the database.

The target is read only from STATS_DATABASE_URL. .env is deliberately not loaded,
so a script cannot reach the application's database by accident.
"""
import argparse
import os

import psycopg2


def parse_args(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--apply", action="store_true",
                        help="commit the changes (default: dry run, rolled back)")
    return parser.parse_args()


def connect():
    url = os.environ.get("STATS_DATABASE_URL")
    if not url:
        raise SystemExit("Set STATS_DATABASE_URL to the database you want to change.")
    return psycopg2.connect(url.replace("postgresql+psycopg2://", "postgresql://", 1))
