# Progress

## Status: Phase 3 done — decisions.md, demo.md, and ai-context-summary.md written for
submission. All code (phases 1-2) implemented and verified via curl.

## Built in Phase 1
- `backend/main.py` — FastAPI app, in-memory `RUNS` dict, `POST /runs`, `GET /runs/{id}`,
  serves `frontend/index.html` at `/`.
- Mocked tool (`mock_web_search`) + plan builder (`build_plan`): break down goal → one search
  step per subgoal → synthesize. No real model/API calls anywhere.
- Run execution is a FastAPI `BackgroundTasks` job (`execute_run`): appends each step as
  `running`, sleeps 1s to simulate work, fills in the result, marks it `completed`.
- `frontend/index.html` — single file, vanilla JS. Form posts the goal, then polls
  `GET /runs/{id}` every 700ms and renders steps live plus the final output box.
- `backend/requirements.txt` (fastapi, uvicorn), `.venv` created and dependencies installed.

## Built in Phase 2

- **Loop bounding (`MAX_STEPS = 5` in `backend/main.py`).** `build_plan()` now derives step count
  from the goal — comma-separated subgoals each get their own search step — so a goal *can*
  produce a plan longer than 5 steps (this is what makes the cap testable). `execute_run()` checks
  before starting each step: if the next step index would be `>= MAX_STEPS`, it stops immediately,
  sets `status = "max_steps_exceeded"`, and does not touch the step that would have exceeded the
  cap (no silent truncation, no infinite loop).
- **Idempotency via `Idempotency-Key` request header.** Chose the header (Stripe-style) over a
  body field because it's the conventional REST idiom for "this exact request, don't repeat it"
  and keeps the request body purely about the run's content. `IDEMPOTENCY_KEYS: dict[str, str]`
  maps key → run id. On `POST /runs`, if the key has been seen before, the handler returns
  `RUNS[existing_run_id]` immediately — whatever state that run is currently in — without creating
  a new run or touching credits. No lock is needed: the check-then-write in `create_run` has no
  `await` between them, so it's atomic under asyncio's single-threaded event loop.
- **Exact credit accounting.** `STEP_COST = 10` (int). `RunModel.credits_spent` is an `int`,
  incremented by `STEP_COST` only when a step's status flips to `"completed"`. No floats appear
  anywhere in the credit math, so there's no drift to worry about.
- **Forced mid-run failure for testing.** A goal containing `fail-on-step-N` (e.g.
  `"fail-on-step-2: ..."`) makes `execute_run()` mark that step `"failed"` and the run
  `status = "failed"` instead of completing it. Steps before the failure keep their `completed`
  status and their credits.
- **Frontend updates:** step list items render a distinct style for `failed` steps (red), and the
  status line / output box are color-coded per terminal status (green completed, red failed,
  amber max_steps_exceeded). A credits line (`Credits spent: N (cost per step)`) is now always
  shown. Idempotency-Key testing was done via curl per the task instructions; no UI control was
  added for it since it wasn't asked for and keeping the form minimal was the point.

## Decisions to remember (so I can defend them)

- **Credits kept on cap/failure, never refunded.** Both `max_steps_exceeded` and `failed` runs
  keep the credits already spent on steps that actually completed. Reasoning: those tool calls
  genuinely ran and (in a real system) genuinely cost money/API usage — refunding them would mean
  the run loop lies about what it did. The trade-off: a user whose run hits the cap or fails
  "loses" those credits with nothing to show for it in the UI beyond partial step results. Decided
  this is the more honest and simpler model versus a partial-refund scheme, which would need its
  own rules for what counts as "wasted" work.
- **Retry means a brand-new run, not resuming a failed/capped one.** A failed or max-steps-exceeded
  run is terminal. To retry, the client does a fresh `POST /runs` with a new `Idempotency-Key`.
  Simpler than building resume-from-step-N logic, and it matches how the task scenario is worded
  ("submit exact same request again" is the retry case; a failed run recovering is a distinct,
  fresh attempt).
- **`Idempotency-Key` is opt-in.** If the client doesn't send the header, every `POST /runs`
  creates a new run — no idempotency is inferred from the goal text or anything implicit. This
  matches the Stripe-style convention and avoids accidentally deduping two different goals that
  happen to look similar.
- **Loop bound is enforced during execution, not by rejecting the request upfront.** Even though
  `build_plan()` happens to compute the full plan length upfront in this mock, `execute_run()`
  checks the cap step-by-step as if the plan were being discovered incrementally (closer to how a
  real agent decides its next step at runtime rather than planning everything in advance). This
  is the piece I'm least sure about — see "Open questions" below.
- Frontend served by the same FastAPI process (not a separate static server) to avoid CORS
  entirely. Mocked tool is a simple fake "web search" returning canned strings per step index.

## Phase 2 verification (curl, run against a locally started server, server stopped afterward)

1. **Normal run** — `POST /runs` with `Idempotency-Key: demo-key-normal-1`, goal "find the best
   budget espresso machine". Result: 4 steps, `status: completed`, `credits_spent: 40` (4 × 10).
2. **Same request sent twice** — identical goal + same `Idempotency-Key` posted a second time.
   Result: second response returns the *same* run id, `status: completed`, `credits_spent: 40`
   unchanged — no second run created, no extra credits charged.
3. **Forced mid-run failure** — goal `"fail-on-step-2: find the best budget espresso machine"`.
   Result: step 1 `completed`, step 2 `failed`, run `status: failed`, `credits_spent: 10` (only
   the completed step), `output` explains the failure and that a new `POST /runs` with a new
   `Idempotency-Key` is needed to retry.
4. **Max-steps cap** — goal with 6 comma-separated subgoals (`"topic-a, topic-b, ..., topic-f"`,
   an 8-step plan). Result: exactly 5 steps `completed`, run `status: max_steps_exceeded`,
   `credits_spent: 50`, `output` explains the cap and that credits are kept.

Full request/response JSON for all four is in the session transcript.

## Built in Phase 3

- `decisions.md` — the ~half-page submission writeup: how the loop was bounded and why, how the
  mid-run failure is handled (state/credits/retry) and why, how credits are counted precisely,
  and the one trade-off flagged as least certain (cap enforced live vs. rejected upfront). Pulled
  directly from the reasoning already in this file — no new justification invented.
- `demo.md` — exact curl commands for the three required screen-recorded scenarios (normal run,
  duplicate Idempotency-Key, forced failure), each with what output to expect and a line to say
  while narrating. Also includes an optional fourth block for the max-steps cap in case that gets
  asked about live. Requires the server already running (`uvicorn backend.main:app --port 8000`)
  in a separate terminal.
- `ai-context-summary.md` — objective record of what was built in each phase, the decisions the
  user should be able to explain unprompted (idempotency mechanism, why credits aren't refunded,
  why the cap is enforced live), and specific non-obvious code worth reading closely before
  recording (the no-`await`-between-check-and-write atomicity in `create_run`, the in-memory
  design's single-process limitation, the comma-splitting plan generation, the 1-indexed
  `fail-on-step-N` vs. 0-indexed loop variable, in-place mutation of the run/step objects). This
  is explicitly *not* the user's own AI note for submission — that's being written separately, by
  hand.
- `CLAUDE.md` updated: documents the `fail-on-step-N` and comma-subgoal testing conventions, the
  `Idempotency-Key` header and status values in the API section, and the new files in the project
  layout.

## Built in Phase 4 — automated tests

- `tests/test_run_loop.py` (10 tests, pytest + FastAPI `TestClient`) covering exactly the three
  hard parts: normal run (status/step-count/credits), loop bounding (stops at `MAX_STEPS` with
  `max_steps_exceeded`, credits reflect only completed steps, plus a sanity check that a
  within-cap plan is unaffected), idempotency (same key twice returns the same run id and
  unchanged credits, including a back-to-back "still running" case; no key means a fresh run
  every time), partial failure (`failed` status, spent credits kept, a retry with a new key is
  a new run that doesn't touch the failed run's record), and credit precision (exact integers
  across several scenarios, and idempotent replays never add credits).
- `tests/conftest.py`: autouse fixture clears the in-memory `RUNS`/`IDEMPOTENCY_KEYS` dicts
  between tests and monkeypatches `STEP_DELAY_SECONDS` to `0` so tests run instantly instead of
  waiting on the real 1s-per-step simulated delay.
- Added `STEP_DELAY_SECONDS` constant to `backend/main.py` (was a hardcoded `asyncio.sleep(1)`)
  specifically so tests could make it configurable — this is the only behavior-neutral code
  change made to support testing.
- `pytest.ini` (`pythonpath = .`) so `import backend.main` resolves when running `pytest` from
  the project root. `backend/requirements-dev.txt` adds `pytest` and `httpx` (needed by
  FastAPI's `TestClient`) on top of the runtime requirements.
- **Result: all 10 tests passed on the first run** — no gap between the spec and the
  implementation was found this way. One harmless warning appears in the output (Starlette 1.6.0
  suggesting a successor test-transport package, `httpx2`, in place of `httpx`) — not a bug, not
  acted on, noted here in case it's noticed during the walkthrough.
- Run with: `pytest tests/ -v` (from the project root, with `.venv` activated and
  `requirements-dev.txt` installed).

## Built in Phase 5 — one-command run script

- `run.sh` at the project root satisfies TASK.md's "one command way to run it": creates `.venv`
  if it doesn't exist, installs `backend/requirements.txt` only if it's changed since the last
  install (tracked via a stamp file `.venv/.requirements.installed`, compared with `-nt`), then
  starts `uvicorn backend.main:app --port 8000`. Idempotent — safe to re-run; a second run with
  no requirements changes skips straight to starting the server.
- Verified directly: (1) first run from an existing `.venv` — installed deps once, server came
  up, `GET /` returned 200; (2) immediate re-run — printed "Dependencies already up to date.",
  skipped install, server came up; (3) run from a fully clean state (temporarily moved `.venv`
  aside) — created a new venv, installed deps, server came up. Original `.venv` restored
  afterward.
- `CLAUDE.md` updated: one-command instructions (`chmod +x run.sh && ./run.sh`) are now the
  primary "how to run it" path, with the manual step-by-step kept as a collapsed fallback.

## Phase 6 — compliance audit findings + robustness fix

A line-by-line re-read of TASK.md against the actual code/files (not against this progress log)
surfaced one real gap: `execute_run()` only handled the one *scripted* failure mode
(`fail-on-step-N`) via an explicit `if` branch. There was no `try/except` around the actual tool
call, so a genuinely unexpected error (a real bug, not the intentional test convention) would
have crashed the background task silently and left the run stuck at `"running"` forever — no
failed status, no terminal state, ever surfaced to the API consumer.

Fixed: the tool-call line (`step.result = ... mock_web_search(...)`) is now wrapped in
`try/except Exception`. On any unexpected exception, the run gets the same treatment as a
scripted failure — `status: "failed"`, a generic error message, credits already spent on prior
completed steps kept (not refunded), same retry guidance. Added
`test_unexpected_exception_lands_run_in_failed_state_not_stuck_running` (monkeypatches
`mock_web_search` to raise `RuntimeError`, asserts the run still reaches `"failed"` with correct
credits). Full suite re-run: **11/11 passing**, no regressions.

Other audit findings (browser-untested frontend, decisions.md over length, demo.md not
referencing run.sh) are tracked below / being addressed as follow-ups.

## Left to do / not yet done
- [ ] Browser smoke test of the actual UI — no browser automation tool was available in this
      session (user chose not to install the Claude in Chrome extension). The HTML/JS was
      reviewed carefully and the API contract it depends on was verified via curl for every
      status (`completed`, `failed`, `max_steps_exceeded`), but the page itself has not been
      visually confirmed in a real browser. **Recommend opening http://localhost:8000 once and
      running all three scenarios by hand to confirm the UI renders/colors as expected.**
- [x] Confirm run/start instructions work from a fully clean checkout — `run.sh` verified from a
      clean-state `.venv` (see Phase 5 above).
- [ ] Screen recording of the three scenarios (per TASK.md submission requirements) — `demo.md`
      has the exact commands and expected output ready; recording itself is on the user.
- [x] Decisions file (per TASK.md submission requirements) — `decisions.md`. Was ~650 words
      (too long) per a compliance audit; trimmed to 295 words, all four required sections kept.
- [ ] The user's own AI note (per TASK.md submission requirements) — deliberately not written by
      AI; `ai-context-summary.md` is reference material for it, not a substitute.
- [ ] Final submission packaging (repo link/zip, README/one-command-run confirmation) — not
      started, not requested yet.

## Open questions for the user
- Whether enforcing the step cap "as the plan unfolds" (current approach) vs. rejecting the
  request upfront if the anticipated plan is too long is the right call for the real system —
  flagged above as the decision I'm least sure about.

## Git
- Never `git push` — local commits only, per explicit instruction.
- Phase 1 committed as `be93e3e` ("Add phase 1: FastAPI run loop endpoint, mocked tool, vanilla
  JS frontend"). Phase 2 committed as `243d130` ("Add phase 2: loop bounding, idempotency, and
  exact credit accounting"). Phase 3 (decisions.md, demo.md, ai-context-summary.md, doc updates)
  not yet committed — pending user confirmation, as with prior phases.
