# A16: no Nanite warning on the water sheets (check of 30 Nov 2026)

Bug row A16: `M_Env_Water` (single-layer water) on the Nanite meshes `SM_Fields_*_Water_*` logged
`Invalid material [M_Env_Water] used on Nanite static mesh` (31 lines in the 15 Nov soak).

PR #126 (merged 15 Nov 2026, after that soak) fixed it at run time, not in the importer: `DinkArtSubsystem.cpp`
(`DinkApplyEnvironmentMaterials`) sets `bDisallowNanite` on the component BEFORE `SetMaterial`, so the PSO precache
audit never sees the water material on a Nanite component. The mesh assets keep Nanite on; nothing else draws them with
single-layer water. No importer change is needed and this PR changes no code or asset.

Evidence (rendered capture on master 5d28156c1 content, offscreen Vulkan at the play camera, `unreal_turn.sh`):
`dink.Goto 471` (the Stonebrook fields' stream) and `dink.Goto 438` (its pond screen), 8 s each, then 13 more screens.
The game log of that run has **0** lines `Invalid material` (and none in the other rendered logs of 26-30 Nov).

| file | what |
|---|---|
| `scr471_master.jpg` | SCR_471: the stream sheet drawn with the water material (no look change intended or made) |
| `scr438_master.jpg` | SCR_438 |

Not checked: a full soak (every water screen); the frames are for the record, there is no before/after (nothing changed).
