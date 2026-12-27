"""Render compose.yml plus generated instance overlays with `docker compose config`; print ports only."""
import json, os, subprocess, sys
from pathlib import Path
from dopemux.mcp.instance_overlay import InstanceOverlayManager
W, out = Path(sys.argv[1]), Path(sys.argv[2])
FIVE = ["conport", "serena", "dope-context", "dope-memory", "litellm"]
base_env = {k: v for k, v in os.environ.items() if not k.endswith("_PORT")}
base_env.update(DOPECON_BRIDGE_TOKEN="dummy", HOST_CODE_PARENT_DIR="/private/tmp", LITELLM_MASTER_KEY="dummy")
def ports(overlay, envfile_values):
    cmd = ["docker", "compose", "-f", str(W / "compose.yml")] + (["-f", overlay] if overlay else []) + ["config", "--format", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, env={**base_env, **envfile_values}, cwd=W)
    if r.returncode:
        return f"  config failed, exit {r.returncode}\n"
    s = json.loads(r.stdout)["services"]
    return "".join(f"  {n}: " + ", ".join(f"{p.get('host_ip') or '(all)'}:{p['published']}->{p['target']}" for p in s.get(n, {}).get("ports", [])) + "\n" for n in FIVE)
print("compose.yml alone, no *_PORT variables:\n" + ports(None, {}), end="")
for inst in ("A", "B"):
    root = out / f"proj{inst}"
    root.mkdir(parents=True, exist_ok=True)
    ov = InstanceOverlayManager(root, inst, catalog={"defaults": {"per_worktree": []}, "servers": {}}).materialize()
    env = dict(l.split("=", 1) for l in Path(ov["env_path"]).read_text().splitlines() if "=" in l and not l.startswith("#"))
    env.pop("COMPOSE_FILE", None)
    print(f"instance {inst} (legacy port map), compose.yml + overlay, no *_PORT variables:\n" + ports(ov["compose_path"], {}), end="")
    print(f"instance {inst} (legacy port map), compose.yml + overlay, with the variables from the generated mcp.env (as cli.py passes them):\n" + ports(ov["compose_path"], env), end="")
