from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _load_runner_module() -> types.ModuleType:
    module_path = _repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"
    spec = importlib.util.spec_from_file_location("run_extraction_v5_operator_safety", module_path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_FIXTURE_GIT_TIMEOUT_SECONDS = 30
_FIXTURE_TRACKED_FILES = {"README.md", "src/a.py"}


def _isolated_git_env(tmp_path: Path) -> dict[str, str]:
    """Return an environment whose git calls see only the fixture repo.

    Every inherited ``GIT_*`` variable is dropped (``GIT_DIR``,
    ``GIT_WORK_TREE``, ``GIT_INDEX_FILE``, ``GIT_CONFIG_PARAMETERS`` and so
    on), so a test run from inside a git hook or a ``git -c`` wrapper cannot
    redirect the fixture. User and system config, templates, hooks, signing
    and the XDG ignore/attributes files are replaced with empty or disabled
    values. Only git-scoped variables change; ``HOME`` and the rest of the
    environment are left alone so the runner's non-git behaviour is the same.
    Needs git >= 2.32 for ``GIT_CONFIG_GLOBAL``/``GIT_CONFIG_SYSTEM``.
    """
    base = tmp_path.resolve()
    templates = base / "git-empty-template"
    hooks = base / "git-empty-hooks"
    templates.mkdir(exist_ok=True)
    hooks.mkdir(exist_ok=True)
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    env.update(
        {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TEMPLATE_DIR": str(templates),
            "GIT_CEILING_DIRECTORIES": str(base),
            "GIT_TERMINAL_PROMPT": "0",
        }
    )
    overrides = {
        "core.hooksPath": str(hooks),
        "core.excludesFile": os.devnull,
        "core.attributesFile": os.devnull,
        "commit.gpgSign": "false",
        "tag.gpgSign": "false",
    }
    env["GIT_CONFIG_COUNT"] = str(len(overrides))
    for index, (key, value) in enumerate(overrides.items()):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def _fixture_git(repo: Path, env: dict[str, str], *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=_FIXTURE_GIT_TIMEOUT_SECONDS,
    )
    detail = f"git {' '.join(args)} failed ({result.returncode}): {result.stderr}"
    assert result.returncode == 0, detail
    return result.stdout


def _make_dry_run_fixture_repo(tmp_path: Path, env: dict[str, str]) -> Path:
    """Build a tiny committed git repo for subprocess dry runs.

    The runner scans ``Path.cwd()``. Running it from the real checkout walks
    the whole repository, which made the dry-run test take ~75s in CI and get
    its xdist worker killed at the 120s thread timeout. Phase A plans one
    partition for ``README.md``, which is enough to exercise the dry-run path.
    Every git call uses ``env`` from ``_isolated_git_env`` and is bounded, and
    the repo's root, git dir and committed files are checked before returning.
    """
    repo = tmp_path.resolve() / "fixture-repo"
    (repo / "src").mkdir(parents=True)
    (repo / "README.md").write_text("# fixture\n", encoding="utf-8")
    (repo / "src" / "a.py").write_text(
        "def alpha() -> int:\n    return 1\n", encoding="utf-8"
    )
    for args in (
        ["init", "-q"],
        ["config", "user.name", "Fixture"],
        ["config", "user.email", "fixture@example.com"],
        ["add", "."],
        ["commit", "-q", "-m", "fixture"],
    ):
        _fixture_git(repo, env, *args)

    toplevel = _fixture_git(repo, env, "rev-parse", "--show-toplevel").strip()
    assert Path(toplevel).resolve() == repo, toplevel
    git_dir = _fixture_git(repo, env, "rev-parse", "--absolute-git-dir").strip()
    assert Path(git_dir).resolve() == repo / ".git", git_dir
    # Read the commit, not the index, so a redirected index cannot hide drift.
    committed = _fixture_git(repo, env, "ls-tree", "-r", "-z", "--name-only", "HEAD")
    assert set(filter(None, committed.split("\0"))) == _FIXTURE_TRACKED_FILES, committed
    status = _fixture_git(
        repo, env, "status", "--porcelain", "-z", "--untracked-files=all"
    )
    assert status == "", status
    return repo


def _assert_no_readonly_artifacts(output_root: Path, run_id: str | None = None) -> None:
    if run_id is not None:
        assert not (output_root / "runs" / run_id).exists()
    assert not (output_root / "latest_run_id.txt").exists()
    for artifact_name in (
        "RUN_MANIFEST.json",
        "RUNNER_IDENTITY.json",
        "RUN_ROUTING_FINGERPRINT.json",
        "PROVIDER_PREFLIGHT.json",
        "DOCTOR_FULL.json",
        "AUTH_DOCTOR.json",
        "COVERAGE_REPORT.json",
    ):
        assert list(output_root.glob(f"**/{artifact_name}")) == []
    assert list(output_root.glob("**/prescan")) == []


def _invoke_runner_main(
    runner: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    args: list[str],
) -> tuple[int, str, str, Path]:
    output_root = tmp_path / "artifact-root"
    stdout = io.StringIO()
    stderr = io.StringIO()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            *args,
            "--output-root",
            str(output_root),
        ],
    )
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        with pytest.raises(SystemExit) as exc_info:
            runner.main()
    code = exc_info.value.code
    return int(code) if isinstance(code, int) else 0, stdout.getvalue(), stderr.getvalue(), output_root


def _run_print_config(
    tmp_path: Path,
    *,
    resume: bool,
    latest_run_id: str | None = None,
    cost_profile: str | None = None,
    model_aliases: list[str] | None = None,
    disabled_providers: list[str] | None = None,
):
    output_root = tmp_path / "artifact-root"
    if latest_run_id is not None:
        (output_root / "runs" / latest_run_id).mkdir(parents=True, exist_ok=True)
        (output_root / "latest_run_id.txt").write_text(
            latest_run_id + "\n",
            encoding="utf-8",
        )

    cmd = [
        sys.executable,
        str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
        "--phase",
        "A",
        "--dry-run",
        "--print-config",
        "--no-write-latest",
        "--output-root",
        str(output_root),
    ]
    if cost_profile is not None:
        cmd.extend(["--cost-profile", cost_profile])
    for model_alias in model_aliases or []:
        cmd.extend(["--model-alias", model_alias])
    for provider in disabled_providers or []:
        cmd.extend(["--disable-provider", provider])
    if resume:
        cmd.append("--resume")

    result = subprocess.run(
        cmd,
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )
    config_payload = json.loads(result.stdout)
    return config_payload, output_root


def _make_cfg(runner: types.ModuleType):
    cfg = runner.RunnerConfig.__new__(runner.RunnerConfig)
    defaults = {
        "dry_run": True,
        "max_files_docs": 35,
        "max_files_code": 20,
        "max_chars": 650000,
        "max_request_bytes": 200000,
        "file_truncate_chars": 70000,
        "home_scan_mode": "safe",
        "resume": False,
        "fail_fast_auth": False,
        "gemini_auth_mode": "auto",
        "gemini_transport": "sdk",
        "openai_transport": "openai_sdk",
        "xai_transport": "openai_sdk",
        "retry_policy": "default",
        "retry_max_attempts": 4,
        "retry_base_seconds": 2.0,
        "retry_max_seconds": 30.0,
        "phase_auth_fail_threshold": 5,
        "partition_workers": 1,
        "debug_phase_inputs": False,
        "fail_fast_missing_inputs": False,
        "executor": "thread",
        "routing_policy": "cost",
        "disable_escalation": False,
        "escalation_max_hops": 2,
        "batch_mode": False,
        "batch_provider": "auto",
        "batch_poll_seconds": 30,
        "batch_wait_timeout_seconds": 1800,
        "batch_max_requests_per_job": 2000,
        "batch_submit_only": False,
        "webhook_url": "",
        "webhook_secret": "",
        "webhook_timeout_seconds": 5,
        "webhook_required": False,
        "webhook_auto_continue": False,
        "live_ok": False,
        "selected_s_steps": None,
        "selected_execution_step": None,
        "d0_max_files": None,
        "d1_max_files": None,
        "provider_denylist": (),
        "compare_mode": None,
        "compare_model": None,
        "compare_provider": None,
        "compare_steps": None,
        "prescan_dir": None,
        "router": None,
        "max_cost_usd": None,
        "ledger": None,
    }
    for key, value in defaults.items():
        object.__setattr__(cfg, key, value)
    return cfg


def test_apply_first_live_preset_applies_conservative_defaults() -> None:
    runner = _load_runner_module()
    args = argparse.Namespace(
        preset_stage="initial",
        routing_policy="balanced_openrouter",
        max_cost_usd=None,
        partition_workers=8,
        batch_mode=True,
        batch_wait_timeout_seconds=86400,
        compare_mode=None,
        output_root=None,
    )
    phases, preview = runner.apply_first_live_preset(args, [])
    assert phases == ["A", "H", "D", "C"]
    assert args.routing_policy == "cost"
    assert args.max_cost_usd == runner.FIRST_LIVE_PRESET_DEFAULT_CAP_USD
    assert args.partition_workers == 1
    assert args.batch_mode is False
    assert args.batch_wait_timeout_seconds == runner.INTERACTIVE_SAFE_BATCH_WAIT_SECONDS
    assert preview["full_recommended_sequence"][4] == "CHECKPOINT_REVIEW"


def test_apply_staged_safe_preset_enables_batch_defaults() -> None:
    runner = _load_runner_module()
    args = argparse.Namespace(
        preset_stage="initial",
        routing_policy="balanced_openrouter",
        max_cost_usd=None,
        partition_workers=8,
        batch_mode=False,
        batch_wait_timeout_seconds=86400,
        compare_mode=None,
        output_root=None,
    )
    phases, preview = runner.apply_staged_safe_preset(args, [])
    assert phases == ["A", "H", "D", "C"]
    assert args.routing_policy == "cost"
    assert args.max_cost_usd == runner.STAGED_SAFE_PRESET_DEFAULT_CAP_USD
    assert args.partition_workers == 1
    assert args.batch_mode is True
    assert args.batch_wait_timeout_seconds == runner.INTERACTIVE_SAFE_BATCH_WAIT_SECONDS
    assert preview["preset"] == runner.STAGED_SAFE_PRESET_NAME


def test_help_output_omits_contract_scope_warning() -> None:
    result = subprocess.run(
        [sys.executable, str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"), "--help"],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0
    assert "model_map.yaml steps outside repo_truth_map JSON scope" not in result.stderr
    assert "shared doctor diagnostic artifacts" in result.stdout
    assert "run-scoped PROVIDER_PREFLIGHT.json" in result.stdout


def test_dry_run_output_omits_unknown_failure_spotlight(tmp_path: Path) -> None:
    git_env = _isolated_git_env(tmp_path)
    fixture_repo = _make_dry_run_fixture_repo(tmp_path, git_env)
    output_root = tmp_path / "dry-run-output"
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--phase",
            "A",
            "--step",
            "A0",
            "--dry-run",
            "--skip-prescan",
            "--ui",
            "plain",
            "--run-id",
            "tp5_dry_run_noise_probe",
            "--output-root",
            str(output_root),
        ],
        cwd=str(fixture_repo),
        env=git_env,
        text=True,
        capture_output=True,
        check=False,
        timeout=90,
    )
    combined_output = f"{result.stdout}\n{result.stderr}"
    assert result.returncode == 0, combined_output
    assert "STEP_FAILURE" not in combined_output
    assert "unknown_failure" not in combined_output
    # The dry run must have planned real work from the fixture repo, so the
    # absence checks above cannot pass on an empty or misdirected run.
    checklists = sorted(
        output_root.glob("runs/tp5_dry_run_noise_probe/*/inputs/DRY_RUN_CHECKLIST.json")
    )
    assert len(checklists) == 1, checklists
    checklist = json.loads(checklists[0].read_text(encoding="utf-8"))
    resolved = checklist["resolved_inputs"]
    assert resolved["partition_count"] >= 1
    assert resolved["sample_paths"]
    fixture_root = fixture_repo.resolve()
    for sample in resolved["sample_paths"]:
        assert Path(sample).resolve().is_relative_to(fixture_root), sample


def test_output_root_layout_redirects_run_and_doctor_paths(tmp_path: Path) -> None:
    runner = _load_runner_module()
    artifact_root = tmp_path / "artifact-root"
    runner.configure_output_layout(tmp_path, str(artifact_root))
    try:
        (artifact_root / "runs" / "operator_probe").mkdir(parents=True, exist_ok=True)
        dirs = runner.get_run_dirs(tmp_path, "operator_probe")
        assert dirs["root"] == artifact_root / "runs" / "operator_probe"
        assert runner.current_doctor_root(tmp_path) == artifact_root / "doctor"
        assert runner.latest_run_id_path(tmp_path) == artifact_root / "latest_run_id.txt"
    finally:
        runner.configure_output_layout(tmp_path, None)


def test_print_config_is_readonly_and_does_not_create_run_artifacts(tmp_path: Path) -> None:
    payload, output_root = _run_print_config(tmp_path, resume=False)

    assert payload["cli"]["print_config"] is True
    assert payload["cost_profile"] == "value-default"
    assert payload["cli"]["latest_run_id_written"] is False
    _assert_no_readonly_artifacts(output_root, payload["run_id"])


def test_print_config_reports_selected_cost_profile(tmp_path: Path) -> None:
    payload, _output_root = _run_print_config(
        tmp_path,
        resume=False,
        cost_profile="quality",
    )

    assert payload["cost_profile"] == "quality"
    assert payload["requested_cost_profile"] == "quality"
    assert payload["resolved_cost_profile"] == "quality"
    assert payload["cli"]["routing_policy"] == "quality"
    assert payload["route_readiness_summary"]["target_policy"] == "quality"


def test_print_config_reports_cost_profile_resolution_and_route_controls(tmp_path: Path) -> None:
    payload, _output_root = _run_print_config(
        tmp_path,
        resume=False,
        cost_profile="rte-cost-grok-fast",
        model_aliases=["BULK_DOCS_MODEL=xai/grok-4-fast"],
        disabled_providers=["gemini"],
    )

    assert payload["requested_cost_profile"] == "rte-cost-grok-fast"
    assert payload["resolved_cost_profile"] == "grok-fast"
    assert payload["cost_profile"] == "grok-fast"
    assert payload["routing_policy"] == "balanced_grok_openrouter"
    assert payload["model_aliases"] == {"BULK_DOCS_MODEL": "xai/grok-4-fast"}
    assert payload["disabled_providers"] == ["gemini"]
    assert payload["route_readiness_summary"]["cost_profile"] == "grok-fast"
    assert payload["route_readiness_summary"]["model_alias_overrides"] == {
        "BULK_DOCS_MODEL": "xai/grok-4-fast"
    }


def test_print_config_resume_reads_latest_without_mutating_pointer(tmp_path: Path) -> None:
    payload, output_root = _run_print_config(
        tmp_path,
        resume=True,
        latest_run_id="existing_readonly_run",
    )

    assert payload["run_id"] == "existing_readonly_run"
    assert payload["cli"]["run_id_source"] == "latest_run_id"
    assert (output_root / "latest_run_id.txt").read_text(encoding="utf-8") == "existing_readonly_run\n"
    assert not (output_root / "runs" / "existing_readonly_run" / "RUN_MANIFEST.json").exists()


def test_status_for_missing_explicit_run_id_is_readonly_json(tmp_path: Path) -> None:
    output_root = tmp_path / "artifact-root"
    run_id = "missing_status_typo"
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--status",
            "--status-json",
            "--run-id",
            run_id,
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)

    assert payload["run_id"] == run_id
    assert payload["summary"]["NOT_STARTED"] == len(payload["phases"])
    _assert_no_readonly_artifacts(output_root, run_id)


def test_bare_status_with_no_existing_run_fails_closed_and_creates_nothing(
    tmp_path: Path,
) -> None:
    """F-59: bare `--status` (no --run-id, no --resume) must not fabricate a
    brand-new empty run and report its emptiness as if it were the
    operator's real run. With zero runs on disk it must fail closed."""
    output_root = tmp_path / "artifact-root"
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--status",
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert "No extraction run found" in result.stderr
    assert not (output_root / "runs").exists()
    assert not (output_root / "latest_run_id.txt").exists()


def test_bare_status_resolves_to_latest_run_not_a_fabricated_one(
    tmp_path: Path,
) -> None:
    """F-59: bare `--status` must resolve to the operator's latest run (per
    latest_run_id.txt) instead of generating a fresh timestamped run id and
    reporting that (empty) run as NOT_STARTED across every phase."""
    output_root = tmp_path / "artifact-root"
    runs_dir = output_root / "runs"
    real_run_id = "real_operator_run_001"
    (runs_dir / real_run_id).mkdir(parents=True)
    (output_root / "latest_run_id.txt").write_text(real_run_id + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--status",
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )

    assert f"run={real_run_id} " in result.stdout
    # Exactly the one real run directory must still exist afterward — no
    # sibling fabricated run, and no telemetry/ materialised as a side
    # effect of merely reporting on it.
    assert [p.name for p in runs_dir.iterdir()] == [real_run_id]
    assert list((runs_dir / real_run_id).iterdir()) == []


def test_bare_tail_run_log_with_no_existing_run_fails_closed_and_creates_nothing(
    tmp_path: Path,
) -> None:
    """Adjacent F-59 fix: --tail-run-log has no --phase requirement, so a
    bare invocation previously fell outside readonly_introspection entirely
    and fabricated a *fully populated* new run skeleton (00_inputs + every
    phase's inputs/raw/norm/qa dirs) just to report that it found no log.
    It must now fail closed like --status."""
    output_root = tmp_path / "artifact-root"
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--tail-run-log",
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0
    assert not (output_root / "runs").exists()


def test_bare_tail_run_log_resolves_to_latest_run(tmp_path: Path) -> None:
    output_root = tmp_path / "artifact-root"
    runs_dir = output_root / "runs"
    real_run_id = "real_operator_run_002"
    run_dir = runs_dir / real_run_id
    run_dir.mkdir(parents=True)
    (run_dir / "RUN.log").write_text(
        "10:00:00 [INFO] STEP_START phase=A step=A0\n", encoding="utf-8"
    )
    (output_root / "latest_run_id.txt").write_text(real_run_id + "\n", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--tail-run-log",
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )

    assert "STEP_START phase=A step=A0" in result.stdout
    assert [p.name for p in runs_dir.iterdir()] == [real_run_id]
    assert sorted(p.name for p in run_dir.iterdir()) == ["RUN.log"]


@pytest.mark.parametrize(
    ("args", "expected_code"),
    [
        (["--phase", "A", "--dry-run", "--print-run-order", "--run-id", "ro_order"], 0),
        (["--phase", "A", "--dry-run", "--print-phase-routing", "--run-id", "ro_routing"], 0),
        (["--phase", "A", "--dry-run", "--print-phase-prompts", "A", "--run-id", "ro_prompts"], 0),
        (["--phase", "A", "--dry-run", "--print-promptpack", "--run-id", "ro_promptpack"], 0),
        (["--phase", "A", "--dry-run", "--coverage-report", "--run-id", "ro_coverage"], 0),
        (["--phase", "A", "--dry-run", "--verify-phase-output", "A", "--run-id", "ro_verify"], 3),
    ],
)
def test_print_and_report_commands_are_readonly(
    tmp_path: Path, args: list[str], expected_code: int
) -> None:
    output_root = tmp_path / "artifact-root"
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            *args,
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == expected_code
    _assert_no_readonly_artifacts(output_root, args[args.index("--run-id") + 1])


def test_doctor_preflight_and_auth_doctor_do_not_run_prescan_or_create_run_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()

    def fail_prescan(*_args, **_kwargs):
        raise AssertionError("readonly command must not run integrated prescan")

    monkeypatch.setattr(runner, "run_integrated_prescan_stage", fail_prescan)
    monkeypatch.setattr(
        runner,
        "run_provider_doctor_probe",
        lambda **kwargs: {
            "provider": kwargs["provider"],
            "model_id": kwargs["model_id"],
            "api_key_env_name": kwargs["api_key_env"],
            "api_key_env_resolved": kwargs["api_key_env"],
            "api_key_present": False,
            "transport": "test",
            "endpoint_effective": "test://readonly",
            "status_code": 200,
            "failure_type": None,
            "provider_error_reason": None,
            "provider_signature": "test",
            "ready": True,
            "readiness_blocker": {"ready": True},
        },
    )
    monkeypatch.setattr(
        runner,
        "call_llm",
        lambda **_kwargs: {
            "ok": True,
            "text": "OK",
            "meta": {"response_received": True, "status_code": 200},
        },
    )

    for args in (
        ["--phase", "A", "--dry-run", "--doctor", "--run-id", "ro_doctor"],
        ["--phase", "A", "--dry-run", "--preflight-providers", "--run-id", "ro_preflight"],
        ["--phase", "A", "--dry-run", "--doctor-auth", "--run-id", "ro_auth"],
    ):
        code, stdout, stderr, output_root = _invoke_runner_main(
            runner, monkeypatch, tmp_path / args[4], args
        )
        assert code == 2
        assert not stdout.strip()
        assert "Missing consent: DPMX_LIVE_OK=1" in stderr
        _assert_no_readonly_artifacts(output_root, args[args.index("--run-id") + 1])


def test_non_resume_launch_generates_fresh_run_id_even_when_latest_exists(tmp_path: Path) -> None:
    runner = _load_runner_module()
    old_run = runner.current_runs_root(tmp_path) / "existing_run"
    old_run.mkdir(parents=True, exist_ok=True)
    runner.persist_latest_run_id(tmp_path, "existing_run")

    args = argparse.Namespace(
        run_id=None,
        resume=False,
        no_write_latest=True,
        dry_run=False,
        write_latest_even_on_dry_run=False,
    )

    run_context = runner.resolve_run_context(
        tmp_path,
        args,
        allow_create_if_missing=False,
    )

    assert run_context.run_id != "existing_run"
    assert run_context.source == "generated"
    assert (runner.current_runs_root(tmp_path) / run_context.run_id).is_dir()


def test_resume_without_explicit_run_id_reuses_latest_run_context(tmp_path: Path) -> None:
    runner = _load_runner_module()
    old_run = runner.current_runs_root(tmp_path) / "resume_me"
    old_run.mkdir(parents=True, exist_ok=True)
    runner.persist_latest_run_id(tmp_path, "resume_me")

    args = argparse.Namespace(
        run_id=None,
        resume=True,
        no_write_latest=True,
        dry_run=False,
        write_latest_even_on_dry_run=False,
    )

    run_context = runner.resolve_run_context(
        tmp_path,
        args,
        allow_create_if_missing=False,
    )

    assert run_context.run_id == "resume_me"
    assert run_context.source == "latest_run_id"


def test_resume_requires_latest_run_directory_to_exist(tmp_path: Path) -> None:
    runner = _load_runner_module()
    runner.persist_latest_run_id(tmp_path, "missing_run")

    args = argparse.Namespace(
        run_id=None,
        resume=True,
        no_write_latest=True,
        dry_run=False,
        write_latest_even_on_dry_run=False,
    )

    with pytest.raises(FileNotFoundError, match="missing run directory"):
        runner.resolve_run_context(
            tmp_path,
            args,
            allow_create_if_missing=False,
        )


def test_build_phase_cost_preview_marks_override_risk() -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    prompts = runner.get_phase_prompts("A")[:2]
    partitions = [
        {"id": "A_P0001", "char_count_estimate": 4000},
        {"id": "A_P0002", "char_count_estimate": 8000},
    ]
    preview = runner.build_phase_cost_preview("A", cfg, prompts, partitions)
    assert preview["phase"] == "A"
    assert preview["estimated_cost_usd"] > 0
    assert preview["confidence"] == "low"
    assert preview["route_override_steps"]
    assert any("top-level policy alone" in warning for warning in preview["warnings"])
    assert preview["preview_authority"] == "heuristic_non_authoritative"
    assert preview["ledger_authority"] == "runtime_provider_usage_when_available"


def test_build_phase_cost_preview_reuses_runtime_like_prompt_projection(
    tmp_path: Path,
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    source_file = tmp_path / "config.yaml"
    source_file.write_text("alpha: 1\nbeta: 2\n", encoding="utf-8")
    prompt_file = tmp_path / "PROMPT_TEST.md"
    prompt_file.write_text("Return one JSON artifact.", encoding="utf-8")
    contract = {
        "scope": {"json_managed": True},
        "expected_artifacts": ["OUT.json"],
        "artifact_order": ["OUT.json"],
        "lane": {
            "primary_routes": [
                {
                    "provider": "xai",
                    "model_id": "grok-4.20-beta-0309-reasoning",
                    "api_key_env": "XAI_API_KEY",
                    "strict_json_schema": False,
                    "strict_passthrough_verified": False,
                }
            ]
        },
        "artifacts": {
            "OUT.json": {
                "canonical_schema_id": "OUT@v1",
                "schema_aliases": ["itemlist@v1"],
                "required_fields": ["id", "path", "line_range"],
                "prompt_required_item_fields": [],
            }
        },
    }
    prompt = runner.PromptSpec(
        step_id="A2",
        prompt_path=prompt_file,
        output_artifacts=("OUT.json",),
        contract=contract,
    )
    partition = {"id": "A_P0001", "paths": [str(source_file)], "char_count_estimate": 16}
    route = runner.resolve_effective_step_route(
        "A",
        prompt.step_id,
        cfg,
        step_contract=prompt.contract,
    )
    usage = runner._preview_partition_usage(
        phase="A",
        step_id=prompt.step_id,
        prompt_text=prompt_file.read_text(encoding="utf-8"),
        output_artifacts=prompt.output_artifacts,
        provider=str(route.get("provider") or ""),
        model_id=str(route.get("model_id") or ""),
        partition=partition,
        cfg=cfg,
        max_files=runner.max_files_for_phase("A", cfg),
    )
    preview = runner.build_phase_cost_preview("A", cfg, [prompt], [partition])
    assert preview["input_estimation_mode"] == "runtime_prompt_projection_v1"
    assert preview["steps"][0]["estimated_input_tokens"] == usage["input_tokens"]
    assert preview["steps"][0]["estimated_output_tokens"] == max(
        64, int(usage["input_tokens"] * 0.02)
    )
    assert preview["max_preview_request_payload_bytes"] >= usage["payload_bytes"]


def test_write_phase_dry_run_checklist_records_blindspots(tmp_path: Path) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    phase_dir = tmp_path / "A_repo_control_plane"
    (phase_dir / "inputs").mkdir(parents=True, exist_ok=True)
    payload = runner.write_phase_dry_run_checklist(
        phase_dir=phase_dir,
        phase="A",
        cfg=cfg,
        prompts=runner.get_phase_prompts("A")[:1],
        inventory=[
            {"path": str(tmp_path / "manual.pdf")},
            {"path": str(tmp_path / "service.java")},
        ],
        partitions=[{"id": "A_P0001"}],
        cost_preview={"estimated_cost_usd": 0.123, "confidence": "low"},
    )
    saved = json.loads(
        (phase_dir / "inputs" / "DRY_RUN_CHECKLIST.json").read_text(encoding="utf-8")
    )
    assert payload["estimated_cost"]["estimated_cost_usd"] == 0.123
    assert saved["input_blindspots"]["unsupported_inputs"][0]["suffix"] == ".pdf"
    assert any(
        row["suffix"] == ".java"
        for row in saved["input_blindspots"]["weak_language_inputs"]
    )


def test_write_retry_cost_report_snapshot_is_deterministic(tmp_path: Path) -> None:
    runner = _load_runner_module()
    runner.write_retry_cost_report_snapshot(
        tmp_path,
        phase="A",
        step_id="A0",
        report={
            "retry_count": 2,
            "estimated_extra_cost_usd": 0.015,
            "abnormal_partitions": [
                {
                    "partition_id": "A_P0002",
                    "estimated_retry_extra_cost_usd": 0.015,
                }
            ],
        },
    )
    runner.write_retry_cost_report_snapshot(
        tmp_path,
        phase="A",
        step_id="A1",
        report={
            "retry_count": 1,
            "estimated_extra_cost_usd": 0.005,
            "abnormal_partitions": [],
        },
    )
    payload = json.loads(
        (tmp_path / "telemetry" / runner.RETRY_COST_REPORT_FILENAME).read_text(
            encoding="utf-8"
        )
    )
    assert list(payload["steps"].keys()) == ["A:A0", "A:A1"]
    assert payload["summary"]["retry_count"] == 3
    assert payload["summary"]["estimated_extra_cost_usd"] == 0.02


def test_prompt_hash_report_for_selected_step_does_not_require_full_phase() -> None:
    runner = _load_runner_module()
    selected = [spec for spec in runner.get_phase_prompts("A") if spec.step_id == "A2"]
    report = runner._prompt_hash_report_for_phase(
        "A",
        selected,
        required_step_ids={"A2"},
    )
    assert report["blocked_promptset"] is False
    assert report["prompt_failures_count"] == 0


def test_run_pre_live_validator_records_artifact(monkeypatch, tmp_path: Path) -> None:
    runner = _load_runner_module()
    called = {}

    def _fake_run(*args, **kwargs):
        called["args"] = list(args[0])
        return subprocess.CompletedProcess(
            args=["python", "validate_pre_live_gate_v25.py"],
            returncode=0,
            stdout="validator ok\n",
            stderr="",
        )

    monkeypatch.setattr(runner.subprocess, "run", _fake_run)
    ok, payload = runner.run_pre_live_validator(
        tmp_path,
        tmp_path,
        target_policy="cost",
        target_phases=["A", "H", "D", "C"],
        allow_online_preflight=True,
    )
    assert ok is True
    assert payload["status"] == "pass"
    assert called["args"][2:] == [
        "--target-policy",
        "cost",
        "--target-phases",
        "A",
        "H",
        "D",
        "C",
        "--allow-online-preflight",
    ]
    saved = json.loads((tmp_path / "PRELIVE_VALIDATOR_RESULT.json").read_text(encoding="utf-8"))
    assert saved["exit_code"] == 0
    assert saved["status"] == "pass"


def test_run_pre_live_validator_passes_isolated_output_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runner = _load_runner_module()
    called = {}
    output_dir = tmp_path / "isolated-prelive-output"

    def _fake_run(*args, **kwargs):
        called["args"] = list(args[0])
        return subprocess.CompletedProcess(
            args=["python", "validate_pre_live_gate_v25.py"],
            returncode=0,
            stdout='{"verdict":"GO"}\n',
            stderr="",
        )

    monkeypatch.setattr(runner.subprocess, "run", _fake_run)

    ok, payload = runner.run_pre_live_validator(
        tmp_path,
        tmp_path,
        target_policy="cost",
        target_phases=["A"],
        allow_online_preflight=True,
        output_dir=output_dir,
    )

    assert ok is True
    assert payload["output_dir"] == str(output_dir)
    assert "--output-dir" in called["args"]
    assert called["args"][called["args"].index("--output-dir") + 1] == str(output_dir)


def test_first_live_preset_validator_uses_isolated_output_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runner = _load_runner_module()
    expected_output_dir = tmp_path / "preset-prelive-output"
    captured = {}

    monkeypatch.setenv("DPMX_LIVE_OK", "1")
    monkeypatch.setattr(
        runner,
        "enforce_pre_live_validator_for_execution",
        lambda **kwargs: {"verdict": "GO"},
    )
    monkeypatch.setattr(
        runner,
        "create_pre_live_validator_output_dir",
        lambda root: expected_output_dir,
    )

    def _fake_run_pre_live_validator(*args, **kwargs):
        captured["output_dir"] = kwargs.get("output_dir")
        raise SystemExit(23)

    monkeypatch.setattr(runner, "run_pre_live_validator", _fake_run_pre_live_validator)
    monkeypatch.setattr(
        runner,
        "write_confidence_ramp_artifacts",
        lambda *args, **kwargs: None,
    )

    code, _stdout, _stderr, _output_root = _invoke_runner_main(
        runner,
        monkeypatch,
        tmp_path,
        [
            "--preset",
            "first-live",
            "--execute",
            "--skip-prescan",
            "--run-id",
            "preset_validator_output_dir_test",
            "--no-write-latest",
        ],
    )

    assert code == 23
    assert captured["output_dir"] == expected_output_dir


def test_run_provider_preflight_records_openrouter_specific_remediation(
    monkeypatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)

    monkeypatch.setattr(
        runner,
        "collect_provider_routes",
        lambda phases, routing_policy, selected_step_ids_by_phase=None, cost_profile=None, **_kw: {
            "openrouter:openai/gpt-5.3-codex:OPENROUTER_API_KEY": {
                "provider": "openrouter",
                "model_id": "openai/gpt-5.3-codex",
                "api_key_env": "OPENROUTER_API_KEY",
            }
        },
    )
    monkeypatch.setattr(
        runner,
        "run_provider_doctor_probe",
        lambda **kwargs: {
            "provider": "openrouter",
            "model_id": "openai/gpt-5.3-codex",
            "api_key_env_name": "OPENROUTER_API_KEY",
            "api_key_env_resolved": "OPENROUTER_API_KEY",
            "failure_type": "auth_rejected",
            "status_code": 401,
            "provider_signature": "provider=openrouter;model=openai/gpt-5.3-codex",
        },
    )
    ok, payload = runner.run_provider_preflight(
        tmp_path,
        "run_openrouter_blocked",
        cfg,
        ["A", "H", "D", "C"],
    )
    assert ok is False
    assert payload["failure_summary"][0]["api_key_env"] == "OPENROUTER_API_KEY"
    assert "A/H/D/C routes still require this OpenRouter model" in str(
        payload["failure_summary"][0]["remediation"]
    )
    run_local = json.loads(
        (
            runner.current_runs_root(tmp_path)
            / "run_openrouter_blocked"
            / "PROVIDER_PREFLIGHT.json"
        ).read_text(encoding="utf-8")
    )
    assert run_local["status"] == "FAIL"
    assert run_local["phase_scope"] == ["A", "H", "D", "C"]
    assert run_local["step_scope"] == {}
    assert run_local["scope_kind"] == "launch"
    assert run_local["scope_complete_for_launch"] is True
    doctor_copy = json.loads(
        (
            runner.current_doctor_root(tmp_path) / "PROVIDER_PREFLIGHT.json"
        ).read_text(encoding="utf-8")
    )
    assert doctor_copy["advisory_only"] is True
    assert doctor_copy["authority_class"] == "diagnostic_only"
    assert doctor_copy["launch_authority"] is False
    assert "runs/run_openrouter_blocked/PROVIDER_PREFLIGHT.json" in doctor_copy["authority_note"]


def test_prepare_phase_provider_preflight_writes_partial_scope_file_without_canonical_run_root(
    monkeypatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    monkeypatch.setattr(
        runner,
        "collect_provider_routes",
        lambda phases, routing_policy, selected_step_ids_by_phase=None, cost_profile=None, **_kw: {
            "openrouter:openai/gpt-5.3-codex:OPENROUTER_API_KEY": {
                "provider": "openrouter",
                "model_id": "openai/gpt-5.3-codex",
                "api_key_env": "OPENROUTER_API_KEY",
            }
        },
    )
    monkeypatch.setattr(
        runner,
        "run_provider_doctor_probe",
        lambda **kwargs: {
            "provider": "openrouter",
            "model_id": "openai/gpt-5.3-codex",
            "api_key_env_name": "OPENROUTER_API_KEY",
            "api_key_env_resolved": "OPENROUTER_API_KEY",
            "failure_type": None,
            "status_code": 200,
            "provider_signature": "provider=openrouter;model=openai/gpt-5.3-codex",
            "ready": True,
            "readiness_blocker": {"ready": True},
        },
    )

    run_root = runner.current_runs_root(tmp_path) / "run_d_partial_scope"
    run_root.mkdir(parents=True, exist_ok=True)

    updated_cfg = runner.prepare_phase_provider_preflight(
        tmp_path,
        "run_d_partial_scope",
        "D",
        cfg,
    )

    assert tuple(updated_cfg.provider_denylist) == ()
    assert (run_root / "PROVIDER_PREFLIGHT.json").exists() is False
    partial = json.loads((run_root / "PROVIDER_PREFLIGHT__D.json").read_text(encoding="utf-8"))
    assert partial["status"] == "PASS"
    assert partial["phase_scope"] == ["D"]
    assert partial["scope_kind"] == "phase"
    assert partial["scope_complete_for_launch"] is False
    doctor_partial = json.loads(
        (
            runner.current_doctor_root(tmp_path) / "PROVIDER_PREFLIGHT__D.json"
        ).read_text(encoding="utf-8")
    )
    assert doctor_partial["advisory_only"] is True
    assert doctor_partial["authority_class"] == "diagnostic_only"


def test_prepare_phase_provider_preflight_skips_redundant_probe_when_launch_scope_exists(
    monkeypatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    run_root = runner.current_runs_root(tmp_path) / "run_d_skip_preflight"
    run_root.mkdir(parents=True, exist_ok=True)
    (run_root / "RUN_MANIFEST.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T08:00:00+00:00",
                "routing_step_tiers": {"A": {}, "H": {}, "D": {}, "C": {}},
            }
        ),
        encoding="utf-8",
    )
    canonical = run_root / "PROVIDER_PREFLIGHT.json"
    canonical.write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T08:01:00+00:00",
                "run_id": "run_d_skip_preflight",
                "status": "PASS",
                "phase_scope": ["A", "H", "D", "C"],
                "step_scope": {},
                "scope_kind": "launch",
                "scope_complete_for_launch": True,
                "routing_policy": "cost",
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        runner,
        "collect_provider_routes",
        lambda phases, routing_policy, selected_step_ids_by_phase=None, cost_profile=None, **_kw: {
            "openrouter:openai/gpt-5.3-codex:OPENROUTER_API_KEY": {
                "provider": "openrouter",
                "model_id": "openai/gpt-5.3-codex",
                "api_key_env": "OPENROUTER_API_KEY",
            }
        },
    )

    def fail_probe(**kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("phase preflight should be skipped when launch scope already covers D")

    monkeypatch.setattr(runner, "run_provider_doctor_probe", fail_probe)

    updated_cfg = runner.prepare_phase_provider_preflight(
        tmp_path,
        "run_d_skip_preflight",
        "D",
        cfg,
    )

    assert tuple(updated_cfg.provider_denylist) == ()
    assert canonical.exists() is True
    assert (run_root / "PROVIDER_PREFLIGHT__D.json").exists() is False


def test_prepare_phase_provider_preflight_reprobes_stale_launch_scope_file(
    monkeypatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    run_root = runner.current_runs_root(tmp_path) / "run_d_stale_preflight"
    run_root.mkdir(parents=True, exist_ok=True)
    (run_root / "RUN_MANIFEST.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T09:00:00+00:00",
                "routing_step_tiers": {"A": {}, "H": {}, "D": {}, "C": {}},
            }
        ),
        encoding="utf-8",
    )
    (run_root / "PROVIDER_PREFLIGHT.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T08:00:00+00:00",
                "run_id": "run_d_stale_preflight",
                "status": "PASS",
                "phase_scope": ["A", "H", "D", "C"],
                "step_scope": {},
                "scope_kind": "launch",
                "scope_complete_for_launch": True,
                "routing_policy": "cost",
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        runner,
        "collect_provider_routes",
        lambda phases, routing_policy, selected_step_ids_by_phase=None, cost_profile=None, **_kw: {
            "openrouter:openai/gpt-5.3-codex:OPENROUTER_API_KEY": {
                "provider": "openrouter",
                "model_id": "openai/gpt-5.3-codex",
                "api_key_env": "OPENROUTER_API_KEY",
            }
        },
    )

    called = {"probe": False}

    def fresh_probe(**kwargs):  # type: ignore[no-untyped-def]
        called["probe"] = True
        return {
            "provider": "openrouter",
            "model_id": "openai/gpt-5.3-codex",
            "api_key_env_name": "OPENROUTER_API_KEY",
            "api_key_env_resolved": "OPENROUTER_API_KEY",
            "failure_type": None,
            "status_code": 200,
            "provider_signature": "provider=openrouter;model=openai/gpt-5.3-codex",
            "ready": True,
            "readiness_blocker": {"ready": True},
        }

    monkeypatch.setattr(runner, "run_provider_doctor_probe", fresh_probe)

    runner.prepare_phase_provider_preflight(
        tmp_path,
        "run_d_stale_preflight",
        "D",
        cfg,
    )

    assert called["probe"] is True
    partial = json.loads((run_root / "PROVIDER_PREFLIGHT__D.json").read_text(encoding="utf-8"))
    assert partial["scope_kind"] == "phase"


def test_phase_requires_provider_preflight_tracks_required_active_routes() -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    assert runner.phase_requires_provider_preflight("A", cfg) is True
    assert runner.phase_requires_provider_preflight("H", cfg) is True
    assert runner.phase_requires_provider_preflight("C", cfg) is True
    assert runner.phase_requires_provider_preflight("D", cfg) is True


def test_ensure_launch_provider_preflight_blocks_when_required_route_probe_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    run_root = runner.current_runs_root(tmp_path) / "launch_probe_block"
    run_root.mkdir(parents=True, exist_ok=True)
    (run_root / "RUN_MANIFEST.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T09:00:00+00:00",
                "routing_step_tiers": {"A": {}, "H": {}, "D": {}, "C": {}},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        runner,
        "run_provider_preflight",
        lambda root, run_id, cfg_arg, phases: (
            False,
            {"failed_providers": ["openrouter"], "phase_scope": list(phases)},
        ),
    )

    with pytest.raises(RuntimeError, match="Provider preflight blocked launch scope"):
        runner.ensure_launch_provider_preflight(
            tmp_path,
            "launch_probe_block",
            ["A", "H", "D", "C"],
            cfg,
        )


def test_ensure_launch_provider_preflight_ignores_shared_doctor_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    run_root = runner.current_runs_root(tmp_path) / "launch_probe_ignores_doctor"
    run_root.mkdir(parents=True, exist_ok=True)
    (run_root / "RUN_MANIFEST.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T09:00:00+00:00",
                "routing_step_tiers": {"A": {}, "H": {}, "D": {}, "C": {}},
            }
        ),
        encoding="utf-8",
    )
    doctor_root = runner.current_doctor_root(tmp_path)
    doctor_root.mkdir(parents=True, exist_ok=True)
    (doctor_root / "PROVIDER_PREFLIGHT.json").write_text(
        json.dumps(
            {
                "status": "PASS",
                "run_id": "other_run",
                "advisory_only": True,
                "authority_class": "diagnostic_only",
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        runner,
        "run_provider_preflight",
        lambda root, run_id, cfg_arg, phases: (
            False,
            {"failed_providers": ["openrouter"], "phase_scope": list(phases)},
        ),
    )

    with pytest.raises(RuntimeError, match="Provider preflight blocked launch scope"):
        runner.ensure_launch_provider_preflight(
            tmp_path,
            "launch_probe_ignores_doctor",
            ["A", "H", "D", "C"],
            cfg,
        )


def test_ensure_launch_provider_preflight_prefers_run_local_over_shared_doctor(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "dry_run", False)

    run_root = runner.current_runs_root(tmp_path) / "launch_probe_prefers_run_local"
    run_root.mkdir(parents=True, exist_ok=True)
    (run_root / "RUN_MANIFEST.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T09:00:00+00:00",
                "routing_step_tiers": {"A": {}, "H": {}, "D": {}, "C": {}},
            }
        ),
        encoding="utf-8",
    )
    (run_root / "PROVIDER_PREFLIGHT.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-04-17T09:01:00+00:00",
                "run_id": "launch_probe_prefers_run_local",
                "status": "PASS",
                "phase_scope": ["A", "H", "D", "C"],
                "step_scope": {},
                "scope_kind": "launch",
                "scope_complete_for_launch": True,
                "routing_policy": "cost",
            }
        ),
        encoding="utf-8",
    )
    doctor_root = runner.current_doctor_root(tmp_path)
    doctor_root.mkdir(parents=True, exist_ok=True)
    (doctor_root / "PROVIDER_PREFLIGHT.json").write_text(
        json.dumps(
            {
                "status": "FAIL",
                "run_id": "stale_shared_doctor",
                "advisory_only": True,
                "authority_class": "diagnostic_only",
            }
        ),
        encoding="utf-8",
    )

    def fail_probe(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("run-local launch preflight should win over shared doctor copy")

    monkeypatch.setattr(runner, "run_provider_preflight", fail_probe)

    updated_cfg = runner.ensure_launch_provider_preflight(
        tmp_path,
        "launch_probe_prefers_run_local",
        ["A", "H", "D", "C"],
        cfg,
    )

    assert updated_cfg == cfg


def test_route_readiness_summary_distinguishes_required_fallback_and_configured(monkeypatch) -> None:
    runner = _load_runner_module()
    monkeypatch.delenv("DPMX_EXPLICIT_STEP_ROUTES", raising=False)
    # Plan B: no cost_profile passed → resolves under the default (value-default),
    # whose cells are all OpenAI. So the required active route is OpenAI; the
    # hardcoded grok fallback routes show as optional_fallback; gemini shows as
    # configured_not_required. (Provider diversity is now profile-driven — see
    # the grok-fast/gemini-value readiness behavior, exercised elsewhere.)
    summary = runner.derive_route_readiness_summary(["A", "H", "D"], "cost")

    cats = summary["api_key_env_categories"]
    assert cats["required_active_route"] == ["OPENAI_API_KEY"]
    assert "XAI_API_KEY" in cats["optional_fallback"]
    assert "OPENAI_API_KEY" in cats["configured_not_required"]
    assert "GEMINI_API_KEY" in cats["configured_not_required"]

    openai_required = [
        row
        for row in summary["routes"]
        if row["provider"] == "openai"
        and row["model_id"] == "gpt-5.3-codex"
    ]
    assert openai_required
    assert openai_required[0]["requirement_level"] == "required_active_route"
    assert openai_required[0]["configured_not_required"] is False


def test_route_readiness_summary_reflects_active_cost_profile() -> None:
    runner = _load_runner_module()
    # Plan B: under grok-fast, BULK_DOCS resolves to xAI → XAI becomes a required
    # active route (not just a fallback). Strict cells stay on OpenAI.
    summary = runner.derive_route_readiness_summary(
        ["A", "H", "D"], "cost", cost_profile="grok-fast"
    )
    cats = summary["api_key_env_categories"]
    assert "XAI_API_KEY" in cats["required_active_route"]
    assert "OPENAI_API_KEY" in cats["required_active_route"]


def test_route_readiness_summary_honors_explicit_step_routes(monkeypatch) -> None:
    runner = _load_runner_module()
    monkeypatch.setenv(
        "DPMX_EXPLICIT_STEP_ROUTES",
        json.dumps(
            {
                "enabled": True,
                "steps": {"H:H3": "openai/gpt-5.4"},
                "phases": {"H": "openai/gpt-5.4"},
            },
            sort_keys=True,
            separators=(",", ":"),
        ),
    )

    summary = runner.derive_route_readiness_summary(["H"], "cost")
    required_routes = {
        f"{row['provider']}/{row['model_id']}"
        for row in summary["routes"]
        if row["requirement_level"] == "required_active_route"
    }

    assert required_routes == {"openai/gpt-5.4"}


def test_print_config_includes_route_readiness_summary() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--preset",
            "first-live",
            "--dry-run",
            "--print-config",
            "--run-id",
            "tp6_print_config_test",
            "--no-write-latest",
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    summary = payload["route_readiness_summary"]

    assert summary["target_policy"] == "cost"
    assert summary["target_phases"] == ["A", "H", "D", "C"]
    # Plan B: first-live uses the default value-default profile (all-OpenAI cells),
    # so OpenAI is the only required active route; grok/gemini are fallback/configured.
    assert summary["api_key_env_categories"]["required_active_route"] == ["OPENAI_API_KEY"]
    assert summary["api_key_env_categories"]["configured_not_required"] == [
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "XAI_API_KEY",
    ]
    assert payload["effective_model_routing"]["A"]["scope"] == "representative_phase_default_not_step_authoritative"


def test_print_config_reports_batch_mode_disabled_by_default() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--phase",
            "A",
            "--dry-run",
            "--print-config",
            "--run-id",
            "tp6_batch_default_probe",
            "--no-write-latest",
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["cli"]["batch_mode"] is False


def test_print_phase_routing_handles_two_tuple_ladder_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)

    monkeypatch.setattr(
        runner,
        "get_phase_prompts",
        lambda phase: [
            runner.PromptSpec(
                step_id="A0",
                prompt_path=Path("/tmp/PROMPT_A0_TEST.md"),
                output_artifacts=("OUT.json",),
            )
        ],
    )
    monkeypatch.setattr(
        runner,
        "resolve_effective_step_route",
        lambda *args, **kwargs: {
            "step_type": "extract",
            "step_tier": "extract",
            "provider": "openrouter",
            "model_id": "openai/gpt-5.3-codex",
            "reason": "test_override",
            "ladder": [
                ("openrouter", "openai/gpt-5.3-codex"),
                ("openrouter", "openai/gpt-5.4", "OPENROUTER_API_KEY"),
            ],
        },
    )

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        exit_code = runner.print_phase_routing(["A"], cfg)

    payload = json.loads(buffer.getvalue())
    assert exit_code == 0
    assert payload["phases"]["A"][0]["ladder"] == [
        {
            "provider": "openrouter",
            "model_id": "openai/gpt-5.3-codex",
            "api_key_env": "",
        },
        {
            "provider": "openrouter",
            "model_id": "openai/gpt-5.4",
            "api_key_env": "OPENROUTER_API_KEY",
        },
    ]


def test_staged_safe_print_config_is_readonly_and_reports_preset(
    tmp_path: Path,
) -> None:
    output_root = tmp_path / "artifact-root"
    run_id = "tp6_staged_safe_artifact_probe"
    result = subprocess.run(
        [
            sys.executable,
            str(_repo_root() / "services" / "repo-truth-extractor" / "run_extraction_v5.py"),
            "--preset",
            "staged-safe",
            "--dry-run",
            "--print-config",
            "--run-id",
            run_id,
            "--no-write-latest",
            "--output-root",
            str(output_root),
        ],
        cwd=str(_repo_root()),
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)

    assert payload["cli"]["preset"] == "staged-safe"
    assert payload["cli"]["batch_mode"] is True
    assert payload["phases"] == ["A", "H", "D", "C"]
    _assert_no_readonly_artifacts(output_root, run_id)


def test_run_phase_s_blocks_on_empty_r_outputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    root = tmp_path / "run"
    dirs = {"root": root}
    for phase in runner.PHASES:
        phase_dir = root / runner.PHASE_DIR_NAMES[phase]
        dirs[phase] = phase_dir
        (phase_dir / "norm").mkdir(parents=True, exist_ok=True)
        (phase_dir / "inputs").mkdir(parents=True, exist_ok=True)
    (dirs["R"] / "norm" / "R0_CONTROL_PLANE_TRUTH_MAP.md").write_text("", encoding="utf-8")
    monkeypatch.setattr(runner, "_run_phase_inner", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="minimum-quality R outputs"):
        runner.run_phase_S(dirs, _make_cfg(runner))


def test_run_phase_s_blocks_on_invalid_r_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    root = tmp_path / "run"
    dirs = {"root": root}
    for phase in runner.PHASES:
        phase_dir = root / runner.PHASE_DIR_NAMES[phase]
        dirs[phase] = phase_dir
        (phase_dir / "norm").mkdir(parents=True, exist_ok=True)
        (phase_dir / "inputs").mkdir(parents=True, exist_ok=True)
    (dirs["R"] / "norm" / "R_ARBITRATION.json").write_text("{not-json", encoding="utf-8")
    monkeypatch.setattr(runner, "_run_phase_inner", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="minimum-quality R outputs"):
        runner.run_phase_S(dirs, _make_cfg(runner))


def test_classify_provider_readiness_blocker_distinguishes_env_auth_and_quota() -> None:
    runner = _load_runner_module()

    missing = runner.classify_provider_readiness_blocker(
        provider="openrouter",
        model_id="openai/gpt-5.4",
        api_key_env="OPENROUTER_API_KEY",
        api_key_present=False,
        status_code=None,
        failure_type="auth_missing",
        provider_error_reason=None,
    )
    auth = runner.classify_provider_readiness_blocker(
        provider="openrouter",
        model_id="openai/gpt-5.4",
        api_key_env="OPENROUTER_API_KEY",
        api_key_present=True,
        status_code=401,
        failure_type="auth_rejected",
        provider_error_reason="user not found",
    )
    quota = runner.classify_provider_readiness_blocker(
        provider="openai",
        model_id="gpt-5.4",
        api_key_env="OPENAI_API_KEY",
        api_key_present=True,
        status_code=429,
        failure_type="quota_or_billing",
        provider_error_reason="insufficient_quota",
    )

    assert missing["blocker_code"] == "API_KEY_MISSING"
    assert missing["rerun_worthiness"] == "rerun_after_env_fix"
    assert auth["blocker_code"] == "PROVIDER_AUTH_REJECTED"
    assert auth["remediation_class"] == "fix_provider_credentials_or_permissions"
    assert quota["blocker_code"] == "QUOTA_OR_BILLING_BLOCK"
    assert quota["rerun_worthiness"] == "rerun_after_billing_fix"


def test_run_provider_preflight_emits_machine_readable_readiness_blockers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)

    monkeypatch.setattr(
        runner,
        "collect_provider_routes",
        lambda phases, routing_policy, selected_step_ids_by_phase=None, cost_profile=None, **_kw: {
            "openrouter:openai/gpt-5.4:OPENROUTER_API_KEY": {
                "provider": "openrouter",
                "model_id": "openai/gpt-5.4",
                "api_key_env": "OPENROUTER_API_KEY",
            },
            "openai:gpt-5.4:OPENAI_API_KEY": {
                "provider": "openai",
                "model_id": "gpt-5.4",
                "api_key_env": "OPENAI_API_KEY",
            },
        },
    )

    def _fake_probe(provider, model_id, api_key_env, cfg):  # type: ignore[no-untyped-def]
        if provider == "openrouter":
            return {
                "provider": provider,
                "model_id": model_id,
                "api_key_env_name": api_key_env,
                "api_key_env_resolved": api_key_env,
                "status_code": 401,
                "failure_type": "auth_rejected",
                "provider_signature": f"{provider}:{model_id}",
                "ready": False,
                "readiness_blocker": {
                    "ready": False,
                    "blocker_code": "PROVIDER_AUTH_REJECTED",
                    "blocker_class": "auth",
                    "remediation_class": "fix_provider_credentials_or_permissions",
                    "rerun_worthiness": "rerun_after_auth_fix",
                    "human_summary": "blocked",
                },
            }
        return {
            "provider": provider,
            "model_id": model_id,
            "api_key_env_name": api_key_env,
            "api_key_env_resolved": api_key_env,
            "status_code": 429,
            "failure_type": "quota_or_billing",
            "provider_signature": f"{provider}:{model_id}",
            "ready": False,
            "readiness_blocker": {
                "ready": False,
                "blocker_code": "QUOTA_OR_BILLING_BLOCK",
                "blocker_class": "quota_billing",
                "remediation_class": "restore_quota_or_billing",
                "rerun_worthiness": "rerun_after_billing_fix",
                "human_summary": "blocked",
            },
        }

    monkeypatch.setattr(runner, "run_provider_doctor_probe", _fake_probe)

    ok, payload = runner.run_provider_preflight(tmp_path, "ops_readiness_probe", cfg, ["A"])

    assert ok is False
    assert payload["status"] == "FAIL"
    assert payload["failed_blocker_codes"] == ["PROVIDER_AUTH_REJECTED", "QUOTA_OR_BILLING_BLOCK"]
    assert payload["rerun_worthiness"] == "worth_rerunning_after_fixes"
    assert payload["failure_summary"][0]["readiness_blocker"]["blocker_code"] in {
        "PROVIDER_AUTH_REJECTED",
        "QUOTA_OR_BILLING_BLOCK",
    }


def test_provider_preflight_output_omits_raw_api_key_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner = _load_runner_module()
    cfg = _make_cfg(runner)
    object.__setattr__(cfg, "batch_mode", True)
    object.__setattr__(cfg, "batch_provider", "openai")

    monkeypatch.setattr(
        runner,
        "collect_provider_routes",
        lambda phases, routing_policy, selected_step_ids_by_phase=None, cost_profile=None, **_kw: {
            "openai:gpt-5.4:OPENAI_API_KEY": {
                "provider": "openai",
                "model_id": "gpt-5.4",
                "api_key_env": "OPENAI_API_KEY",
            },
        },
    )
    monkeypatch.setattr(
        runner,
        "run_provider_doctor_probe",
        lambda **kwargs: {
            "provider": kwargs["provider"],
            "model_id": kwargs["model_id"],
            "api_key_env_name": kwargs["api_key_env"],
            "api_key_env_resolved": kwargs["api_key_env"],
            "api_key_present": True,
            "status_code": 200,
            "failure_type": None,
            "provider_error_reason": None,
            "provider_signature": f"{kwargs['provider']}:{kwargs['model_id']}",
            "ready": True,
            "readiness_blocker": {"ready": True},
        },
    )
    monkeypatch.setattr(
        runner,
        "resolve_api_key",
        lambda provider, api_key_env: ("sk-test-raw-secret-value", api_key_env),
    )

    ok, payload = runner.run_provider_preflight(
        tmp_path,
        "safe_preflight_output",
        cfg,
        ["A"],
        persist_run_root=False,
    )
    output_text = runner.sanitized_json_text(
        payload, indent=2, sort_keys=False, ensure_ascii=True
    )

    assert ok is True
    assert "OPENAI_API_KEY" in output_text
    assert "api_key_present" in output_text
    assert "sk-test-raw-secret-value" not in output_text
