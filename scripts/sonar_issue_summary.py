"""One-off helper: summarize Sonar issues JSON from MCP export."""
import json
import sys
from collections import Counter
from pathlib import Path

path = Path(sys.argv[1])
issues = json.loads(path.read_text(encoding="utf-8"))["issues"]
print("total", len(issues))
print("severity", dict(Counter(i["severity"] for i in issues)))
print("\n=== BLOCKER ===")
for i in [x for x in issues if x["severity"] == "BLOCKER"]:
    f = i["component"].split(":")[-1]
    print(f"  {f}:{i['textRange']['startLine']} {i['rule']} | {i['message'][:90]}")
print("\n=== CRITICAL ===")
for i in [x for x in issues if x["severity"] == "CRITICAL"]:
    f = i["component"].split(":")[-1]
    print(f"  {f}:{i['textRange']['startLine']} {i['rule']} | {i['message'][:90]}")
print("\n=== top rules ===")
for rule, c in Counter(i["rule"] for i in issues).most_common(12):
    print(f"  {c:4} {rule}")
print("\n=== python files ===")
py = [i for i in issues if i["component"].split(":")[-1].endswith(".py")]
for rule, c in Counter(i["rule"] for i in py).most_common():
    print(f"  {c:3} {rule}")
