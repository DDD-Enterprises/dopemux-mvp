"""Temporary HOME and store, and a fake ``claude`` first on PATH. All text is made up."""

import json
import os
import sys

import pytest

FAKE = """#!{python}
import json, os, sys
prompt = sys.stdin.read()
log = os.environ["FAKE_LOG"]
with open(log, "a") as out:
    out.write(json.dumps({{"args": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(),
                          "child": os.environ.get("DOPEMUX_STANDIN_CHILD")}}) + "\\n")
if os.environ.get("FAKE_FAIL"):
    sys.exit("boom")
if "--setting-sources" in sys.argv and os.environ.get("FAKE_OLD"):
    sys.exit("error: unknown option '--setting-sources'")
if "AB" in sys.argv[sys.argv.index("--json-schema") + 1]:
    answer = {{k: os.environ.get("FAKE_GRADE", "same") for k in ("AB", "AC", "BA", "BC", "CA", "CB")}}
    replies = json.loads(prompt.split("<data>")[1].split("</data>")[0])["replies"]
    off = os.environ.get("FAKE_OFF")
    answer.update({{"answers_" + k: not (off and off in replies.get(k, "")) for k in "ABC"}})
else:
    answer = json.loads(os.environ.get("FAKE_GUESS") or
        '{{"choice": null, "reply": "use tabs", "sure": 91, "why": "habit", "used": [], "owner_only": false}}')
print(json.dumps({{"is_error": False, "structured_output": answer, "total_cost_usd": 0.25}}))
"""


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DOPEMUX_STANDIN_HOME", str(tmp_path / "store"))
    for name in (
        "DOPEMUX_STANDIN_CHILD",
        "DOPEMUX_STANDIN_DAILY",
        "FAKE_FAIL",
        "FAKE_OLD",
        "FAKE_GRADE",
        "FAKE_GUESS",
        "FAKE_OFF",
    ):
        monkeypatch.delenv(name, raising=False)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "claude"
    fake.write_text(FAKE.format(python=sys.executable))
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "calls.jsonl"))
    (tmp_path / "home" / ".claude").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def calls(home):
    def read():
        path = home / "calls.jsonl"
        return (
            [json.loads(x) for x in path.read_text().splitlines()]
            if path.exists()
            else []
        )

    return read
