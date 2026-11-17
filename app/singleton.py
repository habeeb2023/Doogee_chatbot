"""Make ``python -m app.server`` always replace an older copy of itself on the same port.

Why this exists: on Windows, Python's HTTP server may bind a port that another process is already
listening on, and both then keep running. Requests keep reaching the *old* server, so new code
looks like it "didn't restart". Before binding, we find any previous DOOGEE server on the port,
ask it to shut down, force-stop it if it will not (e.g. a very old version), and refuse to start
if something else we do not recognise owns the port.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time

import requests


def listener_pids(port: int) -> set[int]:
    """PIDs listening on ``port`` (Windows ``netstat``; other systems return an empty set)."""
    if sys.platform != "win32":
        return set()
    try:
        output = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    pids: set[int] = set()
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper() == "TCP" and parts[3].upper() == "LISTENING" and re.search(rf":{port}$", parts[1]):
            if parts[4].isdigit():
                pids.add(int(parts[4]))
    return pids


def _session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False  # local traffic must never go through an HTTP(S) proxy
    return session


def is_doogee_server(host: str, port: int) -> bool:
    try:
        with _session() as session:
            data = session.get(f"http://{host}:{port}/api/health", timeout=2).json()
        return isinstance(data, dict) and data.get("status") == "ok" and "api_version" in data
    except (requests.RequestException, ValueError):
        return False


def _wait_until_free(port: int, seconds: float) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if not (listener_pids(port) - {os.getpid()}):
            return True
        time.sleep(0.3)
    return not (listener_pids(port) - {os.getpid()})


def replace_running_server(host: str, port: int) -> None:
    """Stop any previous DOOGEE server on ``port``. Exits with a clear message if the port stays busy."""
    own = os.getpid()
    if not (listener_pids(port) - {own}):
        return

    if not is_doogee_server(host, port):
        print(f"Port {port} is in use by a program that is not the DOOGEE server. Choose another port with --port.", flush=True)
        raise SystemExit(1)

    print(f"An older DOOGEE server is running on port {port}; replacing it...", flush=True)
    try:  # polite first: newer servers have a localhost-only shutdown endpoint
        with _session() as session:
            session.post(f"http://{host}:{port}/api/shutdown", timeout=3)
    except requests.RequestException:
        pass
    if _wait_until_free(port, 5):
        return

    for pid in listener_pids(port) - {own}:  # older servers have no shutdown endpoint: stop the process tree
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=15)
    if not _wait_until_free(port, 8):
        print(f"Could not free port {port}. Close the old server window, or run: taskkill /F /IM python.exe", flush=True)
        raise SystemExit(1)


def warn_if_shared(port: int) -> None:
    """After binding: Windows would silently let two servers share a port, so say so loudly."""
    others = listener_pids(port) - {os.getpid()}
    if others:
        print(f"WARNING: another process (PID {', '.join(map(str, sorted(others)))}) is also listening on port {port}.", flush=True)
