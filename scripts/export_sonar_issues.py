"""Export all open Sonar issues grouped by file for fix tracking."""
import json
import sys
from collections import defaultdict
from pathlib import Path

path = Path(sys.argv[1])
issues = json.loads(path.read_text(encoding="utf-8"))["issues"]
by_file: dict[str, list] = defaultdict(list)
for issue in issues:
    file_path = issue["component"].split(":")[-1]
    by_file[file_path].append(issue)
for file_path in sorted(by_file):
    print(f"\n## {file_path} ({len(by_file[file_path])})")
    for issue in sorted(by_file[file_path], key=lambda x: x["textRange"]["startLine"]):
        line = issue["textRange"]["startLine"]
        print(f"  L{line} [{issue['severity']}] {issue['rule']}: {issue['message'][:100]}")
