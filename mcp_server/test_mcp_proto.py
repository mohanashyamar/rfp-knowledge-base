"""Quick smoke-test: start server, send initialize + tools/list, print response."""
import subprocess, json, sys, time, threading, queue
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _python_executable() -> str:
    for venv_name in (".venv", "venv"):
        candidate = PROJECT_ROOT / venv_name / "Scripts" / "python.exe"
        if candidate.exists():
            return str(candidate)
    return sys.executable

proc = subprocess.Popen(
    [_python_executable(), str(PROJECT_ROOT / "mcp_server" / "server.py")],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    text=True, encoding='utf-8'
)

lines_q = queue.Queue()

def reader():
    for line in proc.stdout:
        lines_q.put(line)

t = threading.Thread(target=reader, daemon=True)
t.start()

def send(msg):
    proc.stdin.write(msg + '\n')
    proc.stdin.flush()

# Give the server 25 seconds to load models, then send protocol messages
print("Waiting 25s for model load...", flush=True)
time.sleep(25)

send(json.dumps({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1.0"}
    }
}))
send(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}))
send(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}))

# Collect responses for 10 seconds
time.sleep(10)
proc.terminate()

print("=== STDOUT lines ===")
while not lines_q.empty():
    print(lines_q.get(), end='')

print("\n=== STDERR ===")
try:
    _, err = proc.communicate(timeout=3)
    print(err[-2000:])
except Exception:
    pass
