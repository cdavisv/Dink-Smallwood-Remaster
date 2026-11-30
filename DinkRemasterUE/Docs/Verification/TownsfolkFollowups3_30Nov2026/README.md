# Townsfolk follow-ups 3: the gnome's second measure, the girl's flowers and basket, Milder's sleeveless jerkin (30 November 2026)

Made by stream art-people-9 (Fable 5.2). Follow-ups the Fable review of #270 named, and the "ragged armholes" of
Milder that three reviews carried. Art only: no C++.

## What changed

- **Gnome (pictures 561-569).** #270 made him stout in Blender's rest pose; at the play camera, arms down, he still read
  as a small man. Second measure (`townsfolk.py` row `Gnome`): the belly half as wide again (`girth`), limbs, hands and
  feet to match, the head 1.65 times the rig's (was 1.5) with the hat brought along (scale 1.32), and the skirt of the
  robe down to the boots (`hem` drop 0.20) because the man's long legs cannot be shortened on the shared skeleton. The
  placement goes to 0.536 so that the point of his hat stays where it was (class row `npc_gnome_purple` scale and gait
  speeds, `bind_people_classes.py`). LOD0 29,411 triangles.
- **Gnome's nape.** The "brown hair at the nape" of the review was bare neck skin between short hair and the collar: the
  nape hair now reaches the collar (`hair_styles.py` `Gnome`: `L_nape` .075 -> .135, `L_side` .085 -> .105).
- **Girl (331-339).** She carries her white flowers (right hand) and her basket (left hand): the low-poly pieces of the
  Unclaimed child, put on every LOD by `Characters/Tools/girl_props.py` as faces of the Gear slot, rigid on the hand
  bones, oriented for the hanging arm of the shared idle and walk. No sixth material slot: she has a gear texture set of
  her own (`T_Girl_PR_Gear_{BC,N,ORM}.png`: the Mother's gear atlas in the left half, the source's outfit atlas in the
  right half). The source's broken bake of the stems (red, white and black faces) is replaced by one green texel.
  LOD0 35,672 triangles: 2 % over the kit's 35,000.
- **Milder (and the soldier, his twin).** The ragged armholes at his back were not torn rims: the tabard kept the body
  volume's web between arm and back, a pointed wing of leather behind each armpit that the pauldron pressed into
  shreds. `milder_02_build.py` `arm_near()` makes the jerkin sleeveless (nothing of it follows the arm past 3 cm from the
  shoulder joint); garment stage, bake, assembly and export run again. The tabard's decimation target went from 1900 to
  1540 so that LOD0 stays inside the budget (34,987).
- **Soldier (401-409).** Pictures 401-409 are Milder himself in the 1997 data (S410_P07 is Milder with Lyna, S086_P01
  Milder in the Darklands): his neck cloth is dark slate blue there, not brown (`npc_variants.py` DRESS). The Soldier map
  is regenerated from Milder's new bake (same UVs).

## Sheets

| sheet | what it shows |
|---|---|
| `01_gnome_1997_blender.jpg` | Blender: 1997, the gnome of #270, the second measure |
| `02_girl_props_1997_blender.jpg` | Blender: 1997 and the girl with flowers and basket (rest pose) |
| `03_milder_armholes_blender.jpg` | Blender: master's back, the garment stage with and without pauldrons (the wings), after the cut, the baked figure |
| `04_soldier_1997_blender.jpg` | Blender: 1997, the brown neck cloth, the dark blue one |
| `05_game_gnome.jpg` | in the game: 1997, the gnome of #270 beside this pass, whole from six sides, the head from eight sides, at the play camera |
| `06_game_girl.jpg` | in the game: 1997, the girl whole from four sides, her hands from eight sides, beside Dink at the play camera |
| `07_game_red_man_merchants.jpg` | in the game: the man in red of the bar (SCR_034) close up from eight sides (bare-headed: the hidden cap does not show), and the blue and the green merchant beside Dink at the play camera |
| `08_game_milder.jpg` | in the game: Milder in his scene on SCR_407, whole and his back close up |
| `09_game_silver_knight.jpg` | in the game, NO change of this PR: the silver knight of SCR_408 as he stands on master (for the knights' pass) |

## How it was proven

- Private copy `Saved/FableC` = master a534d4a21 + this change (no C++ against the base the copy was built on: the
  copy's binaries of cf691e5ea, code identical by checksum). Import `DINK_PHOTOREAL_ONLY=milder,npcs` with the Girl,
  Gnome and Milder content removed first: IMPORT OK, 0 warnings. The packages in this PR are the ones the game showed.
- Seen in the game by the author (three capture rounds through `unreal_turn.sh`, frames `Saved/CharQA/t4b`, `t4c` of the
  copy; kernel taint 0 after each): the gnome squat from six sides, his head from eight, beside Dink at the play
  camera; the girl's basket under her left hand and the flowers in her right, from eight sides; the man in red of the
  bar close up from eight sides and from above: bare-headed, nothing of the hidden cap shows; the blue and the green
  merchant in their caps beside Dink at the play camera; Milder on SCR_407: a clean sleeveless back, no shreds under
  the pauldrons.
- Tests on the copy: `Dink.Animation+Dink.Art+Dink.Movement` 120/120; layer-off probe `Dink.Gameplay.Probe` 29/29,
  twenty chapter md5s equal the newest table of `Plugins/DinkParity/Docs/packaged_probe.md`.
- Python: `Scripts/tests` 1085 tests on the integration tree with real LFS files: 1084 OK, the one failure there the
  scrub test on the unscrubbed work files; the scrub tests (13) OK on this commit's scrubbed tree.
  `scrub_private_paths.py --check` clean, `check_public_paths.py` 0 flagged, `verify_sources.py --metadata-only` passed,
  `lfs_private_check.sh` 124 files 0 hits.

## Not checked, faults left

- The soldier twin was NOT seen in the game: pictures 401-409 stand only on SCR_410 (vision 1, Milder with Lyna) and
  SCR_086, neither is there at the start of a game. His map is proven in Blender only (sheet 04); mesh and UVs are
  Milder's, who was seen.
- The girl's LOD0 is 35,672 triangles, 2 % over the kit's 35,000. Her fingers do not close round the stems or the
  handle; the basket does not swing. One leaf of the bunch is still dark.
- Milder: a narrow gap between the collar and the pauldron at the back; the collar's side edges under the pauldrons
  are still uneven; four skin edges at the new armhole are pinch points for the validator (`NORMALS_INCONSISTENT`),
  not seen in the game. Milder's Gear and Outfit maps are a new bake (same look, other bytes).
- The gnome's legs are a man's under the long skirt; the seam between the indigo cloth and the yellow sleeve is jagged
  (the source's map); no walk was captured (the figure was held).
- The green merchant's shop (SCR_164) is unlit in these frames: the room, not the figure.
- The silver knight (sheet 09, unchanged) is much brighter and bluer than the dark steel of pictures 291-299: for the
  knights' pass (`npc_variants.py` KnightSilver tint 2.5 / 2.3 / 1.8).
- No clean rebuild was run for this art-only change.
