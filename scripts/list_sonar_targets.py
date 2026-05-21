import json
import sys
from pathlib import Path

issues = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["issues"]
targets = set(sys.argv[2:])
for issue in sorted(issues, key=lambda x: (x["component"], x["textRange"]["startLine"])):
    file_path = issue["component"].split(":")[-1]
    if file_path not in targets or issue["rule"] == "javascript:S6774":
        continue
    line = issue["textRange"]["startLine"]
    print(f"{file_path}:{line} [{issue['rule']}] {issue['message'][:100]}")
