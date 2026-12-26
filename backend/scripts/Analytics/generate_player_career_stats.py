"""Rebuild batting statistics (career entry point).

Match, career and leaderboard statistics are always rebuilt together in one
transaction, so they can never disagree. See stats_pipeline.py.
Dry run by default; pass --apply to commit.
"""
from stats_pipeline import main

if __name__ == "__main__":
    main()
