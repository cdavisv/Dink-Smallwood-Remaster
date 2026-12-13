# Screen-entry hitches in the packaged game (A57, A15, A180): before / after

Streams perf-2 (30 Nov 2026) and perf-3 (12 Dec 2026). All runs: packaged Linux Development build, `dink.Perf.Fixes`
as named, default scalability, 2560x1440, offscreen Vulkan, `Scripts/perf/run_bench.sh packaged`, route
`make_route.py --levels -1` with the stops 438 650 530 439 419 229 278 156 (the screen-entry stops this branch adds to
`EXTRA_STOPS`), two laps. Before and after are built from the SAME master (cf691e5ea): `m_*` = master, `a1` = master +
this branch. Each cell: longest frame of the stop's entry segment on lap 1 / lap 2 / walk lap 1 / walk lap 2 in ms (count
of frames over 33 ms), then the mean GPU ms of the steady segment.

| stop | master, Fixes 0 | master, Fixes 1 (default) | this branch, Fixes 1 |
|---|---|---|---|
| stonebrook_exterior_438 | 117 (1) / 25 / 18 / 18, 15.97 | 57 (1) / 20 / 59 (1) / 18, 15.94 | 56 (1) / 20 / 60 (1) / 18, 15.89 |
| coast_650 | 151 (1) / 33 (1) / 18 / 19, 15.52 | 81 (1) / 20 / 65 (1) / 18, 15.64 | 71 (1) / 19 / 65 (1) / 17, 15.50 |
| town_terris_530 | 144 (1) / 25 / 54 (3) / 18, 15.20 | 96 (2) / 20 / 17 / 18, 15.25 | 89 (1) / 20 / 18 / 17, 15.11 |
| stonebrook_439 | 49 (1) / 28 / 20 / 20, 14.89 | 38 (1) / 22 / 195 (1) / 20, 14.94 | 35 (1) / 31 / 137 (1) / 20, 14.87 |
| joppa_419 | 378 (1) / 250 (1) / 16 / 17, 13.12 | 274 (2) / 247 (1) / 17 / 17, 13.10 | **172 (1) / 153 (1)** / 16 / 16, 12.92 |
| joppa_basement_229 | 771 (1) / 759 (1) / 0 / 0, 12.95 | 737 (1) / 750 (1) / 0 / 0, 11.27 | **510 (1) / 507 (1)** / 0 / 0, 11.16 |
| screen_278 | 132 (1) / 106 (1) / 19 / 18, 14.42 | 95 (1) / 103 (1) / 18 / 18, 14.51 | **69 (1) / 65 (1)** / 18 / 18, 14.33 |
| screen_156 | 122 (1) / 113 (1) / 15 / 15, 12.85 | 110 (1) / 105 (1) / 16 / 15, 12.83 | **85 (1) / 74 (1)** / 15 / 15, 12.80 |

Frames over 33 ms on the whole route: master Fixes 1: 17, this branch: 15. GPU time is unchanged (within 0.2 ms).

## What was found

- The hitch that repeats on EVERY entry of 419, 229, 278, 156 (and 440) is the original-hardness screen admission
  (`Dink_Story_Tick`), not the neighbour dressing. Those are the 38 screens with collision-fitted barrels; the cost
  grew by about 85 ms per barrel (229 holds eight). `DinkFamilyCollisionFit::ReadCookedGeometry` walked and hashed all 16648
  cooked triangles of the photoreal barrel several times per barrel on each entry (prepare, validate, each currency check).
- With `dink.Perf.Fixes 1` the budgeted neighbour dressing never called `ApplyWaterBlockers`, so the drawn-waterline
  player-only blockers (e8374327a) were missing on the screens around the player in the default game.
- One heavy neighbour screen in view was still dressed in one piece (Terris 530: 58 ms in one call, A180).

## What changed (all under `dink.Perf.Fixes`, presentation and timing only)

- `ReadCookedGeometry` keeps a read by identity: the same mesh, body setup, `BodySetupGuid`, implicit object, particle and
  triangle counts and double-sided flag hand back the kept geometry (the raw back-face cull flag is read fresh). Any change
  of identity reads the triangles again; a refused read is never kept; game thread only. Test
  `Dink.Perf.CookedReadCache.SameAsFresh`: a Fixes-0 read, the first Fixes-1 read and the kept read are identical in every
  field, and the kept read is at least ten times faster.
- A neighbour screen is dressed in steps (town houses, forest, relief, water blockers, decals, then the family placements
  one by one and the decor screens: `UDinkArtFamilySubsystem::ApplyScreenUntil`). A screen the camera sees is dressed within
  `dink.Perf.NeighbourInViewBudgetMs` (6) per frame; the entered screen and any screen within 15 m of the player are still
  dressed to the end at once (their collision and player-only blockers are complete before gameplay reads them). Test
  `Dink.Perf.FamilySplit.SameAsWhole`: piecewise dressing ends exactly as one `ApplyScreen` call.
- The water blockers are a step of the budgeted path again.
- `DINK_PERF_SCOPE` timing scopes on the screen-entry hardness path (`Dink_Hard_*`, `Dink_Story_ScreenEntered`,
  `Dink_Story_EnterPlacements`, `Dink_Play_ApplyCollision`, `Dink_Env_Apply*`).

## What is left (not in this change)

The entry of 229 still takes about 500 ms; the new scopes show where: `Dink_Hard_PrepareInitial` 488 ms, of which
`Dink_Hard_PreparePhysics` 149 ms and `Dink_Hard_PrepareFit` 146 ms; 419 137 ms, 156 56 ms, 278 45 ms in the same scope.
On 530, 650 and 438 `Dink_Play_ApplyCollision` (the physical play layer's collision) takes 45-57 ms on entry. Both are
the next targets for A57.
