import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="Kredete Agent Run Loop")


class StepModel(BaseModel):
    index: int
    description: str
    status: str  # pending | running | completed
    result: Optional[str] = None


class RunModel(BaseModel):
    id: str
    goal: str
    status: str  # pending | running | completed
    steps: List[StepModel] = []
    output: Optional[str] = None
    created_at: str


class RunCreate(BaseModel):
    goal: str


RUNS: dict[str, RunModel] = {}


def mock_web_search(goal: str, step_num: int) -> str:
    """Fake tool call standing in for a real web search / model call."""
    return f"[mock search #{step_num}] Top result for '{goal}': relevant finding {step_num}."


def build_plan(goal: str) -> List[str]:
    return [
        "Break the goal down into a research plan",
        f"Search for background information on: {goal}",
        f"Search for more specific details on: {goal}",
        "Synthesize findings into a final result",
    ]


def compose_output(goal: str, steps: List[StepModel]) -> str:
    findings = "\n".join(f"- {s.result}" for s in steps if s.result)
    return f"Result for goal: \"{goal}\"\n\n{findings}"


async def execute_run(run_id: str) -> None:
    run = RUNS[run_id]
    run.status = "running"
    plan = build_plan(run.goal)

    for i, description in enumerate(plan):
        step = StepModel(index=i, description=description, status="running")
        run.steps.append(step)
        await asyncio.sleep(1)  # simulate the step doing work
        step.result = "Plan created." if i == 0 else mock_web_search(run.goal, i)
        step.status = "completed"

    run.output = compose_output(run.goal, run.steps)
    run.status = "completed"


@app.post("/runs", response_model=RunModel)
async def create_run(payload: RunCreate, background_tasks: BackgroundTasks) -> RunModel:
    run_id = str(uuid.uuid4())
    run = RunModel(
        id=run_id,
        goal=payload.goal,
        status="pending",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    RUNS[run_id] = run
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
