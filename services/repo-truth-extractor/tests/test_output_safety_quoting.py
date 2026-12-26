"""Secrets stay redacted however they are quoted, escaped or nested."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from output_safety import (  # noqa: E402
    sanitize_failed_sidecar_text,
    sanitize_text_for_output,
    sanitize_text_for_provider_payload,
)

SECRET = "fake-hunter2-db"
SANITIZERS = [
    sanitize_text_for_output,
    sanitize_text_for_provider_payload,
    sanitize_failed_sidecar_text,
]
LEAKS = {
    "json_string_holding_an_assignment": json.dumps({"x": f'password = "{SECRET}"'}),
    "json_string_holding_single_quotes": json.dumps({"x": f"password = '{SECRET}'"}),
    "json_string_holding_no_quotes": json.dumps({"excerpt": f"password={SECRET}"}),
    "json_inside_json": json.dumps({"body": json.dumps({"password": SECRET})}),
    "json_three_deep": json.dumps(json.dumps({"b": json.dumps({"password": SECRET})})),
    "curl_body": f'curl -d "{{\\"password\\": \\"{SECRET}\\"}}" https://x.test',
    "auth_header_parameter": f'Authorization: Token token="{SECRET}", realm="api"',
    "auth_header_in_curl": f"curl -H 'Authorization: Token token=\"{SECRET}\"' x",
    "auth_header_in_json": json.dumps({"h": f'Authorization: Token token="{SECRET}"'}),
    "auth_value_with_escapes": json.dumps({"Authorization": f'Token t="{SECRET}"'}),
    "value_with_spaces": f'password = "correct horse {SECRET}"',
    "value_with_escaped_quote": f'password = "a\\"{SECRET}"',
    "bytes_literal": f'password = b"{SECRET}"',
    "triple_quotes": f'password = """{SECRET}"""',
    "annotated_default": f'password: str = "{SECRET}"',
    "comparison": f'if password == "{SECRET}":',
    "hash_rocket": f'"password" => "{SECRET}"',
    "line_after_a_colon": f'try:\n    password = "{SECRET}"\n',
    "same_line_after_a_colon": f'else: password = "{SECRET}"',
    "yaml_block": f"db:\n  password: {SECRET}\n",
    "after_an_annotated_argument": f'def f(a: str = "b", password: str = "{SECRET}")',
    "later_url_parameter": f"https://x.test/?key=abc&password={SECRET}",
    "after_a_masked_value": f'"api_key": "[REDACTED]", "password": "{SECRET}"',
    "command_line_flag": f"run --password={SECRET} --key={SECRET}",
    "unterminated_quote": f'password = "{SECRET}',
}


@pytest.mark.parametrize("sanitize", SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize("text", LEAKS.values(), ids=LEAKS.keys())
def test_secret_is_redacted(sanitize, text):
    assert SECRET not in sanitize(text)


@pytest.mark.parametrize(
    "document",
    [
        {"x": 'password = "p4ss"', "line": 4},
        {"body": json.dumps({"password": "p4ss", "user": "ann"})},
        {"Authorization": 'Token t="p4ss"', "ok": True},
        {"x": "password=p4ss", "y": [1, 2]},
    ],
)
def test_json_stays_valid(document):
    result = json.loads(sanitize_text_for_output(json.dumps(document)))
    assert result.keys() == document.keys()
    assert "p4ss" not in json.dumps(result)


@pytest.mark.parametrize(
    "text",
    [
        '{"input_tokens": 12, "user": "ann", "api_key_env": "OPENAI_API_KEY"}',
        "author: Ann\nstatus = 'ready'\nurl: https://x.test/a?b=c",
        'password = ""',
        '{"id": "SECRETS_RISK_LOCATIONS:7b19ad3c"}',
        "for key in keys:",
        "The password field is required.",
    ],
)
def test_ordinary_text_is_unchanged(text):
    assert sanitize_text_for_output(text) == text


def test_redacting_twice_changes_nothing_more():
    for text in LEAKS.values():
        once = sanitize_text_for_provider_payload(text)
        assert sanitize_text_for_provider_payload(once) == once


@pytest.mark.parametrize(
    "text",
    [
        "a" * 20_000,
        "password=" + "\\" * 20_000,
        'password = "x, ' * 3_000,
        "password: " + "a " * 10_000,
        "Authorization: " + 'a="' * 7_000,
    ],
    ids=["long_name", "backslashes", "open_quotes", "annotation", "header"],
)
def test_hostile_input_stays_fast(text):
    started = time.perf_counter()
    sanitize_text_for_provider_payload(text)
    assert time.perf_counter() - started < 2


def test_masked_url_parameter_keeps_its_form():
    url = "https://x.test/chat?key=abc123"
    assert sanitize_text_for_output(url) == "https://x.test/chat?key=REDACTED"
