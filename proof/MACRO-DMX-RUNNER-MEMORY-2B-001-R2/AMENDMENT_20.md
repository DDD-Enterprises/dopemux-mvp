# MACRO-DMX-RUNNER-MEMORY-2B-001-R2 - Amendment 20: W11 may edit the W03 gate fixtures

**Status:** RECORDED ON THE OPERATOR'S WORDS (2026-12-09).

**In answer to (verbatim, the team lead's question):** "Before I send W11: its new gate rule (auth_hash_file must be 'ok') will break the two fixture bodies in tests/unit/runner_memory_2b/test_runner_gate.py, which came from W03. That file is outside W11's allowed files. Amendment 08 says 'every existing gate test is updated', but it also says W11 needs no extra files, so the amendment contradicts itself. How should W11 handle this?"

**Operator's answer (verbatim):** "Allow that one file (Recommended)", whose description read: "Record Amendment 20: W11 may add auth_hash_file 'ok' to GOOD_MEMORY and GOOD_CONPORT in test_runner_gate.py and change nothing else there. Then dispatch."

## The contradiction

Amendment 08, ruling 2, says W11 needs no file beyond its packet surface. Ruling 3 says every existing gate test gets `auth_hash_file: "ok"` in its fixture body. The W03 gate tests in `tests/unit/runner_memory_2b/test_runner_gate.py` build their bodies from the module constants `GOOD_MEMORY` (line 23) and `GOOD_CONPORT` (lines 24-28). Neither has `auth_hash_file`, so T-GATE makes them fail. Ruling 2 missed that file.

## Ruling

1. W11's write surface gains `tests/unit/runner_memory_2b/test_runner_gate.py`. The only change allowed there is adding `"auth_hash_file": "ok"` to `GOOD_MEMORY` and `GOOD_CONPORT`. No other line in that file may change, and no test in it may be weakened or removed.
2. The W11 verify command also runs `tests/unit/runner_memory_2b/`, which already includes that file.
3. Ruling 3 of Amendment 08 otherwise stands as written.

## Counters

Child dispatches 10 of 13 once W11 is sent (the tenth). Two packets remain after it (W11F, W12). If both are child dispatches, the total reaches 12 of 13, which leaves one spare. Correction rounds 5 of 6 (unchanged). Intermediate audits 0. The final audit is held for J04.

## Rollback

`git revert` the commit that adds this file. W11 then goes back to its packet surface, and Amendment 08's contradiction is open again.
