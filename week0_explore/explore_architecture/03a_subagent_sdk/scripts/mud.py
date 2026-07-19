#!/usr/bin/env python3
"""Persistent session manager for a MUD (tbaMUD/CircleMUD-family) over a raw
TCP socket. A background daemon holds the MUD connection open across
separate CLI invocations; each CLI call talks to it over a short-lived Unix
domain socket connection.
"""
import hashlib
import json
import os
import select
import socket
import subprocess
import sys
import threading
import time

HOST = os.environ.get("MUD_HOST", "localhost")
PORT = int(os.environ.get("MUD_PORT", "4000"))
DIR = os.environ.get("MUD_SESSION_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".session"
)
LOG = os.path.join(DIR, "out.log")
PIDFILE = os.path.join(DIR, "daemon.pid")
# AF_UNIX socket paths are capped at ~104 bytes on macOS (vs ~108 on Linux);
# a skill installed several directories deep blows past that easily, so the
# control socket lives in /tmp under a short name hashed from DIR, not in DIR
# itself.
CTL_SOCK = "/tmp/mud-ctl-%s.sock" % hashlib.sha1(DIR.encode()).hexdigest()[:10]


# --------------------------------------------------------------------------
# Daemon: owns the MUD socket, runs until told to stop.
# --------------------------------------------------------------------------
def daemon_main():
    os.makedirs(DIR, exist_ok=True)
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    if os.path.exists(CTL_SOCK):
        os.remove(CTL_SOCK)

    mud_sock = socket.create_connection((HOST, PORT))
    mud_sock.setblocking(False)

    buf = bytearray()  # unread-since-last-read/wait bytes
    lock = threading.Lock()
    state = {"last_byte": time.monotonic(), "connected": True}
    log_f = open(LOG, "wb", buffering=0)

    def reader():
        while True:
            try:
                r, _, _ = select.select([mud_sock], [], [], 0.1)
                if r:
                    data = mud_sock.recv(4096)
                    if not data:
                        break
                    with lock:
                        buf.extend(data)
                        state["last_byte"] = time.monotonic()
                    log_f.write(data)
            except OSError:
                break
        with lock:
            state["connected"] = False
            buf.extend(b"\n[[connection closed by server]]\n")

    threading.Thread(target=reader, daemon=True).start()

    ctl = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    ctl.bind(CTL_SOCK)
    ctl.listen(5)

    def handle(conn):
        try:
            req = json.loads(conn.recv(65536).decode())
            cmd = req.get("cmd")
            if cmd == "send":
                if not state["connected"]:
                    resp = {"ok": False, "error": "connection closed by server"}
                else:
                    mud_sock.sendall((req.get("text", "") + "\r\n").encode())
                    resp = {"ok": True}
            elif cmd == "read":
                with lock:
                    out, buf[:] = bytes(buf), b""
                resp = {"ok": True, "data": out.decode(errors="replace")}
            elif cmd == "wait":
                timeout = req.get("timeout", 5)
                quiet_for = req.get("quiet_for", 1.5)
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    time.sleep(0.1)
                    if time.monotonic() - state["last_byte"] >= quiet_for:
                        break
                with lock:
                    out, buf[:] = bytes(buf), b""
                resp = {"ok": True, "data": out.decode(errors="replace")}
            elif cmd == "status":
                resp = {"ok": True, "connected": state["connected"]}
            elif cmd == "stop":
                conn.sendall((json.dumps({"ok": True}) + "\n").encode())
                conn.close()
                try:
                    os.remove(CTL_SOCK)
                    os.remove(PIDFILE)
                except OSError:
                    pass
                os._exit(0)
            else:
                resp = {"ok": False, "error": f"unknown cmd {cmd!r}"}
            conn.sendall((json.dumps(resp) + "\n").encode())
        except Exception as e:  # keep the daemon alive on a bad request
            try:
                conn.sendall((json.dumps({"ok": False, "error": str(e)}) + "\n").encode())
            except OSError:
                pass
        finally:
            conn.close()

    while True:
        conn, _ = ctl.accept()
        handle(conn)


# --------------------------------------------------------------------------
# CLI client: talks to the daemon over CTL_SOCK.
# --------------------------------------------------------------------------
def rpc(cmd, timeout=5, **kwargs):
    if not os.path.exists(CTL_SOCK):
        print(f"not running; run '{sys.argv[0]} start' first", file=sys.stderr)
        sys.exit(1)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout + 5)
    try:
        s.connect(CTL_SOCK)
    except OSError:
        print("not running (stale socket); run 'stop' then 'start'", file=sys.stderr)
        sys.exit(1)
    s.sendall(json.dumps({"cmd": cmd, "timeout": timeout, **kwargs}).encode())
    s.shutdown(socket.SHUT_WR)
    data = b""
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    s.close()
    return json.loads(data.decode())


def cli_start():
    os.makedirs(DIR, exist_ok=True)
    if os.path.exists(PIDFILE):
        try:
            pid = int(open(PIDFILE).read().strip())
            os.kill(pid, 0)
            print(f"already running (pid {pid})")
            return
        except (OSError, ValueError):
            pass  # stale pidfile
    if os.path.exists(CTL_SOCK):
        os.remove(CTL_SOCK)
    devnull = open(os.devnull, "rb+")
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--daemon"],
        stdin=devnull,
        stdout=devnull,
        stderr=devnull,
        start_new_session=True,
        close_fds=True,
    )
    for _ in range(50):
        if os.path.exists(CTL_SOCK):
            break
        time.sleep(0.1)
    print(f"started, pid {proc.pid}, connecting to {HOST}:{PORT}")


def cli_stop():
    if not os.path.exists(CTL_SOCK):
        print("not running")
        return
    try:
        rpc("stop")
    except SystemExit:
        pass
    print("stopped")


def cli_status():
    if not os.path.exists(CTL_SOCK):
        print("not running")
        return
    resp = rpc("status")
    print("connected" if resp.get("connected") else "daemon alive, MUD connection closed")


def cli_send(text):
    resp = rpc("send", text=text)
    if not resp.get("ok"):
        print(f"error: {resp.get('error')}", file=sys.stderr)
        sys.exit(1)


def cli_read():
    resp = rpc("read")
    print(resp.get("data", ""), end="")


def cli_wait(timeout, quiet_for):
    resp = rpc("wait", timeout=timeout, quiet_for=quiet_for)
    print(resp.get("data", ""), end="")


def cli_tail(n):
    if not os.path.exists(LOG):
        print("not running")
        return
    with open(LOG, "rb") as f:
        lines = f.read().decode(errors="replace").splitlines()
    print("\n".join(lines[-n:]))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--daemon":
        daemon_main()
        return

    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    args = sys.argv[2:]
    if cmd == "start":
        cli_start()
    elif cmd == "stop":
        cli_stop()
    elif cmd == "status":
        cli_status()
    elif cmd == "send":
        cli_send(" ".join(args))
    elif cmd == "read":
        cli_read()
    elif cmd == "wait":
        timeout = float(args[0]) if len(args) > 0 else 5
        quiet_for = float(args[1]) if len(args) > 1 else 1.5
        cli_wait(timeout, quiet_for)
    elif cmd == "tail":
        n = int(args[0]) if args else 40
        cli_tail(n)
    else:
        print(
            f"usage: {sys.argv[0]} {{start|stop|status|send <text>|read|wait [timeout] [quiet_for]|tail [n]}}",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
