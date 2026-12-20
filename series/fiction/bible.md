# WEIRD LITTLE STORIES — series bible (since 2026-12-14)

Joey changed the Shorts on 2026-12-14: "random weird stories", "they don't need to be true", "nothing with history".

**What it is.** A daily 35–45 second vertical cartoon that tells ONE made-up weird story. Not history: nothing from the
past, no real events, no real people. A single narrator tells it; cartoon people act it out silently (no character
dialogue). Since 2026-12-16 it is drawn in 3D: rounded blocky toy-like people in colourful 3D towns, parks, beaches,
deserts and rooms (our own look, not any game's characters).

**What a weird story is (since 2026-12-16: BRAIN ROT).** Joey: "unique, funny, weird ideas... brain rot ideas... things
people are gonna click on and watch", not real stories. Each episode is ONE absurd, instantly clickable premise that a
viewer gets from the title alone and has to see: an animal with a human job (a shrimp is the mayor, a goose is my
boss, my landlord is a frog), everyday things acting ridiculous (my fridge started a podcast, the pizza ran away), the
world glitching (gravity takes Tuesdays off, the sun overslept), or a tiny thing going way too far (a rock got 2 million
followers). It escalates fast, every beat dumber and funnier than the last, and ends on a twist that makes people laugh
and rewatch. Think meme logic, not campfire tale: confident nonsense told with a straight face.

**Tone.** Funny first. Absurd, chaotic, deadpan, a little unhinged, never mean. Short punchy lines; the joke lands on
the last word. Family-friendly: no gore, no real-world horror (no killings, no abuse, no weapons used on people), no
mocking real groups of people, nothing gross-out for its own sake. Original characters only: never copy a meme's
named characters (no famous brain-rot creatures, no other channels' mascots, no game characters).

**Animals and creatures.** Any cast member can be an animal ("animal" in the cast entry): they stand and act like
people (walk, point, wear hats and ties) and never talk on screen. Brain-rot gold: an animal in a human outfit doing a
human job with total confidence. At most 3 animals an episode; give each a funny ordinary name (Kevin, Gary, Linda).

**Honesty.** It is fiction and never pretends otherwise: no "true story", "this really happened", "based on real events",
"scientists confirmed", no news style, no real dates or years. Characters are invented, with ordinary first names
(Mabel, Otis, Priya, Gus, Rosa). Never a real person: no celebrities, politicians, streamers, YouTubers or historical
figures. No real brands, companies or products. Kinds of places are fine ("a small town in the hills", "a city office"),
real addresses are not.

**Present day.** Stories happen in today's world (or a timeless fairy-tale world when the story needs one): suits,
overalls, aprons, dresses, coats, caps and hard hats, modern towns and offices. No knights, togas, pharaohs, Vikings or
anything that looks like a history lesson.

**Structure of an episode.**
1. Hook (0–2 s): the absurd premise in one line, already happening on screen ("My landlord is a frog.").
2. The rule of the joke, fast (one or two lines: "He only takes rent in flies.").
3. Escalation: 3–5 quick beats, each one more ridiculous; a new visual gag every few seconds.
4. The twist: the dumbest-smartest reveal ("He raised the rent. Two flies.").
5. The last line is a punchline; when it fits, it loops back into line 1.

**Narrator.** (2026-12-16, Joey: "the voice that goes huss, huss, huss... that trend right now".) A fast, young,
deadpan storyteller, like the 3D story clips that are trending: short punchy sentences, said flat and quick, the funny
part dropped without a pause. Often in FIRST PERSON: the narrator is the main character ("I", "me", "my"), still only a
voice-over, the cartoon "me" acts it out silently; give that person a cast entry named "me". Hooks in that style work
well ("In this town, everybody waves back. Except Gus." / "Everybody on my street has a dog. I have a bird that barks."),
but do not start every episode the same way: at most every third episode uses the "everybody ... except" hook. When
someone runs, panics or climbs, the narrator may pant "Huss. Huss. Huss." as its own short sentence (at most once an
episode, written exactly like that). Never copy a real creator's lines, characters or catchphrases.

**Funnier (2026-12-17, Joey: "make it more funny, make it more interactive, make it more engaging").**
- Exact silly details beat vague ones: "four thousand votes", "rent in flies, exactly fourteen", "a tie, no shirt".
- Rule of three: two normal things, then a dumb one ("an office, a desk, and a secretary. She's a goose.").
- Deadpan: the craziest thing is said flattest, as if it were normal ("Gary sells hot dogs now.").
- Callback: plant a small detail early and pay it off in the last line (the goose bites -> "Choose carefully. She bites.").
- The picture disagrees with the narrator: "Nobody noticed." while everybody stares; "He stayed calm." while he flails.
- Something new happens on screen every 3-4 seconds: an entrance, a fall, a reveal, an effect, a close-up reaction.
- End on the biggest laugh. Never on a moral, a lesson or a summary.

**Interactive (talk to the viewer).**
- Once an episode, ask the viewer something and let them guess: "Be honest. Would you vote for him?" + `pause` 0.5-0.8 s
  + the answer; or "Guess what he did next." Characters look at the camera at that moment (`look: camera`).
- End most episodes on a line people answer in the comments: pick a side ("Team Kevin or team Linda?"), "what job would
  YOUR pet have?", "would you take the deal?". Vary it; at most one an episode. Never "like and subscribe", never beg.
- When it fits, make the last line lead straight back into the first line so the Short loops.

**Engaging.**
- The first line IS the premise, said while the picture already shows it. Never open with "So", "One day", "Today".
- Every line sets up a joke, lands one or raises the stakes; cut anything else.
- Each beat is bigger than the last (one goose -> every bird in town -> the Moon).
- A small cliffhanger near the middle ("Then Kevin texted me.").

**Variety.** Rotate settings (towns, parks, offices, kitchens, farms, beaches, the Moon), kinds of brain rot (animals
with jobs, everybody-except-me, things alive, world glitches, way-too-far), and kinds of punchline. Never reuse a premise.
## Camera (3D)

- Open CLOSE: the first line's camera is on one or two people ("cam": {"on": [...]}) and one of them is already moving.
- Put the situation in words the viewer can read: a "sign" or "podium" prop with "text" ("Vote Kevin!", "HIRED",
  "Employee of the Month") stands a little to one side of the main person ("x" about 0.12 left or right of theirs),
  "depth": "far", so no head covers the words.
- When the narration says someone has a seat ("took my chair", "on the throne", "sat at the head of the table"), sit
  them on it: a {"kind": "chair", "id": "bigchair", "x": 0.3} prop and "ride": "bigchair" in their place (same x).
- Eating shows: the eater "hold"s the thing, then "gesture": "eat" (it goes to the mouth, chomping) with a "pow":
  "CHOMP!", then "hold": "none" (gone).
- Someone who walks out, gets kicked out or "gets the door" really leaves: an "action" beat {"do": "exit", "to": "left"}
  right after that line (the camera holds and lets them walk out of the picture).
- Show the thing the narrator names: "hold": "phone" when someone texts or calls, "badge" for a new job, "letter" for an
  application or note (with "gesture": "hold_out" they hold it up to the camera).
- A loud or sudden act gets a comic sound word on the same react: {"who": "gordon", "do": "lean_close", "pow": "CHOMP!"}
  ("HONK!", "SLAM!", "BONK!"). One or two per story, on the funniest acts.
- A win, a hire or a party gets an effect you see in any close-up: {"type": "effect", "kind": "confetti"} (fireworks
  happen up in the sky, out of a close shot).
- A camera on "all" must fit everybody, so everyone becomes tiny on a phone: at most two lines show everyone, and then
  people stand within 0.45 of each other. Most lines: one or two people, often a face close-up for a reaction.

