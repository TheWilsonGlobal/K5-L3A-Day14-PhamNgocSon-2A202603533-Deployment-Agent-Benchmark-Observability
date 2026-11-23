"""Chứng minh stateless: nhiều instance, kill 1 instance, history (Redis) vẫn còn.

Usage (chạy từ thư mục 06-lab-complete, stack đã chạy với --scale agent=3):
    KEY=<AGENT_API_KEY> python tests/test_stateless.py
"""
import json
import os
import subprocess
import time
import urllib.request

BASE = os.getenv("BASE", "http://localhost")
KEY = os.environ["KEY"]
USER = f"stateless-{int(time.time())}"


def call(path, data=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data).encode() if data else None,
        headers={"Content-Type": "application/json", "X-API-Key": KEY},
        method="POST" if data else "GET",
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


seen = []
for q in ["What is Docker?", "Why containers?", "What is deployment?", "health check?", "Redis?", "scale?"]:
    r = call("/ask", {"user_id": USER, "question": q})
    seen.append(r["served_by"])
    print(f"turn {r['turn']} served_by={r['served_by']}")
print("instances used:", sorted(set(seen)))
assert len(set(seen)) > 1, "chỉ 1 instance phục vụ — hãy scale agent=3"

# Chỉ kill container thuộc service `agent` của compose project này (không đụng container khác)
victim = subprocess.check_output(["docker", "compose", "ps", "-q", "agent"], text=True).split()[0]
print("killing container", victim[:12])
subprocess.run(["docker", "kill", victim], check=True, capture_output=True)

ok = 0
for q in ["after kill 1", "after kill 2", "after kill 3"]:
    for _ in range(3):
        try:
            r = call("/ask", {"user_id": USER, "question": q})
            ok += 1
            print(f"after kill: turn {r['turn']} served_by={r['served_by']}")
            break
        except Exception as e:  # noqa: BLE001
            print("  retry:", e)
            time.sleep(1)
h = call(f"/history/{USER}")
print("history messages:", h["count"], "(mong đợi 18 = 9 lượt x 2)")
assert ok == 3 and h["count"] == 18, "history bị mất khi instance chết"
print("✅ STATELESS OK: conversation còn nguyên sau khi kill 1 instance")
