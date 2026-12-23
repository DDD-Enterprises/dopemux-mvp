"""``dopemux tmux start --alt-routing`` with every process and network call faked."""

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
import yaml
from click.testing import CliRunner

from dopemux.launchd_services import LaunchdServiceManager
from dopemux.tmux import cli as tmux_cli


class _Launched(Exception):
    """Stop the command as soon as it starts the proxy."""


@pytest.fixture
def launch(tmp_path, monkeypatch):
    saved = tmp_path / ".dopemux" / "litellm" / "A" / "litellm.config.yaml"
    saved.parent.mkdir(parents=True)
    saved.write_text(
        yaml.safe_dump(
            {
                "model_list": [],
                "litellm_settings": {
                    "fallbacks": {"a": ["b"]},
                    "callbacks": [
                        "dopemux.litellm_trace_logger.DopemuxLiteLLMTraceLogger"
                    ],
                },
            }
        )
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DOPEMUX_LITELLM_DB_URL", "postgresql://localhost/test")
    with (
        patch.dict(os.environ),
        patch.object(tmux_cli, "sync_litellm_database", return_value=("ok", True)),
        patch.object(tmux_cli.subprocess, "run", return_value=MagicMock(returncode=0)),
        patch.object(tmux_cli.subprocess, "Popen", side_effect=_Launched) as popen,
        patch("socket.socket"),
        patch("httpx.get", side_effect=httpx.ConnectError("down")),
        patch("time.sleep"),
    ):
        result = CliRunner().invoke(
            tmux_cli.tmux, ["start", "--alt-routing", "--no-attach"]
        )
    assert isinstance(result.exception, _Launched), result.output
    return yaml.safe_load(saved.read_text()), popen.call_args.args[0]


def test_saved_config_is_repaired_before_launch(launch):
    settings = launch[0]["litellm_settings"]
    assert settings["fallbacks"] == [{"a": ["b"]}]
    assert settings["callbacks"] == ["dopemux.litellm_trace_logger.trace_logger"]


def test_proxy_listens_on_this_machine_only(launch):
    command = launch[1]
    assert command[command.index("--host") + 1] == "127.0.0.1"


def test_launch_does_not_leak_a_master_key(monkeypatch, request):
    monkeypatch.setenv("LITELLM_MASTER_KEY", "before")
    request.getfixturevalue("launch")
    assert os.environ["LITELLM_MASTER_KEY"] == "before"


def test_compose_publishes_litellm_on_this_machine_only():
    root = Path(__file__).resolve().parents[2]
    services = yaml.safe_load((root / "compose.yml").read_text())["services"]
    assert services["litellm"]["ports"] == ["127.0.0.1:${LITELLM_PORT:-4000}:4000"]


def test_printed_compose_snippets_publish_on_this_machine_only():
    manager = MagicMock()
    manager.routing_config.load.return_value = {"ports": {"litellm": 4000, "ccr": 4010}}
    snippets = LaunchdServiceManager.generate_docker_compose_snippets(manager)
    assert '- "127.0.0.1:4000:4000"' in snippets["litellm"]
    assert '- "127.0.0.1:4010:4010"' in snippets["ccr"]
