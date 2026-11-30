# A211: north-south split-rail runs already follow the 1997 hardbox (check of 30 Nov 2026)

Bug row A211 (15 Nov 2026): the family row of the north-south split rail (93 frame 4, `span: "height"`) drew a run as long as its
136 px card instead of its 89 px hardbox. Since 16 Nov (commit 4811ee871, "Structure sets: ... fence runs") the fences of 441,
408, 409 and 469 are not drawn by that family row any more: `Content/Dink/Data/Art/structure_sets.json` (built by
`Scripts/assemble_structures.py`, shown by `UDinkEnvironmentSubsystem`, `families_yield: true`) lays each run along its ground
line and hides the placement's family mesh. Its north-south runs cover the 1997 hardbox to within about 8 px (the run is a whole number of modules along the chain), for example:

| run | modules (map px, centre y) | covers (y) | 1997 hardbox (y) |
|---|---|---|---|
| S441_fence5 (S441_P06) | 2 x 4.85 m at 253, 297 | 231.7-318.3 | 231-320 |
| S441_fence6 (S441_P07) | 2 x 4.49 m at 131.9, 172.6 | 112-192 | 104-193 |
| S408_fence6 (S408_P21) | 2 x 4.91 m at 33.3, 77.8 | 11.7-99.3 | 11-100 |
| S469_fence3 (S469_P09) | 2 x 4.32 m at 311.4, 352.1 | 292-371 | 291-380 |

The frame-4 placements the structure sets do not take are S375_P02/P03 (parked below the playfield, never drawn by 1997, A13),
S409_P09 and S536_P28/P42 (vision 1, never set), and the Stonebrook pig pen of 407/439 (screens the art manifests dress). So the
family row's `span: "height"` no longer draws a visible run. Gameplay (the 1997 hardness) was never involved.

`fence_runs_master.jpg`: 408, 409, 441 (two views) and 469 from above, rendered on master cf691e5ea (offscreen Vulkan via
`unreal_turn.sh`). Seen there, not this row: on 409 the east line is doubled (the 409/441 border copies S409_P08 + S441_P31, A208)
and on 469 a second line runs beside the north-south run (the cottage yard fence `S469_cottage5`/`cottage6` along its hardness
outline beside S469_P09/P10) - for whoever owns A208 / the structure sets. SCR_663 has no frame-4 rail.

A code variant for the family path (`span: "hardbox"`, run length from the placement's hardbox) was written and unit-tested but is
not proposed: it would change nothing on screen today.
