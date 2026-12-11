# Planning a video: from the timed voiceover to plan.json

You are the director. Input: `timeline.json` (the voiceover's lines with their real start/end times and every spoken word's time).
Output: `plan.json`, which `compile.py` turns into the Blender scene. Validate with `python3 compile.py <job> --check` and fix every
`PLAN ERROR` before building.

## The channel's style (Philip's notes; these are not optional)

- **Hook in the first 2 seconds.** Something already moving or happening at frame 0: a person mid-action or walking into the shot, and the
  camera moving. Never open on a still person.
- **Always something moving.** A new visual change every 1–2 seconds; the camera never stops (every shot is a push, orbit, follow or crane,
  and shots are joined by fast whip moves).
- **Show what is being said.** When the voiceover names a thing or an action, that thing is big in the frame at that moment.
- **The named person is big.** Frame people from the knees or closer when they are the subject (dist 1.6–2.6 m, lens 22–28).
- **Hold a beat long enough to read** (at least 1.2 s on a character's moment) and never cut away during the line about it.
- **The physical action must be clearly visible**: actor and prop both in frame, seen from the side or 3/4 (never from behind), the
  camera close enough that the prop reads. Then a second shot shows the **result** (the thing that flies, falls or breaks), with the
  person reacting in the same frame when possible.
- No captions or text.
- **Composition.** Keep the people and props of one shot within about 2.5 m of each other (the camera then frames them close); stage the
  action in the middle of the set, facing the camera side (-y), and put the result target 2.5–5 m away from the actor. Use a list subject
  (`["hero", "ball"]`) for the action and `["tower", "hero"]` style for the result, so the actor's reaction is in the same frame.
- **Shot 1 is the hook**: start an action at time 0 (a walk or run into the spot, a point, a pick-up), never an idle wait.

## Sets (metres; z is up; the camera usually sits at -y looking toward +y)

**backyard** (outdoors, golden hour or day). Lawn everywhere. Back fence along y = 6.0 from x = -9 to 9 (1.85 m high), shrubs in front of
it. House wall along x = -5.5 (y from -4 to 6) with a back door (y 0.6..1.6) and a window; concrete patio x -5.4..-2.6. Free play area:
x -4..5, y -3..5.3. Spots: center (0, 1.5), fence (0, 5.3), porch (-4.6, 1.1), left (-2, 1.5), right (2.5, 1.5), front (0, -0.8).
Camera may go anywhere with x -5..6.6, y -9..5.55, z 0.25..3.2.

**living_room** (indoors, look "interior"). Wood floor x -4.5..4.5, y -2..5; back wall y = 5 (window at x 1.6..3.4), left wall x = -4.5
(window y 0.8..2.4); the front (y < -2) is open like a dollhouse. Sofa against the back wall at (-0.6, 4.35), coffee table (-0.6, 3.0),
TV on a cabinet at the left wall (-4.1, 2.8), armchair (2.7, 3.3), plant (3.9, 4.5), side table + lamp (1.2, 4.4). Free floor: x -3.5..3.5,
y -1.5..2.4. Spots: center (0, 1.6), sofa (-0.6, 3.9), tv (-3.3, 2.8), window (2.5, 4.4), door (3.5, 0.5), front (0, -0.6).
Camera box: x -4.25..4.4, y -6..4.75, z 0.3..2.5.

## Cast (`avatar`)

hero (young man, red long-sleeve shirt: the channel's main character), mom, dad, girl (young woman), boy (little boy), kid_girl,
guy2 (man, casual), woman2. Each `cast` entry: `{"id": "hero", "avatar": "hero", "at": [x, y], "facing": [x, y]}`.

## Props (`asset`, natural size in metres w × d × h; pass `height` to rescale)

Good for actions: american_football (0.45 long; use height 0.18 for a real-size ball), baseball_bat (0.91 long), cardboard_box_01
(0.39×0.52×0.34), plastic_crate_01 (0.3×0.41×0.26), rubber_duck_toy (0.29), food_apple_01 (0.1), lemon, jug_01, metal_jug, wicker_basket_01,
trashbag (0.57), wooden_bowl_02, wooden_cutting_board, vintage_flashlight, crowbar_01, Drill_01, handsaw_wood, alarm_clock_01, gamepad,
classic_laptop, boombox, dartboard, wall_clock, ceramic_vase_01 (0.4), throw_pillows_01, tea_set_01.
Furniture / dressing: sofa_02, ArmChair_01, coffee_table_round_01, modern_coffee_table_01, dining_table, dining_chair_02, side_table_01,
drawer_cabinet, Television_01, desk_lamp_arm_01, potted_plant_02, hanging_picture_frame_01/02, street_lamp_02, fire_hydrant (0.8 high).
Stacks (a pyramid that can be knocked over): `{"id": "tower", "stack": "cardboard_box_01", "at": [x, y], "rows": 3, "cols": 3, "height": 0.42}`
(also plastic_crate_01). A stack is the best "result" target: it scatters when hit.
Prop entry: `{"id": "ball", "asset": "american_football", "at": [x, y], "yaw": 70, "height": 0.2}` (`z` to stand it on something).

## Timing

Shots: each shot takes one or more voiceover lines (`"line": "L2"` or `"lines": ["L2", "L3"]`). A shot starts 0.12 s before its first
line and ends where the next shot starts; the first starts at 0, the last ends `tail` seconds after the voice (default 1.2, up to 3: use it
to let the result land). Time references inside a shot: a number (seconds into the shot), `"start"`, `"end"`, or a spoken word
`{"word": "kicks", "offset": 0.05}` (its real time in the voiceover; `nth` picks a repeated word). Put actions ON the words that name them.

## Actions (`"actions": [...]` inside a shot; `who` is a cast id unless noted)

| do | fields | what happens |
|---|---|---|
| walk_to / run_to | to [x,y], at, (dur or end) | walks/runs there (gait matched to speed) |
| face | target, at | turns to face a cast/prop/stack id or [x,y] |
| kick | prop, target, at (the moment of contact) | auto run-up to the ball, kicks it; the prop flies to the target (stack id, cast id or [x,y,z]); a stack target scatters automatically when the ball arrives |
| pick_up | prop, at | walks over if needed, crouches, the prop rides in his right hand |
| throw | prop, target, at (release) | picks the prop up first if needed (1 s before), winds up, throws; a stack target scatters |
| swing | prop, target, at (hit) | overhead swing of a held prop onto the target (picks it up first if needed) |
| push | prop, by [dx,dy], at, dur | pushes the prop along the floor |
| react | kind, start, dur | cheer, fist_pump, shock, facepalm, point, laugh, clap, shrug, proud, scared, angry, think, wave (+ matching face) |
| scatter | who = stack id, at, power | the stack flies apart (only needed if nothing hits it) |

Everyone is never parked: gaps between actions are filled with small idle motion automatically. Optional on kick/throw: `flight` (s),
`apex` (m), `power` (scatter strength, default 4.5), `gait` ("run"/"walk" for the run-up).

## Camera (`"camera": {...}` per shot)

- `move`: `push_in` (default: closer + longer lens over the shot), `pull_back`, `orbit` (`sweep` degrees around the subject),
  `follow` (keeps a moving subject in frame: use it for a flying prop or a walking/running person), `crane_up`, `low_push` (low to the
  ground, great for a ball or feet), or `keys` with explicit `{"t", "cam": [x,y,z], "look": [x,y,z], "lens"}` keys.
- `subject`: a cast/prop/stack id, a list of ids (framed together, e.g. `["hero", "ball"]` for a kick), or [x,y,z].
- `side`: where the camera stands relative to the subject: front, front_left, front_right, left, right, back_left, back_right (or degrees).
  Prefer 3/4 views (front_left / front_right) and alternate sides between shots.
- `dist` [start, end] metres, `height` [start, end] metres (1.2–1.5 eye level; 0.4–0.7 low and dramatic), `lens` [start, end] mm
  (18–20 wide, 24–28 close), `aim_z` (look-at height).
- Shots are joined by an automatic 0.3 s whip. The compiler keeps the camera inside the set and far enough to fit a list of subjects.
- Motion blur (final render only; previews have none): keep the camera steady from ~0.15 s before to ~0.2 s after an impact (kick, throw
  release, hit). A pan or whip that starts before the contact smears the foot, the ball and the prop into a blur in the final. Start
  the follow move after the contact (Crate Trick Shot: the kick frames were smeared until a steady key was added just after contact).

## Example (Trick Shot, 3 lines)

```json
{"title": "Trick Shot", "set": "backyard", "look": "golden_hour", "tail": 1.6,
 "cast": [{"id": "hero", "avatar": "hero", "at": [-2.2, -1.4], "facing": [0.5, 4.4]}],
 "props": [{"id": "ball", "asset": "american_football", "at": [-0.2, 0.9], "yaw": 70, "height": 0.2},
           {"id": "tower", "stack": "cardboard_box_01", "at": [0.6, 4.4], "rows": 3, "cols": 3, "height": 0.42}],
 "shots": [
  {"id": "S1", "line": "L1", "camera": {"move": "push_in", "subject": ["hero", "ball"], "side": "front_right", "dist": [3.4, 2.4], "height": [0.9, 1.3], "lens": [20, 24]},
   "actions": [{"who": "hero", "do": "walk_to", "to": [-1.3, -0.4], "at": 0.0, "dur": 1.6}, {"who": "hero", "do": "react", "kind": "point", "start": {"word": "perfect"}, "dur": 1.0}]},
  {"id": "S2", "line": "L2", "camera": {"move": "follow", "subject": ["hero", "ball"], "side": "right", "dist": [2.6, 3.2], "height": [0.8, 1.2], "lens": [20, 22]},
   "actions": [{"who": "hero", "do": "kick", "prop": "ball", "target": "tower", "at": {"word": "kicks", "offset": 0.1}}]},
  {"id": "S3", "line": "L3", "camera": {"move": "orbit", "subject": ["tower", "hero"], "side": "front_left", "dist": [4.2, 3.6], "height": [1.4, 1.6], "lens": [20, 22], "sweep": 30},
   "actions": [{"who": "hero", "do": "react", "kind": "cheer", "start": {"word": "flying"}, "dur": 1.8}]}
 ]}
```
