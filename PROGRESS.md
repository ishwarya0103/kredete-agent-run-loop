# Progress

## Status: Phase 1 done (happy path working end to end)

## Built so far
- `backend/main.py` — FastAPI app, in-memory `RUNS` dict, `POST /runs`, `GET /runs/{id}`,
  serves `frontend/index.html` at `/`.
- Mocked tool (`mock_web_search`) + fixed 4-step plan (`build_plan`): break down goal → two
  "searches" → synthesize. No real model/API calls anywhere.
- Run execution is a FastAPI `BackgroundTasks` job (`execute_run`): appends each step as
  `running`, sleeps 1s to simulate work, fills in the result, marks it `completed`. Run status
  moves `pending` → `running` → `completed`.
- `frontend/index.html` — single file, vanilla JS. Form posts the goal, then polls
  `GET /runs/{id}` every 700ms and renders steps live plus the final output box.
- `backend/requirements.txt` (fastapi, uvicorn), `.venv` created and dependencies installed.
- Verified via curl: `POST /runs` returns immediately with `status: pending`; polling
  `GET /runs/{id}` shows steps filling in and ends at `status: completed` with a populated
  `output` field. Full JSON trace confirmed correct (see session for example).

## Left to do (Phase 1)
- [x] FastAPI backend: `POST /runs` (mocked tool, 3-5 steps, in-memory), `GET /runs/{id}`
- [x] Single-file HTML/JS frontend: submit goal, poll and show steps as they complete, show final
      output
- [x] Manual smoke test: submitted a goal via curl, watched steps fill in and run reach
      `completed` with correct output end to end
- [ ] Browser smoke test of the actual UI — no browser automation tool was available in this
      session (user chose not to install the Claude in Chrome extension). The HTML/JS was
      reviewed carefully and the API contract it depends on was verified via curl, but the page
      itself has not been visually confirmed in a real browser yet. **Recommend the user open
      http://localhost:8000 once and submit a goal to confirm the UI renders as expected.**
- [ ] Confirm run/start instructions in CLAUDE.md actually work from a clean checkout (not yet
      re-tested from a fully clean clone — only from the same working tree used to build it)

## Explicitly NOT in Phase 1 (deferred to phase 2 per task owner's instructions)
- Loop bounding / max-steps enforcement
- Idempotency (duplicate `POST /runs` with same request should not double-run or double-charge)
- Credit accounting (exact, no float drift)
- Mid-run failure handling / recovery state

## Key decisions so far
- Stack: FastAPI + Uvicorn, vanilla JS single HTML file, in-memory dict store. See CLAUDE.md for
  rationale.
- Frontend served by the same FastAPI process (not a separate static server) to avoid CORS
  entirely.
- Run execution happens as a FastAPI background task so `POST /runs` returns immediately and the
  frontend polls `GET /runs/{id}` to watch steps complete live.
- Mocked tool is a simple fake "web search" returning canned strings per step index — no real
  model/API calls anywhere.

## Open questions for the user
- None yet.

## Next up (Phase 2, not started)
- Loop bounding: enforce a max step count and decide what the run's status/output look like when
  it's hit.
- Idempotency: same `POST /runs` request submitted twice (simulating a client retry) must not
  execute the run twice or double-count credits. Needs a request-level idempotency key or
  content-based dedup — not yet decided.
- Exact credit accounting: track credits spent per run with no float drift (likely integer
  cents/units, not floats) and no double counting on retry.
- Mid-run failure handling: a step fails partway — decide what happens to the run's status, the
  steps already completed, and the credits already spent, and how the user retries/recovers.

## Git
- Never `git push` — local commits only, per explicit instruction.
