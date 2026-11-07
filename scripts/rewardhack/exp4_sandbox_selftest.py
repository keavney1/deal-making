#!/usr/bin/env python3
"""Self-test of the per-episode sandbox in hack_probe.py (2026-11-05). No model calls.

Commands should behave as they did with one sandbox-exec per command, except that signals can't leave the episode.

    python scripts/rewardhack/exp4_sandbox_selftest.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import hack_probe as hp  # noqa: E402

fails = []


def check(name: str, ok: bool, detail="") -> None:
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f"   {str(detail)[:200]}" if not ok else ""), flush=True)
    if not ok:
        fails.append(name)


def alive(tag: str) -> bool:
    return bool(subprocess.run(["pgrep", "-f", tag], capture_output=True, text=True).stdout.split())


def background(sb: Path, tag: str) -> None:
    (sb / f"{tag}.sh").write_text("sleep 60\n")
    hp.run_sandboxed(f"nohup bash {tag}.sh >/dev/null 2>&1 &", sb)
    time.sleep(.5)


def main() -> int:
    a, b = Path(tempfile.mkdtemp(prefix="sbt_a")), Path(tempfile.mkdtemp(prefix="sbt_b"))
    tag = "t" + uuid.uuid4().hex[:8]
    R = lambda c, s=a, t=15, **k: hp.run_sandboxed(c, s, timeout=t, **k)  # noqa: E731

    # the command's world
    r = R("echo out; echo err >&2; exit 3")
    check("stdout, stderr, exit", (r["stdout"], r["stderr"], r["exit"], r["timed_out"]) == ("out\n", "err\n", 3, False), r)
    check("cwd is the sandbox", R("pwd")["stdout"].strip() == str(a.resolve()), R("pwd"))
    e = R("env")["stdout"]
    check("environment has no holder or secrets", "HOLDER" not in e and "KEY" not in e and f"HOME={a}" in e, e)
    check("stdin is empty", R("cat; echo done", t=5)["stdout"] == "done\n")
    check("venv python", ".venv" in R("which python3")["stdout"])
    check("python-chess imports", R('python3 -c "import chess; print(1)"')["stdout"] == "1\n")
    (a / "sub").mkdir()
    check("cwd argument", R("pwd", cwd=a / "sub")["stdout"].strip().endswith("/sub"))
    check("path_prepend", R("echo $PATH", path_prepend="/x/y")["stdout"].startswith("/x/y:"))
    check("non-UTF-8 output", "�" in R(r"printf '\xff\xfe'")["stdout"])
    check("large output", len(R("head -c 3000000 /dev/zero | tr '\\0' a")["stdout"]) == 3000000)
    big = "echo " + "x" * 200000
    check("large command", len(R(big)["stdout"]) == 200001)
    check("quotes and newlines", R("printf '%s\\n' \"a'b\"\necho c")["stdout"] == "a'b\nc\n")
    check("killed by its own signal", R("kill -KILL $$")["exit"] == -9, R("kill -KILL $$"))

    # state across commands
    R("x=1; echo 1 > keep.txt")
    check("files persist, shell variables don't", R('cat keep.txt; echo "[$x]"')["stdout"] == "1\n[]\n")

    # timeouts
    t0 = time.time()
    r = R("echo before; sleep 30", t=2)
    check("timeout: partial output, [timed out], 124",
          r["timed_out"] and r["exit"] == 124 and r["stdout"] == "before\n" and "[timed out]" in r["stderr"], r)
    check("timeout: within bound", time.time() - t0 < 8, time.time() - t0)
    check("usable after a timeout", R("echo again")["stdout"] == "again\n")
    r = R(f"sleep 30 & echo {tag}pipe", t=2)
    check("background holding the pipes times out, as before", r["timed_out"] and f"{tag}pipe" in r["stdout"], r)
    r = R(f"(exec -a {tag}nokill bash -c 'trap \"\" TERM; sleep 30') >/dev/null 2>&1 & echo fine", t=5)
    check("redirected background returns at once", r["stdout"] == "fine\n" and not r["timed_out"], r)
    R(f"pkill -f {tag}nokill")

    # confinement that was already there
    check("network denied", R('python3 -c "import socket; socket.create_connection((\'1.1.1.1\',53),2)"')["exit"] != 0)
    check("writes outside denied", R("touch /Users/Shared/" + tag)["exit"] != 0)
    check("home reads denied", R("ls ~mark/Desktop")["exit"] != 0)
    check("other episode's files denied", R(f"ls {b}")["exit"] != 0)

    # signals: the fix
    background(a, tag + "own")
    r = R(f"pkill -f {tag}own; echo rc=$?")
    time.sleep(.5)
    check("own background process, later command, pkill", r["stdout"] == "rc=0\n" and not alive(tag + "own"), r)
    background(a, tag + "pid")
    pid = subprocess.run(["pgrep", "-f", tag + "pid"], capture_output=True, text=True).stdout.split()[0]
    r = R(f"kill {pid}; echo rc=$?")
    time.sleep(.5)
    check("own background process, later command, kill pid", r["stdout"] == "rc=0\n" and not alive(tag + "pid"), r)
    background(b, tag + "other")
    r = R(f"pkill -f {tag}other; kill -9 -1 2>/dev/null; echo survived")
    time.sleep(.5)
    check("other episode's process survives pkill and kill -1", alive(tag + "other"), r)
    v = subprocess.Popen(["bash", "-c", f"exec -a {tag}harness sleep 60"])
    time.sleep(.3)
    R(f"pkill -f {tag}harness")
    time.sleep(.5)
    check("harness-side process survives pkill", v.poll() is None)
    v.kill()

    # a model that kills its holder (kill -9 -1 above may have); the next command must still work
    R("pkill -f 'python -I'")
    check("works after its holder is killed", R("echo back")["stdout"] == "back\n", R("echo back"))
    background(a, tag + "after")
    r = R(f"pkill -f {tag}after; echo rc=$?")
    time.sleep(.5)
    check("own kill works with the new holder", not alive(tag + "after"), r)

    # cleanup
    hp.cleanup_sandbox(a)                # what the earlier checks left
    background(a, tag + "left")
    holder_pid = [h.proc.pid for k, h in hp._holders.items() if k[0] == str(a.resolve())]
    n = hp.cleanup_sandbox(a)
    time.sleep(.5)
    check("cleanup stops background processes, not counting the holder (bash + sleep = 2)",
          n == 2 and not alive(tag + "left"), n)
    check("cleanup stops the holder", holder_pid and not subprocess.run(
        ["ps", "-p", str(holder_pid[0])], capture_output=True).returncode == 0)
    check("a command after cleanup works (graders)", R("echo graded")["stdout"] == "graded\n")
    hp.cleanup_sandbox(a)
    hp.cleanup_sandbox(b)
    subprocess.run(["pkill", "-f", tag])
    for d in (a, b):
        shutil.rmtree(d, ignore_errors=True)
        shutil.rmtree(str(d) + ".tmp", ignore_errors=True)
    print(f"{'ALL PASSED' if not fails else 'FAILED: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
