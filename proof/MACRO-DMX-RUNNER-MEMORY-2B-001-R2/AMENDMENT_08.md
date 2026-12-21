# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 — Amendment 08: the generate gate requires `auth_hash_file` `ok` (rule for W11)

**Status: RECORDED ON THE TEAM LEAD'S READING of "do it" (below). Not an approval by name. Nothing has been dispatched under it.**

**Operator words (verbatim, 2026-12-07):** "do it"

**In answer to (verbatim, the team lead's previous message):** "1. **Generate gate:** should it also require `auth_hash_file` `ok`, as a W11 rule? I recommend yes. 2. **Dispatch count:** 5 of 13 are used and eight packets remain. Do W05B and W11F count as dispatches? 3. **J02:** run your 2A how-to through step 10. [...] 4. **Marking the PR ready, the independent audit and the merge** are yours too."

**How the words were read (team lead's reading, open to correction):** the message listed four open items. Only item 1 carried a recommendation, and items 3 and 4 are operator actions the team lead cannot take. "do it" was therefore read as "do the recommended thing": item 1, nothing else. It was not read as an answer to item 2, and it dispatches nothing. If "do it" meant something else, the operator should say so and this amendment is reverted with `git revert`.

**Recorded by:** the team lead (Control Tower supervisor session, Sonnet 5.5). Line numbers were read at branch head `b9e4a51b1` on 2026-12-07.

## What was found (Amendment 07, Finding 3, gap 1)

The generate gate (`_check_memory_server_health`, `src/dopemux/commands/mcp_commands.py`, with `_MEMORY_HEALTH_TARGETS`) accepts a server when `/health` reports `auth_mode` `log` or `enforce`, `identity_required_writes` true, and the per-server extra keys. It does not read `auth_hash_file`. The bridge (`bridge_runtime.py`, from main's `6a1db8688`) refuses to start unless `auth_hash_file` is `ok`. So the gate can write a Codex config that every bridge start then refuses. No token is sent in that case, so it is a usability fault, not an exposure.

## Ruling

**Ruling 1.** W11 adds one rule, **T-GATE**: the gate's per-server `extra` tuples both gain `("auth_hash_file", "ok")`, so a server whose `/health` does not report `auth_hash_file` `ok` fails gate check 1 with the existing message shape (`auth_hash_file is 'x', expected 'ok'`).

**Ruling 2.** Write surface: none beyond W11's. `src/dopemux/commands/mcp_commands.py` and `tests/unit/runner_memory_2a_r2_w07/test_generator_gate.py` are already in it.

**Ruling 3.** Tests (new, must fail before the change and pass after): the gate fails when `auth_hash_file` is missing, `"missing"` or any value other than `"ok"`, for each of the two servers; the gate still passes when it is `"ok"`; every existing gate test is updated to include `auth_hash_file: "ok"` in its fixture body. Control: one test must show the gate failing for `auth_hash_file` alone while every other field is valid.

**Ruling 4.** This changes a gate accepted in 2A (Amendment 03). The how-to note added in `b9e4a51b1` says the gate does not read `auth_hash_file`; W12 updates that sentence in the "Before step 10" section and in step 8 once T-GATE lands, and not before.

**Ruling 5.** Order: W11 runs after W05–W08 as already planned. This amendment adds no dispatch.

## Counters

Child dispatches 5 of 13 (unchanged). Correction rounds 4 of 6 (unchanged). Intermediate audits 0. Whether W05B and W11F count as dispatches is still open.
