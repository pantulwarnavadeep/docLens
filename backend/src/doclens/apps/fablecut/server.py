"""Run the local FableCut build for live checks, on its own port and data folder.

The server is started from the clone with `node server.js`, bound to 127.0.0.1,
with FABLECUT_DATA_DIR pointing at a test folder so the person's own projects
are never touched. It is stopped when the block ends.
"""

import os
import re
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

import httpx

from doclens.apps.fablecut.sources import open_repo

_SECRET = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)


class ServerError(Exception):
    pass


def without_secrets(env: Mapping[str, str]) -> dict[str, str]:
    """`env` minus anything named like a credential: the app must not see our API keys."""
    return {k: v for k, v in env.items() if not _SECRET.search(k)}


@contextmanager
def running(root: Path, data_dir: Path, port: int, timeout: float = 30.0) -> Iterator[str]:
    """Start FableCut, yield its URL once it answers, then stop it."""
    repo = open_repo(root)
    node = shutil.which("node")
    if node is None:
        raise ServerError("node is not on PATH; FableCut needs Node.js to run")
    if _in_use(port):
        raise ServerError(f"port {port} is already in use; pass another with --port")
    data_dir.mkdir(parents=True, exist_ok=True)
    env = {
        **without_secrets(os.environ),
        "PORT": str(port),
        "HOST": "127.0.0.1",
        "FABLECUT_DATA_DIR": str(data_dir),
    }
    log = (data_dir / "server.log").open("w", encoding="utf-8")
    process = subprocess.Popen(
        [node, "server.js"], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT
    )
    url = f"http://127.0.0.1:{port}/"
    try:
        version = _wait_for(url, process, timeout)
        if version != repo.version:
            raise ServerError(f"the server reports version {version}, the clone {repo.version}")
        yield url
    finally:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(10)
        log.close()


def _in_use(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _wait_for(url: str, process: subprocess.Popen, timeout: float) -> str:
    """The version the running server reports (read-only GET /package.json)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ServerError(f"FableCut exited with code {process.returncode}; see server.log")
        try:
            response = httpx.get(url + "package.json", timeout=2)
            if response.status_code == 200:
                return response.json()["version"]
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    raise ServerError(f"FableCut did not answer at {url} within {timeout:.0f} s")
