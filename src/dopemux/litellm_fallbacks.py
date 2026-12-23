"""Fallback routes for model names that a LiteLLM alias map does not list.

New Claude models ship more often than the alias lists change. Without a
wildcard entry, LiteLLM rejects an unlisted name with "no healthy deployments".

The trade-off is that a mistyped name is answered by the Sonnet route instead of
failing. Fallback routes carry ``model_info.unlisted_fallback``, and the trace
logger writes an ``unlisted_model_fallback`` event for each request that uses one.
A proxy loads that logger only if its config names it. ``LiteLLMManager`` always
adds it. The configs generated for the other launch paths do not name it, but a
saved or hand-written config that does will load it on any path.
"""

from copy import deepcopy
from typing import Any, Dict, List

CATCH_ALL = "*"

# LiteLLM needs the path of a logger instance; it exits at startup on a class.
TRACE_CALLBACK_PATH = "dopemux.litellm_trace_logger.trace_logger"
_OLD_TRACE_CALLBACK_PATH = "dopemux.litellm_trace_logger.DopemuxLiteLLMTraceLogger"

# Wildcard pattern -> the alias whose existing route it copies. LiteLLM picks the
# most specific match, so the catch-all only sees names no other pattern takes. A
# name that contains two tiers goes to one of them; which one is up to LiteLLM.
_FALLBACK_ALIASES = (
    (CATCH_ALL, "claude-sonnet"),
    ("*claude*opus*", "claude-opus"),
    ("*claude*haiku*", "claude-haiku"),
    ("*claude*fable*", "claude-opus"),
)


def is_wildcard_model(name: str) -> bool:
    """Return True for a pattern entry, which is not itself a usable model name."""
    return "*" in name


def add_unlisted_model_fallbacks(config: Dict[str, Any]) -> Dict[str, Any]:
    """Add wildcard entries to ``config`` in place and return it.

    Each entry copies a route already in ``model_list``, including its
    ``model_info``, so it can never reach a provider the config did not already
    allow. The copied ``model_info`` holds the route's quota and spend limits, but
    only the trace logger enforces them. Without it they have no effect, on the
    original route or on the copy.
    """
    model_list = config["model_list"]
    aliases = config["litellm_settings"]["model_alias_map"]
    routes = {entry["model_name"]: entry for entry in model_list}
    catch_all_route = aliases.get("claude-sonnet")

    for pattern, alias in _FALLBACK_ALIASES:
        route_name = aliases.get(alias)
        if route_name not in routes or pattern in routes:
            continue
        if pattern != CATCH_ALL and route_name == catch_all_route:
            continue  # The catch-all already sends these names to the same route.
        entry = deepcopy(routes[route_name])
        entry["model_name"] = pattern
        entry.setdefault("model_info", {})["unlisted_fallback"] = True
        model_list.append(entry)
    return config


def fallbacks_as_list(fallbacks: Any) -> List[Dict[str, List[str]]]:
    """Return LiteLLM's ``fallbacks`` setting in the only shape it accepts.

    LiteLLM wants one single-key mapping per model, in a list. Given one mapping
    for all models, its proxy exits at startup.
    """
    if isinstance(fallbacks, dict):
        return [{name: targets} for name, targets in fallbacks.items()]
    return list(fallbacks or [])


def repair_saved_config(config: Dict[str, Any]) -> None:
    """Fix settings in a loaded config that make LiteLLM exit at startup.

    Older configs hold ``fallbacks`` as one mapping and name the trace logger's
    class instead of its instance.
    """
    settings = config.get("litellm_settings")
    if not isinstance(settings, dict):
        return
    if isinstance(settings.get("fallbacks"), dict):
        settings["fallbacks"] = fallbacks_as_list(settings["fallbacks"])
    callbacks = settings.get("callbacks")
    if callbacks == _OLD_TRACE_CALLBACK_PATH:
        settings["callbacks"] = TRACE_CALLBACK_PATH
    elif isinstance(callbacks, list) and _OLD_TRACE_CALLBACK_PATH in callbacks:
        renamed = [
            TRACE_CALLBACK_PATH if callback == _OLD_TRACE_CALLBACK_PATH else callback
            for callback in callbacks
        ]
        settings["callbacks"] = [
            callback
            for index, callback in enumerate(renamed)
            if callback != TRACE_CALLBACK_PATH or index == renamed.index(callback)
        ]
