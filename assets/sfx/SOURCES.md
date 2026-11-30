# Sound effect sources

| Folder | What | From | Licence |
|---|---|---|---|
| `kenney/` | 90 recorded footsteps and impacts (footstep_carpet/concrete/grass/snow/wood, impactWood/Soft/Metal/Tin/Plate/Plank/Mining/Generic) | Kenney, "Impact Sounds" 1.0 (2019), https://kenney.nl/assets/impact-sounds, downloaded 2026-11-29 with the site's own free download button | CC0 1.0 (public domain, `kenney/License.txt`); credit "Kenney (www.kenney.nl)" is optional |

Converted from the pack's OGG files to 48 kHz mono 16-bit WAV (ffmpeg), names unchanged.
Everything else (music, whooshes, dings, scrapes, the strain creak...) is synthesized in `toon/audio.py`.

How they are used (`audio.sfx`): `step:<surface>:<n>` (a footfall on the scene's floor or ground),
`hit:<thing kind>:<n>` (a thing dropped or falling), `set:<thing kind>:<n>` (a thing put down). The surface comes
from `stage.surface()`; the sound per thing kind from `audio.THING_HIT`.
