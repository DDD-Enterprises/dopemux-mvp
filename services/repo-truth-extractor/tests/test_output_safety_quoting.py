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
    sanitize_payload_for_failed_sidecar,
    sanitize_payload_for_output,
    sanitize_payload_for_provider,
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


@pytest.mark.parametrize("sanitize", SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize(
    "code",
    [
        "def login(token: str, password: str) -> bool:\n",
        "def login(token: bytes, password: Optional[str] = None):\n",
        "def f(secret: SecretStr, token: str | None = None) -> None: ...\n",
        "class Login:\n    password: str\n    token: Any  # session\n",
        'def f(token: str, name: str = "ann"):\n',
    ],
)
def test_type_annotations_are_unchanged(sanitize, code):
    assert sanitize(code) == code


@pytest.mark.parametrize("sanitize", SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize(
    "text",
    [
        f'password: str = "{SECRET}"',
        f"password: str = {SECRET}",
        f"def f(password: Optional[str] = {SECRET}):",
        f"password: str={SECRET}",
        f"password: {SECRET}",
        f"password: str{SECRET}",
        f"password: str){SECRET}",
        f"password: str#{SECRET}",
        f"password: Optional[{SECRET}]",
        f"password: str|{SECRET}",
    ],
)
def test_values_that_only_resemble_annotations_are_redacted(sanitize, text):
    assert SECRET not in sanitize(text)


@pytest.mark.parametrize("value", ["strong", "Nonesuch", "string"])
def test_value_starting_like_a_type_name_is_redacted(value):
    assert sanitize_text_for_output(f"password: {value}") == "password: [REDACTED]"


PAYLOAD_SANITIZERS = [
    sanitize_payload_for_output,
    sanitize_payload_for_provider,
    sanitize_payload_for_failed_sidecar,
]


@pytest.mark.parametrize("sanitize", PAYLOAD_SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize(
    "path", ["lib/token_counter.py", "secret_store.ts", "docs/password-reset.md"]
)
def test_facts_keyed_by_a_source_path_are_kept(sanitize, path):
    facts = {path: {"symbols": ["estimate_tokens"], "complexity": 3}}
    assert sanitize(facts) == facts
    hidden = sanitize({path: {"password": SECRET, "lines": [f"token={SECRET}"]}})
    assert SECRET not in json.dumps(hidden)


@pytest.mark.parametrize("sanitize", PAYLOAD_SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize(
    "document",
    [
        {"password": {"value": SECRET}},
        {"secret/data/prod": {"value": SECRET}},
        {"/run/secrets/db_password": [SECRET]},
        {"config/passwords.txt": [SECRET]},
        {"lib/token.py": SECRET},
    ],
)
def test_other_sensitive_keys_still_hide_their_value(sanitize, document):
    assert SECRET not in json.dumps(sanitize(document))


def _encoded(text, depth):
    for _ in range(depth):
        text = json.dumps({"content": text})
    return text


@pytest.mark.parametrize("sanitize", SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize("depth", [0, 1, 2, 3])
@pytest.mark.parametrize("newline", ["\n", "\r\n", "\n\t", "\n    "])
@pytest.mark.parametrize("default", ["None", "4096", "DEFAULT_TOKEN"])
def test_unquoted_default_does_not_hide_the_next_field(
    sanitize, depth, newline, default
):
    source = newline.join(
        [
            f"API_TOKEN: str = {default}",
            f'DB_PASSWORD: str = "{SECRET}"',
            f"AUTH_SECRET: str = {default}",
            f'ADMIN_PASSWORD: str = "{SECRET}"',
            "",
        ]
    )
    assert SECRET not in sanitize(_encoded(source, depth))


@pytest.mark.parametrize("sanitize", SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize("quote", ['"', "'", '\\"', '\\\\\\"', '"""'])
@pytest.mark.parametrize(
    "head",
    ["password: str =\n    ", "password: str\n    = ", "password: str =\r\n\r\n\t"],
)
def test_default_on_another_line_is_redacted(sanitize, head, quote):
    fields = [f"{head}{quote}{SECRET}{quote}", f"token: Any =\n{quote}{SECRET}{quote}"]
    assert SECRET not in sanitize("\n".join(fields))


@pytest.mark.parametrize("sanitize", SANITIZERS, ids=lambda f: f.__name__)
@pytest.mark.parametrize(
    "text",
    [
        f'password: str = "a\\n{SECRET}',
        f"password: str)->{SECRET}",
        f"password: str=a\\n{SECRET}",
        f'password: Optional[str]=|x\\nAPI_KEY = \\"{SECRET}\\"',
        f'password: str =\nAPI_KEY = "{SECRET}"',
        f'password: str =\\nAPI_KEY = \\"{SECRET}\\"',
    ],
)
def test_value_glued_to_a_declaration_is_redacted(sanitize, text):
    assert SECRET not in sanitize(text)
