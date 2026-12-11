"""Build the paste-ready Lyzr pack.

  python scripts/build.py --base-url https://your-tunnel.example.com

Writes:
  dist/lyzr/NN_<agent>.md   one card per agent: name, description, model, temp, tools, knowledge, INSTRUCTIONS
  dist/lyzr/ALL_AGENTS.md   all cards in build order
  dist/openapi/<agent>.json OpenAPI spec with ONLY that agent's tools (import as a Lyzr custom tool)
  dist/openapi/all_tools.json
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.api import create_app  # noqa: E402
from app.store import Ledger  # noqa: E402

AGENTS_DIR = ROOT / "agents"
DIST = ROOT / "dist"


def parse_agent(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise SystemExit(f"{path.name}: missing front matter")
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    meta["tools"] = [t.strip() for t in meta.get("tools", "").split(",") if t.strip()]
    meta["knowledge"] = [t.strip() for t in meta.get("knowledge", "").split(",") if t.strip()]
    meta["global_rules"] = meta.get("global_rules", "false").lower() == "true"
    meta["body"] = m.group(2).strip()
    meta["file"] = path.stem
    meta["slug"] = re.sub(r"[^a-z0-9]+", "_", meta["name"].lower()).strip("_")
    return meta


def collect_refs(node, found: set):
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            found.add(ref.rsplit("/", 1)[1])
        for v in node.values():
            collect_refs(v, found)
    elif isinstance(node, list):
        for v in node:
            collect_refs(v, found)


def spec_for(full: dict, tools: list[str], base_url: str, title: str) -> dict:
    spec = copy.deepcopy(full)
    spec["info"]["title"] = title
    spec["servers"] = [{"url": base_url.rstrip("/")}]
    spec["paths"] = {p: v for p, v in full["paths"].items() if v.get("post", {}).get("operationId") in tools}
    schemas = full.get("components", {}).get("schemas", {})
    needed: set = set()
    collect_refs(spec["paths"], needed)
    while True:  # follow nested refs
        before = len(needed)
        for name in list(needed):
            collect_refs(schemas.get(name, {}), needed)
        if len(needed) == before:
            break
    # Lyzr's "Custom Tool (OpenAPI)" form expects OpenAPI 3.0 and takes the API key as a
    # Default Header ({"X-API-Key": "..."}), so no securitySchemes here.
    for op in spec["paths"].values():
        op.get("post", {}).get("responses", {}).pop("422", None)
    needed.discard("HTTPValidationError")
    needed.discard("ValidationError")
    spec["components"] = {"schemas": {k: v for k, v in schemas.items() if k in needed}}
    spec["openapi"] = "3.0.3"
    return to_openapi30(spec)


def to_openapi30(node):
    """Rewrite the OpenAPI 3.1 constructs FastAPI emits into 3.0 equivalents."""
    if isinstance(node, list):
        return [to_openapi30(n) for n in node]
    if not isinstance(node, dict):
        return node
    node = {k: to_openapi30(v) for k, v in node.items()}
    any_of = node.get("anyOf")
    if isinstance(any_of, list) and any(s == {"type": "null"} for s in any_of):
        rest = [s for s in any_of if s != {"type": "null"}]
        node.pop("anyOf")
        if len(rest) == 1:
            node = {**rest[0], **node}
        else:
            node["anyOf"] = rest
        node["nullable"] = True
    if "const" in node:
        node["enum"] = [node.pop("const")]
    return node


def card(a: dict, rules: str) -> str:
    instructions = (rules + "\n\n" + a["body"]) if a["global_rules"] else a["body"]
    return "\n".join([
        f"# {a['name']}",
        "",
        f"- **Name:** {a['name']}",
        f"- **Description:** {a['description']}",
        f"- **Model:** {a['model']}",
        f"- **Temperature:** {a['temperature']}",
        f"- **Tools:** {', '.join(a['tools']) or 'none'}"
        + (f"  (import `dist/openapi/{a['slug']}.json`)" if a["tools"] else ""),
        f"- **Knowledge:** {', '.join(a['knowledge']) or 'none'}",
        "",
        "## Instructions (paste everything inside the block)",
        "",
        "```text",
        instructions,
        "```",
        "",
    ])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000",
                    help="Public URL where the tool server is reachable by Lyzr (e.g. an ngrok or Render URL).")
    args = ap.parse_args()

    rules = (AGENTS_DIR / "global_rules.md").read_text(encoding="utf-8").strip()
    agents = [parse_agent(p) for p in sorted(AGENTS_DIR.glob("[0-9][0-9]_*.md"))]

    with tempfile.TemporaryDirectory() as tmp:
        full = create_app(Ledger(":memory:", Path(tmp) / "files")).openapi()
    known = {v["post"]["operationId"] for v in full["paths"].values() if "post" in v}
    for a in agents:
        unknown = set(a["tools"]) - known
        if unknown:
            raise SystemExit(f"{a['file']}: unknown tools {sorted(unknown)}")
    used = {t for a in agents for t in a["tools"]}
    if known - used:
        print("warning: tools not given to any agent:", sorted(known - used))

    (DIST / "lyzr").mkdir(parents=True, exist_ok=True)
    (DIST / "openapi").mkdir(parents=True, exist_ok=True)
    cards = []
    for a in agents:
        c = card(a, rules)
        cards.append(c)
        (DIST / "lyzr" / f"{a['file']}.md").write_text(c, encoding="utf-8")
        if a["tools"]:
            spec = spec_for(full, a["tools"], args.base_url, f"Karigar Ledger - {a['name']} tools")
            (DIST / "openapi" / f"{a['slug']}.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False),
                                                                  encoding="utf-8")
    (DIST / "openapi" / "all_tools.json").write_text(
        json.dumps(spec_for(full, sorted(known), args.base_url, "Karigar Ledger - all tools"), indent=2,
                   ensure_ascii=False), encoding="utf-8")
    build_order = ("Create agents 01-09 first, then 00 (Manager) and add them as managed agents.\n"
                   "Short on time? Build Voice Intake, Scale Reader, Ledger Engine, Settlement Agent, then the Manager.\n\n")
    (DIST / "lyzr" / "ALL_AGENTS.md").write_text("# Karigar Ledger - Lyzr agent cards\n\n" + build_order +
                                                 "\n---\n\n".join(cards), encoding="utf-8")
    print(f"built {len(agents)} agent cards and {sum(1 for a in agents if a['tools'])} tool specs "
          f"for {args.base_url} in {DIST}")


if __name__ == "__main__":
    main()
