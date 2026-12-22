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

from . import hscenes, paths, people, review, show
from .rigs import EXPRESSIONS, GESTURES
from .stage import ACTIONS, CAM_EASE, EASES, EMOTES, ITEMS, LOOKS, MOODS, ONESHOTS, SFX, pow_word, tidy, validate
from .things import KINDS as THING_KINDS
from .voice import TONES


class WriterUnavailable(Exception):
    pass


FORMAT = f"""SCRIPT FORMAT (one JSON object). The animation system can only draw and do what is listed here.
{{
 "title": "short title", "event": "name of the event", "date": "when", "place": "where",
 "question": "the ONE central question, problem or surprising detail the whole episode is built around",
 "story": {{"want": "what someone wants", "problem": "what gets in the way", "attempt": "what they try",
            "turn": "what goes wrong or changes", "second_complication": "a new problem after the first fix ('' if the story has none)",
            "result": "the final result"}},
 "payoff": "how the last line answers 'question': a reveal, a consequence or a callback to line 1",
 "series": one of __SERIES__,
 "part": 0 (a complete story) | 1 (part 1 of 2, see PARTS) | 2 (only when EVENT TO TELL says it is part 2),
 "next_part": "part 1 only: what part 2 will tell, one sentence ('' otherwise)",
 "end_question": "a short question for the comments shown on screen at the very end, max 28 characters, e.g. 'WOULD YOU HAVE FLOWN IT?'",
 "comment_question": "the same question as one friendly sentence for the top of the video description, inviting an opinion",
 "hooks": ["five different possible opening lines, each true and checkable"],
 "hook_line": "the hook you chose (it is narration line 1)", "hook_reason": "why it is the strongest accurate one",
 "hook": "2-5 BIG words shown on screen for the first 2 seconds, max 32 characters, e.g. 'A COIN FLIP FOR HISTORY'",
 "rehooks": [narration line numbers (line 1 = 1) that RE-HOOK the viewer: a twist, a "but", a surprising number, a new open question],
 "comic_beat": "the one light funny moment you staged (line number + what we see), or '' when the event is too sad for one",
 "guess": {{"line": narration line number (2 or later) where the narrator asks viewers to guess, "answer_line": the later line that gives
            the answer, "text": "the question in 2-4 BIG words, max 26 characters, e.g. 'GUESS HOW LONG?'"}} or {{}} (see GUESS),
 "mascot": {{"line": narration line number (never 1), "mood": one of ["gasp", "laugh", "think", "wow"]}} (see MASCOT),
 "title_options": ["exactly three accurate title options, 4-9 words, max 55 characters each"],
 "yt_title": "the strongest of the three title_options (copied exactly): the most interesting question, conflict or surprising detail",
 "title_reason": "why that title beats the other two",
 "premise": "two sentences", "logline": "one punchy sentence for social media",
 "summary": "what the episode tells, for the series notes",
 "facts": ["every factual claim the narration makes, one per item, precise"],
 "sources": [{{"claim": "...", "source": "a reliable source (museum, national park service, encyclopedia, university, primary document)", "url": "..."}}],
 "reconstructed": ["what is staged for the animation and not documented (who held what, gestures, exact positions)"],
 "era": one of ["ancient", "medieval", "early-modern", "modern"] (ancient = before AD 500, medieval = 500-1500, early-modern = 1500-1800),
 "music": one of {sorted(MOODS - {'stop'})},
 "hashtags": ["#up to 3 topical tags"],
 "pronounce": {{"Hard name": "a plain respelling the voice reads right, e.g. Scone -> skoon"}} (only rare names an
   English reader could get wrong, e.g. Tenochtitlan, Troffea; NEVER ordinary words or famous places the voice already
   knows: legion, Pisa, Rome, Strasbourg, Rubicon; small letters with hyphens between syllables, no capitals; leave {{}} when none),
 "cast": {{ "<id>": {{"name": "who they are", "skin": one of {sorted(people.SKINS)}, "hair": one of {people.HAIRS},
            "hair_color": one of {sorted(people.HAIR_COLORS)}, "beard": one of {people.BEARDS}, "hat": one of {people.HATS},
            "outfit": one of {people.OUTFITS}, "color": main colour, "accent": second colour, "prop": one of {people.PROPS},
            "size": one of {sorted(people.SIZES)}, "age": one of {people.AGES}, "nose": one of {people.NOSES},
            "face": one of {people.FACES},
            "animal": one of {people.ANIMALS} (ONLY for a cartoon animal that stands and acts like a person; leave it out
              for people. An animal still takes hat, outfit, color, accent and prop: a shrimp in a suit and a crown;
              outfit "tunic" = no clothes on an animal) }} }},
   colours: {sorted(people.COLORS)}. Dress people as close to the real period as these options allow. At most 6 people.
   The same person keeps the same design in every shot. Give people different "face"/"nose"/"age" so no two look
   alike (grey or white hair makes someone "old" by default).
 "shots": [ {{
   "id": "short-kebab-id",
   "does": "one sentence: what the viewer SEES happen in this shot",
   "scene": (give a scene to change place; a scene with a different "take": n restages the same place with a fresh layout)
      {{"type": "map", "title": "...", "points": [{{"name": "Lisbon", "x": 0-1, "y": 0-1}}], "route": ["Lisbon", ...]}}
            a schematic map (not to scale) for journeys; never the first shot
      {{"type": "atlas", "map": "<file in series/maps/>", "view": {{"center": place or [lon, lat], "km": width shown, "screen": [x, y]}},
        "show": {{"regions": {{"<area id>": "fill"|"outline"|"dashed"}}, "pins": [place], "labels": [LABEL], "rivers_hi": ["Mississippi"]}}}}
            THE MAP AS THE STAGE (2026-11-30): a real atlas map (coastlines, rivers) that people can stand on.
            ONLY WHEN THE MAP IS THE STORY (Joey: "not every post, only when it's needed"): land or borders changing hands,
            a voyage or route the viewer must follow, or a before/after of a country's shape. Most episodes use NO atlas
            scene: never for a story told in one place, and never just because a place is mentioned. Even then keep the
            people-and-places scenes for the acting and use the map for the geography shots. Only if a map file exists
            for the place: maps now: louisiana-1803 (places, areas purchase/us1803/la_state/france, routes
            voyage/to_paris/downriver).
            "cam": {{"on": "map"}} shows the whole map with the cast standing on it at the bottom (people at x 0.05-0.8);
            a normal cam on people gives close-ups and reactions in front of the map. Keep labels and action out of the
            right fifth and the bottom of the screen (label screen y under 1300). Beats:
            {{"type": "map", "do": "view", "center": ..., "km": ..., "dur": 1.3}} (the map flies; let it settle before a label),
            {{"type": "map", "do": "pin", "place": ...}}, {{"type": "map", "do": "label", "label": LABEL}},
            {{"type": "map", "do": "route", "id": ..., "token": "ship"|"boat", "dur": s}} (a ship bobs along it),
            {{"type": "map", "do": "region", "id": ..., "show": "fill"|"flash"|"dashed", "from": place, "dur": s}};
            the same events inside a narrator line as "map": [{{..., "word": "whole"}}] land ON that spoken word.
            LABEL = {{"text": ..., "at": place or [lon, lat], "kind": "place"|"region"|"water"|"river", "dx", "dy", "rot"}}.
            A line may have "callout": {{"text": "$15 MILLION", "word": "fifteen", "style": "price"|"year", "sub": ...}}
            (held to the end of the line) and the next line "callout_sub": {{"word": ..., "text": ...}}.
            {{"type": "document", "sign": [0.7, 1.7]}}: a close-up of a treaty that opens and is signed.
            For before/after use the SAME view twice. Say "territory" vs "today's state" when they differ.
      {{"type": "outdoor", "sky": one of {sorted(hscenes.SKIES)}, "far": one of {hscenes.FARS}, "ground": one of {sorted(hscenes.GROUNDS)},
        "weather": one of {hscenes.WEATHERS}, "glow": "fire" (orange sky, optional), "props": [PROP, ...]}}
      {{"type": "indoor", "style": one of {sorted(hscenes.STYLES)}, "floor": one of {sorted(hscenes.FLOORS)},
        "light": "day"|"candle"|"night" (candle = warm, dark-cornered evening room), "props": [PROP, ...]}}
      PROP = {{"kind": one of {hscenes.PROPS}, "x": 0-1, "depth": "near"|"far", "scale": 0.5-2, "color": colour, "flip": true,
               "lit": true (windows lit, engine running), "size": 0.5-1.5 (fire), "air": height above ground, "rot": degrees,
               "text": 1-3 words on a sign or podium, shown in big letters ("Vote Kevin!", "HIRED", "Closed"),
               "id": "name" (gives the prop a name so prop beats can MOVE it and the camera can follow it as "@name"),
               "pilot": cast id (wright_flyer: drawn lying on the wing), "open": 0-1 (chest lid), "broken": true, "dolly": true,
               "dry": true (a ship on show indoors, no water), "saltire": true (flag: Scotland's white X on blue),
               "alarm": true (control_panel: its master-alarm light flashes, "code": "1202" shown), "screen": true (control_panel: a monitor on top),
               "front": true (drawn in FRONT of the people: a counter or desk someone stands behind)}}
      MACHINES (props that WORK, give them an "id"): "printing_press" (controls "pull" 0-1 = the bar turns the screw and the platen
      comes down; "bed" 0-1 = 0 carriage with the type slid out to the right, 1 under the platen (default); "ink" 0-1 = type
      inked black; "printed" 0-1 = the printed page shows; "paper": true = a sheet on the type), "scribe_desk" ("written" 0-1:
      the right-hand page fills with writing), "lever" ("pull" 0-1), "type_line" (close-up of set metal type on a bench, letters
      cast backwards; "text": the letters, "ink" 0-1), plus "type_case" (a case of metal letters). Animate a
      control with a prop beat {{"type":"prop","id":"press","to":{{"pull":1}},"dur":1.2,"by":"peter","sfx":"press"}}: "by" puts
      that person's hands on the handle (they step in, grip, lean into it, let go after). A pressman stands about 0.2 to
      the RIGHT of the press, facing left. A scribe stands about 0.15 LEFT of the scribe_desk facing right, and "by" on the
      "written" move puts his pen hand on the line being written.
      "pisa_tower" (the Leaning Tower of Pisa; controls "floors" 0-1 = how much is built, "lean" = the real tilt / 10
      (0.55 = 5.5 degrees; drawn 1.6x steeper so it reads), "bend" 0-1 = upper floors set back (the curve), "weights" 0-1 =
      lead ingots on the north foot, "dug" 0-1 = soil drawn out under the north side; flags "soil": true = cut-away of the
      ground and the shallow foundation, "scaffold": true, "cables": true). Lean, growth and digging are prop beats.
      SPACE: inside a spacecraft use indoor "style": "spacecraft" ("outside": "moon"|"earth"|"space" is what the windows show)
      with a "control_panel" prop (also in an "office" for mission control, with "screen": true); flash an alarm with a prop beat
      "set": {{"alarm": true}} and/or the effect "alarm" (red light pulsing + beeping). On the Moon: ground "moon", sky "space",
      far "earth", props "moon_lander", "crater", "boulder". Never put astronauts in a wooden "cabin" (that is a ship's cabin).   a ship/boat with an "id" sinks below a waterline when its "air" goes negative
   "label": {{"text": "Pudding Lane", "sub": "2 September 1666"}}   date and place, shown briefly over the action
   "transition": "cut" (default) | "fade" | "flash" | "whip"   fade/flash only for a real jump in time; "whip" (a fast sideways smear) at most 1-2 times an episode, on the big turn
   "place": [{{"who": cast id, "x": 0-1, "facing": "left"|"right", "expr": ..., "gesture": ..., "look": ..., "hold": PROP,
              "ride": a "chair" or "throne" prop's id (they SIT on it for the whole shot; give that prop the same "x"
              and an "id") or a car/wagon prop's id (they ride in it)}}]
            keep people at least 0.3 apart; map scenes have no people
   "things": [{{"id": "stone", "kind": one of {sorted(THING_KINDS)}, "x": 0-1, "air": height above ground (90 = on a table/altar)}}]
            heavy objects people handle with their whole body: lift, pull, put_down, drop and reach act on one ("thing": id);
            hands grip its handles, it follows the body, and when dropped it falls, bounces, and can break
   "cam": {{"on": "all" or [cast ids, "@prop" and/or "@thing"], "zoom": 0.8-2.2, "ease": {sorted(CAM_EASE)}, "move": "none"|"push"|"pull",
           "frame": "body" (default) | "face" (close-up on ONE person's face, zoom 2.2-3.0) | "hands" (what the hands are doing) | "thing" (on an object)}},
          framing: wide 0.8-1.1 (where we are), medium 1.2-1.6 (who is doing what), close-up 1.7-2.2 (a face or one object)
   "music": optional mood change,
   "beats": [ ... in order ... ]
 }} ]
}}
BEATS
- {{"type":"line","who":"narrator","text":"what the narrator says (under 150 characters)","caption":"optional on-screen version (digits allowed)",
    "key": ["1-2 words of the caption to highlight in yellow: a number, a name or the surprising word (optional; most words stay white)"],
    "tone": one of {sorted(TONES)} (HOW the narrator says it: hook = straight in; curious = a question in the voice; tense =
       slower, a breath before; reveal = a beat of silence, then slower; quick = connecting info, keep moving; warm = plain
       telling; wry = a dry aside after a tiny beat; excited = faster; calm = settled, after the storm),
    "stress": ["the 1-2 words a storyteller would lean on: the surprise, the number, the contrast (exact words from text)"],
    "flow": true (this line runs straight on into the next, read in one breath: "They ran," + "but the door was locked."),
    "pause_before": seconds of silence before the line (0.2-0.6, only for a big moment),
    "speed": 0.85-1.15 (extra on top of tone, rarely needed), "gap": seconds of silence after it (a dramatic pause),
    "react":[{{"who": cast id, "expr":..., "gesture":..., "look":..., "do": one-shot, "emote":..., "hold": PROP, "at": 0-1 (when during the line)}}],
    "cam": {{...}}, "sfx": name}}
   ONLY the narrator speaks. People never talk; they act while the narrator talks (use react on every line).
- {{"type":"action","who":id,"do":one of {sorted(ACTIONS)},"to":x (walk_to/run_to/sneak_to/back_to/drag_to/hop_to/slide_to/enter),
    "from":"left"|"right" (enter), "thing": thing id (lift/pull/put_down/drop/reach), "air": height (put_down onto something),
    "dur": seconds, "wait": false (happens during the next line instead of before it)}}
   gaits: walk_to (feet planted, arms swing), run_to, sneak_to (crouched tiptoe), back_to (walking backwards), drag_to
   (backwards, pulling a thing); walking while holding a thing becomes a heavy carry.
   body acting with anticipation, effort and follow-through: lift, pull (in tugs), put_down, drop, reach, startle, stumble,
   relief, peek, brace, lean_close, wipe_brow. Prefer these over a static gesture whenever the story has physical work.
- {{"type":"prop","id":prop id,"to":{{"x":0-1,"air":pixels,"rot":degrees (negative = nose up)}},"dur":s,"delay":s (after this point),
    "ease": one of {sorted(EASES)},"set":{{"lit":true,"broken":true,"open":1,...}},"land":0.5-1.5 (dust and a bump when it lands),
    "sfx":name,"wait":false (runs while the next line is spoken)}}   OBJECTS MOVE: ships sail, planes take off, lids open, carts roll
- {{"type":"item","id":"coin","kind": one of {sorted(ITEMS)},"do":"give"|"toss"|"drop"|"place"|"remove","who":cast id}}   small things in a hand; toss flips it up
- {{"type":"photo","caption":"Dec. 17, 1903"}}   the shutter clicks and the shot freezes into an old photograph (only for real photographs)
- {{"type":"compare","a":{{"label":"First flight","value":120}},"b":{{"label":"A jumbo jet's wings","value":195}},"unit":"ft","dur":3.5}}
     two growing bars: a number from the story next to something everyone knows
- {{"type":"versus","title":"one year of work","a":{{"label":"By hand","count":1,"icon":"quill","unit":"Bible","item":"book"}},
    "b":{{"label":"Printing press","count":180,"icon":"press","unit":"Bibles"}},"dur":4,"wait":false}}
     SIDE-BY-SIDE panels: A and B slide in, each pile counts up to its number. Icons: quill, press, person, clock (or none);
     items: book, page, coin. Use it when a comparison is the point (before vs after, by hand vs by machine).
- {{"type":"pause","dur":0.3-2.0,"react":[...]}}   {{"type":"sfx","name":s,"dur":seconds (for long sounds)}}   {{"type":"music","mood":mood}}
- {{"type":"effect","kind":one of {hscenes.EFFECTS},"x":0-1,"wait":true,"dur":0.8}}   {{"type":"shake","amount":0.5-1.5}}
expr: {sorted(EXPRESSIONS)}
gesture: {sorted(GESTURES)}   (hammer, squeeze, hold_out, grab_high, toss, push, dig: arms that DO the work being described)
look: a cast id, a prop "@id" (eyes follow it as it moves) or {sorted(LOOKS)}
hold: {people.PROPS}
do (one-shots): {sorted(ONESHOTS)}
emote: {sorted(EMOTES)}
pow: one comic sound word that bursts out of a person when they do something loud or sudden ("HONK!", "CHOMP!", "SLAM!",
     "BONK!", "WHOOSH!"), at most 10 letters; put it on the same react as the "do" or "gesture" that makes the sound
sfx: {sorted(SFX)}
RULES
STORY: build the episode around "question" and fill "story": someone WANTS something, a PROBLEM gets in the way, they TRY
something, it goes wrong or CHANGES (when the history has one, a second complication after the first fix), and the RESULT.
Every line is cause and effect ("so", "but", "then"), never a list of facts. Plain, conversational words, like telling a friend.
Keep background only when it helps the viewer understand the story. __LENGTH__
SHAPE (2026-11-30, explainer style): open in the first second on the STRANGEST THING THE VIEWER CAN SEE (not a date, not a face
talking). Ask ONE question (in "question", and out loud early). Show the PROBLEM so it can be seen (a scribe still on page one
after months). Then REVEAL THE ANSWER THROUGH AN ANIMATED DEMONSTRATION: the machine works, step by step, each step its own
beat (ink the type -> slide the bed in -> pull the bar -> the platen comes down -> peel off the page). Give the reveal line tone
"reveal" with a "stress" on the word that makes it click, and HOLD THE REVEAL: a "pause" of 1.0-1.6 s (or "gap") right after
it, on a close-up of the result, before the next line.
FACTS (Joey 2026-11-29: "more facts that keep people actually interested"): pack the story with TRUE, SPECIFIC, SURPRISING
details woven into the action, never a dry list. Most lines carry one concrete thing: a number ("152 kilograms"), a name,
a date, a real object or place, or a comparison everyone can picture ("as heavy as two grown men"). Include at least three
"most people don't know this" facts (the odd detail, the unexpected consequence, what happened next and is still true
today) and end on the most surprising true fact you have. Prefer one vivid exact detail over a vague summary ("they hid it
in a Ford Anglia" beats "they hid it"). At least 10 items in "facts", every one checkable and sourced.
RE-HOOKS: about every 10 seconds (every 2-3 lines, never more than 35 words apart) give the viewer a new reason to stay: a twist
("but..."), a surprising number, a reversal or a new open question. List those line numbers in "rehooks".
VIEWS PLAYBOOK (2026-12-08, from YouTube Shorts research + this channel's numbers: myth/strange stories got 1,100-1,600 views,
textbook events 45-430):
- TELL THE PART NOBODY KNOWS. Viewers swipe away from stories they think they already know. If the event is famous, the
  episode is about its strangest true detail (the myth, the loophole, the ordinary thing that caused something huge, the person
  everyone laughed at who was right, what daily life was really like), never the school-book summary. Friend test: if a friend
  told "Did you know...?" would say "Wait, what? How?", it is the right angle; if they would say "Oh, okay", find another.
- DON'T PAY OFF EARLY. Line 1 makes the promise; the answer to "question" comes in the LAST THIRD as the reward, never in the
  first half. Order: the most surprising thing -> who and what is at stake (one sentence) -> the problem -> the twist -> the answer.
- NO DEAD AIR. Chain the lines so each one pulls into the next ("But...", "So...", "And then..."); no "gap" or "pause" anywhere
  except the held reveal. The person's name may come late; what they DO comes first.
- SOUND OFF. Many people watch muted: the pictures alone must tell the story (who, the problem, the twist, the result).
- ONE STORY. Never a story followed by a separate lesson; let the story do the explaining.
DELIVERY: read it like a person telling a friend a great story, not like an announcer. EVERY line gets a "tone" that fits its job
(the hook "hook", background "quick", the problem "tense", the twist "reveal", an aside "wry"); never more than two lines in a
row with the same tone. Give most lines one "stress" word. Join a setup and its punch with "flow" so they are read in one
breath. Write for the ear: short sentences, contractions ("they'd", "it's"), commas where a speaker breathes, "..." before a
punchline. Avoid tongue-twisters, strings of numbers, brackets and abbreviations; spell hard names in "pronounce".
FUN: when the event allows it, one light comic moment that is true to the spirit of the record: an exaggerated cartoon reaction
(jaw drops, someone falls over laughing, a hat flies off), shown physically and listed in "reconstructed" if staged. Never laugh
at victims, deaths or suffering; for a sad event leave "comic_beat" empty.
GUESS (2026-11-29): when the story has a surprising number or outcome, the narrator asks viewers to guess it early ("How long
do you think the war lasted? Guess...") and gives the answer later, ideally in the last third. A badge with a ticking clock
shows the "text" while the question is asked; "HERE'S THE ANSWER" shows when the answer line starts. People stay to find out
and comment their guess. The asked line and the answer line must both be true; never ask a guess the story does not answer.
Leave {{}} only when there is honestly nothing to guess.
MASCOT (2026-11-29): Professor Hoot, the show's small owl in a graduation cap, pops in at the left edge for 2.6 seconds on ONE
line: the biggest twist or the funniest moment. Moods: gasp (a shock), laugh (the comic beat), think (a puzzle or a sad
moment, quiet), wow (an amazing fact). He never speaks and never appears on line 1. For a sad event use "think".
FACES (2026-11-29): at every twist, reveal and comic beat at least one person shows a BIG cartoon face: "shocked" or
"jaw_drop" (a twist), "laugh", "angry" with emote "steam", "worried" with emote "sweat_burst", "excited" with emote "idea"
(someone has the clever idea), "dizzy" (a fall or confusion). Give the face a beat to read before the next cut.
OPENING: write five hooks, pick the strongest TRUE one; it is line 1 (under 12 words), it makes the viewer curious at once, and
it must happen ON SCREEN in the first 1-2 seconds: the first shot shows exactly what line 1 says (five ships leave -> five ships
on screen) and something already moves in the first second. No date cards, no title cards, no logos, no introductions: the date
and place go in a small "label" over the action. Do not spend the opening on dates or background.
ONE PROMISE (2026-11-30 pilot brief): the yt_title, line 1 and the first visible action promise the SAME story (title "Why the
Leaning Tower of Pisa Never Fell" -> line 1 "This tower started falling over before it was even finished." -> frame 1 a
half-built tower tipping while a builder grabs it). The subject is on screen in frame 1 and does something relevant within
the first second. Center the episode on ONE verified question the viewer can follow through a character, an object or a map.
FRAMING: wide shots establish the place or the scale; cut close when a hand, an object or a face shows what changes; people
react with eyes, hands and posture. Keep the important action in the middle of the frame, clear of the captions (lower
third) and the Shorts buttons (right edge). Hold each shot long enough to SEE the result (about 1 s after it lands) before
cutting. Leave out background details and props that do not help tell the story.
PLACE AND BODY (2026-12-01): pick the "far" town that fits the place: "city_timber" (half-timbered towns: Germany, France's
Alsace, the Low Countries, Tudor England), "city_italian" (Italy, Spain, the Mediterranean), "city_old" (other old towns).
Use the full-body moves when the story calls for them: "dance" (dancing, celebrating for a long time), "cheer_jump" (a big
win), "collapse" (someone gives out from exhaustion, fainting from shock is "faint"). Add a "crowd" prop (with "cheer": true
when they celebrate) when the story has onlookers.
LIGHT (2026-12-01): set the time of day to fit the event: "sky": "dawn"/"dusk" (warm light, long shadows) or "night"
outdoors, "light": "candle" or "night" indoors. People glance at explosions, flashes and anyone who faints or collapses by
themselves; give them an explicit "look" only when they should look somewhere else. A "reveal" line gets a slow push-in.
ACTING: whenever the narrator describes an action, a character or object PERFORMS it: anticipation (expr/look first), the action
(gesture + prop beat or item), contact, and a visible result (dust, splash, a broken prop, a reaction). Eyes look at what matters
("look": "@prop" or the other person). Camera zooms, pushes and sliding people across the floor ("slide_to") are NOT acting:
every narration line needs a gesture, a one-shot "do", a "hold", an item, a prop beat, a walk/run/hop or an effect.
MATCH THE VERB: when the narrator says a physical verb, use the body action that IS that verb, put the object in the
shot's "things" and keep it and the hands in frame (cam "on": [the person, "@thing"]). Place it BEFORE the line with
"wait": false so it plays while the words are spoken. Heavy things (stone, chest_box, log) take longer and strain; light
ones (bucket, suitcase, stone_small) are quick. Examples (ids are placeholders):
  "they heave it up" / "lift" / "hoist"   -> {{"type":"action","who":"ian","do":"lift","thing":"stone","wait":false}}
  "carry it to the car"                   -> after a lift: {{"type":"action","who":"ian","do":"walk_to","to":0.8}} (becomes a heavy carry)
  "drag it out" / "haul"                  -> {{"type":"action","who":"gavin","do":"drag_to","thing":"stone","to":0.2,"wait":false}}
  "yank" / "pull" / "tug"                 -> {{"type":"action","who":"gavin","do":"pull","thing":"crate","to":0.4}}
  "set it down" / "put it on the altar"   -> {{"type":"action","who":"ian","do":"put_down","thing":"stone","air":90}}
  "it slips" / "drops it"                 -> {{"type":"action","who":"ian","do":"drop","thing":"stone"}} (+ react: startle)
  "reach for" / "grab"                    -> {{"type":"action","who":"kay","do":"reach","thing":"suitcase"}}
  "sneak" / "creep" / "tiptoe"            -> {{"type":"action","who":"ian","do":"sneak_to","to":0.6,"wait":false}}
  "trips" / "staggers"                    -> {{"type":"action","who":"alan","do":"stumble"}}
  "jumps back" / "is startled"            -> {{"type":"action","who":"alan","do":"startle"}}
  "braces" / "digs in" / "holds the door" -> {{"type":"action","who":"alan","do":"brace","dur":2.0,"wait":false}}
  "peeks" / "looks around the corner"     -> {{"type":"action","who":"kay","do":"peek"}}
  "phew" / "relieved"                     -> {{"type":"action","who":"ian","do":"relief"}} or do "wipe_brow"
  "whispers to" / "leans in"              -> {{"type":"action","who":"kay","do":"lean_close"}} next to the other person
Never show a verb the history does not support; staged actions go in "reconstructed".
FRAMING: vertical phone screen. The important person, face, hand or object is big enough to read at once; little empty sky or
floor. Mix establishing (wide), medium, close-up and object shots ("on": ["@prop"]); change the shot when the information changes
(a new shot, not just a zoom), and never use the same framing more than three shots in a row. Give each action time to read.
SHOTS (2026-11-30): a WIDE shot establishes the place (zoom 0.9-1.1); a CLOSE-UP shows the important detail ("frame": "thing"
or "on": ["@prop"], zoom 1.7-2.2); a REACTION shot (a "face" close-up, "shocked"/"jaw_drop"/"laugh") when it adds humour or
lands the story; a CUTAWAY (a close shot of the mechanism alone) or a "versus" when it makes the explanation easier to see.
When an OBJECT explains the story, it gets MOST OF THE FRAME (cam "on": ["@press"], zoom 1.5-2.0) with the person at the edge.
CUT ON ACTION: start a new shot at each new action or new piece of information, never in the middle of one. Shots are short
(about 2-3 s; never one unchanged picture for more than about 4 s); the reveal shot is the longest. THE FIRST 10 SECONDS are
the fastest: a new picture about every second (a new shot, a close-up of the object, a reaction face or a camera cut-in).
CAPTIONS: they are cut into 2-4 word phrases automatically and timed to the voice. Mark at most 1-2 "key" words per line.
ENDING: the last line pays off "question" (see "payoff"): a reveal, consequence or callback to the opening. At most one short
follow line, no closing card (a small logo appears by itself).
LOOP: when it fits naturally, word the last line so it flows straight back into line 1 (people who watch again count twice),
e.g. last line "...and it all started with" + line 1 "A bakery left its oven on." Never force it and never sacrifice accuracy.
PARTS: if the event is too big to tell well in one minute, set "part": 1, tell the first half as a full mini-story that ends on
a true, open question or turn, and say what comes next in "next_part"; the last line teases part 2 ("Part 2 shows what they
found."). Use part 1 at most for one event in four. A part 2 opens with a one-line recap and still makes sense on its own.
COMMENTS: "end_question" and "comment_question" ask something viewers can answer from their own opinion ("Would you have...?",
"Which was the worse idea?"), never a fact quiz and never "like and subscribe".
TITLES: three accurate options that state the most interesting question, conflict or surprising detail, never vague and never
misleading. Weak: "Twelve Seconds". Strong: "The First Flight Lasted Just 12 Seconds". Weak: "First Voyage Around the World".
Strong: "Magellan Didn't Survive the Voyage Around the World". Weak: "The Great Fire of London". Strong: "One Bakery Fire Burned
13,000 Houses". Name the subject AND leave a question open in the viewer's head (what jar? why did it fail?): "The Ancient Jar
That Warned an Empire" beats "The Science Behind Ancient Jars". Lead with the surprising angle, not the textbook event name
("Napoleon Wasn't Short. A Cartoonist Made Him Tiny" beat "Magna Carta Failed in Ten Weeks"). yt_title is the strongest
one, copied exactly.
SERIES: put the episode in a series when it honestly fits (the event's "series" is a suggestion); it must still work on its own.
ACCURACY: every claim in "facts", with "sources". Sources are museums, archives, universities, encyclopedias, government or
scholarly pages, never a YouTube/TikTok video or another creator's channel (their storytelling is a model, not proof). Never invent
quotations, thoughts or dramatic incidents and present them as fact; list staged details in "reconstructed". Write numbers in
"text" as words (the voice reads them) and as digits in "caption".
Family-friendly: show battles, disasters and deaths with respect and without gore (smoke, ruins, sad faces). No real modern brands."""

SYSTEM = ("You are the head writer and animation director of TINY HISTORY, a daily animated history short (YouTube Shorts, TikTok). "
          "Each episode is an engaging animated story about one real event: a central question, people who want something, what goes "
          "wrong, and what happens because of it. A narrator tells it in plain words; cartoon people act it out silently, physically "
          "doing what the narrator describes. Every fact must be true and sourced; staged details are listed as reconstructed. "
          "Answer with ONE JSON object only.")

# ---------------------------------------------------------------- made-up weird stories (2026-12-14)
# Joey: "random weird stories", "they don't need to be true", "nothing with history". [show] kind = "fiction" in config.toml.
# The animation rules above stay; only the parts about real history, facts and sources are swapped for the fiction
# versions below (tests/test_fiction.py checks every swap still finds its text).
SYSTEM_FICTION = ("You are the head writer and animation director of __NAME__, a daily animated short (YouTube Shorts) that "
                  "tells ONE made-up weird story. Each episode: an ordinary person meets one impossible or very strange thing, it "
                  "gets stranger, and a twist ending pays off the first line. A narrator tells it in plain words; cartoon people "
                  "act it out silently, physically doing what the narrator describes. It is fiction: invented people only, never "
                  "a real person, never real history, never presented as true. Answer with ONE JSON object only.")

FICTION_SWAPS = [   # (old text in FORMAT, fiction text)
    ('"title": "short title", "event": "name of the event", "date": "when", "place": "where",',
     '"title": "short title", "event": "the story\'s name", "date": "when it happens, made up and vague (\'one foggy '
     'Tuesday\', \'last winter\') or \'\'", "place": "where it happens (a kind of place, never a real address)",'),
    ('"hooks": ["five different possible opening lines, each true and checkable"],', '"hooks": ["five different possible opening lines"],'),
    ('"hook_reason": "why it is the strongest accurate one",', '"hook_reason": "why it is the strongest one",'),
    ("e.g. 'A COIN FLIP FOR HISTORY'", "e.g. 'HIS SHADOW LEFT FIRST'"),
    ('"title_options": ["exactly three accurate title options, 4-9 words, max 55 characters each"],',
     '"title_options": ["exactly three title options, 4-9 words, max 55 characters each"],'),
    (' "facts": ["every factual claim the narration makes, one per item, precise"],',
     ' "facts": ["the story\'s key details, one per item: the weird thing, each escalation, the twist (5-10 items)"],'),
    (' "sources": [{"claim": "...", "source": "a reliable source (museum, national park service, encyclopedia, university, '
     'primary document)", "url": "..."}],', ' "sources": [] (a made-up story has no sources),'),
    (' "reconstructed": ["what is staged for the animation and not documented (who held what, gestures, exact positions)"],',
     ' "reconstructed": [],'),
    (' "era": one of ["ancient", "medieval", "early-modern", "modern"] (ancient = before AD 500, medieval = 500-1500, '
     'early-modern = 1500-1800),', ' "era": "modern" (always: the stories happen in today\'s world),'),
    ('Dress people as close to the real period as these options allow.',
     'Dress people for today\'s world (suit, overalls, apron, dress, coat, cap, hardhat; spacesuit in space; nightgown in '
     'bed). Never togas, armor, crowns, pharaohs or other history costumes unless the story is a fairy tale.'),
    ('"label": {"text": "Pudding Lane", "sub": "2 September 1666"}   date and place, shown briefly over the action',
     '"label": {"text": "3:00 A.M.", "sub": "Day 4"}   a short time or place label, only when it helps (never a real date or year)'),
    ('(only for real photographs)', '(a snapshot moment)'),
    ('ONLY WHEN THE MAP IS THE STORY (Joey: "not every post, only when it\'s needed"):',
     'NEVER for the made-up stories (no atlas scenes at all); kept here only for the older show:'),
    ('(when the history has one, a second complication after the first fix)',
     '(when the story has one, a second complication after the first fix)'),
    ('The asked line and the answer line must both be true; never ask a guess the story does not answer.',
     'The answer must come later in the story; never ask a guess the story does not answer.'),
    ('pick the strongest TRUE one;', 'pick the strongest one;'),
    ('Center the episode on ONE verified question', 'Center the episode on ONE question'),
    ('Never show a verb the history does not support; staged actions go in "reconstructed".', ''),
    ('Never force it and never sacrifice accuracy.', 'Never force it.'),
    ('a true, open question or turn', 'an open question or turn'),
    ('(the event\'s "series" is a suggestion)', '(the idea\'s "series" is a suggestion)'),
    ('Family-friendly: show battles, disasters and deaths with respect and without gore (smoke, ruins, sad faces). '
     'No real modern brands.',
     'Family-friendly: no gore, no weapons used on people, no real-world horror; spooky is fine, cruel is not.'),
]
FICTION_BLOCKS = [   # (first words, last words, fiction text): the whole paragraph from start to end is replaced
    ('SHAPE (2026-11-30, explainer style):', 'before the next line.',
     'SHAPE (made-up weird stories): open in the first second on the WEIRDEST THING THE VIEWER CAN SEE, already happening. '
     'Ask ONE question (in "question", and out loud early: "So where was the line going?"). Each beat makes it STRANGER; '
     'someone tries to fix or explain it. Then THE TWIST answers the question in a way nobody saw coming but that makes sense '
     'looking back (plant one small clue early). Give the twist line tone "reveal" with a "stress" on the word that makes it '
     'click, and HOLD THE REVEAL: a "pause" of 1.0-1.6 s (or "gap") right after it, on a close-up of the result, before the '
     'last line.'),
    ('FACTS (Joey 2026-11-29:', 'At least 10 items in "facts", every one checkable and sourced.',
     'DETAILS: weird stories live on SPECIFIC details. Most lines carry one concrete thing: a number ("forty-two doors"), a '
     'first name, a time ("at three in the morning"), an object, or a comparison everyone can picture ("as tall as the church"). '
     'Prefer one vivid exact detail over a vague summary ("the bread lifted the bakery four feet off the ground" beats "the '
     'bread got big"). Put the story\'s key details in "facts" (5-10 items).'),
    ('VIEWS PLAYBOOK (2026-12-08,', 'if they would say "Oh, okay", find another.',
     'VIEWS PLAYBOOK (2026-12-08, from YouTube Shorts research; kept for the made-up stories):\n'
     '- MAKE THEM SAY "WAIT, WHAT?". Line 1 is a strange, specific, impossible-sounding situation the viewer can SEE. '
     'Friend test: if a friend would say "Wait, what? Then what?", it is the right opening; if they would say "Oh, okay", '
     'find a stranger one.'),
    ('FUN: when the event allows it', 'leave "comic_beat" empty.',
     'FUN: one light comic moment in every story unless it is a sad one: an exaggerated cartoon reaction (jaw drops, someone '
     'falls over, a hat flies off), shown physically. Never cruel; for a sad story leave "comic_beat" empty.'),
    ('PLACE AND BODY (2026-12-01): pick the "far" town', '"city_old" (other old towns).',
     'PLACE AND BODY (2026-12-01): pick the "far" that fits: "city_modern" for a city or office story, "hills", "forest", '
     '"mountains" or "sea" for the countryside, "city_old"/"city_timber"/"city_italian" for a cosy old-fashioned small town.'),
    ('TITLES: three accurate options', 'yt_title is the strongest\none, copied exactly.',
     'TITLES: three options that state the weirdest thing in the story and leave a question open in the viewer\'s head. '
     'Weak: "A Strange Day". Strong: "His Shadow Left for Work Without Him". Weak: "The Bakery". Strong: "The Bread Rose Until '
     'It Lifted the Bakery". Never claim it is true, real, news or "based on a true story". yt_title is the strongest one, '
     'copied exactly.'),
    ('ACCURACY: every claim in "facts", with "sources".', 'as digits in "caption".',
     'MADE-UP, NOT HISTORY: the story is invented. Invented characters with ordinary first names; never a real person (no '
     'celebrities, politicians, streamers, YouTubers or historical figures), never a real historical event, no real dates or '
     'years, no real brands or companies. Never present it as true ("true story", "this really happened", "scientists '
     'found"). Write numbers in "text" as words (the voice reads them) and as digits in "caption" (big amounts and '
     'counts: "$90,000", "40 minutes"; but "one" and "a" stay words: "One goose", never "1 goose").'),
]


def fictionize(text: str) -> str:
    """The FORMAT rules with the history parts swapped for the made-up-story versions."""
    for old, new in FICTION_SWAPS:
        text = text.replace(old, new)
    for start, end, new in FICTION_BLOCKS:
        i = text.find(start)
        j = text.find(end, i) if i >= 0 else -1
        if i >= 0 and j >= 0:
            text = text[:i] + new + text[j + len(end):]
    return text


def system_prompt(cfg: dict | None = None) -> str:
    return SYSTEM_FICTION.replace("__NAME__", show.name(cfg)) if show.fiction(cfg) else SYSTEM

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
                    "thoughts. Minor simplification is fine. In 'sources' give the reliable source (and URL) you used for each important claim. "
                    "Reliable means museums, archives, universities, encyclopedias, government or scholarly pages: a YouTube or TikTok video "
                    "or another creator's channel is never proof that a claim is true.")

# sources that are never evidence (2026-11-29 brief: "Do not treat another creator's video as proof")
UNRELIABLE_SOURCES = re.compile(r"youtube\.com|youtu\.be|tiktok\.com|instagram\.com|facebook\.com|reddit\.com|x\.com/|twitter\.com|"
                                r"\bhistorically\b|simple history|oversimplified|\bkings and generals\b", re.I)
PHYSICAL_BEATS = {"item", "prop", "effect", "photo", "compare", "shake"}


def series_list() -> list[dict]:
    f = (show.FICTION_DIR if show.fiction() else paths.SERIES) / "series.json"
    return (paths.read_json(f, {}) or {}).get("series") or [{"id": "standalone", "name": ""}]


def series_name(sid: str | None) -> str:
    return next((s.get("name", "") for s in series_list() if s.get("id") == sid), "")


def voice_acting_example() -> str:
    """Shots from the 2026-11-29 preview (Stone of Destiny). The approved pilot predates the narrator's tones and the body
    acting, so this shows the writer how tone, stress, flow, things, lift/pull and close-ups are used."""
    ex = paths.read_json(paths.ROOT / "pilots" / "stone-1950-script.json", {}) or {}
    shots = ex.get("shots") or []
    if not shots:
        return ""
    return ("EXAMPLE OF THE NARRATOR'S DELIVERY AND BODY ACTING (shots from another preview; copy how it uses tone, stress, flow, "
            "pause_before, things, lift/pull/brace and frame close-ups, not its topic):\n" + json.dumps(shots, ensure_ascii=False))


# Joey 2026-11-30: "I want them long but maybe a few can be short till we can see what one does better" (toon/lengthtest.py)
LENGTH_TEXT = {
    "long": "LENGTH: this is a LONG episode: aim for 61-72 seconds: 11-16 narration lines, 145-170 words. Fill the minute with "
            "MORE STORY (a second complication, a consequence, a surprising detail, a comparison), never with filler or slow talk.",
    "short": "LENGTH: this is a SHORT episode: aim for 35-45 seconds: 10-18 short narration lines, 95-120 words. Short and tight: "
             "cut background, keep the question, the problem and the answer you can SEE.",
}
# Joey 2026-12-10: views fell once episodes ran 63-84 s, so every episode is SHORT now ([writer] short_every = 1).
# Shorts of 75-115 words came out 41-52 s (the voice says about 2.1 narration words a second), so 65-85 words = 35-45 s.
# 2026-12-16: voice 1 (Qwen, Joey's pick) reads about 2.75 words a second, so 66 words came out 24 s (the shrimp test;
# Joey had said the Shorts were "too short"): a short is 95-115 words now.
# 2026-12-19: voice 1 got faster (1.3x sped-up sample at speed 1.13): about 3.15 words a second counting pauses and the
# end hold (goose tests: 117 words = 37.3 s, 110 words = 34.7 s), so 95-115 words made 30-36 s. A short is 115-135 now.
WORDS_PER_SEC = 3.15
WORDS_FOR = {"long": (140, 185, "145-170", "61-72 s"), "short": (108, 142, "115-135", "35-45 s")}


def format_text(length: str = "long", fiction: bool | None = None) -> str:
    opts = ", ".join(f'"{s["id"]}"' + (f' ({s["name"]}: {s.get("for", "")})' if s.get("name") else " (none fits)") for s in series_list())
    text = FORMAT.replace("__SERIES__", "[" + opts + "]").replace("__LENGTH__", LENGTH_TEXT.get(length, LENGTH_TEXT["long"]))
    return fictionize(text) if (show.fiction() if fiction is None else fiction) else text


def _line_is_acted(shot: dict, bi: int) -> bool:
    """Does something physical happen while narration beat `bi` of `shot` is spoken (or right before it)?"""
    beats = shot.get("beats") or []
    b = beats[bi]
    for r in b.get("react") or []:
        if isinstance(r, dict) and (r.get("gesture") not in (None, "rest") or r.get("do") or r.get("hold") is not None):
            return True
    for nb in beats[max(0, bi - 1): bi + 2]:                        # the beat before (it leads into the line) and after (wait: false)
        if not isinstance(nb, dict) or nb is b:
            continue
        if nb.get("type") in PHYSICAL_BEATS or (nb.get("type") == "action" and nb.get("do") != "slide_to"):
            return True
        if nb.get("type") == "pause" and any(isinstance(r, dict) and (r.get("gesture") or r.get("do")) for r in nb.get("react") or []):
            return True
    return False


def _framing(shot: dict) -> str:
    """The shot's size; 'mixed' when a beat's camera cuts to another size inside the shot."""
    sizes = {_cam_size(shot.get("cam") or {})} | {_cam_size(b["cam"]) for b in shot.get("beats") or []
                                                  if isinstance(b, dict) and isinstance(b.get("cam"), dict)}
    sizes.discard("auto") if len(sizes) > 1 else None
    return sizes.pop() if len(sizes) == 1 else "mixed"


def _cam_size(cam: dict) -> str:
    on = cam.get("on", "all")
    if isinstance(on, list) and any(str(w).startswith("@") for w in on) and float(cam.get("zoom") or 1.0) >= 1.3:
        return "object"
    if cam.get("zoom") is None:
        return "auto"                                                # fitted to who is on screen: size unknown here
    z = float(cam["zoom"])
    return "close" if z >= 1.7 else ("medium" if z >= 1.2 else "wide")


# narrated physical verbs -> the body actions that show them (2026-11-29: "match the action to what the narrator says")
VERB_ACTIONS = [
    (re.compile(r"\b(lift|lifts|lifted|heave|heaves|heaved|hoist|hoists|hoisted|pick(?:s|ed)? up)\b", re.I), {"lift", "pull"}),
    (re.compile(r"\b(drag|drags|dragged|haul|hauls|hauled)\b", re.I), {"drag_to", "pull"}),
    (re.compile(r"\b(pull|pulls|pulled|yank|yanks|yanked|tug|tugs|tugged)\b", re.I), {"pull", "drag_to"}),
    (re.compile(r"\b(carr(?:y|ies|ied)|lug|lugs|lugged)\b", re.I), {"lift", "walk_to", "run_to", "drag_to"}),
    (re.compile(r"\b(drop|drops|dropped|slip|slips|slipped)\b", re.I), {"drop"}),
    (re.compile(r"\b(set|sets|put|puts|place|places|placed|lower|lowers|lowered)\b[^.]{0,20}\b(down|on|onto)\b", re.I), {"put_down"}),
    (re.compile(r"\b(sneak|sneaks|snuck|creep|creeps|crept|tiptoe|tiptoes|tiptoed)\b", re.I), {"sneak_to"}),
    (re.compile(r"\b(trip|trips|tripped|stumble|stumbles|stumbled|stagger|staggers|staggered)\b", re.I), {"stumble"}),
    # 2026-12-19, the review: "Gordon ate the application, but no eating is visible", "no handshake is visible"
    # since 2026-12-19 only the 'eat' gesture counts: it puts the thing at the mouth and shrinks it ("a bit" is no bite)
    (re.compile(r"\b(ate|eats?|eating|gobble(?:s|d)?|swallow(?:s|ed)?)\b", re.I), {"eat"}),
    (re.compile(r"\b((?<!a )(?<!little )bit|bites?|biting|chomp(?:s|ed)?)\b", re.I), {"eat", "lean_close", "lean_in"}),
    (re.compile(r"\b(wrote|writes?|writing|signs?(?! up)|signed(?! up)|scribble(?:s|d)?)\b", re.I), {"write"}),
    (re.compile(r"\b(shook (?:my |his |her )?hands?|shakes? (?:my |his |her )?hands?|handshake)\b", re.I),
     {"hold_out", "reach"}),
    (re.compile(r"\b(jump(?:s|ed)?|leap(?:s|t|ed)?)\b", re.I), {"jump", "hop", "cheer_jump", "hop_to", "bounce"}),
    (re.compile(r"\b(faint(?:s|ed)?|passed out|collapse(?:s|d)?|fell over|falls over)\b", re.I),
     {"faint", "collapse", "stumble", "slump"}),
    (re.compile(r"\b(danc(?:e|es|ed|ing))\b", re.I), {"dance", "bounce", "spin"}),
    (re.compile(r"\b(point(?:s|ed)? at)\b", re.I), {"point", "point_up", "point_down"}),
    # 2026-12-19, the review: "I got a handshake and the door" - "the door action is not shown"
    (re.compile(r"\b(walk(?:s|ed)? out|storm(?:s|ed)? out|ran out(?! of)|kick(?:s|ed)? (?:me |him |her |them )?out|"
                r"(?:got|gets|showed|shown|gave) [^.]{0,25}\bthe door|left the (?:room|office|building|house|party))\b", re.I),
     {"exit", "run_to", "walk_to"}),
    (re.compile(r"\b(wave[sd]?|waving)\b", re.I), {"wave"}),
]


def verb_problems(shots: list) -> list[str]:
    """A narrated physical verb with no body action that shows it in the same shot."""
    out = []
    for si, sh in enumerate(shots):
        dos = set()
        moved = False                                          # an object that moves by itself shows it too (a plane's nose)
        for b in sh.get("beats") or []:
            if isinstance(b, dict):
                moved = moved or b.get("type") in ("prop", "thing")
                if b.get("type") == "action":
                    dos.add(b.get("do"))
                for r in [b] + list(b.get("react") or []):
                    if isinstance(r, dict) and r.get("do") and r is not b:
                        dos.add(r["do"])
                    if isinstance(r, dict) and r.get("gesture"):        # a gesture shows it too ('write', 'wave')
                        dos.add(r["gesture"])
        for b in sh.get("beats") or []:
            if isinstance(b, dict) and b.get("type") == "line":
                for pat, acts in VERB_ACTIONS:
                    m = pat.search(str(b.get("text", "")))
                    if m and not (dos & acts) and not (moved and not acts & {"sneak_to", "stumble"}):
                        if "exit" in acts:
                            out.append(f"shot {si + 1}: the narrator says '{m.group(0)}' but nobody leaves; add an \"action\" "
                                       "beat {\"type\": \"action\", \"who\": ..., \"do\": \"exit\", \"to\": \"left\"} "
                                       "right after that line")
                        else:
                            out.append(f"shot {si + 1}: the narrator says '{m.group(0)}' but nobody does it; add a react with "
                                       f"\"do\" or \"gesture\" {' or '.join(sorted(acts))} during that line (and \"hold\" "
                                       f"the thing: letter, book, cup...)")
                        break
    return out[:4]


SEAT_WORDS = re.compile(r"\b(chairs?|thrones?|(sat|sits|sit) down|took (my|his|her|their|the) seat)\b", re.I)


def seat_problems(shots: list) -> list[str]:
    """3D stories (2026-12-19: "He got the good chair" showed a goose standing): a seat in the words needs someone
    sitting on one in that shot."""
    out = []
    for si, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        seats = {p.get("id") for p in (sh.get("scene") or {}).get("props") or []
                 if isinstance(p, dict) and p.get("kind") in ("chair", "throne") and p.get("id")}
        seated = any(isinstance(p, dict) and p.get("ride") in seats for p in sh.get("place") or [])
        for b in sh.get("beats") or []:
            m = SEAT_WORDS.search(str(b.get("text", ""))) if isinstance(b, dict) and b.get("type") == "line" else None
            if m and not seated:
                out.append(f"shot {si + 1}: the narrator says '{m.group(0)}' but nobody sits: add a \"chair\" (or "
                           "\"throne\") prop with an \"id\" and give that person \"ride\": the id in \"place\"")
                break
    return out[:3]


def delivery_problems(shots: list) -> list[str]:
    """Flat narration: lines without a tone, or the same tone three times running."""
    tones = [b.get("tone") for sh in shots for b in sh.get("beats") or [] if isinstance(b, dict) and b.get("type") == "line"]
    out = []
    if tones and sum(1 for t in tones if t) < len(tones) * 0.8:
        out.append("give every narration line a 'tone' (hook, quick, tense, reveal, wry, warm, curious, excited, calm)")
    for i in range(len(tones) - 2):
        if tones[i] and tones[i] == tones[i + 1] == tones[i + 2]:
            out.append(f"lines {i + 1}-{i + 3} all have tone '{tones[i]}': vary the delivery like a storyteller")
            break
    return out


CONCRETE = re.compile(r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|"
                      r"hundred|thousand|million|half|first|last|only)\b|\b[A-Z][a-z]{2,}", re.M)


def fact_problems(script: dict) -> list[str]:
    """Too few facts, or too many lines with nothing concrete in them (Joey 2026-11-29: "more facts")."""
    out = []
    fiction = show.episode_kind(script) == "fiction"
    facts = [f for f in script.get("facts") or [] if str(f).strip()]
    if len(facts) < 10 and not fiction:                # a made-up story has no facts to count (2026-12-14)
        out.append(f"only {len(facts)} items in 'facts': weave in more true, specific, surprising details (at least 10)")
    lines = [str(b.get("text", "")) for sh in script.get("shots") or [] if isinstance(sh, dict)
             for b in sh.get("beats") or [] if isinstance(b, dict) and b.get("type") == "line"]
    # a capital at the start of a sentence is not a name: look past the first word of each sentence
    vague = [t for t in lines if not CONCRETE.search(re.sub(r"(^|[.!?]\s+)\w+", " ", t))]
    if lines and len(vague) > len(lines) * 0.5:
        out.append(f"{len(vague)} of {len(lines)} lines have no concrete detail (number, name, date, object, comparison), e.g. '"
                   + vague[0][:50] + "': give most lines one specific " + ("detail" if fiction else "true fact"))
    return out


def pronounce_problems(script: dict) -> list[str]:
    """Rare names and foreign words in the narration that have no respelling in "pronounce" (2026-12-03, Joey: "I want it
    to pronounce all the words right"). Rare = the speech recogniser's vocabulary splits it into 3+ pieces."""
    from . import audio
    have = {str(k).lower() for k in (script.get("pronounce") or {})}
    words = []
    for sh in script.get("shots") or []:
        for b in sh.get("beats") or []:
            if isinstance(b, dict) and b.get("type") == "line":
                words += re.findall(r"[A-Za-zÀ-ɏ][A-Za-zÀ-ɏ'-]{3,}", str(b.get("text", "")))
    parts = []
    for w in words:
        w = re.sub(r"'s?$", "", w)
        parts += [x for x in w.split("-") if len(x) >= 4]
    missing = []
    for w in dict.fromkeys(parts):
        if w.lower() in have or any(w.lower() in k.split() for k in have):
            continue
        need = 3 if w[0].isupper() else 4                 # names: 3+ pieces; lower-case words only when very rare
        if not w.isascii() or audio.word_pieces(w) >= need:
            missing.append(w)
    if not missing:
        return []
    return ["give these rare names/words a respelling in 'pronounce' (small letters, hyphens between syllables, e.g. "
            "Tenochtitlan -> teh-notch-teet-lahn): " + ", ".join(missing[:12])]


def craft_problems(script: dict) -> list[str]:
    """The storytelling standard (Joey's brief, 2026-11-29). Sent back to the writer for a correction; if some remain after
    the last try the episode is still made, and they are listed in its quality report (never a reason to post nothing)."""
    errs = []
    story = script.get("story") if isinstance(script.get("story"), dict) else {}
    missing = [k for k in ("want", "problem", "attempt", "turn", "result") if not str(story.get(k, "")).strip()]
    if missing:
        errs.append("fill 'story' (want, problem, attempt, turn, result); missing: " + ", ".join(missing))
    if not str(script.get("payoff", "")).strip():
        errs.append("add 'payoff': how the last line answers the opening question")
    opts = [str(o).strip() for o in script.get("title_options") or [] if str(o).strip()]
    if len(opts) != 3:
        errs.append("give exactly three 'title_options'")
    yt = str(script.get("yt_title", "")).strip()
    if yt and opts and yt not in opts:
        errs.append("'yt_title' must be one of the three title_options, copied exactly")
    if yt and len(yt.split()) < 4:
        errs.append(f"the title '{yt}' is too vague: say the surprising detail or conflict in 4-9 words")
    if len(yt) > 60:
        errs.append("'yt_title' is longer than 55 characters")
    ids = {s["id"] for s in series_list()}
    if script.get("series") not in ids:
        errs.append(f"'series' must be one of {sorted(ids)}")
    for x in script.get("sources") or []:
        txt = json.dumps(x, ensure_ascii=False) if isinstance(x, dict) else str(x)
        if UNRELIABLE_SOURCES.search(txt):
            errs.append(f"replace the source {txt[:80]}: videos and other creators' channels are not proof; cite a museum, archive, "
                        "encyclopedia or scholarly page")
    shots = [sh for sh in script.get("shots") or [] if isinstance(sh, dict)]
    for si, sh in enumerate(shots):
        if isinstance(sh.get("scene"), dict) and sh["scene"].get("type") == "title":
            errs.append(f"shot {si + 1} '{sh.get('id')}': no date or title cards anywhere; show the action and put the date in a 'label'")
    # every narration line is performed, not just narrated over a still picture
    unacted, first_acted = [], None
    li = 0
    for si, sh in enumerate(shots):
        screen = isinstance(sh.get("scene"), dict) and sh["scene"].get("type") in ("map", "title")
        for bi, b in enumerate(sh.get("beats") or []):
            if isinstance(b, dict) and b.get("type") == "line":
                li += 1
                acted = screen or _line_is_acted(sh, bi)
                if li == 1:
                    early_react = any(isinstance(r, dict) and float(r.get("at", 0) or 0) <= 0.35 and
                                      (r.get("gesture") not in (None, "rest") or r.get("do") or r.get("hold") is not None)
                                      for r in b.get("react") or [])
                    lead_in = any(isinstance(x, dict) and x.get("type") in ("prop", "item", "action", "effect")
                                  for x in (sh.get("beats") or [])[:bi + 2])
                    first_acted = not screen and (early_react or lead_in)
                if not acted:
                    unacted.append(f"line {li} ('{str(b.get('text', ''))[:40]}')")
    errs += verb_problems(shots) + delivery_problems(shots) + fact_problems(script)
    errs += moment_problems(script, li)
    errs += pronounce_problems(script)
    if first_acted is False:
        errs.append("the first second must show action: in shot 1, a prop beat, item or action before line 1, or a react with a "
                    "gesture/do at 'at' <= 0.3, performing what line 1 says")
    if unacted and len(unacted) > max(1, li // 5):
        errs.append("nobody physically does anything during " + "; ".join(unacted[:6]) +
                    ": add a gesture, do, hold, item, prop beat, walk or effect that performs what the narrator says")
    # framing mix
    frames = [_framing(sh) for sh in shots if not (isinstance(sh.get("scene"), dict) and sh["scene"].get("type") == "map")]
    if frames and not any(f in ("close", "object", "auto", "mixed") for f in frames):
        errs.append("no close-up or object shot: show a face, hand or the key object big at least once")
    run = 1
    for a, b in zip(frames, frames[1:]):
        run = run + 1 if a == b and a not in ("auto", "mixed") else 1
        if run > 3:
            errs.append(f"four or more {a} shots in a row: mix wide, medium, close-up and object shots")
            break
    return errs


def moment_problems(script: dict, n_lines: int) -> list[str]:
    """The guess, the owl and the big faces (2026-11-29). Sent back once like the other craft points."""
    errs = []
    g = script.get("guess")
    if isinstance(g, dict) and g:
        try:
            a, b = int(g.get("line")), int(g.get("answer_line"))
            if not (1 <= a < b <= n_lines):
                errs.append(f"'guess': line {a} must come before answer_line {b}, both between 1 and {n_lines}")
        except (TypeError, ValueError):
            errs.append("'guess' needs whole numbers for 'line' and 'answer_line'")
        if not str(g.get("text") or "").strip() or len(str(g.get("text"))) > 26:
            errs.append("'guess' needs 'text': 2-4 big words, at most 26 characters")
    elif g is None:
        errs.append("add 'guess' (or {} when there is honestly nothing to guess)")
    m = script.get("mascot")
    if not isinstance(m, dict) or not m:
        errs.append("add 'mascot': {\"line\": n, \"mood\": gasp|laugh|think|wow} for the biggest moment")
    else:
        try:
            if not (2 <= int(m.get("line")) <= n_lines):
                errs.append(f"'mascot' line must be between 2 and {n_lines}")
        except (TypeError, ValueError):
            errs.append("'mascot' needs a whole number 'line'")
    big = {"shocked", "jaw_drop", "laugh", "scared", "surprised", "angry", "excited", "awe"}
    used = set()
    for sh in script.get("shots") or []:
        for b in (sh.get("beats") or []) if isinstance(sh, dict) else []:
            for r in (b.get("react") or []) if isinstance(b, dict) else []:
                if isinstance(r, dict) and r.get("expr"):
                    used.add(r["expr"])
            for pl in (sh.get("place") or []):
                if isinstance(pl, dict) and pl.get("expr"):
                    used.add(pl["expr"])
    if n_lines >= 6 and not used & big:
        errs.append("no big cartoon face anywhere: at the twist give someone 'shocked' or 'jaw_drop' (see FACES)")
    return errs




def too_long(script: dict) -> int:
    """The narration's word count when it is over the length's limit (0 when it fits)."""
    if not isinstance(script, dict):
        return 0
    n = sum(len(str(b.get("text", "")).split()) for sh in script.get("shots") or [] if isinstance(sh, dict)
            for b in sh.get("beats") or [] if isinstance(b, dict) and b.get("type") == "line")
    return n if n > WORDS_FOR.get(script.get("length", "long"), WORDS_FOR["long"])[1] else 0


def pace_problems(script: dict) -> list[str]:
    """Length and re-hooks (Joey's request 2026-11-29, from a video on viral animated Shorts: about-a-minute Shorts beat
    30-second ones, and the viewer gets a new reason to stay about every 10 seconds). Sent back once like craft_problems."""
    lines = [b for sh in script.get("shots") or [] if isinstance(sh, dict) for b in sh.get("beats") or []
             if isinstance(b, dict) and b.get("type") == "line"]
    if not lines:
        return []
    words = [len(str(b.get("text", "")).split()) for b in lines]
    errs = []
    lo, hi, aim, secs = WORDS_FOR.get(script.get("length", "long"), WORDS_FOR["long"])   # long unless it is a short test
    if sum(words) < lo:
        errs.append(f"the narration is {sum(words)} words (about {sum(words) / WORDS_PER_SEC:.0f} s): aim for {aim} words ({secs}): "
                    "tell more of the story (a second complication, a consequence, a surprising detail), never filler")
    elif sum(words) > hi:
        errs.append(f"the narration is {sum(words)} words (about {sum(words) / WORDS_PER_SEC:.0f} s): keep it to {aim} ({secs}): "
                    "cut background, keep the question, the problem and the demonstrated answer")
    marks = sorted({int(x) for x in script.get("rehooks") or [] if str(x).strip().isdigit() and 1 <= int(x) <= len(lines)})
    if not marks:
        errs.append("add 'rehooks': the line numbers where a twist, surprising number or new question re-hooks the viewer "
                    "(about every 10 seconds)")
        return errs
    starts = [sum(words[:i]) for i in range(len(lines))] + [sum(words)]
    points = sorted({1, *marks})
    for a, b in zip(points, points[1:] + [len(lines) + 1]):
        if starts[b - 1] - starts[a - 1] > 35:
            errs.append(f"lines {a}-{b - 1} run {starts[b - 1] - starts[a - 1]} words (over 15 s) without a re-hook: "
                        "add a twist, surprising number or new question in between and list it in 'rehooks'")
            break
    return errs


def bible_text() -> str:
    f = (show.FICTION_DIR if show.fiction() else paths.SERIES) / "bible.md"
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
    if show.fiction():                                 # the true-history episodes say nothing about made-up stories
        mine = {str(n) for n in show.same_kind_numbers()}
        rows = [r for r in rows if str(r.get("episode", "")).strip() in mine]
        if not rows:
            return ("AUDIENCE DATA: none yet for the made-up stories (the older true-history episodes do not count). "
                    "Do not assume anything about what the audience likes; rely on craft.")
    if not rows:
        return "AUDIENCE DATA: none yet. Do not assume anything about what the audience likes; rely on craft."
    lines = ["AUDIENCE DATA (real numbers; youtube.csv is filled in automatically from YouTube through Buffer). Notice which "
             "openings, topics and titles got the most views per day online and lean towards what worked; ignore episodes "
             "younger than 2 days (their numbers are still growing):"]
    for r in rows[-20:]:
        lines.append(", ".join(f"{k}={v}" for k, v in r.items() if v))
    return "\n".join(lines)


def coach_text(number: int) -> str:
    """The Shorts Coach's current lessons (toon/coach.py, 2026-12-01). Never stops the writer if the file is damaged."""
    try:
        from . import coach
        return coach.prompt_text(number)
    except Exception:
        return ""


def continuity() -> dict:
    return paths.read_json(paths.SERIES / "continuity.json", None) or {"episodes": []}


def covered_text(c: dict) -> str:
    eps = c.get("episodes", [])
    if show.fiction():
        mine = [e for e in eps if show.episode_kind(e) == "fiction"]
        return "STORIES ALREADY TOLD (never reuse these premises or twists): " + (
            "; ".join(f"{e.get('title') or e.get('event')}: {e.get('logline') or e.get('summary') or ''}".strip() for e in mine) or "none")
    return "EVENTS ALREADY COVERED (do not repeat): " + ("; ".join(f"{e.get('event') or e.get('title')} ({e.get('date', '')})" for e in eps) or "none")


ANNIV_BEFORE = 3   # an anniversary up to this many days BEFORE the posting day still counts ("this week in history")
ANNIV_AFTER = 7    # ... and up to this many days after it (was: 0-6 days after only, until 2026-11-29)


def next_idea(c: dict, post_day: dt.date | None = None) -> dict | None:
    """The next unused event. One whose anniversary falls in the week the episode will be posted goes first;
    otherwise the backlog order (best-known topics are at the top)."""
    used = {e.get("idea") for e in c.get("episodes", [])} | {(paths.read_json(p, {}) or {}).get("idea") for p in paths.EPISODES.glob("ep*/script.json")}
    fiction = show.fiction()
    mine = [e for e in c.get("episodes", []) if show.episode_kind(e) == show.kind()]   # only this show's episodes (2026-12-14)
    only = {int(e.get("number", 0)) for e in mine}
    eps = sorted(mine, key=lambda e: e.get("number", 0))
    last = eps[-1] if eps else {}
    if last.get("part") == 1 and last.get("next_part") and f"{last.get('idea')}-part2" not in used:
        # a part 1 was just made: part 2 is next, so it posts right after it (added 2026-11-29)
        return {"id": f"{last.get('idea')}-part2", "event": last.get("event"), "date": last.get("date"), "place": last.get("place"),
                "series": last.get("series"), "part": 2,
                "angle": f"PART 2 of 2 (set \"part\": 2). Part 1 (\"{last.get('title')}\") told: {last.get('summary')}. "
                         f"Part 2 tells: {last['next_part']}"}
    from . import audience
    hit = audience.winner(c, only=only)
    if hit and fiction and f"sequel-ep{hit['number']}" not in used:
        return {"id": f"sequel-ep{hit['number']}", "series": hit.get("series"), "sequel_of": hit["number"],
                "angle": f"SEQUEL TO A HIT: episode {hit['number']} (\"{hit.get('title')}\") got {hit['views']} views, "
                         f"{hit['times']} times the channel average. INVENT a NEW made-up weird story that the same viewers will "
                         f"want next: the same series and the same kind of weirdness and twist, but a different premise and "
                         f"new characters. It must work on its own; the description may say 'If you liked {hit.get('title')}, "
                         f"you'll like this one'."}
    if hit and not fiction and f"sequel-ep{hit['number']}" not in used:
        # a clear hit gets a follow-up while the algorithm is still pushing it (added 2026-11-29)
        return {"id": f"sequel-ep{hit['number']}", "series": hit.get("series"), "sequel_of": hit["number"],
                "angle": f"SEQUEL TO A HIT: episode {hit['number']} (\"{hit.get('title')}\", about {hit.get('event')}) got "
                         f"{hit['views']} views, {hit['times']} times the channel average. Choose a DIFFERENT real event, not covered "
                         f"yet, that the same viewers will want next: the same series and the same kind of surprise. Put that event "
                         f"in \"event\", \"date\" and \"place\". It must work on its own; the description may say "
                         f"'If you liked {hit.get('event')}, you'll like this one'."}
    if fiction:                                      # made-up weird stories: the idea list, then brand-new inventions
        ideas = paths.read_json(show.FICTION_DIR / "ideas.json", []) or []
        free = audience.rank([i for i in ideas if i.get("id") not in used], c, only=only)
        if free:
            return free[0]
        k = len(mine) + 1
        while f"invented-{k}" in used:
            k += 1
        return {"id": f"invented-{k}", "series": "standalone",
                "angle": "INVENT a brand-new BRAIN-ROT premise (see the bible): one absurd, instantly clickable idea (an animal "
                         "with a human job, a thing acting ridiculous, the world glitching, a tiny thing going way too far), "
                         "fast escalation, a punchline twist. Pick a setting and a kind the stories already told have not used."}
    free = audience.rank([i for i in paths.read_json(paths.SERIES / "backlog.json", []) or [] if i.get("id") not in used], c)
    if post_day:
        near = []
        for idea in free:
            a = idea.get("anniversary")
            if a:
                try:
                    m, d = (int(x) for x in a.split("-"))
                    gaps = [(dt.date(post_day.year + k, m, d) - post_day).days for k in (-1, 0, 1)]
                except ValueError:
                    continue
                gaps = [g for g in gaps if -ANNIV_BEFORE <= g <= ANNIV_AFTER]
                gap = min(gaps, key=abs) if gaps else None
                if gap is not None:                  # a textbook event needs a much closer date to beat a strange story (2026-12-08)
                    near.append((abs(gap) + {"famous": 4, "strange": -1}.get(idea.get("pull"), 0), gap, idea))
        if near:                                     # the closest anniversary wins (a day after counts too: "this week in history")
            _, gap, idea = min(near, key=lambda x: x[0])
            when = "on the anniversary" if gap == 0 else (f"{gap} day(s) before the anniversary" if gap > 0 else f"{-gap} day(s) after the anniversary")
            return {**idea, "on_this_day": gap == 0,
                    "angle": idea.get("angle", "") + f" (it will be posted {when}, {idea['anniversary']}: say so in the last line or "
                                                      f"the label, e.g. 'This week in 1911...', and put it in a title option)"}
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


_STOP = set("a an the and or but so to of in on at for with is was are were be been it its he she they i me my you "
             "your his her their we our this that then now just one".split())


def trim_sound_words(script: dict, most: int = 3, same: int = 2) -> int:
    """Drops extra comic sound words ("pow") so a story has at most 3, none more than twice. The last line's stay (the
    punchline); extras go from the latest earlier line back. The move itself stays. Returns how many were dropped.
    2026-12-19: the writer kept 4 (SNAP!, HONK!, HONK!, HONK!) after its tries; an AI call for that is a waste."""
    if not isinstance(script, dict):
        return 0
    found = []                                              # (is in the last line, react dict) in story order
    lines = [b for sh in script.get("shots") or [] if isinstance(sh, dict) for b in sh.get("beats") or []
             if isinstance(b, dict) and b.get("type") == "line"]
    for i, b in enumerate(lines):
        for r in b.get("react") or []:
            if isinstance(r, dict) and isinstance(r.get("pow"), str) and r["pow"].strip():
                found.append((i == len(lines) - 1, r))
    dropped = 0

    def bad():
        ws = [pow_word(r["pow"]) for _, r in found if "pow" in r]
        return len(ws) > most or any(ws.count(w) > same for w in ws)
    for last, r in reversed(found):                        # earlier lines lose theirs first, latest first
        if not bad():
            break
        if last:
            continue
        ws = [pow_word(x["pow"]) for _, x in found if "pow" in x]
        if len(ws) > most or ws.count(pow_word(r["pow"])) > same:
            r.pop("pow")
            dropped += 1
    return dropped


def fiction_problems(script: dict, example: dict | None = None) -> list[str]:
    """Made-up brain-rot stories (2026-12-19, Joey: "more funny, more interactive, more engaging"): the viewer is asked
    something mid-story, the last lines ask a comment question, and nothing is copied from the writer's example."""
    lines = [str(b.get("text", "")) for sh in script.get("shots") or [] if isinstance(sh, dict)
             for b in sh.get("beats") or [] if isinstance(b, dict) and b.get("type") == "line"]
    if not lines:
        return []
    errs = []
    pows = [pow_word(r["pow"]) for sh in script.get("shots") or [] if isinstance(sh, dict)
            for b in sh.get("beats") or [] if isinstance(b, dict)
            for r in b.get("react") or [] if isinstance(r, dict) and isinstance(r.get("pow"), str) and r["pow"].strip()]
    if len(pows) > 3 or any(pows.count(w) > 2 for w in pows):      # 2026-12-19: three HONKs in one story wore thin
        errs.append(f"sound words {pows}: use at most 3 per story and never the same one more than twice; keep them "
                    "for the loudest, funniest acts")
    if not any("?" in t for t in lines[-2:]):
        errs.append("end on a question viewers answer in the comments (one of the last two lines, e.g. 'Would you take "
                    "the job?' or 'Team A or team B?'), never 'like and subscribe'")
    mid = lines[1:max(2, int(len(lines) * 0.75))]
    asks = lambda t: ("?" in t and re.search(r"\b(you|your|guess|who|which|would)\b", t, re.I)) or \
        re.search(r"(^|[.!?]\s+)(guess|take a guess|be honest)\b", t, re.I)       # 'Guess what I got.' asks too
    if not any(asks(t) for t in mid):
        errs.append("ask the viewer one short question in the middle ('Guess what he did.', 'Would you vote for him?') "
                    "and leave a pause after it")
    first = next((b for sh in script.get("shots") or [] if isinstance(sh, dict) for b in sh.get("beats") or []
                  if isinstance(b, dict) and b.get("type") == "line"), None)
    if first is not None and not any(isinstance(r, dict) and r.get("do") and float(r.get("at", 0) or 0) <= 0.2
                                     for r in first.get("react") or []):
        errs.append("the very first frame must show a move: give the first line a react with \"do\" (hop, bounce, spin, "
                    "startle, stumble, double_take...) at 0.0-0.2, not only a pose or a face")
    last = None                                     # 2026-12-19: the goose ending held one pose for its whole last line
    for sh in script.get("shots") or []:
        for b in (sh.get("beats") if isinstance(sh, dict) else None) or []:
            if isinstance(b, dict) and b.get("type") == "line":
                last = b
    if last is not None and last is not first:
        moves = [r for r in last.get("react") or [] if isinstance(r, dict) and (r.get("do") or r.get("gesture"))]
        if len({round(float(r.get("at", 0) or 0), 1) for r in moves}) < 2:
            errs.append("the last line must keep moving: give it at least two moves at different moments (e.g. a "
                        "gesture at 0.1 and a \"do\" at 0.6), not one pose held while the question is asked")
    words = lambda t: re.findall(r"[a-z']+", t.lower())
    ex = [str(b.get("text", "")) for sh in (example or {}).get("shots") or [] for b in sh.get("beats") or []
          if isinstance(b, dict) and b.get("type") == "line"]
    grams = set()
    for t in ex:
        w = words(t)
        grams |= {tuple(w[i:i + 3]) for i in range(len(w) - 2) if sum(x not in _STOP for x in w[i:i + 3]) >= 2}
    for t in lines:
        w = words(t)
        hit = next((g for g in (tuple(w[i:i + 3]) for i in range(len(w) - 2)) if g in grams), None)
        if hit:
            errs.append(f"'{t[:60]}' copies the example ('{' '.join(hit)}'): write your own line")
            break
    return errs


def framing3d_problems(script: dict) -> list[str]:
    """The 3D look (2026-12-19): a camera on 'all' must fit everyone whole, so people spread over the street became tiny
    on a phone (the review: 'the main person fills only 18% of the screen'). Open close, few wide shots."""
    errs, wide, first = [], [], None
    for sh in script.get("shots") or []:
        if not isinstance(sh, dict):
            continue
        cam = sh.get("cam") if isinstance(sh.get("cam"), dict) else {"on": "all"}
        xs = [float(p.get("x", 0.5)) for p in sh.get("place") or [] if isinstance(p, dict) and isinstance(p.get("x"), (int, float))]
        at = {p["who"]: float(p["x"]) for p in sh.get("place") or []
              if isinstance(p, dict) and p.get("who") and isinstance(p.get("x"), (int, float))}
        for b in sh.get("beats") or []:
            if not isinstance(b, dict) or b.get("type") != "line":
                continue
            if isinstance(b.get("cam"), dict):
                cam = b["cam"]
            is_all = cam.get("on") == "all" and len(xs) >= 2
            on = cam.get("on") if isinstance(cam.get("on"), list) else []
            ins = [at[w] for w in on if w in at]
            if len(ins) >= 2 and any(min(ins) < x_ < max(ins) for w, x_ in at.items() if w not in on):
                is_all = True                         # 2026-12-19: someone standing between them: the camera fits all three
                errs.append(f"'{str(b.get('text', ''))[:40]}': the camera is on {on} but someone stands between them, so "
                            "everyone is tiny: place the two next to each other or put the camera on one") if not any(
                    "stands between" in e for e in errs) else None
            if first is None:
                first = is_all and len(xs) >= 3
            if is_all:
                wide.append((str(b.get("text", ""))[:40], max(xs) - min(xs) if xs else 0.0))
    if first:
        errs.append("the first line shows everyone from far away: open close, with 'cam': {'on': [one or two people]} "
                    "and one of them already moving")
    if len(wide) > 2:
        errs.append(f"{len(wide)} lines show everyone ('on': 'all'), so everybody is tiny on a phone: keep at most two "
                    "and give the others 'cam': {'on': [one or two people]}")
    spread = [t for t, w in wide if w > 0.5]
    if spread:
        errs.append(f"in the wide shot of '{spread[0]}' people stand too far apart: place them within 0.45 of each other")
    return errs + seat_problems(script.get("shots") or [])


def story_problems(script: dict) -> list[str]:
    """What the new storytelling standard asks for beyond what the animator needs (2026-11-28)."""
    errs = []
    if not str(script.get("question", "")).strip():
        errs.append("add 'question': the one central question, problem or surprising detail")
    if len(str(script.get("end_question") or "")) > 28:
        errs.append("'end_question' must be at most 28 characters")
    if len([h for h in script.get("hooks") or [] if str(h).strip()]) < 5:
        errs.append("add 'hooks': five possible opening lines; line 1 is the strongest true one")
    if len(script.get("sources") or []) < 2 and show.episode_kind(script) != "fiction":   # made-up stories have none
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
    fiction = show.fiction(cfg)
    system = system_prompt(cfg)
    c = continuity()
    idea = next_idea(c, expected_post_day())
    if idea:
        idea = {k: v for k, v in idea.items() if k != "anniversary"}
    pilot = paths.read_json(paths.SERIES / "pilot.json", {})
    # 2026-12-17 (Joey: "make it more funny, more interactive, more engaging"): made-up stories copy a brain-rot example
    # (Kevin the shrimp mayor), not the old history pilot that pulled them toward a history-lesson tone
    fiction_example = paths.read_json(paths.SERIES / "fiction" / "example.json", {}) if fiction else {}
    from .lengthtest import mode_for
    length = mode_for(number, cfg)                                    # long, or a short for the long-vs-short test
    prompt = "\n\n".join([
        "SERIES BIBLE\n" + bible_text(),
        covered_text(c),
        feedback_summary(),
        coach_text(number),
        ("STORY TO TELL (a made-up story: build it from this idea; the twist idea is only a suggestion, a better twist wins): "
         + json.dumps(idea, ensure_ascii=False)) if fiction and idea else
        "EVENT TO TELL: " + (json.dumps(idea, ensure_ascii=False) if idea else "choose a famous, surprising real event not covered yet"),
        format_text(length, fiction),
        ("EXAMPLE OF A FINISHED SCRIPT (a brain-rot test episode Joey saw: copy its JSON format, pace, jokes per second, "
         "the question to the viewer, the callback and the comment question at the end, and its acting and framing; NEVER "
         "its premise, its names, its lines or its beats: no running to a meeting, no 'Huss' run, no 'I work for my "
         "... now' ending, no animal boss; invent your own gags):\n" + json.dumps(fiction_example, ensure_ascii=False)) if fiction_example else
        ("EXAMPLE OF A FINISHED SCRIPT (an older TRUE-HISTORY episode from this studio: copy its JSON format, storytelling, acting "
         "and framing, NOT its topic, its history costumes or its facts and sources; ours are made-up stories now):\n"
         if fiction else
         "EXAMPLE OF A FINISHED SCRIPT (the approved pilot; match its storytelling, acting and framing, not its topic):\n")
        + json.dumps(pilot, ensure_ascii=False),
        "" if fiction_example else voice_acting_example(),
        f"Write episode {number}.",
    ])
    feedback, problems, craft = "", [], []
    script = None
    for attempt in range(2):
        if not take_budget():
            raise WriterUnavailable("the daily limit of AI calls was reached")
        script = _call(["--tools", ""], system, prompt + feedback, cfg)
        tidy(script)                                                  # drop glances at nothing instead of failing
        if isinstance(script, dict):
            script["length"] = length
            script["kind"] = show.kind(cfg)                           # fiction (made-up story) or history
            if fiction:
                script["era"] = "modern"
        similar = None if (idea or {}).get("part") == 2 else too_similar(script, c)          # a part 2 shares its event
        problems = validate(script) + story_problems(script) + ([similar] if similar else [])
        craft = (craft_problems(script) + pace_problems(script)
                 + (fiction_problems(script, fiction_example) if fiction else [])
                 + (framing3d_problems(script) if str(cfg.get("video", {}).get("style", "")).lower() == "3d" else [])
                 ) if isinstance(script, dict) else []
        if not problems and not craft:
            break
        feedback = ("\n\nYOUR PREVIOUS SCRIPT:\n" + json.dumps(script, ensure_ascii=False)[:14000] +
                    "\n\nIT HAS THESE PROBLEMS. Return the corrected full script:\n- " + "\n- ".join(
                        sorted(problems + craft, key=lambda e: not e.startswith("the narration is"))[:18]))
    if problems:
        raise WriterUnavailable("the script still had problems after a correction: " + "; ".join(problems[:4]))
    over = too_long(script)
    if over and take_budget():
        # 2026-12-19: a test story came back at 133 words (about 55 s) after both tries and would have been made; Joey
        # wants 35-45 s (views fell on longer ones). One more call does only the cutting; kept if it is clean and shorter.
        lo, hi, aim, secs = WORDS_FOR.get(script.get("length", "long"), WORDS_FOR["long"])
        try:
            cut = _call(["--tools", ""], system, prompt + "\n\nYOUR SCRIPT:\n" + json.dumps(script, ensure_ascii=False)[:14000]
                        + f"\n\nIT IS {over} WORDS OF NARRATION: TOO LONG. Cut it to {aim} words ({secs}). Drop or merge the "
                        "weakest lines and background; keep the hook, the escalation, the question to the viewer, the payoff and "
                        "the comment question. Keep every remaining line's acting, cameras and props in step. Return the full "
                        "corrected script.", cfg)
            tidy(cut)
        except Exception:
            cut = None
        if isinstance(cut, dict):
            cut["length"], cut["kind"] = script["length"], script["kind"]
            if fiction:
                cut["era"] = "modern"
            hard = validate(cut) + story_problems(cut)
            if not hard and (too_long(cut) or 0) < over:
                script = cut
                craft = (craft_problems(script) + pace_problems(script)
                         + (fiction_problems(script, fiction_example) if fiction else [])
                         + (framing3d_problems(script) if str(cfg.get("video", {}).get("style", "")).lower() == "3d" else []))
    if fiction and trim_sound_words(script):
        craft = [e for e in craft if not e.startswith("sound words ")]
    script["_craft_open"] = craft                                   # storytelling points still open: shown in the quality report
    fc = ({"done": False, "reason": "made-up story: nothing to fact-check (Joey 2026-12-14: they don't need to be true)"}
          if fiction else fact_check(script, take_budget, cfg))
    if fc.get("done") and fc.get("problems") and take_budget():
        fix_prompt = (prompt + "\n\nYOUR SCRIPT:\n" + json.dumps(script, ensure_ascii=False)[:14000] +
                      "\n\nA FACT-CHECKER FOUND THESE PROBLEMS. Fix the narration, captions, labels and facts list, keep everything else, "
                      "and return the full corrected script:\n" + json.dumps(fc["problems"], ensure_ascii=False))
        try:
            fixed = _call(["--tools", ""], system, fix_prompt, cfg)
            tidy(fixed)
            if not validate(fixed):
                script = fixed
                fc["corrected"] = True
        except WriterUnavailable:
            pass
    script["number"] = number
    script["idea"] = idea.get("id") if idea else None
    for k in ("sequel_of", "on_this_day"):                     # 2026-11-29: a sequel to a hit / posted on the anniversary
        if (idea or {}).get(k):
            script[k] = idea[k]
    if (idea or {}).get("part") == 2:
        script["part"], script["next_part"] = 2, ""
    elif script.get("part") not in (0, 1):
        script["part"] = 0
    script["_writer"] = (f"Codex on ChatGPT plan ({cfg['writer'].get('codex_model') or 'default model'})"
                         if cfg["writer"].get("engine") == "codex_cli" else
                         f"claude command ({cfg['writer'].get('model', 'sonnet')})")
    script["_factcheck"] = fc
    if fc.get("done") and fc.get("sources"):                     # sources the fact-checker actually looked at
        have = {str(x.get("url", "")) for x in script.get("sources") or [] if isinstance(x, dict)}
        script["sources"] = list(script.get("sources") or []) + [x for x in fc["sources"] if str(x.get("url", "")) not in have]
    return script


def narration(script: dict) -> list[str]:
    return [str(b.get("text", "")) for sh in script.get("shots") or [] for b in sh.get("beats") or []
            if isinstance(b, dict) and b.get("type") == "line"]


def revise_staging(script: dict, notes: list[str], take_budget, cfg: dict) -> dict | None:
    """After the rendered video was reviewed: one call that re-stages the shots to fix what the reviewer saw (first frame,
    acting, framing, opening, payoff). The narration, facts and sources must stay exactly as fact-checked; a revision that
    changes them, or does not animate, is thrown away. Returns the new script or None."""
    if cfg["writer"].get("engine") not in ("claude_cli", "codex_cli") or not notes or not take_budget():
        return None
    keep = {k: v for k, v in script.items() if k.startswith("_") or k in ("number", "idea", "reserve")}
    body = {k: v for k, v in script.items() if k not in keep}
    prompt = "\n\n".join([
        format_text(script.get("length", "long")),
        ("THE SCRIPT (its words are final):\n" if show.episode_kind(script) == "fiction" else "THE SCRIPT, ALREADY FACT-CHECKED:\n") + json.dumps(body, ensure_ascii=False)[:16000],
        "A REVIEWER WATCHED THE RENDERED VIDEO AND FOUND:\n- " + "\n- ".join(notes[:10]),
        "Fix these by changing the STAGING only: shots, scenes, props, places, reactions, gestures, prop/item/action/effect beats, "
        "camera and labels. You may split a shot, add a shot or reorder beats inside a shot. Keep every narration line's 'text' word for "
        "word and in the same order, and keep facts, sources, titles and hooks. Return the full corrected script."])
    log = paths.log("studio")
    try:
        new = _call(["--tools", ""], system_prompt(cfg), prompt, cfg)
    except WriterUnavailable as e:
        log.warning("re-staging: the writer could not be reached (%s)", e)
        return None
    if isinstance(new, dict):                                       # an answer with only the changed parts keeps the rest
        new = {**body, **new}
        tidy(new)
        restored = lock_narration(new, script)
        if restored:
            log.info("re-staging: put the fact-checked words back in %d line(s)", restored)
    why = ("the answer was not a script" if not isinstance(new, dict) else
           "it does not animate: " + "; ".join(validate(new)[:3]) if validate(new) else
           "it breaks the story rules: " + "; ".join(story_problems(new)[:3]) if story_problems(new) else
           "it changed the fact-checked narration" if narration(new) != narration(script) else "")
    if why:
        log.warning("re-staging thrown away: %s", why)
        return None
    for k in ("facts", "sources", "title_options", "yt_title", "hooks", "hook_line", "question", "story", "payoff", "series",
              "part", "next_part", "end_question", "comment_question"):
        if k in script:
            new[k] = script[k]
    if not new.get("reconstructed"):                                # staging changed, so its own list of staged details wins
        new["reconstructed"] = script.get("reconstructed", [])
    new.update(keep)
    new["_craft_open"] = craft_problems(new)
    return new


def lock_narration(new: dict, script: dict) -> int:
    """A re-staging must not change the fact-checked narration. When the writer reworded some lines but kept the same
    number of lines, put the original text, caption and key words back (in order) instead of throwing the whole re-staging
    away. Returns how many lines were put back; a different number of lines is left alone (and then refused)."""
    def lines(s):
        return [b for sh in s.get("shots") or [] if isinstance(sh, dict) for b in sh.get("beats") or []
                if isinstance(b, dict) and b.get("type") == "line"]
    old, cur = lines(script), lines(new)
    if len(old) != len(cur):
        return 0
    n = 0
    for o, c in zip(old, cur):
        if str(c.get("text", "")) != str(o.get("text", "")):
            n += 1
            for k in ("text", "caption", "key"):
                if k in o:
                    c[k] = o[k]
                else:
                    c.pop(k, None)
    return n


def reserve_script(number: int) -> dict | None:
    c = continuity()
    used = {e.get("reserve") for e in c.get("episodes", [])} | {(paths.read_json(p, {}) or {}).get("reserve") for p in paths.EPISODES.glob("ep*/script.json")}
    for f in sorted((paths.SERIES / "reserve").glob("*.json")):
        if f.stem in used:
            continue
        s = paths.read_json(f)
        if s and show.episode_kind(s) != show.kind():      # a true-history reserve never stands in for a made-up story
            continue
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
    try:                                                         # what the Shorts Coach compares later (toon/coach.py)
        from . import coach
        script["_coach"] = coach.stamp(number)
        coach.record(number, script)
    except Exception as e:
        log.warning("coach record: %s", e)
    paths.write_json(paths.ep_dir(number) / "script.json", script)
    return script
