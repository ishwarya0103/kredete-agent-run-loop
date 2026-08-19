import pytest
from fastapi.testclient import TestClient

import backend.main as main_module


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    """Each test gets an empty run store and instant step execution, regardless of what
    other tests did or the real 1s-per-step delay used outside of tests."""
    main_module.RUNS.clear()
    main_module.IDEMPOTENCY_KEYS.clear()
    monkeypatch.setattr(main_module, "STEP_DELAY_SECONDS", 0)
    yield
    main_module.RUNS.clear()
    main_module.IDEMPOTENCY_KEYS.clear()


@pytest.fixture
def client():
    return TestClient(main_module.app)
