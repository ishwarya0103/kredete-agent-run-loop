import asyncio
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Kredete Agent Run Loop")

MAX_STEPS = 5  # hard cap on steps executed per run
STEP_COST = 10  # credits charged per completed step (integer, no floats anywhere)
STEP_DELAY_SECONDS = 1  # simulated per-step work time; tests monkeypatch this to 0

FAIL_STEP_PATTERN = re.compile(r"fail-on-step-(\d+)", re.IGNORECASE)


class StepModel(BaseModel):
    index: int
    description: str
    status: str  # pending | running | completed | failed
    result: Optional[str] = None


class RunModel(BaseModel):
    id: str
    goal: str
    status: str  # pending | running | completed | failed | max_steps_exceeded
    steps: List[StepModel] = []
    output: Optional[str] = None
    created_at: str
    credits_spent: int = 0
    step_cost: int = STEP_COST


class RunCreate(BaseModel):
    goal: str


RUNS: dict[str, RunModel] = {}
# Idempotency-Key header -> run id. Only ever read/written inside the (non-awaiting) check in
# create_run, so there is no race window between the lookup and the write in this single-threaded
# event loop.
IDEMPOTENCY_KEYS: dict[str, str] = {}


def mock_web_search(goal: str, step_num: int) -> str:
    """Fake tool call standing in for a real web search / model call."""
    return f"[mock search #{step_num}] Top result for '{goal}': relevant finding {step_num}."


def parse_fail_step(goal: str) -> Optional[int]:
    """A goal like 'fail-on-step-2' forces the mocked tool to error on step 2 (1-indexed)."""
    match = FAIL_STEP_PATTERN.search(goal)
    return int(match.group(1)) if match else None


def build_plan(goal: str) -> List[str]:
    """More comma-separated subgoals in the request means more steps -- this is what lets a goal
    exceed MAX_STEPS and exercise the loop-bounding path."""
    subgoals = [s.strip() for s in goal.split(",") if s.strip()]
    if not subgoals:
        subgoals = [goal]

    plan = ["Break the goal down into a research plan"]
    if len(subgoals) == 1:
        plan.append(f"Search for background information on: {subgoals[0]}")
        plan.append(f"Search for more specific details on: {subgoals[0]}")
    else:
        plan.extend(f"Search for information on: {s}" for s in subgoals)
    plan.append("Synthesize findings into a final result")
    return plan


def compose_output(goal: str, steps: List[StepModel]) -> str:
    findings = "\n".join(f"- {s.result}" for s in steps if s.result)
    return f"Result for goal: \"{goal}\"\n\n{findings}"


async def execute_run(run_id: str) -> None:
    run = RUNS[run_id]
    run.status = "running"
    plan = build_plan(run.goal)
    fail_step = parse_fail_step(run.goal)

    for i, description in enumerate(plan):
        if i >= MAX_STEPS:
            run.status = "max_steps_exceeded"
            run.output = (
                f"Run stopped after the {MAX_STEPS}-step cap; the full plan needed "
                f"{len(plan)} steps. {run.credits_spent} credits were spent on the "
                f"{MAX_STEPS} completed steps and are kept, not refunded, since that work "
                f"genuinely happened. Submit a new run with a smaller/more focused goal to "
                f"retry -- this run will not resume."
            )
            return

        step = StepModel(index=i, description=description, status="running")
        run.steps.append(step)
        await asyncio.sleep(STEP_DELAY_SECONDS)  # simulate the step doing work

        if fail_step is not None and (i + 1) == fail_step:
            step.status = "failed"
            step.result = f"Tool call failed on step {i + 1} (forced failure for testing)."
            run.status = "failed"
            run.output = (
                f"Run failed on step {i + 1} of {len(plan)}. {run.credits_spent} credits were "
                f"spent on the {i} completed step(s) before the failure and are kept, not "
                f"refunded, since that work genuinely happened. To retry, submit a new "
                f"POST /runs with a new Idempotency-Key -- this is a fresh attempt, not a "
                f"resume of this failed run."
            )
            return

        try:
            step.result = "Plan created." if i == 0 else mock_web_search(run.goal, i)
        except Exception:
            step.status = "failed"
            step.result = f"Tool call failed unexpectedly on step {i + 1}."
            run.status = "failed"
            run.output = (
                f"Run failed on step {i + 1} of {len(plan)} due to an unexpected error. "
                f"{run.credits_spent} credits were spent on the {i} completed step(s) before "
                f"the failure and are kept, not refunded, since that work genuinely happened. "
                f"To retry, submit a new POST /runs with a new Idempotency-Key -- this is a "
                f"fresh attempt, not a resume of this failed run."
            )
            return

        step.status = "completed"
        run.credits_spent += STEP_COST

    run.output = compose_output(run.goal, run.steps)
    run.status = "completed"


@app.post("/runs", response_model=RunModel)
async def create_run(
    payload: RunCreate,
    background_tasks: BackgroundTasks,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
) -> RunModel:
    if idempotency_key:
        existing_run_id = IDEMPOTENCY_KEYS.get(idempotency_key)
        if existing_run_id is not None:
            # Same key seen before: hand back the original run as-is (whatever state it's in
            # now), don't start a new run, don't charge anything.
            return RUNS[existing_run_id]

    run_id = str(uuid.uuid4())
    run = RunModel(
        id=run_id,
        goal=payload.goal,
        status="pending",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    RUNS[run_id] = run
    if idempotency_key:
        IDEMPOTENCY_KEYS[idempotency_key] = run_id
    background_tasks.add_task(execute_run, run_id)
    return run


@app.get("/runs/{run_id}", response_model=RunModel)
async def get_run(run_id: str) -> RunModel:
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.get("/")
async def serve_frontend() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")
