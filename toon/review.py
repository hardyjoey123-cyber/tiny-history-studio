"""The review-and-repair loop: technical checks, frame sampling, a look at the frames, and repairs."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import paths
from .render import caption_box, caption_layout, render_frame, save_png
from .rigs import CAST
from .stage import CAPTION_Y, H, PROP_BOX, SAFE, W, camera_at, hand_at, items_at, poses_at, prop_at, shot_at, to_screen

FRAME_MARGIN = 0.15            # a character the camera is on may lose at most this much of its width off the edge


# ================================================================ technical checks (no drawing needed)
def geometry(tl: dict, t: float) -> dict:
    sh = shot_at(tl, t)
    poses = poses_at(tl, sh, t)
    cam = camera_at(tl, sh, t, poses)
    z = cam[2]
    chars = {}
    for w, p in poses.items():
        rig = CAST[w]
        s = p["scale"]
        fx, fy = to_screen(cam, p["x"], p["y"] - p["lift"])
        hw = rig.half_w * s * z
        top = fy - rig.height * s * z
        face = to_screen(cam, p["x"] + rig.face[0] * s * p["facing"], p["y"] - p["lift"] + rig.face[1] * s)
        chars[w] = {"box": (fx - hw, top, fx + hw, fy), "face": face, "face_r": (rig.eye_gap + rig.eye_r) * s * z,
                    "speaking": p["speaking"], "carried": bool(p["special"].get("carried"))}
    return {"shot": sh, "cam": cam, "chars": chars}



# ================================================================ captions placed clear of faces and the action (2026-11-29)
CAPTION_SPOTS = (CAPTION_Y, 1300, 1140, 760)    # baselines to try, best first: low (under the feet), then higher up


# where the action is on a prop, as shares of its height from the top (default: the bottom, where a hull or wheels touch
# down). Machines work higher up (2026-11-30): the letters on set type, the platen and bed of a press, the page on a desk.
FOCUS = {"type_line": (0.0, 0.35), "printing_press": (0.55, 0.9), "scribe_desk": (0.0, 0.45), "lever": (0.0, 0.8),
         "control_panel": (0.2, 0.7)}


def protected(tl: dict, t: float, g: dict | None = None) -> list[tuple[tuple, float]]:
    """Screen boxes a caption must not cover at time t, with a weight: every face (3), an item in the air or in a hand that
    is just being used (2), a prop that is moving or that the camera is on (1), and the hook / label / comparison overlays (2)."""
    from . import hscenes
    g = g or geometry(tl, t)
    sh, cam = g["shot"], g["cam"]
    z = cam[2]
    out = []
    for w, c in g["chars"].items():
        fx, fy = c["face"]
        r = max(40.0, c["face_r"] * 1.25)
        out.append(((fx - r, fy - r * 1.9, fx + r, fy + r * 0.9), 8.0))     # a covered face (and hat) is the worst case
    for it in items_at(sh, t):
        if it.get("who"):
            c = g["chars"].get(it["who"])
            recent = any(k["id"] == it["id"] and 0 <= t - k["t"] <= 2.0 for k in sh.get("items") or [])
            if c and recent:                                             # the hands while they use the thing
                x0, y0, x1, y1 = c["box"]
                out.append(((x0, y0 + (y1 - y0) * 0.2, x1, y0 + (y1 - y0) * 0.7), 2.0))
        else:
            ix, iy = to_screen(cam, it["x"], it["y"])
            out.append(((ix - 80 * z, iy - 120 * z, ix + 80 * z, iy + 20 * z), 2.0))
    on = next((k["on"] for k in reversed(sh["cam"]) if k["t"] <= t), "all")
    indoor = sh["scene"].get("type") == "indoor"
    for pid, pr in (sh.get("props") or {}).items():
        moving = any(k["t"] - 0.2 <= t <= k["t"] + k["dur"] + 0.3 for k in pr["keys"])
        if not (moving or (on != "all" and "@" + pid in on)):
            continue
        spec = next((p for p in sh["scene"].get("props") or [] if p.get("id") == pid), None)
        ps = prop_at(sh, pid, t)
        if spec is None or ps is None:
            continue
        _, gy, sc, _ = hscenes.prop_pos(spec, indoor)
        hw, ht = PROP_BOX.get(spec["kind"], (150, 300))
        x0, y0 = to_screen(cam, ps["x"] - hw * sc, gy - ps["air"] - ht * sc)
        x1, y1 = to_screen(cam, ps["x"] + hw * sc, gy - ps["air"])
        fa, fb = FOCUS.get(spec["kind"], (0.62, 1.0))                    # the part that explains the story
        fy0, fy1 = y0 + (y1 - y0) * fa, y0 + (y1 - y0) * fb
        if spec["kind"] not in FOCUS:                                    # a machine's legs and bench may carry a caption
            out.append(((x0, y0, x1, y1), 0.5))
        out.append(((x0, fy0, x1, fy1), 2.0))
    if t < 2.4 and tl.get("hook"):
        out.append(((80, 280, 1000, 580), 2.0))
    if sh.get("label") and t - sh["t0"] < 2.8:
        out.append(((140, 405, 940, 510), 2.0))
    for ov in sh.get("overlays") or []:
        if ov["kind"] == "document":                                      # a full-screen close-up: nothing to dodge
            continue
        end = ov.get("until") if ov.get("until") is not None else ov["t"] + ov.get("dur", 2.5)
        if ov["t"] <= t < end:
            if ov["kind"] == "callout":                                  # a price or year sits where the script put it
                y = float(ov.get("y", 600 if ov.get("style", "price") == "price" else 330))
                out.append(((80, y - 160, 960, y + 190), 2.0))
            else:
                out.append(((80, 255, 960, 635), 2.0))
    return out


def _overlap(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, w) * max(0.0, h)


def place_captions(tl: dict) -> list[dict]:
    """Choose, line by line, the caption height that covers the least of what matters (faces first). A line keeps the
    normal low spot whenever it is clear, so captions only move when they would cover a face, a hand at work or a
    moving prop. Changes tl in place; returns what moved."""
    moved = []
    for ln in tl["lines"]:
        if ln.get("cap_fixed"):
            continue
        cost = {y: 0.0 for y in CAPTION_SPOTS}
        for ch in ln["chunks"]:
            t = ch["t0"] + 0.02
            while t < ch["t1"]:
                prot = protected(tl, t)
                for y in CAPTION_SPOTS:
                    b = caption_box({**ln, "cap_y": y}, ch)
                    cost[y] += sum(_overlap(b, p) * wgt for p, wgt in prot)
                t += 0.25
        best = CAPTION_Y if cost[CAPTION_Y] == 0 else \
            min(CAPTION_SPOTS, key=lambda y: cost[y] * (1 + 0.15 * CAPTION_SPOTS.index(y)) + CAPTION_SPOTS.index(y))
        if best != ln.get("cap_y", CAPTION_Y):
            moved.append({"line": ln["i"] + 1, "from": ln.get("cap_y", CAPTION_Y), "to": best})
        ln["cap_y"] = best
    return moved


def _ui_font() -> str:
    """Segoe UI Bold on Windows; the bundled Lilita One elsewhere (GitHub's Linux machines)."""
    import os
    w = r"C:\Windows\Fonts\segoeuib.ttf"
    return w if os.path.exists(w) else str(paths.ROOT / "assets" / "fonts" / "LilitaOne-Regular.ttf")


def tech_checks(tl: dict, cfg: dict) -> list[dict]:
    """Every problem found by measuring the timeline. Each issue names the shot and a suggested repair."""
    issues: list[dict] = []
    fps = tl["fps"]
    dur = tl["duration"]
    v = cfg["video"]
    if dur < v["min_seconds"]:
        issues.append({"kind": "duration", "shot": None, "detail": f"episode is {dur:.1f}s, shorter than {v['min_seconds']}s", "fix": "longer"})
    if dur > v["max_seconds"]:
        issues.append({"kind": "duration", "shot": None, "detail": f"episode is {dur:.1f}s, longer than {v['max_seconds']}s", "fix": "shorter"})
    seen = set()

    def add(kind, sh, detail, fix, t):
        k = (kind, sh["id"])
        if k in seen:
            return
        seen.add(k)
        issues.append({"kind": kind, "shot": sh["id"], "t": round(t, 2), "detail": detail, "fix": fix})

    t = 0.05
    while t < tl["end"]["t0"]:
        g = geometry(tl, t)
        sh = g["shot"]
        on_keys = [k for k in sh["cam"] if k["t"] <= t] or sh["cam"][:1]
        on = on_keys[-1]["on"]
        in_transit = on_keys[-1]["t"] <= t < on_keys[-1]["t"] + on_keys[-1]["ease"]
        cut3d = None
        if not in_transit and _is_3d(sh):                 # 2026-12-19: 3D bodies are measured in 3D; the 2D drawings
            from .framecheck import cuts_at               # reported slices that were not there, and the 'fix' moved
            cut3d = {c_["what"] for c_ in cuts_at(tl, sh, t) if c_["kind"] == "person"}   # the camera for nothing
        for w, c in ({} if in_transit else g["chars"]).items():
            x0, y0, x1, y1 = c["box"]
            width = x1 - x0
            inside = max(0.0, min(x1, W) - max(x0, 0))
            focus = on == "all" or w in on
            moving = _moving(sh, w, t)
            if cut3d is not None:
                if w in cut3d and not moving:
                    add("out_of_frame" if focus else "edge_slice", sh, f"{w} is "
                        + ("partly outside the frame" if focus else "cut in half by the frame edge") + f" at {t:.1f}s",
                        "zoom_out" if focus else "zoom_in", t)
            elif focus and not moving and not c["carried"] and width > 0 and inside / width < 1 - FRAME_MARGIN:
                add("out_of_frame", sh, f"{w} is partly outside the frame at {t:.1f}s", "zoom_out", t)
            elif not focus and not moving and width > 0 and 0.2 < inside / width < 0.8:
                add("edge_slice", sh, f"{w} is cut in half by the frame edge at {t:.1f}s", "zoom_in", t)
            fx, fy = c["face"]
            started = next((ln["t0"] for ln in tl["lines"] if ln["who"] == w and ln["t0"] <= t < ln["t1"]), t)
            if c["speaking"] and focus and t - started > 0.3 and not (0 <= fx <= W and 0 <= fy <= H):
                add("speaker_hidden", sh, f"{w} is talking but their face is off screen at {t:.1f}s", "zoom_out", t)
        for ln in tl["lines"]:
            if ln["t0"] <= t < ln["t1"]:
                for ch in ln["chunks"]:
                    if ch["t0"] <= t < ch["t1"] + 0.12:
                        bx0, by0, bx1, by1 = caption_box(ln, ch)
                        if bx0 < SAFE[0] - 2 or bx1 > SAFE[2] + 2 or by0 < SAFE[1] or by1 > SAFE[3]:
                            add("caption_bounds", sh, f"caption '{ch['text']}' leaves the safe area", "none", t)
                        f, _ = caption_layout(ch["text"])
                        if f.getSize() < 46:
                            add("caption_small", sh, f"caption '{ch['text']}' is too long to print large", "none", t)
                        for who, sp in g["chars"].items():                 # every face (the narrator has none)
                            fx, fy = sp["face"]
                            r = sp["face_r"] * 0.8
                            if bx0 - r < fx < bx1 + r and by0 - r * 0.6 < fy < by1 + r * 0.3:
                                add("caption_on_face", sh, f"caption covers {who}'s face at {t:.1f}s", "zoom_out", t)
                        n_w = len(ch["text"].split())                # 5 short words is one quick phrase joined
                        if n_w > 5 or (n_w == 5 and len(ch["text"]) > 25):   # so it does not flash by (2026-12-19)
                            add("caption_long", sh, f"caption '{ch['text']}' is too long to read at a glance", "none", t)
                        break
        t += 0.2
    # nobody standing on top of anybody else
    for sh in tl["shots"]:
        mid = (sh["t0"] + sh["t1"]) / 2
        ps = poses_at(tl, sh, mid)
        ws = sorted(ps, key=lambda w: ps[w]["x"])
        for a, b in zip(ws, ws[1:]):
            from .stage import min_gap
            if ps[b]["x"] - ps[a]["x"] < 0.8 * min_gap(a, b) and not (_moving(sh, a, mid) or _moving(sh, b, mid)):
                add("crowding", sh, f"{a} and {b} stand on top of each other", "none", mid)
    # captions on screen long enough to read
    for ln in tl["lines"]:
        for ch in ln["chunks"]:
            if ch["t1"] - ch["t0"] < 0.22 and len(ch["text"]) > 6:
                sh = shot_at(tl, ch["t0"])
                add("caption_fast", sh, f"caption '{ch['text']}' is on screen for only {ch['t1'] - ch['t0']:.2f}s", "slower", ch["t0"])
    # shots that sit still too long: no camera change and nobody changing pose or moving for 4.5 s
    for sh in tl["shots"]:
        if sh.get("screen"):                                             # date cards and maps animate on their own
            continue
        ev = [sh["t0"], sh["t1"]] + [k["t"] for k in sh["cam"]]
        for ch in sh["chars"].values():
            ev += [k["t"] for k in ch["keys"] if k["k"] in ("expr", "gesture", "move", "do", "facing")]
        ev += [k["t"] for k in sh.get("hand") or []]
        ev = sorted(e for e in ev if sh["t0"] <= e <= sh["t1"])
        gaps = [b - a for a, b in zip(ev, ev[1:])]
        for pr in (sh.get("props") or {}).values():
            ev += [k["t"] for k in pr["keys"]]
        if sh.get("photo"):
            ev.append(sh["photo"]["t"])
        ev = sorted(e for e in ev if sh["t0"] <= e <= sh["t1"])
        gaps = [b - a for a, b in zip(ev, ev[1:])]
        if gaps and max(gaps) > 4.5 and sh.get("move", "none") == "none":
            # reported, not 'fixed' with zooms: camera moves are no substitute for acting (Joey, 2026-11-28)
            add("static", sh, f"nobody acts for {max(gaps):.1f}s: give the characters something to do", "none", sh["t0"])
    issues += story_checks(tl)
    # speech and timing
    for a, b in zip(tl["lines"], tl["lines"][1:]):
        if b["t0"] < a["t1"] - 0.01:
            issues.append({"kind": "timing", "shot": None, "detail": f"lines {a['i'] + 1} and {b['i'] + 1} overlap", "fix": "none"})
    for ln in tl["lines"]:
        if not ln.get("env") or max(ln["env"]) < 0.2:
            issues.append({"kind": "silent_line", "shot": None, "line": ln["i"], "detail": f"line {ln['i'] + 1} ({ln['who']}) has no sound",
                           "fix": "revoice"})
    # props: anything held must be held by someone on stage
    for sh in tl["shots"]:
        for k in sh.get("items") or []:
            if k.get("who"):
                if not poses_at(tl, sh, min(k["t"] + 0.05, sh["t1"] - 0.01)).get(k["who"]):
                    add("prop", sh, f"the {k['kind']} is given to {k['who']}, who is not on screen", "none", k["t"])
    return issues


PHYSICAL_KEYS = ("gesture", "do", "move", "hold")


def _physical_times(sh: dict) -> list[float]:
    """Moments in a shot when something is physically done: gestures, one-shots, walks (not slides), things in hands,
    props moving or changing, items, effects, the photo click and comparison bars."""
    ts = []
    for ch in sh["chars"].values():
        for k in ch["keys"]:
            if k["k"] in PHYSICAL_KEYS and not (k["k"] == "move" and k.get("mode") == "slide") and k.get("v") != "rest":
                ts.append(k["t"])
    for pr in (sh.get("props") or {}).values():
        ts += [k["t"] for k in pr["keys"]]
    ts += [k["t"] for k in sh.get("items") or []] + [e[0] for e in sh.get("effects") or []]
    ts += [o["t"] for o in sh.get("overlays") or []] + ([sh["photo"]["t"]] if sh.get("photo") else [])
    return sorted(ts)


def framing_of(tl: dict, sh: dict, t: float) -> str:
    """wide / medium / close / object, from where the camera really is at time t."""
    on = next((k["on"] for k in reversed(sh["cam"]) if k["t"] <= t), "all")
    if on != "all" and any(str(w).startswith("@") for w in on) and not any(w in sh["chars"] for w in on):
        return "object"
    z = camera_at(tl, sh, t, poses_at(tl, sh, t))[2]
    return "close" if z >= 1.7 else ("medium" if z >= 1.15 else "wide")


def story_checks(tl: dict) -> list[dict]:
    """The storytelling checks that can be measured on the timeline (2026-11-29 brief): the first second shows action,
    every narration line is performed, the subject is big enough for a phone, shots change when the story does."""
    issues = []
    first = tl["shots"][0]
    if first.get("screen"):
        issues.append({"kind": "slow_open", "shot": first["id"], "detail": "the episode opens on a map or card, not on action", "fix": "none"})
    elif not [x for x in _physical_times(first) if x <= 0.8]:
        issues.append({"kind": "slow_open", "shot": first["id"], "t": 0.0,
                       "detail": "nothing is physically done in the first 0.8 s (only a still picture under the hook)", "fix": "act_now"})
    for ln in tl["lines"]:
        sh = shot_at(tl, ln["t0"] + 0.01)
        if sh.get("screen"):
            continue
        if not [x for x in _physical_times(sh) if ln["t0"] - 0.5 <= x <= ln["t1"]]:
            issues.append({"kind": "no_action", "shot": sh["id"], "t": ln["t0"], "line": ln["i"],
                           "detail": f"line {ln['i'] + 1} ('{ln['text'][:50]}') has no physical action on screen", "fix": "none"})
        mid = (ln["t0"] + ln["t1"]) / 2
        g = geometry(tl, mid)
        on = next((k["on"] for k in reversed(g["shot"]["cam"]) if k["t"] <= mid), "all")
        focus = [c for w, c in g["chars"].items() if (on == "all" or w in on) and not c["carried"]]
        if focus and not (on != "all" and any(str(w).startswith("@") for w in on)):
            tallest = max(c["box"][3] - c["box"][1] for c in focus) / H
            wide = framing_of(tl, g["shot"], mid) == "wide"
            if tallest < (0.2 if wide else 0.27):
                issues.append({"kind": "too_small", "shot": g["shot"]["id"], "t": round(mid, 2),
                               "detail": f"the main person fills only {tallest:.0%} of the screen height during line {ln['i'] + 1}",
                               "fix": "zoom_in"})
    sizes = []
    for sh in tl["shots"]:
        if sh.get("screen"):
            continue
        sizes.append((sh["id"], framing_of(tl, sh, (sh["t0"] + sh["t1"]) / 2)))
        cams = {json.dumps(k["on"]) + str(k.get("zoom")) for k in sh["cam"]}
        # fast pace (2026-12-08 Shorts research): no unchanged picture over 4.5 s, and over 2.5 s in the first 10 s
        if sh["t1"] - sh["t0"] > (2.5 if sh["t0"] < 10.0 else 4.5) and len(cams) == 1:
            issues.append({"kind": "long_shot", "shot": sh["id"], "t": sh["t0"],
                           "detail": f"one unchanged picture for {sh['t1'] - sh['t0']:.1f}s", "fix": "punch"})
    run = 1
    for (a, fa), (b, fb) in zip(sizes, sizes[1:]):
        run = run + 1 if fa == fb else 1
        if run == 4:
            issues.append({"kind": "same_framing", "shot": b, "detail": f"four {fa} shots in a row", "fix": "none"})
    if sizes and not any(f in ("close", "object") for _, f in sizes):
        issues.append({"kind": "no_closeup", "shot": None, "detail": "no close-up or object shot anywhere", "fix": "none"})
    return issues


def _moving(sh, who, t):
    for k in sh["chars"].get(who, {}).get("keys", []):
        if k["k"] == "move" and k["t"] - 0.1 <= t <= k["t"] + k["dur"] + 0.15:
            return True
        if k["k"] == "do" and k["v"] in ("faint", "spin", "flinch", "jump") and k["t"] <= t <= k["t"] + k["dur"]:
            return True
    return False


# ================================================================ choosing and drawing review frames
def review_times(tl: dict) -> list[tuple[float, str]]:
    out = []
    for sh in tl["shots"]:
        a, b = sh["t0"], min(sh["t1"], tl["end"]["t0"] - 0.05)
        if b - a < 0.3:
            continue
        sid = sh["id"]
        out.append((a + 0.32, f"{sid} opening"))
        keys = []
        for w, ch in sh["chars"].items():
            keys += [(k["t"], f"{sid} {w} {k['v']}") for k in ch["keys"] if k["k"] in ("expr", "gesture") and a + 0.5 < k["t"] < b - 0.5]
        for k in sh["cam"][1:]:
            keys.append((k["t"] + max(0.15, k["ease"]), f"{sid} camera change"))
        keys.sort()
        step = max(1, len(keys) // 3)
        for tk, label in keys[::step][:3]:
            out.append((tk + 0.3, label))
        best = None
        for ln in tl["lines"]:
            if a <= ln["t0"] < b:
                for ch in ln["chunks"]:
                    if best is None or len(ch["text"]) > len(best[1]):
                        best = ((ch["t0"] + ch["t1"]) / 2, ch["text"])
        if best:
            out.append((best[0], f"{sid} longest caption"))
        out.append((b - 0.12, f"{sid} ending"))
    out.append((tl["end"]["t0"] + 1.0, "end card"))
    out.append((0.0, f"{tl['shots'][0]['id']} first frame"))          # what a viewer sees before deciding to swipe
    out.sort()
    dedup = []
    for t, lab in out:
        if not dedup or t - dedup[-1][0] > 0.25:
            dedup.append((t, lab))
    return dedup


def review_frames(tl: dict, out_dir: Path, video: Path | None = None) -> list[dict]:
    """Half-size frames at the review moments. With `video` (the 3D look, 2026-12-14) they are taken from that preview
    video instead of being drawn again (a 3D frame takes Blender several seconds)."""
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    import numpy as np
    for i, (t, label) in enumerate(review_times(tl)):
        a = None
        if video is not None:
            from .package import video_frame
            fr = video_frame(video, min(t, tl["duration"] - 0.05), 540, 960)
            if fr is not None:
                a = np.concatenate([fr[..., ::-1], np.full(fr.shape[:2] + (1,), 255, np.uint8)], axis=2)   # RGB -> BGRA
        if a is None:
            a = render_frame(tl, t, 0.5)
        g = a[::6, ::6, :3].astype(np.float32)
        name = f"f{i:02d}.jpg"
        save_png(a, out_dir / name, quality=88)
        frames.append({"file": name, "t": round(t, 2), "label": label, "std": round(float(g.std()), 1)})
    sheets = contact_sheets(out_dir, frames)
    (out_dir / "frames.json").write_text(json.dumps({"frames": frames, "sheets": sheets}, indent=1), encoding="utf-8")
    return frames


def contact_sheets(out_dir: Path, frames: list[dict], per: int = 12) -> list[str]:
    from PIL import Image, ImageDraw, ImageFont
    try:
        fnt = ImageFont.truetype(_ui_font(), 22)
    except OSError:
        fnt = ImageFont.load_default()
    names = []
    for s in range(0, len(frames), per):
        group = frames[s:s + per]
        cw, chh = 270, 480
        sheet = Image.new("RGB", (cw * 4, (chh + 34) * ((len(group) + 3) // 4)), (30, 30, 40))
        d = ImageDraw.Draw(sheet)
        for i, f in enumerate(group):
            im = Image.open(out_dir / f["file"]).resize((cw, chh))
            x, y = (i % 4) * cw, (i // 4) * (chh + 34)
            sheet.paste(im, (x, y + 34))
            d.text((x + 6, y + 5), f"#{s + i + 1} {f['t']:.1f}s {f['label']}"[:28], fill=(255, 230, 120), font=fnt)
        name = f"sheet{s // per + 1}.jpg"
        sheet.save(out_dir / name, quality=86)
        names.append(name)
    return names


# ================================================================ looking at the frames (claude command, optional)
VISION_SCHEMA = {
    "type": "object",
    "properties": {
        "looked_at_images": {"type": "boolean"},
        "score": {"type": "integer", "minimum": 1, "maximum": 10},
        "summary": {"type": "string"},
        "checklist": {"type": "object", "properties": {k: {"type": "object", "properties": {
            "pass": {"type": "boolean"}, "note": {"type": "string"}, "shots": {"type": "array", "items": {"type": "string"}}},
            "required": ["pass", "note", "shots"]} for k in ("first_frame_action", "opening_reason_to_stay", "animation_matches_narration",
                                                          "actions_visible", "captions_readable", "scenes_move_story", "ending_payoff")},
            "required": ["first_frame_action", "opening_reason_to_stay", "animation_matches_narration", "actions_visible",
                         "captions_readable", "scenes_move_story", "ending_payoff"]},
        "issues": {"type": "array", "items": {"type": "object", "properties": {
            "frame": {"type": "integer"}, "shot": {"type": "string"},
            "kind": {"type": "string", "enum": ["out_of_frame", "caption_overlap", "inconsistent_character", "prop_wrong", "unreadable_text",
                                                 "blank", "composition", "static", "timing", "other"]},
            "detail": {"type": "string"},
            "fix": {"type": "string", "enum": ["zoom_out", "zoom_in", "hold_longer", "punch", "none"]}},
            "required": ["frame", "shot", "kind", "detail", "fix"]}}},
    "required": ["looked_at_images", "score", "summary", "checklist", "issues"],
}
CHECKLIST = {                                   # the seven questions every finished video must pass (Joey's brief, 2026-11-29)
    "first_frame_action": "Does the first frame show meaningful action?",
    "opening_reason_to_stay": "Does the opening sentence give viewers a reason to stay?",
    "animation_matches_narration": "Does the animation match the narration?",
    "actions_visible": "Are important actions physically performed and easy to see?",
    "captions_readable": "Are captions readable and correctly timed?",
    "scenes_move_story": "Does each scene move the story forward?",
    "ending_payoff": "Does the ending deliver the opening's promised payoff?",
}
VISION_PROMPT = """You are the animation supervisor for TINY HISTORY, a 2D history cartoon. Use the Read tool to open EVERY image listed below, then judge them.
- reference.png: the style sheet (pale egg-shaped faces with small dark eyes and thick brows, chunky outlined bodies in period costume,
  painterly backgrounds with stylised clouds, Lilita One captions).
- sheet*.jpg: frames from a new episode, each labelled '#number time shot-id what'. Shot ids are the text before the first space.
Check: people cut off by the frame edge (entering or leaving is fine), captions overlapping each other, a face or the key action,
people or scenes that break the style, props or costumes in the wrong place or obviously wrong for the period, text you cannot read,
blank or broken frames, poor composition (the important person or object too small to understand on a phone, lost in empty
ground or sky), shots where nobody is doing anything, the opening (does the first frame already show action?), and the
ending (is the final action readable?).
Normal film grammar is fine: in a close-up a neighbour may be partly visible at the edge (report it only if their FACE is sliced),
people may overlap in depth (report it only if a face is covered). Map cards have no people on purpose. Intentional devices:
a sepia freeze-frame with a white border is a photograph; a dark panel with two bars is a comparison graphic; big yellow words
at the top in the first seconds are the hook; a small logo and one yellow line ('FOLLOW FOR MORE', a short question for the comments, or 'PART 2 NEXT') over the last
moment are the ending.
THEN ANSWER THE CHECKLIST ('checklist'), one entry each, pass true/false, a short note and the shot ids involved:
- first_frame_action: does the very first frame (#1, 0.0s) already show a character or object doing something relevant?
- opening_reason_to_stay: does narration line 1 create curiosity at once, and does the opening picture show what it says?
- animation_matches_narration: in each frame, is the picture showing what the narration says at that time?
- actions_visible: are the described actions physically performed (anticipation, movement, contact, result) and big enough
  to see on a phone? Camera moves or a person sliding across the floor do not count as performing an action.
- captions_readable: short phrases, clear of faces, key actions and the bottom/right app buttons, matching the narration.
- scenes_move_story: does every shot add something new (cause and effect), with no shot that only repeats or pads?
- ending_payoff: do the last frames and line answer the central question or call back to the opening?
Judge only what the frames and the narration below show. Fail an item only for a real, visible problem.
For "shot" give exactly one of these shot ids: __SHOTS__.
Only report real problems you can see. If everything is fine, return an empty issue list. Set looked_at_images to true only if you opened the images.
Answer with the JSON object only."""


def vision_prompt(shot_ids, cfg: dict) -> tuple[str, bool]:
    """The reviewer's instructions for this show and look, and whether the 2D style sheet goes with them."""
    prompt = VISION_PROMPT.replace("__SHOTS__", ", ".join(shot_ids) or "the first word of the label")
    from . import scene3d, show
    if show.fiction():                                      # 2026-12-14: made-up weird stories set in today's world
        prompt = (prompt.replace("TINY HISTORY, a 2D history cartoon", f"{show.name()}, a 2D cartoon of made-up weird stories")
                  .replace("chunky outlined bodies in period costume", "chunky outlined bodies")
                  .replace("obviously wrong for the period", "obviously wrong for a story set in today's world"))
    if not scene3d.enabled(cfg):
        return prompt, True
    # 2026-12-19: the 3D look was judged against the old 2D style sheet ("unlike the 2D outlined characters in the
    # reference"), so every episode "broke the style". 3D episodes are described in words and get no style sheet.
    prompt = re.sub(r"- reference\.png: the style sheet \(.*?captions\)\.\n",
                    "- The look (there is no style sheet): rounded blocky 3D people and animals (the animals stand, act and "
                    "dress like people), bright toy-like 3D towns, rooms and parks, white captions. This look is intended.\n",
                    prompt, flags=re.S)
    prompt = prompt.replace(", a 2D cartoon", ", a 3D cartoon").replace("a 2D history cartoon", "a 3D history cartoon")
    return prompt, False


def _is_3d(sh: dict) -> bool:
    from . import scene3d, stage
    try:
        return bool(stage._framer3d(sh)) and scene3d.is_3d_shot(sh)
    except Exception:                                    # no 3D settings readable: judge it as 2D, as before
        return False


def story_brief(script: dict, tl: dict) -> str:
    """What the reviewer needs to judge the checklist: the question, the promised payoff and the narration with times."""
    out = []
    if script.get("question"):
        out.append(f"Central question: {script['question']}")
    if script.get("payoff"):
        out.append(f"Promised payoff: {script['payoff']}")
    out.append("Narration (start-end seconds, shot id):")
    for ln in tl["lines"]:
        sh = shot_at(tl, ln["t0"] + 0.01)
        out.append(f"  {ln['t0']:.1f}-{ln['t1']:.1f}s [{sh['id']}] {ln['text']}")
    return "\n".join(out)


def checklist_failures(vision: dict) -> dict:
    """{item: {note, shots}} for every checklist question the reviewer answered 'no'."""
    cl = vision.get("checklist") if vision.get("done") else None
    return {k: v for k, v in (cl or {}).items() if isinstance(v, dict) and v.get("pass") is False}


def vision_review(review_dir: Path, sheets: list[str], cfg: dict, budget, shot_ids: list[str] = (), story: str = "") -> dict:
    """Ask the selected subscription CLI to look at the contact sheets."""
    engine = cfg["review"].get("vision", "off")
    if engine not in ("claude_cli", "codex_cli"):
        return {"done": False, "reason": "visual review is switched off in config.toml"}
    exe = claude_exe() if engine == "claude_cli" else None
    if engine == "claude_cli" and not exe:
        return {"done": False, "reason": "the claude command was not found"}
    if not budget():
        return {"done": False, "reason": "the daily limit of AI calls was reached"}
    if not sheets:
        return {"done": False, "reason": "no review images were supplied"}
    prompt, use_ref = vision_prompt(shot_ids, cfg)
    ref = paths.SERIES / "reference" / "reference.png"
    if use_ref and ref.exists():
        shutil.copy(ref, review_dir / "reference.png")
    files = (["reference.png"] if use_ref and ref.exists() else []) + sheets
    prompt = prompt + \
        (("\n\nTHE STORY\n" + story) if story else "") + "\n\nImages (in the current folder): " + ", ".join(files)
    if engine == "codex_cli":
        from . import codex_cli
        prompt = prompt.replace("Use the Read tool to open EVERY image listed below, then judge them.",
                                "Inspect EVERY attached image, then judge them.")
        prompt = prompt.replace("Images (in the current folder):", "Attached images in order:")
        try:
            out = codex_cli.call("You are the visual reviewer for Cartoon Studio.", prompt, cfg,
                                 images=[review_dir / f for f in files], schema=VISION_SCHEMA)
        except RuntimeError as e:
            return {"done": False, "reason": str(e)}
        if not out.get("looked_at_images"):
            return {"done": False, "reason": "the reviewer did not inspect the images", "raw": out}
        return {"done": True, **out, "provider": "Codex"}
    cmd = [exe, "-p", "--output-format", "json", "--model", cfg["writer"].get("model", "sonnet"), "--safe-mode", "--strict-mcp-config",
           "--no-session-persistence", "--tools", "Read", "--allowedTools", "Read", "--json-schema", json.dumps(VISION_SCHEMA)]
    try:
        out = _claude(cmd, prompt, review_dir, cfg)
    except RuntimeError as e:
        return {"done": False, "reason": str(e)}
    if not out.get("looked_at_images"):
        return {"done": False, "reason": "the reviewer did not open the images", "raw": out}
    return {"done": True, **out}


def claude_exe() -> str | None:
    p = os.environ.get("TOON_CLAUDE") or shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")
    return p if p and Path(p).exists() else None


def _claude(cmd: list, prompt: str, cwd: Path, cfg: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    try:
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=str(cwd), env=env, encoding="utf-8", errors="replace",
                           timeout=int(cfg["writer"].get("timeout_seconds", 600)), creationflags=paths.NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise RuntimeError("the claude command took too long")
    except OSError as e:
        raise RuntimeError(f"the claude command could not start: {e}")
    try:
        res = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError("no answer from the claude command (offline or signed out?): " + (p.stderr or p.stdout)[-200:])
    if res.get("is_error"):
        raise RuntimeError("claude: " + str(res.get("result"))[:200])
    ans = res.get("structured_output")
    if ans is None:
        m = re.search(r"\{.*\}", str(res.get("result")), re.S)
        if not m:
            raise RuntimeError("the claude command answered, but not with JSON")
        ans = json.loads(m.group(0))
    return ans


# ================================================================ repairs
def match_shot(name, shot_ids: list[str]):
    """The reviewer may write 'the-hand camera change'; find the real shot id inside it."""
    if not name:
        return None
    name = str(name).strip().lower()
    for sid in sorted(shot_ids, key=len, reverse=True):
        if name == sid.lower() or name.startswith(sid.lower() + " ") or name.startswith(sid.lower()):
            return sid
    return None


def plan_repairs(issues: list[dict], tune: dict, shot_ids: list[str] | None = None) -> tuple[dict, list[str], bool]:
    """Turn issues into changes to the tune settings. Returns (new tune, what was changed, voices must be redone).
    Each shot gets at most one camera change per round; 'show more' beats 'move closer' when both are asked for."""
    tune = json.loads(json.dumps(tune or {}))
    shots = tune.setdefault("shots", {})
    done, revoice = [], False
    if shot_ids is not None:
        for it in issues:
            it["shot"] = match_shot(it.get("shot"), shot_ids)
    wants: dict = {}
    for it in issues:
        if it.get("shot") and it.get("fix") in ("zoom_out", "zoom_in"):
            wants.setdefault(it["shot"], set()).add(it["fix"])
    picked = {sid: ("zoom_out" if "zoom_out" in w else "zoom_in") for sid, w in wants.items()}
    used = set()
    for it in issues:
        fix, sid = it.get("fix"), it.get("shot")
        if fix in ("zoom_out", "zoom_in"):
            if not sid or picked.get(sid) != fix or (sid, "zoom") in used:
                continue
            used.add((sid, "zoom"))
        s = shots.setdefault(sid, {}) if sid else None
        if fix == "zoom_out" and s is not None and s.get("zoom_k", 1.0) > 0.86:
            s["zoom_k"] = round(s.get("zoom_k", 1.0) * 0.88, 3)
            done.append(f"{sid}: camera pulled back ({it['kind']})")
        elif fix == "zoom_in" and s is not None and s.get("zoom_k", 1.0) < 1.25:
            s["zoom_k"] = round(s.get("zoom_k", 1.0) * 1.1, 3)
            done.append(f"{sid}: camera moved closer ({it['kind']})")
        elif fix == "hold_longer" and s is not None and s.get("hold", 0) < 0.8:
            s["hold"] = round(s.get("hold", 0) + 0.4, 2)
            done.append(f"{sid}: held a little longer")
        elif fix == "act_now" and s is not None and not s.get("act_now"):
            s["act_now"] = True
            done.append(f"{sid}: the characters start acting in the first second")
        elif fix == "punch" and s is not None and not s.get("punch"):
            s["punch"] = True
            s["move"] = "push"
            done.append(f"{sid}: added cut-ins and a slow push to a static shot")
        elif fix == "shorter" and tune.get("speed", 1.0) < 1.15:
            tune["speed"] = round(tune.get("speed", 1.0) * 1.07, 3)
            tune["gap"] = round(tune.get("gap", 1.0) * 0.6, 3)
            tune["pause"] = round(tune.get("pause", 1.0) * 0.7, 3)
            revoice = True
            done.append("episode too long: faster voices, shorter pauses")
        elif fix == "longer" and tune.get("gap", 1.0) < 2.5:
            tune["gap"] = round(tune.get("gap", 1.0) * 1.6 + 0.3, 3)
            tune["pause"] = round(tune.get("pause", 1.0) * 1.5, 3)
            done.append("episode too short: longer pauses")
        elif fix == "slower" and tune.get("speed", 1.0) > 0.9:
            tune["speed"] = round(tune.get("speed", 1.0) * 0.95, 3)
            revoice = True
            done.append("captions too fast: voices a little slower")
        elif fix == "revoice":
            tune.setdefault("revoice", []).append(it.get("line"))
            revoice = True
            done.append(f"line {it.get('line', 0) + 1}: voice made again")
    return tune, done, revoice
