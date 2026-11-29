# Cartoon Studio — "TINY HISTORY"

A daily animated history short, made on this computer. Built 2026-11-17; switched to history on 2026-11-17 at Joey's request
(narrator voice-over, characters don't talk, look modelled on the "Historically" channel's cartoons).

### Codex connection (added 2026-11-28)

Codex is selected for scriptwriting, web fact-checking and frame review. **Double-click
`Restart Cartoon Studio.bat` once to activate the updated code in the running studio.**
It reuses your existing ChatGPT login; if sign-in is needed, it opens the normal login flow.
The desktop app's bundled CLI was found and its location saved locally. If it moves after
an app update, `Connect Codex.bat` can install the standalone CLI using Node.js.

- Uses the ChatGPT plan's Codex allowance, subject to usage limits; API keys are removed from
  the child process and API authentication is refused. No paid API fallback.
- Keeps the shared 30 AI calls/day cap, existing script checks, reserve scripts, animation,
  voices, queue, schedule and publishing settings.
- Review images are attached directly to Codex. Fact-checking has live web search; other
  calls have web search disabled. Calls are read-only, ephemeral and limited to 900 seconds.
- `[codex] enabled = true` overrides the writer and review engines after restart.
  Set it to `false` and restart to restore the saved Claude settings. `writer.codex_model = ""`
  uses Codex's default model.
- `python -m toon codex-status` checks sign-in without spending a model call.
- This connects the **local PC producer**. The optional GitHub cloud setup below still uses
  its existing Claude token: before moving production there, turn `[codex] enabled` off or
  separately set up Codex authentication on that runner. No ChatGPT credentials are copied to GitHub.

Validation: ChatGPT CLI sign-in confirmed locally. All 51 automated connector and studio checks
passed (`python -m unittest discover -s tests`). A live generation could not run in the editing session because
Windows denied initializing the nested Codex app-server; generation needs verification
after the normal studio restart.

**The show:** each episode tells one real historical event in 35–58 seconds (vertical 1080 × 1920, 30 fps). A narrator tells
the story; cartoon people in period costume act it out silently. Episode 1: *The Great Fire of London* (1666).

## The short version

| I want to… | Do this |
|---|---|
| Watch an episode | Open `output\` — each episode has its own folder with the MP4 |
| See what it is doing | **http://127.0.0.1:8830** (or double-click `Start Cartoon Studio.bat`) |
| Pause / resume | Buttons on the status page |
| Make one right now | **Make the next episode now** on the status page |
| Stop it | `Stop Cartoon Studio.bat` (or the button). Unfinished work continues next time |
| Stop it starting with Windows | Right-click `remove-startup.ps1` → Run with PowerShell (`install-startup.ps1` turns it back on) |

The old mitten cartoon ("Unclaimed") is kept in `output\Old - Unclaimed (mitten show)\` and `archive\unclaimed\`.

## What happens each day

After 9:00 (if the computer is on and nothing else is being made) it makes **one** new episode:

1. **Script** — the `claude` command on your Claude plan (no API key, no extra bill) writes a narrated script about the next
   event in `series\backlog.json` (42 events across eras and continents), in the exact format the animator understands.
2. **Fact-check** — a second `claude` call checks every claim, with web search. Problems go back for correction. The result is
   in the episode's quality report. If the selected writer can't be reached, a ready-made, already-checked script from `series\reserve\` is used.
3. **Voice** — Kokoro narrator `am_michael` (the voice from your TikTok clips), on this computer. Its real timing sets every shot.
4. **Animation** — every frame drawn by code (Skia): costume-able historical people (pale egg-shaped faces, dot eyes, big
   brows, outlined bodies), painted period scenes (cities, castles, deserts, seas, the Moon, interiors), date cards, schematic
   maps with routes, fire/smoke/explosions/fireworks, camera moves. No AI images or video.
5. **Sound** — music made by code for each mood (mystery, tense, epic, sad, bouncy), lowered under the narrator; sound effects.
6. **Review and repair** — preview, ~35 sample frames, technical checks, and the selected AI looking at the frames next to the style
   sheet. Targeted fixes, only changed shots redrawn, at most 2 rounds.
7. **Final + checks** — H.264/AAC 1080 × 1920 30 fps, length, loudness, no clipping, no blank or frozen shots, and speech
   recognition confirms every narration line can be heard.
8. **Delivery** — `output\Ep NNN - Title\`: MP4, `cover.png`, `captions.srt`, `post.txt` (title, description, hashtags), `quality-report.md`
   (checks, review, the facts used and the fact-check).

Missed days are skipped (no pile-up). A crash or restart continues from the last finished step. Only one copy can run.

### Improvements added 2026-11-28 (Joey: "do them all")

- **Hook:** shot 1 is no longer a plain title card. It opens on a scene with people, and the script's `hook` (2–5 words)
  shows big and yellow at the top for the first ~2.5 s (`render.draw_hook`). Captions are bigger (92 px, were 78).
  The end card now says "FOLLOW FOR A NEW STORY DAILY". `RENDER_VERSION` is 11.
- **Titles:** the writer adds `yt_title` (a curiosity title, ≤ 55 characters), used for YouTube (`package.youtube_title`).
  The cover shows the hook. `era` adds #ancienthistory / #medievalhistory / #earlymodernhistory / #modernhistory.
- **Topics:** `series/backlog.json` puts well-known topics first (Titanic, pyramids, King Tut, Moon landing…) and has
  `anniversary` (MM-DD). A topic whose anniversary falls in the week the episode will post is picked first.
  Old order saved in `data/backlog-before-2026-11-28.json`.
- **2 a day (since 2026-11-28, Joey said "Yes, try 2 a day"; a 2-week test, compare views ~12 Dec):**
  `[schedule] episodes_per_day = 2` and `[publish] hours = [11, 17]` (one YouTube post at 11:00 and one at 17:00).
  To go back to 1 a day: `episodes_per_day = 1`, `hours = [17]`, `stock_target = 3`, `max_per_day_when_low = 2`.
- **Stock:** `[schedule] stock_target = 6`. While fewer than 6 finished episodes wait to post, up to
  `max_per_day_when_low = 3` are made a day (this is also the catch-up after days off). Claude call cap 30/day.
- **Posting ahead:** `[publish] days_ahead = 3`. Today and the next 2 days (each posting hour) are booked in Buffer, so YouTube
  posts happen even with this PC off. Status `scheduled` in `data/posts.json`.
- **Writer retries:** 10 min, then 30, then 60 after a failure; timeout 900 s.
- **Views:** every 6 h the publisher reads views/likes/comments of posted episodes from Buffer (`stats` in
  `posts.json`) and writes `feedback/youtube.csv`, which the writer reads before each new script.
  Episodes 1–4 were posted by hand, so they have no numbers here.

### Storytelling upgrade, 2026-11-28 (Joey's brief: "engaging animated stories")

Pilot: the Wright brothers, remade as **`output/Pilots/wright-1903/`** (video, script, timed shot list, sources, three
titles, phone check). Its script is now `series/pilot.json`, the example the writer copies. The old Great Fire pilot
lives on as `tests/fixture-great-fire.json` (engine tests only). Pilots are made with
`.venv\Scripts\python.exe -m toon pilot <script.json> <name>`: they are kept in `pilots/<name>/` and
`output/Pilots/<name>/` and are **never posted** (the publisher only reads `output/Ep NNN - …`).

- **Writer rules** (`writer.FORMAT`): one central `question`; five `hooks`, the strongest true one is line 1 and is SHOWN
  in the first 1–2 s; no date cards (date/place go in a `label` over the action; `stage.validate` refuses a title card as
  shot 1); plain words; length set by the story (20–58 s, `min_seconds = 20`); `sources`, `reconstructed`,
  `title_options`; every shot has `does` (what we see). `writer.story_problems` sends a script back if these are missing.
  The fact-check also returns the sources it used, and they are added to the script.
- **Acting tools** (in `stage.py` / `hscenes.py` / `render.py`):
  - Props with an `id` move: `{"type":"prop","id":…,"to":{"x","air","rot"},"dur","delay","ease","set":{…},"land":…}`.
    Moves of one prop queue up, never overlap. The camera can follow a prop (`"on": ["@id"]`) and eyes can follow it
    (`"look": "@id"`).
  - `hold` (what is in a hand can change per beat), `item` `toss` (a flipped coin), new gestures `hammer`, `squeeze`,
    `hold_out`, `grab_high`, `toss`, `push`, `dig`, `shade_eyes`.
  - `photo` beat (shutter click, freeze, sepia print), `compare` beat (two growing bars), effects `gust`, `ash`, `sand`.
  - New props: `wright_flyer` (pilot lying on the wing, spinning propellers, `broken`), `rail`, `box_camera`, `shed`,
    `chest` (`open`), `dune`. New sounds: `engine`, `click`, `crunch`, `hammer`, `coin`, `dig`.
  - A scene with a different `"take"` restages the same place with a fresh layout.
- **Editing:** hard cuts by default (`"transition": "fade"|"flash"` only when asked); no fade-in at the start; the
  ending is a 1.4 s hold on the last action with a small logo and "FOLLOW FOR MORE" (no closing card).
- **Captions:** each recorded line is run through speech recognition (`audio.word_times`), and caption words land on the
  spoken words. Phrases break at punctuation, at most 4 words, never a lonely last word.
- **Voice and sound:** a line can have `speed` (slower for weight) and `gap` (a real pause). Music ducks further under
  speech (-70 %).
- **Review:** the automatic reviewer no longer "fixes" quiet shots with zooms and cut-ins; it reports that nobody is
  acting. Each delivery has `phone-check.jpg` (key moments at phone size, with the Shorts buttons and title area shaded).
- `RENDER_VERSION` 12.

## Folders

```
cartoons/
  output/          finished episodes (one folder each)          <- watch these
  episodes/epNNN/  working files: script.json, audio/, timeline.json, preview.mp4, review/ (frames), state.json
  series/          bible.md, style-guide.md, backlog.json (events to tell), continuity.json (events already told),
                   pilot.json (episode 1, also the example the writer follows), reserve/ (backup scripts), reference/ (style sheets)
  feedback/        put audience numbers here (see README inside)
  assets/fonts/    Lilita One (SIL Open Font License, from Google Fonts)
  data/            queue.json, studio.log, budget.json (calls to claude today)
  toon/            the program        tests/  the checks       archive/  the old mitten show
  config.toml      settings (episodes per day, start hour, call limits, render workers)
```

## Limits

- AI calls (writing + fact-check + frame review): at most **30 a day** (Joey raised it from 14 on 2026-11-28; 10 before that). Nothing paid is used.
- Rendering uses 3 worker processes at below-normal priority and waits if less than 5 GB of disk is free.
- Working drawings of finished episodes are deleted after 14 days; finished videos are never deleted.
- YouTube posting is automatic since 2026-11-24 (see below). TikTok is not; `post.txt` in each folder is ready to paste.

## Where the show is posted (set up 2026-11-24, Joey asked)

- **YouTube:** channel **Tiny History Cartoons**, https://www.youtube.com/@tinyhistorycartoons (channel id
  `UCr6hkJuEaOzyY8R8GVtTf_A`). A Brand Account channel under Joey's Google login, so no extra password. Picture =
  `upload/avatar.png`. Episodes go up as Shorts: Ep 1 public 2026-11-24 (youtube.com/shorts/MILsnTyFhrs), Ep 2–4
  scheduled 5:00 PM on Nov 25 / 26 / 27 (0Rj_yJ6BF4s, vWCMl2sNuxE, qEs4PQOTaxY). Settings used: "not made for kids",
  title/description from `post.txt`, hashtags `#history #shorts #animation #tinyhistory` + the episode's own.
- **TikTok:** a new account is needed. Joey's Google sign-in on TikTok already belongs to @clutchclipsdaily4, so the new
  one must be made with an email + password + code, which only Joey can type. Suggested name: Tiny History,
  handle @tinyhistorycartoons, picture `upload/avatar.png`.
- **Automatic YouTube posting (since 2026-11-24, Joey: "do it all yourself"):** `toon/publish.py`, settings in
  `[publish]` in `config.toml`. A "publisher" thread posts **one finished episode per slot (11:00 and 17:00 since 2026-11-28)**, oldest
  first, starting at Ep 5, through Buffer (channel "Tiny History Cartoons", Buffer id `6b0639cc8541f09ecb951000`).
  The MP4 goes to Cloudinary first, then Buffer shareNow, then Cloudinary copy is deleted. Keys are read from
  `../clipper/.env` (shared with the clipper). Record of what was posted: `data/posts.json` (status `published`,
  `failed`, or `check` = Buffer didn't answer, look at Buffer's Sent tab; it never resends on its own).
  Turn off: `enabled = false`, then stop/start the studio. Checked with a Buffer draft (deleted after), not yet with a
  real post: the first real one is Ep 5 on the first day it exists, after 17:00. Buffer free plan is now full (3/3:
  Pinterest, clutchclipsdaily4 TikTok, this YouTube), so a Tiny History TikTok can't be added to Buffer for free.
- **YouTube playlists by era (made 2026-11-28, public, in YouTube Studio):**
  - Ancient History (before AD 500): https://www.youtube.com/playlist?list=PLFykVahdb1l4 (Ep 2)
  - Early Modern History (1500-1800): https://www.youtube.com/playlist?list=PLFCaRycFzeP0 (Ep 1, 3, 4)
  - Modern History (1800-today): https://www.youtube.com/playlist?list=PLaJlT9oaeJr4 (Ep 5)
  - Medieval History (500-1500): not made yet; make it when Ep 7 (printing press) is live (Sun 29 Nov 17:00).
  - **New episodes are NOT added automatically** (Buffer can't set a playlist). Add each one by hand in Studio
    (Content → Playlists → playlist → Add videos) once it is live. Its era is `"era"` in `episodes/epNNN/script.json`.
    Still to add: Ep 6 Great Wall → Ancient (live Sat 28 Nov 17:00), Ep 7 → Medieval, Ep 8 Titanic → Modern (Mon 30 Nov).
    A one-time scheduled task "tiny-history-playlists-ep6-8" (Claude app, Mon 30 Nov 18:30) makes Medieval and adds these three.
- **Upload copies:** Claude in Chrome can only send files under 10 MB, so `upload/epNNN.mp4` are re-encoded copies
  (H.264 2-pass, ~1.2 Mbit/s, 9.4 MB). Make them with 3 ffmpeg threads only: a full-speed encode froze Chrome.
- Claude in Chrome stalls whenever Joey's Chrome window is showing another tab (screenshots time out). Wait or open a new tab.

## Running on GitHub with the PC off (built 2026-11-28, Joey chose "Free cloud (GitHub)")

- **Set up once:** double-click `Set up cloud studio.bat` (runs `cloud-setup.ps1`). It installs the GitHub command
  `gh` if needed, signs in to GitHub and Claude in the browser (Joey only), makes the private repository
  `tiny-history-studio` from this folder, copies the Buffer and Cloudinary keys from `..\clipper\.env` into GitHub's
  encrypted secrets (never shown), stores the Claude token (`claude setup-token`) as `CLAUDE_CODE_OAUTH_TOKEN`, sets
  `[cloud] producer = "github"`, restarts the studio and starts the first shift.
- **What GitHub does** (`.github/workflows/studio.yml`, `toon/cloud.py`): at 09:00 and 17:30 Chicago time it checks
  Buffer, refreshes view numbers, and makes episodes (at most `max_new_per_shift`) until `booked_ahead` (3) are booked in
  Buffer; each is booked for the next free day at 17:00. Every finished episode becomes a GitHub release `ep-NNN` (video,
  cover, script, shot list, sources, titles). The memory files (`data/queue.json`, `posts.json`, `budget.json`,
  `series/continuity.json`, `feedback/`) are committed back. Free minutes on a private repository: 2,000 a month;
  one episode is roughly 20–40 minutes.
- **This PC in follower mode** (`producer = "github"`): it makes and posts nothing; every hour while it is on it runs
  `python -m toon sync` (`toon/follow.py`): takes the cloud's memory files and downloads new episodes into `output\`.
- **Code changes** made on this PC reach the cloud only after `git push` (commit the change, then push).
- Not in the cloud: the Pin Agent, the clipper and the dashboard (they still need this PC), and adding videos to the
  YouTube playlists (YouTube Studio clicks).

## For Claude (maintenance)

- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests` (from `cartoons/`, touches nothing real).
- One episode in the foreground: `.venv\Scripts\python.exe -m toon make <n> [script.json]`. Reference sheets: `-m toon sheets`.
- After changing code in `toon/`, stop the studio and start it again. If drawing changes, bump `RENDER_VERSION` in `toon/stage.py`.
- Script format: `writer.FORMAT`; enforced by `stage.validate`, `people.validate_person`, `hscenes.validate_scene`.
