# A69 + A61: the indoor camera stays in the room, a warp cuts the view (camera-2 30 Nov, camera-3 12 Dec 2026)

Rendered captures (`Scripts/PhotorealQA/run_capture.sh`, 1280x720, offscreen Vulkan, `dink.CameraProbe` before every shot), each in a
re-imported copy of the world-scale world:

- BEFORE: master cf691e5ea (30 Nov, camera-2).
- AFTER: master 863972c5c + this branch (12 Dec, camera-3; master since then is art only).

| Sheet | What it shows |
|---|---|
| `01_before_a69_entry.jpg` | Walking into Ethel's door (SCR_409 -> SCR_002), frames 0.2 s apart: mean luminance 130 -> 21 -> 1.3 -> 0.5 for 2.6 s. The eye stood 232 cm behind Dink, OUTSIDE the room's south wall (the drawn walls have no camera collision), and eye adaptation sank into the wall's dark outside. |
| `02_before_a61_walls.jpg` | Dink by each wall of SCR_002/033/036/066/067, the camera on the wall's side: 13 of 20 frames are the wall's dark outside (L about 13). The 033/067 south frames are outdoors (that spot was on the door and warped him out); 036 x60/540 and 067 north stood in hardness: the AFTER set uses the 19 spots of the test instead. |
| `03_after_a69_entry.jpg` | Two entries, frames 0.3 s apart: L 133 -> 62 -> 58 -> 50 -> 42 steady. The first frame inside already shows the room (Ethel, the shelves, the far wall) over Dink's shoulder; never black, never outside. |
| `04_after_a61_walls.jpg` | The 19 wall spots of `Dink.Art.InteriorCamera.StaysInTheRoom`: every frame is inside the room, looking into it (L 39-82). |

`probe_after.txt`: per AFTER frame the rule's numbers (`interior`, view cuts, extra pitch, lift, arm, room known, room cap, eye over the
room). By a wall: extra pitch 0 to -10 deg, lift 0 or 25 cm, arm cap 70-190 cm; with the wall far enough no cap (240 cm arm). Eye over
the room at every frame. `lum_0N.txt`: mean luminance per frame of sheet N.

Known look, not a fault of containment: with the shortest arms (70-80 cm) Dink sits low in the frame, his head and shoulder large in
the lower corner; by SCR_067's north wall only the top of his head shows. A rule that keeps his head inside the frame (a steeper pitch
for short arms) would be a follow-up.

Before this rule's last change (camera-2, 30 Nov 16:34) the wall spots took the A62 steep views (-40..-45 deg extra) and showed only
the floor from almost straight above; those views are now the fallback after the room-limited search.
