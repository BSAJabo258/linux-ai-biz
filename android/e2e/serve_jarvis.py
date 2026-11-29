"""The real Jarvis server for BAU Watch's on-device test (.github/workflows/android.yml): one
job on his task board, his service key where `bau jarvis url` reads it. Test only."""

import sys
from pathlib import Path

from bau.assistant import Assistant, Voice
from bau.audit import AuditLog
from bau.jobs import JobStore
from bau.ui.jarvis_server import serve, service_key

home = Path(sys.argv[1])
home.mkdir(parents=True, exist_ok=True)
JobStore(home).create("m1", "Weekly earnings report for Fanvue and PayPal", "folder:finance",
                      ["agent_loop"])
key = service_key(Path.home() / ".config" / "bau" / "jarvis.key")   # what `bau jarvis url` prints
a = Assistant(home, None, {}, "human:" + Path.home().name, AuditLog(home / "audit.jsonl", key=b""))
srv, _ = serve(a, Voice(home), 8766, key=key)
print("jarvis on 127.0.0.1:8766", flush=True)
srv.serve_forever()
