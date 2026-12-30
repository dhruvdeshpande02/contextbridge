"""
Long test meetings whose tasks and decisions are known, because they are planted.

Each meeting is ordinary talk with the PLANTS lines spread through it, in order.
`tune` was used while building the fix; `held_out` is a different company, kept
for the final check. `short`, `medium` and `long` carry the same plants with
less or more talk around them, so only the length differs.

    python -m evals.long_meetings        # writes datasets/long_meetings.json (calls OpenAI)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from evals.common import DATASETS_DIR

PATH = DATASETS_DIR / "long_meetings.json"
LINES_PER_PART = {"short": 2, "medium": 8, "long": 1000}


@dataclass(frozen=True)
class Plant:
    kind: str                  # "task" or "decision"
    key: str                   # a saved item is this plant if its text matches
    lines: tuple[tuple[int, str], ...]   # (part number, what is said)
    who: str | None = None     # the person who took it, when there is one
    due: str | None = None
    old: str | None = None     # what an earlier line said, before it was changed


@dataclass(frozen=True)
class Company:
    date: str
    about: str
    speakers: str
    opening: str
    topics: tuple[str, ...]
    plants: tuple[Plant, ...]
    rejected: tuple[tuple[int, str, str], ...]   # (part, line, key): ideas turned down, never a task


def T(key, part, line, who=None, due=None):
    return Plant("task", key, ((part, line),), who, due)


def D(key, part, line):
    return Plant("decision", key, ((part, line),))


COMPANIES = {
    "tune": Company(
        date="2026-11-02", about="Harbour Vets, a group of animal clinics", speakers="Meera (chair), Tom, Farah, Dev, Lucy",
        opening="Meera: This is our half year review, Monday the second of November 2026.",
        topics=("the waiting room", "surgery days", "the phone queue", "puppy classes", "the X-ray machine", "night cover",
                "the pharmacy shelf", "home visits", "the grooming room", "insurance paperwork", "student placements",
                "the car park", "dental checks", "the newsletter", "cleaning rounds", "exotic pets"),
        plants=(
            T(r"fridge|vaccin", 1, "Tom: I'll replace the vaccine fridge by the twentieth of November.", "Tom", "2026-11-20"),
            D(r"saturday", 1, "Meera: So that's decided, all clinics will open on Saturdays from now on."),
            T(r"microchip", 2, "Farah: I will order two hundred microchips by the thirteenth of November.", "Farah", "2026-11-13"),
            T(r"fire (?:alarm|drill)", 3, "Lucy: I'll book the fire alarm inspection before the end of the month.", "Lucy", "2026-11-30"),
            D(r"text (?:message|reminder)|sms|reminder", 3, "Dev: Agreed then, appointment reminders go out by text message instead of post."),
            Plant("decision", r"consult", ((4, "Meera: We've decided the consultation fee goes up to sixty pounds in January."),
                                           (11, "Meera: I'm changing what we agreed earlier on the consultation fee. It will be fifty five pounds, not sixty.")),
                  old=r"(?<!not )(?<!not £)(?:\b60\b|sixty)"),
            T(r"locum|agency", 5, "Dev: I'll sign the contract with the locum agency by Friday.", "Dev", "2026-11-06"),
            T(r"website|opening hours", 6, "Lucy: Leave the opening hours on the website to me, I'll correct them tomorrow.", "Lucy", "2026-11-03"),
            D(r"wool|supplier|bedding", 6, "Farah: Fine, we all agree, we stop buying bedding from Woolston and switch to Petrow."),
            Plant("task", r"oxygen", ((7, "Tom: Somebody has to get the oxygen tanks tested. We have nobody for that yet."),
                                      (13, "Farah: About the oxygen tanks, I'll get them tested by the ninth of December.")), "Farah", "2026-12-09"),
            T(r"rabbit|leaflet", 8, "Farah: I'll write the rabbit care leaflet by the end of next week.", "Farah", "2026-11-13"),
            D(r"second nurse|nurse", 9, "Meera: It's settled, we are hiring a second night nurse for the Quayside clinic."),
            Plant("task", r"payroll|overtime", ((9, "Dev: I'll fix the overtime error in the payroll by the eleventh of November."),
                                                (14, "Dev: Just to repeat, I'm fixing the overtime error in payroll by the eleventh.")), "Dev", "2026-11-11"),
            T(r"roof|leak", 10, "Tom: I'll get three quotes for the leaking roof by the eighteenth of November.", "Tom", "2026-11-18"),
            T(r"refund|patel", 12, "Lucy: I will call Mrs Patel about her refund today.", "Lucy", "2026-11-02"),
            D(r"cat|quiet hour", 12, "Tom: Decision made, Wednesday mornings are for cats only."),
            T(r"scales?\b|weigh", 14, "Farah: I'll send the broken weighing scales back to the maker by the sixteenth of November.", "Farah", "2026-11-16"),
            Plant("task", r"software|training", ((15, "Lucy: I'll run the training on the new booking software on the twenty fifth of November."),
                                                 (16, "Lucy: The software training has to move. I'll run it on the second of December instead.")),
                  "Lucy", "2026-12-02", old=r"2026-11-25|25"),
            D(r"card|cash", 16, "Meera: Last one, we have decided to stop taking cash. Cards only from December."),
        ),
        rejected=((5, "Lucy: Should we buy a drone to deliver pills? Meera: No, we are not doing that.", r"drone"),
                  (10, "Dev: I did think about opening a clinic in Leeds, but no, let's forget it.", r"leeds"))),
    "held_out": Company(
        date="2026-10-15", about="Marlow Theatre, a town theatre", speakers="Ines (chair), Callum, Ruth, Yusuf, Bea",
        opening="Ines: Welcome to our autumn planning day. Today is Thursday the fifteenth of October 2026.",
        topics=("the foyer", "costume storage", "the lighting desk", "school matinees", "the bar", "volunteer ushers",
                "dressing rooms", "poster sites", "the orchestra pit", "accessible seating", "the box office queue",
                "scene painting", "touring companies", "lost property", "the sound system", "the youth group"),
        plants=(
            D(r"interval", 1, "Ines: Good, we're agreed, intervals will be twenty five minutes from now on."),
            T(r"curtain", 1, "Callum: I'll have the main curtain repaired by the thirtieth of October.", "Callum", "2026-10-30"),
            T(r"licen[cs]e", 2, "Ruth: I will renew the music licence by the sixth of November.", "Ruth", "2026-11-06"),
            Plant("task", r"ladder", ((3, "Bea: The broken ladder needs replacing, but no one has offered to do it."),
                                      (12, "Yusuf: I can take the broken ladder, I'll replace it by the twentieth of November.")), "Yusuf", "2026-11-20"),
            D(r"macbeth|spring", 4, "Callum: Then it's final, the spring show is Macbeth."),
            T(r"council|grant", 4, "Bea: I'll send the grant form to the council by next Wednesday.", "Bea", "2026-10-21"),
            Plant("decision", r"standard ticket|ticket price", ((5, "Ines: We've decided that a standard ticket will cost twenty two pounds."),
                                                (13, "Ines: On the standard ticket, we're going back on what we said. It will cost nineteen pounds.")),
                  old=r"(?<!not )(?<!not £)(?:\b22\b|twenty[- ]two)"),
            T(r"wheelchair|ramp", 6, "Yusuf: I'll measure the wheelchair ramp tomorrow.", "Yusuf", "2026-10-16"),
            D(r"plastic|glass|cup", 6, "Ruth: Everyone's in favour, so we stop using plastic cups at the bar."),
            T(r"piano", 7, "Callum: I'll get the piano tuned by the end of the month.", "Callum", "2026-10-31"),
            T(r"programme|printer", 8, "Ruth: I'll send the programme to the printers by the ninth of November.", "Ruth", "2026-11-09"),
            Plant("task", r"smoke|haze", ((8, "Yusuf: I'm testing the smoke machine by the twenty eighth of October."),
                                          (15, "Yusuf: As I said, I'll have the smoke machine tested by the twenty eighth.")), "Yusuf", "2026-10-28"),
            D(r"monday", 9, "Ines: That's a yes from all of us, the theatre stays closed on Mondays."),
            T(r"insurance|insurer", 10, "Bea: I'll ring the insurers about the flood claim today.", "Bea", "2026-10-15"),
            T(r"row F|seats in row", 11, "Callum: I'm going to fix the seats in row F by the second of November.", "Callum", "2026-11-02"),
            D(r"photograph|camera|phone", 11, "Bea: Right, it's agreed, no phones in the auditorium during shows."),
            T(r"choir", 14, "Ruth: I will confirm the choir for the carol concert by the twelfth of November.", "Ruth", "2026-11-12"),
            Plant("task", r"audition", ((14, "Bea: I'm holding the auditions on the third of November."),
                                        (16, "Bea: I have to shift the auditions. I'll hold them on the tenth of November now.")),
                  "Bea", "2026-11-10", old=r"2026-11-03|\b3rd|third"),
            D(r"app\b|paper", 16, "Yusuf: So we have chosen, paper tickets end in January and everything goes in the app."),
        ),
        rejected=((7, "Callum: Someone asked for a live horse on stage. Ines: Absolutely not, we won't do it.", r"horse"),
                  (9, "Ruth: I wondered about a rooftop cinema, but it's not worth it, drop the idea.", r"rooftop|cinema"))),
}


def build(company: Company, talk: list[list[str]], size: str) -> str:
    lines = [company.opening]
    for n, part in enumerate(talk, 1):
        part = part[:LINES_PER_PART[size]]
        said = [line for p in company.plants for at, line in p.lines if at == n]
        said += [line for at, line, _ in company.rejected if at == n]
        for i, line in enumerate(said, 1):      # spread evenly through the part, last plants of a part last
            at = len(part) * i // (len(said) + 1)
            part = part[:at + i - 1] + [line] + part[at + i - 1:]
        lines += part
    return "\n".join(lines)


def load(name: str, size: str) -> str:
    return build(COMPANIES[name], json.loads(PATH.read_text(encoding="utf-8"))[name], size)


# ── Scoring ──────────────────────────────────────────────────────────────────

def score(company: Company, result: dict) -> dict:
    """What was saved, missed, saved twice, left out of date or wrongly saved."""
    tasks = [(a["text"], a) for a in result["action_items"]]
    decisions = [(d["text"], d) for d in result["decisions"]]
    out = {"tasks": 0, "tasks_total": 0, "decisions": 0, "decisions_total": 0, "who": 0, "due": 0,
           "missed": [], "lost": [], "twice": [], "out_of_date": [], "wrong_who": [], "wrong_due": [], "rejected_saved": [], "extra": []}
    used = set()
    for p in company.plants:
        pool, name = (tasks, "tasks") if p.kind == "task" else (decisions, "decisions")
        out[name + "_total"] += 1
        hits = [item for text, item in pool if re.search(p.key, text, re.I)]
        used |= {id(h) for h in hits}
        if not hits:
            out["missed"].append(p.lines[-1][1])
            other = [item for text, item in (decisions if p.kind == "task" else tasks) if re.search(p.key, text, re.I)]
            used |= {id(h) for h in other}
            if not other:       # not even saved in the other list
                out["lost"].append(p.lines[-1][1])
            continue
        out[name] += 1
        if len(hits) > 1:
            out["twice"].append([h["text"] for h in hits])
        if p.old and any(re.search(p.old, f"{h['text']} {h.get('due_date')}", re.I) for h in hits):
            out["out_of_date"].append([f"{h['text']} {h.get('due_date')}" for h in hits])
        if p.kind == "task":
            for field, want, got in (("who", p.who, "assignee"), ("due", p.due, "due_date")):
                if any((h.get(got) or "").split()[:1] == [want] for h in hits):
                    out[field] += 1
                else:
                    out["wrong_" + field].append([p.key, want, [h.get(got) for h in hits]])
    for text, item in tasks + decisions:
        if any(re.search(key, text, re.I) for _, _, key in company.rejected):
            out["rejected_saved"].append(text)
        elif id(item) not in used:
            out["extra"].append(text)
    return out


def _write_talk() -> None:
    from concurrent.futures import ThreadPoolExecutor

    from app.services.llm import client

    def part(company: Company, topic: str) -> list[str]:
        text = client.chat.completions.create(model="gpt-4o-mini", timeout=90, messages=[{"role": "user", "content": (
            f"Write part of a long meeting transcript at {company.about}. This part is only about {topic}. "
            f"Speakers: {company.speakers}. One line per turn, as 'Name: words'. About 700 words of natural spoken talk: "
            "stories about what happened, how things feel, what customers said, small details. It is talk only: nobody "
            "takes on a task, nobody promises, suggests or plans to do anything, nothing is decided, no deadlines, no "
            "dates. No greetings, no closing, no headings, no markdown.")}]).choices[0].message.content
        return [line.strip() for line in text.replace("**", "").splitlines() if ":" in line]

    with ThreadPoolExecutor(8) as pool:
        talk = {name: list(pool.map(lambda t, c=c: part(c, t), c.topics)) for name, c in COMPANIES.items()}
    PATH.write_text(json.dumps(talk, ensure_ascii=False, indent=0), encoding="utf-8")


if __name__ == "__main__":
    _write_talk()
    for name in COMPANIES:
        print(name, {size: len(load(name, size)) for size in LINES_PER_PART}, "characters")
