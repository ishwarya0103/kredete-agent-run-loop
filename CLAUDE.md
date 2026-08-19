# Kredete Take-Home — Agent Run Loop

## Stack

- **Backend**: Python 3 + FastAPI + Uvicorn. In-memory storage only (a plain dict), no database.
- **Frontend**: single static `frontend/index.html` — vanilla JS, no build step, no framework. Served
  directly by FastAPI so there's no CORS to deal with.
- **Mocked tool**: a fake "web search" function that returns canned strings per step. No real model
  or API calls anywhere in the system.

## Why this stack

FastAPI gives async background tasks for free (needed to run steps in the background while the
frontend polls) and Pydantic models double as both the in-memory record and the JSON response
shape, with no serialization code to write. Small, standard, easy to defend.

## How to run it

```bash
cd /Users/ishwarya/Desktop/kredete-agent-run-loop
python3 -m venv .venv && source .venv/bin/activate   # first time only
pip install -r backend/requirements.txt              # first time only
uvicorn backend.main:app --reload --port 8000
```

Then open http://localhost:8000 in a browser — the frontend is served from `/` by the same
process as the API, so everything is on one origin and one port.

## API

- `POST /runs` — body `{"goal": "..."}`. Creates a run, starts executing it in the background,
  returns the run record immediately (status `pending`/`running`).
- `GET /runs/{id}` — returns the current run record (status, steps so far, output once done).

## Project layout

```
backend/
  main.py            FastAPI app, in-memory run store, mock tool, run executor
  requirements.txt
frontend/
  index.html          single-file UI: goal form, live step list, final output
PROGRESS.md            running log of what's built / left / decisions / open questions
TASK.md                 the original spec from the client (do not edit)
```

## Constraints from the task owner

- Never run `git push`. Local commits only — pushing is done by the human.
- Phase 1 (current) is happy-path only: no loop bounding, no idempotency/retry handling, no
  credit accounting. Those are explicitly phase 2.
