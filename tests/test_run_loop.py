"""Tests for the three hard parts of the run loop: loop bounding, idempotency, and exact
credit accounting through partial failure. See decisions.md for the reasoning behind each
behavior asserted here."""

import time

import backend.main as main_module
from backend.main import MAX_STEPS, STEP_COST

TERMINAL_STATUSES = {"completed", "failed", "max_steps_exceeded"}


def create_run(client, goal, idempotency_key=None):
    headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
    return client.post("/runs", json={"goal": goal}, headers=headers)


def wait_for_terminal(client, run_id, timeout=5.0, interval=0.02):
    deadline = time.time() + timeout
    data = None
    while time.time() < deadline:
        data = client.get(f"/runs/{run_id}").json()
        if data["status"] in TERMINAL_STATUSES:
            return data
        time.sleep(interval)
    raise AssertionError(
        f"run {run_id} did not reach a terminal status within {timeout}s "
        f"(last seen: {data['status'] if data else 'no response'})"
    )


class TestNormalRun:
    def test_completes_with_expected_steps_and_credits(self, client):
        resp = create_run(client, "find the best budget espresso machine", "normal-1")
        assert resp.status_code == 200
        run_id = resp.json()["id"]

        final = wait_for_terminal(client, run_id)
        assert final["status"] == "completed"
        assert len(final["steps"]) == 4
        assert all(s["status"] == "completed" for s in final["steps"])
        assert final["credits_spent"] == 4 * STEP_COST
        assert final["output"] is not None and "espresso" in final["output"]


class TestLoopBounding:
    def test_stops_at_cap_with_max_steps_exceeded(self, client):
        # 6 comma-separated subgoals -> an 8-step plan, which exceeds MAX_STEPS.
        goal = "topic-a, topic-b, topic-c, topic-d, topic-e, topic-f"
        resp = create_run(client, goal, "loopbound-1")
        run_id = resp.json()["id"]

        final = wait_for_terminal(client, run_id)
        assert final["status"] == "max_steps_exceeded"
        assert len(final["steps"]) == MAX_STEPS
        assert all(s["status"] == "completed" for s in final["steps"])
        assert final["credits_spent"] == MAX_STEPS * STEP_COST

    def test_plan_within_cap_is_unaffected(self, client):
        # Sanity check: a plan that fits comfortably under the cap completes normally, not
        # capped -- the bound should only bite when it's actually needed.
        goal = "topic-a, topic-b"
        resp = create_run(client, goal, "loopbound-2")
        final = wait_for_terminal(client, resp.json()["id"])
        assert final["status"] == "completed"
        assert len(final["steps"]) == 4  # break down + 2 searches + synthesize
        assert final["credits_spent"] == 4 * STEP_COST


class TestIdempotency:
    def test_same_key_returns_same_run_without_double_charging(self, client):
        goal = "find the best budget espresso machine"
        first = create_run(client, goal, "idem-1").json()
        wait_for_terminal(client, first["id"])

        second = create_run(client, goal, "idem-1").json()

        assert second["id"] == first["id"]
        assert second["credits_spent"] == 4 * STEP_COST

    def test_duplicate_key_while_still_running_points_at_same_run(self, client):
        # Post twice back-to-back with no wait in between, simulating a retry that arrives
        # before the first response was received -- both must resolve to one run.
        goal = "find the best budget espresso machine"
        first = create_run(client, goal, "idem-inflight-1").json()
        second = create_run(client, goal, "idem-inflight-1").json()

        assert first["id"] == second["id"]

        final = wait_for_terminal(client, first["id"])
        assert final["credits_spent"] == 4 * STEP_COST  # only ever charged once

    def test_no_key_creates_a_fresh_run_each_time(self, client):
        goal = "find the best budget espresso machine"
        first = create_run(client, goal).json()
        second = create_run(client, goal).json()
        assert first["id"] != second["id"]


class TestPartialFailure:
    def test_fails_partway_and_keeps_spent_credits(self, client):
        goal = "fail-on-step-2: find the best budget espresso machine"
        resp = create_run(client, goal, "fail-1")
        run_id = resp.json()["id"]

        final = wait_for_terminal(client, run_id)
        assert final["status"] == "failed"
        assert len(final["steps"]) == 2
        assert final["steps"][0]["status"] == "completed"
        assert final["steps"][1]["status"] == "failed"
        assert final["credits_spent"] == 1 * STEP_COST  # only the one completed step
        assert "credits" in final["output"].lower()

    def test_retry_after_failure_is_a_new_run_not_a_resume(self, client):
        failing_goal = "fail-on-step-2: find the best budget espresso machine"
        failed = create_run(client, failing_goal, "fail-2").json()
        wait_for_terminal(client, failed["id"])

        retry_goal = "find the best budget espresso machine"
        retried = create_run(client, retry_goal, "fail-2-retry").json()

        assert retried["id"] != failed["id"]

        final_retry = wait_for_terminal(client, retried["id"])
        assert final_retry["status"] == "completed"
        assert final_retry["credits_spent"] == 4 * STEP_COST

        # the failed run's own record and credits are untouched by the new run
        final_failed = client.get(f"/runs/{failed['id']}").json()
        assert final_failed["status"] == "failed"
        assert final_failed["credits_spent"] == 1 * STEP_COST

    def test_unexpected_exception_lands_run_in_failed_state_not_stuck_running(
        self, client, monkeypatch
    ):
        # Not the scripted fail-on-step-N convention -- a genuinely unanticipated crash inside
        # the mocked tool call itself. The run must still reach a terminal state, not hang at
        # "running" forever.
        def boom(goal, step_num):
            raise RuntimeError("simulated unexpected tool crash")

        monkeypatch.setattr(main_module, "mock_web_search", boom)

        goal = "find the best budget espresso machine"
        resp = create_run(client, goal, "unexpected-crash-1")
        run_id = resp.json()["id"]

        final = wait_for_terminal(client, run_id)
        assert final["status"] == "failed"
        # step 0 ("Plan created.") doesn't call mock_web_search, so it completes; step 1 is the
        # first real tool call and is where the crash happens.
        assert len(final["steps"]) == 2
        assert final["steps"][0]["status"] == "completed"
        assert final["steps"][1]["status"] == "failed"
        assert final["credits_spent"] == 1 * STEP_COST
        assert final["output"] is not None


class TestCreditPrecision:
    def test_credits_are_exact_integers_across_scenarios(self, client):
        scenarios = [
            ("find the best budget espresso machine", "prec-1", "completed", 4),
            ("fail-on-step-3: find the best budget espresso machine", "prec-2", "failed", 2),
            ("a, b, c, d, e, f", "prec-3", "max_steps_exceeded", MAX_STEPS),
        ]
        for goal, key, expected_status, expected_completed_steps in scenarios:
            run = create_run(client, goal, key).json()
            final = wait_for_terminal(client, run["id"])
            assert final["status"] == expected_status
            assert isinstance(final["credits_spent"], int)
            assert final["credits_spent"] == expected_completed_steps * STEP_COST
            assert final["credits_spent"] % STEP_COST == 0

    def test_idempotent_replay_never_adds_credits(self, client):
        goal = "find the best budget espresso machine"
        first = create_run(client, goal, "prec-idem-1").json()
        wait_for_terminal(client, first["id"])
        before = client.get(f"/runs/{first['id']}").json()["credits_spent"]

        for _ in range(5):
            create_run(client, goal, "prec-idem-1")

        after = client.get(f"/runs/{first['id']}").json()["credits_spent"]
        assert after == before == 4 * STEP_COST
