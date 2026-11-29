# TINY HISTORY — visual style guide

Everything is drawn by code (Skia) in `toon/` — no AI images or video. Reference sheet: `reference/people.png` and
`reference/scenes.png` (redraw with `python -m toon sheets`).

## People (`toon/people.py`)
- Pale, egg-shaped heads (only a hint of the person's skin tone), small dark oval eyes with a highlight, thick expressive
  eyebrows, big mouths when shouting. Shocked = small pupil in a white eye. Happy = arcs.
- Chunky bodies with solid outlined arms and legs; period costume built from hair, beard, hat, outfit, two colours and a prop.
- Outlines: warm near-black `#261E20`, 6–7 px. One soft shadow side.

## Scenes (`toon/hscenes.py`)
- Painted once per scene at 1.25× resolution: gradient sky, sun rays, puffy clouds with curved highlight strokes,
  softly blurred distant layer (hills, mountains, old or modern city, desert, sea, forest, Earth), textured ground.
- Near props are scaled so buildings and trees are bigger than people. Fire, smoke, flags, ships, windmills, crowds animate.
- Map scenes are schematic parchment maps (clearly not to scale) with a route that draws itself. Title scenes are big date cards.
- Over every frame: a soft vignette and a little film grain.

## Camera
- Close and low: one person ≈ half the screen height (zoom 1.8–2.0), feet near 75 % of the height.
- Every shot slowly pushes or pulls; cut on new information.

## Text
- Font: Lilita One (SIL Open Font License, `assets/fonts/`). Captions white with a thick dark outline; the spoken word in gold.
- Captions stay inside x 70–950, y 230–1520 (clear of app buttons and post text).
- Place/date labels: parchment card near the top. Logo: TINY HISTORY on an unrolled scroll.
