# Progress

## Status: Phase 2 done — loop bounding, idempotency, and exact credit accounting through
partial failure are all implemented and verified via curl (see "Phase 2 verification" below).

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

## Left to do / not yet done
- [ ] Browser smoke test of the actual UI — no browser automation tool was available in this
      session (user chose not to install the Claude in Chrome extension). The HTML/JS was
      reviewed carefully and the API contract it depends on was verified via curl for every
      status (`completed`, `failed`, `max_steps_exceeded`), but the page itself has not been
      visually confirmed in a real browser. **Recommend opening http://localhost:8000 once and
      running all three scenarios by hand to confirm the UI renders/colors as expected.**
- [ ] Confirm run/start instructions in CLAUDE.md work from a fully clean checkout (only tested
      from the same working tree used to build it so far).
- [ ] Screen recording of the three scenarios (per TASK.md submission requirements) — not done
      yet, that's on the user.
- [ ] Decisions file (~half page, per TASK.md submission requirements) — the "Decisions to
      remember" section above covers the content; still needs to be turned into the actual
      submission doc if the user wants a separate file for that.

## Open questions for the user
- Whether enforcing the step cap "as the plan unfolds" (current approach) vs. rejecting the
  request upfront if the anticipated plan is too long is the right call for the real system —
  flagged above as the decision I'm least sure about.

## Git
- Never `git push` — local commits only, per explicit instruction.
- Phase 1 committed as `be93e3e` ("Add phase 1: FastAPI run loop endpoint, mocked tool, vanilla
  JS frontend"). Phase 2 not yet committed — pending user confirmation.
