"""What the show is (added 2026-12-14).

Joey asked to change the Shorts channel: "random weird stories", "they don't need to be true", "nothing with history".
So the studio can make two kinds of show, set in config.toml:

  [show]
  kind = "fiction"                 # made-up weird stories (since 2026-12-14); "history" = the old TINY HISTORY show
  name = "WEIRD LITTLE STORIES"    # the small logo in every video, the hashtag and the video file names

Fiction uses its own bible, series and story ideas in series/fiction/. The history files stay where they were, so
switching back is one setting. Made-up stories have no fact-check (nothing to check) but must never use real people or
real events and are never presented as true.
"""
from __future__ import annotations

import re

from . import paths

FICTION_DIR = paths.SERIES / "fiction"
HISTORY_NAME = "TINY HISTORY"


def _show(cfg: dict | None = None) -> dict:
    return (cfg or paths.config()).get("show") or {}


def kind(cfg: dict | None = None) -> str:
    return "fiction" if str(_show(cfg).get("kind", "history")).strip().lower() == "fiction" else "history"


def fiction(cfg: dict | None = None) -> bool:
    return kind(cfg) == "fiction"


def logo(cfg: dict | None = None) -> bool:
    """Draw the show's name in the videos? [show] logo = false since 2026-12-14 (Joey: "Hide it in the videos").
    Without the setting the old show keeps its scroll logo."""
    return bool(_show(cfg).get("logo", True))


def name(cfg: dict | None = None) -> str:
    """The on-screen name in capitals: 'WEIRD LITTLE STORIES'."""
    return (str(_show(cfg).get("name") or "").strip() or HISTORY_NAME).upper()


def title_name(cfg: dict | None = None) -> str:
    """'Weird Little Stories' (for file names and descriptions)."""
    return " ".join(w.capitalize() for w in name(cfg).split())


def tag(cfg: dict | None = None) -> str:
    """The brand hashtag: '#weirdlittlestories'."""
    return "#" + re.sub(r"[^a-z0-9]", "", name(cfg).lower())


def episode_kind(e: dict) -> str:
    """The kind of a script or continuity entry. Everything made before 2026-12-14 is history."""
    return "fiction" if str((e or {}).get("kind", "")).lower() == "fiction" else "history"


def same_kind_numbers(c: dict | None = None, cfg: dict | None = None) -> set[int]:
    """Episode numbers of the current kind, from the series memory (continuity) and the Coach's traits."""
    want = kind(cfg)
    c = c if c is not None else (paths.read_json(paths.SERIES / "continuity.json", {}) or {})
    out = {int(e.get("number", 0)) for e in c.get("episodes", []) if episode_kind(e) == want}
    traits = paths.read_json(paths.FEEDBACK / "traits.json", {}) or {}
    out |= {int(n) for n, t in traits.items() if str(n).isdigit() and episode_kind(t or {}) == want}
    return out
