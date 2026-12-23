"""Claude model names that no alias lists must still reach a configured route."""

import copy
import re
from pathlib import Path

import pytest
import yaml

from dopemux import litellm_proxy
from dopemux.litellm_fallbacks import (
    add_unlisted_model_fallbacks,
    fallbacks_as_list,
    repair_saved_config,
)
from dopemux.litellm_manager import LiteLLMManager
from dopemux.routing_config import RoutingConfig

ROOT = Path(__file__).resolve().parents[2]
UNLISTED_OPUS = "claude-opus-9-9"
UNLISTED_HAIKU = "claude-haiku-9-9"
UNLISTED_SONNET = "claude-sonnet-9-9"


def _single():
    provider = litellm_proxy.GROK_PROVIDER
    return litellm_proxy.generate_single_target_config(
        provider["name"], provider["model"], provider["api_key_env"]
    )


def _multi():
    return litellm_proxy.generate_multi_target_config(litellm_proxy.ALTP_TARGETS)


def _default():
    return yaml.safe_load(litellm_proxy.DEFAULT_LITELLM_CONFIG)


def _api_mode(tmp_path, *, strict_free):
    data = yaml.safe_load((ROOT / "templates" / "routing.yaml").read_text())
    data["freeflow"]["enabled"] = strict_free
    path = tmp_path / "routing.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    config = RoutingConfig(path)
    config.load()
    return config.generate_litellm_config("sk-test")


def _resolve(config, name):
    """Resolve a model the way the proxy does: alias map first, then the router."""
    router_module = pytest.importorskip("litellm")
    models = copy.deepcopy(config["model_list"])
    for entry in models:
        entry["litellm_params"]["api_key"] = "test"
    target = config["litellm_settings"]["model_alias_map"].get(name, name)
    router = router_module.Router(model_list=models, num_retries=0)
    return router.get_available_deployment(
        model=target, messages=[{"role": "user", "content": "x"}]
    )


def _entry(config, name):
    return next(e for e in config["model_list"] if e["model_name"] == name)


def _pinned_command_models():
    pins = set()
    for path in (ROOT / ".claude" / "commands").rglob("*.md"):
        match = re.search(
            r'^model:\s*"?([^"\s]+)"?\s*$', path.read_text(), re.MULTILINE
        )
        if match:
            pins.add(match.group(1))
    return sorted(pins)


def test_command_pins_are_listed_aliases():
    pins = [pin for pin in _pinned_command_models() if pin.startswith("claude-")]
    assert pins
    assert set(pins) <= set(litellm_proxy.CLAUDE_MODEL_ALIASES)


@pytest.mark.parametrize(
    "name", [UNLISTED_OPUS, UNLISTED_HAIKU, UNLISTED_SONNET, "claude-fable-9", "other"]
)
def test_single_target_routes_unlisted_models(name):
    config = _single()
    assert name not in config["litellm_settings"]["model_alias_map"]
    assert (
        _resolve(config, name)["litellm_params"]["model"]
        == litellm_proxy.GROK_PROVIDER["model"]
    )


@pytest.mark.parametrize(
    ("name", "target"),
    [
        (UNLISTED_OPUS, "altp-opus"),
        (f"anthropic/{UNLISTED_OPUS}", "altp-opus"),
        ("claude-9-opus", "altp-opus"),
        (UNLISTED_HAIKU, "altp-haiku"),
        (UNLISTED_SONNET, "altp-sonnet"),
        ("claude-fable-9", "altp-opus"),
        ("anthropic/claude-fable-9", "altp-opus"),
        ("other", "altp-sonnet"),
    ],
)
def test_multi_target_keeps_unlisted_models_in_their_tier(name, target):
    config = _multi()
    expected = _entry(config, target)["litellm_params"]["model"]
    assert _resolve(config, name)["litellm_params"]["model"] == expected


def test_every_generated_config_marks_its_wildcards():
    """Needs no LiteLLM, so it still runs where the routing tests skip."""
    for config in (_single(), _multi(), _default()):
        wildcards = [e for e in config["model_list"] if "*" in e["model_name"]]
        assert "*" in {e["model_name"] for e in wildcards}
        assert all(e["model_info"]["unlisted_fallback"] is True for e in wildcards)


def test_name_matching_two_tiers_uses_one_of_them():
    config = _multi()
    tiers = {
        _entry(config, name)["litellm_params"]["model"]
        for name in ("altp-opus", "altp-haiku")
    }
    resolved = _resolve(config, "claude-opus-haiku-9")
    assert resolved["litellm_params"]["model"] in tiers


def test_listed_models_keep_their_direct_route():
    config = _multi()
    assert _resolve(config, "claude-opus-5-6")["model_name"] == "altp-opus"
    assert _resolve(config, "claude-sonnet-5-6")["model_name"] == "altp-sonnet"
    assert _resolve(config, "claude-haiku-5-5")["model_name"] == "altp-haiku"


def test_default_config_routes_unlisted_models():
    config = _default()
    expected = _entry(config, "xai-grok-code-fast")["litellm_params"]["model"]
    for name in (UNLISTED_OPUS, UNLISTED_HAIKU, UNLISTED_SONNET, "other"):
        assert _resolve(config, name)["litellm_params"]["model"] == expected


@pytest.mark.parametrize("strict_free", [True, False])
def test_api_mode_fallbacks_only_copy_existing_routes(tmp_path, strict_free):
    config = _api_mode(tmp_path, strict_free=strict_free)
    aliases = config["litellm_settings"]["model_alias_map"]
    wildcards = [e for e in config["model_list"] if "*" in e["model_name"]]
    assert "*" in {e["model_name"] for e in wildcards}
    routes = [e for e in config["model_list"] if "*" not in e["model_name"]]
    for entry in wildcards:
        # Limits and spend caps live in model_info, so they must come along.
        info = dict(entry["model_info"])
        assert info.pop("unlisted_fallback") is True
        assert (entry["litellm_params"], info) in [
            (route["litellm_params"], route.get("model_info", {})) for route in routes
        ]
    assert not any("unlisted_fallback" in r.get("model_info", {}) for r in routes)
    for name, alias in (
        (UNLISTED_OPUS, "claude-opus"),
        ("claude-fable-9", "claude-opus"),
        (UNLISTED_HAIKU, "claude-haiku"),
        (UNLISTED_SONNET, "claude-sonnet"),
    ):
        expected = _entry(config, aliases[alias])["litellm_params"]["model"]
        assert _resolve(config, name)["litellm_params"]["model"] == expected


@pytest.mark.parametrize("source", ["default", "strict-free", "api"])
def test_generated_fallbacks_are_accepted_by_litellm(tmp_path, source):
    """LiteLLM exits at startup when ``fallbacks`` is a mapping instead of a list."""
    if source == "default":
        config = _default()
    else:
        config = _api_mode(tmp_path, strict_free=source == "strict-free")
    fallbacks = config["litellm_settings"]["fallbacks"]
    assert isinstance(fallbacks, list)
    # Free-only mode drops every fallback whose route it does not allow.
    assert fallbacks or source == "strict-free"
    models = copy.deepcopy(config["model_list"])
    for entry in models:
        entry["litellm_params"]["api_key"] = "test"
    router = pytest.importorskip("litellm").Router(
        model_list=models, fallbacks=fallbacks, num_retries=0
    )
    assert (router.fallbacks or []) == fallbacks


def test_fallback_order_is_kept():
    mapping = {"a": ["b", "c"], "d": ["a"]}
    assert fallbacks_as_list(mapping) == [{"a": ["b", "c"]}, {"d": ["a"]}]
    assert fallbacks_as_list([{"a": ["b"]}]) == [{"a": ["b"]}]
    assert fallbacks_as_list(None) == []


def test_repair_saved_config_only_changes_the_mapping_form():
    saved = {"litellm_settings": {"fallbacks": {"a": ["b"]}, "timeout": 5}}
    repair_saved_config(saved)
    assert saved == {"litellm_settings": {"fallbacks": [{"a": ["b"]}], "timeout": 5}}
    for untouched in ({}, {"litellm_settings": None}, {"litellm_settings": {}}, saved):
        expected = copy.deepcopy(untouched)
        repair_saved_config(untouched)
        assert untouched == expected


@pytest.mark.parametrize(
    ("saved", "expected"),
    [
        (
            ["dopemux.litellm_trace_logger.DopemuxLiteLLMTraceLogger", "a.b"],
            ["dopemux.litellm_trace_logger.trace_logger", "a.b"],
        ),
        (
            "dopemux.litellm_trace_logger.DopemuxLiteLLMTraceLogger",
            "dopemux.litellm_trace_logger.trace_logger",
        ),
        (["a.b"], ["a.b"]),
        (
            [
                "dopemux.litellm_trace_logger.DopemuxLiteLLMTraceLogger",
                "dopemux.litellm_trace_logger.trace_logger",
            ],
            ["dopemux.litellm_trace_logger.trace_logger"],
        ),
    ],
)
def test_repair_saved_config_replaces_the_old_logger_path(saved, expected):
    config = {"litellm_settings": {"callbacks": saved}}
    repair_saved_config(config)
    assert config["litellm_settings"]["callbacks"] == expected


def test_strict_free_mode_keeps_allowed_fallbacks_as_a_list(tmp_path):
    data = yaml.safe_load((ROOT / "templates" / "routing.yaml").read_text())
    allowed = ["ollama-qwen3-coder", "gemini-2.5-flash-lite"]
    data["fallbacks"] = {allowed[1]: [allowed[0], "gpt-5.4-mini"]}
    path = tmp_path / "routing.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    config = RoutingConfig(path)
    config.load()
    settings = config.generate_litellm_config("sk-test")["litellm_settings"]
    assert settings["fallbacks"] == [{allowed[1]: [allowed[0]]}]


@pytest.mark.parametrize("manager", ["proxy", "instances"])
def test_managers_repair_saved_config(tmp_path, monkeypatch, manager):
    saved = {"model_list": [], "litellm_settings": {"fallbacks": {"a": ["b"]}}}
    if manager == "proxy":
        source = tmp_path / "custom.yaml"
        source.write_text(yaml.safe_dump(saved))
        monkeypatch.setenv("DOPEMUX_LITELLM_CONFIG", str(source))
        proxy = litellm_proxy.LiteLLMProxyManager(tmp_path, "A", 3000)
        proxy.instance_dir.mkdir(parents=True, exist_ok=True)
        path = proxy._prepare_config("k")
        assert yaml.safe_load(source.read_text()) == saved
    else:
        path = LiteLLMManager(tmp_path)._prepare_config(
            tmp_path, saved, "k", False, None
        )
    settings = yaml.safe_load(Path(path).read_text())["litellm_settings"]
    assert settings["fallbacks"] == [{"a": ["b"]}]


def test_no_fallback_without_a_usable_claude_route():
    config = {
        "model_list": [{"model_name": "a", "litellm_params": {"model": "x/a"}}],
        "litellm_settings": {"model_alias_map": {"claude-sonnet": "missing"}},
    }
    assert add_unlisted_model_fallbacks(copy.deepcopy(config)) == config


def test_adding_fallbacks_twice_changes_nothing():
    config = _multi()
    assert add_unlisted_model_fallbacks(copy.deepcopy(config)) == config


def test_cli_model_choice_ignores_wildcards(tmp_path):
    from dopemux.cli import _load_litellm_models

    path = tmp_path / "litellm.config.yaml"
    path.write_text(yaml.safe_dump(_multi()))
    assert _load_litellm_models(path) == ["altp-opus", "altp-sonnet", "altp-haiku"]
