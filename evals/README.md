# ContextBridge evals

Measures how well the RAG pipeline performs, stage by stage, on a synthetic
dataset whose right answers are known by construction.

```
transcript ──► extract_meeting_intelligence ──► decisions / actions / gaps     run_extraction.py
          └──► chunk_text → embed_texts → retrieve_chunks (top-k)              run_retrieval.py, sweep.py
                                             └──► answer_with_context          run_generation.py
```

Every runner calls the **production functions** in `app/services/` (no copies),
so the numbers describe the app's own code. Since December 2026 the app sends the
whole transcript for a question about one meeting of up to 90,000 characters; the
retrieval and answer runners still test the vector search used for longer ones. Gemini plays two roles:
it writes the synthetic test data, and it judges answers. The pipeline under
test is GPT, so the judge comes from a different model family.

## Setup

Run from the repo root, with the Docker stack up (`db` on `127.0.0.1:5433`).

```powershell
python -m venv --system-site-packages .venv
.venv\Scripts\python -m pip install -r requirements.txt -r evals\requirements.txt "httpx==0.27.2"
```

`httpx==0.27.2` matters: `google-genai` pulls in a newer httpx that breaks the
pinned `openai==1.51` client (`unexpected keyword argument 'proxies'`).

`.env` needs `OPENAI_API_KEY` (pipeline) and `GEMINI_API_KEY` (generator/judge).
Optional overrides:

| Variable | Default | Purpose |
|---|---|---|
| `EVAL_GENERATOR_MODEL` | `gemini-3.5-flash`, then others | writes the synthetic dataset |
| `EVAL_JUDGE_MODEL` | `gemini-3-flash-preview`, then others | grades answers and unplanted gaps |
| `EVAL_MATCHER_MODEL` | `gemini-3.5-flash-lite`, then others | confirms borderline extraction matches |
| `EVAL_DATABASE_URL` | `...@127.0.0.1:5433/contextbridge_eval` | throwaway DB, recreated every run |

Each is a comma-separated list, tried in order when a model is unavailable (see
`common.py`). Gemini Pro has no free-tier quota, hence Flash. With a paid key, set the
judge to a Pro model for stricter grading.

## Commands

```powershell
.venv\Scripts\python -m evals.generate_dataset           # build datasets/synthetic_v1.jsonl (+ _review.md)
.venv\Scripts\python -m evals.run_retrieval              # Hit/Recall/Precision@k, MRR, nDCG
.venv\Scripts\python -m evals.run_extraction             # P/R/F1 per item type, field accuracy, calibration
.venv\Scripts\python -m evals.run_generation             # accuracy, faithfulness, refusals, failure causes
.venv\Scripts\python -m evals.run_long_extraction --company held_out --runs 3   # tasks lost from long meetings
.venv\Scripts\python -m evals.sweep                      # chunk size × overlap × k grid
.venv\Scripts\python -m pytest evals/tests               # metric unit tests (no API calls)
```

Each run writes `results/<kind>-<timestamp>.json` (everything, per question)
and a `.md` summary (`run_long_extraction` only with `--save`). Pipeline outputs, embeddings and judge verdicts are
cached in `.cache/`, so reruns are nearly free. Pass `--refresh` to re-run the
pipeline (needed after changing a prompt or model). A prompt or model change
already invalidates the cache key automatically. `--refresh` is for measuring
run-to-run variance.

## What each metric means

**Retrieval.** For each answerable question, a chunk counts as *relevant* if
it contains at least half of one of the question's gold evidence quotes.
- `hit@k`: any relevant chunk in the top k.
- `recall@k`: share of the evidence quotes covered by the top k. Multi-hop
  questions need every quote.
- `precision@k`: relevant chunks ÷ k. Short meetings with fewer than k chunks
  cap this, by design.
- `mrr`: 1 / rank of the first relevant chunk.
- `ndcg@k`: ranking quality against the ideal ordering.
- Modes: `scoped` searches one meeting (`/meetings/{id}/ask`). `global`
  searches all meetings, like the agent's `search_transcripts`, so the other
  transcripts act as distractors.

**Extraction.** Predictions are matched one-to-one to gold items by embedding
similarity: ≥ 0.85 counts as a match, 0.55–0.85 goes to the Gemini matcher to
confirm, and anything lower never matches.
- Precision, recall and F1 are micro-averaged over the dataset.
- Field accuracy is computed on matched pairs: owner, assignee, `due_date`
  (exact ISO), `depends_on` present or absent, `risk_level`.
- ECE (expected calibration error) checks whether a decision's `confidence`
  matches how often such decisions are actually right.
- Gaps get two precisions. *Strict* counts only planted gaps. *Lenient* also
  counts unplanted gaps that the judge finds supported by the transcript.

**Answers.** The judge sees the question, gold answer, retrieved excerpts and
the answer it's grading.
- `accuracy` scores correct as 1 and partial as 0.5. `strict_accuracy` counts
  only fully correct answers.
- `faithfulness`: no claims beyond the excerpts.
- `refusal accuracy`: answering "not in the meeting" for unanswerable questions.
- `false refusal rate`: refusing questions that *are* answerable.
- Failure causes:
  - `retrieval_miss`: no evidence was retrieved.
  - `partial_retrieval`: some of the evidence was retrieved.
  - `generation_miss`: all the evidence was retrieved and the answer was still wrong.
  - `hallucinated_answer`: an unanswerable question got an invented answer.
  - `false_refusal`: the evidence was there but the model refused.
- `--judge-repeat N` re-judges N answers to check the judge agrees with itself.

## Agent

`run_agent.py` asks the same questions of the original route (one search, one
prompt) and of the agent, and marks answers with fixed patterns instead of a
judge model. The meetings, questions and pass marks are in `agent_cases.py`.

```powershell
.venv\Scripts\python -m evals.run_agent agent --set main --repeats 5   # or before; sets: main, fresh, trail, final, overview,
# live, handover, large, unseen, unseen-large
.venv\Scripts\python -m evals.run_agent compare A.json B.json
```

Results on 28 December 2026:

| Set | Meetings | Original | Agent |
|---|---|---|---|
| main: simple, older meetings, full lists, multi-step | 24 | 50% | 96% |
| overview: all risks, all decisions, how many meetings | 24 | 48% | 100% |
| fresh: other people and topics | 8 | 83% | 98% |
| trail: mostly multi-step | 10 | 90% | 98% |
| final: small account | 5 | 100% | 100% |

How to read this:
- The agent was improved after seeing results on every set, so these are not
  scores on unseen questions. New questions are the only fair next test.
- `main` and `fresh` had 3 tries per question for the original route, 5 for the agent.
  `overview` gained one question (declining to write a poem) after the original was scored.
- On small accounts nearly everything fits in one prompt and there is little to gain.

### After the first live test

The first real questions asked on the site failed: "Ravi can't publish the pages
yet. Who is he waiting on, by when, and why is it late?" left out who, and the
follow-up "what else is she working on?" then picked the wrong person. Both are
now the `live` set. "First release" is the agent in the table above.

| Set | First release | Now |
|---|---|---|
| live: the two questions that failed | 30% | 100% |
| handover: the same kind of question, other people | 89% | 100% |
| large: live and handover hidden among 24 other meetings | 46% | 100% |
| unseen: written before the main fix | 88% | 96% |
| unseen-large: unseen among 24 other meetings | not run | 96% |
| main / overview / fresh / trail / final | 96 / 100 / 98 / 98 / 100% | 100 / 98 / 100 / 95 / 100% |

What changed: a search that finds a blocked task now brings the blocker's owner,
date and reason along; a date limit no longer hides a person's other tasks; the
first round must look something up; the prompt says what an answer about a
blocker has to contain.

- 3 to 10 tries per question, so a few points either way is chance.
- The first-release runs of the live, handover, large and unseen sets were not saved in `results/`.
- `unseen` results were read while later fixes were made, so it is no longer unseen.
- Tried and dropped: giving small accounts a summary up front. The agent then
  answered from it without looking anything up. A larger model (gpt-4.1-mini)
  cost about 2.5 times as much and did no better once search followed blockers.

## Long meetings

`run_long_extraction.py` checks that long meetings keep their tasks and
decisions. `long_meetings.py` spreads 12 tasks and 7 decisions through ordinary
talk at three lengths. Some are repeated, changed or taken by someone later, and
two ideas are turned down. `tune` was used while building; `held_out` is another
company. Averages of 3 runs, one call before and in parts after:

| Meeting | Characters | Tasks saved (of 12) | Decisions saved (of 7) | Lost completely (of 19) |
|---|---|---|---|---|
| tune, short | 5,341 | 8.3 → 11 | 4.7 → 7 | 6 → 1 |
| tune, medium | 16,083 | 10 → 12 | 5 → 7 | 4 → 0 |
| tune, long | 70,775 | 9 → 11 | 4 → 7 | 6 → 0 |
| held_out, short | 5,768 | 9.7 → 10.7 | 5.3 → 7 | 4 → 1.3 |
| held_out, medium | 19,589 | 10 → 10.3 | 5 → 6.7 | 4 → 1 |
| held_out, long | 75,209 | 7.3 → 10.7 | 4.7 → 5.3 | 5 → 1.7 |

- A task or decision that is not saved but not lost either is in the other list.
- Rewording the prompt to ask for every small task saved all 12 tasks, but on
  `synthetic_v1` it filed decisions as tasks and added many extras, so the
  original prompt stayed. The held-out set was scored for those variants too, so
  it is no longer completely unseen.
- On `synthetic_v1` only the two busiest of the ten meetings are read in halves.
  With the same grader (GPT-4.1, as Gemini was unavailable), task recall went from
  88% to 94% and precision from 77% to 72%; decision recall from 100% to 91% and
  precision from 82% to 71%.
- A 400,000 character upload took about two minutes and $0.08.

## Risks

`run_risks.py` checks that the app notices problems nobody dealt with. Two long
meetings have planted ones: `grocery` was used while building, `clinic` was not.
GPT-4.1 marks the answers. 3 runs each, one combined read before and a separate
read for risks after, both with gpt-4o-mini:

| Meetings | Planted risks found | Listed per meeting | Listed ones that are useful |
|---|---|---|---|
| grocery | 2 of 12 → 7 of 12 | 5.3 → 2.7 | 12% → 62% |
| clinic (unseen) | 3 of 15 → 12 of 15 | 2.3 → 4.0 | 71% → 92% |
| synthetic_v1, 10 meetings | 27 of 39 → 34 of 39 | 1.6 → 2.5 | 51% → 50% |

- The prompt was also tuned on `synthetic_v1`, so only `clinic` is a fair test, and it is one meeting.
- About half of what is listed for the `synthetic_v1` meetings is still a general worry.
- gpt-4.1-mini, tried on an earlier version of the prompt, was no better.

```powershell
.venv\Scripts\python -m evals.run_risks --label now --save    # about $0.20, mostly for the marking
```

## Dataset

`specs.py` defines 10 scenarios (1:1s through working sessions of about 1,800 words,
`.txt` and `.vtt`) and the facts to plant in each. `generate_dataset.py` has
Gemini write the transcript and gold labels, then validates every case
automatically:
- every evidence quote must appear verbatim,
- dates must be ISO and not before the meeting,
- each case must have the exact mix of question types,
- unanswerable questions must have no evidence.

A case that fails is regenerated with the errors fed back. `.vtt` cases are
rendered to WebVTT and parsed back through the production `parse_transcript`.

Automatic checks can't catch a wrong label. **Read
`datasets/synthetic_v1_review.md` and fix or drop bad cases** before trusting
small differences in scores. To add cases, add a spec and run
`generate_dataset --only <id>`.

## Pipeline settings the evals rely on

These live in `app/core/config.py`; defaults keep production behaviour unchanged.
- `OPENAI_TEMPERATURE`: unset in production. The eval harness forces 0.
- `CHUNK_TOKENS` (300), `CHUNK_OVERLAP_TOKENS` (50), `RETRIEVAL_TOP_K` (5).
- `extract_meeting_intelligence(..., reference_date=)` pins "today" so
  relative dates resolve the same way on every run.
