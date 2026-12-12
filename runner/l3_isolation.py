"""L3-only storage launch policy for the pinned local engine set.

L1/L2 keep their historical process environment and launch arguments.
The Kitesurf workerd configuration has only static asset and network services;
it configures no persistent disk or durable-object storage. Its launcher
changes cwd to the immutable asset directory, so HOME/XDG/TMP isolation and a
fresh workerd process bound all mutable browser state without editing assets.
"""
from __future__ import annotations

import pathlib
from typing import Any


def policy(engine: str) -> dict[str, Any]:
    method = {
        "chrome": "--user-data-dir",
        "moli": "--profile-dir and --http-cache-dir",
        "lightpanda": "fresh HOME/XDG/cwd and --http-cache-dir; browser storage is process-local",
        "obscura": "--storage-dir",
        "kitesurf": "fresh HOME/XDG/TMP and process-local storage; pinned workerd has no persistent storage service",
    }.get(engine)
    return {"supported": method is not None, "method": method,
            "fresh_process": True, "fresh_home_xdg_tmp": True,
            "working_directory": "immutable launcher asset root" if engine == "kitesurf" else "fresh attempt directory"}


def configure(engine: str, root: pathlib.Path, env: dict[str, str]) -> tuple[list[str], dict[str, Any]]:
    receipt = {**policy(engine), "root": str(root)}
    for key, name in (("HOME", "home"), ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"),
                      ("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"),
                      ("XDG_RUNTIME_DIR", "runtime"), ("TMPDIR", "tmp"), ("TMP", "tmp"), ("TEMP", "tmp")):
        directory = root / name
        directory.mkdir(mode=0o700, exist_ok=True)
        env[key] = str(directory)
    (root / "cache/http").mkdir()
    profile = root / "profile"
    profile.mkdir()
    if engine == "moli":
        args = ["--profile-dir", str(profile), "--http-cache-dir", str(root / "cache/http")]
    elif engine == "obscura":
        args = ["--storage-dir", str(profile)]
    elif engine == "lightpanda":
        args = ["--http-cache-dir", str(root / "cache/http")]
    else:
        args = []  # Chrome's user-data flag is already in its launch command.
    receipt["profile"] = str(profile) if engine in {"chrome", "moli", "obscura"} else None
    receipt["extra_argv"] = args
    return args, receipt


def acquire_port(port: int):
    """Hold a cross-process lease without occupying the engine's TCP socket.

    Keep lock files in place after release: unlinking a leased inode could let
    a third opener bypass a waiter holding the old inode.
    """
    import os
    import tempfile
    directory = pathlib.Path(tempfile.gettempdir()) / "lexbench-l3-port-leases"
    directory.mkdir(mode=0o700, exist_ok=True)
    stream = (directory / f"{port}.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        stream.close()
        raise
    return stream


def owns_listener(pid: int, port: int) -> bool | None:
    """Verify a Linux listener belongs to this engine's process tree."""
    import os
    proc = pathlib.Path("/proc")
    if not (proc / "net/tcp").is_file():
        return None
    inodes = set()
    for name in ("tcp", "tcp6"):
        path = proc / "net" / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines()[1:]:
            fields = line.split()
            if int(fields[1].rsplit(":", 1)[1], 16) == port and fields[3] == "0A":
                inodes.add(f"socket:[{fields[9]}]")
    pending, seen = [pid], set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        try:
            for fd in (proc / str(current) / "fd").iterdir():
                try:
                    if os.readlink(fd) in inodes:
                        return True
                except OSError:
                    pass
            children = proc / str(current) / "task" / str(current) / "children"
            pending.extend(int(child) for child in children.read_text().split())
        except (OSError, ValueError):
            continue
    return False
