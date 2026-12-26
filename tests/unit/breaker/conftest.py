import pytest


@pytest.fixture(autouse=True)
def lean_child_pytest(monkeypatch):
    """Installed plugins cost most of a child run; these tests need none."""
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
