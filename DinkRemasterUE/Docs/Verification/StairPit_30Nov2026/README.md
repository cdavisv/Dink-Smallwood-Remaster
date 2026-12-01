# Stair pit: the flight going down shows (30 November 2026, art-fx-6, Fable 5.2)

The stair openings of the upper floors (sequence 428 frames 2 and 4: `SM_Stair_Well_L_PR`, `SM_Stair_Well_R_PR`; screens 4, 37,
163, 228) showed no flight. On master the opening was a black board with five painted treads; the drawn pit that was meant to
replace it never compiled (`Size.w` on an RGB pin, so the game drew the default grey), and the unlit look that followed (26 Nov,
sheet `00_`) read as a pale striped lid, worse with more glow.

## What changed

- `FableF/tools/build_stair_pit.py` (new here, written 23 Nov): cuts the board and its painted treads out of the two well meshes
  and closes the opening with one quad in its own slot, `MI_Stair_Pit`. The two FBX files and their manifests are its output.
- `Scripts/import_town_exteriors.py`, `STAIRWELL_CODE` and `stairwell_material` rewritten:
  - the view ray is carried into the opening's own metres from `ddx`/`ddy` of UV and world position instead of the tangent-space
    camera vector (the right-hand well's UVs are mirrored and the FBX has no tangents: the picture stood up instead of sinking);
  - 96 steps of 3.5 cm and seven halvings of the last step (crisp nosings);
  - unlit, through `EyeAdaptationInverse`: the picture's values are what the screen shows, whatever the room's exposure (plain
    emissive was lifted into a pale lid by the dim room);
  - light cues: nosing highlight on the FRONT edge of each tread (it was on the back), the corner under the riser above dark,
    risers in shade, a stringer band on the walls that steps down with the treads, exp(-1.45 x depth) into black.
- Packages: `SM_Stair_Well_L_PR`, `SM_Stair_Well_R_PR`, `MI_Stair_Pit` (new), the two `MI_Stair_Well_*_PR` as the import re-saved them.

## Looked at in the game (copy `Saved/Fx30Nov`, master `a534d4a21` + this change + the lake ice and burn-mark changes)

`01_stair_pit_1997_and_game.jpg`: the 1997 screens 4 and 37 beside the game. From above, from the south, from the low end and
close through the rail both wells show treads and risers falling away into the dark, with the walls shifting against the curb as
the camera moves. The left and the right well descend in opposite directions, as their 1997 pictures do.

NOT shown well: at the play camera with Dink in the middle of the room the well is at the frame's edge behind its rail (first two
frames of each row); the view "from the south" is the nearest to a play view of the well. NOT looked at: screens 163 and 228
(same meshes), the pit under a moving light (it is unlit by design: a torch over it changes nothing), a packaged build.

## Proof

Copy `Saved/Fx30Nov` holding master `a534d4a21` together with the three art-fx-6 changes of 30 Nov (lake ice, cottage burn marks, stair pit; none has C++; master `863972c5c`, on which this commit stands, adds to `a534d4a21` townsfolk art (#271), a closing note (#272) and the A60 text fix in C++ (#273), none of which touches a file of this change and none of which was in the copy): clean editor build 0 warnings (no C++ in this change, so no game-target build); `Dink.Art+Dink.Import+Dink.Movement.Landforms` 115/115; `Dink.Gameplay.Probe` 29/29 with the twenty layer-off md5s equal to the world-scale table of `packaged_probe.md` (Ch1 `ca319f4754` ... Ch20 `be78df8ac3`); python unit suite 1086 OK (3 skipped) and `tools/coord/tests` OK on the combined tree; `check_public_paths` 0, `verify_sources --metadata-only` passed, scrub clean. Kernel: no Oops. NOT run: anything on `863972c5c` itself (no rebuild after #273), the full `Dink` suite, a packaged build, each change alone (the three were proven together).
