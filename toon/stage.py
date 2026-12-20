"""Turns a script into a timeline, and a timeline into what every character is doing at any moment.

compile_timeline(script, audio)  ->  timeline dict (saved as timeline.json)
pose_at(tl, shot, who, t)        ->  the pose a rig needs to draw that character at time t
camera_at(tl, shot, t)           ->  (centre x, centre y, zoom) of the camera

Everything is a pure function of time, so any frame can be drawn on its own (previews, review
frames, re-rendering one shot) and always comes out the same.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import time

from .draw import bounce_out, clamp, ease_back, ease_in, ease_in_out, ease_out, lerp, wobble
from . import hscenes, people
from .voice import TONES
from .rigs import CAST, EXPRESSIONS, GESTURES, VISEMES
from .scenes import FLOOR_Y, STAGE_X0, STAGE_X1, WORLD_H, WORLD_W, stage_x

NARRATOR = "narrator"          # the only voice: characters act, the narrator tells the story
SCREEN_SCENES = ("map", "title")

W, H = 1080, 1920
RENDER_VERSION = 45     # 45 (2026-12-19): eating at the mouth, sound words on top. 44 (2026-12-19): phone and badge to hold; cards and pages held out face the camera. 43 (2026-12-19): a letter is a page with a blue header and writing (white on white was invisible). 42 (2026-12-19): sound words stay whole inside the picture. 41 (2026-12-19): offices get a filing cabinet, water cooler, binders and a whiteboard with writing; wall clocks show their hands. 40 (2026-12-19): chairs and a throne people sit on (place "ride"), beds drawn again in 3D. 39 (2026-12-19): a blink keeps the brows, mouth and blush (blink_<face>). 38 (2026-12-19): motion blur (Blender asks the handler for in-between moments; cuts never smeared) and a smooth camera tilt instead of a jump at zoom 1.6. 37 (2026-12-19): comic sound words ("pow": "HONK!") burst out of a character. 36 (2026-12-19): no monitors on desks in front of people; opening gestures are mid-motion on frame 0. 35 (2026-12-19): 3D bodies squash on landings and stretch on jumps. 34 (2026-12-19): confetti effect over the whole picture. 33 (2026-12-19): frame 0 already shows action (first moves start before the video, same-moment camera keys count as one). 32 (2026-12-19): sign and podium props with words in 3D. 31 (2026-12-19): a run looks like a run in 3D (legs and arms swing harder, no 36-degree hunch). 30 (2026-12-17): 3D shots are framed with the real 3D bodies through the real 3D camera (scene3d.frame3d): close-ups are close, one person fills the picture, others fully in or out (the 2D framing pulled nearly every shot back to a wide shot). 29 (2026-12-17): smooth 3D motion (joints follow like springs, idle breathing, weight shift and head motion; Joey: "looks like stop motion"). 28 (2026-12-16): the 3D look ([video] style = "3d", toon/scene3d.py + toon3d/blocky.py: slimmer people, 12 animals). 27 (2026-12-14): no show name in the videos ([show] logo = false; Joey: "Hide it in the videos"). 26 (2026-12-14): the logo shows the show's name from config ([show] name, WEIRD LITTLE STORIES), shrunk to fit the scroll. 25 (2026-12-10): each person's paint layer is wide enough for a stretched arm (render.layer_box); before, every pointing or reaching hand was cut off at the wrist. 24 (2026-12-07): cut-off check measures every person and prop from its drawing; shots that slice anything are re-framed (framecheck.py). 23 (2026-12-04): close-ups keep other people, hands and held letters fully in or out; small props are not sliced by the edge. 22 (2026-12-03): the camera frames arms that reach out, not just bodies (Joey: arms were cut off). 21 (2026-12-01): second look upgrade (richer rooms, varied faces, background life, smoother camera + reveal push-in, paper texture + heavier outer line, time-of-day light, small reactions). 20 (2026-12-01): calmer hands (smaller, slower gesture wiggles that settle after 1.5 s; Joey said the hands moved too much). 19 (2026-12-01): look upgrade (painted towns city_old/city_timber/city_italian, parallax far layer, quieter cobbles + horizon haze, blurred foreground, character shading, mood colour, reveal glow, crowds of little people, dance/collapse/cheer_jump, whip cuts). 18 (2026-11-30): working machines (printing press, lever, type case) with hands on the handle, print_shop and scriptorium sets, prop shadows and window light, versus panels, page item. 17 (2026-11-29): Professor Hoot the owl, guess/answer badges, shocked + jaw_drop faces, 4 new emotes. 16 (2026-11-29): follow-through (hats, hair, hems trail and settle), standing weight shifts, weight per thing. 15 (2026-11-29): spacecraft interior, control_panel, crater, boulder, alarm effect, moon craters. 14 (2026-11-29): knees, waist bend, planted-foot walks, things held in the hands, close-ups. 13 (2026-11-29): no opening logo, key-word captions, small labels, captions dodge faces; bump when drawing code changes, so cached shots are drawn again
DRIFT = {"push": 0.09, "pull": -0.09, "none": 0.03}   # how much the camera creeps in (or out) over a shot
# ---------------------------------------------------------------- words the script may use
MOVES = {"walk_to", "run_to", "hop_to", "slide_to", "enter", "exit", "sneak_to", "drag_to", "back_to"}
ONESHOTS = {"jump": 0.6, "hop": 0.36, "shake": 0.7, "nod": 0.6, "shake_head": 0.7, "double_take": 0.7, "flinch": 0.5,
            "slump": 0.7, "spin": 0.6, "bounce": 0.9, "faint": 1.8, "lean_in": 0.9, "ring": 1.0, "turn": 0.3,
            # 2026-12-01 look upgrade: full-body moves
            "dance": 2.6, "collapse": 1.8, "cheer_jump": 0.9}
# physical acting with anticipation, effort and follow-through (2026-11-29); those marked with a thing act on one
PERFS = {"lift": 2.6, "pull": 2.6, "put_down": 1.6, "drop": 0.9, "reach": 1.0, "startle": 0.8, "stumble": 1.0, "relief": 1.4,
         "peek": 1.6, "lean_close": 1.2, "brace": 1.0, "wipe_brow": 1.2}
THING_PERFS = {"lift", "pull", "put_down", "drop", "reach"}
ONESHOTS.update(PERFS)
# how each way of moving looks: stride (px per full cycle), share of the cycle a foot is planted, foot lift, body bob,
# whole-body lean, knee bend, waist bend, arm swing, speed (px/s)
GAITS = {"walk": (130, 0.56, 22, 6, 2, 4, 3, 0.8, 260), "run": (200, 0.36, 36, 12, 8, 10, 8, 1.5, 560),
         "sneak": (100, 0.62, 30, 4, 0, 28, 16, 0.0, 140), "carry": (110, 0.6, 14, 9, -2, 16, -3, 0.0, 190),
         "drag": (90, 0.62, 12, 5, -3, 30, 24, 0.0, 120), "back": (110, 0.56, 16, 4, -2, 6, 0, 0.4, 200)}
ACTIONS = MOVES | set(ONESHOTS)
def pow_word(s) -> str:
    """A comic sound word as shown: capitals, at most 10 letters, ending in '!' ('honk' -> 'HONK!')."""
    w = str(s).strip().upper()[:10]
    return w if w.endswith(("!", "?")) else (w + "!")[:11]


EMOTES = {"!", "?", "...", "note", "heart", "anger", "sparkle", "zzz", "sweat_burst", "steam", "dizzy", "idea"}   # last 4: 2026-11-29
from . import things as THINGS
from . import machines
LOOKS = {"camera", "up", "down", "left", "right", "away", "hand"}
ITEMS = {"ticket", "coin", "key", "button", "envelope", "yarn", "page"}
HAND_DO = {"lower", "raise", "release", "grab"}
CAM_EASE = {"cut": 0.0, "snap": 0.3, "smooth": 0.9, "slow": 2.2}
MOODS = {"bouncy", "sneaky", "tense", "sad", "epic", "mystery", "stop"}
SFX = {"ding", "boing", "pop", "whoosh", "thud", "ring", "tick", "sparkle", "slide_up", "slide_down", "sting", "rimshot",
       "crickets", "wah_wah", "heartbeat", "zip", "steps", "scratch", "gasp_hit", "drumroll", "tada",
       "boom", "crackle", "bell_toll", "waves", "wind", "thunder", "splash", "cheer", "quill", "hoofs", "creak", "press", "paper",
       "engine", "click", "crunch", "hammer", "coin", "dig", "step", "scrape", "stone_crack", "car_start", "car_door", "strain", "alarm",
       "paper", "map_hit"}
EASES = {"linear": lambda u: clamp(u), "in": ease_in, "out": ease_out, "in_out": ease_in_out, "back": ease_back, "bounce": bounce_out}
PROP_BOX = {"wright_flyer": (430, 440), "rail": (640, 40), "box_camera": (90, 330), "chest": (110, 150), "ship": (420, 700),
            "boat": (200, 200), "plane": (250, 260), "rocket": (140, 760), "cannon": (160, 160), "wagon": (220, 260), "barrel": (60, 120),
            "shed": (300, 420), "car": (500, 390), "coronation_chair": (190, 560), "altar": (300, 160),
            "printing_press": (330, 680), "type_line": (360, 420), "type_case": (240, 470), "scribe_desk": (200, 300), "lever": (120, 330)}
ITEM_DO = ("drop", "place", "remove", "give", "toss")
VERSUS_ICONS = {"quill", "press", "book", "page", "person", "coin", "ship", "clock"}
SAFE = (70, 230, 950, 1520)             # captions must stay inside this box (clear of app buttons and text)
CAPTION_Y = 1460                        # caption baseline
FEET_Y = 1430                           # where feet sit on screen in a normal shot (low and big, like the reference)


# ================================================================ checking a script
def validate(script: dict) -> list[str]:
    """Every problem that would stop a script from being animated. Empty list = good."""
    errs: list[str] = []
    if not isinstance(script, dict):
        return ["the script is not a JSON object"]
    for k in ("title", "premise", "shots"):
        if not script.get(k):
            errs.append(f"missing '{k}'")
    hook = script.get("hook")
    if hook is not None and (not isinstance(hook, str) or len(hook.strip()) > 32):
        errs.append("'hook' must be 2-5 words of big on-screen text, at most 32 characters")
    shots = script.get("shots") or []
    if not isinstance(shots, list) or not shots:
        return errs + ["'shots' must be a list with at least one shot"]
    if script.get("music", "bouncy") not in MOODS:
        errs.append(f"music must be one of {sorted(MOODS)}")
    cast = script.get("cast") or {}
    if not isinstance(cast, dict):
        return errs + ["'cast' must be an object of people"]
    if NARRATOR in cast:
        errs.append("'narrator' is the voice, not a person in the cast")
    for pid, p in cast.items():
        errs += people.validate_person(pid, p)
    if len(cast) > 8:
        errs.append("keep the cast to 8 people or fewer")
    people.set_cast({k: v for k, v in cast.items() if isinstance(v, dict)})
    onstage: set[str] = set()
    loc = None
    screen = False
    lines = 0
    props_here: dict[str, str] = {}
    for si, shot in enumerate(shots):
        tag = f"shot {si + 1}"
        if not isinstance(shot, dict):
            errs.append(f"{tag}: not an object")
            continue
        if si == 0 and not shot.get("scene"):
            errs.append(f"{tag}: the first shot needs a 'scene'")
        if si == 0 and isinstance(shot.get("scene"), dict) and shot["scene"].get("type") == "title" and not script.get("allow_title_open"):
            errs.append(f"{tag}: do not open on a date card; open on the action and put the date and place in a 'label' over it")
        if shot.get("scene"):
            se = hscenes.validate_scene(shot["scene"], tag)
            errs += se
            if not se:
                key = hscenes.scene_key(shot["scene"])
                if key != loc:
                    onstage, loc = set(), key
                    props_here = {p["id"]: p["kind"] for p in shot["scene"].get("props") or [] if isinstance(p, dict) and p.get("id")}
                screen = shot["scene"].get("type") in SCREEN_SCENES
        onstage = onstage | {"@" + i for i in props_here}
        errs += THINGS.validate(shot.get("things"), tag)
        things_here = {th["id"]: th.get("kind") for th in shot.get("things") or [] if isinstance(th, dict) and th.get("id")}
        onstage = onstage | {"@" + i for i in things_here}
        if shot.get("label") is not None and not (isinstance(shot["label"], dict) and shot["label"].get("text")):
            errs.append(f"{tag}: label must be {{\"text\": ..., \"sub\": ...}}")
        if screen and (shot.get("place") or any(b.get("type") in ("action", "hand", "item") for b in shot.get("beats") or [] if isinstance(b, dict))):
            errs.append(f"{tag}: map and title scenes have no characters (use narration, pauses, sfx, music, effects only)")
        for p in shot.get("place") or []:
            if p.get("who") not in CAST:
                errs.append(f"{tag}: place: unknown character {p.get('who')!r}")
            elif not isinstance(p.get("x"), (int, float)) or not -0.1 <= p["x"] <= 1.1:
                errs.append(f"{tag}: place {p['who']}: x must be a number from 0 to 1")
            else:
                onstage.add(p["who"])
            if p.get("ride") and p["ride"] not in props_here:
                errs.append(f"{tag}: place {p.get('who')}: ride must be the id of a prop in this scene")
            errs += _check_acting(p, f"{tag}: place", onstage | {p.get("who")})
        errs += _check_cam(shot.get("cam"), tag, onstage, required=True)
        beats = shot.get("beats")
        if not isinstance(beats, list) or not beats:
            errs.append(f"{tag}: needs a list of beats")
            continue
        for bi, b in enumerate(beats):
            bt = f"{tag} beat {bi + 1}"
            if not isinstance(b, dict):
                errs.append(f"{bt}: not an object")
                continue
            typ = b.get("type")
            errs += _check_cam(b.get("cam"), bt, onstage | ({b["who"]} if b.get("who") in CAST else set()), required=False)
            if typ == "line":
                lines += 1
                if b.get("who", NARRATOR) != NARRATOR:
                    errs.append(f"{bt}: only the narrator speaks (characters act silently); set who to \"narrator\"")
                txt = b.get("text")
                if not isinstance(txt, str) or not txt.strip():
                    errs.append(f"{bt}: a line needs 'text'")
                elif len(txt) > 160:
                    errs.append(f"{bt}: narration line is too long ({len(txt)} characters, keep under 160)")
                if b.get("tone") and b["tone"] not in TONES:
                    errs.append(f"{bt}: tone must be one of {sorted(TONES)}")
                if b.get("stress") is not None and not (isinstance(b["stress"], list) and isinstance(txt, str) and all(isinstance(w, str) and w.lower() in txt.lower() for w in b["stress"])):
                    errs.append(f"{bt}: stress must be a list of words from the line")
                if b.get("pause_before") is not None and not (isinstance(b["pause_before"], (int, float)) and 0 <= b["pause_before"] <= 1.5):
                    errs.append(f"{bt}: pause_before must be 0 to 1.5 seconds")
                if any(b.get(k) for k in ("expr", "gesture", "do", "emote")):
                    errs.append(f"{bt}: the narrator has no body; put acting in 'react' (with who) instead")
                for r in b.get("react") or []:
                    if r.get("who") not in onstage:
                        errs.append(f"{bt}: react: {r.get('who')!r} is not on stage")
                    errs += _check_acting(r, bt + " react", onstage)
                for ev in b.get("map") or []:
                    errs += _check_map(shots, si, ev, bt + " map")
                if b.get("callout") is not None and not (isinstance(b["callout"], dict) and b["callout"].get("text")):
                    errs.append(f"{bt}: callout must be {{\"text\": ..., \"word\": ...}}")
            elif typ == "action":
                who, do = b.get("who"), b.get("do")
                if who not in CAST:
                    errs.append(f"{bt}: unknown character {who!r}")
                    continue
                if do not in ACTIONS:
                    errs.append(f"{bt}: 'do' must be one of {sorted(ACTIONS)}")
                if do == "enter":
                    if b.get("from", "left") not in ("left", "right", "top"):
                        errs.append(f"{bt}: enter 'from' must be left, right or top")
                    if not isinstance(b.get("to"), (int, float)):
                        errs.append(f"{bt}: enter needs 'to' (x from 0 to 1)")
                    onstage.add(who)
                elif who not in onstage:
                    errs.append(f"{bt}: {who} acts but is not on stage")
                if do in THING_PERFS - {"reach"} and b.get("thing") not in things_here:
                    errs.append(f"{bt}: {do} needs 'thing' (the id of a thing in this shot's 'things': {sorted(things_here) or 'none'})")
                if do == "drag_to" and b.get("thing") not in things_here:
                    errs.append(f"{bt}: drag_to needs 'thing' (what is dragged)")
                if do == "pull" and not isinstance(b.get("to"), (int, float)):
                    errs.append(f"{bt}: pull needs 'to' (where the thing ends up, x from 0 to 1)")
                for h_ in b.get("with") or []:
                    if h_ not in onstage:
                        errs.append(f"{bt}: 'with' {h_!r} is not on stage")
                if do in ("walk_to", "run_to", "hop_to", "slide_to", "sneak_to", "drag_to", "back_to") and not isinstance(b.get("to"), (int, float)):
                    errs.append(f"{bt}: {do} needs 'to' (x from 0 to 1)")
                if do == "exit":
                    if b.get("to", "left") not in ("left", "right"):
                        errs.append(f"{bt}: exit 'to' must be left or right")
                    onstage.discard(who)
                errs += _check_acting(b, bt, onstage | {who})
            elif typ == "pause":
                if not isinstance(b.get("dur"), (int, float)) or not 0 < b["dur"] <= 4:
                    errs.append(f"{bt}: pause needs 'dur' between 0 and 4 seconds")
                for r in b.get("react") or []:
                    if r.get("who") not in onstage:
                        errs.append(f"{bt}: react: {r.get('who')!r} is not on stage")
                    errs += _check_acting(r, bt + " react", onstage)
            elif typ == "sfx":
                if b.get("name") not in SFX:
                    errs.append(f"{bt}: sfx name must be one of {sorted(SFX)}")
            elif typ == "hand":
                if b.get("do") not in HAND_DO:
                    errs.append(f"{bt}: hand 'do' must be one of {sorted(HAND_DO)}")
                if b.get("carry") and b["carry"] not in CAST:
                    errs.append(f"{bt}: hand carries unknown character {b['carry']!r}")
                if b.get("do") == "grab" and b.get("who") not in onstage:
                    errs.append(f"{bt}: hand grab needs 'who' (a character on stage)")
                if b.get("do") == "lower" and b.get("carry"):
                    onstage.add(b["carry"])
            elif typ == "item":
                if b.get("kind", "ticket") not in ITEMS:
                    errs.append(f"{bt}: item kind must be one of {sorted(ITEMS)}")
                if b.get("do") not in ITEM_DO:
                    errs.append(f"{bt}: item 'do' must be one of {ITEM_DO}")
                if not b.get("id"):
                    errs.append(f"{bt}: item needs an 'id'")
                if b.get("do") in ("give", "toss") and b.get("who") not in onstage:
                    errs.append(f"{bt}: item {b.get('do')} needs 'who' (a character on stage)")
            elif typ == "prop":
                if b.get("id") not in props_here:
                    errs.append(f"{bt}: prop beat needs 'id' of a prop in this scene that has an id ({sorted(props_here) or 'none'})")
                to = b.get("to") or {}
                ctl = machines.CONTROLS.get(props_here.get(b.get("id")), set())
                if not isinstance(to, dict) or any(k not in ("x", "air", "rot") and k not in ctl for k in to):
                    errs.append(f"{bt}: prop 'to' takes x (0-1), air (pixels above the ground) and rot (degrees)"
                                + (f", and for this machine {sorted(ctl)} (0-1)" if ctl else ""))
                elif any(k in ctl and not isinstance(to[k], (int, float)) for k in to):
                    errs.append(f"{bt}: machine controls {sorted(ctl)} take a number from 0 to 1")
                if b.get("by") and b["by"] not in onstage:
                    errs.append(f"{bt}: prop 'by' must be a person on stage (whose hands work the machine)")
                elif "x" in to and not isinstance(to["x"], (int, float)):
                    errs.append(f"{bt}: prop to.x must be a number from 0 to 1")
                if not to and not b.get("set"):
                    errs.append(f"{bt}: a prop beat needs 'to' (a move) or 'set' (a change such as lit)")
                if b.get("ease", "in_out") not in EASES:
                    errs.append(f"{bt}: prop ease must be one of {sorted(EASES)}")
                if b.get("sfx") and b["sfx"] not in SFX:
                    errs.append(f"{bt}: sfx must be one of {sorted(SFX)}")
            elif typ == "thing":
                if b.get("id") not in things_here:
                    errs.append(f"{bt}: thing beat needs 'id' of a thing in this shot ({sorted(things_here) or 'none'})")
                if b.get("do") not in THINGS.THING_DO:
                    errs.append(f"{bt}: thing 'do' must be one of {THINGS.THING_DO}")
                for r in b.get("react") or []:
                    if r.get("who") not in onstage:
                        errs.append(f"{bt}: react: {r.get('who')!r} is not on stage")
                    errs += _check_acting(r, bt + " react", onstage)
            elif typ == "photo":
                if screen:
                    errs.append(f"{bt}: a photo freezes a scene with people, not a map or date card")
            elif typ == "compare":
                for side in ("a", "b"):
                    v = b.get(side) or {}
                    if not (isinstance(v, dict) and v.get("label") and isinstance(v.get("value"), (int, float)) and v["value"] > 0):
                        errs.append(f"{bt}: compare needs '{side}': {{\"label\": ..., \"value\": number}}")
            elif typ == "versus":
                for side in ("a", "b"):
                    v = b.get(side) or {}
                    if not (isinstance(v, dict) and v.get("label") and isinstance(v.get("count"), (int, float)) and v["count"] >= 0):
                        errs.append(f"{bt}: versus needs '{side}': {{\"label\": ..., \"count\": number, \"icon\": ...}}")
                    elif v.get("icon", "book") not in VERSUS_ICONS:
                        errs.append(f"{bt}: versus icon must be one of {sorted(VERSUS_ICONS)}")
            elif typ == "shake":
                pass
            elif typ == "effect":
                if b.get("kind") not in hscenes.EFFECTS:
                    errs.append(f"{bt}: effect kind must be one of {hscenes.EFFECTS}")
            elif typ == "music":
                if b.get("mood") not in MOODS:
                    errs.append(f"{bt}: music mood must be one of {sorted(MOODS)}")
            elif typ == "map":
                errs += _check_map(shots, si, b, bt)
            elif typ == "callout":
                if not b.get("text"):
                    errs.append(f"{bt}: a callout needs 'text' (e.g. \"$15 MILLION\")")
            elif typ == "document":
                if not isinstance(b.get("sign", []), list):
                    errs.append(f"{bt}: document 'sign' must be a list of seconds")
            else:
                errs.append(f"{bt}: unknown beat type {typ!r}")
    if lines < 5:
        errs.append("an episode needs at least 5 narration lines")
    if lines > 18:                                      # hard safety limit only; the writer aims for 7-11 lines / 30-45 s since 2026-11-30
        errs.append(f"too many narration lines ({lines}); keep to 7-11 so it fits in about 30-45 seconds")
    words = sum(len(str(b.get("text", "")).split()) for sh in shots if isinstance(sh, dict) for b in sh.get("beats") or []
                if isinstance(b, dict) and b.get("type") == "line")
    if words > 190:                                     # hard safety limit (old scripts can still be remade); target 75-115 words
        errs.append(f"narration is {words} words; keep it to 75-115 so the episode stays around 30-45 seconds")
    return errs


def _look_dicts(script: dict):
    for sh in script.get("shots") or []:
        if not isinstance(sh, dict):
            continue
        for p in sh.get("place") or []:
            if isinstance(p, dict):
                yield p
        for b in sh.get("beats") or []:
            if isinstance(b, dict):
                yield b
                for r in b.get("react") or []:
                    if isinstance(r, dict):
                        yield r


def _tidy_cams(script: dict) -> int:
    """Camera aimed at '@x' when no prop or thing has id x (2026-12-08: Ep 37 '@chest', Ep 41 '@tent', Ep 35 '@ruins'
    failed the whole episode). If the scene has an unnamed prop (or the shot an unnamed thing) of kind x, it gets the id;
    otherwise the target is dropped from the camera (an empty list becomes "all"). Framing only, so never worth a fail."""
    fixed = 0
    shots = script.get("shots") or []
    for si, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        sc = _scene_of(shots, si)
        props = [p for p in sc.get("props") or [] if isinstance(p, dict)]
        things = [t for t in sh.get("things") or [] if isinstance(t, dict)]
        cams = [sh.get("cam")] + [b.get("cam") for b in sh.get("beats") or [] if isinstance(b, dict)]
        for cam in cams:
            if not isinstance(cam, dict) or not isinstance(cam.get("on"), list):
                continue
            for w in list(cam["on"]):
                if not isinstance(w, str) or not w.startswith("@"):
                    continue
                x = w[1:]
                if any(p.get("id") == x for p in props + things):
                    continue
                same = next((p for p in props + things if not p.get("id") and p.get("kind") == x), None)
                if same is not None:
                    same["id"] = x
                else:
                    cam["on"].remove(w)
                    if not cam["on"]:
                        cam["on"] = "all"
                fixed += 1
    return fixed


def tidy(script: dict) -> int:
    """Drop 'look' targets that point at nothing on stage (2026-11-29: Ep 15 failed on one).
    A wrong glance is cosmetic, so it is removed instead of failing the episode. Returns how many were dropped.
    Also repairs cameras aimed at props that have no id (_tidy_cams)."""
    if not isinstance(script, dict):
        return 0
    cams = _tidy_cams(script) if any("cam on unknown" in e for e in validate(script)) else 0
    if not any("look must be" in e for e in validate(script)):
        return cams
    dropped = cams
    for d in list(_look_dicts(script)):
        look = d.get("look")
        if not look or look in LOOKS:
            continue
        before = sum("look must be" in e for e in validate(script))
        del d["look"]
        if sum("look must be" in e for e in validate(script)) < before:
            dropped += 1
        else:
            d["look"] = look
    return dropped


def _check_acting(b: dict, tag: str, onstage: set) -> list[str]:
    errs = []
    if b.get("expr") and b["expr"] not in EXPRESSIONS:
        errs.append(f"{tag}: expr must be one of {sorted(EXPRESSIONS)}")
    if b.get("gesture") and b["gesture"] not in GESTURES:
        errs.append(f"{tag}: gesture must be one of {sorted(GESTURES)}")
    if b.get("look") and b["look"] not in LOOKS and b["look"] not in CAST and b["look"] not in onstage:
        errs.append(f"{tag}: look must be a character, a prop ('@id') or one of {sorted(LOOKS)}")
    if b.get("emote") and b["emote"] not in EMOTES:
        errs.append(f"{tag}: emote must be one of {sorted(EMOTES)}")
    if b.get("pow") is not None and not (isinstance(b["pow"], str) and 1 <= len(b["pow"].strip()) <= 10):
        errs.append(f"{tag}: pow must be one short sound word, at most 10 letters ('HONK!', 'CHOMP!')")
    if b.get("type") in ("line", None) and b.get("do") and b["do"] not in ONESHOTS:
        errs.append(f"{tag}: 'do' here must be one of {sorted(ONESHOTS)}")
    if b.get("sfx") and b["sfx"] not in SFX:
        errs.append(f"{tag}: sfx must be one of {sorted(SFX)}")
    if b.get("hold") and b["hold"] not in people.PROPS:
        errs.append(f"{tag}: hold must be one of {people.PROPS}")
    if b.get("music") and b.get("type") != "music" and b["music"] not in MOODS:
        errs.append(f"{tag}: music must be one of {sorted(MOODS)}")
    return errs


def _scene_of(shots: list, si: int) -> dict:
    for sh in shots[si::-1]:
        if isinstance(sh, dict) and isinstance(sh.get("scene"), dict):
            return sh["scene"]
    return {}


def _check_map(shots: list, si: int, ev: dict, tag: str) -> list[str]:
    """A map beat (or a line's 'map' event) needs an atlas scene and things that exist in its map file."""
    from . import atlas
    sc = _scene_of(shots, si)
    if sc.get("type") != "atlas":
        return [f"{tag}: map beats need an 'atlas' scene"]
    try:
        return atlas.validate_event(atlas.load(sc["map"]), ev, tag)
    except ValueError as e:
        return [f"{tag}: {e}"]


def _check_cam(cam, tag: str, onstage: set, required: bool) -> list[str]:
    if cam is None:
        return [f"{tag}: every shot needs a 'cam'"] if required else []
    if not isinstance(cam, dict):
        return [f"{tag}: cam must be an object"]
    errs = []
    on = cam.get("on", "all")
    if on not in ("all", "map"):
        if not isinstance(on, list) or not on:
            errs.append(f"{tag}: cam 'on' must be \"all\" or a list of characters")
        else:
            for w in on:
                if w != "hand" and w not in CAST and w not in onstage:
                    errs.append(f"{tag}: cam on unknown character or prop {w!r} (props are '@id')")
    z = cam.get("zoom")
    zmax = 3.4 if cam.get("frame") in ("face", "hands", "thing") else 2.4
    if z is not None and (not isinstance(z, (int, float)) or not 0.68 <= z <= zmax):
        errs.append(f"{tag}: cam zoom must be between 0.68 and {zmax}")
    if cam.get("ease", "smooth") not in CAM_EASE:
        errs.append(f"{tag}: cam ease must be one of {sorted(CAM_EASE)}")
    if cam.get("frame", "body") not in ("body", "face", "hands", "thing"):
        errs.append(f"{tag}: cam frame must be body, face, hands or thing")
    if cam.get("move", "none") not in ("none", "push", "pull"):
        errs.append(f"{tag}: cam move must be none, push or pull")
    return errs


# ================================================================ script -> timeline
def estimate_audio(script: dict) -> list[dict]:
    """Stand-in voice timings from the length of each line (used for tests and dry runs only)."""
    out = []
    for shot in script["shots"]:
        for b in shot["beats"]:
            if b.get("type") == "line":
                d = max(0.7, len(b["text"]) * 0.062)
                n = int(d * 60)
                out.append({"dur": d, "wav": "", "env": [0.6 + 0.4 * math.sin(i * 0.9) for i in range(n)],
                            "visemes": [[i * 0.12, "AEOCM"[i % 5]] for i in range(int(d / 0.12))]})
    return out


_NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
        "10": "ten", "11": "eleven", "12": "twelve", "20": "twenty", "100": "hundred", "1000": "thousand"}


def _norm_word(w: str) -> str:
    w = re.sub(r"[^a-z0-9]", "", w.lower())
    return _NUM.get(w, w)


def _word_times(words: list[str], t0: float, t1: float, voiced: list | None) -> list[tuple[float, float]]:
    """When each caption word is spoken. With `voiced` (word timings heard in the recorded line, relative to its start)
    matching words take the heard times and the rest are spread between them; without it, times follow word length."""
    wt = [len(w) + (4 if w[-1] in ",.!?…" else 1) for w in words]
    total = float(sum(wt))
    est, acc = [], 0.0
    for k in wt:
        a = t0 + (t1 - t0) * acc / total
        acc += k
        est.append((a, t0 + (t1 - t0) * acc / total))
    if not voiced:
        return est
    import difflib
    heard = [_norm_word(v[2]) for v in voiced]
    mine = [_norm_word(w) for w in words]
    anchor: dict[int, tuple[float, float]] = {}
    where: dict[int, int] = {}
    for blk in difflib.SequenceMatcher(None, mine, heard, autojunk=False).get_matching_blocks():
        for i in range(blk.size):
            v = voiced[blk.b + i]
            anchor[blk.a + i] = (t0 + float(v[0]), t0 + float(v[1]))
            where[blk.a + i] = blk.b + i
    if len(anchor) < max(1, len(words) // 3):
        return est
    out = list(est)
    idx = sorted(anchor)
    for i in range(len(words)):
        if i in anchor:
            out[i] = anchor[i]
            continue
        lo = max((j for j in idx if j < i), default=None)
        hi = min((j for j in idx if j > i), default=None)
        b = anchor[hi][0] if hi is not None else t1
        nxt = where[lo] + 1 if lo is not None else 0                  # the unmatched words start with the next heard word
        a = t0 + float(voiced[nxt][0]) if nxt < len(voiced) and t0 + float(voiced[nxt][0]) < b else (anchor[lo][1] if lo is not None else t0)
        span = [k for k in range(len(words)) if (lo is None or k > lo) and (hi is None or k < hi)]
        w_all = sum(wt[k] for k in span) or 1
        before = sum(wt[k] for k in span if k < i)
        out[i] = (a + (b - a) * before / w_all, a + (b - a) * (before + wt[i]) / w_all)
    return out


def caption_chunks(caption: str, t0: float, t1: float, voiced: list | None = None) -> list[dict]:
    """Short, complete phrases: break after punctuation first, at most 4 words / 20 letters, no lonely last word."""
    words = caption.split()
    if not words:
        return []
    times = _word_times(words, t0, t1, voiced)
    chunks, cur, n = [], [], 0
    for w, tm in zip(words, times):
        if cur and (n + len(w) + 1 > 20 or len(cur) >= 4 or cur[-1][0][-1] in ".!?…,;:—"):
            chunks.append(cur)
            cur, n = [], 0
        cur.append((w, tm))
        n += len(w) + 1
    if cur:
        prev = chunks[-1] if chunks else None
        if len(cur) == 1 and prev and prev[-1][0][-1] not in ".!?…" and len(prev) <= 3 and \
                sum(len(w) + 1 for w, _ in prev) + len(cur[0][0]) <= 24:
            prev += cur                                          # 'the sand.' never sits alone on screen
        elif len(cur) == 1 and prev and prev[-1][0][-1] not in ".!?…,;:—" and len(prev) >= 3:
            chunks.append([prev.pop()] + cur)                    # 'and it came' + 'back up.': still 2-4 words each
        else:
            chunks.append(cur)
    # 2026-12-19: a phrase said in under 0.3 s ('office.' after 'Now he has an') flashed by too fast to read, and the
    # review then slowed the whole voice down; it joins a neighbour instead when the pair is still short
    L = lambda c: sum(len(w) + 1 for w, _ in c)
    i = 0
    while len(chunks) > 1 and i < len(chunks):
        c = chunks[i]
        if c[-1][1][1] - c[0][1][0] >= 0.3:
            i += 1
            continue
        prev = chunks[i - 1] if i else None
        nxt = chunks[i + 1] if i + 1 < len(chunks) else None
        if prev is not None and L(prev) + L(c) <= 25 and len(prev) + len(c) <= 5:
            prev += chunks.pop(i)
        elif nxt is not None and c[-1][0][-1] not in ".!?…" and L(nxt) + L(c) <= 25 and len(nxt) + len(c) <= 5:
            chunks[i] = c + chunks.pop(i + 1)
        else:
            i += 1
    out = [{"t0": c[0][1][0], "t1": c[-1][1][1], "text": " ".join(w for w, _ in c),
            "words": [[round(a, 3), round(b, 3), w] for w, (a, b) in c]} for c in chunks]
    for a, b in zip(out, out[1:]):                               # no blank flicker between phrases of one line
        a["t1"] = max(a["t1"], b["t0"] - 0.12)
    for ch in out:
        ch["t0"], ch["t1"] = round(ch["t0"], 3), round(ch["t1"], 3)
    return out


def compile_timeline(script: dict, audio: list[dict], tune: dict | None = None) -> dict:
    """Lay every beat on the clock. `audio` holds the measured length of every spoken line, in order."""
    tune = tune or {}
    gap_k, pause_k = tune.get("gap", 1.0), tune.get("pause", 1.0)
    people.set_cast(script.get("cast") or {})
    t = 0.12
    lines, sfx, music, shots = [], [], [], []
    state: dict[str, dict] = {}
    loc = None
    li = 0
    music.append([0.0, script.get("music", "bouncy")])
    last_speaker = None

    def st(who):
        return state.setdefault(who, {"x": 800.0, "facing": 1, "expr": "neutral", "gesture": "rest", "look": "camera", "visible": False})

    def settle(who, x):
        """Where `who` can stand near x without covering anyone who is already standing still.
        Picks the nearest free spot; never jumps through a neighbour to the other side."""
        lo, hi = STAGE_X0 - 60, STAGE_X1 + 60
        others = [(so["x"], min_gap(who, o)) for o, so in state.items() if o != who and so["visible"]]
        x = max(lo, min(hi, x))
        if all(abs(x - ox) >= g for ox, g in others):
            return x
        cands = [lo, hi] + [ox + s * g for ox, g in others for s in (-1, 1)]
        free = [c for c in cands if lo <= c <= hi and all(abs(c - ox) >= g - 0.5 for ox, g in others)]
        if free:
            return min(free, key=lambda c: abs(c - x))
        # no gap is big enough: take the spot that crowds people least
        grid = [lo + (hi - lo) * i / 80 for i in range(81)]
        return max(grid, key=lambda c: (min(abs(c - ox) / g for ox, g in others), -abs(c - x)))

    def layout(placed: list):
        """Lay out everyone placed at the start of a shot together (plus anyone already standing there):
        keep their left-to-right order, keep them apart, and fit them on the stage."""
        lo, hi = STAGE_X0 - 60, STAGE_X1 + 60
        names = [p["who"] for p in placed]
        want = {p["who"]: stage_x(p["x"]) for p in placed}
        for o, so in state.items():
            if o not in want and so["visible"]:
                want[o] = so["x"]
        order = sorted(want, key=lambda w: (want[w], names.index(w) if w in names else -1))
        xs = [max(lo, min(hi, want[w])) for w in order]
        gaps = [min_gap(a, b) for a, b in zip(order, order[1:])]
        for i in range(1, len(xs)):
            xs[i] = max(xs[i], xs[i - 1] + gaps[i - 1])
        if xs and xs[-1] > hi:
            xs[-1] = hi
            for i in range(len(xs) - 2, -1, -1):
                xs[i] = min(xs[i], xs[i + 1] - gaps[i])
        if xs and xs[0] < lo:                                              # not enough room: share it out evenly
            k = (hi - lo) / max(1.0, sum(gaps))
            xs = [lo + k * sum(gaps[:i]) for i in range(len(xs))]
        return dict(zip(order, xs))

    scene = None
    pstate: dict[str, dict] = {}                                      # props that move (they have an 'id' in the scene)
    for si, shot in enumerate(script["shots"]):
        if shot.get("scene"):
            scene = shot["scene"]
        if hscenes.scene_key(scene) != loc:
            for s_ in state.values():
                s_["visible"] = False
            loc = hscenes.scene_key(scene)
            pstate = {}
            indoor = scene.get("type") == "indoor"
            for p in scene.get("props") or []:
                if p.get("id"):
                    px, _, _, _ = hscenes.prop_pos(p, indoor)
                    pstate[p["id"]] = {"x": px, "air": float(p.get("air", 0)), "rot": float(p.get("rot", 0)), "set": {},
                                       "n": {c_: float(p.get(c_, machines.DEFAULTS.get(c_, 0.0))) for c_ in machines.CONTROLS.get(p["kind"], ())}}
        spots = layout(shot.get("place") or [])
        for w, xw in spots.items():
            st(w)["x"] = xw
        for p in shot.get("place") or []:
            s_ = st(p["who"])
            s_["visible"] = True
            if p.get("facing"):
                s_["facing"] = 1 if p["facing"] == "right" else -1
            for k in ("expr", "gesture", "look"):
                if p.get(k):
                    s_[k] = p[k]
        t0 = t
        sid = shot.get("id") or f"s{si + 1}"
        fix = (tune.get("shots") or {}).get(sid, {})                   # repairs from the review step
        sh = {"id": sid, "index": si, "t0": t0, "location": loc, "scene": scene, "screen": scene.get("type") in SCREEN_SCENES,
              "label": shot.get("label"), "effects": [],
              "chars": {w: {"init": dict(s_), "keys": []} for w, s_ in state.items()},
              "cam": [], "hand": [], "items": [], "shakes": [], "bell": None, "overlays": [], "photo": None, "atlas": [],
              "transition": shot.get("transition", "cut"),
              "props": {i: {"init": json.loads(json.dumps(s_)), "keys": []} for i, s_ in pstate.items()},
              "move": fix.get("move") or (shot.get("cam") or {}).get("move", "none"),
              "things": {th["id"]: {"init": {"kind": th["kind"], "x": THINGS.world_x(th.get("x", 0.5)), "air": float(th.get("air", 0)),
                                              "rot": float(th.get("rot", 0)), "vis": th.get("visible", True), "mended": th.get("mended", False)},
                                     "keys": [], "helpers": {}} for th in shot.get("things") or []}}
        if sh["transition"] == "whip" and si > 0:                        # the whip pan's swish (2026-12-01)
            sfx.append([round(max(0.0, t0 - 0.12), 3), "whoosh", 0.5])
        tstate = {i: {"x": v["init"]["x"], "air": v["init"]["air"], "kind": v["init"]["kind"]} for i, v in sh["things"].items()}
        for w_ in list(state):
            if state[w_].get("holding") and state[w_]["holding"] not in tstate:
                state[w_]["holding"] = None                            # a new shot: holding carries on only if the thing is here
        punch = [0]
        acted_now = [False]                                            # the act_now repair touches only the shot's first line
        if shot.get("music"):
            music.append([t0, shot["music"]])

        def key(who, tk, **kw):
            if who not in sh["chars"]:                               # not known at the start of the shot = not on screen yet
                sh["chars"][who] = {"init": {**st(who), "visible": False}, "keys": []}
            sh["chars"][who]["keys"].append({"t": round(tk, 3), **kw})

        def cam_key(cam, tk, first=False):
            on = cam.get("on", "all")
            fr = cam.get("frame", "body")
            if fr == "face" and (on == "all" or (isinstance(on, list) and len(on) > 1)):
                fr = "body"                  # 2026-12-19: a face close-up of two people cut one face in half at the edge
            sh["cam"].append({"t": round(tk, 3), "on": on, "zoom": cam.get("zoom") if fr == cam.get("frame", "body")
                              else min(float(cam.get("zoom") or 1.5), 1.6), "zk": float(fix.get("zoom_k", 1.0)),
                              "frame": fr,
                              "ease": 0.0 if first else CAM_EASE[cam.get("ease", "smooth")]})

        def acting(b, who, tk, speaker=None):
            s_ = st(who)
            if b.get("expr") and b["expr"] != s_["expr"]:
                key(who, tk, k="expr", v=b["expr"])
                s_["expr"] = b["expr"]
                if who == "tock" and b["expr"] == "scared":           # running gag: his alarm goes off when he panics
                    key(who, tk, k="do", v="ring", dur=0.9)
                    sfx.append([tk, "ring", 0.55])
            if b.get("gesture") and b["gesture"] != s_["gesture"]:
                key(who, tk, k="gesture", v=b["gesture"])
                s_["gesture"] = b["gesture"]
            look = b.get("look")
            if look and look != s_["look"]:
                key(who, tk, k="look", v=look)
                s_["look"] = look
            if look in ("left", "right"):
                f = 1 if look == "right" else -1
                if f != s_["facing"]:
                    key(who, tk, k="facing", v=f)
                    s_["facing"] = f
            elif look in CAST and look in state and state[look]["visible"]:
                f = 1 if state[look]["x"] >= s_["x"] else -1
                if f != s_["facing"]:
                    key(who, tk, k="facing", v=f)
                    s_["facing"] = f
            elif isinstance(look, str) and look.startswith("@") and look[1:] in pstate:
                f = 1 if pstate[look[1:]]["x"] >= s_["x"] else -1
                if f != s_["facing"] and not b.get("keep_facing"):
                    key(who, tk, k="facing", v=f)
                    s_["facing"] = f
            if b.get("hold") is not None:
                key(who, tk, k="hold", v=b["hold"])
            if b.get("emote"):
                key(who, tk, k="emote", v=b["emote"], dur=1.1)
                sfx.append([tk, "pop", 0.5])
            if b.get("pow"):                                   # 2026-12-19: a comic sound word that pops out ("HONK!")
                key(who, tk, k="emote", v="pow:" + pow_word(b["pow"]), dur=1.0)
                sfx.append([tk, "pop", 0.7])
            if b.get("do") in ONESHOTS and b.get("type") != "action":
                key(who, tk, k="do", v=b["do"], dur=float(b.get("dur_do") or ONESHOTS[b["do"]]))
                _do_sfx(b["do"], tk, sfx, sh)
            if b.get("sfx"):
                sfx.append([tk, b["sfx"], 0.8])

        def add_map(ev, te):                                           # an event on the map (atlas scenes, 2026-11-30)
            e = {k: v for k, v in ev.items() if k not in ("type", "word", "after", "wait", "delay")}
            e["t"] = round(te, 3)
            sh["atlas"].append(e)
            do, dur_ = ev.get("do"), float(ev.get("dur", 0) or 0)
            if ev.get("sfx") is False:
                return
            if ev.get("sfx"):
                sfx.append([te, ev["sfx"], float(ev.get("gain", 0.7))])
            elif do == "pin":
                sfx.append([te + 0.38, "pop", 0.5])
            elif do == "region" and ev.get("show", "fill") == "fill":
                sfx.append([te, "map_hit", 0.8])
            elif do == "region" and ev.get("show") == "flash":
                sfx.append([te, "whoosh", 0.35])
            elif do == "route":
                d_ = dur_ or 4.0
                if ev.get("token", "ship") == "ship":
                    sfx.append([te, "waves", 0.45, round(d_ + 0.6, 2)])
                    sfx.append([te + 0.2, "creak", 0.45])
                    sfx.append([te + d_ * 0.55, "creak", 0.35])
                elif ev.get("token") == "boat":
                    sfx.append([te, "waves", 0.3, round(d_ + 0.4, 2)])

        def word_at(b_, a_, t_, dur_, word, default_frac=0.0):
            """When `word` is spoken in this line (first match), from the recording's word timings."""
            ws = (b_["text"]).split()
            times = _word_times(ws, t_, t_ + dur_, a_.get("words"))
            want = _norm_word(str(word).split()[0])
            for w_, (wa, _) in zip(ws, times):
                if _norm_word(w_) == want or _norm_word(w_).startswith(want):
                    return wa
            return t_ + default_frac * dur_

        cam_key(shot.get("cam") or {}, t0, first=True)
        for p in shot.get("place") or []:                              # something in the hand from the start of the shot
            if p.get("hold") is not None:
                key(p["who"], t0, k="hold", v=p["hold"])
            if p.get("ride"):                                          # sitting in a vehicle (moves with it)
                key(p["who"], t0, k="ride", v=p["ride"], seat=float(p.get("seat", 0.0)))
            if p.get("carrying") in sh["things"]:                      # holding a thing from the start of the shot
                st(p["who"])["holding"] = p["carrying"]
                key(p["who"], t0, k="holding", v=p["carrying"])
                sh["things"][p["carrying"]]["keys"].append({"t": round(t0, 3), "do": "carry", "who": p["who"]})
        for b in shot["beats"]:
            typ = b.get("type")
            if typ == "line" and li < len(audio):                     # a beat of silence before a reveal (voice tone)
                t += float(b.get("pause_before", audio[li].get("pause_before", 0.0))) * pause_k
            if b.get("cam"):
                lead = min(0.45, CAM_EASE[b["cam"].get("ease", "smooth")] * 0.5) if typ == "line" else 0.0
                cam_key(b["cam"], max(sh["cam"][-1]["t"] + 0.05, t0, t - lead))   # the camera lands as the line starts
            if b.get("music") and typ != "music":
                music.append([round(t, 3), b["music"]])
            if typ == "line" and fix.get("punch") and not b.get("cam") and not sh["screen"] and li > 0:
                punch[0] += 1                                          # repair for a static shot: cut in on every other line
                vis = sorted(w for w, s_ in state.items() if s_["visible"])
                # 2026-12-19: the cut-in goes to whoever acts in this line, and back to the shot's own framing, never to
                # a wide shot of everyone; the episode's opening line keeps the writer's camera (the goose test opened
                # on the boss behind a desk because of this repair)
                actors = [r["who"] for r in b.get("react") or [] if isinstance(r, dict) and r.get("who") in vis
                          and (r.get("do") or r.get("gesture") or r.get("pow"))]
                if vis:                                                # a shot's first line keeps its own opening
                    if punch[0] % 2 == 0:
                        target = actors[0] if actors else vis[(punch[0] // 2) % len(vis)]
                        cam_key({"on": [target], "zoom": 1.5, "ease": "snap"}, t)
                    elif punch[0] > 1:
                        base = shot.get("cam") if isinstance(shot.get("cam"), dict) else {"on": "all"}
                        cam_key({**base, "ease": "snap"}, t)
            if typ == "line" and b.get("who", NARRATOR) == NARRATOR:
                a = audio[li]
                dur = float(a["dur"])
                reacts = b.get("react") or []
                first_at = min((float(r.get("at", 0.0)) for r in reacts), default=0.0)
                for r in reacts:                                       # characters act while the narrator talks
                    at = float(r.get("at", 0.0))
                    if fix.get("act_now") and not acted_now[0]:        # repair: the first second showed no action
                        at = 0.0 if at == first_at else at * 0.5       # the first reaction starts with the line
                    tr_ = (word_at(b, a, t, dur, r["word"], at) + float(r.get("after", 0.0))) if r.get("word") else t + at * dur
                    if li == 0 and tr_ < 0.5:                          # 2026-12-19: the very first frame already shows the
                        d_ = ONESHOTS.get(r.get("do"), 0.35)           # move under way (the review: 'first frame is idle'):
                        tr_ = max(-0.45, -0.3 * d_, tr_ - 0.55)        # a hop a third done, arms half way into a gesture
                    acting(r, r["who"], tr_)
                acted_now[0] = True
                for ev in b.get("map") or []:                          # map events land on a spoken word
                    te = word_at(b, a, t, dur, ev["word"], float(ev.get("at", 0.0))) if ev.get("word") else t + float(ev.get("at", 0.0)) * dur
                    add_map(ev, te + float(ev.get("after", 0.0)))
                if b.get("callout"):                                   # a price or a year, held to the end of the line
                    co = b["callout"]
                    te = word_at(b, a, t, dur, co["word"], float(co.get("at", 0.0))) if co.get("word") else t + float(co.get("at", 0.0)) * dur
                    sh["overlays"].append({"kind": "callout", "t": round(te, 3), "until": round(t + dur + float(co.get("hold", 0.5)), 3),
                                           **{k: v for k, v in co.items() if k in ("text", "sub", "style", "x", "y", "size")}})
                    sfx.append([te, co.get("sfx", "pop"), 0.7])
                if b.get("callout_sub"):                               # the small line under the last callout lands on a later word
                    cs = b["callout_sub"]
                    last = next((o for o in reversed(sh["overlays"]) if o["kind"] == "callout"), None)
                    if last:
                        te = word_at(b, a, t, dur, cs["word"], 0.0) if cs.get("word") else t
                        last["sub_t"] = round(te, 3)
                        if cs.get("text"):
                            last["sub"] = cs["text"]
                        last["until"] = max(last["until"], round(t + dur + float(cs.get("hold", 0.6)), 3))
                        sfx.append([te, "tick", 0.5])
                if b.get("sfx"):
                    sfx.append([t, b["sfx"], 0.8])
                cap = b.get("caption") or b["text"]
                lines.append({"i": li, "who": NARRATOR, "text": b["text"], "caption": cap, "t0": round(t, 3), "t1": round(t + dur, 3),
                              "wav": a.get("wav", ""), "env": a.get("env", []), "visemes": [], "shot": si,
                              "cap_y": b.get("cap_y", CAPTION_Y), "key": b.get("key") or [],
                              "chunks": caption_chunks(cap, t, t + dur, a.get("words"))})
                li += 1
                t += dur + float(b.get("gap", a.get("gap", 0.3))) * gap_k   # recorded together = the natural pause
            elif typ == "effect":
                ex = 100 + float(b.get("x", 0.5)) * (WORLD_W - 200)
                sh["effects"].append([round(t, 3), b["kind"], ex])
                s_fx = {"explosion": [("boom", 1.0)], "fireworks": [("pop", 0.6), ("sparkle", 0.6)], "flash": [("whoosh", 0.5)],
                        "lightning": [("thunder", 1.0)], "splash": [("splash", 0.8)], "smoke_puff": [("whoosh", 0.4)],
                        "sparkle": [("sparkle", 0.6)], "dust": [("thud", 0.5)], "gust": [("wind", 0.8)], "ash": [],
                        "sand": [], "alarm": [("alarm", 0.7)], "confetti": [("pop", 0.8), ("sparkle", 0.5)]}.get(b["kind"], [])
                if b.get("silent"):
                    s_fx = []
                for name, g in s_fx:
                    sfx.append([t, name, g])
                if b["kind"] in ("explosion", "lightning"):
                    sh["shakes"].append([round(t, 3), 1.0])
                if b.get("wait"):
                    t += float(b.get("dur", 0.6))
            elif typ == "line":
                a = audio[li]
                who = b["who"]
                dur = float(a["dur"])
                look = b.get("look")
                if not look:                                         # talk to whoever spoke last, or the nearest other character
                    others = [w for w, s_ in state.items() if s_["visible"] and w != who]
                    if last_speaker in others:
                        look = last_speaker
                    elif others:
                        look = min(others, key=lambda w: abs(state[w]["x"] - st(who)["x"]))
                    else:
                        look = "camera"
                acting({**b, "look": look}, who, t, speaker=who)
                reacted = set()
                for r in b.get("react") or []:
                    acting(r, r["who"], t + float(r.get("at", 0.3)) * dur)
                    reacted.add(r["who"])
                rnd = random.Random(li * 7 + 1)
                for w, s_ in state.items():                           # everyone else turns to listen
                    if s_["visible"] and w != who and w not in reacted and s_["look"] != who:
                        acting({"look": who}, w, t + rnd.uniform(0.05, 0.3))
                cap = b.get("caption") or b["text"]
                lines.append({"i": li, "who": who, "text": b["text"], "caption": cap, "t0": round(t, 3), "t1": round(t + dur, 3),
                              "wav": a.get("wav", ""), "env": a.get("env", []), "visemes": a.get("visemes", []), "shot": si,
                              "cap_y": b.get("cap_y", CAPTION_Y), "key": b.get("key") or [], "chunks": caption_chunks(cap, t, t + dur),
                              "tone": b.get("tone")})
                li += 1
                last_speaker = who
                t += dur + float(b.get("gap", 0.2)) * gap_k
            elif typ == "action":
                who, do = b["who"], b["do"]
                s_ = st(who)
                if do in MOVES:
                    if do == "enter":
                        frm = b.get("from", "left")
                        x1 = settle(who, stage_x(b["to"]))
                        if frm == "top":
                            mode, x0, dur = "fall", x1, float(b.get("dur") or 0.75)
                        else:
                            x0 = -260.0 if frm == "left" else WORLD_W + 260.0
                            mode = "hop" if CAST[who].hip is None else "walk"
                            dur = float(b.get("dur") or max(0.9, abs(x1 - x0) / 620))
                        s_["visible"] = True
                        key(who, t, k="vis", v=True)
                    elif do == "exit":
                        x0 = s_["x"]
                        x1 = -280.0 if b.get("to", "left") == "left" else WORLD_W + 280.0
                        mode = "hop" if CAST[who].hip is None else "run"
                        dur = float(b.get("dur") or max(0.8, abs(x1 - x0) / 760))
                    else:
                        s_["visible"] = False
                        x0, x1 = s_["x"], settle(who, stage_x(b["to"]))
                        s_["visible"] = True
                        mode = {"walk_to": "walk", "run_to": "run", "hop_to": "hop", "slide_to": "slide", "sneak_to": "sneak",
                                "drag_to": "drag", "back_to": "back"}[do]
                        if s_.get("holding") and mode in ("walk", "run") and                                 THINGS.weight(tstate.get(s_["holding"], {}).get("kind")) >= 0.45:
                            mode = "carry"                             # a heavy thing in the arms: short, careful steps
                        if CAST[who].hip is None and mode in ("walk", "run", "sneak", "carry", "drag", "back"):
                            mode = "hop"
                        speed = GAITS[mode][8] if mode in GAITS else {"hop": 470, "slide": 900}[mode]
                        dur = float(b.get("dur") or max(0.45, abs(x1 - x0) / speed))
                    if mode in ("drag", "back"):                       # walking backwards: keep facing the way they were
                        pass
                    elif mode != "fall" and abs(x1 - x0) > 4:
                        f = 1 if x1 > x0 else -1
                        if f != s_["facing"]:
                            key(who, t, k="facing", v=f)
                            s_["facing"] = f
                    key(who, t, k="move", mode=mode, x0=round(x0, 1), x1=round(x1, 1), dur=round(dur, 3))
                    s_["x"] = x1
                    if mode == "fall":
                        sfx.append([t, "slide_down", 0.5])
                        sfx.append([t + dur * 0.62, "thud", 0.9])
                        sh["shakes"].append([round(t + dur * 0.62, 3), 0.8])
                    elif mode == "hop":
                        n = max(1, round(abs(x1 - x0) / 190))
                        for k_ in range(n):
                            sfx.append([t + dur * (k_ + 0.9) / n, "boing", 0.32])
                    elif mode in GAITS:                                # a step sound on every footfall
                        stride = GAITS[mode][0] * CAST[who].scale
                        for tf in footfalls(x0, x1, dur, stride):
                            sfx.append([t + tf, f"step:{surface(sh['scene'])}:{len(sfx) % 5}",
                                        {"run": 0.75, "sneak": 0.22, "carry": 0.6, "drag": 0.45}.get(mode, 0.5)])
                        if mode == "drag" and b.get("thing") in sh["things"]:
                            sh["things"][b["thing"]]["keys"].append({"t": round(t, 3), "do": "drag", "who": who,
                                                                    "gap": float(b.get("gap", 150))})
                            sfx.append([t, "scrape", 0.7, round(dur, 2)])
                            for h_ in b.get("with") or []:
                                sh["things"][b["thing"]]["helpers"][h_] = (round(t, 3), 9e9)
                    elif mode in ("walk", "run"):
                        sfx.append([t, "steps", 0.5, round(dur, 2)])
                    elif mode == "slide":
                        sfx.append([t, "zip", 0.6])
                    if do == "exit":
                        key(who, t + dur, k="vis", v=False)
                        s_["visible"] = False
                else:
                    tid = b.get("thing")
                    wt = THINGS.weight(tstate[tid]["kind"]) if tid in tstate else 1.0
                    dflt = ONESHOTS[do] * ((0.55 + 0.45 * wt) if do in ("lift", "put_down", "pull") else 1.0)
                    dur = float(b.get("dur") or dflt)              # light things go up quickly, heavy ones slowly
                    key(who, t, k="do", v=do, dur=dur, **({"thing": b["thing"], "w": round(wt, 2)} if b.get("thing") else {}))
                    _do_sfx(do, t, sfx, sh)
                    if do in THING_PERFS and tid in sh["things"]:
                        tk_ = {"t": round(t, 3), "do": do, "who": who, "dur": dur}
                        ts_ = tstate[tid]
                        if do == "pull":
                            tk_.update(x0=ts_["x"], x1=THINGS.world_x(b["to"]), tugs=int(b.get("tugs", 3)))
                            ts_["x"] = tk_["x1"]
                            for n_ in range(tk_["tugs"]):
                                sfx.append([t + dur * (n_ + 0.1) / tk_["tugs"], "scrape", 0.55, 0.35])
                        if do == "drop":
                            tk_["break"] = bool(b.get("break"))
                            imp = t + 0.3
                            sfx.append([imp, "stone_crack" if tk_["break"] else f"hit:{ts_['kind']}:0", 1.0])
                            sh["shakes"].append([round(imp, 3), 0.9 if tk_["break"] else 0.5 * (0.4 + 0.6 * wt)])
                            sh["effects"].append([round(imp, 3), "dust", ts_["x"]])
                            key(who, t, k="holding", v=None)
                            s_["holding"] = None
                        if do == "lift":
                            key(who, t + dur * 0.4, k="holding", v=tid)
                            s_["holding"] = tid
                            if wt >= 0.5:                              # only heavy things make the wood creak
                                sfx.append([t + dur * 0.42, "strain", 0.5 * wt, round(dur * 0.4, 2)])
                        if do == "put_down":
                            key(who, t + dur * 0.8, k="holding", v=None)
                            s_["holding"] = None
                            tk_["air"] = float(b.get("air", 0.0))
                            ts_["air"] = tk_["air"]
                            sfx.append([t + dur * 0.72, f"set:{ts_['kind']}:1", 0.5 + 0.4 * wt])
                        sh["things"][tid]["keys"].append(tk_)
                        for h_ in b.get("with") or []:
                            sh["things"][tid]["helpers"][h_] = (round(t, 3), round(t + dur, 3))
                    if do == "turn":
                        s_["facing"] = -s_["facing"]
                        key(who, t, k="facing", v=s_["facing"])
                acting({k: v for k, v in b.items() if k not in ("do",)}, who, t)
                if b.get("wait", True):
                    t += dur + 0.05
            elif typ == "pause":
                for r in b.get("react") or []:
                    acting(r, r["who"], t + float(r.get("at", 0.0)) * b["dur"])
                t += float(b["dur"]) * pause_k
            elif typ == "sfx":
                sfx.append([t, b["name"], float(b.get("gain", 0.9))] + ([float(b["dur"])] if b.get("dur") else []))
            elif typ == "hand":
                do = b["do"]
                dur = float(b.get("dur") or {"lower": 1.3, "raise": 0.9, "release": 0.1, "grab": 0.4}[do])
                hk = {"t": round(t, 3), "do": do, "dur": dur}
                if do == "lower":
                    hk["x"] = settle(b["carry"], stage_x(b.get("x", 0.5))) if b.get("carry") else stage_x(b.get("x", 0.5))
                    hk["carry"] = b.get("carry")
                    hk["low"] = bool(b.get("low")) and not b.get("carry")      # reach right down to the floor (to take a prop)
                    if b.get("carry"):
                        key(b["carry"], t, k="vis", v=True)
                        key(b["carry"], t, k="carry", v=True)
                        st(b["carry"]).update(x=hk["x"], visible=True)
                    sfx.append([t, "whoosh", 0.55])
                elif do == "release":
                    held = next((h.get("carry") for h in reversed(sh["hand"]) if h["do"] in ("lower", "grab") and h.get("carry")), None)
                    hk["who"] = held
                    if held:
                        key(held, t, k="carry", v=False)
                        sfx.append([t + 0.3, "thud", 0.9])
                        sh["shakes"].append([round(t + 0.3, 3), 0.7])
                elif do == "grab":
                    hk["carry"] = b["who"]
                    hk["x"] = st(b["who"])["x"]
                    key(b["who"], t + dur, k="carry", v=True)
                    sfx.append([t, "whoosh", 0.55])
                elif do == "raise":
                    held = next((h.get("carry") for h in reversed(sh["hand"]) if h["do"] == "grab"), None)
                    released = any(h["do"] == "release" for h in sh["hand"])
                    if held and not released:
                        key(held, t + dur, k="vis", v=False)
                        st(held)["visible"] = False
                    sfx.append([t, "whoosh", 0.4])
                sh["hand"].append(hk)
                if b.get("wait", True) and do != "release":
                    t += dur
            elif typ == "item":
                ik = {"t": round(t, 3), "id": b["id"], "kind": b.get("kind", "ticket"), "do": b["do"]}
                if "x" in b:
                    ik["x"] = stage_x(b["x"])
                if b.get("who"):
                    ik["who"] = b["who"]
                sh["items"].append(ik)
                if b["do"] == "drop":
                    sfx.append([t, "slide_down", 0.4])
                    sfx.append([t + 0.55, "tick", 0.8])
                    t += 0.6
                elif b["do"] in ("place", "give"):
                    sfx.append([t, "pop", 0.6])
                elif b["do"] == "toss":                                  # flipped up from the hand, caught again
                    ik["dur"] = float(b.get("dur", 1.1))
                    ik["height"] = float(b.get("height", 520))
                    sfx.append([t, "coin", 0.9])
                    sfx.append([t + ik["dur"] - 0.05, "tick", 0.7])
                    if b.get("wait", False):
                        t += ik["dur"]
            elif typ == "prop":                                          # a prop moves, turns, rises or changes (lit, broken...)
                pid = b["id"]
                ps = pstate[pid]
                dur = float(b.get("dur", 0.0 if not b.get("to") else 1.0))
                tk = round(t + float(b.get("delay", 0.0)), 3)
                if b.get("to"):                                          # a move waits for the previous move of this prop to finish
                    tk = max(tk, round(ps.get("busy", 0.0), 3))
                    ps["busy"] = tk + dur
                pk = {"t": tk, "dur": max(dur, 0.001), "ease": b.get("ease", "in_out"),
                      "ease_air": b.get("ease_air"), "ease_rot": b.get("ease_rot")}
                to = b.get("to") or {}
                if "x" in to:
                    pk["x0"], pk["x1"] = ps["x"], 100 + float(to["x"]) * (WORLD_W - 200)
                    ps["x"] = pk["x1"]
                if "air" in to:
                    pk["a0"], pk["a1"] = ps["air"], float(to["air"])
                    ps["air"] = pk["a1"]
                if "rot" in to:
                    pk["r0"], pk["r1"] = ps["rot"], float(to["rot"])
                    ps["rot"] = pk["r1"]
                for c_ in to:                                            # a machine's own controls (pull, bed, printed...)
                    if c_ in ps.get("n", {}):
                        pk.setdefault("n", {})[c_] = (ps["n"][c_], float(to[c_]))
                        ps["n"][c_] = float(to[c_])
                if b.get("by"):                                          # someone's hands work it (machines.operate)
                    sh.setdefault("operate", []).append({"who": b["by"], "id": pid, "t0": tk, "t1": round(tk + dur, 3)})
                if b.get("set"):
                    pk["set"] = dict(b["set"])
                    ps["set"].update(b["set"])
                sh["props"][pid]["keys"].append(pk)
                if b.get("sfx"):
                    sd = b.get("sfx_dur") or (dur if b["sfx"] in ("press", "creak", "engine") and dur > 0 else None)
                    sfx.append([tk, b["sfx"], float(b.get("gain", 0.8))] + ([float(sd)] if sd else []))   # a press bites when the pull ends
                if b.get("land"):                                        # touches down at the end: dust and a bump
                    sh["effects"].append([round(tk + dur, 3), "dust", ps["x"]])
                    sh["shakes"].append([round(tk + dur, 3), float(b.get("land", 0.6))])
                    sfx.append([tk + dur, "thud", 0.7])
                if b.get("wait", True):
                    t = max(t, tk + dur)
            elif typ == "thing":                                         # a thing moves by itself: falls, slides, appears
                tid = b["id"]
                ts_ = tstate[tid]
                tk_ = {"t": round(t, 3), "do": b["do"]}
                if b["do"] == "fall":
                    tk_.update(vx=float(b.get("vx", 0.0)), vy=float(b.get("vy", 0.0)), spin=float(b.get("spin", 0.0)),
                               **{"break": bool(b.get("break"))})
                    imp = t + math.sqrt(max(0.0, 2 * ts_["air"] / THINGS.G))
                    sfx.append([imp, "stone_crack" if b.get("break") else f"hit:{ts_['kind']}:2", 1.0])
                    sh["shakes"].append([round(imp, 3), 1.0 if b.get("break") else 0.6])
                    sh["effects"].append([round(imp, 3), "dust", ts_["x"]])
                    for r in b.get("react") or []:                       # people react to the crash, not to the push
                        acting(r, r["who"], imp + float(r.get("at", 0.0)))
                    ts_["air"] = 0.0
                    if b.get("wait", True):
                        t = imp + 0.1
                elif b["do"] == "move":
                    to = b.get("to") or {}
                    tk_.update(dur=float(b.get("dur", 0.8)), x0=ts_["x"], a0=ts_["air"], r0=0.0,
                               x1=THINGS.world_x(to["x"]) if "x" in to else ts_["x"], a1=float(to.get("air", ts_["air"])),
                               r1=float(to.get("rot", 0.0)))
                    ts_["x"], ts_["air"] = tk_["x1"], tk_["a1"]
                    if b.get("wait", False):
                        t += tk_["dur"]
                sh["things"][tid]["keys"].append(tk_)
            elif typ == "photo":                                         # click: the picture freezes into an old photograph
                sh["photo"] = {"t": round(t, 3), "dur": float(b.get("dur", 2.2)), "caption": b.get("caption", "")}
                sfx.append([t, "click", 1.0])
                t += float(b.get("dur", 2.2)) if b.get("wait", False) else 0.0
            elif typ == "compare":                                       # two bars: a number next to something familiar
                sh["overlays"].append({"kind": "compare", "t": round(t, 3), "dur": float(b.get("dur", 3.5)),
                                       "a": b["a"], "b": b["b"], "unit": b.get("unit", "")})
                sfx.append([t, "whoosh", 0.4])
            elif typ == "versus":                                        # side-by-side panels: A next to B, counting up
                sh["overlays"].append({"kind": "versus", "t": round(t, 3), "dur": float(b.get("dur", 3.8)),
                                       "a": b["a"], "b": b["b"], "title": b.get("title", "")})
                sfx.append([t, "whoosh", 0.4])
                sfx.append([t + 0.55, "pop", 0.5])
                sfx.append([t + 1.2, "tick", 0.5])
            elif typ == "shake":
                sh["shakes"].append([round(t, 3), float(b.get("amount", 1.0))])
            elif typ == "bell":
                sh["bell"] = round(t, 3)
                sfx.append([t, "ding", 1.0])
                t += 0.25
            elif typ == "music":
                music.append([round(t, 3), b["mood"]])
            elif typ == "map":
                te = t + float(b.get("delay", 0.0))
                add_map(b, te)
                if b.get("wait", False):
                    t = max(t, te + float(b.get("dur", 0.0) or 0.0))
            elif typ == "callout":
                te = t + float(b.get("delay", 0.0))
                sh["overlays"].append({"kind": "callout", "t": round(te, 3), "until": round(te + float(b.get("dur", 2.5)), 3),
                                       **{k: v for k, v in b.items() if k in ("text", "sub", "style", "x", "y", "size")}})
                sfx.append([te, b.get("sfx", "pop"), 0.7])
                if b.get("wait", False):
                    t = te + float(b.get("dur", 2.5))
            elif typ == "document":                                     # close-up of a paper that opens and is signed
                ov = {"kind": "document", "t": round(t, 3), "sign": [round(t + float(x), 3) for x in b.get("sign") or []], "until": None}
                sh["overlays"].append(ov)
                sfx.append([t, "paper", 0.8])
                for ts_ in ov["sign"]:
                    sfx.append([ts_, "quill", 0.8, 0.9])
        t += float(shot.get("hold", 0.15)) + float(fix.get("hold", 0.0))
        sh["t1"] = round(t, 3)
        sh["atlas"].sort(key=lambda e: e["t"])
        for ov in sh["overlays"]:
            if ov["kind"] == "document" and ov["until"] is None:
                ov["until"] = sh["t1"] + 0.05
        shots.append(sh)
        if not sh["screen"]:                                           # background sound for the place (fire, sea, wind)
            kinds = {p.get("kind") for p in scene.get("props") or []}
            amb = "crackle" if kinds & {"fire", "campfire"} else ("waves" if scene.get("far") == "sea" or scene.get("ground") == "deck" else
                                                                  ("wind" if scene.get("weather") in ("rain", "snow") or scene.get("sky") == "storm" else None))
            if amb:
                sfx.append([round(t0, 3), amb, 0.3, round(t - t0 + 0.4, 2)])

    # no closing card: a short hold on the final action with a small logo over it
    end_t0 = t + 0.1
    # the last moment asks for a comment (or promises part 2): comments and follows push a Short to more people (2026-11-29)
    end_text = (script.get("end_text") or ("PART 2 NEXT - FOLLOW!" if script.get("part") == 1 else "")
                or str(script.get("end_question") or "").strip().upper()[:28] or "FOLLOW FOR MORE")
    total = end_t0 + float(script.get("end_hold", 1.4 if end_text == "FOLLOW FOR MORE" else 2.0))   # time to read a question
    shots[-1]["t1"] = round(total, 3)
    if script.get("cliffhanger"):
        sfx.append([end_t0 - 0.05, "sting", 0.95])
    extras = moments(script, lines)
    for k in ("guess", "answer", "mascot"):
        if extras.get(k):
            sfx.append([extras[k]["t"] + (0.1 if k == "mascot" else 0.0), {"guess": "tick", "answer": "ding", "mascot": "pop"}[k], 0.45])
    tl = {"fps": 30, "duration": round(total, 3), "day": script.get("day", 0), "number": script.get("number", 0),
          "title": script.get("title", ""), "hook": (script.get("hook") or "").strip()[:32], "shots": shots, "lines": lines, "cast": script.get("cast") or {},
          "date": script.get("date", ""), "place": script.get("place", ""),
          "sfx": [[round(s[0], 3)] + list(s[1:]) for s in sorted(sfx, key=lambda s: s[0])],
          "music": music, "end": {"t0": round(end_t0, 3), "text": end_text}, "tune": tune, **extras}
    for sh in shots:
        sh["hash"] = shot_hash(tl, sh)
    return tl


def moments(script: dict, lines: list) -> dict:
    """The quiz moment and the owl's visit (2026-11-29), placed on the narration's real timing.
    script "guess": {"line": n, "answer_line": m, "text": "GUESS HOW LONG?"}  (line 1 = the first narration line)
    script "mascot": {"line": n, "mood": "gasp"|"laugh"|"think"|"wow"}. Anything missing or out of range is left out."""
    narr = sorted((ln for ln in lines if ln.get("who") == NARRATOR), key=lambda ln: ln["t0"])
    out: dict = {}

    def at(n):
        try:
            n = int(n)
        except (TypeError, ValueError):
            return None
        return narr[n - 1] if 1 <= n <= len(narr) else None
    g = script.get("guess") if isinstance(script.get("guess"), dict) else {}
    ask, ans = at(g.get("line")), at(g.get("answer_line"))
    q = str(g.get("text") or "").strip().upper()[:26]
    if ask and ans and q and ans["t0"] > ask["t1"]:
        out["guess"] = {"t": round(ask["t0"], 3), "dur": round(min(3.4, max(2.4, ans["t0"] - ask["t0"])), 3), "text": q}
        out["answer"] = {"t": round(ans["t0"], 3), "dur": 1.6}
    m = script.get("mascot") if isinstance(script.get("mascot"), dict) else {}
    ln = at(m.get("line"))
    if ln and ln is not narr[0]:
        from .mascot import MOODS
        out["mascot"] = {"t": round(ln["t0"] + 0.15, 3), "mood": m.get("mood") if m.get("mood") in MOODS else "gasp"}
    return out


def footfalls(x0: float, x1: float, dur: float, stride: float) -> list[float]:
    """Seconds after the start of a move when a foot lands (every half stride of distance, on the eased path)."""
    out, nxt = [], stride * 0.5
    dist = abs(x1 - x0)
    steps = max(8, int(dur * 120))
    for i in range(1, steps + 1):
        u = i / steps
        if dist * ease_in_out(u) >= nxt:
            out.append(round(u * dur, 3))
            nxt += stride * 0.5
    return out


def surface(scene: dict) -> str:
    """What the feet land on, for the footstep sound: concrete, wood, grass, snow, carpet, dirt or 'moon' (synth)."""
    if scene.get("type") == "indoor":
        return {"wood": "wood", "carpet": "carpet"}.get(scene.get("floor", "wood"), "concrete")
    g = scene.get("ground", "grass")
    return {"grass": "grass", "snow": "snow", "deck": "wood", "cobbles": "concrete", "ice": "concrete",
            "dirt": "dirt", "mud": "dirt", "sand": "dirt"}.get(g, "moon")


def _do_sfx(do: str, t: float, sfx: list, sh: dict) -> None:
    if do == "jump":
        sfx.append([t + 0.1, "boing", 0.55])
    elif do == "hop":
        sfx.append([t, "boing", 0.35])
    elif do == "ring":
        sfx.append([t, "ring", 0.6])
    elif do == "faint":
        sfx.append([t + 0.1, "slide_down", 0.5])
        sfx.append([t + 0.55, "thud", 0.8])
        sh["shakes"].append([round(t + 0.55, 3), 0.5])
    elif do == "spin":
        sfx.append([t, "whoosh", 0.5])
    elif do == "cheer_jump":
        sfx.append([t + 0.18, "boing", 0.5])
    elif do == "collapse":
        sfx.append([t + 0.05, "slide_down", 0.45])
        sfx.append([t + 0.45, "thud", 0.7])
    elif do == "double_take":
        sfx.append([t + 0.25, "zip", 0.4])
    elif do == "startle":
        sfx.append([t + 0.12, "whoosh", 0.35])
    elif do == "stumble":
        sfx.append([t + 0.05, "scratch", 0.35])
        sfx.append([t + 0.42, f"step:{surface(sh['scene'])}:3", 0.8])


def min_gap(a: str, b: str) -> float:
    return CAST[a].reach_w * CAST[a].scale + CAST[b].reach_w * CAST[b].scale + 28


def shot_hash(tl: dict, sh: dict) -> str:
    """Changes only when something visible in this shot changes, so untouched shots are not drawn again."""
    lines = [{k: v for k, v in ln.items() if k != "wav"} for ln in tl["lines"] if ln["t1"] > sh["t0"] and ln["t0"] < sh["t1"]]
    blob = json.dumps([{k: v for k, v in sh.items() if k != "hash" and not k.startswith("_")}, lines, tl["day"], tl["end"], tl["title"], tl.get("hook", ""), tl["number"],
                       tl.get("cast"), tl.get("guess"), tl.get("answer"), tl.get("mascot"), RENDER_VERSION], sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


def shot_at(tl: dict, t: float) -> dict:
    for sh in tl["shots"]:
        if t < sh["t1"]:
            return sh
    return tl["shots"][-1]


# ================================================================ timeline -> pose
def _blinks(who: str, number: int) -> list[float]:
    rnd = random.Random(f"{who}{number}")
    out, t = [], rnd.uniform(0.8, 2.5)
    while t < 90:
        out.append(t)
        t += rnd.uniform(1.8, 4.6)
        if rnd.random() < 0.18:
            out.append(t + 0.24)                                       # a double blink now and then
    return out


_blink_cache: dict = {}


REACT_EFFECTS = {"explosion": 1.0, "lightning": 1.0, "flash": 0.7, "splash": 0.6, "smoke_puff": 0.4, "fireworks": 0.3, "confetti": 0.3,
                 "dust": 0.3, "alarm": 0.5}
REACT_DOS = {"faint": 0.5, "collapse": 0.5, "stumble": 0.4, "drop": 0.3, "startle": 0.3, "cheer_jump": 0.3}
REACT_HOLD = 1.1          # seconds the glance holds before the eyes go back


def react_event(sh: dict, who: str, t: float, t_look: float):
    """The latest sudden thing in this shot that `who` should react to at time t: (time, x, strength), or None.
    Effects (an explosion, a flash) and big moves by other people (someone faints, collapses, trips) count. A look the
    writer gave after the event wins."""
    best = None
    for e in sh.get("effects") or []:
        if e[1] in REACT_EFFECTS and 0 <= t - e[0] < REACT_HOLD + 0.5 and e[0] > t_look:
            if best is None or e[0] > best[0]:
                best = (e[0], float(e[2]), REACT_EFFECTS[e[1]])
    for o, och in sh["chars"].items():
        if o == who:
            continue
        for k in och["keys"]:
            if k.get("k") == "do" and k.get("v") in REACT_DOS and 0 <= t - k["t"] < REACT_HOLD + 0.5 and k["t"] > t_look:
                if best is None or k["t"] > best[0]:
                    best = (k["t"], _x_only(och, k["t"]), REACT_DOS[k["v"]])
    return best


def _line_for(tl: dict, who: str, t: float):
    for ln in tl["lines"]:
        if ln["who"] == who and ln["t0"] <= t < ln["t1"] + 0.06:
            return ln
    return None


def _look_vec(tl, sh, who, target, facing, x, t):
    """(look x, look y, turn) in the character's own space (x positive = the way they face)."""
    if target == "camera":
        return 0.0, 0.0, 0.12
    if target == "up":
        return 0.15, -0.9, 0.3
    if target == "down":
        return 0.15, 0.85, 0.3
    if target in ("left", "right"):
        return 0.8, 0.0, 0.7
    if target == "away":
        return -0.85, 0.15, 0.2
    if target == "hand":
        hs = hand_at(tl, sh, t)
        if hs:
            return clamp((hs["x"] - x) * facing / 300, -0.9, 0.9), -0.85, 0.35
        return 0.1, -0.9, 0.3
    if isinstance(target, str) and target.startswith("@") and target[1:] in (sh.get("things") or {}):
        lp = THINGS.look_point(None, sh, target[1:], t)                  # eyes on a thing (a stone, a crate...)
        if lp is None:
            return 0.0, 0.0, 0.12
        rig_ = CAST[who]
        eye_y = FLOOR_Y - (-rig_.face[1]) * rig_.scale
        dx_ = (lp[0] - x) * facing
        side = 1.0 if dx_ >= 0 else -1.0
        up = clamp((lp[1] - eye_y) / max(220.0, abs(dx_) + 120), -0.95, 0.95)
        return 0.7 * side, up, 0.5
    if isinstance(target, str) and target.startswith("@"):            # eyes follow a moving prop (a plane, a ship...)
        ps = prop_at(sh, target[1:], t)
        if ps is None:
            return 0.0, 0.0, 0.12
        kind = next((p.get("kind") for p in (sh["scene"].get("props") or []) if p.get("id") == target[1:]), "")
        hgt = PROP_BOX.get(kind, (150, 300))[1] * 0.5 + ps["air"]
        dx_ = (ps["x"] - x) * facing
        side = 1.0 if dx_ >= 0 else -1.0
        up = clamp(-(hgt - 330) / max(260.0, abs(dx_)), -0.95, 0.6)
        return 0.75 * side, up, 0.55
    other = sh["chars"].get(target)
    if other is None:
        return 0.0, 0.0, 0.12
    ox = _x_only(other, t)
    my, oy = CAST[who], CAST[target]
    dy = ((-oy.face[1] * oy.scale) - (-my.face[1] * my.scale)) / 420.0     # positive = the other face is higher
    side = 1.0 if (ox - x) * facing >= 0 else -1.0
    return 0.8 * side, clamp(-dy, -0.7, 0.7), 0.62


def _x_only(ch: dict, t: float) -> float:
    x = ch["init"]["x"]
    for k in ch["keys"]:
        if k.get("k") == "move" and k["t"] <= t:
            u = clamp((t - k["t"]) / k["dur"])
            x = lerp(k["x0"], k["x1"], ease_in_out(u) if k["mode"] != "fall" else 1.0)
    return x


def _smooth(u: float) -> float:
    u = clamp(u)
    return u * u * (3 - 2 * u)


def _gait(mode: str, rig, d0: float, d1: float, dirsign: int, t: float) -> dict:
    """Planted-foot walking: each foot stays put on the ground while the body passes over it, then swings forward.
    The cycle is driven by DISTANCE, so feet never slide however the move eases in and out."""
    stride_w, sf, lift_h, bob, lean, crouch, bend, swing, _ = GAITS[mode]
    S = stride_w * rig.scale
    ph = d0 / S
    amt = min(1.0, (d0 + 6) / (S * 0.35), (d1 + 6) / (S * 0.35))
    feet = []
    for i, side in enumerate((-1, 1)):
        q = (ph + (0.5 if side < 0 else 0.0)) % 1.0
        if q < sf:                                                          # planted: slides back under the body
            rel, up = S * sf * (0.5 - q / sf), 0.0
        else:                                                               # swinging forward, lifted
            v = (q - sf) / (1 - sf)
            rel, up = -S * sf / 2 + S * sf * _smooth(v), lift_h * math.sin(math.pi * v)
        base = side * rig.hip[0] * 0.8
        feet.append((base + rel * dirsign / rig.scale * amt, up * amt))
    low = math.cos(2 * math.pi * ph * 2) * 0.5 + 0.5                        # 1 at each footfall: weight drops onto it
    return {"feet": feet, "swing": (2 * math.pi * ph, swing * amt), "crouch": (crouch + bob * low) * amt,
            "bend": bend * amt, "lean": lean * amt, "ph": ph, "amt": amt}


def _perf(v: str, u: float, dur: float, t: float, f: int, w: float = 1.0) -> dict:
    """_perf_body, scaled by how heavy the thing is (things.WEIGHT, 1 = the Stone of Destiny): a light thing is picked up
    with a shallow dip and no strain; a heavy one with a deep squat, a shaking effort and a slow rise (2026-11-29)."""
    o = _perf_body(v, u, dur, t, f)
    if v in ("lift", "pull", "put_down") and w < 0.999:
        k = 0.5 + 0.5 * w
        for n in ("crouch", "stance"):
            if n in o:
                o[n] *= k
        if "bend" in o:
            o["bend"] *= 0.6 + 0.4 * w
        if "dx" in o:
            o["dx"] *= k
        o["tremble"] = o.get("tremble", 0.0) * max(0.0, (w - 0.3) / 0.7) ** 1.5
        if o.get("expr") == "strain" and w < 0.55:
            o["expr"] = None                                   # no gritted teeth for a bucket
    return o


def _perf_body(v: str, u: float, dur: float, t: float, f: int) -> dict:
    """The body of a physical action at progress u (0-1): anticipation, the effort itself, and the follow-through."""
    o: dict = {}
    if v == "lift":
        # look and set the feet / squat and reach down / grip and strain / rise slowly / weight settles / hold
        o["stance"] = 26 * _smooth(u / 0.15)
        if u < 0.15:
            o["crouch"] = 6 * _smooth(u / 0.15)
        elif u < 0.35:
            a = _smooth((u - 0.15) / 0.2)
            o["crouch"], o["bend"] = lerp(6, 46, a), 32 * a
        elif u < 0.45:
            o["crouch"], o["bend"] = 46 + math.sin(t * 40) * 1.5, 32
            o["tremble"] = 0.6
            o["expr"] = "strain"
        elif u < 0.8:
            a = _smooth((u - 0.45) / 0.35) ** 1.3
            o["crouch"], o["bend"] = lerp(46, 10, a), lerp(32, -6, a)
            o["tremble"] = 1.0
            o["expr"] = "strain"
            o["face_dy"] = 4
        elif u < 0.9:
            a = (u - 0.8) / 0.1
            o["crouch"], o["bend"] = 10 + 12 * math.sin(a * math.pi * 0.9), -6 + 4 * a
            o["tremble"] = 0.6
        else:
            o["crouch"], o["bend"] = 12, -2
        o["grip"] = _smooth((u - 0.2) / 0.15)
    elif v == "pull":
        # set the feet / grip / three tugs, leaning back each time / the last one gives
        o["stance"] = 34 * _smooth(u / 0.1)
        n = 3
        k = clamp((u - 0.12) / 0.88) * n
        f_ = k - int(k) if k < n else 1.0
        tug = math.sin(clamp(f_ / 0.55) * math.pi) if u > 0.12 else 0.0
        o["crouch"] = 22 + 8 * tug
        o["bend"] = -8 - 16 * tug
        o["lean"] = -3 - 5 * tug
        o["tremble"] = 0.7 if u > 0.12 else 0.0
        o["expr"] = "strain" if u > 0.12 else None
        o["grip"] = _smooth(u / 0.12)
        o["dx"] = -10 * tug
    elif v == "put_down":
        if u < 0.72:
            a = _smooth(u / 0.72)
            o["crouch"], o["bend"] = lerp(12, 44, a), lerp(-2, 28, a)
            o["stance"] = 24
            o["tremble"] = 0.5
        else:
            a = _smooth((u - 0.72) / 0.28)
            o["crouch"], o["bend"] = lerp(44, 0, a), lerp(28, 0, a)
            o["stance"] = 24 * (1 - a)
        o["grip"] = 1.0 - _smooth((u - 0.74) / 0.12)
    elif v == "drop":
        a = math.sin(clamp(u / 0.3) * math.pi / 2) * (1 - _smooth((u - 0.45) / 0.55))
        o["crouch"], o["bend"], o["lean"] = 4 * a, -14 * a, -4 * a
        o["dx"] = -26 * a
        o["grip"] = 0.0
        o["expr"] = "scared" if u < 0.7 else None
    elif v == "reach":
        a = _smooth(u / 0.4) * (1 - _smooth((u - 0.8) / 0.2))
        o["bend"], o["crouch"], o["stance"] = 18 * a, 8 * a, 12 * a
        o["grip"] = a
    elif v == "startle":
        # tiny crouch (anticipation), jump back, land with a squash, settle
        if u < 0.15:
            o["squash"] = 0.12 * math.sin(u / 0.15 * math.pi / 2)
            o["crouch"] = 10 * (u / 0.15)
        elif u < 0.6:
            a = (u - 0.15) / 0.45
            o["lift"] = 4 * 46 * a * (1 - a)
            o["dx"] = -40 * _smooth(a)
            o["bend"] = -10 * math.sin(a * math.pi)
            o["squash"] = -0.08 * math.sin(a * math.pi)
        else:
            a = (u - 0.6) / 0.4
            o["dx"] = -40
            o["squash"] = 0.14 * math.sin(clamp(a / 0.4) * math.pi) * (1 - a)
            o["crouch"] = 14 * (1 - _smooth(a))
        o["expr"] = "surprised"
    elif v == "stumble":
        if u < 0.35:
            a = _smooth(u / 0.35)
            o["lean"], o["bend"], o["dx"] = 14 * a, 18 * a, 26 * a
        elif u < 0.6:
            a = (u - 0.35) / 0.25
            o["lean"], o["bend"], o["dx"] = 14 - 18 * a, 18 - 20 * a, 26 + 24 * a
            o["lift"] = math.sin(a * math.pi) * 18
        else:
            a = _smooth((u - 0.6) / 0.4)
            o["lean"], o["bend"], o["dx"] = -4 * (1 - a), -2 * (1 - a), 50
            o["crouch"] = 12 * (1 - a)
        o["expr"] = "scared" if u < 0.6 else None
    elif v == "relief":
        a = math.sin(clamp(u / 0.5) * math.pi / 2) * (1 - 0.6 * _smooth((u - 0.6) / 0.4))
        o["crouch"], o["bend"] = 12 * a, 10 * a
        o["face_dy"] = 6 * a
        o["expr"] = "relieved"
    elif v == "peek":
        a = _smooth(u / 0.3) * (1 - _smooth((u - 0.75) / 0.25))
        o["bend"], o["dx"], o["crouch"] = 16 * a, 22 * a, 10 * a
    elif v == "lean_close":                                               # leaning in to someone close by
        a = _smooth(u / 0.35)
        o["bend"], o["dx"] = 6 * a, 6 * a
    elif v == "brace":
        a = _smooth(u / 0.25) * (1 - _smooth((u - 0.8) / 0.2))
        o["crouch"], o["stance"], o["bend"] = 20 * a, 30 * a, 6 * a
    elif v == "wipe_brow":
        a = math.sin(clamp(u) * math.pi)
        o["face_dy"] = 3 * a
        o["expr"] = "relieved"
    return o


# ---- follow-through (2026-11-29): loose things (hat, long hair, a coat's hem) trail the head and settle afterwards.
# A damped spring is driven by how the head accelerates; it is run forward from the start of the shot at 60 Hz, so
# every frame gets the same answer whichever process draws it.
DRAG_HZ, DRAG_ZETA, DRAG_GAIN, DRAG_MAX = 2.4, 0.32, 0.0026, 10.0      # wobble speed, damping, degrees per px/s2, limit
_drag_cache: dict = {}


def _drag_at(tl: dict, sh: dict, who: str, t: float) -> tuple[float, float]:
    """(angle in degrees the loose parts trail by, in world terms; small vertical bounce in px) at time t."""
    key = (tl.get("number"), sh.get("index"), sh.get("hash"), who)
    st = _drag_cache.get(key)
    if st is None:
        if len(_drag_cache) > 64:
            _drag_cache.clear()
        st = _drag_cache[key] = {"n": 0, "out": [(0.0, 0.0)], "hist": [], "th": 0.0, "w": 0.0, "y": 0.0, "v": 0.0}
    dt = 1 / 60
    t0 = float(sh.get("t0", 0.0))
    need = int(max(0.0, t - t0) / dt) + 1
    om = 2 * math.pi * DRAG_HZ
    rig = CAST[who]
    while st["n"] < need:
        tt = t0 + st["n"] * dt
        p = pose_at(tl, sh, who, tt, _inner=True)
        if p is not None:                       # whole-body moves (and a third of the head's), not nods or shakes
            bx, by = p["x"], p["y"] - p.get("lift", 0.0) + p.get("crouch", 0.0) * p["scale"]
            qx, qy = rig.head_world(p)
            hx, hy = bx + (qx - bx) * 0.3, by + (qy - by) * 0.3
        else:                                    # off stage: nothing to follow; start fresh when they appear
            st["hist"].clear()
            st["th"] = st["w"] = st["y"] = st["v"] = 0.0
            st["out"].append((0.0, 0.0))
            st["n"] += 1
            continue
        # the head position is smoothed first (about 0.1 s), so effort shakes, talking and nods don't rattle the hat:
        # only real moves of the whole body (steps, jumps, startles, bending to lift) do
        if not st["hist"]:
            st["sx"], st["sy"] = hx, hy
        st["sx"] += (hx - st["sx"]) * 0.28
        st["sy"] += (hy - st["sy"]) * 0.28
        st["hist"].append((st["sx"], st["sy"]))
        h = st["hist"]
        ax = ay = 0.0
        if len(h) >= 3:
            ax = (h[-1][0] - 2 * h[-2][0] + h[-3][0]) / (dt * dt)
            ay = (h[-1][1] - 2 * h[-2][1] + h[-3][1]) / (dt * dt)
            ax, ay = clamp(ax, -4000, 4000), clamp(ay, -4000, 4000)
        # angle: pushed against the acceleration (the hat is left behind), pulled back to rest by the spring
        st["w"] += dt * (-om * om * st["th"] - 2 * DRAG_ZETA * om * st["w"] - DRAG_GAIN * om * om * ax)
        st["th"] += dt * st["w"]
        st["v"] += dt * (-om * om * st["y"] - 2 * DRAG_ZETA * om * st["v"] - 0.0011 * om * om * ay)
        st["y"] += dt * st["v"]
        st["out"].append((clamp(st["th"], -DRAG_MAX, DRAG_MAX), clamp(st["y"], -8.0, 8.0)))
        st["n"] += 1
        if len(h) > 4:
            del h[0]
    i = min(len(st["out"]) - 1, max(0, int((t - t0) / dt)))
    return st["out"][i]


def _weight_shift(who: str, t: float) -> float:
    """-1..1: which leg a standing person rests on. Changes every few seconds, eased (contrapposto)."""
    seed = (sum(map(ord, who)) % 23) * 0.53
    period = 3.6 + (sum(map(ord, who)) % 5) * 0.45
    k = math.floor((t + seed) / period)
    side = lambda n: 1.0 if math.sin(n * 7.13 + seed) >= 0 else -1.0
    u = clamp(((t + seed) - k * period) / 0.7)
    return lerp(side(k - 1), side(k), _smooth(u))


def pose_at(tl: dict, sh: dict, who: str, t: float, _inner: bool = False) -> dict | None:
    """Everything the rig needs to draw `who` at time t, or None when they are not on stage."""
    ch = sh["chars"].get(who)
    if ch is None:
        return None
    rig = CAST[who]
    init = ch["init"]
    x = init["x"]
    vis = init["visible"]
    expr_a = expr_b = init["expr"]
    t_expr = -9.0
    ga = gb = init["gesture"]
    t_g = -9.0
    look_a = look_b = init["look"]
    t_look = -9.0
    f_a = f_b = init["facing"]
    t_f = -9.0
    lift = squash = lean = face_dx = face_dy = dx = 0.0
    walk = walk_amt = 0.0
    spin = 1.0
    scale_pop = 1.0
    special = {}
    emote = None
    carried = False
    t_drop = None
    hold = None
    crouch = bend = stance = 0.0                                          # knees, waist, feet apart (2026-11-29)
    feet = None
    swing = (0.0, 0.0)
    holding = None
    t_hold = -9.0
    ride = None
    grip_k = 0.0
    tremble = 0.0
    expr_force = None
    gest_force = None
    for k in ch["keys"]:
        tk = k["t"]
        if tk > t:
            break
        kind = k["k"]
        if kind == "vis":
            vis = k["v"]
        elif kind == "hold":
            hold = k["v"]
        elif kind == "expr":
            expr_a, expr_b, t_expr = expr_b, k["v"], tk
        elif kind == "gesture":
            ga, gb, t_g = gb, k["v"], tk
        elif kind == "look":
            look_a, look_b, t_look = look_b, k["v"], tk
        elif kind == "facing":
            f_a, f_b, t_f = f_b, k["v"], tk
        elif kind == "emote":
            if t - tk < k["dur"]:
                emote = (k["v"], (t - tk) / k["dur"])
        elif kind == "carry":
            carried = k["v"]
            if not carried:
                t_drop = tk
        elif kind == "holding":
            holding, t_hold = k["v"], tk
        elif kind == "ride":
            ride = (k["v"], k.get("seat", 0.0))
        elif kind == "move":
            u = clamp((t - tk) / k["dur"])
            mode = k["mode"]
            dist = k["x1"] - k["x0"]
            if mode == "fall":
                x = k["x1"]
                fall_u = clamp(u / 0.62)
                if fall_u < 1:
                    lift = 1900 * (1 - fall_u * fall_u)
                    squash -= 0.1
                else:
                    v = (u - 0.62) / 0.38
                    squash += 0.3 * (1 - v) * math.cos(v * 9)
                    lift = max(0.0, math.sin(v * math.pi * 2)) * 30 * (1 - v)
            elif mode == "hop":
                n = max(1, round(abs(dist) / 190))
                h = u * n
                i, fr = min(n - 1, int(h)), h - min(n - 1, int(h))
                if u >= 1:
                    x = k["x1"]
                else:
                    x = k["x0"] + dist * (i + ease_in_out(clamp(fr / 0.8))) / n
                    air = clamp(fr / 0.8)
                    lift = 4 * 70 * air * (1 - air)
                    squash += -0.07 * math.sin(air * math.pi) if fr < 0.8 else 0.16 * math.sin((fr - 0.8) / 0.2 * math.pi)
                    lean += (8 if dist > 0 else -8) * math.sin(air * math.pi) * f_b * (1 if dist * f_b > 0 else -1)
            elif mode == "slide":
                x = lerp(k["x0"], k["x1"], ease_out(u))
                if u < 1:
                    lean -= 12 * (1 - u)
            elif mode in GAITS and rig.hip is not None:
                x = lerp(k["x0"], k["x1"], ease_in_out(u))
                if u < 1:
                    g = _gait(mode, rig, abs(x - k["x0"]), abs(k["x1"] - x), (1 if k["x1"] > k["x0"] else -1) * f_b, t)
                    feet, swing = g["feet"], g["swing"]
                    crouch += g["crouch"]
                    bend += g["bend"]
                    lean += g["lean"]
                    walk, walk_amt = g["ph"] * 2 * math.pi, g["amt"]
            else:
                x = lerp(k["x0"], k["x1"], ease_in_out(u))
                if u < 1:
                    amt = min(1.0, u * 6, (1 - u) * 6)
                    walk = abs(x - k["x0"]) / (30 if mode == "walk" else 42)
                    walk_amt = amt
                    lift += abs(math.sin(walk)) * 9 * amt
                    lean += (9 if mode == "run" else 3) * amt
        elif kind == "do":
            u = (t - tk) / k["dur"]
            if 0 <= u < 1:
                v = k["v"]
                if v in ("jump", "hop"):
                    hgt = 150 if v == "jump" else 46
                    if u < 0.22:
                        squash += 0.2 * math.sin(u / 0.22 * math.pi * 0.5)
                    elif u < 0.8:
                        a = (u - 0.22) / 0.58
                        lift += 4 * hgt * a * (1 - a)
                        squash -= 0.1 * math.sin(a * math.pi)
                    else:
                        squash += 0.2 * math.sin((u - 0.8) / 0.2 * math.pi)
                elif v == "bounce":
                    lift += abs(math.sin(u * math.pi * 3)) * 48
                    squash += 0.08 * math.cos(u * math.pi * 6)
                elif v == "shake":
                    dx += math.sin(t * 80) * 7 * math.sin(u * math.pi)
                elif v == "nod":
                    face_dy += math.sin(u * math.pi * 4) * 13 * (1 - u * 0.4)
                    lean += math.sin(u * math.pi * 4) * 2.5
                elif v == "shake_head":
                    face_dx += math.sin(u * math.pi * 5) * 20 * (1 - u * 0.3)
                elif v == "double_take":
                    face_dx += (-26 * ease_out(u / 0.3) if u < 0.3 else -26 * (1 - ease_back((u - 0.3) / 0.25)))
                    if 0.3 < u < 0.6:
                        squash -= 0.06
                elif v == "flinch":
                    a = math.sin(clamp(u / 0.25) * math.pi / 2) * (1 - ease_in_out(clamp((u - 0.4) / 0.6)))
                    lean -= 13 * a
                    squash += 0.1 * a
                    dx -= 22 * a * f_b
                elif v == "slump":
                    a = ease_out(u / 0.4) * (1 - ease_in(clamp((u - 0.75) / 0.25)))
                    squash += 0.13 * a
                    face_dy += 10 * a
                elif v == "spin":
                    spin = math.cos(u * math.pi * 4)
                    lift += math.sin(u * math.pi) * 30
                elif v == "dance":                                       # bouncing steps side to side, hips swaying, arms up
                    env_ = min(1.0, u * 8, (1 - u) * 8)
                    beat = u * 6 * math.pi                                # six steps
                    lift += abs(math.sin(beat)) * 34 * env_
                    squash += 0.07 * math.cos(beat * 2) * env_            # squash on each landing, stretch at the top
                    dx += math.sin(beat / 2) * 34 * env_
                    lean += math.sin(beat / 2) * 9 * env_
                    face_dx += math.sin(beat / 2 + 0.6) * 8 * env_
                    if 0.35 < u < 0.55:
                        spin = math.cos((u - 0.35) / 0.2 * math.pi * 2)   # one twirl in the middle
                    gest_force = "cheer"
                elif v == "collapse":                                    # knees give way, down to the ground, then up
                    down = ease_in(clamp(u / 0.25)) if u < 0.75 else 1 - ease_in_out((u - 0.75) / 0.25)
                    crouch += 70 * down
                    bend += 26 * down
                    lean -= 8 * down
                    face_dy += 14 * down
                    if 0.2 < u < 0.32:
                        squash += 0.14 * math.sin((u - 0.2) / 0.12 * math.pi)   # the bump when they hit the ground
                    expr_force = expr_force or "worried"
                elif v == "cheer_jump":                                  # big crouch, leap with arms up, squashy landing
                    if u < 0.2:
                        squash += 0.24 * math.sin(u / 0.2 * math.pi * 0.5)
                        crouch += 22 * math.sin(u / 0.2 * math.pi * 0.5)
                    elif u < 0.78:
                        a = (u - 0.2) / 0.58
                        lift += 4 * 190 * a * (1 - a)
                        squash -= 0.16 * math.sin(a * math.pi)
                    else:
                        squash += 0.24 * math.sin((u - 0.78) / 0.22 * math.pi)
                    gest_force = "cheer"
                elif v == "faint":
                    a = bounce_out(clamp(u / 0.35)) if u < 0.82 else 1 - ease_in_out((u - 0.82) / 0.18)
                    lean -= 86 * a
                elif v == "lean_in":
                    a = ease_back(clamp(u / 0.25)) * (1 - ease_in_out(clamp((u - 0.75) / 0.25)))
                    lean += 6 * a
                    dx += 12 * a * f_b
                elif v == "ring":
                    special["ring"] = math.sin(u * math.pi) ** 0.4
                    dx += math.sin(t * 95) * 5
                elif v == "turn":
                    pass
                elif v in PERFS:
                    pf = _perf(v, u, k["dur"], t, f_b, k.get("w", 1.0))
                    crouch += pf.get("crouch", 0.0)
                    bend += pf.get("bend", 0.0)
                    lean += pf.get("lean", 0.0)
                    stance = max(stance, pf.get("stance", 0.0))
                    dx += pf.get("dx", 0.0) * f_b
                    lift += pf.get("lift", 0.0)
                    squash += pf.get("squash", 0.0)
                    face_dy += pf.get("face_dy", 0.0)
                    tremble = max(tremble, pf.get("tremble", 0.0))
                    if "grip" in pf:
                        grip_k = max(grip_k, pf["grip"])
                    if pf.get("expr"):
                        expr_force = pf["expr"]
    if not vis:
        return None
    # ---- holding something heavy: knees bent under the weight, feet apart, a little effort shake
    if holding and t >= t_hold:
        h_in = clamp((t - t_hold) / 0.4)
        hw = THINGS.weight(((sh.get("things") or {}).get(holding) or {}).get("init", {}).get("kind"))
        if feet is None:
            crouch += 10 * h_in * (0.3 + 0.7 * hw)
            bend -= 2 * h_in * hw
            stance = max(stance, 14 * h_in * (0.4 + 0.6 * hw))
            crouch += math.sin(t * 2.4 + 0.3) * 1.5 * hw
        grip_k = max(grip_k, 1.0)
        tremble = max(tremble, 0.25 * max(0.0, (hw - 0.3) / 0.7))
    if tremble:
        dx += math.sin(t * 57) * 2.2 * tremble
        face_dx += math.sin(t * 61 + 1) * 1.5 * tremble
    # ---- sitting in a vehicle: carried along by it, legs hidden under the bodywork
    seated = False
    seat_kind = None
    if ride:
        ps = prop_at(sh, ride[0], t)
        spec = next((p for p in sh["scene"].get("props") or [] if p.get("id") == ride[0]), None)
        if ps is not None and spec is not None:
            _, gy, sc, _ = hscenes.prop_pos(spec, sh["scene"].get("type") == "indoor")
            w_ = PROP_BOX.get(spec["kind"], (300, 200))[0] * sc
            fl_ = -1 if spec.get("flip") else 1
            x = ps["x"] + ride[1] * w_ * fl_ + dx
            y_seat = gy - ps["air"] + (75 if spec["kind"] == "car" else 60) * sc
            seated = True
            seat_kind = spec["kind"]
    # ---- held by the hand, or just dropped by it
    y_off = 0.0
    hs = hand_at(tl, sh, t)
    if carried and hs:
        x = hs["x"]
        y_off = hs["tip"] + rig.height * rig.scale - 70 - FLOOR_Y
        lean += math.sin(t * 5.2) * 7
        special["carried"] = True
    elif t_drop is not None:
        hs0 = hand_at(tl, sh, t_drop)
        if hs0:
            h0 = FLOOR_Y - (hs0["tip"] + rig.height * rig.scale - 70)
            fall = t - t_drop
            tf = math.sqrt(max(0.01, 2 * h0 / 5200.0))
            if fall < tf:
                y_off = -(h0 - 0.5 * 5200 * fall * fall)
                squash -= 0.08
            elif fall < tf + 0.5:
                v = (fall - tf) / 0.5
                squash += 0.32 * (1 - v) * math.cos(v * 9)
                y_off = -max(0.0, math.sin(v * math.pi * 2)) * 34 * (1 - v)
    # ---- blend expression, gesture, look, facing
    if expr_force and expr_force in EXPRESSIONS:                         # effort shows on the face while it lasts
        expr_a, expr_b, t_expr = expr_b, expr_force, max(t_expr, t - 0.24)
    e_a, e_b = EXPRESSIONS[expr_a], EXPRESSIONS[expr_b]
    fe = ease_back(clamp((t - t_expr) / 0.24), 2.2)
    expr = {k: lerp(e_a[k], e_b[k], fe) for k in e_b}
    expr["open"] = max(0.0, expr["open"])
    gmix = ease_back(clamp((t - t_g) / 0.32), 1.6)
    if gest_force:                                                        # a full-body move sets the arms while it lasts
        ga, gb, gmix = gb, gest_force, 1.0
    uf = clamp((t - t_f) / 0.24)
    flip = lerp(f_a, f_b, ease_in_out(uf))
    if uf < 1:
        lift += math.sin(uf * math.pi) * 16
    facing = f_b if uf >= 0.5 else f_a
    la = _look_vec(tl, sh, who, look_a, facing, x, t)
    lb = _look_vec(tl, sh, who, look_b, facing, x, t)
    fl = ease_out(clamp((t - t_look) / 0.18))
    lx, ly, turn = (lerp(la[i], lb[i], fl) for i in range(3))
    if expr_b == "nervous":                                               # eyes dart about: quick moves, short holds
        seed_ = (sum(map(ord, who)) % 13) * 0.37
        step_ = math.floor(t * 1.9 + seed_)
        tgt = math.sin(step_ * 12.9898 + seed_) * 0.9
        prev_t = math.sin((step_ - 1) * 12.9898 + seed_) * 0.9
        f_ = ease_out(clamp((t * 1.9 + seed_ - step_) / 0.12))
        lx = lerp(prev_t, tgt, f_)
    # ---- always-on life: breathing, sway, blinking
    seed = (sum(map(ord, who)) % 17) * 0.7
    squash += 0.012 * math.sin(t * 2.0 + seed)
    lean += 0.8 * math.sin(t * 1.1 + seed * 2)
    key_ = (who, tl.get("number", 0))
    if key_ not in _blink_cache:
        _blink_cache[key_] = _blinks(*key_)
    blink = 0.0
    for b in _blink_cache[key_]:
        if b <= t < b + 0.14:
            blink = math.sin((t - b) / 0.14 * math.pi)
            break
        if b > t:
            break
    if 0 <= t - t_expr < 0.1 and t_expr > sh["t0"]:
        blink = max(blink, 0.9)
    # ---- small reactions (2026-12-01): a glance at whatever just happened, a blink, a flinch from something big
    ev = react_event(sh, who, t, t_look)
    if ev:
        te, ex_, strength = ev
        u = t - te
        k = ease_out(clamp((u - 0.08) / 0.2)) * (1 - clamp((u - REACT_HOLD) / 0.45))
        tx = clamp((ex_ - x) * facing / 260, -0.9, 0.9)
        lx, ly, turn = lerp(lx, tx, k), lerp(ly, 0.05, k), lerp(turn, 0.55 if tx > 0 else 0.25, k)
        if 0.08 <= u < 0.22:
            blink = max(blink, math.sin((u - 0.08) / 0.14 * math.pi))
        if strength >= 0.6:                                               # a step back from a bang, then settle
            away = -1.0 if ex_ > x else 1.0
            dx += away * 26 * strength * ease_out(clamp(u / 0.22)) * (1 - ease_in_out(clamp((u - 0.5) / 0.8)))
            if u < 0.3:
                squash -= 0.06 * strength * math.sin(u / 0.3 * math.pi)
    # ---- talking
    talk, env = None, 0.0
    ln = _line_for(tl, who, t)
    if ln is not None and t < ln["t1"]:
        rel = t - ln["t0"]
        e = ln.get("env") or []
        if e:
            fi = rel * 60
            i = int(fi)
            env = lerp(e[min(i, len(e) - 1)], e[min(i + 1, len(e) - 1)], fi - i)
        vis_ = ln.get("visemes") or []
        cur, prev, tv = "rest", "rest", 0.0
        for vt, name in vis_:
            if vt > rel:
                break
            prev, cur, tv = cur, name, vt
        a, b = VISEMES.get(prev, VISEMES["rest"]), VISEMES.get(cur, VISEMES["rest"])
        fv = clamp((rel - tv) / 0.055)
        talk = tuple(lerp(a[i], b[i], fv) for i in range(4))
        if env < 0.06:
            talk = (talk[0] * env / 0.06, talk[1], talk[2], talk[3])
        squash -= env * 0.03
        face_dy -= env * 5
        lean += math.sin(t * 6.3 + seed) * env * 1.6
    if gb == "thumbs_up":
        special["thumb"] = gmix
    if expr_b in ("angry", "suspicious", "scared"):
        special["twitch"] = 1.0
    if 0 <= t - t_expr < 0.3 and expr_b in ("surprised", "scared", "excited") and t_expr > sh["t0"]:
        squash -= 0.1 * math.sin((t - t_expr) / 0.3 * math.pi)            # a little stretch on a big reaction
    # ---- arms stop short of whoever is standing next to us (no hands in other people's faces)
    reach = [1e9, 1e9]                                                    # [behind, in front], in the rig's own units
    for o, och in sh["chars"].items():
        if o == who or not _vis(och, t):
            continue
        d = (_x_only(och, t) - x) * facing
        room = (abs(d) - CAST[o].half_w * CAST[o].scale - 14) / (rig.scale * scale_pop)
        i = 1 if d >= 0 else 0
        reach[i] = min(reach[i], max(room, rig.half_w * 0.85))
    y_base = FLOOR_Y + y_off
    if seated:
        y_base = y_seat
        crouch = 0.0
    # ---- weight shift while standing: hips slide over the resting leg, shoulders tilt the other way, feet stay put
    feet_dx = 0.0
    if feet is None and not seated and not carried and not holding and stance < 1 and rig.hip is not None and abs(lift) < 1:
        ws = _weight_shift(who, t) * (1.0 - min(1.0, env * 2))           # steadier while the voice is loud
        dx += 5.0 * ws * rig.scale
        feet_dx = -5.0 * ws * f_b                                        # body space is mirrored when facing left
        lean += 0.9 * ws * f_b
        bend -= 1.4 * ws * f_b
    drag = (0.0, 0.0) if _inner or seated or carried else _drag_at(tl, sh, who, t)
    return {"drag": drag, "feet_dx": feet_dx,"who": who, "x": x + (dx if not seated else 0.0), "y": y_base, "lift": lift, "flip": flip * spin, "facing": facing, "turn": turn,
            "crouch": crouch, "bend": bend, "stance": stance, "feet": feet, "swing": swing, "grip_k": grip_k, "holding": holding,
            "seated": seated, "seat_kind": seat_kind,
            "expr": expr, "look": (lx, ly), "blink": blink, "talk": talk, "env": env, "ga": ga, "gb": gb, "gmix": gmix, "t": t,
            "g_age": 0.0 if gest_force else t - t_g,
            "squash": squash, "lean": lean, "face_dx": face_dx, "face_dy": face_dy,
            "walk": walk, "walk_amt": walk_amt, "special": special, "emote": emote, "scale": rig.scale * scale_pop,
            "speaking": talk is not None, "reach": reach, "hold": hold}


def _vis(ch: dict, t: float) -> bool:
    v = ch["init"]["visible"]
    for k in ch["keys"]:
        if k["t"] > t:
            break
        if k["k"] == "vis":
            v = k["v"]
    return v


# ================================================================ the hand, items, camera
def hand_at(tl: dict, sh: dict, t: float) -> dict | None:
    """Where the human's hand is: x, tip (world y of the fingertips), and what it holds."""
    keys = sh.get("hand") or []
    if not keys or t < keys[0]["t"]:
        return None
    hidden = -1300.0
    x, tip, target, carry, grip = keys[0].get("x", 800.0), hidden, hidden, None, 0.0
    for k in keys:
        if k["t"] > t:
            break
        u = clamp((t - k["t"]) / max(0.01, k["dur"]))
        if k["do"] == "lower":
            x = k.get("x", x)
            carry = k.get("carry")
            target = FLOOR_Y - 40 if k.get("low") else FLOOR_Y - 330 - (CAST[carry].height * CAST[carry].scale if carry else 470)
            tip = lerp(hidden, target, ease_out(u))
            grip = 1.0 if carry else 0.0
        elif k["do"] == "grab":
            who = k["carry"]
            x = lerp(x, k["x"], ease_in_out(u)) if tip > hidden + 10 else k["x"]
            new_t = FLOOR_Y - CAST[who].height * CAST[who].scale + 70
            tip = lerp(tip if tip > hidden + 10 else hidden, new_t, ease_in_out(u)) if u < 1 else new_t
            target = new_t
            carry = who if u >= 1 else None
            grip = u
        elif k["do"] == "release":
            carry, grip = None, 0.0
        elif k["do"] == "raise":
            tip = lerp(target, hidden, ease_in(u))
            if u >= 1:
                return None
    return {"x": x, "tip": tip, "carry": carry, "grip": grip}


def items_at(sh: dict, t: float) -> list[dict]:
    out: dict[str, dict] = {}
    for k in sh.get("items") or []:
        if k["t"] > t:
            break
        it = out.setdefault(k["id"], {"id": k["id"], "kind": k["kind"], "x": k.get("x", 800.0), "y": FLOOR_Y, "who": None, "pop": 1.0})
        u = t - k["t"]
        if k["do"] == "drop":
            it["x"], it["who"] = k.get("x", it["x"]), None
            it["y"] = FLOOR_Y - 1500 * (1 - bounce_out(clamp(u / 0.9)))
            it["rot"] = (1 - clamp(u / 0.9)) * 340
        elif k["do"] == "place":
            it["x"], it["who"] = k.get("x", it["x"]), None
            it["pop"] = ease_back(clamp(u / 0.25))
        elif k["do"] == "give":
            it["who"] = k.get("who")
            it["pop"] = ease_back(clamp(u / 0.25))
        elif k["do"] == "remove":
            it["pop"] = 1 - ease_in(clamp(u / 0.2))
            if u > 0.2:
                out.pop(k["id"], None)
        elif k["do"] == "toss":
            it["who"] = k.get("who")
            it["toss"] = u / k["dur"] if u < k["dur"] else None
            it["height"] = k.get("height", 520)
    return list(out.values())


def prop_at(sh: dict, pid: str, t: float) -> dict | None:
    """Where a moving prop is at time t: x (world), air (above its ground), rot (degrees) and its switches (lit...)."""
    pr = (sh.get("props") or {}).get(pid)
    if pr is None:
        return None
    s = dict(pr["init"])
    flags = {**(s.get("n") or {}), **(s.get("set") or {})}
    for k in pr["keys"]:
        if k["t"] > t:
            break
        u = clamp((t - k["t"]) / k["dur"])
        e = EASES.get(k.get("ease") or "in_out", ease_in_out)
        if "x1" in k:
            s["x"] = lerp(k["x0"], k["x1"], e(u))
        if "a1" in k:
            s["air"] = lerp(k["a0"], k["a1"], EASES.get(k.get("ease_air") or k.get("ease") or "in_out", ease_in_out)(u))
        if "r1" in k:
            s["rot"] = lerp(k["r0"], k["r1"], EASES.get(k.get("ease_rot") or k.get("ease") or "in_out", ease_in_out)(u))
        if k.get("set"):
            flags.update(k["set"])
        if k.get("n"):
            machines.lerp_controls(k, s, flags, EASES.get(k.get("ease") or "in_out", ease_in_out)(u))
    s["set"] = flags
    return s


def _close_up(tl, sh, key, t, poses):
    """Close framing (2026-11-29): a face, a pair of hands at work, or the object itself, large on a phone screen,
    placed above the caption area. None if the subject is not there."""
    fr = key.get("frame", "body")
    on = key["on"] if key["on"] != "all" else list(poses)
    z = float(key.get("zoom") or {"face": 2.7, "hands": 2.3, "thing": 2.2}[fr]) * key.get("zk", 1.0)
    names = [w for w in on if w in poses]
    tids = [w[1:] for w in on if isinstance(w, str) and w.startswith("@") and w[1:] in (sh.get("things") or {})]
    if fr == "face" and names:
        pts = [CAST[w].head_world(poses[w]) for w in names]
        x_ = sum(p[0] for p in pts) / len(pts)
        y_ = sum(p[1] for p in pts) / len(pts)
        return x_ + poses[names[0]]["facing"] * 10, y_ + (H / 2 - 760) / z, z
    if fr == "hands" and names:
        p = poses[names[0]]
        g = p.get("_grip_world")
        if g:
            x_, y_ = sum(a for a, _ in g) / len(g), sum(b for _, b in g) / len(g)
        else:
            x_, y_ = CAST[names[0]].to_world(p, 60, -150)
        return x_, y_ + (H / 2 - 880) / z, z
    if fr == "thing" and tids:
        lp = THINGS.look_point(tl, sh, tids[0], t)
        if lp:
            return lp[0], lp[1] + (H / 2 - 900) / z, z
    return None


ARM_ROOM = 30             # 2026-12-03: px of air kept round a hand that reaches out (Joey: "arms are cut off")
HELD_ROOM = 70            # 2026-12-04: and round a letter, coin or tool held in it (a letter poked in from the edge)


def arm_reach(tl, sh, who) -> tuple[float, float]:
    """How far (world px, unscaled by the camera) this character's hands reach left and right of their feet at any
    moment of the shot. Measured once per shot from the real gestures, so the camera frames arms too and does not
    chase every wave. 2026-12-03: the camera used to frame only the body, so waved and pointing arms ran off screen."""
    cache = sh.setdefault("_reach", {})
    if who not in cache:
        rig, lo, hi = CAST[who], 0.0, 0.0
        t0, t1 = float(sh.get("t0", 0.0)), float(sh.get("t1", 0.0))
        n = max(2, min(40, int((t1 - t0) / 0.25) + 1))
        for k in range(n):
            p = pose_at(tl, sh, who, t0 + (t1 - t0) * k / (n - 1))
            if p is None:
                continue
            try:
                held = p.get("hold") if p.get("hold") is not None else getattr(rig, "prop", None)
                r = rig.hand_r * p["scale"] + ARM_ROOM + (HELD_ROOM * p["scale"] if held else 0)
                for _, hx, hy in rig.hand_targets(p):
                    wx = rig.to_world(p, hx, hy)[0] - p["x"]
                    lo, hi = min(lo, wx - r), max(hi, wx + r)
            except Exception:
                continue
        cache[who] = (lo, hi)
    return cache[who]


def _framer3d(sh):
    """The 3D framing (scene3d.frame3d) when this shot is drawn in 3D, else None. The style is read again every
    few seconds (a style switch in config.toml takes effect without a restart)."""
    global _F3D
    now = time.monotonic()
    if _F3D[1] is None or now - _F3D[0] > 5:
        try:
            from . import paths as _paths, scene3d as _s3
            _F3D = (now, _s3.frame3d if _s3.enabled(_paths.config()) else False)
        except Exception:
            _F3D = (now, False)
    if not _F3D[1] or sh.get("screen") or sh["scene"].get("type") in ("atlas", "map", "title"):
        return None
    return _F3D[1]


_F3D = (0.0, None)


def _cam_target(tl, sh, key, t, poses):
    f3 = _framer3d(sh) if key["on"] != "map" else None
    if f3:                                    # 2026-12-17: 3D shots are framed with the 3D bodies (scene3d.frame3d)
        r = f3(tl, sh, key, t, poses)
        if r is not None:
            return r
    if key["on"] == "map":                                                # a map-only shot: the map moves, the camera holds
        from .atlas import MAP_CAM
        return MAP_CAM
    if key.get("frame", "body") != "body":
        cu = _close_up(tl, sh, key, t, poses)
        if cu:
            return _clean_close_up(tl, sh, key, cu, poses)
    on = key["on"]
    names = [w for w in (list(poses) if on == "all" else on) if w in poses]
    use_hand = on != "all" and "hand" in on
    hs = hand_at(tl, sh, t) if use_hand else None
    boxes = []                                                            # props the camera is on ('@id')
    if on != "all":
        indoor = sh["scene"].get("type") == "indoor"
        for w in on:
            if isinstance(w, str) and w.startswith("@") and w[1:] in (sh.get("things") or {}):
                lp = THINGS.look_point(tl, sh, w[1:], t)
                if lp:
                    tw, th_ = THINGS.size(sh["things"][w[1:]]["init"]["kind"])
                    boxes.append((lp[0] - tw * 0.8, lp[0] + tw * 0.8, FLOOR_Y - (lp[1] - th_)))
                continue
            if isinstance(w, str) and w.startswith("@"):
                ps = prop_at(sh, w[1:], t)
                spec = next((p for p in sh["scene"].get("props") or [] if p.get("id") == w[1:]), None)
                if ps is None or spec is None:
                    continue
                _, gy, s, _ = hscenes.prop_pos(spec, indoor)
                hw, ht = PROP_BOX.get(spec["kind"], (150, 300))
                k = float(key.get("frame_k", 1.0))
                boxes.append((ps["x"] - hw * s * k, ps["x"] + hw * s * k, FLOOR_Y - (gy - ps["air"] - ht * s)))
    if not names and not hs and not boxes:
        names = list(poses)
    if not names and not hs and not boxes:
        return WORLD_W / 2, FLOOR_Y - 400, 0.8
    if names:
        def _span(w):                    # feet AND head: someone leaning back to tug reaches well past their feet
            p, rg = poses[w], CAST[w]
            hx_ = rg.head_world(p)[0]
            r_ = 120 * p["scale"]
            a_lo, a_hi = arm_reach(tl, sh, w)                            # hands that reach out stay in the shot
            return (min(p["x"] - rg.half_w * p["scale"], hx_ - r_, p["x"] + a_lo),
                    max(p["x"] + rg.half_w * p["scale"], hx_ + r_, p["x"] + a_hi))
        spans = [_span(w) for w in names]
        left = min(a for a, _ in spans)
        right = max(b for _, b in spans)
        tall = max(CAST[w].height * poses[w]["scale"] for w in names)
    elif boxes:
        left, right, tall = boxes[0][0], boxes[0][1], boxes[0][2]
    else:
        left, right, tall = hs["x"] - 200, hs["x"] + 200, 400.0
    for b0, b1, bt in boxes:
        left, right, tall = min(left, b0), max(right, b1), max(tall, bt)
    if hs:
        left, right = min(left, hs["x"] - 220), max(right, hs["x"] + 220)
        tall = max(tall, min(1500.0, FLOOR_Y - hs["tip"] + 320))
    fit = clamp(W * 0.88 / (right - left + 110), 0.68, 2.0)
    zoom = key.get("zoom") or fit
    if key.get("zoom") and (len(names) > 1 or (names and boxes)):
        zoom = min(zoom, fit * 1.05)            # a two-shot shows both characters; a person working a thing shows both
    zoom *= key.get("zk", 1.0)
    if not key.get("zoom"):
        zoom /= 1 + max(DRIFT.get(sh.get("move"), DRIFT["none"]), 0)       # leave room for the slow push-in
    if hs:
        zoom = min(zoom, 1500 / (tall + 200))
    cx = (left + right) / 2
    if True:                              # 2026-12-07: wide shots too, so props there are not sliced either
        cx, zoom = _clean_framing(zoom, names, poses, left, right, _drift_range(sh),
                                  {w: arm_reach(tl, sh, w) for w in poses if w not in names},
                                  extra=_prop_spans(sh, on))
    if tall * zoom <= FEET_Y - 420:
        cy = FLOOR_Y - (FEET_Y - H / 2) / zoom                            # feet just above the captions
    else:
        cy = (FLOOR_Y - tall) + (H / 2 - 400) / zoom                      # too big to fit: keep the head in frame
    return cx, cy, zoom


def _drift_range(sh) -> tuple[float, float]:
    """Smallest and largest zoom factor a shot's slow push/pull (and a reveal lean-in) reaches."""
    d = DRIFT.get(sh.get("move"), DRIFT["none"])
    return 1 + min(d, 0), (1 + max(d, 0)) * (1 + REVEAL_PUSH)


SMALL_PROP = 260          # props narrower than this (world px) are kept fully in or fully out of the shot


def _prop_spans(sh, on=()) -> list:
    """Left/right edges of the small props standing near the people (crates, barrels, boats, desks), so the frame
    edge does not slice them in half (2026-12-04: Joey saw a canoe and crates cut by the edge). Big scenery
    (ships, trees, houses) may run off the edge like a real set.
    2026-12-07: big props too (a lighthouse and a wall were sliced in Ep 36), measured from their real drawing over the
    whole shot (`framecheck.prop_spans`), toppling and moving ones included."""
    if "_pspans" not in sh:
        try:
            from . import framecheck
            sh["_pspans"] = framecheck.prop_spans(sh)
        except Exception:
            sh["_pspans"] = None
    if sh["_pspans"] is not None:
        skip = {w[1:] for w in on if isinstance(w, str) and w.startswith("@")} if isinstance(on, (list, tuple)) else set()
        return [v for k, v in sh["_pspans"].items() if k not in skip]
    out = []
    indoor = sh["scene"].get("type") == "indoor"
    for spec in sh["scene"].get("props") or []:
        if spec.get("id") and ("@" + spec["id"]) in (on if isinstance(on, (list, tuple)) else ()):
            continue
        try:
            x, gy, s, fade = hscenes.prop_pos(spec, indoor)
        except Exception:
            continue
        if fade or (not indoor and spec.get("depth") == "far"):
            continue
        hw = PROP_BOX.get(spec["kind"], (110, 200))[0] * s
        if 2 * hw <= SMALL_PROP:
            out.append((x - hw, x + hw))
    return out


def _clean_close_up(tl, sh, key, cu, poses):
    """A close-up keeps its subject's own reaching arm in frame (zooming out a little if it must) and keeps every
    other character, hand and held letter either fully in or fully out of the shot (2026-12-04: Joey saw a
    neighbour's hand and letter poking in from the edge of face close-ups)."""
    x_, y_, z = cu
    on = key["on"] if key["on"] != "all" else list(poses)
    names = [w for w in on if w in poses]
    left, right = x_ - 60, x_ + 60
    for w in names:
        p, rg = poses[w], CAST[w]
        a_lo, a_hi = arm_reach(tl, sh, w)
        lo_ = min(p["x"] - rg.half_w * p["scale"], p["x"] + a_lo)
        hi_ = max(p["x"] + rg.half_w * p["scale"], p["x"] + a_hi)
        if (hi_ - lo_) * z * _drift_range(sh)[1] > W * 0.94:               # the arm would stick out: step back a bit
            z = max(z * 0.8, min(z, W * 0.94 / (hi_ - lo_) / _drift_range(sh)[1]))
        left, right = min(left, lo_), max(right, hi_)
    h = W / 2 / (z * _drift_range(sh)[1])
    left, right = max(left, x_ - h + 24), min(right, x_ + h - 24)        # the face itself stays the centre of attention
    cx, z2 = _clean_framing(z, names, poses, left, right, _drift_range(sh),
                            {w: arm_reach(tl, sh, w) for w in poses if w not in names},
                            zmax=max(z, 2.4), ideal=x_, extra=_prop_spans(sh, on))
    k = (H / 2 - {"face": 760, "hands": 880}.get(key.get("frame"), 900))     # the same offset _close_up used
    return cx, y_ - k / cu[2] + k / z2, z2


def _clean_framing(zoom, names, poses, left, right, drift=(1.0, 1.0), reach=None, extra=(), zmax=2.4, ideal=None):
    """Pick a camera position (and if needed a slightly different zoom) where every character who is not the
    subject is either clearly in the shot or clearly out of it, never sliced by the frame edge, for the whole
    slow push or pull of the shot (`drift` = the smallest and largest zoom factor it reaches).
    Tries the requested zoom first, then the nearest zooms around it."""
    ideal = (left + right) / 2 if ideal is None else ideal
    people_only = []
    for w, p in poses.items():
        if w in names:
            continue
        hw = CAST[w].half_w * p["scale"] + 40                              # include a bit of arm
        a_lo, a_hi = (reach or {}).get(w, (0.0, 0.0))                      # and the whole arm when it reaches out
        people_only.append((min(p["x"] - hw, p["x"] + a_lo), max(p["x"] + hw, p["x"] + a_hi)))
    for others in ([*people_only, *extra], people_only) if extra else (people_only,):
        r = _clean_try(zoom, others, left, right, drift, zmax, ideal)
        if r:
            return r
    return clamp(ideal, W / 2 / zoom, WORLD_W - W / 2 / zoom), zoom


def _clean_try(zoom, others, left, right, drift, zmax, ideal):
    for f in (1.0, 0.94, 1.07, 0.88, 1.14, 0.82, 1.22, 0.76, 1.32, 0.7, 1.45, 0.63, 1.6, 0.56, 0.5, 0.44):
        z = clamp(zoom * f, 0.68, zmax)
        hs = [W / 2 / (z * drift[0]), W / 2 / (z * (drift[0] + drift[1]) / 2), W / 2 / (z * drift[1])]
        h_narrow, h_wide = min(hs), max(hs)
        lo = max(right + 24 - h_narrow, h_wide)                            # the subject stays in, the camera stays in the room
        hi = min(left - 24 + h_narrow, WORLD_W - h_wide)
        if lo > hi:
            continue
        bad = []
        for a, b in others:
            w_ = b - a
            for h in hs:
                bad.append((a + 0.05 * w_ - h, b - 0.03 * w_ - h))         # right frame edge would cut through them
                bad.append((a + 0.03 * w_ + h, b - 0.05 * w_ + h))         # left frame edge would cut through them
        cands = [clamp(ideal, lo, hi), lo, hi] + [e + s for a, b in bad for e, s in ((a, -0.5), (b, 0.5))]
        good = [c for c in cands if lo <= c <= hi and not any(a < c < b for a, b in bad)]
        if good:
            return min(good, key=lambda c: abs(c - ideal)), z
    return None


REVEAL_PUSH = 0.07        # 2026-12-01: the camera creeps 7% closer while a reveal line is spoken


def smoother(u: float) -> float:
    """Smootherstep: starts and stops more softly than ease_in_out, so camera moves glide."""
    return u * u * u * (u * (u * 6 - 15) + 10)


def reveal_push(tl: dict, t: float) -> float:
    """0-1: how far into the reveal push-in the camera is at time t (eases in over 1.2 s, out after the line)."""
    k = 0.0
    for ln in tl.get("lines") or []:
        if ln.get("tone") == "reveal" and ln["t0"] - 0.1 <= t <= ln["t1"] + 1.6:
            k = max(k, smoother(clamp((t - ln["t0"]) / 1.2)) * (1 - smoother(clamp((t - ln["t1"] - 0.5) / 1.0))))
    return k


def cam_keys_at(sh: dict, t: float) -> tuple[dict | None, dict]:
    """(the framing the camera comes from, the framing it is on) at time t. Keys at one moment count as one: the
    last wins at once (2026-12-19: the opening's two keys at 0.12 s made frame 0 glide in from a wide shot)."""
    keys = sh["cam"]
    cur, prev = keys[0], None
    for k in keys[1:]:
        if k["t"] <= keys[0]["t"] + 0.15:                 # within a few frames of the shot's start: that is its opening
            cur = k                                       # framing (no 2-frame flash of the shot's own camera)
        elif k["t"] <= t:
            if abs(k["t"] - cur["t"]) > 1e-6:
                prev = cur
            cur = k
    return prev, cur


def camera_at(tl: dict, sh: dict, t: float, poses: dict) -> tuple[float, float, float]:
    prev, cur = cam_keys_at(sh, t)
    cx, cy, z = _cam_target(tl, sh, cur, t, poses)
    if prev is not None and cur["ease"] > 0:
        u = smoother(clamp((t - cur["t"]) / cur["ease"]))             # 2026-12-01: gentler start and stop
        if u < 1:
            px, py, pz = _cam_target(tl, sh, prev, t, poses)
            cx, cy, z = lerp(px, cx, u), lerp(py, cy, u), lerp(pz, z, u)
    us = clamp((t - sh["t0"]) / max(0.1, sh["t1"] - sh["t0"]))
    drift = DRIFT.get(sh.get("move"), DRIFT["none"])
    if cur.get("whole"):                                                  # 2026-12-07: the cut-off fix's last resort:
        z, cx = 0.68, WORLD_W / 2                                         # the whole set, held still, nothing sliced
    elif cur["on"] != "map":                                              # a map shot holds still: the map itself moves
        z *= 1 + drift * us if drift > 0 else 1 + drift * (1 - us)        # every shot breathes: a slow push in or pull out
        z *= 1 + REVEAL_PUSH * reveal_push(tl, t)                         # and leans in while the reveal is spoken
        cx += wobble(t * 0.6, 1.0) * 7
        cy += wobble(t * 0.5, 4.0) * 5
    for ts, amp in sh.get("shakes") or []:
        d = t - ts
        if 0 <= d < 0.6:
            k = amp * 26 * math.exp(-d * 7)
            cx += math.sin(d * 75) * k
            cy += math.cos(d * 63) * k
    if cur["on"] == "map":                                                # the map has no edges: no clamping
        return cx, cy, z
    z = clamp(z, 0.68, 4.6 if _framer3d(sh) else 3.4)           # 3D face shots go closer (2026-12-17)
    cx = clamp(cx, W / 2 / z, WORLD_W - W / 2 / z) if W / z <= WORLD_W else WORLD_W / 2
    cy = clamp(cy, H / 2 / z, WORLD_H - H / 2 / z) if H / z <= WORLD_H else WORLD_H / 2
    return cx, cy, z


def poses_at(tl: dict, sh: dict, t: float) -> dict:
    people.set_cast(tl.get("cast") or {})
    out = {}
    for who in sh["chars"]:
        p = pose_at(tl, sh, who, t)
        if p is not None:
            out[who] = p
    return out


def to_screen(cam, wx: float, wy: float) -> tuple[float, float]:
    cx, cy, z = cam
    return W / 2 + (wx - cx) * z, H / 2 + (wy - cy) * z
