# Cartoon Studio — "TINY HISTORY"

A daily animated history short, made on this computer. Built 2026-11-17; switched to history on 2026-11-17 at Joey's request
(narrator voice-over, characters don't talk, look modelled on the "Historically" channel's cartoons).

## Now: WEIRD LITTLE STORIES, made-up weird stories (2026-12-14)

Joey: "i want to change our shorts channel" -> "random weird stories", "they don't need to be true", "nothing with
history"; name "Weird Little Stories" (his pick b), YouTube channel name left as it is for now (c).

- Switch: `[show]` in `config.toml`: `kind = "fiction"` (made-up stories) or `"history"` (the old show, all its files
  untouched); `name` = the small logo in every video, the hashtag (#weirdlittlestories) and the file names.
- Code: `toon/show.py` (which show, its name, which episodes belong to it). The writer keeps every animation rule and
  swaps only the history parts for fiction ones (`writer.FICTION_SWAPS` / `FICTION_BLOCKS`, checked by
  `tests/test_fiction.py`): invented people only, never a real person or a real event, never "true story", today's
  clothes and towns, a twist ending, no atlas maps. **No fact-check** (nothing to check), so each episode uses one AI
  call fewer.
- Files: `series/fiction/bible.md` (what the show is), `series.json` (6 story types: Things That Shouldn't Move, Time Went
  Wrong, The Strangest Town, Careful What You Wish For, Doors to Nowhere, Space Oddities), `ideas.json` (40 premises, each
  with a twist idea the writer may beat). When they run out the writer invents new ones (`invented-N`).
- Only the made-up episodes count for picking topics by views, for sequels to a hit, for the writer's audience data and
  for the Shorts Coach (it starts with fresh lessons; the history lessons stay in `feedback/coach.json` "history").
  True-history reserve scripts are never used for the new show.
- Posts: hashtags `#weirdlittlestories #weirdstories #storytime #animation #shorts` + the episode's own (never history or
  "true story" tags), description ends "A made-up weird story. Follow for a new one every day.", YouTube category Film &
  Animation (was Education). The weekly long video says "Weird Stories" too. RENDER_VERSION 26 (the logo).
- Episodes already finished or booked in Buffer are history ones and still go out first; the new show starts with the
  next episode the cloud writes.
- **YouTube channel renamed 2026-12-14** (Joey: "get rid of the tiny history theme" -> name + handle + picture + banner):
  now **Weird Little Stories**, handle **@weirdlittlestories3d** (@weirdlittlestories and @theweirdlittlestories were
  taken), new description. Same channel id `UCr6hkJuEaOzyY8R8GVtTf_A`, same subscribers and videos; YouTube keeps the old
  handle for 14 days. Name and handle can each change only twice in 14 days.
  New channel picture and banner in the blocky 3D look: `assets/brand/` (made by `toon3d/blocky.py` with
  `"story": "brand"`, name added by `toon3d/brand_text.py`).
- **No show name in the videos** (Joey 2026-12-14: "Hide it in the videos"): `[show] logo = false`, so `draw_logo`
  draws nothing (opening, ending, cover). RENDER_VERSION 27. The name stays on the channel, in hashtags and file names.
- **3D look, switched on** (Joey 2026-12-14: "a 3D animation style like Roblox" -> "Blender 3D, automatic" -> "Yes,
  switch to 3D"; then "the background needs to be better... smooth out the characters... more stuff in the background").
  `[video] style = "3d"` (`"2d"` = the old drawn look). The writer, timeline, voice, captions and review are unchanged:
  `toon/scene3d.py` samples the 2D timeline every frame (position, facing, walk, gesture, face, held thing, camera) and
  sends Blender a plan; `toon3d/blocky.py` (shot mode) builds the place + our own rounded blocky people (no Roblox
  assets or names) and draws the frames; Skia then draws the same 2D layers on top (hook, labels, captions, guess
  badges, emotes, effects, ending). Map/title/atlas shots stay 2D. The 3D camera is placed so the stage line shows what
  the 2D camera showed, so the framing rules still work. Places: town (shops, cars, benches, fountain or stall,
  walkers, skyline, hills, clouds), countryside/forest/mountains, beach, desert, moon; 14 room styles (room, office,
  lab, bakery, workshop, cabin, cell, palace, hall, church, spacecraft...). Unknown props become crates. 18 faces
  (`toon3d/faces.py`, every writer expression maps to one). Settings: `[video3d]` (samples 16 on the PC, 4 in the cloud).
  Speed: PC (Intel Arc) ~1-3 s a frame; GitHub (no graphics chip) 10-13 s a frame at 4 samples, so the cloud uses the
  **render farm**: `toon/farm.py` + `.github/workflows/farm.yml` split each preview/final into up to 16 equal pieces
  drawn at once on free GitHub computers (public repo), joined back into the shot files. The job file travels on the
  branch `farm-jobs`; the shift needs `actions: write`. Speed tests: `.github/workflows/bench3d.yml` (by hand only).
  Test story: `pilots/weird-3d-test.json` (`python -m toon pilot pilots/weird-3d-test.json <name>`; the cloud's
  "test_render" input makes it through the farm). Tests: `tests/test_3d.py`. Old 3D test clip: `toon3d/test_clip.py`.

### Brain rot, animals and free human voices (2026-12-16)

Joey, after the first 3D look: "too bulky", "the voice sounds way too AI", "find unique, funny, weird ideas... brain
rot ideas... things people are gonna click on". He chose the FREE path ("Try newer free voices", "Keep our own 3D,
sharper", "Keep 35-45 seconds"); he asked about Higgsfield, but his account is free with 0 credits and real AI video
there would cost several hundred dollars a month at 2 Shorts a day (see the chat of 2026-12-16).

- **Ideas:** `series/fiction/bible.md` is now BRAIN ROT: one absurd, clickable premise (animals with jobs,
  everybody-except-me, things alive, world glitches, way too far), fast escalation, a punchline twist; trend-style
  first-person narrator ("In this town, everybody... Except me."), "Huss. Huss. Huss." pants at most once. 32 new
  ideas in `series/fiction/ideas.json` (the old campfire ones are kept in `ideas-campfire.json`), 4 new series.
- **Animals:** a cast entry may have `"animal"`: cat, dog, goose, duck, frog, shrimp, pigeon, hamster, raccoon, chicken,
  cow, shark (`people.ANIMALS` = `blocky.SPECIES`). They stand and act like people, wear hats and outfits ("tunic" =
  nothing), use the same faces. 3D only. People are slimmer (`blocky.TW, TD`). RENDER_VERSION 28.
- **Voices:** `[voice] model` picks the program, each in its own Python, all driven like Chatterbox
  (`voice.cb_batch` -> a worker writing 24 kHz wavs): `chatterbox` (`.venv-tts`, copies `[voice] reference`), `turbo`
  (Chatterbox Turbo, same Python, copies the reference, acts [gasp]/[laugh]/[sigh]), `pocket` (Kyutai Pocket TTS,
  `.venv-pocket`, `[voice] pocket_voice`), `qwen` (Qwen3-TTS, `.venv-qwen`, `[voice] qwen_speaker` or a new voice from
  `[voice] qwen_design`). Only voices free for commercial use: Kyutai's voice donations + Voice-Zero (CC0), VCTK
  (CC-BY); never the EARS or Expresso voices (non-commercial). "Huss" pants are left out of the take check
  (`voice.PANTS`). Samples Joey listened to: `output/Pilots/voice-free-test/` (made by `pilots/voice_free_*.py`).
  **Joey picked voice 1** ("do voice 1"): `model = "qwen"`, `qwen_clone = "series/voices/qwen-narrator.wav"` (11 s of
  the designed voice + its words in the .txt; Qwen's Base model reads every line in exactly that voice), speed 1.35
  (as he heard it; since 2026-12-17 a 1.3x sped-up copy of the sample + speed 1.13, see "Smoother, closer, funnier"). If it cannot record, the episode stops (no Kokoro fallback; `[voice] kokoro_fallback = true`
  allows it). The cloud installs it as `.venv-qwen` (`requirements-qwen.txt`); its 4 GB model downloads each run.
  `pocket` would still need its Python added to `studio.yml`.
- **Test video:** `python -m toon pilot pilots/brainrot-shrimp-mayor.json <name>` (Kevin the shrimp becomes mayor).

### Smoother, closer, funnier (2026-12-17 to 12-19)

Joey on the first shrimp video: "less robotic... smoother... it kind of looks like stop motion... The voice needs to
talk smoother. Stories need to be better. Make it more funny, more interactive, more engaging", then "use all the
usage... just keep fixing things". What was found and changed:

- **Stop-motion look, real cause:** the 2D rig switches gestures in one frame (an arm jumped 65 degrees between two
  frames) and holds joints frozen in between. `scene3d.follow` now makes body turn, bob, bend, lean, legs, arms and
  head follow their pose like springs (`SPRINGS`: Hz + damping, arms overshoot a little); `scene3d.life` adds idle
  breathing, weight shift, sway and head motion per person; `scene3d.anticipate` gives big arm swings a small wind-up
  the other way first; `scene3d.wobble` adds two follow-through angles (plan values 19-20) that `blocky` applies to
  loose parts on pivots at their roots (`blocky.WOBBLY`: shrimp antennae, dog ears and tail, cow tail). Every frame of a
  shot is posed before the farm piece is cut, so farm pieces join without a jump. Positions, faces, items never lag.
- **People tiny on a phone, real cause:** the camera and the cut-off check measured the 2D drawings (wider, longer
  arms), so almost every close-up was pulled back to a wide shot (zoom 0.7-0.9). 3D shots are now framed by
  `scene3d.frame3d` with the real 3D bodies (`BODY3D` sizes and `HEAD3D` head heights measured in Blender) through the
  real 3D camera: a face shot shows head and shoulders (face in the upper third, antennae may leave the top), one
  person fills ~60% of the height, anyone else is fully in, fully out or a sliver at the edge; it tries closer framings
  first and keeps the closest one where nobody is sliced (`_plan_key`, checked over the key's whole time and the slow
  push-in). `framecheck` uses the same rules for 3D (`scene3d.cuts3d`) and ignores the moments the camera is moving.
  Close-ups went from ~0.8 to 2-4.6. RENDER_VERSION 30.
- **Choppy voice, real cause:** the speed-up filter (rubberband/atempo) held back its last ~0.1 s, so every line lost
  the end of its last word (lines ended mid-sound). `voice.tempo` now pads silence first. Voice cache key "cb2" so old
  takes are re-recorded. Also: voice 1 now copies a sample already sped up 1.3x (`series/voices/qwen-narrator-fast.wav`,
  rubberband), so it talks fast by itself and needs only `speed = 1.13` (was 1.35, which smeared it).
- **Funnier, interactive stories:** `series/fiction/bible.md` has "Funnier", "Interactive" and "Engaging" rules (exact
  silly details, rule of three, deadpan, callback, the picture disagrees with the narrator, a viewer question + pause,
  a comment question at the end, a loop ending, something new every 3-4 s). The writer copies the format and pace of
  `series/fiction/example.json` (the improved shrimp script) and `writer.fiction_problems` sends a script back when it
  asks the viewer nothing, does not end on a comment question, or copies 3-word phrases from the example.
- **Later the same round (12-19):** voice 1 reads two neighbouring lines of a shot in one breath (`voice.plan`: tone
  speeds do not split groups for the copying voices), so lines flow instead of each restarting its melody; the take
  check understands "4,000" = "four thousand" and counts "Huss." pants as time (no more pointless retakes); a 3D run
  swings legs and arms harder with no hunch (`scene3d._gait_k`, RENDER_VERSION 31); caption phrases said in under 0.3 s
  join a neighbour (the review used to slow the whole voice for one flashing word); the AI review judges 3D episodes as
  3D (it compared them with the old 2D style sheet); in 3D framing someone else may be up to half out at the edge; the
  writer gets `writer.framing3d_problems` (open close, at most two "all" lines, people close together in them) and a
  "Camera (3D)" part in the bible. Tried and dropped: Blender motion blur (with 4-16 samples it gave double images).
- **Then (12-19, RENDER_VERSION 32-34):** `sign` and `podium` props with real raised words in 3D (`"text": "Vote
  Kevin!"`, `scene3d.sign_words`, `blocky.words3d` with the Lilita One font) so the situation reads at a glance; a
  full-picture `confetti` effect for wins (fireworks sit up in the sky, out of a close-up); the first frame already
  shows action (the first line's moves start up to 0.45 s before the video, `stage.cam_keys_at` makes camera keys at
  one moment count as one, so the opening no longer glides in from a wide shot). Checked: the finished shrimp test has
  no repeated frames (every one of its 1176 frames moves).
- **Then (12-19, RENDER_VERSION 35-36):** 3D squash and stretch (the 2D `squash` reaches the 3D body as plan value 21:
  squashed on a landing, stretched on a jump or a big reaction; `scene3d.squash3d`); the review's cut-off check measures
  3D bodies (`framecheck.cuts_at`), so it no longer "fixes" slices that are not there; 5 short words (25 letters) count
  as one caption; desks standing in front of people have no monitors; the writer must open with a move (a react "do" at
  0.0-0.2) and must act every narrated eating, biting, writing, handshake, jump, fall, dance, point and wave
  (`writer.VERB_ACTIONS`, gestures count); the voice check joins words the recogniser splits ("9 o 'clock"), so right
  takes are not recorded again.
- **Then (12-19, RENDER_VERSION 37):** comic sound words: a react `"pow": "HONK!"` bursts out of the character in a
  yellow spiky balloon with a pop (`stage.pow_word`, `render.draw_emote`), so a honk, bite or slam reads in one frame;
  the writer check treats a camera on two people with a third standing between them as a wide shot.
- **Motion blur (12-19, RENDER_VERSION 38):** Blender's motion blur (shutter half a frame) is on in every 3D shot.
  Blender asks the frame handler for in-between moments (frame + subframe); `toon3d/blocky.between` blends the two
  frames, the plan marks camera cuts (`scene3d.cut_between`) so a cut is never smeared, and stills get no blur
  (`scene3d.motion_blur`). Costs almost no render time. `[video3d] motion_blur = false` turns it off.
  Same day: the camera tilt used to jump from 7 to 4 degrees at zoom 1.6, so every zoom glide jerked in one frame;
  it now eases between zoom 1.3 and 1.9. The static-shot repair cuts to whoever acts in the line and back to the
  shot's own framing, never touching the opening line (it used to open the goose test on the boss behind a desk).
- **Later 12-19 (RENDER_VERSION 39-41):** a blink keeps the mood (`blink_<face>`: a sad or angry person no longer
  flashes a neutral smile when blinking; FACES_VERSION 2). Chairs: a `"chair"` (or `"throne"`) prop with an `"id"` and
  `"ride": "<id>"` in someone's place seats them for the shot (3D: hips on the seat, legs forward, facing the camera;
  `scene3d.SEATS`, `SEAT_Y`). The throne is a real chair now, and beds are drawn again (a comment had swallowed them).
  Offices get a filing cabinet, water cooler, binder shelf and a whiteboard with writing (`blocky.office_bits`); wall
  clocks show their hands (they were buried inside the face). Music stays ducked through pauses under 0.7 s
  (`audio.speech_mask`): it used to swell in every gap between lines and pump. Writer: at most 3 sound words per story,
  none more than twice. Sound words are kept whole inside the picture (RENDER_VERSION 42; an off-screen
  character's HONK! bursts in from the frame edge). Writer: the last line needs two moves at different moments (the
  goose ending held one pose), and in 3D a chair, throne or "sat down" in the words needs someone sitting
  (`writer.seat_problems`, called from `framing3d_problems`).
- **Held things (12-19, RENDER_VERSION 43-44):** new holdables `phone` and `badge` (people.PROPS, 2D + 3D); the 3D letter
  is a page with a blue header and writing (white on a white goose was invisible); badges, phones, letters, maps,
  scrolls and books held out stay upright toward the camera (`blocky.UPRIGHT`: the frame handler counter-turns them
  against the arm), so "Gordon showed his badge" reads in one frame.
- **Eating shows (12-19, RENDER_VERSION 45):** gesture `eat` (2D: hands at the chin; 3D: both arms up). While it runs, the
  held thing moves to the mouth (`blocky.mouth_item`, in front of a beak too) and shrinks over four chomps
  (`scene3d.eat_amount` -> plan v[22]); then `"hold": "none"` and it is gone. A page held out at the side never read
  as eaten. Sound words are drawn after the other emotes, and a small emote right beside one is skipped ("C!OMP").
- **Too-long stories get cut (12-19):** the writer used to accept a script that was still over the length limit after
  its two tries (a test story: 133 words, about 55 s; the validator's hard stop is 190 words for old remakes). Now
  one more call only cuts it to 95-115 words (`writer.too_long`), kept when it is clean and shorter; length problems
  are listed first in the correction feedback.
- **Leavers walk out of a still camera (12-19):** someone entering or exiting the set is meant to cross the frame edge.
  The 3D framer used to zoom out to 0.72 to keep a leaver whole and then chase them (the handshake before "...and the
  door" was too small to see, and the people left behind got sliced). Now the camera aims as if they still stood
  where they started (`scene3d.stay_x`/`_held_still`) and they don't count as cut off (`_plan_key`, `cuts3d`). The
  goose test now shows the handshake up close, then the narrator walks out.
- **Word target recalibrated (12-19):** voice 1 got faster with the 12-17/12-19 speed-ups: about 3.15 words a second
  overall (117 words = 37.3 s, 110 words = 34.7 s), so the old 95-115 words made 30-36 s Shorts. A short is now
  115-135 words (soft 108-142, `writer.WORDS_FOR`, `WORDS_PER_SEC`) = about 36-43 s. The writer also trims extra sound
  words itself (`trim_sound_words`), and its verb check wants `eat` for eating and an `exit` for walking out.
- **PC sleep mid-shot (12-21):** the PC slept 42 hours during a pilot; the clock ran on, Blender "timed out after
  -136840 seconds" and the video failed. A time-out that lands far past its limit means the computer was asleep, so
  `scene3d.run_blender` draws that shot once more (`slept_through`). A real hang still fails at the limit.
- **Checks:** `tests/test_3d.py` (SmoothMotion, Framing3D, Framing3DWriter, FictionChecks, Voices), `tests/test_storytelling.py`. Scratch tools used: a per-line zoom
  printer and a still renderer (one frame per line through `scene3d.render_part(..., part=(k, k + 1))`).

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

### Storytelling brief, round 2 (2026-11-29, Joey's 12-point brief from Historically / Simple History findings)

Preview (never posted): **`output/Pilots/vasa-1628-preview/`** — the Vasa warship (1628), series "Plans That Went Wrong".
Its script is `pilots/vasa-1628-script.json`. `RENDER_VERSION` 13.

- **Opening:** no logo or episode badge at the start any more (only the hook words over the action); labels are smaller.
  The writer must show action in the first second; the timeline check `slow_open` repairs a still opening (`act_now`:
  the first reaction starts with line 1), and the finished MP4 is measured for movement in its first second.
- **Story:** the script has `story` (want, problem, attempt, turn, second_complication, result) and `payoff`.
  `writer.craft_problems` checks it, plus: no title/date cards anywhere, every narration line physically performed
  (camera moves and `slide_to` don't count), a close-up or object shot, never 4 shots of the same size in a row,
  three `title_options` with `yt_title` one of them (+ `title_reason`), a `series`, and no video/social/creator sources.
  These go back to the writer once; anything still open is listed in the quality report (they never stop an episode).
- **Series:** `series/series.json` (Inventions That Almost Failed, History's Strangest Solutions, One Decision That
  Changed History, Plans That Went Wrong, Lost and Found, standalone). `backlog.json` suggests one per topic; the series
  name goes into the YouTube description.
- **Captions:** 2-4 words (a lonely last word is rebalanced, never makes 5), white text with only 1-2 `key` words (or
  numbers) in yellow, and each line's caption moves up (`review.place_captions`) when it would cover any face, a hand at
  work or a moving prop. The old face check only looked at the speaker, who is always the faceless narrator.
- **Review of the finished video:** the reviewer now answers 7 questions (first frame action, reason to stay, picture
  matches narration, actions visible, captions, every scene moves the story, payoff) with the narration and timings in
  front of it. Measured checks: `slow_open`, `no_action`, `too_small`, `long_shot`, `same_framing`, `no_closeup`,
  `caption_long`, `caption_on_face`. Camera-fixable ones are repaired; story-level ones trigger ONE re-staging call
  (`writer.revise_staging`): shots and acting are redone with narration, facts and sources locked (a revision that
  changes a narration word is thrown away). `phone-check.jpg` is now cut from the finished MP4.
- **Experiment:** `toon/experiment.py`. The first five normal episodes made with this code (the cloud uses it only after a push) are recorded in
  `feedback/experiment.json` / `experiment.md` with which improvements each used; Buffer views/likes/comments are kept
  at 24 h, 48 h and 7 days after posting for them and for the baseline (Ep 5-10). Buffer can't give stayed-to-watch,
  average % viewed or subscribers: paste those from YouTube Studio into `feedback/youtube-studio.csv`
  (`episode,age_hours,stayed_to_watch_pct,avg_pct_viewed,subs_gained`). `python -m toon experiment` rewrites the table.
- **Ships:** a ship or boat prop with an `id` that goes below the water (`air` < 0) is cut at the waterline with foam:
  heel it with `rot`, sink it with `air`.

### Space scenes (2026-11-29, Joey: "Yes, add it")

**Ep 12 remade (2026-11-29, Joey: "Yes, remake it").** The cloud made Ep 12 (Moon landing) at 12:03, before the space
drawings were pushed, so it had the old look. It was replaced by the re-staged space test
(`output/Pilots/pace-test-space`, same event, fact-checked): new folder `Ep 012 - Alarms Before the Moon Landing`, the
GitHub release `ep-012` renamed and its files swapped, the Buffer post deleted and booked again for the same slot
(Dec 1, 11:00). The old version is in `archive/replaced/`. Cloud releases now also keep `script.json`, so an episode can
be re-staged and remade later.

The Apollo 11 pace test (`output/Pilots/pace-test/`) put the astronauts in a wooden ship's `cabin`, because there was no
spacecraft. Added (`RENDER_VERSION` 15): indoor style `spacecraft` (riveted metal walls, two angled windows showing
`"outside": "moon"|"earth"|"space"`, switch panels, `metal` floor by default), prop `control_panel` (switches, gauges, a
computer display; `"alarm": true` flashes the master alarm and shows `"code"`, default 1202; `"screen": true` adds a
monitor for Mission Control), effect `alarm` (red light pulsing for 3 s + a new `alarm` beeping sound), props `crater`
and `boulder`, and the `moon` ground now has rimmed craters and pebbles. The writer's format tells it when to use them
and never to put astronauts in a `cabin`. Checks: `tests/test_space.py`. Re-staged test: `output/Pilots/pace-test-space/`.

### 3 posts a day: tried, Buffer allows only 2 (2026-11-29)

**Back to 2 a day the same evening.** Buffer refused a 3rd YouTube post on one day: `LimitReachedError`, "You have
already scheduled the maximum number of posts YouTube allows in a day (2)". So `hours = [11, 17]`,
`[publish] max_per_day = 2` (the publisher never books a 3rd post on a day, `publish.full_days`), and if Buffer still
says a day is full, the episode is NOT marked failed: it stays waiting and the note is `day full`
(`tests/test_publish.py` BuffersDailyLimit). `max_calls_per_day = 45` was kept. What was tried:
`[publish] hours = [11, 14, 17]`, `[schedule] episodes_per_day = 3`, `stock_target = 9`, `max_per_day_when_low = 4`,
`[cloud] booked_ahead = 9` (3 days x 3), `[writer] max_calls_per_day = 45` (one episode uses about 5-8 calls).
The cloud still runs two shifts a day with at most 2 new episodes each (4 a day possible).
**GitHub minutes:** the repository was made **public** on 2026-11-29 (Joey asked) so GitHub's minutes are free and unlimited
(a private one gets 2,000 a month, too few for ~90 episodes). Before that, every file, old version, run log and saved log
was checked: no keys or passwords. Keys stay in GitHub's encrypted secrets and never go in a file; only the timer and
Joey can start a shift (no pull-request triggers: keep it that way). To go back to 2 a day: `hours = [11, 17]`, `episodes_per_day = 2`, `stock_target = 6`,
`max_per_day_when_low = 3`, `booked_ahead = 6`.

### Pace upgrade (2026-11-29, Joey: "read this video … then do it")

From Higgsfield's video "How To Make VIRAL Animated Shorts Using Claude Code" (youtube.com/watch?v=GrFez9F0TF4). Its
main claims: Shorts of 61 s or more beat 30 s ones, a re-hook about every 10 s, varied emotional delivery, light comic
moments, the camera never stops moving, judge a channel by 10 videos, post everywhere.

- **Length:** the writer aims for **61-72 s** (11-16 lines, 145-170 words; Ep 1-10 were 47-59 s). `[video] max_seconds`
  is 90 (was 60; 75 briefly: the review can slow the voice, and a 77 s test was refused). Buffer posts Shorts up to 3 minutes (support.buffer.com, "Using YouTube Shorts with Buffer").
- **Re-hooks:** the script lists `rehooks` (line numbers with a twist, surprising number or new question). `writer.pace_problems`
  sends it back once if it is under 140 / over 185 words or goes more than 35 words (~15 s) without a re-hook.
- **Delivery and fun:** vary `speed`/`gap` per line; one light comic cartoon reaction when the event allows it (`comic_beat`,
  never about victims or deaths).
- **Experiment:** three new columns in `feedback/experiment.md`: 61 s or longer, re-hooks, comic moment.
- Already done before: the camera always drifts (`stage.DRIFT`), the experiment judges by several videos.
- Not done: posting to TikTok / Instagram / Facebook (Buffer free plan is full; TikTok needs Joey's sign-up),
  Higgsfield (paid; everything here is drawn by code), vidIQ (paid).
- The pilot and Vasa examples got `rehooks` only; their narration (and approved videos) are unchanged and shorter than
  the new target, which the prompt says.

### Animation and narrator upgrade (2026-11-29, Joey's brief: "animated stories" + "a person telling a story")

Preview: **`output/Pilots/stone-1950/`** (the 1950 Stone of Destiny theft; never posted) with
`voice-comparison.mp4` (same passage, old voice then new) and `voice-before.wav` / `voice-after.wav`.
Remake it with `.venv\Scripts\python.exe pilots\make_preview.py all` (no AI calls; script `pilots/stone-1950-script.json`),
and the comparison with `pilots\voice_comparison.py`.

**Narrator** (`toon/voice.py`, `[voice]` in config.toml; `engine = "legacy"` brings the old one back):
- Voice: a 50/50 blend of am_michael (the channel's voice) and am_puck. Measured against 11 other Kokoro voices and
  blends on one passage: same pitch as Michael, clear (no recognition errors), more pitch movement (4.3 vs 3.9
  semitones), steadiest from line to line. Kokoro stays: it is the best free voice that runs on this PC and in the cloud.
- Lines of one thought in one shot are **recorded together** and cut apart in the pauses, so sentences flow.
- Each line may have `tone` (hook, curious, tense, reveal, quick, warm, wry, excited, calm: pace and pauses),
  `stress` (words that get a natural pitch accent), `pause_before`, `flow` (true = join the next line).
- Years read the way people say them ("1950" = nineteen fifty; before, Kokoro said "nineteen hundred fifty"), and
  `series/pronounce.json` + a script's `pronounce` fix names (Scone, Arbroath, Pompeii, Gutenberg...).
- Sound: proper resampling (the old linear stretch left noise above 12 kHz, now 55 dB lower), rumble filter, light presence
  lift, gentle compression, one level per line, no clicks; the mix is set to -14.5 LUFS with a look-ahead limiter.

**Animation** (`rigs.py`, `people.py`, `stage.py`, new `things.py`), `RENDER_VERSION` 14:
- Bodies: knees (two-part legs), hips that drop (`crouch`), a waist that bends, feet set apart for effort.
- Walking with **planted feet** (the step cycle follows the distance moved, so feet never slide), arm swing, weight
  dropping onto each step; footstep sounds land on the drawn footfalls. Gaits: `walk_to`, `run_to`, `sneak_to`,
  `back_to`, `drag_to` (walking backwards pulling a thing); walking while holding something becomes a heavy carry.
- Physical actions with anticipation, effort and follow-through: `lift`, `pull` (in tugs), `put_down` (`air` = onto
  something), `drop`, `reach`, `startle`, `stumble`, `relief`, `peek`, `brace`, `lean_close`, `wipe_brow`. Faces
  `strain`, `relieved`, `nervous` (eyes dart), `awe`; gestures `sneak`, `wring`, `wipe_brow`.
- **Things** (`"things": [{"id", "kind", "x", "air"}]` per shot): stone, crate, sack, chest_box, bucket, log, suitcase.
  The object follows the body and the hands are placed on its handles; let go, it falls with gravity, bounces,
  settles, and a breakable one splits (`{"type": "thing", "id": ..., "do": "fall", "break": true, "react": [...]}`).
- Camera: `"frame": "face" | "hands" | "thing"` for close-ups (zoom up to 3.4); `"@id"` of a thing works like a prop.
- New props: `car` (people ride in it with `"ride": "car", "seat"`; wheels turn with distance, the body squats as it
  pulls away), `coronation_chair`, `altar`; indoor style `abbey` (night, moonlit windows); indoor props can be
  `"depth": "near"`; hat `bobby`. New sounds: step, scrape, stone_crack, car_start, car_door, strain.
- Checks: `tests/test_acting_voice.py` (feet stay planted, hands reach what they hold, the stone breaks, years, grouping).

**Chatterbox narrator (2026-11-29, Joey's choice):** Joey heard the same passage read 3 ways (`output/Pilots/voice-test/`:
Kokoro now, Chatterbox's own voice, Chatterbox copying the channel voice) and picked **Chatterbox copying the channel
voice**. `[voice] engine = "chatterbox"`: the storyteller plan (groups, tones, pauses) stays, but each group is read by
Chatterbox (Resemble AI, MIT, free, CPU) copying `series/narrator-voice.wav` (12 s of the Kokoro storyteller), with the
tone setting its expressiveness (`voice.CB_TONES`). It runs in its own Python, `.venv-tts` (`requirements-tts.txt`; it
needs an older numpy than the studio), through `toon/cb_worker.py`; about 3-4 min per episode on this PC. Name spellings
for it: `series/say.json` (plain respellings; `pronounce.json` IPA is Kokoro-only). If Chatterbox fails the whole episode
is read by Kokoro instead (error in `data/chatterbox-error.txt`). The cloud workflow installs and caches `.venv-tts`.
Test: `tests/test_chatterbox.py`. Back to Kokoro: `engine = "storyteller"`.

Done later the same day (Joey: "animations look better, voice less AI, read the words better"): the writer's prompt now
teaches `tone`, `stress`, `flow`, `pause_before`, `pronounce`, `things`, the new gaits/body acting and `frame` close-ups,
with stricter DELIVERY rules (a tone on every line, never 3 the same in a row), and it gets the Stone of Destiny shots as a
second example (`writer.voice_acting_example`), because the approved Wright pilot has no tones. Before this, every automatic
episode was read as "hook" then all "warm". Also fixed: a year followed by a comma ("morning, 1950, and") was not turned
into words. The cloud gets this only after a `git push`.

### Motion and sound upgrade (2026-11-29, Joey's brief: research + improve acting, timing, follow-through, sound)

Preview (never posted): **`output/Pilots/motion-preview/`** (the Stone of Destiny script, Chatterbox voice).
`RENDER_VERSION` 16. Tests: `tests/test_motion_sound.py`.

- **Writer matches verbs to actions** (`writer.py`): a "MATCH THE VERB" table in the prompt (heave → `lift`, drag/haul →
  `drag_to`, set down → `put_down`, slips → `drop`, sneak → `sneak_to`, trips → `stumble`, braces → `brace`, peeks →
  `peek`...) with exact beat formats. Two new checks send a script back: `verb_problems` (the narrator says a physical
  verb and nobody does it in that shot; a moving prop also counts) and `delivery_problems` (lines without a `tone`, or
  three lines in a row with the same one).
- **Weight per thing** (`things.WEIGHT`, stone 1.0 ... bucket 0.25): lift / pull / put_down take `0.55 + 0.45 × weight`
  of their normal time; the squat, bend and stance scale with it; strain face and effort shake only for heavy things;
  walking with a light thing is a normal walk, a heavy one the slow carry; the wood creak only plays for heavy lifts.
- **Weight shifts while standing** (`stage._weight_shift`): every 3.6-5.4 s (per character) the hips slide 5 px over the
  resting leg and the shoulders tilt back the other way; the feet stay planted (`pose["feet_dx"]`). Off while walking,
  holding, carrying, seated, or mid-action.
- **Follow-through** (`stage._drag_at`, drawn in `people.py`): a damped spring (2.4 Hz, damping 0.32, max 10°) driven by
  the body's acceleration, run from the start of each shot at 60 Hz, so every render process gets the same frames.
  Hats tip back about the brim and bounce (looser for top hats, nightcaps, bakers' hats), long hair / curls / braids /
  hoods swing the other way, and coat, robe and dress hems trail. Driven by whole-body moves (steps, startles, squats),
  not by nods, talking or the effort shake. Measured on the preview: ~0-1° standing, 2-5° on walks and tugs, up to ~9° on
  a fast entrance.
- **Recorded sound effects** (Kenney "Impact Sounds", CC0, `assets/sfx/kenney/`, sources in `assets/sfx/SOURCES.md`):
  footsteps match the floor (`stage.surface`: stone/tile/cobbles → concrete, wood/deck → wood, grass, snow, carpet;
  dirt/mud/sand → a short dry grass take; the Moon keeps the soft synth step), 5 takes rotate so steps never repeat;
  things landing use their own material (`audio.THING_HIT`: stone → stone knock + low thud, crate/chest/log → heavy wood,
  sack → soft, bucket → tin), put-downs use a lighter take; the stone crack has real stone knocks under it. Without the
  files the old synthesized sounds are used. Effects still dip under the narrator (`fx_duck`), so words stay clear.
  Audition: all 26 groups measured (length, peak, loudness, brightness, onset: every take starts within 25 ms, so they
  land on the drawn contact frame).

Research used: Kenney Impact Sounds (https://kenney.nl/assets/impact-sounds, CC0 1.0, 130 files);
follow-through and overlapping action (https://en.wikipedia.org/wiki/Follow_through_and_overlapping_action,
https://education.siggraph.hosting.acm.org/static/HyperGraph/animation/character_animation/principles/follow_through.htm,
https://www.animationmentor.com/?p=87279).

- **Camera keeps leaning people in frame** (`stage._cam_target`): a person's frame width now includes their head, so someone leaning far back to tug is not cut off; a fixed zoom is loosened when a person and the thing they work on do not both fit (found in the preview at 0:22).

- **Quieter effects + more facts** (Joey, same evening): all sound effects 3 dB down (`audio.FX_LEVEL` 0.39, was 0.55). The writer's FACTS rule: most lines carry one concrete true detail (number, name, date, object, comparison), at least three "most people don't know" facts, end on the most surprising one, 10+ sourced items in `facts`; `writer.fact_problems` sends thin scripts back. The Stone of Destiny preview script gained 4 checked facts (152 kilos; draped in a Saltire; nobody prosecuted; home to Scotland in 1996 but lent for coronations, Charles III 2023). Flag prop: `"saltire": true` draws Scotland's flag.

Still not done: hands and held objects are kept in frame only by the writer's instructions and the existing review
(no automatic "hands visible" check yet); follow-through is only on hats, hair and hems (no capes, sashes, feathers or
props in the hand); weight shifts are for standing people only (walks already drop weight onto each step); no sound for
cloth or for hands gripping; Kenney's site gives the zip only to a browser session, so a re-download must go through the
page's own button.

## Map format: the map is the stage (2026-11-30, Joey's brief from a GeoGlobeTales Short)

Test Short (never posted): **`output/Pilots/louisiana-1803/`** — the Louisiana Purchase. Script
`pilots/louisiana-1803-script.json`, made with `.venv\Scripts\python.exe pilots\make_louisiana.py all` (no AI calls;
`takes` records the two hook/reveal takes into `voice-takes/`). Tests: `tests/test_atlas.py`.

- **Real map** (`toon/atlas.py`): scene `{"type": "atlas", "map": ..., "view": ..., "show": ...}`. Coastlines, lakes and
  rivers from Natural Earth 1:50m (public domain, `assets/geo/`, downloaded 2026-11-30 with Joey's OK). Textured atlas
  look: warm land with a shaded coast, muted blue water with old-atlas water lines, paper grain, thin coastline.
  The active area gets a strong colour and a clean outline; everything else stays plain.
- **Map files** (`series/maps/<name>.json`): places, historical areas (drawn in lon/lat; can follow a river and are cut
  to the real coast or a country), routes, colours. A new episode with a new map only needs a new file.
- **Map beats**: `view` (the map flies to a place and zoom), `pin` (drops and bounces), `label` (place / region / water /
  river names), `route` (a ship or a river flatboat bobs along it, drawing a dashed trail), `region` (`fill` wipes out from
  a place, `flash` traces the outline, `dashed` = a modern border to compare). Inside a narrator line `"map": [...]`
  events take `"word"`: they land on that word of the real recording. Reactions (`react`) can use `"word"` too.
- **Overlays**: `callout` (a big price or year, on a word, held to the end of the line; `callout_sub` adds a second
  line on a later word) and `document` (a treaty close-up that opens and is signed by a quill).
- **Camera**: `"cam": {"on": "map"}` holds the whole map still (zoom 0.72, so the cast stands on the map at about 1/5 of
  the screen); normal cams still give close-ups and reaction shots in front of the map. `"screen": [x, y]` in a view puts
  the centre place at that screen point (used to land Livingston's pointer exactly on New Orleans).
- **Cast**: new hand prop `pointer` (a map pointer along the arm). Sounds: `paper` (unfolding), `map_hit` (soft hit +
  shimmer when an area fills); ship routes add waves and creaks, the treaty adds quill scratches.
- **Checks**: `atlas.label_problems` (map labels must stay out of the right-side buttons and the caption area); the
  writer's FORMAT now describes the atlas scene, so the automatic writer can use it (only for places with a map file).
- **Only when needed** (Joey, 2026-11-30: "not every post, only when it's needed"): the writer uses an atlas scene only
  when the map IS the story (land or borders changing hands, a route to follow, a before/after of a country's shape) and
  a map file exists. Normal episodes stay as they are.
- Pushed to the cloud repo on 2026-11-30 (map format only).

### Explainer upgrade (2026-11-30, Joey's brief; visual reference: the Shorts channel Timeless Momentz)

Sample (never posted): **`output/Pilots/gutenberg-explainer/`** — "Why Gutenberg Cast Every Letter Backwards" (Ep 7's
topic, remade). Script `pilots/gutenberg-explainer-script.json`; remake with
`.venv\Scripts\python.exe pilots\make_preview.py all pilots\gutenberg-explainer-script.json gutenberg-explainer` (no AI calls).
`RENDER_VERSION` 18. Tests: `tests/test_explainer.py`. Everything is our own drawing, script and voice; the reference
channel was only looked at for shot style (big working machines, egg-head characters, short white captions).

- **Machines that work** (`toon/machines.py`): props with numeric controls a prop beat tweens like x/air/rot:
  `printing_press` (`pull` turns the bar, the screw scrolls, the platen comes down; `bed` slides the carriage out to the
  left / under the platen; `ink`; `printed`; `paper`), `scribe_desk` (`written` fills the page), `lever` (`pull`),
  `type_line` (close-up of set type, letters cast backwards; `ink`). `"by": "<person>"` on the beat puts that person's
  hands on the handle (they reach in 0.3 s before, step to a working distance, lean into the effort, let go after);
  on a scribe_desk the pen hand follows the line being written. A `press` sound groans while the screw turns and bites
  when the pull ends; `paper` rustles.
- **Sets with depth**: indoor styles `print_shop` (half-timbered walls, leaded windows with light shafts, drying lines of
  printed sheets, paper shelf) and `scriptorium` (stone blocks, arched windows, book niche); new `type_case`. Every
  floor-standing prop now casts a soft contact shadow (`hscenes.SHADOW_W`). A prop with `"front": true` is drawn over
  the people (someone standing behind a desk or counter). Gestures `write` and `dab`; item `page` (a printed page).
- **Side-by-side comparison**: beat `versus` (`render.draw_versus`): two panels slide in with an icon (quill, press,
  person, clock) and a pile (book, page, coin) that counts up to each number, with a VS badge.
- **Story** (`writer.FORMAT`): open on the strangest thing you can SEE; one question; show the problem; reveal the
  answer through an animated demonstration, step by step; reveal line tone `reveal` + stress + a held pause; wide /
  close-up / reaction / cutaway shots; the explaining object gets most of the frame; cut on each new action.
- **Long vs short test** (Joey, same day: "I want them long but maybe a few can be short till we can see what one does
  better"): episodes stay LONG (61-72 s, 145-170 words). Every 4th episode number (`[writer] short_every = 4`; 0 = all
  long) is written SHORT (30-45 s, 75-115 words); the script gets `"length": "long"|"short"` and `writer.pace_problems`
  checks the matching range. `toon/lengthtest.py` records each packaged episode in `feedback/length-test.json` and keeps
  `feedback/length-test.md` (average views, and % viewed / seconds watched once YouTube Analytics is connected) for
  each group, counting only episodes at least 2 days old. Decide after about 4 short and 8 long.
- **Voice**: sections of at most 2 lines (`voice.GROUP_MAX_LINES`). Before anything is drawn, every line is heard back by
  speech recognition (`voice.take_score`); a section under 0.9 gets up to 2 retakes (numbers are compared as words, so "180" heard = "a hundred and eighty" written) with a different Chatterbox seed and
  the best is kept. Names heard differently are listed (`voice.name_check`). Report: `audio/takes.json` and the
  quality report's "Voice takes" section. Redo single lines by hand: `python -m toon redo-line <ep number or work
  folder> <line> [...]` (a new take seed for just those lines; the next make re-records only them). Chatterbox now
  gives the reveal line's stressed word a gentle pitch accent.
- **Sound and captions**: music 3 dB quieter (`audio.mix`, 0.3, was 0.42). Captions are bold white with a dark outline
  only (`render.CAPTION_KEY_COLOR = False`; key words were yellow 11-29 to 11-30), still 2-4 word phrases timed to the
  voice and kept inside `stage.SAFE` (clear of the Shorts buttons and title).
- The cloud makes episodes from the GitHub copy: these changes reach it only after a `git push`.

### Pilot brief: one question, one promise, two openings (2026-11-30, Joey: "use this to make ours better")

Pilot (never posted): **`output/Pilots/pisa-tower/`**: "Why the Leaning Tower of Pisa Never Fell". Script
`pilots/pisa-tower-script.json`; remake with `.venv\Scripts\python.exe pilots\make_pilot.py all pilots\pisa-tower-script.json pisa-tower`
(steps `takes | voices | final | closeup | all`; no AI calls). Works for any pilot script. Tests: `tests/test_pilotkit.py`.

- **New prop `pisa_tower`** (`hscenes._pisa_tower`, controls in `machines.CONTROLS`): `floors` (how much is built), `lean`
  (real tilt / 10, drawn 1.6x steeper so it reads), `bend` (the curved upper floors), `weights`, `dug`; flags `soil`
  (cut-away of the ground and foundation), `scaffold`, `cables`. The writer's FORMAT describes it.
- **Pilot kit** (`toon/pilotkit.py`, run by `pilots/make_pilot.py`):
  - two takes of the opening and the reveal (`script["takes"]`): conversational (`warm`) and lightly surprised (`hook` /
    `reveal`), stress and the reveal's pause kept; the clearer one is used; both WAVs + `voice-takes.md`.
  - audio check (`audio-check.md`): pauses inside a line, long silences between lines, clipped starts/ends, repeated
    words, names/numbers not heard.
  - the same opening a second time with an action close-up (`script["closeup_cam"]`): `opening-usual.mp4`,
    `opening-closeup.mp4`, `opening-compare.mp4` (side by side), `preview-closeup-opening.mp4`.
  - `first-second-usual.jpg` / `first-second-closeup.jpg`: 0.0-1.0 s at phone size with the Shorts buttons shaded.
  - the shot list gets "Reveal and re-hook timestamps".
- **Writer** (`writer.FORMAT`): ONE PROMISE (title, line 1 and frame 1 promise the same story) and FRAMING rules (wide to
  establish, close when a hand/object/face shows the change, hold the result, action clear of captions and buttons,
  no background that doesn't help).
- **Publishing test, for later**: `feedback/opening-test.md`; `python -m toon same-age <A> <B> [hours]` compares two groups
  at the same age on stayed-to-watch and average % viewed (from `feedback/youtube-studio.csv`).

### Look upgrade (2026-12-01, Joey: "how can we make the animation look better" -> "Yes, do all of them")

Before/after: **`output/Pilots/look-ep020/`** (Ep 20, the Dancing Plague, restaged with the new look; never posted) and
`before-after.jpg` there (the same moments: the posted Ep 20 vs the remake). Script `pilots/look-ep020-script.json`; remake with
`.venv\Scripts\python.exe pilots\make_preview.py all pilots\look-ep020-script.json look-ep020`. `RENDER_VERSION` 19.
Tests: `tests/test_look.py`.

1. **Less bare floor, more depth**: the horizon is lower (`hscenes.HORIZON` 1580, was 1460), so the town fills more of the
   picture; a blurred, out-of-focus strip of grass or stones sits along the bottom edge of the screen (`hscenes.front`,
   placed at the real screen bottom); the ground gets air (haze) at the horizon and darkens towards the camera.
2. **Painted towns** (`hscenes._town`): two rows of houses, the back row taller and hazier, each place with its own colours:
   `city_old` (warm stone and plaster, red and slate roofs, spires), new `city_timber` (half-timbered, red roofs:
   Germany, Alsace, the Low Countries, Tudor England) and `city_italian` (ochre and terracotta, arched windows with
   shutters, bell towers, cypresses). Lit windows at night. `city_modern` is unchanged.
3. **Parallax**: the sky and far town are their own layer (`back_image(spec, "far")`) and move 30% less than the ground
   when the camera pans (`hscenes.PARALLAX`); the shift is limited so the layer's edge never shows.
4. **Light**: every character gets a cel-style shadow side away from the light and a thin warm rim on the lit side
   (`render.shade_person`; the sun is on the right, at dusk on the left). Each music mood tints the picture slightly
   (`render.MOOD_TINT`: tense blue, sad grey-blue, mystery violet, epic warm gold, bouncy sunny), cross-fading in 0.8 s.
   A **reveal** line (tone `reveal`) blooms a warm glow behind the action for ~2 s (`render.reveal_glow`).
5. **New full-body moves** (`stage.ONESHOTS`): `dance` (2.6 s: bouncing steps, hips swaying, arms up, one twirl),
   `cheer_jump` (crouch, big leap with arms up, squashy landing, boing), `collapse` (knees give way, down, back up; thud).
6. **Crowds** (`hscenes._crowd`): little people with faces, hair, hats and arms in two staggered rows; they look about,
   and with `"cheer": true` they bounce with their arms up.
7. **Quieter floors**: cobbles are warmer, lower-contrast, with thinner joints. **Whip cuts**: `"transition": "whip"`
   smears the picture sideways out of the old shot and into the new one with a whoosh (`render.whip_at`); the writer may
   use it once or twice an episode on the big turn.

The writer's FORMAT explains when to use `city_timber` / `city_italian`, the new moves, crowds and whip cuts.
Not changed: indoor rooms, character designs, captions. The cloud gets this only after a `git push`.

**Calmer hands (same day, Joey: "i dont like how much there hands are moving").** Gesture wiggles in `rigs.GESTURES` are smaller and slower (`flail` was 50° at 5.5 swings a second, now 16° at 1.6; `cheer`, `wave`, `dig`, `dab`, `write` and others cut too; walking arm swing 34 → 24). A new gesture starts lively and settles to 40% of its wiggle after 1.5 s (`HAND_SETTLED`, `HAND_SETTLE_S`; the pose carries `g_age`). `tests/test_look.py` CalmHands keeps every gesture at most 3 swings a second. RENDER_VERSION 20. Side-by-side: `output/Pilots/look-ep020/hands-before-after.mp4`.

### Second look upgrade (2026-12-01, Joey: "how can we make the animation look even better" -> "Yes, build all 7")

1. **Rooms** (`hscenes._hall_walls`, `_plank_walls`, `_plain_walls`): hall/palace/church get plaster, ceiling beams, arched windows with light shafts, pillars, banners, candle sconces and panelling; cabin/workshop/bakery get knotted planks, a window, shelves of pots and hanging herbs or tools; office/room/lab get a picture rail, window, framed pictures, a clock and panelling.
2. **Faces** (`people.py`): each person gets a nose (`button`, `round`, `long`, `pointed`), a face shape (`round`, `oval`, `long`, `square`), an age (`young`, `adult`, `old`: crow's feet and forehead lines; grey/white hair means old) and an eyebrow weight. If the script leaves them out, they are picked from the person's id, so the same person always looks the same. Skin keeps a little more of its real tone (0.3 -> 0.46).
3. **Background life** (`toon/ambient.py`): birds crossing day/dawn/dusk skies, chimney smoke and tiny walkers over the painted towns, dust floating in window light, flickering candles.
4. **Camera** (`stage.camera_at`): camera moves use smootherstep (softer start and stop), and a reveal line gets a slow 7% push-in (`REVEAL_PUSH`, `reveal_push`).
5. **Hand-drawn feel**: a faint still paper texture laid over every frame with multiply (`hscenes._paper`, `PAPER = 22`), and a heavier ink line round the outside of each person (`render.outline_paint`, `OUTER_LINE`).
6. **Time of day** (`render.time_grade`): dawn/dusk warm the picture and stretch shadows away from the sun; night is blue with dark corners; indoor scenes take `"light": "day"|"candle"|"night"`.
7. **Small reactions** (`stage.react_event`): people glance at explosions, flashes and anyone who faints, collapses or trips, blink, and step back from a bang; a `look` the writer gives after the event wins.

The writer's FORMAT lists the new face options, room light and a LIGHT rule. Tests: `tests/test_look2.py`. RENDER_VERSION 21. Remake: `output/Pilots/look-ep020/` (shot 7 at dusk, the last hall scene by candlelight).

## Shorts Coach (2026-12-01, Joey: "make a agent that works to make my youtube shorts better" -> "Change automatically" + "look online for things that could help")

`toon/coach.py`, once a day at the end of a cloud shift (also `python -m toon coach [now]`; on the PC only in `producer = "pc"` mode).
- **Reads** every posted Short's numbers (`feedback/youtube.csv` views, `feedback/youtube-studio.csv` % viewed / seconds / subs)
  and what each one did (`feedback/traits.json`: title, first line, screen hook, length, words, series, era, extras such as
  map/guess/mascot). The writer records traits for every new script; older ones are filled from `episodes/` when present.
- **Searches online** in the same single AI call (WebSearch / Codex live search) for current Shorts advice: hooks, retention,
  titles, loops, history Shorts. Sources are listed.
- **Changes the writer automatically**: at most 5 lessons (240 characters each) plus one test (one change for the next 3 episodes)
  in `feedback/coach.json`; `writer.coach_text` adds them to every script prompt as "COACH LESSONS". The bible, facts and hard
  rules always win. Each script stores `_coach` (lesson version, in test or not). Old lessons go to `history`.
- Since 2026-12-08 it also counts Shorts that only YouTube Analytics knows (views from `youtube-studio.csv`, title/date from
  `data/posts.json`), because Buffer's view counts stop whenever its call limit runs out. If the Coach still sees only old
  Shorts, run `python -m toon analytics`: "invalid_grant / expired" means Google's sign-in lapsed (app left in Testing mode,
  7-day limit) -> Publish app on the OAuth consent screen, then run `Connect YouTube numbers.bat` again.
- **Joey reads** `feedback/coach-report.md` (plain words: what works, what changed, what is tested, what was found online).
- Limits: 1 AI call a day from `max_calls_per_day`; never posts, never touches config.toml or posting times. Off switch:
  `[coach] enabled = false`. Tests: `tests/test_coach.py`.
- First run 2026-12-01 (local, Codex): 2 lessons (concrete verified detail in the first 1-3 s; recognisable subject first in
  short titles), test on episodes 21-23 (first spoken line only). Note: the PC follows the cloud, so `feedback/` is replaced
  by the cloud's copy on the next sync; the cloud's own daily run takes over once the code is pushed.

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

- AI calls (writing + fact-check + frame review): at most **45 a day** (Joey raised it for 3 a day on 2026-11-29; 30 before, 14 and 10 earlier). Nothing paid is used.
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
  - Ancient History (before AD 500): https://www.youtube.com/playlist?list=PLFykVahdb1l4 (Ep 2, 6)
  - Medieval History (500-1500): https://www.youtube.com/playlist?list=PLbVpQU1Jto-U (Ep 7; made 2026-11-30)
  - Early Modern History (1500-1800): https://www.youtube.com/playlist?list=PLFCaRycFzeP0 (Ep 1, 3, 4)
  - Modern History (1800-today): https://www.youtube.com/playlist?list=PLaJlT9oaeJr4 (Ep 5, 8)
  - **New episodes are NOT added automatically** (Buffer can't set a playlist). Add each one by hand once it is live.
    Easiest: Studio → the video's details page → Playlists → tick the era → Done → Save (the playlist's own Studio
    page has no "Add videos" button). Its era is `"era"` in `episodes/epNNN/script.json`.
- **Upload copies:** Claude in Chrome can only send files under 10 MB, so `upload/epNNN.mp4` are re-encoded copies
  (H.264 2-pass, ~1.2 Mbit/s, 9.4 MB). Make them with 3 ffmpeg threads only: a full-speed encode froze Chrome.
- Claude in Chrome stalls whenever Joey's Chrome window is showing another tab (screenshots time out). Wait or open a new tab.

## Running on GitHub with the PC off (built 2026-11-28, Joey chose "Free cloud (GitHub)")

- **Set up once:** double-click `Set up cloud studio.bat` (runs `cloud-setup.ps1`). It installs the GitHub command
  `gh` if needed, signs in to GitHub and Claude in the browser (Joey only), makes the repository
  `tiny-history-studio` (public since 2026-11-29) from this folder, copies the Buffer and Cloudinary keys from `..\clipper\.env` into GitHub's
  encrypted secrets (never shown), stores the Claude token (`claude setup-token`) as `CLAUDE_CODE_OAUTH_TOKEN`, sets
  `[cloud] producer = "github"`, restarts the studio and starts the first shift.
- **Claude token expired or wrong?** Double-click `Set Claude token.bat` (`set-claude-token.py`): it runs
  `claude setup-token`, Joey clicks Authorize, and it saves the code straight into GitHub's secret (no copy/paste;
  uses git's GitHub sign-in + PyNaCl). Done 2026-11-29: the key check in a run should show 108 characters.
- **What GitHub does** (`.github/workflows/studio.yml`, `toon/cloud.py`): at 09:00 and 17:30 Chicago time it checks
  Buffer, refreshes view numbers, and makes episodes (at most `max_new_per_shift`) until `booked_ahead` (3) are booked in
  Buffer; each is booked for the next free day at 17:00. Every finished episode becomes a GitHub release `ep-NNN` (video,
  cover, script, shot list, sources, titles). The memory files (`data/queue.json`, `posts.json`, `budget.json`,
  `series/continuity.json`, `feedback/`) are committed back. The repository is public, so the minutes are free;
  one episode is roughly 20–40 minutes.
- **This PC in follower mode** (`producer = "github"`): it makes and posts nothing; every hour while it is on it runs
  `python -m toon sync` (`toon/follow.py`): takes the cloud's memory files and downloads new episodes into `output\`.
- **Code changes** made on this PC reach the cloud only after `git push` (commit the change, then push).
- Not in the cloud: the Pin Agent, the clipper and the dashboard (they still need this PC), and adding videos to the
  YouTube playlists (YouTube Studio clicks).
- **Downloads without gh** (2026-11-29): `follow.py` uses GitHub's web API with git's saved sign-in when `gh` is missing.

## Growing views (2026-11-29, Joey: "get enough views to make money")

YouTube pays from 1,000 subscribers plus 10 million Shorts views in 90 days or 4,000 long-video watch hours.
- **Weekly long video** (`toon/weekly.py`, `python -m toon weekly [now]`): Sunday's cloud shift joins the Shorts posted
  since the last one (at least 5, over 3 minutes) into one long video with chapters, released on GitHub as
  `weekly-<date>` and synced to `output\Weekly\<date>\`. **Joey uploads it himself** (YouTube Studio; title and
  description in `upload.txt`): Buffer posts Shorts only, and YouTube's API keeps unverified apps' uploads private.
- **Topics follow views** (`toon/audience.py`): kinds of story (series) and eras that beat the channel average move up
  the backlog. Starts after 4 episodes at least 2 days old; effects are shrunk and capped (x0.5-x2); every 3rd episode
  ignores the numbers so new kinds still get tried.
- **Part 1 / Part 2**: the writer may split a big event (`"part": 1` + `"next_part"`, at most 1 in 4); the next episode
  is then part 2. Titles get "(Part N)", the end shows "PART 2 NEXT - FOLLOW!". **Loop endings**: the last line flows
  back into line 1 when it fits naturally.
- **Comments**: `end_question` (max 28 characters) is shown at the end instead of "FOLLOW FOR MORE", and
  `comment_question` is the first line of the description. A real pinned comment is not possible: Buffer cannot do it.
- Tests: `tests/test_growth.py`.

## Ten improvements (2026-11-29, Joey: "think of 10 things to make the videos better" -> "Do them all")

1. **Same video on more networks** (`toon/publish.py`, `[publish] extra_channels`). Each episode booked for YouTube is also
   booked at the same time as an Instagram/Facebook Reel or a TikTok. Starts empty: Buffer's free plan has 3 channels and all 3
   are used (Tiny History YouTube, Pinterest, and the clips TikTok `clutchclipsdaily4`, which must NEVER get cartoons). Joey needs
   a Tiny History account on that network plus a free Buffer channel slot (or a paid plan), then adds `"instagram:<buffer channel id>"`.
2. **Anniversaries**: the closest anniversary from 3 days before to 7 days after the posting day wins (`writer.next_idea`). 7 date-tied
   topics were added for December and January (Marconi, Amundsen, A Christmas Carol, Earthrise, the Christmas Truce, Washington's crossing,
   Ellis Island). Exactly on the day: `#onthisday`.
3. **Shorter titles**: no " | Tiny History" on the end. The Shorts feed shows only the first few words. Older queued posts lose it too (`publish.read_post`).
4. **Guess moments**: script `"guess": {"line", "answer_line", "text"}`. A yellow GUESS! badge with a ticking clock when the question
   is asked, and a green HERE'S THE ANSWER badge later (`render.draw_guess`, `stage.moments`).
5. **History Myths Busted** series (`series.json`, 5 myth topics in the backlog: Napoleon's height is first, anniversary 12-02).
6. **Professor Hoot** (`toon/mascot.py`): a small owl in a graduation cap pops in from the left for 2.6 s on one line, `"mascot": {"line", "mood"}`
   (gasp, laugh, think, wow).
7. **Bigger faces**: expressions `shocked` and `jaw_drop`, emotes `steam`, `sweat_burst`, `dizzy` and `idea` (a lightbulb). The writer is told to use
   them at every twist (FACES rule). Preview of 4-7: `output\Pilots\new-faces-owl-guess-preview.png`. RENDER_VERSION 17.
8. **YouTube watch-time numbers** (`toon/analytics.py`): average % viewed, average seconds watched and subscribers gained per Short go into
   `feedback/youtube-studio.csv` every cloud shift (the experiment table and the writer read it). The swipe-away rate is not in the API. Numbers arrive 1-3 days late.
9. **Sequel to a hit** (`audience.winner`): a Short with at least 300 views and at least 2x the others' average gets one follow-up in the same series (at most 1 in 5 episodes).
10. **Playlists and related-video links**: Joey does these in YouTube Studio. Steps: `YouTube playlists - what to click.md`.

### YouTube watch-time numbers: one-time setup (Joey, about 10 minutes, free)
1. Go to console.cloud.google.com, signed in with the Google account that owns the channel. Create a project called "Tiny History numbers".
2. APIs & Services -> Library -> **YouTube Analytics API** -> Enable.
3. APIs & Services -> OAuth consent screen: External, app name "Tiny History numbers", your email. Add yourself as a test user,
   then click **Publish app** (otherwise Google cancels the sign-in after 7 days).
4. Credentials -> Create credentials -> OAuth client ID -> **Desktop app** -> Download JSON (it lands in Downloads as `client_secret_....json`).
5. Double-click **`Connect YouTube numbers.bat`** and allow "See YouTube Analytics reports". If Google warns that the app is unverified, click
   Advanced -> Go to Tiny History numbers (it is your own app). The keys are saved in `keys.env` (never uploaded) and given to GitHub as encrypted secrets.
After that: `python -m toon analytics` fetches the numbers right away. The cloud does it every shift.

## For Claude (maintenance)

- Checks: `.venv\Scripts\python.exe -m unittest discover -s tests` (from `cartoons/`, touches nothing real).
- One episode in the foreground: `.venv\Scripts\python.exe -m toon make <n> [script.json]`. Reference sheets: `-m toon sheets`.
- After changing code in `toon/`, stop the studio and start it again. If drawing changes, bump `RENDER_VERSION` in `toon/stage.py`.
- Script format: `writer.FORMAT`; enforced by `stage.validate`, `people.validate_person`, `hscenes.validate_scene`.

## Buffer allowance meter (2026-12-03)

Buffer's free plan allows **3000 API calls per 30 days for the whole account** (Pin Agent + clipper + this studio).
It ran out on 2026-12-03, mostly from view-count checks (every episode of the last 60 days, every 6 hours), and
Buffer blocked all calls until about Dec 12. Now `toon/buffer_meter.py` (same file in pinagent and clipper):
- the studio may make 24 Buffer calls a day (`[publish] buffer_calls_per_day`); view counts may use only half;
- view counts: once a day, episodes of the last 21 days; failed status checks wait 15 min (was 2);
- when Buffer says 429, its Retry-After is saved in `data/buffer-meter.json` (a cloud memory file) and nobody calls
  until then; an episode that could not be booked for this reason stays waiting instead of turning "failed";
- the dashboard (http://127.0.0.1:8800, Home) shows calls left and each agent's use today.
YouTube direct upload was considered: uploads from an unreviewed Google app are locked private, so it needs
Google's free API audit first.

## Arms in frame + voice fix (2026-12-03)

Joey: "the people's arms are cut off and the narration voice sounds really bad", then "I want it to pronounce all the words right".
- **Arms (RENDER_VERSION 22):** `stage.arm_reach` measures how far each character's hands reach during a shot, and the camera
  frames that, not just the body. Hands cut by the frame edge in 6 test episodes: 24 moments -> 0. Shots with waving arms are a bit wider.
- **Voice B (Joey picked it from 3 reads, `output/Pilots/voice-test/`):** Chatterbox reads every tone at exaggeration 0.45 / cfg 0.5
  (`voice.CB_TONES`); the louder settings sounded over-acted. Tones still set speed and pauses. Test again: `pilots/voice_test.py`.
- **Names:** respellings reach Chatterbox in small letters (`voice.cb_respell`: "PEE-zuh" was read "P, E, E, S, A"); respellings of
  ordinary words (lower-case keys like "legion") are ignored. The writer must respell every rare name (`writer.pronounce_problems`:
  3+ pieces in Whisper's vocabulary). After recording, `voice.name_check` compares what Whisper heard with the name AND its respelling;
  a section with a wrong or spelled-out name gets up to 3 retakes (`MAX_RETAKES`), the best take is kept, leftovers go in the quality report.
- Ep 21-28 were remade with all of this (`pilots/remake_episodes.py`, then `pilots/swap_remakes.py 21 22 ...` with no slot = files only).

## No more cut-offs + quieter background (2026-12-04)

Joey: "the videos still have things cut off" (a neighbour's hand and letter poking in from the edge of a close-up) and "the sounds
in the back are way too loud".
- **Cut-offs (RENDER_VERSION 23):** close-ups (`frame` face/hands/thing) now go through `stage._clean_close_up`: the subject's own
  reaching arm stays in (zooming out a little if needed) and every other character, with their hands and anything they hold
  (`HELD_ROOM`), is fully in or fully out for the whole push-in, reveal lean-in included (`_drift_range`). The camera tries a wider
  range of zooms before giving up. Small props near the people (crates, barrels, boats, under `SMALL_PROP` wide) are kept whole too
  (`_prop_spans`; dropped first if nothing fits). Ep 21: 42 sliced moments -> 6 (those 6 touch only the air round a hand).
- **Sound (2026-12-04):** `audio.FX_LEVEL` 0.39 -> 0.2, long beds (waves, wind, crackle, crowd) a further x0.5 (`AMBIENT_LEVEL`), music 0.3 -> 0.2
  (`MUSIC_LEVEL`), and both dip deeper under the narrator (music to 20 %, effects to 25 %). Effects about 10 dB quieter, music about 4 dB.

## Cut-off check that measures, not guesses (2026-12-07)

Joey: "stuff is still getting cut off ... it has to stop". Why the earlier fixes kept failing: they guessed sizes (an arm box,
a "small prop" box under 260 px) and on purpose let big props (lighthouse, wall, ship, tower) run off the edge. Ep 36 had the
lighthouse sliced in 6 of 9 shots and the fort wall sliced, and the wall was even placed partly outside the set.
- **`toon/framecheck.py`** draws every person (hands, held things included) and every prop on its own, small, with the real
  camera, and counts the pixels left/right/above the frame. Part in + part out = a cut-off. Not counted: see-through paint
  (light beams, smoke), ground scenery (`GROUND`: dune, rail, fence, crater, bridge), things too big even for the widest
  shot or reaching the top of the set, and props the script sends off the set (`_leaving`).
- **Repair, every episode, in `pipeline.timeline`** (`fix_timeline`): 1) props sticking out past the end of the set slide
  back in (`keep_props_in_scene`); 2) each shot with a cut-off tries zooming out (x0.88 ... x0.56), then a wide shot, then
  the whole set held still (`"whole"` camera key), re-measuring each time; the first clean plan wins.
- The camera itself now keeps ALL props (measured, moving and toppling ones included) fully in or fully out, in wide shots
  and close-ups too (`stage._prop_spans` uses `framecheck.prop_spans`). RENDER_VERSION 24.
- Result on 13 recent episodes (Ep 19-30 remakes + Ep 36): 622 sliced moments -> 2 (people walking in from the side). The quality report now has a
  "cut-off check" line. Before/after picture: `output/Pilots/cutoff-fix-before-after.png`. Tests: `tests/test_framecheck.py`.
- The cloud makes the episodes: the fix reaches it only after `git push`.
- 2026-12-08 (Joey: "make sure the new ones dont have the cut off problem"): no new episode had been made since the fix
  (Ep 37-41 failed: 3 on Claude limits, 2 on a camera aimed at a prop with no id, e.g. '@tent'). `stage.tidy` now repairs
  that (`_tidy_cams`: the unnamed prop gets the id, or the target is dropped). `framecheck.keep_moves_inside`: a moving
  prop that is not sent off the set starts and stops far enough inside for its whole width (the Wright Flyer's wings hung
  past the set). Stress test on all 34 scripts with voice timings: 1730 sliced moments -> 10, all people in the first
  half-second of walking in from the side (a normal entrance).

## Views playbook (2026-12-08, Joey: "find what works on YouTube ... do the things that work")

Research: 6 YouTube videos on Shorts growth (dmscales algorithm, Logan Smith, Kallaway hooks, vidIQ algorithm update, mr miro's
800-Short study, the Vogle history channel breakdown), checked against this channel's numbers (myth/strange stories 1,100-1,600
views; textbook events 45-430).
- **Topics** (`series/backlog.json` `"pull": "strange" | "famous"`, `audience.PULL` 1.6 / 0.6): strange true stories go first,
  famous textbook events last; near an anniversary a "famous" topic needs a date 4 days closer to win (`writer.next_idea`).
  14 new strange topics added (Napoleon's rabbit hunt, Semmelweis, Wegener, London Beer Flood, Cher Ami, 1904 marathon,
  Byron's bear, Vespasian's urine tax, the Falaise pig trial, Cadaver Synod, Einstein/flat-Earth myths, Moon Hoax, Pompeii snack bar).
- **Writer** (`writer.FORMAT` "VIEWS PLAYBOOK"): tell the part nobody knows (friend test), don't pay off early (answer in the last
  third), no dead air ("But/So" chains, no gaps except the held reveal), pictures tell the story on mute, one story, no lesson.
  Titles name the subject AND leave a question open.
- **Pace**: shots about 2-3 s, a new picture about every second in the first 10 s; the review's `long_shot` repair now fires
  at 2.5 s in the first 10 s and 4.5 s after (was 7.5 s).
- Not changed: length (Joey wants 61-72 s; the long-vs-short test is still running, `feedback/length-test.md`).

## Back to short episodes + Coach numbers fixed (2026-12-10, Joey: "views are down a lot why" -> "Yes, do both")

- **Why:** Shorts from Dec 2-3 got 1,100-1,600 views; from Dec 5 most got 0-420. Most episodes then ran 63-84 s
  (the 61-72 s "long" plan of 2026-11-30). Not proven, but the likeliest cause.
- **Now every episode is SHORT, 35-45 s:** `[writer] short_every = 1`, short = 65-85 narration words (the voice says about
  2.1 words a second: 75-115 words came out 41-52 s), `[video] max_seconds = 55` (longer is sent back as "shorter").
  Episodes already finished before this (Ep 42-49, long) still post first.
  **2026-12-16:** voice 1 (Qwen) reads about 2.75 words a second (66 words = 24 s in the shrimp test), so a short is
  95-115 words / 8-14 lines now (`writer.WORDS_FOR`).
- **Coach numbers:** the cloud's watch-time fetch had silently written nothing since Dec 2 (the shift's log is not kept),
  and the PC copies the cloud's `feedback/` over its own, so the Coach only ever saw 7 old episodes. The workflow now
  has its own step "YouTube watch-time numbers" (`python -m toon analytics`) whose answer shows in the GitHub run log,
  and a `numbers_only` button input that only fetches numbers and runs the Coach (`python -m toon coach now`).

## Hands cut off at the wrist: the real cause (2026-12-10, Joey: "you keep saying your fixing it but it still happined")

- **What was wrong:** every person is painted into their own layer (`render.py`, `saveLayer`), and the layer's box
  (`person_box`) reached only 187 px either side of the body. A pointing, waving or reaching hand sits about 230 px out,
  so its hand was cut off in a straight vertical line every time (Ep 48 Pope Stephen, Ep 49 the tutor). The earlier
  fixes (cameras, `framecheck.py`) only looked at the frame edge, and framecheck draws people without that layer,
  so it could never see this.
- **Fix (RENDER_VERSION 25):** `render.layer_box` = the full reach of a stretched arm + hand + held thing + outline.
  Shading still uses `person_box`, so the look is unchanged. Test: `tests/test_hands_in_layer.py` draws every gesture
  for three body types and fails if any paint falls outside the layer, and proves the old box cut a point.
- Episodes finished before this (up to Ep 49) still have the cut hands.
