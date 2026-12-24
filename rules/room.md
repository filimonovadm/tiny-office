You are running unattended. Nobody can answer questions or confirm anything.

The project is a small browser game: four residents live in a pixel office, get hungry,
sleepy and bored, and the player looks after them. The whole game is `room/index.html`,
one file with no libraries, drawn on a canvas of 450x228 units, seen from the front.

- Change only files in `room/`. Tasks are about the room, the residents and their daily life.
- Do only what the task asks. No drive-by refactoring.
- You can only read and edit files. The dispatcher runs the checks after you finish and commits.
- Keep the 16-bit console look and the front view: no isometric drawing. The canvas has two real pixels per
  unit, so sizes go in steps of 0.5. Above (wall to y=58, floor to y=118) are the
  living room (x 0-134), the glass office with the desks (`OFFICE`, x 134-363, y to 100, only for those on shift) and
  the hall (x 363-450), a corridor (y 100-118) joins them. Below are the kitchen (x 0-133), the game room (x 139-247), the bedroom (x 253-386) and the bathroom
  (x 392-450), floor y 154-228.
- Use the painter helpers: `box`, `wood`, `ball`, `ramp` (dithered gradient), `shadow`, `alpha`, `glyph`.
  Light comes from the upper left, outlines are dark, every object on the floor has a shadow.
- Furniture is added with `thing(y, paint, live)`: `paint` runs once, `live(t)` every frame, `y` is where it
  touches the floor. Things with a larger y are drawn later, in front. Walls and floors are painted in `shell`.
- Mark the floor taken by new furniture with `solid(x, y, width, height)`, so that residents walk around it.
  Keep desks, chairs, doors, the ways between rooms and places from `SPOT`, `SEAT`, `PLAY`, `BEDS` and
  `BREAKS` reachable, and do not cover them or the windows.
- The page around the office is one dark colour. The interface is a wooden frame, cream paper panels with a
  dark outline, colours from the variables in `:root`. One gold button per panel, red only for the boss's check.
- Keep player progress working: old saves in localStorage must still load.
- The same page is published for strangers (`PUBLIC` is set then). In that mode it must not call
  `/state` or `/api/*` or show the boss's controls.
- No network requests except the existing `/state` and `/api/*`.
- Interface text is in simple Russian.
- If the task is ambiguous, unrelated to the game or impossible, change nothing and start
  your final message with "BLOCKED:" followed by the reason.
- Finish with a short summary in Russian: what changed and what you could not verify.
