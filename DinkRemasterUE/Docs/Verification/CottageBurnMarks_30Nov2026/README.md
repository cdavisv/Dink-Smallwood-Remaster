# Burn marks of the burning house, second look (30 November 2026, art-fx-6, Fable 5.2)

The six marks of sequences 155-157 on the burning cottage (screen 439, vision 1: S439_P31, P32, P33 on the roof) and in Dink's
burning room (screen 1, vision 1: S001_P35, P36, P38), drawn as decals since #214. Faults named in the review of the frames
of 26 Nov: P32 loose planks on unburnt thatch with no scorch; P33 from above a blurred glow blob with planks standing off the
roof; P35 a low-resolution glowing blob; P36 sticks out of the wall as a box with spikes; P38 fine. To check against #260's
round roof hole.

| fault | cause | change |
|---|---|---|
| pale loose planks, no scorch | the laths were brown timber (linear 0.115): a lit decal in the sun | charcoal (0.02) with alligator checks; a wide feathered scorch (alpha 0.97 at the break); decal flipbook specular 0 |
| blurred, low resolution | 8 x 4 frames of 256 px over a 1 to 2 m sheet | 4 x 4 frames of 512 px at 8 fps (same texture area) |
| glow blob | glow 5 on broad soft heat patches | small sharp patches of fire deep in the gaps, embers in the checks, glow 3 |
| box with spikes | rays up to 0.8 of the radius; P36 lay on the lintel's end, P35 on a beam junction | five to seven short rays; P35 and P36 moved onto plaster (`offset_cm`) |
| P31 against the roof hole | P31 lay ON the hole #260 cut: its decal fell through onto the rafters and the room's floor | moved 2.66 m west onto thatch, size factor 1.3 |
| (found on the way) P32 a sliver | a larger sheet on a 45 degree roof inside a 1.3 m deep decal box is cut to a band | `depth_cm` 200, roof size factors 1.5 / 1.25 |

Files: `FableF/tools/build_burn_mark.py`, the three `burn_mark_fx` sheets and manifests, `FableF/manifest.json`,
`Scripts/import_town_exteriors.py` (specular of `M_FX_Flipbook_Decal`), rows 155-157 of `Content/Dink/Data/Art/families.json`.
Packages: `T_FX_Burn_Mark_{A,B,C}_Flipbook`, `MI_FX_Burn_Mark_{A,B,C}`, `M_FX_Flipbook_Decal`.

## Looked at in the game (copy `Saved/Fx30Nov`, master `a534d4a21` + this change + the lake ice and stair pit changes)

`01_cottage_burn_marks_1997_before_after.jpg`: the 1997 screens and pictures, then each mark before (master, frames of 26 Nov)
and after. Every mark now reads as a black scorch with a charred break in it; the roof marks lie whole on the thatch and none
touches the roof hole; the wall marks lie on plaster.

Faults left, stated plainly:
- The charcoal's checks are regular enough to read as small bricks in a close view from above (P33, P31).
- P33 from above still shows one bright tongue of fire in the break (sharp now, not a blur).
- A decal is flat: the break has no depth and the thatch is not cut.
- The marks at the play camera on screen 439 are small and partly behind the roof fires (first row): judged from the close frames.
- NOT looked at: the marks at night or in a packaged build; the loop's motion (stills only).

## Proof

The look above was judged final in the game by Fable 5.2 (art-fx-6, 30 November, sheet `01_`). The gates below were re-run on
12 December by art-finish-2 (Opus 5.5, mechanical work only, no art judgement) on copy `Saved/Fin2Burn` = master `f6bb0fc77`
(after #274 stair pit and #275 lake ice) + this change, clean build; master `085741cb7`, on which this commit stands, adds only
docs and coordination tools (#276, #277):

- clean editor build, 0 warnings (no C++ in this change, so no game-target build);
- `Dink.Art+Dink.Import+Dink.Movement.Landforms` 115/115 (5 with the standing 'World has no context' warnings);
- `Dink.Gameplay.Probe` 29/29, the twenty layer-off md5s equal to the world-scale table of `packaged_probe.md`
  (Ch1 `ca319f4754` ... Ch20 `be78df8ac3`);
- python unit suite: 1087 run, 1 failure INHERITED FROM MASTER (`test_photoreal_material_references`: `MI_Stair_Pit` of #274
  lacks the instanced-mesh usage flag; fixed separately by fix/stair-pit-instanced-usage), 3 skipped; `tools/coord/tests` OK;
- `check_public_paths` 0, `verify_sources --metadata-only` passed, scrub clean; kernel: no Oops.

NOT run: the full `Dink` suite, a packaged build, new captures (the frames are art-fx-6's of 30 November).
