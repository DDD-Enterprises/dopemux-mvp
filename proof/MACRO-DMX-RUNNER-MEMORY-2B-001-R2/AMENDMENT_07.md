# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 07: W05–W08 after the merge from main

**Status: RECORDED ON THE TEAM LEAD'S READING of "cnt" (below). Not an approval by name. Nothing has been dispatched under it.**

**Operator words that asked for the design phase (verbatim, 2026-12-07):** "ok let's run the design phase. stop and request opus or sonnet when done with fable"

**In answer to (verbatim, the Fable 5.2 hand-back):** "1. **Amendment 07:** approve it by name ("Approve Amendment 07"), or tell me what to change. 2. **W06 rule T07:** remove the Copilot branch of the quarantine check and its test, or leave both. I recommend removal [...] 3. **Generate gate:** should it also require `auth_hash_file` `ok`? I recommend yes, as a rule for W11 [...]"

**Operator words (verbatim, 2026-12-07, after switching to Sonnet 5.5):** "cnt"

**How the words were read (team lead's reading, open to correction):** the reply did not say "Approve Amendment 07". The team lead read "cnt" as "go with your recommendations", the same reading Amendment 06 recorded for a loose reply, and applied it to rulings 1 to 7 and to W06 rule T07 (removal), and to nothing else. It was **not** applied to the generate gate (see "Not decided here"): that changes a gate the operator accepted in 2A and was said to need its own word. If the operator meant otherwise, say so. This amendment, the how-to note and any dispatch under it are separate commits and revertible. Nothing under it runs before J02.

**Recorded by:** the team lead (Control Tower supervisor session). Drafted in the design phase on Fable 5.2; recorded on Sonnet 5.5. All line numbers below were read at branch head `76a72d263883639acec0084f87e451758409d5a7` on 2026-12-07.

## Why this amendment exists

The packets for W05, W05B, W06, W07 and W08 were issued against base `264c97b23ec1b3e007e62079d4f6d2632ad71775`. Since then the branch took the merge from main (`cb7bbd19a`, which brings `6a1db8688` "fix(mcp): restore authenticated Codex memory connections") and three commits after it. Reading the four packets against the current branch gave three findings.

## Finding 1 — W06 cannot pass its own validation

W06 removes `render_copilot_proxy_config`, `validate_copilot_proxy_config_parity`, the generate output key `copilot/mcp-proxy-config.copilot.yaml` and the file `mcp-proxy-config.copilot.yaml`. These places still use them and are not covered by the packet:

| Place (line now) | At the packet base | In W06's write surface | Named in the packet |
|---|---|---|---|
| `tests/unit/test_mcp_fleet_catalog.py:114`, `:128`, `:423-426` | yes (`:114`, `:128`, `:430-433`) | no | no, but the file is in W06's own validation command |
| `tests/unit/test_mcp_launcher_render.py:185-189` | no (came with the merge) | no | no |
| `tests/unit/test_mcp_fleet_catalog_profile_quarantine.py:95-110` | yes | no | no |
| `src/dopemux/mcp/fleet_catalog.py:965-975` (Copilot branch of the quarantine check) | yes (`:941`) | yes | no (outside the plan's ranges) |
| `tests/unit/test_mcp_commands_catalog.py:511` | yes (`:511`) | yes | no (T04 names `:527` only) |
| `src/dopemux/commands/mcp_commands.py:1795`, `:1822` (help and docstring text) | yes (`:1274`, `:1301`) | yes | no |
| `docs/02-how-to/mcp-integration-guide.md:79` | yes | yes | no (T03 names `:38` only) |
| `docs/02-how-to/mcp-setup-other-repos.md:479` | no (came with the merge) | no (in no packet's surface) | no |
| `AGENTS.md:373`, `docs/02-how-to/runner-memory-identity.md:270` | yes | no (both files are in W12's surface) | no |

The first row was a fault in the packet as issued: `test_mcp_fleet_catalog.py` asserts the output key list and calls the removed function, and W06's validation runs that file. The second row and the `mcp-setup-other-repos.md` row are new from the merge.

Nothing else reads the proxy file. A search of `src`, `tests`, `scripts`, `config`, `.github`, `AGENTS.md` and `docs/02-how-to` found only the places above and the ones the packet already names. Mentions under `proof/`, `claudedocs/`, `docs/03-reference/` evidence and audit folders are history and are not edited.

## Finding 2 — the base and the pinned lines have moved

All five packets name base `264c97b…` (rule C01 and the rollback boundary). The plan's pinned lines were correct at that base and are now off by 21 to 24 lines in `fleet_catalog.py` and by 521 to 714 lines in `mcp_commands.py`.

| Pin | At the packet base | Now |
|---|---|---|
| `fleet_catalog.py` `render_opencode_mcp_servers` (start of the OpenCode render functions) | 533 | 554 |
| `fleet_catalog.py` `# Copilot proxy` comment block (first line after the OpenCode functions) | 640 | 661 |
| `fleet_catalog.py` `render_copilot_proxy_config` | 644 | 665 |
| `fleet_catalog.py` `generate_fleet_output_files` | 783 | 807 |
| `fleet_catalog.py` the Copilot output key | 796 | 820 |
| `fleet_catalog.py` Copilot branch of the quarantine check | 941 | 965 |
| `fleet_catalog.py` `validate_generated_mcp_json_parity` (plan range 1220-1316) | 1220 | 1244 |
| `fleet_catalog.py` `validate_opencode_jsonc_parity` | 1233 | 1257 |
| `fleet_catalog.py` `validate_copilot_proxy_config_parity` | 1262 | 1286 |
| `fleet_catalog.py` `validate_codex_config_toml_parity` | 1276 | 1300 |
| `mcp_commands.py` `evaluate_codex_memory_gate` | 1125 | 1655 (now calls `evaluate_runner_memory_gate`, `:1629`) |
| `mcp_commands.py` `@mcp.command("generate")` | 1143 | 1664 |
| `mcp_commands.py` `if not apply:` in generate | 1266 | 1787 |
| `mcp_commands.py` `_apply_in_repo_agent_configs` | 1292 | 1813 |
| `mcp_commands.py` the Copilot proxy write | 1329-1331 | 1850-1852 |
| `mcp_commands.py` `@mcp.command("doctor")` | 1938 | 2652 |
| `config/repo_hygiene/root_hygiene_policy.json` proxy-file entry | 181 | 182 |
| `tests/arch/test_mcp_fleet_catalog_contract.py` `test_copilot_proxy_config_parity` | 703 | 699 |
| `tests/arch/test_mcp_fleet_catalog_contract.py` `test_copilot_proxy_config_drops_dead_hand_authored_servers` | 733 | 729 |
| `tests/unit/test_mcp_commands_catalog.py` | 511, 527 | 511, 527 |
| `scripts/repo_control_plane_extract.py` | 27, 129 | 27, 129 |
| `docs/02-how-to/mcp-integration-guide.md` | 38 | 38 |

## Finding 3 — the bridge now refuses to start in cases the generate gate and the doctor do not see

Main's `src/dopemux/mcp/bridge_runtime.py` checks the target before the bridge sends a token. It refuses with one of nine codes of its own, and passes three of the launcher's through:

| Code | The bridge refuses when (`bridge_runtime.py`) |
|---|---|
| `BRIDGE_HEALTH_UNQUALIFIED` | `/health` cannot be read, or does not report `auth_mode` `log` or `enforce`, `identity_required_writes` true, **`auth_hash_file` `ok`**, and for ConPort `auth_principal_column` `ok` (`:41-65`) |
| `BRIDGE_POLICY_INVALID` | `DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY` is set to anything other than the literal `true` or `false` (`:68-76`) |
| `BRIDGE_HEALTH_PORT_UNKNOWN` | the worktree's `.envrc` has no valid REST port for the server (`:91`) |
| `BRIDGE_IDENTITY_UNKNOWN` | the worktree's Git identity cannot be proven (`:123`) |
| `BRIDGE_CONFIG_UNBOUND` | the `.envrc` does not belong to the Git worktree root (`:128`) |
| `BRIDGE_CONFIG_CHANGED` | ports, identity or the ingestion setting changed between two reads (`:148`, `:153`) |
| `BRIDGE_POLICY_CONFLICT` | the target asks for ingestion while API-only is required (`:157`) |
| `BRIDGE_OWNER_UNKNOWN` | Docker cannot be asked, or it is not exactly one running container that publishes the server's port (`:160-171`) |
| `BRIDGE_HEALTH_OWNER_UNKNOWN` | the health port is published by a different container (`:176-181`) |

Three more codes reach the runner unchanged, because the bridge passes the launcher's refusals through (`bridge_runtime.py:139-140`, `:186-187`):

| Code | The launcher refuses when (`launcher.py`) |
|---|---|
| `LAUNCH_BACKEND_OWNER_CHANGED` | the container publishing the port does not carry `dopemux.managed=true` and this worktree's `dopemux.project_id`, `dopemux.worktree_hash` and `dopemux.service` labels, or a process other than that container holds the port (`:709-743`) |
| `DOPE_MEMORY_EVENTBUS_INVALID` | the `.envrc` has more than one, or a non-literal, ingestion declaration (`:525-536`) |
| `DOPE_MEMORY_EVENTBUS_RESTART_REQUIRED` | an explicit ingestion setting does not match the running dope-memory container's mode (`:539-567`) |

So the bridge has twelve refusal codes, nine its own and three the launcher's. A refusal goes to stderr, then to the runner as a JSON-RPC error for its first request, and the bridge exits nonzero (`http_stdio_bridge.py:529-531`).

Three gaps follow:

1. **Gate and bridge disagree on one field.** The generate gate (`_check_memory_server_health`, `mcp_commands.py:1570-1596`) does not read `auth_hash_file`. The servers report it as `ok`, `missing`, `invalid` or `unconfigured`. With `auth_mode` `log` and the hash file not `ok`, the gate passes and writes the Codex config, and every bridge start then refuses. No token is sent, so this is not an exposure. It is a config that looks installed and does not work.
2. **The doctor would report a false OK.** W08's T03 ties the doctor to the gate's `/health` fetch, and the plan's finding codes have none for "the server answers but the bridge would refuse". This covers `auth_mode` `off` as well as the hash file.
3. **The how-to is silent.** `docs/02-how-to/runner-memory-identity.md` step 8 lists the gate's conditions only. The field table at `:307` gives the hash file's values and does not say the bridge needs `ok`. No tracked doc names any `BRIDGE_*` code or says Docker must be running. This matters for J02 now: the operator's run through step 10 uses main's bridge.

## Rulings recorded

1. **Base.** For W05, W05B, W06, W07 and W08, "base `264c97b…`" reads as "the base before the merge". Each is dispatched from the head of `feat/runner-memory-2b-r2` at the time of its dispatch. The dispatch record names that commit, and `264c97b…` must be an ancestor of it. Rollback stays `git revert <commit>` on the branch.
2. **Pins.** The table in Finding 2 is the reading of every pinned line in the plan rows these packets cite. A pin is verified when the named function or text is at the "Now" line, or is found by name after later commits. A child records a moved pin in its return. It stops only when the named thing is absent or its content differs from what the plan describes.
3. **W06** takes rules T05–T10 below.
4. **W08** takes rules T05–T08 below.
5. **W12** takes one added rule: update `AGENTS.md:373` and `docs/02-how-to/runner-memory-identity.md:270`, which still describe the proxy file. Both files are already in its surface.
6. **How-to note before J02.** The team lead adds the text under "How-to text" below to `docs/02-how-to/runner-memory-identity.md` as one docs-only commit before the operator runs J02. The file is in W12's surface; W12 is dispatched later from a head that already has the note.
7. **W05 and W07** take no rule beyond 1 and 2.

Not decided here: whether the generate gate should also require `auth_hash_file` `ok` (gap 1). The team lead recommends yes, as a rule for W11, whose surface already holds `mcp_commands.py` and `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py`. It changes a gate accepted in 2A (Amendment 03), so it needs its own word from the operator. Nothing in W05–W08 depends on it.

## W06 rules added (T05–T10), alongside T01–T04

- **T05** `tests/unit/test_mcp_fleet_catalog.py`: remove the key at `:114` from the expected list, remove the assertion at `:128-130`, and delete `test_copilot_proxy_config_renders_catalog_transports_and_env` (`:423`). Nothing else in the file changes.
- **T06** `tests/unit/test_mcp_launcher_render.py`: delete `test_copilot_proxy_config_renders_launcher_as_command_args` (`:185`). Its subject is the removed file. The new route's shape is covered by `test_copilot_entry_goes_through_the_bridge_with_its_principal`. Nothing else in the file changes.
- **T07** Remove the Copilot branch of `validate_decision_required_generated_config_quarantine` (`fleet_catalog.py:965-975`) and delete `test_copilot_output_shape_problems_are_errors_not_exceptions` with its parameters (`test_mcp_fleet_catalog_profile_quarantine.py:95-110`). After W06 nothing produces that key, so the branch cannot run. The OpenCode branch above it and the profile loop below it are not touched. *(The other choice is to leave both in place. That costs nothing today and keeps a check for a file that no longer exists. The team lead recommends removal.)*
- **T08** Text that names the removed file is fixed in the same commit: `mcp_commands.py:1795` and `:1822`, `docs/02-how-to/mcp-integration-guide.md:79` as well as `:38`, `docs/02-how-to/mcp-setup-other-repos.md:479`, and `tests/unit/test_mcp_commands_catalog.py:511` as well as `:527`.
- **T09** T02's line range "509-642" reads as: every function whose name starts `render_opencode` or `validate_opencode`, wherever it sits (the render functions now end at `:657`). The byte-identical test and `git diff --exit-code -- opencode.jsonc` stay the proof.
- **T10** Added validation. The pytest command also runs `tests/unit/test_mcp_launcher_render.py` and `tests/unit/test_mcp_fleet_catalog_profile_quarantine.py`. And both of these searches must print nothing:

  ```bash
  rg -n 'render_copilot_proxy_config|validate_copilot_proxy_config_parity' src tests scripts
  rg -n 'mcp-proxy-config\.copilot' src scripts config .github
  ```

  The file name is left out of the `tests` and `docs` searches on purpose: the new test that proves the output is gone names it, and a doc line may say it was removed.

**Write surface and allowlist added for W06:** `tests/unit/test_mcp_fleet_catalog.py`, `tests/unit/test_mcp_launcher_render.py`, `tests/unit/test_mcp_fleet_catalog_profile_quarantine.py`, `docs/02-how-to/mcp-setup-other-repos.md`. No other path.

## W08 rules added (T05–T08), alongside T01–T04

- **T05** `read_server_auth_state` also reads `auth_hash_file`, from the same `/health` body it already fetches (the fetch T03 names). There is no second request, and `_check_memory_server_health` and `_MEMORY_HEALTH_TARGETS` are not edited.
- **T06** One finding code is added to T01's list: `SERVER_UNQUALIFIED`. It is reported when a server answers `/health` and the bridge would refuse it: `auth_mode` not `log` or `enforce`, `identity_required_writes` not true, `auth_hash_file` not `ok`, or for ConPort `auth_principal_column` not `ok`. The finding names each failing field. It prints the field's value only when the value is one of the documented words (`off`, `missing`, `invalid`, `unconfigured`, `partial`); any other value is printed as `unexpected`. An unreachable `/health` stays `UNKNOWN` (T03). `BRIDGE_OK` describes a runner's entry only; a runner is not summarised as working when a server it uses is `SERVER_UNQUALIFIED` or `UNKNOWN`.
- **T07** The doctor does not call Docker and does not import or copy the bridge's start-up session. Those checks stay in one place, in a file outside every 2B write surface. The doctor says so: the text output ends with one fixed line naming what was not checked (container ownership and labels for the ports, the `.envrc` binding and ingestion setting, `DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY`), and `--json` carries `"bridge_startup": "NOT_CHECKED"`.
- **T08** Extra tests, in `tests/unit/runner_memory_2b/test_runner_doctor.py`:
  - `test_hash_file_not_ok_is_reported_as_unqualified` (parameters `missing`, `invalid`, `unconfigured`);
  - `test_auth_mode_off_is_reported_as_unqualified`;
  - `test_unexpected_health_value_is_not_printed`;
  - `test_doctor_says_bridge_startup_is_not_checked` (text and `--json`);
  - `test_doctor_and_bridge_agree_on_health_bodies`: the same set of health bodies is given to `bridge_runtime._health` (with `bridge_runtime._HEALTH_OPENER` replaced by a stub) and to the doctor's server-state function. The body the bridge accepts is the only one the doctor does not mark `SERVER_UNQUALIFIED`. The set covers: all fields good, each hash-file value, `auth_mode` `off`, `identity_required_writes` false, and ConPort `auth_principal_column` `partial`.

W08's write surface does not change.

## How-to text (ruling 6)

To go in `docs/02-how-to/runner-memory-identity.md`, as a short section between step 9 and step 10, with one sentence in step 8 pointing to it. The wording may be tightened when it is written; the facts are these:

> **Before a runner can use the bridge.** The bridge checks the target each time it starts and refuses before it sends the token. For a start to succeed:
>
> - Docker is running, and exactly one running container publishes each server's port and its health port. That container is this worktree's own sidecar: it carries the `dopemux.managed`, `dopemux.project_id`, `dopemux.worktree_hash` and `dopemux.service` labels that `dopemux mcp start` gives it.
> - If the `.envrc` sets the dope-memory ingestion option, it is one literal `true` or `false`, and the running dope-memory container is in that mode.
> - Both servers report `auth_hash_file` `ok` on `/health`, as well as the fields in step 8. The generate gate does not read this field, so the config can be written while the bridge still refuses.
> - `DOPEMUX_MCP_BRIDGE_REQUIRE_API_ONLY` is unset, or is the literal `true` or `false`.
> - The runner is started inside the worktree whose `.envrc` step 7 wrote.
>
> A refusal is printed to stderr with one of these codes, and the runner shows no memory tools: *(the twelve-row table from Finding 3)*.

## Counters after this amendment

It uses no child dispatch and no correction round. Counters stay as `W10_RETURN.md` records them: child dispatches 5 of 13, correction rounds 4 of 6, intermediate audits 0, advisor calls 0. The issued packet files keep their hashes.
