"""
Does the app notice the risks nobody dealt with?

    python -m evals.run_risks --label now --runs 3

Two long meetings with planted risks, plus the gold gaps of synthetic_v1. A
stronger OpenAI model marks the answers, as meaning can't be matched by pattern.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from evals.common import DATASETS_DIR, write_results

from app.core.config import settings
from app.services.llm import client, extract_meeting_intelligence

JUDGE = "gpt-4.1"
LONG = {
    "grocery": ("2026-12-29", [
        "The food licence runs out on 15 January, before the launch on the 18th, and nobody plans to renew it",
        "Nobody took the job of writing the standard replies to customers",
        "Divya is on leave on 7 and 8 January, while the app is in review and the load test runs, and nobody covers for her",
        "The load test runs on a staging environment half the size, so its result doesn't show whether the real one copes",
    ]),
    "clinic": ("2027-02-15", [
        "The lift is out of service from 12 to 15 March, but heavy equipment must go to the second floor on the 13th",
        "The X-ray machines must be certified again after the move and nobody is arranging it before opening",
        "The lease of the old place ends on 10 March, before the move on the 13th",
        "Sunita is the only one with the passwords and must be there for the copy on 6 March, but leaves on 5 March",
        "Nobody took the job of checking the toilet is wide enough for a patient in a wheelchair",
    ]),
}
_PROMPT = (
    "You mark the risks a tool listed for a meeting.\n"
    "found_N: for each expected risk, the number of the listed risk that describes that same problem, or 0 if none does. "
    "A vague risk that leaves out what the problem is doesn't count.\n"
    "useful_N: for each listed risk, true only if the transcript supports it, the meeting did not already deal with it, "
    "and the team would want to know. Generic worries and things already solved or assigned are false."
)


def _schema(expected: int, listed: int) -> dict:
    # One named field per risk, so the marker can't skip or add any.
    fields = {**{f"found_{i}": {"type": "integer"} for i in range(1, expected + 1)},
              **{f"useful_{i}": {"type": "boolean"} for i in range(1, listed + 1)}}
    return {"name": "marks", "strict": True, "schema": {
        "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}


def mark(transcript: str, expected: list[str], listed: list[str]) -> dict:
    if not listed:
        return {"found": [0] * len(expected), "useful": []}
    number = lambda rows: "\n".join(f"{i}. {r}" for i, r in enumerate(rows, 1))
    reply = client.chat.completions.create(
        model=JUDGE, temperature=0, timeout=90,
        messages=[{"role": "system", "content": _PROMPT}, {"role": "user", "content":
                   f"TRANSCRIPT\n{transcript}\n\nEXPECTED RISKS ({len(expected)})\n{number(expected)}\n\nLISTED RISKS ({len(listed)})\n{number(listed)}"}],
        response_format={"type": "json_schema", "json_schema": _schema(len(expected), len(listed))})
    marks = json.loads(reply.choices[0].message.content)
    return {"found": [marks[f"found_{i}"] for i in range(1, len(expected) + 1)],
            "useful": [marks[f"useful_{i}"] for i in range(1, len(listed) + 1)]}


def meetings(names: list[str]) -> list[tuple[str, str, str, list[str]]]:
    rows = [(n, d, (DATASETS_DIR / f"risks_{n}.txt").read_text(encoding="utf-8"), risks)
            for n, (d, risks) in LONG.items() if n in names]
    if "synthetic" in names:
        for line in (DATASETS_DIR / "synthetic_v1.jsonl").read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            rows.append((case["id"], case["reference_date"], case["transcript"], [g["description"] for g in case["gold"]["gaps"]]))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="now")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--sets", nargs="+", default=["grocery", "clinic", "synthetic"])
    ap.add_argument("--save", action="store_true", help="write a report to results/")
    args = ap.parse_args()
    settings.openai_temperature = None      # as in production, so runs differ and are averaged

    def one(job):
        (name, day, transcript, expected), run = job
        listed = [g["description"] for g in extract_meeting_intelligence(transcript, date.fromisoformat(day))["gaps"]]
        return {"meeting": name, "run": run, "expected": expected, "listed": listed, **mark(transcript, expected, listed)}

    jobs = [(m, run) for m in meetings(args.sets) for run in range(args.runs)]
    with ThreadPoolExecutor(10) as pool:
        rows = list(pool.map(one, jobs))

    md = [f"# Risks, {args.label}", "", "| Meetings | Planted risks found | Listed per meeting | Listed ones that are useful |", "|---|---|---|---|"]
    for group in args.sets:
        rs = [r for r in rows if (r["meeting"] == group or group == "synthetic" and r["meeting"] not in LONG)]
        found, planted = sum(f > 0 for r in rs for f in r["found"]), sum(len(r["expected"]) for r in rs)
        listed, useful = sum(len(r["listed"]) for r in rs), sum(sum(r["useful"]) for r in rs)
        md.append(f"| {group} | {found} of {planted} ({found / planted:.0%}) | {listed / len(rs):.1f} | {useful} of {listed} ({useful / max(listed, 1):.0%}) |")
    print("\n".join(md))
    for r in rows:
        if r["meeting"] in LONG and r["run"] == 0:
            print(f"\n{r['meeting']} found={r['found']}")
            for text, ok in zip(r["listed"], r["useful"]):
                print("  ", "ok " if ok else "BAD", text)
    if args.save:
        print(write_results(f"risks-{args.label}", {"rows": rows}, "\n".join(md) + "\n"))


if __name__ == "__main__":
    main()
