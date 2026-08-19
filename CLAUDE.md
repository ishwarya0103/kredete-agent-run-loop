# Kredete Take-Home — Agent Run Loop

## Stack

- **Backend**: Python 3 + FastAPI + Uvicorn. In-memory storage only (plain dicts), no database.
- **Frontend**: single static `frontend/index.html` — vanilla JS, no build step, no framework. Served
  directly by FastAPI so there's no CORS to deal with.
- **Mocked tool**: a fake "web search" function that returns canned strings per step. No real model
  or API calls anywhere in the system.

## Why this stack

FastAPI gives async background tasks for free (needed to run steps in the background while the
frontend polls) and Pydantic models double as both the in-memory record and the JSON response
shape, with no serialization code to write. Small, standard, easy to defend.

## How to run it (one command)

```bash
cd /Users/ishwarya/Desktop/kredete-agent-run-loop
chmod +x run.sh && ./run.sh
```

`run.sh` creates `.venv` if it doesn't exist, installs `backend/requirements.txt` only if it's
changed since the last run (via a stamp file in `.venv`), and starts Uvicorn on port 8000. Safe
to re-run any time — it's idempotent, and picks up right where it left off on a second run.

Then open http://localhost:8000 in a browser — the frontend is served from `/` by the same
process as the API, so everything is on one origin and one port. Ctrl-C stops the server.

<details>
<summary>Manual steps, if you'd rather not use the script</summary>

```bash
python3 -m venv .venv && source .venv/bin/activate   # first time only
pip install -r backend/requirements.txt              # first time only
uvicorn backend.main:app --reload --port 8000
```
</details>

For the three-scenario walkthrough (normal run, duplicate idempotency key, forced failure), see
`demo.md` for exact curl commands and expected output.

## How to run the tests

```bash
pip install -r backend/requirements-dev.txt   # first time only (adds pytest + httpx)
pytest tests/ -v
```

`tests/conftest.py` clears the in-memory run store between tests and sets the per-step delay to
0 (via `STEP_DELAY_SECONDS`) so the suite runs instantly instead of waiting on the real
simulated work time.

## API

- `POST /runs` — body `{"goal": "..."}`. Optional `Idempotency-Key` request header: if a key has
  been seen before, returns the original run's current record instead of starting a new one
  (see decisions.md). Creates a run, starts executing it in the background, returns the run
  record immediately (status `pending`).
- `GET /runs/{id}` — returns the current run record: status (`pending` / `running` / `completed`
  / `failed` / `max_steps_exceeded`), steps so far, output, `credits_spent`, `step_cost`.

### Testing conventions built into the mock

- A goal containing `fail-on-step-N` (e.g. `"fail-on-step-2: research X"`) forces the mocked tool
  to fail on step N (1-indexed), putting the run into `status: "failed"`.
- A goal with more than 3 comma-separated subgoals produces a plan longer than the 5-step cap
  (`MAX_STEPS` in `backend/main.py`), putting the run into `status: "max_steps_exceeded"`.

## Project layout

```
run.sh                        one-command start: venv + deps + server (see above)
backend/
  main.py                  FastAPI app, in-memory run store, mock tool, run executor,
                            loop bounding, idempotency, credit accounting
  requirements.txt
  requirements-dev.txt      adds pytest + httpx for the test suite
tests/
  conftest.py                autouse fixture: clears state, zeroes step delay
  test_run_loop.py            10 tests covering the three hard parts
pytest.ini                    pythonpath config so `import backend.main` resolves
frontend/
  index.html                single-file UI: goal form, live step list, final output,
                            color-coded terminal states, credits-spent line
PROGRESS.md                  running log of what's built / left / decisions / open questions
CLAUDE.md                     this file
decisions.md                  ~half-page decisions writeup for submission (loop bound, mid-run
                            failure, credit accounting, the one uncertain trade-off)
demo.md                       exact curl commands + expected output for the three required
                            screen-recorded scenarios
ai-context-summary.md         objective record of what was AI-built and what's worth reading
                            closely before recording (not the human's own AI note)
TASK.md                       the original spec from the client (do not edit)
```

## Constraints from the task owner

- Never run `git push`. Local commits only — pushing is done by the human.
- The human writes their own AI note for submission — `ai-context-summary.md` is reference
  material for that, not a substitute for it.

## Status

Phases 1-3 complete (happy path; loop bounding + idempotency + credit accounting; decisions/demo/
context docs). See PROGRESS.md for what's left (browser smoke test, screen recording, clean-
checkout verification).
