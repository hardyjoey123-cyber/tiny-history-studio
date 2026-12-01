# Opening test: usual framing vs action close-up (planned 2026-11-30, not started)

From Joey's pilot brief. The Pisa pilot (`output/Pilots/pisa-tower/`) has the same opening made two ways:
`opening-usual.mp4` (tower and builder together, medium shot) and `opening-closeup.mp4` (tight on the builder's hands
and the tower's base as it tips). Both are previews only; nothing was posted.

## How to run it later (when we want to test it on real viewers)

1. Pick similar Shorts: same length group (long 61-72 s), same kind of story (an object or building), posted in the same
   time slot. Make about 4 with the usual opening and 4 with an action close-up opening. Change nothing else.
2. Compare them **at the same age** (48 hours after posting, and again at 7 days), never a 2-week-old video against a
   2-day-old one.
3. Use two YouTube numbers: **Stayed to watch** (how many did not swipe away at the start) and **Average percentage
   viewed**. Views alone are not enough.
4. The numbers come from YouTube Studio into `feedback/youtube-studio.csv` (`episode,age_hours,stayed_to_watch_pct,avg_pct_viewed,subs_gained`),
   automatically once `Connect YouTube numbers.bat` has been run once (see the README), or by hand.
5. Compare: `.venv\Scripts\python.exe -m toon same-age 20,21,22,23 24,25,26,27 48` (usual group first, close-up group second).

With only 4 + 4 videos, a difference of a few points can be luck. Treat it as a hint, and keep testing before changing
every episode.
