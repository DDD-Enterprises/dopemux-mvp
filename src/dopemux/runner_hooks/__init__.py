"""Runner-neutral hook core (Wave 2B, plan Task 9).

``events`` holds the normalized event type and the loader for the
``.claude/hooks`` modules, ``translators`` maps each runner's payload to it,
``core`` runs one hook call and ``render`` writes the generated hook files.
Hooks fail open: only a block decision from the DCP surface guard may stop a call.
"""
