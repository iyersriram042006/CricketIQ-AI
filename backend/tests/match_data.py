"""Two tiny Cricsheet-format matches with hand-calculated answers."""

IDS = {"Alpha": "a1", "Bravo": "a2", "Charlie": "a3", "Delta": "a4",
       "Xavier": "b1", "Yankee": "b2", "Umpire": "u1"}


def ball(label, batter, non_striker, bowler, runs=0, extras=None, out=None, non_boundary=False, fielders=None):
    extra_runs = sum((extras or {}).values())
    data = {"actual_delivery": label, "batter": batter, "non_striker": non_striker,
            "bowler": bowler,
            "runs": {"batter": runs, "extras": extra_runs, "total": runs + extra_runs}}
    if extras:
        data["extras"] = extras
    if non_boundary:
        data["runs"]["non_boundary"] = True
    if out:
        wicket = {"player_out": out[0], "kind": out[1]}
        if fielders:
            wicket["fielders"] = fielders
        data["wickets"] = [wicket]
    return data


def innings(team, balls, super_over=False):
    data = {"team": team, "overs": [{"over": 0, "deliveries": balls}]}
    if super_over:
        data["super_over"] = True
    return data


def match(date, team_a, team_b, outcome, all_innings):
    names = [n for squad in (team_a, team_b) for n in squad]
    people = {n: IDS[n] for n in names if n in IDS}
    people["Umpire"] = "u1"
    return {"info": {"dates": [date], "teams": ["Reds", "Blues"], "venue": "Old Ground",
                     "city": "Town", "season": "2026", "overs": 20, "outcome": outcome,
                     "toss": {"winner": "Reds", "decision": "bat"},
                     "players": {"Reds": team_a, "Blues": team_b},
                     "registry": {"people": people}},
            "innings": all_innings}


def build():
    IDS["Harmeet"] = "h1"
    first = match("2026-04-01", ["Alpha", "Bravo", "Charlie", "Delta"], ["Xavier", "Yankee", "Harmeet"],
        {"result": "tie", "eliminator": "Reds"}, [
        innings("Reds", [
            ball("0.1", "Alpha", "Bravo", "Xavier", runs=4, non_boundary=True),  # all-run four
            ball("0.2", "Alpha", "Bravo", "Xavier", extras={"wides": 1}),
            ball("0.2", "Alpha", "Bravo", "Xavier", out=("Alpha", "bowled")),    # same ball number
            ball("0.3", "Bravo", "Charlie", "Xavier", runs=1),
            ball("0.3", "Bravo", "Charlie", "Xavier", extras={"wides": 0, "legbyes": 0},
                 out=("Charlie", "run out")),                                     # never faced
            ball("0.4", "Bravo", "Delta", "Xavier", out=("Bravo", "retired hurt")),
        ]),
        innings("Blues", [
            ball("0.1", "Yankee", "Xavier", "Bravo", runs=4, extras={"noballs": 1}),
            ball("0.1", "Yankee", "Xavier", "Bravo", extras={"legbyes": 1}),
            ball("0.2", "Harmeet", "Xavier", "Bravo", runs=2),
        ]),
        innings("Reds", [ball("0.1", "Alpha", "Bravo", "Xavier", runs=6,
                              out=("Alpha", "caught"),
                              fielders=[{"name": "Yankee"}])], super_over=True),
        innings("Blues", [ball("0.1", "Yankee", "Xavier", "Bravo", runs=1)], super_over=True),
    ])
    IDS["Harmeet"] = "h2"   # a different person with the same name
    second = match("2026-03-01", ["Alpha", "Bravo"], ["Xavier", "Harmeet"],
        {"result": "no result"}, [
        innings("Reds", [
            ball("0.1", "Alpha", "Bravo", "Xavier"),
            ball("0.2", "Bravo", "Alpha", "Xavier", out=("Bravo", "bowled")),
        ]),
        innings("Blues", [ball("0.1", "Harmeet", "Xavier", "Bravo", runs=3)]),
    ])
    return {1: first, 2: second}
