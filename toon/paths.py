"""Where everything lives, plus settings and small file helpers."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tomllib
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(os.environ.get("TOON_ROOT") or Path(__file__).resolve().parent.parent)
SERIES = ROOT / "series"
EPISODES = ROOT / "episodes"          # working files for every episode (script, audio, shots, previews, review)
OUTPUT = ROOT / "output"              # finished episodes
DATA = ROOT / "data"                  # queue, lock, logs
FEEDBACK = ROOT / "feedback"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DEFAULTS = {
    "video": {"width": 1080, "height": 1920, "fps": 30, "min_seconds": 28, "max_seconds": 60},
    "schedule": {"episodes_per_day": 1, "earliest_hour": 9},
    "writer": {"engine": "claude_cli", "model": "sonnet", "timeout_seconds": 600, "max_calls_per_day": 8},
    "review": {"vision": "claude_cli", "max_repair_rounds": 2},
    "codex": {"enabled": False},
    "limits": {"min_free_disk_gb": 5, "render_workers": 3, "max_attempts": 3, "low_priority": True, "keep_work_days": 14},
    "paid_services": {"enabled": False, "monthly_limit_usd": 0},
    "server": {"port": 8830},
    "tts": {"models_dir": "../videos/tts-models"},
}


def config() -> dict:
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    f = ROOT / "config.toml"
    if f.exists():
        try:
            for k, v in tomllib.loads(f.read_text(encoding="utf-8")).items():
                if isinstance(v, dict):
                    cfg.setdefault(k, {}).update(v)
        except (tomllib.TOMLDecodeError, OSError):
            pass
    if os.environ.get("TOON_PORT"):
        cfg["server"]["port"] = int(os.environ["TOON_PORT"])
    # Codex lives on this PC only; GitHub's machines have the claude command and the CLAUDE_CODE_OAUTH_TOKEN secret
    if cfg.get("codex", {}).get("enabled") and not os.environ.get("GITHUB_ACTIONS"):
        cfg["writer"]["engine"] = "codex_cli"
        if cfg["review"].get("vision") != "off":
            cfg["review"]["vision"] = "codex_cli"
    return cfg


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    """Write through a temp file so a crash never leaves a half-written file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def ffprobe() -> str:
    return shutil.which("ffprobe") or "ffprobe"


def run(cmd: list, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          creationflags=NO_WINDOW, **kw)


def log(name: str = "studio") -> logging.Logger:
    lg = logging.getLogger("toon." + name)
    if not lg.handlers:
        DATA.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(DATA / f"{name}.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
    return lg


def ep_dir(number: int) -> Path:
    return EPISODES / f"ep{number:03d}"


def slugify(text: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in text)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")[:48] or "episode"
