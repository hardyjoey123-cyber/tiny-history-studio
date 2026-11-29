"""Writes the next history episode.

1. One call to the selected subscription CLI (Codex or Claude, no API key) writes a narrated script about the next
   event in series/backlog.json, in the exact format the animation system understands (checked by stage.validate;
   one chance to fix problems).
2. A second call fact-checks every claim (web search allowed). Problems go back for one correction.
3. If the selected CLI cannot be reached, the next unused ready-made script in series/reserve/ is used.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re

from . import hscenes, paths, people, review
from .rigs import EXPRESSIONS, GESTURES
from .stage import ACTIONS, CAM_EASE, EASES, EMOTES, ITEMS, LOOKS, MOODS, ONESHOTS, SFX, validate


class WriterUnavailable(Exception):
    pass


FORMAT = f"""SCRIPT FORMAT (one JSON object). The animation system can only draw and do what is listed here.
{{
 "title": "short title", "event": "name of the event", "date": "when", "place": "where",
 "question": "the ONE central question, problem or surprising detail the whole episode is built around",
 "hooks": ["five different possible opening lines, each true and checkable"],
 "hook_line": "the hook you chose (it is narration line 1)", "hook_reason": "why it is the strongest accurate one",
 "hook": "2-5 BIG words shown on screen for the first 2 seconds, max 32 characters, e.g. 'A COIN FLIP FOR HISTORY'",
 "yt_title": "the YouTube title, max 55 characters: a true curiosity gap",
 "title_options": ["three title options, max 55 characters each"],
 "premise": "two sentences", "logline": "one punchy sentence for social media",
 "summary": "what the episode tells, for the series notes",
 "facts": ["every factual claim the narration makes, one per item, precise"],
 "sources": [{{"claim": "...", "source": "a reliable source (museum, national park service, encyclopedia, university, primary document)", "url": "..."}}],
 "reconstructed": ["what is staged for the animation and not documented (who held what, gestures, exact positions)"],
 "era": one of ["ancient", "medieval", "early-modern", "modern"] (ancient = before AD 500, medieval = 500-1500, early-modern = 1500-1800),
 "music": one of {sorted(MOODS - {'stop'})},
 "hashtags": ["#up to 3 topical tags"],
 "cast": {{ "<id>": {{"name": "who they are", "skin": one of {sorted(people.SKINS)}, "hair": one of {people.HAIRS},
            "hair_color": one of {sorted(people.HAIR_COLORS)}, "beard": one of {people.BEARDS}, "hat": one of {people.HATS},
            "outfit": one of {people.OUTFITS}, "color": main colour, "accent": second colour, "prop": one of {people.PROPS},
            "size": one of {sorted(people.SIZES)} }} }},
   colours: {sorted(people.COLORS)}. Dress people as close to the real period as these options allow. At most 6 people.
   The same person keeps the same design in every shot.
 "shots": [ {{
   "id": "short-kebab-id",
   "does": "one sentence: what the viewer SEES happen in this shot",
   "scene": (give a scene to change place; a scene with a different "take": n restages the same place with a fresh layout)
      {{"type": "map", "title": "...", "points": [{{"name": "Lisbon", "x": 0-1, "y": 0-1}}], "route": ["Lisbon", ...]}}
            a schematic map (not to scale) for journeys; never the first shot
      {{"type": "outdoor", "sky": one of {sorted(hscenes.SKIES)}, "far": one of {hscenes.FARS}, "ground": one of {sorted(hscenes.GROUNDS)},
        "weather": one of {hscenes.WEATHERS}, "glow": "fire" (orange sky, optional), "props": [PROP, ...]}}
      {{"type": "indoor", "style": one of {sorted(hscenes.STYLES)}, "floor": one of {sorted(hscenes.FLOORS)}, "props": [PROP, ...]}}
      PROP = {{"kind": one of {hscenes.PROPS}, "x": 0-1, "depth": "near"|"far", "scale": 0.5-2, "color": colour, "flip": true,
               "lit": true (windows lit, engine running), "size": 0.5-1.5 (fire), "air": height above ground, "rot": degrees,
               "id": "name" (gives the prop a name so prop beats can MOVE it and the camera can follow it as "@name"),
               "pilot": cast id (wright_flyer: drawn lying on the wing), "open": 0-1 (chest lid), "broken": true, "dolly": true}}
   "label": {{"text": "Pudding Lane", "sub": "2 September 1666"}}   date and place, shown briefly over the action
   "transition": "cut" (default) | "fade" | "flash"   use fade/flash only for a real jump in time
   "place": [{{"who": cast id, "x": 0-1, "facing": "left"|"right", "expr": ..., "gesture": ..., "look": ..., "hold": PROP}}]
            keep people at least 0.3 apart; map scenes have no people
   "cam": {{"on": "all" or [cast ids and/or "@prop"], "zoom": 0.8-2.2, "ease": {sorted(CAM_EASE)}, "move": "none"|"push"|"pull"}},
          framing: wide 0.8-1.1 (where we are), medium 1.2-1.6 (who is doing what), close-up 1.7-2.2 (a face or one object)
   "music": optional mood change,
   "beats": [ ... in order ... ]
 }} ]
}}
BEATS
- {{"type":"line","who":"narrator","text":"what the narrator says (under 150 characters)","caption":"optional on-screen version (digits allowed)",
    "speed": 0.85-1.15 (slower for weight, faster for excitement), "gap": seconds of silence after it (a dramatic pause),
    "react":[{{"who": cast id, "expr":..., "gesture":..., "look":..., "do": one-shot, "emote":..., "hold": PROP, "at": 0-1 (when during the line)}}],
    "cam": {{...}}, "sfx": name}}
   ONLY the narrator speaks. People never talk; they act while the narrator talks (use react on every line).
- {{"type":"action","who":id,"do":one of {sorted(ACTIONS)},"to":x (walk_to/run_to/hop_to/slide_to/enter),"from":"left"|"right" (enter),
    "dur": seconds, "wait": false (happens during the next line instead of before it)}}
- {{"type":"prop","id":prop id,"to":{{"x":0-1,"air":pixels,"rot":degrees (negative = nose up)}},"dur":s,"delay":s (after this point),
    "ease": one of {sorted(EASES)},"set":{{"lit":true,"broken":true,"open":1,...}},"land":0.5-1.5 (dust and a bump when it lands),
    "sfx":name,"wait":false (runs while the next line is spoken)}}   OBJECTS MOVE: ships sail, planes take off, lids open, carts roll
- {{"type":"item","id":"coin","kind": one of {sorted(ITEMS)},"do":"give"|"toss"|"drop"|"place"|"remove","who":cast id}}   small things in a hand; toss flips it up
- {{"type":"photo","caption":"Dec. 17, 1903"}}   the shutter clicks and the shot freezes into an old photograph (only for real photographs)
- {{"type":"compare","a":{{"label":"First flight","value":120}},"b":{{"label":"A jumbo jet's wings","value":195}},"unit":"ft","dur":3.5}}
     two growing bars: a number from the story next to something everyone knows
- {{"type":"pause","dur":0.3-2.0,"react":[...]}}   {{"type":"sfx","name":s,"dur":seconds (for long sounds)}}   {{"type":"music","mood":mood}}
- {{"type":"effect","kind":one of {hscenes.EFFECTS},"x":0-1,"wait":true,"dur":0.8}}   {{"type":"shake","amount":0.5-1.5}}
expr: {sorted(EXPRESSIONS)}
gesture: {sorted(GESTURES)}   (hammer, squeeze, hold_out, grab_high, toss, push, dig: arms that DO the work being described)
look: a cast id, a prop "@id" (eyes follow it as it moves) or {sorted(LOOKS)}
hold: {people.PROPS}
do (one-shots): {sorted(ONESHOTS)}
emote: {sorted(EMOTES)}
sfx: {sorted(SFX)}
RULES
STORY: build the episode around "question": what people wanted, what went wrong, what happened because of it. Plain,
conversational words, like telling a friend. Cut background that does not help the central story. 7-13 narration lines,
70-140 words: let the story set the length (20-58 seconds), never pad it.
OPENING: write five hooks, pick the strongest TRUE one; it is line 1 (under 12 words) and it must happen ON SCREEN in the first
1-2 seconds: the first shot shows exactly what line 1 says (five ships leave -> five ships on screen). No date cards, no title
cards: the date and place go in a "label" over the action.
ACTING: whenever the narrator describes an action, a character or object PERFORMS it: anticipation (expr/look first), the action
(gesture + prop beat or item), contact, and a visible result (dust, splash, a broken prop, a reaction). Eyes look at what matters
("look": "@prop" or the other person). Camera zooms and sliding people across the floor are NOT acting.
FRAMING: vertical phone screen. The important person or object is big enough to read at once. Mix wide, medium, close-up and
object shots; change the picture when the story changes (a new shot, not just a zoom).
ENDING: a satisfying reveal, consequence or callback to the opening. No closing card (a small logo appears by itself).
ACCURACY: every claim in "facts", with "sources". Never invent quotations, thoughts or dramatic incidents and present them as
fact; list staged details in "reconstructed". Write numbers in "text" as words (the voice reads them) and as digits in "caption".
Family-friendly: show battles, disasters and deaths with respect and without gore (smoke, ruins, sad faces). No real modern brands."""

SYSTEM = ("You are the head writer and animation director of TINY HISTORY, a daily animated history short (YouTube Shorts, TikTok). "
          "Each episode is an engaging animated story about one real event: a central question, people who want something, what goes "
          "wrong, and what happens because of it. A narrator tells it in plain words; cartoon people act it out silently, physically "
          "doing what the narrator describes. Every fact must be true and sourced; staged details are listed as reconstructed. "
          "Answer with ONE JSON object only.")

FACTCHECK_SCHEMA = {"type": "object", "properties": {
    "accurate": {"type": "boolean"},
    "problems": {"type": "array", "items": {"type": "object", "properties": {
        "claim": {"type": "string"}, "issue": {"type": "string"}, "fix": {"type": "string"}}, "required": ["claim", "issue", "fix"]}},
    "notes": {"type": "string"},
    "sources": {"type": "array", "items": {"type": "object", "properties": {
        "claim": {"type": "string"}, "source": {"type": "string"}, "url": {"type": "string"}}, "required": ["claim", "source"]}}},
    "required": ["accurate", "problems", "notes", "sources"]}
FACTCHECK_SYSTEM = ("You are a careful history fact-checker. Check every factual claim in the narration and the facts list of this "
                    "short animated history script. Use web search when you are not certain. Report only real errors or claims "
                    "stated more certainly than the evidence allows (legends presented as fact count), invented quotations, and invented private "
                    "thoughts. Minor simplification is fine. In 'sources' give the reliable source (and URL) you used for each important claim.")


def bible_text() -> str:
    f = paths.SERIES / "bible.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def feedback_summary() -> str:
    """Real audience numbers if a feedback file exists. Clearly labelled; otherwise says there is none."""
    rows = []
    for f in sorted(paths.FEEDBACK.glob("*.csv")):
        try:
            with f.open(encoding="utf-8-sig") as fh:
                rows += [r for r in csv.DictReader(fh) if (r.get("episode") or "").strip()]
        except OSError:
            continue
    if not rows:
        return "AUDIENCE DATA: none yet. Do not assume anything about what the audience likes; rely on craft."
    lines = ["AUDIENCE DATA (real numbers; youtube.csv is filled in automatically from YouTube through Buffer). Notice which "
             "openings, topics and titles got the most views per day online and lean towards what worked; ignore episodes "
             "younger than 2 days (their numbers are still growing):"]
    for r in rows[-20:]:
        lines.append(", ".join(f"{k}={v}" for k, v in r.items() if v))
    return "\n".join(lines)


def continuity() -> dict:
    return paths.read_json(paths.SERIES / "continuity.json", None) or {"episodes": []}


def covered_text(c: dict) -> str:
    eps = c.get("episodes", [])
    return "EVENTS ALREADY COVERED (do not repeat): " + ("; ".join(f"{e.get('event') or e.get('title')} ({e.get('date', '')})" for e in eps) or "none")


def next_idea(c: dict, post_day: dt.date | None = None) -> dict | None:
    """The next unused event. One whose anniversary falls in the week the episode will be posted goes first;
    otherwise the backlog order (best-known topics are at the top)."""
    used = {e.get("idea") for e in c.get("episodes", [])} | {(paths.read_json(p, {}) or {}).get("idea") for p in paths.EPISODES.glob("ep*/script.json")}
    free = [i for i in paths.read_json(paths.SERIES / "backlog.json", []) or [] if i.get("id") not in used]
    if post_day:
        for idea in free:
            a = idea.get("anniversary")
            if a:
                try:
                    m, d = (int(x) for x in a.split("-"))
                    gap = (dt.date(post_day.year, m, d) - post_day).days % 366
                except ValueError:
                    continue
                if gap <= 6:
                    return {**idea, "angle": idea.get("angle", "") + f" (it will be posted near the anniversary, {a}: mention it at the end)"}
    return free[0] if free else None


def expected_post_day() -> dt.date:
    """Episodes post one a day, oldest first, so a new one goes out after everything already waiting."""
    try:
        from . import publish
        waiting = publish.waiting_count(paths.config())
    except Exception:
        waiting = 0
    return dt.date.today() + dt.timedelta(days=waiting + 1)


def too_similar(script: dict, c: dict) -> str | None:
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()
    new = norm(script.get("event") or script.get("title"))
    for e in c.get("episodes", []):
        old = norm(e.get("event") or e.get("title"))
        if new and old and (new == old or new in old or old in new):
            return f"episode {e['number']} already covered {e.get('event') or e.get('title')}"
    return None


def _call(cmd_extra: list, system: str, prompt: str, cfg: dict) -> dict:
    if cfg["writer"].get("engine") == "codex_cli":
        from . import codex_cli
        schema = json.loads(cmd_extra[cmd_extra.index("--json-schema") + 1]) if "--json-schema" in cmd_extra else None
        try:
            return codex_cli.call(system, prompt, cfg, search="WebSearch" in cmd_extra, schema=schema)
        except RuntimeError as e:
            raise WriterUnavailable(str(e)) from e
    exe = review.claude_exe()
    if not exe:
        raise WriterUnavailable("the claude command was not found")
    cmd = [exe, "-p", "--output-format", "json", "--model", cfg["writer"].get("model", "sonnet"), "--safe-mode", "--strict-mcp-config",
           "--no-session-persistence", "--system-prompt", system] + cmd_extra
    work = paths.DATA / "llm"
    work.mkdir(parents=True, exist_ok=True)
    try:
        return review._claude(cmd, prompt, work, cfg)
    except RuntimeError as e:
        raise WriterUnavailable(str(e))
    except ValueError as e:
        raise WriterUnavailable(f"the answer was not valid JSON ({e})")


def story_problems(script: dict) -> list[str]:
    """What the new storytelling standard asks for beyond what the animator needs (2026-11-28)."""
    errs = []
    if not str(script.get("question", "")).strip():
        errs.append("add 'question': the one central question, problem or surprising detail")
    if len([h for h in script.get("hooks") or [] if str(h).strip()]) < 5:
        errs.append("add 'hooks': five possible opening lines; line 1 is the strongest true one")
    if len(script.get("sources") or []) < 2:
        errs.append("add 'sources' for the important claims (reliable sources, with URLs where possible)")
    lines = [b for sh in script.get("shots") or [] for b in sh.get("beats") or [] if isinstance(b, dict) and b.get("type") == "line"]
    if lines and len(str(lines[0].get("text", "")).split()) > 14:
        errs.append("line 1 is the hook: keep it under 12 words")
    if not script.get("title_options"):
        errs.append("add 'title_options': three title ideas")
    return errs


def fact_check(script: dict, take_budget, cfg: dict) -> dict:
    if not take_budget():
        return {"done": False, "reason": "daily limit of AI calls reached"}
    narr = [b["text"] for sh in script["shots"] for b in sh["beats"] if b.get("type") == "line"]
    prompt = json.dumps({"event": script.get("event"), "date": script.get("date"), "place": script.get("place"),
                         "narration": narr, "facts": script.get("facts", []), "labels": [sh.get("label") for sh in script["shots"] if sh.get("label")]},
                        ensure_ascii=False)
    try:
        out = _call(["--tools", "WebSearch", "--allowedTools", "WebSearch", "--json-schema", json.dumps(FACTCHECK_SCHEMA)],
                    FACTCHECK_SYSTEM, "Script to check:\n" + prompt, cfg)
    except WriterUnavailable as e:
        return {"done": False, "reason": str(e)}
    return {"done": True, **out, "provider": "Codex" if cfg["writer"].get("engine") == "codex_cli" else "Claude"}


def write_with_ai(number: int, take_budget, cfg: dict) -> dict:
    c = continuity()
    idea = next_idea(c, expected_post_day())
    if idea:
        idea = {k: v for k, v in idea.items() if k != "anniversary"}
    pilot = paths.read_json(paths.SERIES / "pilot.json", {})
    prompt = "\n\n".join([
        "SERIES BIBLE\n" + bible_text(),
        covered_text(c),
        feedback_summary(),
        "EVENT TO TELL: " + (json.dumps(idea, ensure_ascii=False) if idea else "choose a famous, surprising real event not covered yet"),
        FORMAT,
        "EXAMPLE OF A FINISHED SCRIPT (the approved pilot; match its storytelling, acting and framing, not its topic):\n" + json.dumps(pilot, ensure_ascii=False),
        f"Write episode {number}.",
    ])
    feedback, problems = "", []
    script = None
    for attempt in range(2):
        if not take_budget():
            raise WriterUnavailable("the daily limit of AI calls was reached")
        script = _call(["--tools", ""], SYSTEM, prompt + feedback, cfg)
        problems = validate(script) + story_problems(script) + ([too_similar(script, c)] if too_similar(script, c) else [])
        if not problems:
            break
        feedback = ("\n\nYOUR PREVIOUS SCRIPT:\n" + json.dumps(script, ensure_ascii=False)[:14000] +
                    "\n\nIT HAS THESE PROBLEMS. Return the corrected full script:\n- " + "\n- ".join(problems[:15]))
    if problems:
        raise WriterUnavailable("the script still had problems after a correction: " + "; ".join(problems[:4]))
    fc = fact_check(script, take_budget, cfg)
    if fc.get("done") and fc.get("problems") and take_budget():
        fix_prompt = (prompt + "\n\nYOUR SCRIPT:\n" + json.dumps(script, ensure_ascii=False)[:14000] +
                      "\n\nA FACT-CHECKER FOUND THESE PROBLEMS. Fix the narration, captions, labels and facts list, keep everything else, "
                      "and return the full corrected script:\n" + json.dumps(fc["problems"], ensure_ascii=False))
        try:
            fixed = _call(["--tools", ""], SYSTEM, fix_prompt, cfg)
            if not validate(fixed):
                script = fixed
                fc["corrected"] = True
        except WriterUnavailable:
            pass
    script["number"] = number
    script["idea"] = idea.get("id") if idea else None
    script["_writer"] = (f"Codex on ChatGPT plan ({cfg['writer'].get('codex_model') or 'default model'})"
                         if cfg["writer"].get("engine") == "codex_cli" else
                         f"claude command ({cfg['writer'].get('model', 'sonnet')})")
    script["_factcheck"] = fc
    if fc.get("done") and fc.get("sources"):                     # sources the fact-checker actually looked at
        have = {str(x.get("url", "")) for x in script.get("sources") or [] if isinstance(x, dict)}
        script["sources"] = list(script.get("sources") or []) + [x for x in fc["sources"] if str(x.get("url", "")) not in have]
    return script


def reserve_script(number: int) -> dict | None:
    c = continuity()
    used = {e.get("reserve") for e in c.get("episodes", [])} | {(paths.read_json(p, {}) or {}).get("reserve") for p in paths.EPISODES.glob("ep*/script.json")}
    for f in sorted((paths.SERIES / "reserve").glob("*.json")):
        if f.stem in used:
            continue
        s = paths.read_json(f)
        if s and not validate(s) and not too_similar(s, c):
            s["number"] = number
            s["reserve"] = f.stem
            s["_writer"] = f"ready-made reserve script ({f.name}), fact-checked when it was written"
            return s
    return None


def write_episode(number: int, take_budget, allow_reserve: bool = True) -> dict:
    """Write and save episode `number`'s script. Raises WriterUnavailable if nothing could be written."""
    cfg = paths.config()
    log = paths.log("studio")
    script = None
    reason = ""
    if cfg["writer"].get("engine") in ("claude_cli", "codex_cli"):
        try:
            script = write_with_ai(number, take_budget, cfg)
        except WriterUnavailable as e:
            reason = str(e)
            log.warning("writer: %s", reason)
    else:
        reason = "the writer is set to reserve scripts only"
    if script is None and allow_reserve:
        script = reserve_script(number)
        if script:
            script["_notes"] = f"Used a ready-made script because: {reason}"
    if script is None:
        raise WriterUnavailable(reason or "no script could be written")
    paths.write_json(paths.ep_dir(number) / "script.json", script)
    return script
