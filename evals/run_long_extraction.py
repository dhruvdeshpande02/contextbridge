"""
Does a long meeting keep all its tasks and decisions?

    python -m evals.run_long_extraction --company tune --runs 2
"""
from __future__ import annotations

import argparse
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from evals.common import write_results
from evals.long_meetings import COMPANIES, LINES_PER_PART, load, score

from app.core.config import settings
from app.services.llm import extract_meeting_intelligence

PROBLEMS = ("missed", "lost", "twice", "out_of_date", "wrong_who", "wrong_due", "rejected_saved", "extra")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--company", choices=list(COMPANIES), default="tune")
    ap.add_argument("--sizes", default=",".join(LINES_PER_PART))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--label", default="now")
    ap.add_argument("--save", action="store_true", help="write a report to results/")
    args = ap.parse_args()
    settings.openai_temperature = None      # as in production, so runs differ and are averaged
    company = COMPANIES[args.company]

    def one(job):
        size, run = job
        t0 = time.perf_counter()
        # No date is passed: the transcript says it, and the pipeline has to find it.
        result = extract_meeting_intelligence(load(args.company, size), reference_date=None)
        s = score(company, result)
        return {"size": size, "run": run, "seconds": round(time.perf_counter() - t0, 1), "gaps": len(result["gaps"]),
                "date_right": result["meeting_date"] == company.date, **s, "result": result}

    jobs = [(size, run) for size in args.sizes.split(",") for run in range(args.runs)]
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(one, jobs))

    md = [f"# Long meetings, {args.company}, {args.label}", "",
          "| Meeting | Characters | Tasks saved | Decisions saved | Lost completely | Right person | Right date | Saved twice | Out of date | Turned-down ideas saved | Extra items | Gaps | Seconds |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for size in args.sizes.split(","):
        rs = [r for r in rows if r["size"] == size]
        avg = lambda f: f"{sum(f(r) for r in rs) / len(rs):.1f}".removesuffix(".0")
        nt, nd = rs[0]["tasks_total"], rs[0]["decisions_total"]
        md.append(f"| {size} | {len(load(args.company, size)):,} | {avg(lambda r: r['tasks'])} of {nt} | {avg(lambda r: r['decisions'])} of {nd} | {avg(lambda r: len(r['lost']))} | "
                  f"{avg(lambda r: r['who'])} | {avg(lambda r: r['due'])} | " +
                  " | ".join(avg(lambda r, k=k: len(r[k])) for k in ("twice", "out_of_date", "rejected_saved", "extra")) +
                  f" | {avg(lambda r: r['gaps'])} | {avg(lambda r: r['seconds'])} |")
    print("\n".join(md))
    for r in rows:
        print(f"\n{r['size']} run {r['run']} meeting date {'ok' if r['date_right'] else 'WRONG ' + str(r['result']['meeting_date'])}")
        for k in PROBLEMS:
            for x in r[k]:
                print(f"   {k}: {x}")
    if args.save:
        print(write_results(f"long-extraction-{args.company}-{args.label}", {"rows": rows}, "\n".join(md) + "\n"))


if __name__ == "__main__":
    main()
