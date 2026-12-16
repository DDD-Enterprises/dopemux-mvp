#!/bin/sh
# Start a dopemux Python entry point with this checkout's own interpreter.
#
#   dopemux-run.sh [--root <dir>] --fail-open|--fail-closed -- <python args>
#
# --root <dir> names the dopemux checkout whose interpreter and sources are used
# (a home-level runner config that must work in any project); without it the
# checkout is the one holding the current directory. The working directory is
# never changed.
#
# Looks for, in order: $ROOT/.venv/bin/python; then the .venv of the main
# checkout (the one holding the common git dir) with PYTHONPATH=$ROOT/src put
# first, which is what a linked worktree without a venv of its own needs.
# `python` from PATH is never used: it may be an interpreter without dopemux.
#
# With no interpreter found, --fail-open exits 0 and prints nothing (hooks must
# never block a runner); --fail-closed exits 2 with a message naming the fix
# (the memory bridge must never run without its identity).
# A malformed call exits 64.

usage() {
    echo "usage: dopemux-run.sh [--root <dir>] --fail-open|--fail-closed -- <python args>" >&2
    exit 64
}

root_arg=
if [ "${1-}" = "--root" ]; then
    [ "$#" -ge 2 ] && [ -n "$2" ] || usage
    root_arg=$2
    shift 2
fi

case "${1-}" in
    --fail-open) mode=open ;;
    --fail-closed) mode=closed ;;
    *) usage ;;
esac
shift
[ "${1-}" = "--" ] || usage
shift
[ "$#" -gt 0 ] || usage

give_up() {
    if [ "$mode" = open ]; then
        exit 0
    fi
    echo "dopemux-run: $1; create the interpreter with \`uv sync\` (a .venv in this checkout or in the main checkout)" >&2
    exit 2
}

if [ -n "$root_arg" ]; then
    root=$(git -C "$root_arg" rev-parse --show-toplevel 2>/dev/null)
    [ -n "$root" ] || give_up "--root $root_arg is not a git checkout, so no .venv can be found"
else
    root=$(git rev-parse --show-toplevel 2>/dev/null)
    [ -n "$root" ] || give_up "not inside a git checkout, so no .venv can be found"
fi

py="$root/.venv/bin/python"
if [ -f "$py" ] && [ -x "$py" ]; then
    PYTHONSAFEPATH=1; export PYTHONSAFEPATH
    exec "$py" "$@"
fi

main=$(cd "$root" && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && cd .. 2>/dev/null && pwd -P)
py="$main/.venv/bin/python"
if [ -n "$main" ] && [ -f "$py" ] && [ -x "$py" ]; then
    PYTHONPATH="$root/src${PYTHONPATH:+:$PYTHONPATH}"
    export PYTHONPATH
    PYTHONSAFEPATH=1; export PYTHONSAFEPATH
    exec "$py" "$@"
fi

give_up "no usable $root/.venv/bin/python and no .venv in the main checkout"
