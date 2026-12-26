"""Cricket rules shared by the API queries. These are fixed literals, never user input."""

# Dismissals that are credited to the bowler.
BOWLER_WICKETS = "('bowled', 'caught', 'caught and bowled', 'lbw', 'stumped', 'hit wicket')"
# Entries in the wickets table that are not dismissals.
NOT_A_DISMISSAL = "('retired hurt', 'retired not out')"
# Innings 3 and above are Super Overs.
REGULAR_INNINGS = 2
