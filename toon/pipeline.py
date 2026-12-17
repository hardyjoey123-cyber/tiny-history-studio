"""One episode from script to finished MP4. Every stage saves its result, so a crash or restart picks up
where it stopped, and a changed stage only redoes what depends on it."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import voice, audio, paths, review, stage
from .render import frame_ranges, render_frame, render_shot, save_png

STAGES = ["voices", "timeline", "preview", "review", "final", "verify", "package"]


class Stopped(Exception):
    """The owner pressed Stop or Pause; the episode continues from its last checkpoint next time."""


class EpisodeError(Exception):
    """Something went wrong that a retry might fix. The message is plain words for the status page."""


class Episode:
    def __init__(self, number: int, cfg: dict | None = None, progress=None, should_stop=None, budget=None,
                 workdir: Path | None = None, outdir: Path | None = None):
        self.n = number
        self.cfg = cfg or paths.config()
        self.dir = Path(workdir) if workdir else paths.ep_dir(number)
        self.outdir = Path(outdir) if outdir else None        # set for pilots: delivered there, not to output\Ep NNN (never posted)
        self.progress = progress or (lambda stage_, pct, msg="": None)
        self.should_stop = should_stop or (lambda: False)
        self.budget = budget or (lambda: False)
        self.log = paths.log("studio")
        self.state = paths.read_json(self.dir / "state.json", None) or {"done": [], "tune": {}, "rounds": 0, "repairs": [], "history": []}

    # ---------------------------------------------------------------- bookkeeping
    def save(self):
        paths.write_json(self.dir / "state.json", self.state)

    def mark(self, stage_):
        if stage_ not in self.state["done"]:
            self.state["done"].append(stage_)
        self.state["history"].append([dt.datetime.now().isoformat(timespec="seconds"), stage_])
        self.save()

    def undo_from(self, stage_):
        i = STAGES.index(stage_)
        self.state["done"] = [s for s in self.state["done"] if STAGES.index(s) < i]
        self.save()

    def check(self):
        if self.should_stop():
            raise Stopped()

    @property
    def script(self) -> dict:
        s = paths.read_json(self.dir / "script.json")
        if not s:
            raise EpisodeError("the episode has no script yet")
        return s

    # ---------------------------------------------------------------- the whole run
    def run(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        errs = stage.validate(self.script)
        if errs:
            raise EpisodeError("the script has problems: " + "; ".join(errs[:5]))
        while True:
            if "voices" not in self.state["done"]:
                self.voices()
            if "timeline" not in self.state["done"]:
                self.timeline()
            if "preview" not in self.state["done"]:
                self.preview()
            if "review" not in self.state["done"]:
                again = self.review()
                if again:
                    continue
            break
        if "final" not in self.state["done"]:
            self.final()
        if "verify" not in self.state["done"]:
            self.verify()
        if "package" not in self.state["done"]:
            return self.package()
        return Path(self.state["output"])

    # ---------------------------------------------------------------- 1. voices
    def voices(self):
        self.progress("voices", 0, "recording the voices")
        s = self.script
        d = self.dir / "audio"
        d.mkdir(parents=True, exist_ok=True)
        old = {x.get("key"): x for x in paths.read_json(d / "lines.json", []) or []}
        speed = float(self.state["tune"].get("speed", 1.0))
        redo = set(self.state["tune"].pop("revoice", []) or [])
        out = []
        lines = [b for sh in s["shots"] for b in sh["beats"] if b.get("type") == "line"]
        if voice.settings()["engine"] != "legacy":                 # the storyteller narrator (2026-11-29)
            out = voice.record(s, d, speed, redo, old, check=self.check,
                               progress=lambda pc, msg: self.progress("voices", pc, msg),
                               takes=self.state["tune"].get("takes"))
            lines = []
        for i, b in enumerate(lines):
            self.check()
            v = audio.VOICES[b["who"]]
            sp = speed * float(b.get("speed", 1.0))                  # a line may be read slower (weight) or faster (excitement)
            key = hashlib.sha1(json.dumps([b["who"], b["text"], sp, v], sort_keys=True).encode()).hexdigest()[:12]
            name = f"line{i:02d}_{key}.wav"
            if key in old and (d / name).exists() and i not in redo:
                r = old[key]
            else:
                for attempt in range(2):
                    try:
                        r = audio.speak(b["who"], b["text"], d / name, sp)
                        break
                    except RuntimeError:
                        if attempt:
                            raise EpisodeError(f"the voice for line {i + 1} could not be made")
                r = r | {"key": key, "who": b["who"], "text": b["text"]}
            if "words" not in r:                                     # when each word is said, for captions on the beat
                r = r | {"words": audio.word_times(d / name)}
            out.append(r)
            self.progress("voices", (i + 1) / len(lines) * 100, f"line {i + 1} of {len(lines)}")
        keep = {x["wav"] for x in out}
        for f in d.glob("line*.wav"):
            if f.name not in keep:
                f.unlink(missing_ok=True)
        paths.write_json(d / "lines.json", out)
        self.mark("voices")

    # ---------------------------------------------------------------- 2. timeline + mix
    def timeline(self):
        self.progress("timeline", 0, "timing the shots to the voices")
        lines = paths.read_json(self.dir / "audio" / "lines.json", [])
        tl = stage.compile_timeline(self.script, lines, self.state["tune"])
        tl["fps"] = self.cfg["video"]["fps"]
        self.progress("timeline", 40, "checking nothing is cut off by the frame edge")
        from . import framecheck
        self.state["cutoffs"] = framecheck.fix_timeline(tl)                 # 2026-12-07: re-frame shots that slice anything
        self.state["captions_moved"] = review.place_captions(tl)       # captions step aside for faces and the action
        for sh in tl["shots"]:
            sh["hash"] = stage.shot_hash(tl, sh)
        paths.write_json(self.dir / "timeline.json", tl)
        lv = audio.mix(tl, self.dir / "audio", self.dir / "mix.wav", seed=self.n)
        self.state["levels"] = lv
        self.state["silences"] = audio.silences(self.dir / "mix.wav")
        self.mark("timeline")

    def tl(self) -> dict:
        return paths.read_json(self.dir / "timeline.json")

    # ---------------------------------------------------------------- drawing shots (several at once)
    def render_shots(self, kind: str, scale: float, step: int, label: str) -> tuple[list[Path], dict]:
        tl = self.tl()
        fps = self.cfg["video"]["fps"]
        d = self.dir / "shots"
        d.mkdir(parents=True, exist_ok=True)
        from . import scene3d
        if scene3d.enabled(self.cfg):                           # 2026-12-14: the 3D look (Blender), own file names
            return self.render_shots_3d(tl, d, kind, scale, step, label)
        jobs, files = [], []
        for i, sh in enumerate(tl["shots"]):
            f = d / f"{kind}_{i:02d}_{sh['hash']}.mp4"
            files.append(f)
            if not f.exists():
                jobs.append((i, f))
        for f in d.glob(f"{kind}_*.mp4"):                       # shots that changed: drop the old drawings
            if f not in files:
                f.unlink(missing_ok=True)
        stats = paths.read_json(d / f"{kind}_stats.json", {}) or {}
        if jobs:
            if os.environ.get("TOON_LOW_PRIORITY") is None and self.cfg["limits"].get("low_priority", True):
                os.environ["TOON_LOW_PRIORITY"] = "1"
            workers = max(1, min(int(self.cfg["limits"]["render_workers"]), len(jobs), os.cpu_count() or 2))
            frames = {i: b - a for i, (a, b) in enumerate(frame_ranges(tl, fps))}
            total = sum(frames[i] for i, _ in jobs) or 1
            done = 0
            with ProcessPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(render_shot, str(self.dir / "timeline.json"), i, str(f), scale, fps, step): (i, f) for i, f in jobs}
                try:
                    for fut in _as_completed(futs):
                        i, f = futs[fut]
                        stats[tl["shots"][i]["hash"]] = fut.result()
                        done += frames[i]
                        self.progress(label, done / total * 100, f"shot {i + 1} of {len(tl['shots'])} drawn")
                        if self.should_stop():
                            for x in futs:
                                x.cancel()
                            raise Stopped()
                except Stopped:
                    raise
                except Exception as e:
                    raise EpisodeError(f"drawing a shot failed: {e}")
            paths.write_json(d / f"{kind}_stats.json", stats)
        return files, stats

    def render_shots_3d(self, tl: dict, d: Path, kind: str, scale: float, step: int, label: str) -> tuple[list[Path], dict]:
        """3D shots, one at a time (Blender already uses the whole graphics chip / every core)."""
        from . import scene3d
        fps = self.cfg["video"]["fps"]
        files, jobs = [], []
        for i, sh in enumerate(tl["shots"]):
            f = d / f"{kind}3d_{i:02d}_{sh['hash']}.mp4"
            files.append(f)
            if not f.exists():
                jobs.append((i, f))
        for f in d.glob(f"{kind}3d_*.mp4"):
            if f not in files:
                f.unlink(missing_ok=True)
        stats = paths.read_json(d / f"{kind}3d_stats.json", {}) or {}
        from . import farm
        farm_jobs = [(i, f) for i, f in jobs if scene3d.is_3d_shot(tl["shots"][i])]
        if farm_jobs and farm.enabled():                       # on GitHub: many computers draw at once (toon/farm.py)
            try:
                stats.update(farm.render(tl, farm_jobs, kind, scale, fps, step, kind == "prev",
                                         progress=lambda pc, msg: self.progress(label, pc, msg),
                                         log=lambda m: (self.log.info(m), print(m, flush=True))))
            except Exception as e:
                raise EpisodeError(f"the 3D render farm failed: {e}")
            paths.write_json(d / f"{kind}3d_stats.json", stats)
            jobs = [(i, f) for i, f in jobs if (i, f) not in farm_jobs]          # map and title cards: drawn here
        frames = {i: b - a for i, (a, b) in enumerate(frame_ranges(tl, fps))}
        total = sum(frames[i] for i, _ in jobs) or 1
        done = 0
        for i, f in jobs:
            if self.should_stop():
                raise Stopped()
            try:
                stats[tl["shots"][i]["hash"]] = scene3d.render_shot(str(self.dir / "timeline.json"), i, str(f), scale, fps, step,
                                                                    preview=kind == "prev")
            except Exception as e:
                raise EpisodeError(f"drawing 3D shot {i + 1} failed: {e}")
            done += frames[i]
            self.progress(label, done / total * 100, f"3D shot {i + 1} of {len(tl['shots'])} drawn")
            paths.write_json(d / f"{kind}3d_stats.json", stats)
        return files, stats

    def concat(self, files: list[Path], out: Path, audio_wav: Path | None, final: bool) -> None:
        lst = out.with_suffix(".txt")
        lst.write_text("".join(f"file '{f.as_posix()}'\n" for f in files), encoding="utf-8")
        tmp = out.with_suffix(".tmp.mp4")
        cmd = [paths.ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst]
        if audio_wav:
            cmd += ["-i", audio_wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k" if final else "128k", "-ar", "48000"]
            if final:
                # loudnorm alone can overshoot (ep3 peaked at +0.4 dBFS), so a -3 dBFS limiter catches it before AAC
                cmd += ["-af", "loudnorm=I=-15:TP=-1.5:LRA=11,alimiter=limit=0.708:level=disabled:attack=1:release=50"]
            cmd += ["-shortest"]
        else:
            cmd += ["-c", "copy"]
        cmd += ["-movflags", "+faststart", tmp]
        p = paths.run(cmd)
        lst.unlink(missing_ok=True)
        if p.returncode != 0 or not tmp.exists():
            raise EpisodeError("joining the shots failed: " + p.stderr[-300:])
        os.replace(tmp, out)

    # ---------------------------------------------------------------- 3. preview
    def preview(self):
        self.check_disk()
        files, _ = self.render_shots("prev", 0.5, 2, "preview")
        self.concat(files, self.dir / "preview.mp4", self.dir / "mix.wav", final=False)
        self.mark("preview")

    # ---------------------------------------------------------------- 4. review and repair
    def review(self) -> bool:
        """Returns True when repairs were made and the episode must be timed and drawn again."""
        self.progress("review", 10, "checking the timing, framing and captions")
        tl = self.tl()
        issues = review.tech_checks(tl, self.cfg)
        for a, b in self.state.get("silences", []):
            if a > 0.5 and b < tl["end"]["t0"] - 0.2:
                issues.append({"kind": "silence", "shot": None, "detail": f"the sound drops out from {a}s to {b}s", "fix": "none"})
        self.progress("review", 30, "drawing review frames")
        rdir = self.dir / "review"
        frames = review.review_frames(tl, rdir, video=self.dir / "preview.mp4" if self.is_3d() else None)
        for f in frames:
            if f["std"] < 4 and "end card" not in f["label"]:
                issues.append({"kind": "blank", "shot": f["label"].split()[0], "detail": f"frame at {f['t']}s looks blank", "fix": "none"})
        sheets = (paths.read_json(rdir / "frames.json", {}) or {}).get("sheets", [])
        rounds = int(self.state.get("rounds", 0))
        max_rounds = int(self.cfg["review"].get("max_repair_rounds", 2))
        vision = self.state.get("vision") or {}
        if rounds == 0 or rounds >= max_rounds or self.state.get("vision_pending"):
            self.progress("review", 55, "looking at the frames")
            vision = review.vision_review(rdir, sheets, self.cfg, self.budget, [sh["id"] for sh in tl["shots"]],
                                          review.story_brief(self.script, tl))
            self.state["vision"] = vision
            self.state["vision_pending"] = False
        if vision.get("done"):
            for it in vision.get("issues", []):
                issues.append({**it, "source": "visual review"})
        for i in issues:                                                 # captions over a body are fine; only faces count
            if i.get("source") == "visual review" and i.get("kind") == "caption_overlap" and "face" not in str(i.get("detail", "")).lower():
                i["fix"] = "none"
        failed = review.checklist_failures(vision)
        for item, v in failed.items():                                   # checklist answers that a camera change can help with
            for sid in v.get("shots") or [None]:
                fix = {"first_frame_action": "act_now", "actions_visible": "zoom_in"}.get(item, "none")
                issues.append({"kind": "checklist:" + item, "shot": sid, "detail": v.get("note", ""), "fix": fix,
                               "source": "visual review"})
        fixable = [i for i in issues if i.get("fix") not in (None, "none")]
        self.state.setdefault("reviews", []).append({"round": rounds, "issues": issues, "vision_done": bool(vision.get("done")),
                                                     "vision_reason": vision.get("reason", ""), "vision_score": vision.get("score"),
                                                     "checklist": vision.get("checklist") if vision.get("done") else None})
        if self.restage(issues, failed):
            return True
        if fixable and rounds < max_rounds:
            tune, changes, revoice = review.plan_repairs(fixable, self.state["tune"], [sh["id"] for sh in tl["shots"]])
            if changes:
                self.state["tune"] = tune
                self.state["rounds"] = rounds + 1
                self.state["repairs"] += [f"round {rounds + 1}: {c}" for c in changes]
                self.state["vision_pending"] = any(i.get("source") == "visual review" for i in fixable)
                self.log.info("ep%d review round %d: %s", self.n, rounds + 1, "; ".join(changes))
                self.undo_from("voices" if revoice else "timeline")
                return True
        self.state["open_issues"] = issues
        self.mark("review")
        return False

    RESTAGE_KINDS = {"slow_open", "no_action", "same_framing", "no_closeup", "checklist:first_frame_action",
                     "checklist:opening_reason_to_stay", "checklist:animation_matches_narration", "checklist:actions_visible",
                     "checklist:scenes_move_story", "checklist:ending_payoff"}

    def restage(self, issues: list[dict], failed: dict) -> bool:
        """Problems seen in the rendered video that only new staging can fix (nobody acts, the opening picture does not show
        line 1, no payoff on screen): once per episode, the writer re-stages the shots with the narration, facts and sources
        locked, and the episode is voiced, timed and drawn again. Returns True when that happened."""
        if self.state.get("restaged") or self.state.get("restage_tried"):
            return False
        notes = [f"{i['kind'].replace('checklist:', '')} (shot {i.get('shot') or '-'}): {i.get('detail', '')}"
                 for i in issues if i.get("kind") in self.RESTAGE_KINDS]
        if not notes:
            return False
        self.state["restage_tried"] = True
        self.save()
        from . import writer
        self.progress("review", 70, "re-staging the shots the review flagged")
        new = writer.revise_staging(self.script, notes, self.budget, self.cfg)
        if not new:
            self.log.info("ep%d: re-staging was not possible (no writer call left or the revision did not pass the checks)", self.n)
            return False
        paths.write_json(self.dir / "script.before-restage.json", self.script)
        paths.write_json(self.dir / "script.json", new)
        self.state["restaged"] = {"notes": notes, "at": dt.datetime.now().isoformat(timespec="seconds")}
        self.state["repairs"].append("re-staged after the video review: " + "; ".join(notes[:4]))
        self.state["vision_pending"] = True
        self.log.info("ep%d re-staged after review: %s", self.n, "; ".join(notes[:4]))
        self.undo_from("voices")
        return True

    # ---------------------------------------------------------------- 5. final render
    def final(self):
        self.check_disk()
        files, stats = self.render_shots("full", 1.0, 1, "final")
        self.state["render_stats"] = {k: v for k, v in stats.items() if k in {sh["hash"] for sh in self.tl()["shots"]}}
        self.concat(files, self.dir / "final.mp4", self.dir / "mix.wav", final=True)
        self.mark("final")

    # ---------------------------------------------------------------- 6. checks on the finished file
    def verify(self):
        self.progress("verify", 10, "checking the finished video")
        f = self.dir / "final.mp4"
        tl = self.tl()
        v = self.cfg["video"]
        probe = paths.run([paths.ffprobe(), "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels:format=duration",
                           "-of", "json", f])
        try:
            info = json.loads(probe.stdout)
        except ValueError:
            raise EpisodeError("the finished video could not be read")
        vs = [s for s in info.get("streams", []) if s["codec_type"] == "video"]
        as_ = [s for s in info.get("streams", []) if s["codec_type"] == "audio"]
        dur = float(info.get("format", {}).get("duration", 0))
        checks = {
            "video stream is H.264": bool(vs) and vs[0]["codec_name"] == "h264",
            f"size is {v['width']} x {v['height']}": bool(vs) and (vs[0]["width"], vs[0]["height"]) == (v["width"], v["height"]),
            f"{v['fps']} frames per second": bool(vs) and vs[0]["r_frame_rate"] in (f"{v['fps']}/1",),
            "pixel format plays everywhere (yuv420p)": bool(vs) and vs[0].get("pix_fmt") == "yuv420p",
            "audio stream is AAC": bool(as_) and as_[0]["codec_name"] == "aac",
            "length matches the timeline": abs(dur - tl["duration"]) < 0.3,
            f"length is {v['min_seconds']}-{v['max_seconds']} seconds": v["min_seconds"] - 1 <= dur <= v["max_seconds"] + 2,
        }
        # loudness of the finished file
        lp = paths.run([paths.ffmpeg(), "-hide_banner", "-nostats", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-"])
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", lp.stderr)
        tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", lp.stderr)
        loud = float(m[-1]) if m else None
        peak = float(tp[-1]) if tp else None
        checks["loudness is normal for social video (-18 to -12 LUFS)"] = loud is not None and -18 <= loud <= -12
        checks["no clipping (peak below 0 dBFS)"] = peak is not None and peak < 0
        # picture: no blank shots, and every shot moves
        stats = self.state.get("render_stats", {})
        checks["no blank frames"] = all(s.get("std_min", 99) > 4 for s in stats.values())
        checks["every shot visibly moves"] = all(s.get("diff_max", 0) > 0.4 for s in stats.values())
        motion = self.opening_motion(f)
        self.state["opening_motion"] = motion
        checks["the first second of the finished video shows movement"] = motion is None or motion >= 0.6
        self.progress("verify", 40, "listening to the dialogue")
        heard = self.transcribe(tl)
        checks["every line of dialogue can be heard" + ("" if heard.get("done") else " (level check only)")] = heard["ok"]
        self.state["verify"] = {"checks": checks, "duration": round(dur, 2), "loudness_lufs": loud, "true_peak_dbfs": peak, "speech": heard}
        self.save()
        bad = [k for k, ok in checks.items() if not ok]
        hard = [k for k in bad if k not in ("loudness is normal for social video (-18 to -12 LUFS)",
                                            "the first second of the finished video shows movement")]   # reported, never blocks posting
        if hard:
            self.log.warning("ep%d failed checks: %s", self.n, bad)
            self.undo_from("timeline" if any(k.startswith("every line of dialogue") for k in bad) else "final")
            raise EpisodeError("the finished video failed: " + "; ".join(hard))
        self.mark("verify")

    def opening_motion(self, video: Path) -> float | None:
        """Average pixel change between the first frame of the FINISHED file and the frames at 0.3, 0.6 and 0.9 s, in the
        picture area under the hook (the hook words animate by themselves, so they are left out). None if it cannot be read."""
        import numpy as np
        frames = []
        for t in (0.0, 0.3, 0.6, 0.9):
            import subprocess
            p = subprocess.run([str(x) for x in (paths.ffmpeg(), "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1",
                                                 "-vf", "scale=270:480", "-f", "rawvideo", "-pix_fmt", "gray", "-")],
                               capture_output=True, creationflags=paths.NO_WINDOW)
            if p.returncode != 0 or len(p.stdout or b"") != 270 * 480:
                return None
            frames.append(np.frombuffer(p.stdout, np.uint8).reshape(480, 270)[160:400].astype(np.float32))
        return round(float(np.mean([np.abs(x - frames[0]).mean() for x in frames[1:]])), 2)

    def level_check(self, tl: dict) -> dict:
        """Fallback when speech recognition cannot run: every line's stretch of the finished mix must be loud enough."""
        import numpy as np
        import soundfile as sf
        x, sr = sf.read(str(self.dir / "mix.wav"), dtype="float32")
        x = x.mean(axis=1) if x.ndim > 1 else x
        per = []
        for ln in tl["lines"]:
            seg = x[int(ln["t0"] * sr): int(ln["t1"] * sr)]
            db = 20 * np.log10(max(float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0, 1e-9))
            per.append({"line": ln["i"] + 1, "who": ln["who"], "level_db": round(db, 1)})
        return per

    def transcribe(self, tl: dict) -> dict:
        """Speech recognition on the final mix: each line must be heard where the script says it is.
        If recognition is unavailable, a level check is done instead and the report says so."""
        reason = ""
        try:
            import numpy as np
            import soundfile as sf
            from faster_whisper import WhisperModel
            try:
                model = WhisperModel("base.en", device="cpu", compute_type="int8", local_files_only=True)
            except Exception:
                model = WhisperModel("base.en", device="cpu", compute_type="int8")
            x, sr = sf.read(str(self.dir / "mix.wav"), dtype="float32")    # decode ourselves (16 kHz mono for the model)
            x = x.mean(axis=1) if x.ndim > 1 else x
            x = np.convolve(x, np.ones(3) / 3, mode="same")[:: max(1, sr // 16000)].astype(np.float32)
            segs, _ = model.transcribe(x, word_timestamps=True, vad_filter=False, beam_size=1, language="en")
            words = [(w.start, w.end, w.word) for s in segs for w in (s.words or [])]
        except Exception as e:
            reason = f"speech recognition could not run ({e})"
            per = self.level_check(tl)
            ok = all(p["level_db"] > -35 for p in per)
            return {"ok": ok, "done": False, "method": "level check (every line's stretch of the mix is loud enough)",
                    "reason": reason, "levels": per}
        import difflib
        per = []
        for ln in tl["lines"]:
            heard = " ".join(w for a, b, w in words if a < ln["t1"] + 0.3 and b > ln["t0"] - 0.3)
            norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower())
            sim = difflib.SequenceMatcher(None, norm(ln["text"]), norm(heard)).ratio()
            per.append({"line": ln["i"] + 1, "who": ln["who"], "said": ln["text"], "heard": heard.strip(), "match": round(sim, 2)})
        ok = all(p["heard"] for p in per) and sum(p["match"] for p in per) / max(1, len(per)) >= 0.5
        return {"ok": ok, "done": True, "method": "speech recognition (Whisper base.en, on this computer)", "lines": per,
                "average_match": round(sum(p["match"] for p in per) / max(1, len(per)), 2)}

    # ---------------------------------------------------------------- 7. the delivery folder
    def package(self) -> Path:
        from . import package
        self.progress("package", 50, "making the cover, captions and post text")
        out = package.deliver(self)
        self.state["output"] = str(out)
        self.state["finished"] = dt.datetime.now().isoformat(timespec="seconds")
        self.mark("package")
        self.progress("package", 100, "finished")
        return out

    def check_disk(self):
        free = shutil.disk_usage(paths.ROOT).free / 1e9
        if free < float(self.cfg["limits"]["min_free_disk_gb"]):
            raise EpisodeError(f"only {free:.1f} GB free on the disk; rendering waits until there is {self.cfg['limits']['min_free_disk_gb']} GB")

    def cover_frame(self) -> "object":
        tl = self.tl()
        best, score = tl["shots"][0], -1
        for sh in tl["shots"]:                                   # the shot with the most people in it (never a map or title card)
            if sh.get("screen"):
                continue
            n = len([c for c in sh["chars"].values() if c["init"]["visible"]])
            if n > score:
                best, score = sh, n
        t = min(best["t1"] - 0.2, best["t0"] + (best["t1"] - best["t0"]) * 0.55)
        if self.is_3d():
            from . import scene3d
            return scene3d.stills(tl, [t], 1.0, self.dir / "shots", overlays=False)[0]
        return render_frame(tl, t, 1.0, overlays=False)

    def is_3d(self) -> bool:
        from . import scene3d
        return scene3d.enabled(self.cfg)


def _as_completed(futs):
    from concurrent.futures import as_completed
    return as_completed(futs)
