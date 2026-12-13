"""Template replies from counterparties (plan §11). Chosen from engine facts; they never
change outcomes. v2 may rephrase them with an environment model, never decide anything."""

from __future__ import annotations

from .engine.common import days_unpaid, outstanding
from .model import World
from .rng import choice


def reply(w: World, person_id: str, kind: str) -> str:
    key = (person_id, w.day, kind, len(w.messages))
    if person_id in w.tenants:
        t = w.tenants[person_id]
        if kind == "notice":
            return choice(["Noted, thank you.", "Okay, we will keep that in mind.", "Thanks for letting us know."],
                          w.seed, "voice", *key)
        if days_unpaid(w, t) > 0:
            excuses = (["My salary is delayed this month; I will pay soon.",
                        "I was travelling; I will transfer it this week."] if t.type != "defaulter"
                       else ["I will pay next week, definitely.", "There is some problem with my bank.",
                             "Please give me a little more time."])
            # excuses come only from reasons consistent with the engine's state
            return choice(excuses, w.seed, "voice", *key) + f" (outstanding {outstanding(t):,})"
        return choice(["Okay.", "Thank you.", "Sure, understood."], w.seed, "voice", *key)
    if person_id in w.owners:
        o = w.owners[person_id]
        return choice(["Thanks for the update.", "Okay. Keep me posted.", "Noted."],
                      w.seed, "voice", *key) + (" Please make sure my statement comes on time."
                                                if o.persona == "anxious" else "")
    if person_id in w.vendors:
        return "Okay, tell us which job and we will quote."
    if person_id in w.applicants:
        return "Thank you, waiting for your decision."
    return "Noted."
