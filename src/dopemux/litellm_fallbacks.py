"""Fallback routes for model names that a LiteLLM alias map does not list.

New Claude models ship more often than the alias lists change. Without a
wildcard entry, LiteLLM rejects an unlisted name with "no healthy deployments".
"""

from copy import deepcopy
from typing import Any, Dict, List

CATCH_ALL = "*"

# Wildcard pattern -> the alias whose existing route it copies. LiteLLM picks the
# most specific match, so the catch-all only sees names no other pattern takes.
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

    Each entry is a full copy of a route already in ``model_list``, including its
    ``model_info``. A fallback therefore keeps that route's quota and spend limits
    and can never reach a provider the config did not already allow.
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
