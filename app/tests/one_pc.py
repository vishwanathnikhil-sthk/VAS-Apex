"""One PC of tests/test_shared_pcs.py: an Apex window without its window. It does what the lines on its input say, and answers each with one line."""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from apexwin import app as program  # noqa: E402
from apexwin import pc, server, shared  # noqa: E402

program.TICK, program.PING = .5, 2
pc.say = lambda text, head="Apex": (pc.local_folder() / "said.txt").write_text(text, encoding="utf-8")
desk = program.Desk()
desk.look = (int(os.environ.get("APEX_FIND") or desk.look[0]), ("127.0.0.1",))


def answer(line):
    do, _, rest = line.strip().partition(" ")
    if do == "start":
        return desk.choose(shared.start(rest, pc.data_folder(), pc.pc_name()))
    if do == "join":
        return desk.choose(shared.join(rest, pc.data_folder()))
    if do == "open":
        return desk.choose(pc.load())
    if do == "main":
        return desk.choose({"use": "main"})
    if do == "take":
        return desk.choose({**pc.load(), "take": True})
    if do == "restore":
        return desk.bring_back(rest) or desk.choose(pc.load())
    if do == "state":
        return {"agent": desk.agent, "problem": desk.pages.problem, "held": desk.pages.held, "url": desk.address(), "ready": desk.pages.ready_url, "running": bool(server.running(pc.data_folder()))}
    if do == "page":
        with urllib.request.urlopen(desk.pages.url(rest), timeout=20) as r:
            return r.read().decode()
    if do == "close":
        desk._end()
        end = time.monotonic() + 60
        while pc.load().get("use") == "shared" and desk.agent == "main" and rest != "now" and (pc.data_folder() / "running.json").exists() and time.monotonic() < end:
            time.sleep(.1)
        return "closed"
    raise ValueError(line)


for line in sys.stdin:
    try:
        print(json.dumps(answer(line)), flush=True)
    except Exception as e:                                     # the test shows it
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}), flush=True)
desk.over.set()
