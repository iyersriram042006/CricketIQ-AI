# Statistics definitions

Source: Cricsheet JSON. Applies to player_match_stats, player_career_stats, player_stats and the API.

| Term | Definition |
|---|---|
| Scope | Innings 1 and 2. Super Overs are excluded from all player and team aggregates. No-result matches are included in player statistics. |
| Matches (player) | Matches where Cricsheet lists the player in `info.players`: the starting XI plus substitutes who came on. This is a listing count, not a verified official IPL appearance count. |
| Innings | An innings where the player appears as batter, non-striker or dismissed player. |
| Runs | Runs off the bat. |
| Balls faced | Deliveries faced, excluding wides. No-balls count. |
| Fours, sixes | 4 or 6 off the bat without `non_boundary`. |
| Dot balls | Non-wide deliveries with no run off the bat (byes and leg byes included). |
| Dismissal | Any wicket kind except `retired hurt` and `retired not out`. `retired out` counts. |
| Not out | Innings without a dismissal. |
| Batting average | Runs / dismissals. NULL when never dismissed. Same rule for season, venue and opponent. |
| Strike rate | 100 x runs / balls faced. NULL with no balls faced. |
| Duck | Dismissed for 0, including without facing. |
| Bowler wickets | bowled, caught, caught and bowled, lbw, stumped, hit wicket. |
| Bowler matches | Matches in which the player delivered at least one ball. |
| Scorecard overs | Overs before the last one are complete (even if miscounted). The last over is complete at 6 legal balls, otherwise shown as balls. |
| Delivery identity | (match, innings, position in the innings). Ball numbers repeat and are only labels. |
| Team wins | Includes Super Over wins. Win % = wins / (matches - no results). |
| Player identity | Cricsheet registry ID, resolved per match from the unique (match, name) pair. |

## Limits of the source data

- A batter who came in but saw no delivery and was not dismissed leaves no trace, so that innings is not counted.
- `absent_hurt` players did not bat: no innings and no dismissal.
- A miscounted final over with fewer than 6 balls would show as unfinished (none in the current data).
- Innings-level `penalty_runs` are not loaded (none in the current data).
- "Highest score" does not record whether it was not out.
- A match abandoned without play is absent from the data, so appearances can differ from official records.
- These rules have not been compared line by line with official IPL records.
