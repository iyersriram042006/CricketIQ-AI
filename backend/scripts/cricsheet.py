"""Reading rules for Cricsheet JSON, shared by the extractors and the backfill.

A delivery's identity is its position: (match, innings, sequence within the innings).
The ball number is only a label, because wides and no-balls repeat it.
"""


def ball_number(delivery, legal_balls_before):
    """Ball label within the over.

    actual_delivery is required from data version 1.2.0. For older files it is derived
    the way Cricsheet defines it: one more than the legal balls already bowled.
    """
    label = delivery.get("actual_delivery")
    if label is None:
        return legal_balls_before + 1
    return int(label.split(".")[1])


def iter_deliveries(data):
    """Yield (innings_number, over_number, sequence, ball_number, innings, delivery)."""
    for innings_number, innings in enumerate(data.get("innings", []), start=1):
        sequence = 0
        for over in innings.get("overs", []):
            legal = 0
            for delivery in over["deliveries"]:
                sequence += 1
                yield (innings_number, over["over"], sequence,
                       ball_number(delivery, legal), innings, delivery)
                extras = delivery.get("extras", {})
                if "wides" not in extras and "noballs" not in extras:
                    legal += 1
