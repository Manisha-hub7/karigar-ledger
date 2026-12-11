"""Write dist/openapi/all_tools.lyzr.json: the full tool spec, minified and ASCII-only,
small enough to paste into Lyzr's "Custom Tool (OpenAPI)" form."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src = ROOT / "dist" / "openapi" / "all_tools.json"
dst = ROOT / "dist" / "openapi" / "all_tools.lyzr.json"

spec = json.loads(src.read_text(encoding="utf-8"))
spec["info"]["title"] = "Karigar Ledger Tools"


def strip_titles(node):
    if isinstance(node, list):
        return [strip_titles(x) for x in node]
    if not isinstance(node, dict):
        return node
    return {k: strip_titles(v) for k, v in node.items() if not (k == "title" and isinstance(v, str))}


spec["paths"] = strip_titles(spec["paths"])
spec["components"] = strip_titles(spec["components"])
for op in spec["paths"].values():
    post = op["post"]
    # The API key travels as a Lyzr default header; don't show it to the model as a parameter.
    post["parameters"] = [p for p in post.get("parameters", []) if p.get("name", "").lower() != "x-api-key"]
    if not post["parameters"]:
        del post["parameters"]
    post.pop("tags", None)
    post.pop("summary", None)  # same text as description
    post["responses"] = {"200": {"description": "OK"}}

out = json.dumps(spec, separators=(",", ":"), ensure_ascii=True)
dst.write_text(out, encoding="ascii")
print(len(out), dst)
