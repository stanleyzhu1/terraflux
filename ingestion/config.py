"""Config loader. Reads .env.local then environment."""
from __future__ import annotations

import os
from pathlib import Path


def load_env(env_file: Path | None = None) -> None:
    """Parse KEY=VALUE lines from env_file (default .env.local at project root)
    and set any missing in os.environ. Silently no-op if file is absent."""
    if env_file is None:
        env_file = Path(__file__).resolve().parents[1] / ".env.local"
    if not env_file.exists():
        return
    for raw in env_file.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k, v = k.strip(), v.strip().strip("'").strip('"')
        os.environ.setdefault(k, v)


def required(name: str, hint: str = "") -> str:
    val = os.environ.get(name)
    if not val:
        suffix = f" ({hint})" if hint else ""
        raise RuntimeError(f"Missing required env var: {name}{suffix}")
    return val


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def default_db_path() -> Path:
    return project_root() / "backend" / "data" / "terraflux.sqlite"
