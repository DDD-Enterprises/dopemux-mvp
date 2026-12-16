"""Keep integration-generated role profiles out of the operator's home."""

import pytest

from dopemux.profile_manager import ProfileManager


@pytest.fixture(autouse=True)
def _isolated_role_profiles(tmp_path, monkeypatch):
    def profile_manager(*args, **kwargs):
        if not args and kwargs.get("dopemux_home") is None:
            kwargs["dopemux_home"] = tmp_path / ".dopemux"
        return ProfileManager(*args, **kwargs)

    monkeypatch.setattr("dopemux.cli.ProfileManager", profile_manager)


@pytest.fixture(autouse=True)
def _no_background_hook_daemon(monkeypatch):
    monkeypatch.setattr(
        "dopemux.hooks.claude_code_hooks.claude_hooks.start_monitoring",
        lambda *_args, **_kwargs: None,
    )
