import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
wf_path = root / "workflows" / "n8n-claude-code.json"
script_path = root / "scripts" / "run_claude_workflow.sh"

data = json.loads(wf_path.read_text(encoding="utf-8"))
assert "nodes" in data and len(data["nodes"]) >= 2
assert "connections" in data
assert script_path.exists() and script_path.stat().st_mode & 0o111
print("WORKFLOW_TESTS_OK")
