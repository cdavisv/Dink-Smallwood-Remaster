# Scenery during travel, 15 December 2026

## Collision verification and the 246 m approach

The earlier 192.98 ms frame happened during the first crossing into 469 after a teleport. Collision admission used 144.90 ms of game-thread time. Reading the layer took 43.13 ms and verifying inputs took 100.62 ms. The GPU sample was 28 ms. The incident occurred under high I/O pressure. These nested measurements locate the slow calls but cannot tell how much time the thread spent descheduled.

The preloaded Linux game now asks the operating system to keep the relevant pages of the mounted pak in memory. The request covers both shared tables and the descriptor and three vision layers for each marked screen. It includes the serialized header and compressed payload, with a 2 MiB total allowance counting page rounding and overlap. It releases the mappings at world teardown and never changes the process lock limit. A denied lock, a loose file or a different platform still uses the normal Unreal file path. Both creation and rearming read the live files and check the current world geometry. Verification reuses a bounded read buffer between calls. The game never consumes bytes from the mapping.

The first shoreline visit now uses a reflection target allocated at startup when the current settings allow planar reflections and the map has shores. Only a visible shoreline triggers a capture. The initial scatter load also requests instanced mesh pipelines for the actual vegetation materials. The starting door view cannot see every biome and skips the short grass. The normal graphics settings, vegetation density, fade bands and draw limits stay in place.

Forward preparation follows 34 seconds of movement capped at 184 m, with the existing 38 m offset and a 24 m patch radius. This gives up to 246 m at speed. Each four-cell batch goes into the queue once with its highest priority and full visible count. The immediate area and the one-cell buffer still come first. For distant work, the queue follows the intersected cells first, choosing one row at a shared edge. The prediction drops the old direction on reversal. The game can use a second ready batch on 25–32 ms frames when rendering or the GPU took at least 20 ms and gameplay used less than 9 ms. With that much spare time and frame intervals of at least 40 ms it can process three batches. On a busy game thread between 12 and 18 ms, a second batch requires a frame of 40 ms or longer and at least 18 ms of headroom relative to the render thread. The existing time limit still applies. Ready jobs on arrival can also use the last completed GPU time to estimate spare time. A frame with at least 38 ms elapsed, 30 ms spent rendering or on the GPU and less than 14 ms spent on gameplay qualifies for up to ten ready visible batches. The previous twelve-batch case for very slow frames remains. Neither path blocks on a GPU query.

### Measurements

Times are milliseconds. The Linux Development build used the same cooked river and weather content as the reference package. Tests ran offscreen with Vulkan on an RX 6800, sound off and graphics quality detection disabled. The runner kept the standard quality settings and its usual Vulkan submission flags. The 720p and 4K runs were limited to four logical CPUs. The 1080p runs used all available CPUs. Each route started in a new game process. First visits kept the original 0.32 second pause. For the cold driver run the process used an empty Mesa cache and skipped the saved Vulkan pipeline cache.

The frame columns include the landings except for peak walk. Setup includes live verification. Extra instances are peak registered details outside the previous 28-second prediction during movement. That boundary changes with speed. At 23 fps the requested interval alone is 43.5 ms. The cap tests a short landing with fewer chances to finish work. Workstation load and available CPU time varied between runs, so these timings cannot isolate the effect of an individual change.

On the original crossing into 469 at 4K and 23 fps, the recent reference recorded 55.19 ms for the frame, 2.29 ms for collision setup and 0.67 ms for verification. The updated capture recorded 51.61 ms, 2.06 ms and 0.58 ms respectively. With repeated pak eviction those measurements were 50.01 ms, 1.76 ms and 0.49 ms. The 192.98 ms outlier came from an earlier run and did not recur in the recent reference. Both updated 23 fps runs missed the farthest woodland band, although all nearby grass was ready before movement.

| Route | Frames | Frame p99 | Peak frame | Peak walk | GPU p99 | Collision setup | Input checks | Extra instances |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Reference, 720p first visits | 337 | 70.2 | 79.2 | 79.2 | 38.1 | 4.22 | 1.88 | — |
| Reference, 720p dense riverbank | 613 | 46.4 | 57.0 | 57.0 | 27.9 | 5.79 | 3.08 | — |
| Reference, 4K at 23 fps | 215 | 55.9 | 58.8 | 58.8 | 46.6 | 8.48 | 2.77 | — |
| 720p first visits, disk pressure | 483 | 96.9 | 271.6 | 174.5 | 19.2 | 78.23 | 0.55 | 747 |
| 720p first visits, CPU pressure | 140 | 150.9 | 160.4 | 160.4 | 29.1 | 9.80 | 1.77 | 55 |
| 720p first visits, isolated | 543 | 20.4 | 27.3 | 23.5 | 19.1 | 1.54 | 0.67 | 747 |
| 720p first visits, cold driver | 372 | 51.2 | 67.9 | 67.9 | 24.2 | 4.75 | 2.67 | 747 |
| 720p returns | 638 | 30.5 | 37.8 | 35.0 | 19.1 | 3.78 | 1.89 | 450 |
| 720p dense riverbank | 643 | 47.9 | 123.5 | 123.5 | 19.0 | 6.85 | 2.26 | 706 |
| 720p dense riverbank, repeat | 901 | 20.4 | 25.4 | 24.8 | 14.7 | 2.04 | 0.63 | 845 |
| 1080p house, village and forest | 1640 | 31.2 | 58.5 | 44.1 | 19.4 | 1.70 | 1.06 | 764 |
| 1080p riverbank, heavy rain | 717 | 37.2 | 138.9 | 47.9 | 19.9 | 3.04 | 1.66 | 795 |
| 1080p rapid reset | 307 | 22.8 | 26.8 | 22.8 | 21.8 | 1.54 | 0.58 | 359 |
| 4K first visits, 60 fps cap | 353 | 66.7 | 95.7 | 67.6 | 28.8 | 5.68 | 2.66 | 764 |
| 4K first visits, 23 fps cap | 211 | 52.1 | 55.9 | 54.1 | 31.1 | 4.18 | 0.65 | 747 |
| 4K at 23 fps with repeated eviction | 212 | 52.1 | 79.8 | 79.8 | 32.0 | 2.17 | 0.57 | 747 |

### Checks and limits

The 13 runs with the final executable recorded 7,160 frames including 4,446 on foot. The 50 ms target did not hold across all workloads. The isolated first visits, dense riverbank repeat, return teleports and rapid reset stayed within the target. All four had zero missing or newly built cells in range during movement, all with scripts enabled. The isolated four-CPU first visits excluded other Unreal jobs and had a 27.29 ms peak. The dense repeat had a 25.45 ms peak under lighter host load. The highest extra count was 845 on that route. The game reported zero synchronous package loads across the timed routes. Scenery preparation at startup took about 2.9–11.8 seconds across those runs.

The separate 1080p screenshot run showed grass at the doorway, ferns on both sides of the woodland crossing, and reeds and reflections on arrival at the stream. The first field and basement exit frames were closer to the character than the settled view. The first field view also brightened as the exposure settled. Changing camera distance and lighting limit direct image comparisons. These checks cannot rule out visible changes on every frame or on other routes.

All 174 supporting native and Python tests passed. The broader Unreal suite passed 65 of 65 tests before the final scheduling adjustment. Two tests reported warnings for a deliberately missing mesh and a network connectivity timeout. The landscape suite passed 19 of 19 on the final revision without warnings. The Linux game and editor both built. The packaged game used the existing cooked river and weather assets to keep the content consistent across measurements.

### What still stutters

- Under forced file eviction at 4K, the first field crossing into 469 recorded 1.76 ms of collision setup and 0.49 ms of input checks. The worst setup anywhere in that run was 2.17 ms. The woodland walk reached 221 instances beyond the 22-second lead but missed the new 28-second check. No cell finished in range while walking. A pipeline hitch occurred on frame 381. Frame 395 took 79.84 ms as the player entered 280, including 32.16 ms in `Dink_Story_EnterPlacements`. These are separate events.
- On the 720p run with the most disk contention the ten-second Linux full I/O pressure reading averaged 47.9% during the route. Only 7 of 25 requested shared vegetation textures were ready when testing began. The field had a 271.56 ms frame with two slow pipeline creations. File checks stayed below 0.56 ms but total collision setup reached 78.23 ms in that segment. The exact cause outside the measured reads remains unresolved. The woodland landing had a 210.1 ms frame with 193.9 ms in story placement. After only four landing frames, two frames of walking had pending grass and 49 cells finished in range. This run missed the readiness and timing targets.
- With an empty driver cache all four landing segments stayed below 46 ms and all 320 walking frames had the full nearby grass window. The slowest walking frame took 67.9 ms including 62.1 ms in story placement. The 4K run with the 60 fps cap registered vegetation beyond the former maximum prediction on all four walks. The first village view still had a 95.65 ms frame including 87 ms on the render thread.
- The four-CPU return route passed the full checks, with no late grass or pipeline hitches and a 37.79 ms peak. The first dense riverbank run had three slow pipeline creations during walking. Its 123.51 ms peak occurred on the turn. In the separate heavy rain run, the logs showed full precipitation and a live mirror outdoors, then neither indoors. The worst walk took 47.9 ms, but a basement cut took 138.89 ms with a slow pipeline creation.
- With less I/O pressure but heavy CPU contention the repeat on four logical CPUs started with all textures ready. Linux CPU pressure averaged 43% over the sampled intervals, and GPU utilization averaged 24%. The 160.42 ms peak had a 21.11 ms GPU sample. The grass missed all four landing deadlines and 90 cells finished in range. Only the woodland walk reached beyond the 28-second prediction.
- On the 1080p house, village and forest route all 532 walking frames had nearby grass ready. Frame time on foot was 29.8 ms at the 99th percentile with one frame over 33.4 ms. The slowest frame was at the stream cut. The rapid reset test drained the resident grass batches at zero density and restored the window before walking. Its 307 frames peaked at 26.77 ms.

### Residency and work under load

For a separate check, each test used its own independent copy of the 3,753-page pak. After startup a helper requested eviction of only that file every quarter second and sampled residency immediately afterward. With page locking off, zero pages remained after all 92 attempts. With locking on, 119 pages remained after all 95 attempts in the paired run. The game reported 154 of 154 files locked and 932 KiB charged, counting overlapping mappings. Verification peaked at 1.62 ms off and 1.82 ms on. This shows that the pages survived eviction. The 193 ms frame did not reproduce in the control.

Both early runs of the same binary missed the extended woodland reach. During the next iteration at 4K one cell finished when movement began and the slowest frame took 101.5 ms, including 94.3 ms on the render thread. During a separate four-CPU 720p run, host load averaged about 31 on 12 hardware threads at launch. The 240.1 ms frame had a 23.7 ms GPU sample. Verification peaked at 7.52 ms, setup peaked at 12.72 ms and 147 cells finished in range during movement. The last change adjusted the ready work limits and the priority of two rows that share an edge. The original 192.98 ms recording fails the new 10 ms collision guard on all three scopes.

## First outdoor frames and the 214 m approach

### What changed

- At startup the preloaded game counts all pages of loaded static Nanite meshes, including root pages as a margin. Up to 64 MiB fits in half of a 128 MiB streaming pool. Larger sets retain the 512 MiB default. The game respects existing user and device overrides. This map had 49.8 MiB of pages. Vulkan reported a 192 MiB cluster buffer including root space, down from 576 MiB. The 384 MiB saving applies specifically to the cluster buffer.
- When the smaller pool fits, the game requests the first streaming pages of the loaded Nanite resources during setup. It found 22 streamable meshes here. With a valid exterior exit from the starting room, it also queues one transient 384×216 view at that door. The view goes away on the next tick. No pixels are read back and the camera and pawn stay in the room. It moves some rendering and pipeline creation to startup and adds one offscreen draw. It is never scheduled on a subsequent teleport.
- The default limit drops from twelve to six texture copies per frame. The target for streamed distance field uploads drops from 8 MiB to 2 MiB per frame. An individual upload can exceed that target. The base distance field stays available. High resolution lighting and texture details may take more frames to settle. The settings apply only in preloaded games. Launch with `-DPCVars=dink.Perf.TravelGPU=0` to opt out of renderer changes including the startup view.
- Two more 24 m radius patches follow movement. The leading centre offset follows 28 seconds of velocity, capped at 152 m. Combined with the 38 m base offset, preparation now reaches up to 214 m from the camera. The count beyond the old 182 m window excludes all seven previous patches. Visible density, culling distances and fades are unchanged. A set removes duplicate worker groups while preserving the first request in priority order. When a rapid return is possible the parked field keeps its shadow flags outside the culling margin, avoiding two rounds of proxy rebuilds.
- The benchmark records new runtime pipeline creations and slow creations per sampled frame. Pending background requests have separate counters. The graphics interface time (RHI) and pipeline counts now appear in the hitch report. Use the GPU and RHI samples as context. Their work overlaps and can land in adjacent samples.

### Investigating the 231 ms wait

The original field frame took 231.47 ms. In the first pass here, before the startup view and mesh prefetch, a similar frame took 238.48 ms, with 227.97 ms on the graphics interface and a GPU sample of 32.92 ms. The grass backlog, synchronous package count and runtime pipeline creation count were all zero on that frame. The two preceding frames with pipeline work had 5 and 27 creations. High I/O pressure coincided with this run. The woodland walk started with unfinished grass and 27 late cells. The village had a 399 ms frame, including 384 ms on the game thread. These failures are included below.

A separate Unreal Insights trace of the reference showed Vulkan queue submission waits of up to 51 ms during a fresh shader-cache route. Longer waits also occurred during initialization and resource teardown. Neither trace captured the original 231 ms frame. There is no evidence that one specific shader or asset explains the whole stall. A separate comparison of coarse shadow page settings showed inconsistent GPU results, so coverage on those pages is unchanged.

### How to read the measurements

These are offscreen Linux Development runs on a shared RX 6800 using Vulkan, 1280×720 unless marked 4K, 60 fps limit except for the 23 fps test of the movement deadline, full foliage and scripts, with sound off. Four logical CPUs were used for first visits, returns and the dense bank. The house and forest route and rapid reset used the normal CPU configuration. The 4K setting is 3840×2160. The machine had substantial variations in GPU occupancy, memory pressure and disk wait. These are observations from individual runs. They cannot establish an isolated speedup.

The local target was a maximum of 50 ms across first visits and returns, including each landing. The full-route table includes the pauses before moving. Walking includes the door exit and all walk segments. The first pass had the new budgets and range, before outdoor rendering and mesh prefetch were added. The reference is the preceding 182 m build. The startup view build had mesh prefetch and a single offscreen render. In its 4K test the GPU took around 42 ms at the bank while the render thread sometimes took only 15 ms. All nearby cells were ready, but the last walk ended before any extra detail beyond 182 m had registered.

The final build uses the last completed GPU timing alongside render thread time. When frames take at least 32 ms, the game thread took under 12 ms and either renderer measurement reached 20 ms, walking can register two groups in the original work budget. At 50 ms that rises to three. Three are also allowed from 40 ms when the GPU took at least 32 ms. An old GPU sample alone cannot raise the limit on a fast frame. Neither the 3 ms budget nor the priority of nearby cells changed.

### Results on the final build

The 720p first-visit route reached all four targets. The first field peaked at 93.35 ms (89.20 ms on the graphics interface, 77.22 ms GPU). The village landing still took 87.52 ms on its slowest frame. The whole run created 30 pipelines at runtime, ten in the field landing. Unreal classified none as slow creations. No synchronous package load or unfinished grass was recorded on the peak field frame. These measurements miss the 50 ms target.

The 4K first-visit check ran with substantially more free video memory than the 4K reference. It peaked at 35.03 ms overall and 26.78 ms in the field. The last bank walk registered up to 635 extra detail instances and all four walks passed the readiness checks. This sample did not recreate the earlier 42 ms GPU load. The arrival automation also covers a 44 ms frame with 42 ms GPU time, 15 ms rendering CPU time and a 4 ms game thread. It requires three groups to be allowed in that situation and one when an old GPU measurement coincides with a fast frame or the game thread is busy.

In separate screenshots, distant houses, water, trees and plants were present in the first field view. Grass coverage remained continuous after a reversal and the forest canopy left the player visible. The camera distance, pose, exposure and fine edges continued to settle after the cuts. Screenshot readback blocks the render path, so those runs are excluded from frame-time measurements.

In the separate return test, the first field landing peaked at 20.85 ms. The immediate field return from the basement peaked at 20.84 ms, the subsequent walk at 22.14 ms, the bank landing at 21.56 ms and the second stream visit at 18.47 ms. All immediate returns had zero newly built or pending cells in range. Frame p99 was 20.1 ms and GPU p99 was 16.3 ms. One of 679 frames exceeded 33.4 ms. That exception was 63.55 ms during the initial walk. The RHI and GPU samples on that frame were 13.06 and 11.80 ms, respectively.

One of the final dense runs held 60 fps over 887 frames. The three crossings peaked at 23.48, 21.25 and 25.40 ms within two frames of the boundary. The route recorded one frame above 33.4 ms. Its reference had 59 such frames across 727 samples, but also higher shared GPU utilization. The difference is not a controlled speedup.

An additional 4K run capped at 23 fps left about eight frames per landing. It passed coverage on all four walks, including 635 extra details at the bank. At the 437 to 469 boundary a 192.98 ms walking frame had a game-thread time of 151.57 ms, GPU sample of 28.00 ms and RHI time of 7.49 ms. Collision setup accounted for 144.9 ms, including 100.6 ms verifying inputs and 43.1 ms loading the source. No synchronous package load, pipeline creation, garbage collection or pending grass was recorded on that frame. Live verification of the collision inputs remains in place. This separate bottleneck can still produce long frames when files are slow to read.

The second dense capture averaged 60 fps across 899 frames. Its frame p99 was 18.9 ms, GPU p99 14.9 ms and maximum 32.96 ms. No frame exceeded 33.4 ms. The three crossings peaked at 23.18, 21.04 and 22.09 ms. Up to 699 registered details lay outside the old window. In contrast, the earlier run with the startup view and the old scheduler peaked at 108.86 ms during a walk with the shared GPU averaging 98.6% busy. Activity outside the game affects the results.

The house, village and forest run averaged 60 fps over 1,688 frames, peaking at 21.0 ms. The rapid reset run peaked at 24.0 ms. Disabling vegetation removed all resident groups. Enabling it restored the field with no backlog before the walk to 469.

### Detail coverage on the final build

Each row reports the number of frames while moving, the extra registered plants or shoreline details at the busiest point beyond the old window, cells first built inside draw distance while moving, frames still missing grass during movement, synchronous package loads for the entire run, and the highest number of resident batches. These counters measure preparedness. They cannot detect every visible change in shading or texture quality.

| Route | Walking frames | Extra detail peak | Late cells | Backlog frames | Sync loads | Batches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First visits | 445 | 635 | 0 | 0 | 0 | 223 |
| Returns | 362 | 635 | 0 | 0 | 0 | 183 |
| Dense bank | 599 | 699 | 0 | 0 | 0 | 183 |
| Dense repeat | 587 | 656 | 0 | 0 | 0 | 183 |
| House and forest | 546 | 469 | 0 | 0 | 0 | 219 |
| Rapid reset | 130 | 235 | 0 | 0 | 0 | 182 |
| 4K first visits | 336 | 635 | 0 | 0 | 0 | 222 |
| 4K, 23 fps limit | 180 | 635 | 0 | 0 | 0 | 222 |

Across 3,185 recorded walking frames the game registered 0 late grass cells. The measured runs recorded 0 synchronous package loads.

### Full route

| Recording | Frames | fps | Frame p99 ms | Worst ms | GPU p99 ms | Peak RHI ms | Over 33.4 ms | Over 50 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4K at 23 fps, deadline test | 212 | 22.7 | 79.7 | 193.0 | 37.4 | 23.4 | 209 | 4 |
| First visits, final | 504 | 56.4 | 66.7 | 93.3 | 38.6 | 94.3 | 10 | 7 |
| Returns, final | 679 | 59.8 | 20.1 | 63.5 | 16.3 | 17.7 | 1 | 1 |
| Dense, final | 899 | 60.0 | 18.9 | 33.0 | 14.9 | 16.6 | 0 | 0 |
| House and forest, final | 1688 | 60.0 | 18.2 | 21.0 | 15.2 | 19.4 | 0 | 0 |
| Rapid reset, final | 305 | 59.4 | 22.9 | 24.0 | 20.8 | 22.2 | 0 | 0 |
| 4K first visits, final | 392 | 44.1 | 29.2 | 35.0 | 24.6 | 30.9 | 1 | 0 |
| Original field hitch | 354 | 40.4 | 39.0 | 231.5 | 35.1 | 223.5 | 29 | 2 |
| First visits, reference | 534 | 59.8 | 21.2 | 27.8 | 20.6 | 20.0 | 0 | 0 |
| First visits, first pass | 328 | 32.6 | 257.5 | 399.0 | 36.0 | 228.0 | 67 | 17 |
| First visits, startup view | 296 | 32.6 | 68.3 | 109.8 | 65.7 | 108.1 | 105 | 21 |
| First visits, no warmup repeat | 519 | 56.7 | 28.6 | 57.5 | 27.6 | 60.6 | 2 | 1 |
| First visits, startup view repeat | 334 | 37.1 | 44.0 | 48.1 | 41.7 | 45.1 | 13 | 0 |
| Returns, reference | 470 | 41.0 | 33.6 | 46.4 | 33.2 | 44.7 | 6 | 0 |
| Returns, startup view | 419 | 36.3 | 58.6 | 112.5 | 19.8 | 105.2 | 88 | 10 |
| Dense, reference | 615 | 40.9 | 37.8 | 61.6 | 33.2 | 40.9 | 32 | 1 |
| Dense, startup view | 395 | 25.7 | 78.0 | 108.9 | 75.8 | 108.5 | 249 | 64 |
| Dense, repeat reference | 727 | 48.4 | 80.8 | 104.2 | 82.0 | 105.7 | 59 | 26 |
| Dense, final repeat | 887 | 60.0 | 19.9 | 34.0 | 13.3 | 16.1 | 1 | 0 |
| House and forest, startup view | 1556 | 55.6 | 33.8 | 45.7 | 22.4 | 37.2 | 19 | 0 |
| Rapid reset, startup view | 204 | 38.6 | 60.3 | 61.6 | 60.5 | 60.1 | 21 | 13 |
| First visits, 4K reference | 162 | 17.2 | 128.4 | 221.5 | 74.8 | 206.0 | 162 | 107 |
| First visits, 4K startup view | 218 | 24.8 | 54.9 | 70.2 | 53.8 | 68.5 | 208 | 5 |

### Walking

| Recording | Frames | fps | Frame p99 ms | Worst ms | GPU p99 ms | Peak RHI ms | Over 33.4 ms | Over 50 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4K at 23 fps, deadline test | 180 | 22.6 | 61.4 | 193.0 | 32.9 | 21.5 | 178 | 3 |
| First visits, final | 445 | 58.8 | 29.0 | 72.5 | 21.4 | 70.8 | 3 | 2 |
| Returns, final | 362 | 59.7 | 19.5 | 63.5 | 13.9 | 15.0 | 1 | 1 |
| Dense, final | 599 | 60.0 | 18.7 | 23.2 | 14.8 | 16.5 | 0 | 0 |
| House and forest, final | 546 | 60.0 | 17.9 | 21.0 | 14.6 | 12.4 | 0 | 0 |
| Rapid reset, final | 130 | 60.0 | 18.5 | 23.1 | 14.6 | 14.8 | 0 | 0 |
| 4K first visits, final | 336 | 44.4 | 28.6 | 32.3 | 23.6 | 25.9 | 0 | 0 |
| Original field hitch | 310 | 41.8 | 36.7 | 39.4 | 33.9 | 34.8 | 20 | 0 |
| First visits, reference | 457 | 60.1 | 19.7 | 21.4 | 14.4 | 16.0 | 0 | 0 |
| First visits, first pass | 292 | 36.5 | 157.3 | 389.3 | 35.6 | 76.9 | 57 | 11 |
| First visits, startup view | 256 | 33.1 | 69.9 | 109.8 | 64.7 | 108.1 | 86 | 17 |
| First visits, no warmup repeat | 449 | 57.3 | 27.6 | 57.5 | 27.5 | 60.6 | 2 | 1 |
| First visits, startup view repeat | 289 | 37.8 | 34.1 | 40.8 | 31.1 | 33.1 | 5 | 0 |
| Returns, reference | 250 | 40.7 | 32.0 | 32.7 | 30.9 | 31.9 | 0 | 0 |
| Returns, startup view | 216 | 34.4 | 55.7 | 59.2 | 19.2 | 29.1 | 58 | 6 |
| Dense, reference | 393 | 39.3 | 39.6 | 61.6 | 33.5 | 40.9 | 24 | 1 |
| Dense, startup view | 252 | 24.5 | 85.9 | 108.9 | 81.5 | 108.5 | 180 | 46 |
| Dense, repeat reference | 529 | 53.2 | 50.2 | 80.9 | 45.1 | 80.4 | 26 | 6 |
| Dense, final repeat | 587 | 60.0 | 18.8 | 25.4 | 13.3 | 16.1 | 0 | 0 |
| House and forest, startup view | 476 | 53.2 | 34.5 | 39.1 | 19.9 | 25.6 | 8 | 0 |
| Rapid reset, startup view | 91 | 42.9 | 30.9 | 41.0 | 25.9 | 26.1 | 1 | 0 |
| First visits, 4K reference | 140 | 17.3 | 131.7 | 221.5 | 74.4 | 206.0 | 140 | 90 |
| First visits, 4K startup view | 188 | 25.2 | 47.8 | 49.6 | 43.6 | 48.0 | 178 | 0 |

### Outdoor handoffs

| Recording | Stop | Frames | Worst ms | RHI on worst frame | GPU on worst frame | Pipelines created | Slow creations | Remaining cells |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4K at 23 fps, deadline test | field | 8 | 45.31 | 6.04 | 28.56 | 7 | 0 | 0 |
| 4K at 23 fps, deadline test | bank | 8 | 49.20 | 11.38 | 30.57 | 3 | 0 | 0 |
| First visits, final | field | 7 | 93.35 | 89.20 | 77.22 | 10 | 0 | 0 |
| First visits, final | bank | 20 | 28.86 | 8.89 | 12.43 | 3 | 0 | 0 |
| Returns, final | cold | 20 | 20.85 | 6.12 | 12.05 | 10 | 0 | 0 |
| Returns, final | return | 20 | 20.84 | 17.71 | 19.20 | 0 | 0 | 0 |
| Returns, final | bank | 20 | 21.56 | 14.54 | 16.15 | 4 | 0 | 0 |
| Returns, final | stream_again | 90 | 18.47 | 8.02 | 12.72 | 0 | 0 | 0 |
| Dense, final | back | 90 | 22.25 | 7.55 | 12.50 | 0 | 0 | 0 |
| House and forest, final | return | 121 | 19.18 | 6.40 | 11.95 | 0 | 0 | 0 |
| 4K first visits, final | field | 14 | 26.78 | 23.03 | 23.74 | 7 | 0 | 0 |
| 4K first visits, final | bank | 14 | 28.11 | 21.63 | 24.53 | 3 | 0 | 0 |
| Original field hitch | field | 5 | 231.47 | 223.46 | 30.04 | — | — | 0 |
| Original field hitch | bank | 11 | 37.60 | 21.03 | 27.71 | — | — | 0 |
| First visits, reference | field | 18 | 27.82 | 10.50 | 12.24 | — | — | 0 |
| First visits, reference | bank | 20 | 24.52 | 9.15 | 12.57 | — | — | 0 |
| First visits, first pass | field | 5 | 238.48 | 227.97 | 32.92 | 32 | 0 | 0 |
| First visits, first pass | bank | 13 | 49.67 | 29.73 | 33.27 | 4 | 0 | 0 |
| First visits, startup view | field | 10 | 46.67 | 43.68 | 45.02 | 9 | 0 | 0 |
| First visits, startup view | bank | 8 | 61.20 | 58.58 | 57.75 | 3 | 0 | 0 |
| First visits, no warmup repeat | field | 18 | 29.82 | 3.74 | 11.78 | 36 | 0 | 0 |
| First visits, no warmup repeat | bank | 18 | 26.16 | 11.55 | 12.73 | 4 | 0 | 0 |
| First visits, startup view repeat | field | 12 | 33.16 | 31.06 | 34.05 | 7 | 0 | 0 |
| First visits, startup view repeat | bank | 11 | 44.73 | 42.76 | 43.91 | 3 | 0 | 0 |
| Returns, reference | cold | 13 | 33.62 | 29.63 | 33.09 | — | — | 0 |
| Returns, reference | return | 14 | 33.03 | 30.95 | 35.13 | — | — | 0 |
| Returns, reference | bank | 11 | 46.43 | 44.67 | 43.14 | — | — | 0 |
| Returns, reference | stream_again | 58 | 35.31 | 33.38 | 33.30 | — | — | 0 |
| Returns, startup view | cold | 8 | 85.22 | 15.31 | 16.73 | 10 | 0 | 0 |
| Returns, startup view | return | 12 | 40.93 | 5.46 | 11.13 | 0 | 0 | 0 |
| Returns, startup view | bank | 14 | 34.48 | 16.27 | 15.09 | 4 | 0 | 0 |
| Returns, startup view | stream_again | 57 | 48.69 | 43.82 | 16.47 | 0 | 0 | 0 |
| Dense, reference | back | 72 | 29.95 | 15.69 | 20.93 | — | — | 0 |
| Dense, startup view | back | 56 | 74.95 | 87.52 | 70.71 | 0 | 0 | 0 |
| Dense, repeat reference | back | 67 | 104.19 | 105.67 | 90.37 | — | — | 0 |
| Dense, final repeat | back | 90 | 22.68 | 7.01 | 9.89 | 0 | 0 | 0 |
| House and forest, startup view | return | 120 | 20.33 | 11.06 | 14.13 | 0 | 0 | 0 |
| First visits, 4K reference | field | 6 | 76.49 | 43.48 | 56.74 | — | — | 0 |
| First visits, 4K reference | bank | 5 | 91.12 | 46.83 | 46.97 | — | — | 0 |
| First visits, 4K startup view | field | 8 | 45.58 | 40.95 | 44.74 | 7 | 0 | 0 |
| First visits, 4K startup view | bank | 7 | 55.42 | 53.02 | 49.65 | 3 | 0 | 0 |

### Diagnostic runs before the scheduling correction

The first two field trials without the startup view or geometry prefetch created 32 and 36 runtime pipelines in the landing interval. The first run with the startup view created 9. Its landing peaked at 46.67 ms. The whole route still missed the 50 ms limit when a walking frame in the village reached 109.75 ms. Total system video memory use, sampled once per second, averaged 16,153 MiB of 16,368 MiB across the nine samples in the measured route. This includes unrelated processes.

The immediate field return after the basement peaked at 40.93 ms, with zero new pipelines or missing grass cells. That walk reached 55.32 ms. The longest frame on the route was 112.55 ms, about half a second into the room, with 105.22 ms reported on the graphics interface and 12.34 ms on the GPU. The graphics interface spike remains unresolved. The original 231 ms wait was absent from these updated measurements. That does not rule out a recurrence.

A separate test started with a fresh Mesa shader cache and Unreal tracing enabled. The first field needed 7 new pipelines and peaked at 50.16 ms. The immediate field return peaked at 27.39 ms with zero new pipelines. Its walk peaked at 30.06 ms. The whole diagnostic peaked at 54.34 ms across 854 frames. Both reported slow pipeline creations occurred in the room. Trace runs are separate because recording changes frame times.

The 4K reference missed its woodland deadline by five cells and did not prepare distant details on the village walk. Its worst frame took 221.46 ms during that walk. It is a failed coverage check. The 4K reference averaged 16,329 MiB in use across the system.

### Verification

The final game and editor compiled. All 59 Unreal automation checks passed, including the new GPU timing, memory bound, priority and far-range cases. There was one warning from the deliberate missing-mesh fixture. An earlier pair of editor jobs collided while writing the temporary asset registry. The full suite was rerun exclusively. The 150 selected Python and native checks passed. The route checker rejected 20 intentionally damaged copies of the first-visit capture and reported the original 231.47 ms frame when run with the 50 ms threshold.

## GPU work and the 182 m approach

The game now prepares two more overlapping patches along the actual direction of movement. At full speed the last patch reaches 182 m from the camera. The texture request leads by up to 120 m. Changing direction discards obsolete requests. The extra range is for preparation, with unchanged visible foliage density and material fades.

### Where the work moved

- On this map nine dense grass meshes use materials that collapse every vertex to the pivot by 37 m. Their individual instances now stop at 38 m, with a metre of slack. This avoids processing the invisible outer band up to 46 m. Every slot must support the full fade. Missing, partial or invalid material settings keep the old limit. The component margin and 54 m sparse detail range stay in place.
- In a preloaded game the distant cloud shadow map is capped at 384 pixels per side, down from 512 on this map. This can soften broad cloud shadows. The main view, ground shadows and the visible sky retain their original resolution. The renderer can capture 160 Lumen surface cards per frame instead of 300. The texture streamer can start up to 12 texture transfers per frame where it previously had no limit. Lighting and texture updates can take more frames to converge after a cut.
- Existing overrides and the low texture preset take priority. The editor skips the renderer overrides. Use `-DPCVars=dink.Perf.TravelGPU=0` at startup for an independent check of the renderer settings. It leaves the grass culling and prediction changes in place.
- While following the pawn, a return to an exterior now restores the outdoor sky, fog and lighting from the physical destination. The logical screen update can trail the character by a quarter of a second. A camera cut takes the destination exposure bias immediately, while walking retains the gradual adjustment. Room cards and scripts still follow normal activation.

On the first woodland visit at about 15 fps, the renderer allowed only five frames during the 0.32 s pause. The old cap of eight groups per frame could never finish all 49. The game can now publish up to 12 ready groups within the same time budget on a stationary landing. This requires a visible backlog, a previous frame of at least 50 ms, at least 40 ms on the render thread and less than 12 ms on the game thread. Near the retirement threshold the limit falls back to eight. The change cannot increase the existing upper bound on resident groups. Walking, border crossings and speculative work keep their usual limits.

### Measurement conditions

These are local observations from a shared RX 6800 workstation. The Linux Development executable used the same cooked assets as the previous 150 m build, Vulkan, offscreen rendering at 1280×720 (3840×2160 in rows marked 4K), a 60 fps cap, scripts enabled, full grass density and sound off. The dense, first-visit and return routes used four logical CPUs. The house and forest route and the rapid reset used normal CPU settings. Other work sometimes drove GPU utilization to 99% even with the game closed. The readings are useful for spotting stalls, with considerable run-to-run variation.

The full route includes landings. Walking rows use the named walk segments, including the door exit. GPU time is Unreal’s last available GPU sample. Game, render and graphics interface timings can overlap and refer to adjacent frames. The frame p99 target for the dense route was 33.4 ms. A passing percentile can coexist with a much longer individual frame. The 150 m build is the reference. Rows labelled “before arrival fix” use the updated renderer with the original limit on registrations. The missed deadline row is the 15 fps run that exposed the woodland issue. The delivered build also contains the new landing limit.

### Full route

| Recording | Frames | Frame p95 ms | Frame p99 ms | Worst ms | Over 33.4 ms | GPU p95 ms | GPU p99 ms | GPU peak ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dense reference, first run | 806 | 27.5 | 37.7 | 41.0 | 24 | 25.2 | 36.2 | 44.9 |
| Dense reference, second run | 792 | 23.6 | 25.8 | 42.1 | 1 | 22.5 | 24.3 | 28.5 |
| Dense reference, heavy contention | 272 | 231.2 | 272.2 | 315.5 | 91 | 224.8 | 283.6 | 330.1 |
| Dense, before lighting fix | 765 | 27.2 | 31.0 | 936.3 | 4 | 25.9 | 29.8 | 31.5 |
| Dense, before arrival fix | 901 | 18.4 | 19.4 | 27.3 | 0 | 13.0 | 15.2 | 22.1 |
| Dense reference, after delivery run | 753 | 26.4 | 45.3 | 52.5 | 13 | 22.3 | 39.2 | 45.2 |
| Dense, delivered | 846 | 22.5 | 26.0 | 32.2 | 0 | 20.2 | 22.6 | 25.4 |
| First visits, reference | 491 | 25.1 | 30.1 | 33.6 | 1 | 18.6 | 21.9 | 30.3 |
| First visits, missed deadline | 136 | 77.7 | 84.1 | 94.2 | 136 | 78.6 | 82.4 | 91.9 |
| First visits, delivered | 354 | 35.1 | 39.0 | 231.5 | 29 | 31.9 | 35.1 | 46.6 |
| Returns, reference | 426 | 35.8 | 40.0 | 54.0 | 42 | 32.1 | 34.5 | 44.8 |
| Returns, before arrival fix | 461 | 39.3 | 48.6 | 60.7 | 63 | 23.2 | 25.2 | 31.2 |
| Returns, delivered | 524 | 29.3 | 47.4 | 50.1 | 16 | 24.0 | 40.5 | 44.2 |
| House and forest, delivered | 1326 | 27.1 | 46.4 | 52.4 | 21 | 23.3 | 38.7 | 45.2 |
| Rapid reset, delivered | 229 | 31.0 | 38.5 | 41.4 | 10 | 29.3 | 33.7 | 39.2 |
| 4K first visits, before arrival fix | 226 | 45.7 | 57.5 | 118.4 | 213 | 42.6 | 49.7 | 56.7 |
| 4K first visits, delivered | 390 | 26.4 | 31.4 | 37.2 | 1 | 23.7 | 27.3 | 30.7 |

### Walking

| Recording | Frames | Frame p95 ms | Frame p99 ms | Worst ms | Over 33.4 ms | GPU p95 ms | GPU p99 ms | GPU peak ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dense reference, first run | 527 | 27.5 | 37.3 | 40.1 | 14 | 24.4 | 35.9 | 44.9 |
| Dense reference, second run | 510 | 23.9 | 25.8 | 33.1 | 0 | 22.9 | 24.4 | 28.5 |
| Dense reference, heavy contention | 165 | 250.8 | 290.9 | 315.5 | 68 | 239.3 | 291.9 | 330.1 |
| Dense, before lighting fix | 545 | 27.5 | 31.6 | 41.8 | 3 | 26.5 | 30.0 | 31.5 |
| Dense, before arrival fix | 601 | 18.3 | 19.1 | 27.3 | 0 | 12.9 | 15.2 | 19.3 |
| Dense reference, after delivery run | 479 | 27.1 | 47.1 | 52.5 | 13 | 21.8 | 40.4 | 45.2 |
| Dense, delivered | 547 | 23.2 | 25.9 | 27.7 | 0 | 21.0 | 22.8 | 25.4 |
| First visits, reference | 429 | 23.8 | 27.0 | 33.6 | 1 | 17.1 | 18.8 | 19.9 |
| First visits, missed deadline | 116 | 72.3 | 75.7 | 78.5 | 116 | 69.4 | 76.1 | 79.4 |
| First visits, delivered | 310 | 34.0 | 36.7 | 39.4 | 20 | 31.7 | 33.9 | 35.3 |
| Returns, reference | 220 | 34.4 | 37.4 | 40.1 | 18 | 30.6 | 33.1 | 34.0 |
| Returns, before arrival fix | 248 | 37.2 | 44.0 | 49.4 | 29 | 21.6 | 23.5 | 24.4 |
| Returns, delivered | 265 | 31.7 | 48.2 | 50.1 | 13 | 24.7 | 42.4 | 44.2 |
| House and forest, delivered | 410 | 28.5 | 46.4 | 48.8 | 8 | 24.1 | 38.4 | 42.0 |
| Rapid reset, delivered | 99 | 27.8 | 28.7 | 28.8 | 0 | 21.4 | 23.8 | 24.4 |
| 4K first visits, before arrival fix | 195 | 44.4 | 47.4 | 49.2 | 184 | 41.9 | 43.9 | 45.2 |
| 4K first visits, delivered | 334 | 25.6 | 31.0 | 37.2 | 1 | 23.5 | 25.1 | 28.0 |

### Crossing and arrival checks

Each row below comes from the delivered build. The last column is the peak process memory from the benchmark. A late cell is one built within the active radius while moving. Pending time adds the durations of all frames with at least one missing cell during the landing segments, including off-camera cells. The extra detail column counts registered instances beyond all five previous patches. It measures readiness, not the number of plants visible on screen.

| Route | Walking frames | Extra detail peak | Late cells | Walking frames with backlog | Landing time with backlog, ms | Resident groups peak | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dense | 547 | 639 | 0 | 0 | 59 | 175 | 3315 |
| First visits | 310 | 516 | 0 | 0 | 517 | 220 | 3320 |
| Returns | 265 | 568 | 0 | 0 | 99 | 174 | 3307 |
| House and forest | 410 | 629 | 0 | 0 | 483 | 219 | 3320 |
| Rapid reset | 99 | 325 | 0 | 0 | 621 | 138 | 3280 |
| 4K first visits | 334 | 553 | 0 | 0 | 337 | 216 | 3335 |

The dense run stayed below 33.4 ms throughout, with 22.6 ms GPU p99 and 26.0 ms frame p99. Its three riverbank crossings peaked at 25.2, 20.7 and 23.6 ms within two frames of the screen change. The maximum increase in prepared coverage along the path is 32 m. At the busiest point on this route the game had already registered 639 extra plants or shoreline details beyond the old five-patch window. These numbers cannot establish a percentage improvement on a shared GPU.

The first-visit route reached screens 469, 280, 440 and 437. The four landings still needed 49, 167, 64 and 50 cells inside draw range. They finished before walking. A field frame took 231.5 ms with 223.5 ms on the graphics interface, 6.7 ms on the game thread and a last reported GPU time of 30.0 ms. The foliage backlog was zero on this frame. No synchronous package load, garbage collection or pending shader job was recorded there. The trace from the earlier room test cannot explain this particular wait.

All 150 Python and native tests passed. The 59 Unreal automation checks passed with a missing test mesh warning in `Dink.Gameplay.Hardness.FittedLifecycle`. The arrival test replays five frames with 49 ready groups, of which the first frame registers five. The time cutoff and resident limits remain in effect. All 16 negative checks on copies of the first-visit capture rejected the intentionally damaged data.

All five 720p runs and the 4K first visits reported all 23 shared vegetation textures ready before the first measured segment. Across the 1,965 walking frames there were no pending grass cells, no cells first built within draw range and no late dressing in view. There were no synchronous package loads in the measured routes. Turning the density off removed the resident groups. Restoring it refilled the window before the rapid route crossed from 437 to 469.

The reference executed immediately after the delivered dense run had a full-route GPU p99 of 39.2 ms and a frame p99 of 45.3 ms. It crossed the same three boundaries with 13 of 753 frames over 33.4 ms, compared with 0 of 846 for the new build. Earlier reference runs ranged widely. The return-teleport route had 16 of 524 frames over 33.4 ms compared with 42 of 426 on the earlier reference. Its frame p99 rose from 40.0 to 47.4 ms, and its GPU p99 rose from 34.5 to 40.5 ms. The immediate outdoor return peaked at 28.1 ms. Its subsequent walk still peaked at 50.1 ms even though no grass cells were pending. This is a remaining pacing issue.

Separate 4K captures ran with different background activity. The delivered build recorded a frame p99 of 31.4 ms and a GPU p99 of 27.3 ms over 390 frames. Only one frame exceeded 33.4 ms. All four landings reached full grass coverage before walking. The earlier 4K capture had also finished on time. Neither 4K capture reproduced the five-frame woodland deadline. The automation test covers that exact workload.

In separate screenshot runs, the sky was present in the first field capture requested 120 ms after the basement exit. The house, trees and dense cover were in place. Brightness and fine foliage edges continued to settle. The canopy left the character visible in the early woodland shot and the grass remained dense when the camera reversed. Screenshots were taken in a separate process to keep capture stalls out of the frame tables.

### Diagnostic runs and limitations

Before the lighting fix, the GPU profiler put shadow rendering, Lumen scene updates and the cloud shadow map among the most expensive outdoor passes. On the first dense run with extended preloading, the basement exit took 936 ms, including 930 ms in the graphics interface while the last reported GPU sample was 28 ms. No grass cells were outstanding on that frame. The previous build had also recorded a 968 ms return in the preceding round. A dedicated Unreal Insights recording of three room returns peaked at 27.0, 27.6 and 22.5 ms on the returns. It did not reproduce the long stall. Insights logged memory tag errors, so the investigation did not use trace allocation attribution.

An intermediate version tested Unreal's experimental temporal cloud-shadow filter. On a subsequent launch the renderer asserted that its history target had zero resolution. That version was discarded. The delivered build uses the normal single-frame cloud-shadow path and never enables this filter. Pre-fix rows in the tables are diagnostic runs and include the 936 ms failure. The reference rows reflect the variation between runs on this machine.

The shared workstation also reached saturation during an attempted dense comparison. The previous and current builds both timed out on walks. Their respective walking frame p99 values were 743.3 and 610.6 ms, with GPU p99 of 743.4 and 562.2 ms. Neither completed the requested path, so these are failed stress attempts. In a separate first-visit attempt only 15 of 23 textures had reported ready before the first cut. A 309 ms frame left the logical screen behind the pawn and the first walk stopped on the wrong crossing. The rendering thread reported 306 ms on that frame and GPU time was 10.6 ms. The workstation reported prolonged I/O waits during this period. The captures do not establish a single cause for the delay.

### GPU pass measurements

Separate Unreal CSV profiles averaged the following times in milliseconds. These compare the 150 m build to the renderer update before the change to the stationary landing limit. The updated reader uses the final header and includes frames recorded before late counters appeared. The old parser kept just four of 217 riverbank frames. The field profile included a long frame outside measured GPU work. Because the profiles cover different numbers of frames and background load varied, changes in one pass cannot predict end-to-end frame pacing.

| View | Frames before / after | Cloud shadow before | Cloud shadow after | Total GPU before | Total GPU after |
|---|---:|---:|---:|---:|---:|
| Field | 176 / 91 | 1.71 | 1.28 | 16.0 | 11.5 |
| Bank | 230 / 217 | 1.67 | 1.29 | 12.6 | 11.7 |
| Teleports | 224 / 241 | 1.69 | 1.29 | 14.0 | 12.6 |

## Dense landings and the 150 m approach

The default preload now prepares the ground cover close to busy outdoor borders before the player reaches them. This update keeps the same planting density and the existing 46 m and 54 m draw distances. The extra 16 m is for preparation. A distant cell can have its meshes registered while they are still completely culled.

- The game counts fitted props on each outdoor screen. Each contributes to nearby 16 m planting groups, with higher priority towards the screen centre. Contributions from neighbours combine. The three grass queues sample up to 40 of the highest ranked plantable groups alongside the existing live traces. Only completed results enter the startup set. No screen numbers are hard-coded and the actual collision checks still run on entry.
- Five overlapping patches lead the camera in the direction of movement. The last follows 16 seconds of velocity capped at 88 m, beyond the existing patches. The foreground and the ordinary buffer still come first. When the renderer is slow and the previous game thread finished in under 12 ms, movement can use a second or third ready batch within the original 3 ms budget. A screen crossing suppresses this work.
- The camera rechecks positions, visibility and fading crowns from weak references to tall meshes. It refreshes the list every five seconds on the preloaded map. A single actor pass handles coincident searches for grass movement, chimneys and fires. Grass affected by wind can reuse the forest shadow cache. Accents that change size during fading still update their shadows normally.
- Shared vegetation textures get short, renewable requests for their high resolution mip levels. Their combined size is capped at 64 MiB or one sixteenth of the existing texture pool, whichever is smaller. Over-budget streaming pauses requests. Use `dink.Perf.VegetationTextureMB=0` to disable them. The previous lower-memory path remains available through `dink.PreloadScenery=0`.

### First visits under load

The first-visit runs below included the four cuts, their 0.32 s pauses and each walk. Both completed runs of the 134 m build are shown because background work changed significantly. A separate attempt with that build lost the first crossing after a 373 ms frame and is excluded from the comparison.

| Build and CPU setting | Frames | Peak grass update | Total grass work | Time with missing cells | Built in range | Built while walking | Peak memory |
|---|---:|---:|---:|---:|---:|---:|---:|
| 134 m, four CPUs, run 1 | 512 | 12.1 ms | 312 ms | 579 ms | 562 | 0 | 3,321 MiB |
| 134 m, four CPUs, run 2 | 263 | 10.2 ms | 269 ms | 1,029 ms | 563 | 17 | 3,323 MiB |
| 150 m, four CPUs | 349 | 3.4 ms | 134 ms | 465 ms | 330 | 0 | 3,320 MiB |
| 150 m, normal CPU settings | 332 | 4.5 ms | 132 ms | 423 ms | 330 | 0 | 3,373 MiB |

Grass work is game-thread time only. Missing time sums frame durations with at least one cell outstanding anywhere in the draw radius, including behind the camera. The in-range counts include any cell that finished within its first frame. The two busiest landings, the field and bank, went from 162 and 169 such cells in the first reference run to 49 and 50. The woodland and village still needed 167 and 64. The four updated walks reached the expected screens with no pending grass and no newly built cells inside draw range.

The updated four-CPU run spent 177 ms at startup registering 35 authored and 40 dense groups, in addition to 1.87 s for the 644-screen scenery pass. The normal CPU run spent 209 ms registering the same groups. The texture streamer reported all 23 selected textures ready before the first landing. They occupy 61 MiB of the existing 1,000 MiB pool. This is a texture budget, separate from the process memory in the table.

### Frame pacing

The game can have all nearby vegetation ready and still miss a frame. On the four-CPU first-visit test the worst frame at the bank lasted 180.6 ms with 177.7 ms in the graphics interface and 4.4 ms on the game thread. The two previous runs peaked at 36.0 and 288.6 ms. The biggest frame on the updated run with normal CPU settings took 55.9 ms in the forest, with 54.9 ms on the GPU. These counters can overlap. The loading improvements are reproducible in the cell counts, while the frame times vary with the shared hardware.

The dense comparison ran the previous and updated executables consecutively on four CPUs. Mean one-minute system loads during each run were 15.2 and 15.7. The first two rows below are that comparison. The third records the separate updated run that prompted the repeat. Walking rows exclude the landings.

| Walking segments only | Frames | FPS | p95 ms | p99 ms | Worst ms | Over 33.4 ms | Peak new-range instances |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dense, 134 m | 393 | 39.2 | 31.8 | 34.5 | 49.8 | 11 | — |
| Dense, 150 m | 565 | 57.4 | 22.7 | 28.1 | 31.8 | 0 | 346 |
| Dense, 150 m, separate run | 550 | 55.6 | 24.7 | 51.0 | 98.0 | 17 | 346 |
| First visits, four CPUs | 304 | 38.2 | 35.1 | 38.4 | 41.3 | 27 | 405 |
| First visits, normal CPU settings | 284 | 37.3 | 35.2 | 37.4 | 38.2 | 28 | 407 |
| Return teleports, four CPUs | 293 | 50.7 | 28.6 | 36.5 | 46.1 | 6 | 346 |
| House, village and forest, normal CPU settings | 269 | 28.9 | 66.1 | 91.7 | 103.9 | 105 | 337 |

Across the paired dense runs, including landings, first builds in draw range dropped from 172 to 59 and time with missing cells dropped from 203 to 141 ms. The old build also had a 968 ms graphics stall returning from the room. The updated run had two frames above 33.4 ms on the initial landing, the worst at 39.3 ms. Its three border crossings peaked at 31.8, 25.4 and 27.3 ms within two frames of each screen change. Peak memory changed from 3,278 to 3,298 MiB. Walking grass updates cost 0.29 ms per frame on average versus 0.20 ms before. The extra range has a cost. The separate dense run hit 98 ms on the first approach, with 92.6 ms on the GPU.

On the house, village and forest route, the system load reading rose from 10.4 to 15.7 in the final ten seconds. The stream landing had a 246 ms frame. Both the game thread and renderer slowed down, with a peak of 25 ms updating vegetation during that segment. The walking checks passed even in this run. An intermediate build before the texture change also experienced a 554 ms frame during a different overloaded dense test. That walk timed out and missed two far patches, so its timings are excluded from the table. High load can still cause long frames and delay first visits.

### Returns and automated checks

The return-teleport route covered 582 frames including landings. The first field and stream visits recorded 72 and 19 ms respectively with cells outstanding. The three immediate returns had no backlog and no new builds inside draw range. The worst frame including the cuts took 46.1 ms. The separate rapid test issued twelve jumps, switched density off and restored it. The resident count reached zero when off. The reset ended with 61 groups and no backlog. The subsequent crossing took 121 frames with no late cells and a worst frame of 24.7 ms.

All four packaged routes passed the extended distance check with zero synchronous package loads and no missing cells during movement. All 59 Unreal tests and 148 native and Python tests passed. The final Unreal run logged one expected warning for the intentionally missing mesh in the visual fallback test. Fourteen deliberately corrupted recordings were rejected, including missing and inflated counts in the new range.

### Verification method

These are local observations from a shared RX 6800 workstation. CPU and GPU contention varied substantially, including intervals of 99% GPU use with the game closed. The Linux Development runs used offscreen Vulkan at 1280×720 with a 60 fps cap, scripts enabled, sound off, default density and the existing driver shader cache. The earlier and updated builds used byte-identical cooked packages. Each route started a new process. Startup and screenshot capture were separate from travel timings.

Use the [reproduction commands](#reproduction) with `DINK_CPUS=0-3` to limit the game to four logical CPUs. Check the recording with `python3 -I Scripts/perf/check_scenery.py --first-visit --long-lead <output-dir>`. Use `--dense` with `dense_walk.txt`, `--teleport` with `teleport_walk.txt` and no route flag with `scenery.txt`. The previous 134 m build uses `--extended`. Keep the same route timings, including the 0.32 s before walking on a first visit.

The new `long_detail_instances` column counts sparse plants and shoreline details in registered cells outside all four previous patches and the ordinary buffer. It includes cells outside the field of view. A walking leg fails the new check if none load, if any draw-range cells are first built during movement, or if the game misses its intended crossing. The counter cannot establish that every texture is sharp or that every frame is free of visible changes.

### Visual review

The first forest view at 312 (301, 60) faces into the low branches with yaw −90° and pitch −13°. Before the texture change the nearby trunk was smooth and pale at the 75 ms capture, with bark appearing after the cut. The same early shot now has textured bark and distinct needles. The foreground ferns were already present. Exposure and reflections still settle over the next few frames. Grass, flowers and riverbank reeds were visible on the forward crossing and grass and flowers remained present on the reversal. These are sampled views with wind disabled. Screenshot frames are excluded from performance measurements.

## First visits and the 134 m approach

The [first-visit route](../../../Scripts/perf/first_visit.txt) measures four landings followed by ordinary movement after 0.32 seconds. It starts in the field at 437, crosses the riverbank into 469, jumps to woodland at 312 and crosses to 280. The next jump goes to the village at 439 and crosses to 440. The last jump returns to the bank at a different point, after two other destinations have displaced the previous field. It finishes with a walk back to 437. A first visit here means no previous field cached at the destination. Timing starts after world startup with the existing driver shader cache.

### Measured first visits

The back-to-back comparison used the previous 118 m build followed by the updated streaming build before the separate camera fix on the shared RX 6800 workstation, Vulkan at 1280×720, Linux Development, density 1, scripts enabled, sound off and a 60 fps cap. Cooked content matched byte for byte. Mean one-minute system load readings were 12.3 and 12.2 respectively. The first two columns below sum frame times whenever the 54 m radius had at least one missing cell, including behind the camera. Each interval includes its walk. The last two columns count cells first built inside draw range during movement, including those completed on that same frame.

| Landing | Previously missing | Updated missing | Previous late cells | Updated late cells |
|---|---:|---:|---:|---:|
| Field | 357 ms | 123 ms | 7 | 0 |
| Woodland | 144 ms | 117 ms | 0 | 0 |
| Village | 673 ms | 58 ms | 69 | 0 |
| Bank | 285 ms | 176 ms | 0 | 0 |

Across all cuts and walks, the game thread spent 252 ms updating grass, down from 892 ms. The most expensive grass update fell from 31.5 ms to 7.3 ms. Across the four walks alone the peak fell from 30.3 ms to 2.9 ms. Some placement calculations now run on other threads, so game-thread time excludes that work. The new build registered 35 groups on hand-built surfaces in 183 ms at startup, in addition to 1.93 s for the 644-screen scenery pass. Peak memory on this route rose from 3,370 to 3,380 MiB. The first-visit run did not need the extra allowance for slow render frames.

| Full route including landings | Frames | FPS | p95 ms | p99 ms | Worst ms | Over 33.4 ms |
|---|---:|---:|---:|---:|---:|---:|
| Previous | 520 | 57.7 | 22.9 | 30.8 | 80.9 | 5 |
| Updated | 530 | 59.4 | 19.6 | 25.2 | 29.6 | 0 |

The previous worst frame included 51 ms verifying live collision inputs. This check is still required and its cost varies. The difference in worst frames cannot be attributed entirely to the vegetation changes. These are local samples from a shared workstation. Loading pressure, hardware timing and background work vary.

A separate back-to-back comparison under heavy load (24.0 and 24.2) used an intermediate version before the final slow-frame allowance. It reduced late cells from 310 to 39 but missed the 0.32 s deadline in the field and at the bank. The longest frame was 57.9 ms. Another overloaded run began input before the game's logical screen updated and did not complete the requested crossing. It was excluded. A first teleport can still require several frames of work.

### How the game prepares an area

The revised build separates terrain sampling from rendering. Previously the game thread calculated plant placement, registered meshes and checked the terrain while the character moved.

- A read-only copy of the height grid, cover masks, planting rules and footprints feeds three serial worker queues. Each request captures current clearings and uses integer mesh identifiers. The queues select up to 24 groups in camera and movement order. The game thread can publish completed groups without waiting for an earlier one. A missing immediate foreground group can still be calculated on the game thread.
- The full map has 35 groups on hand-built terrain that needs live collision traces. These groups register at startup and stay resident under the existing distance limits. The startup path caps this at 48 groups and skips the extra work above 1.5 times the configured planting density. Nearby clearings still invalidate matching groups. Density changes discard pending work.
- The game can spend the renderer’s spare time registering completed groups on a stationary cold arrival. If the last frame and render thread both took at least 25 ms, the allowance can rise to 6 ms over the 3 ms base. This requires a visible backlog, a completed worker group and game-thread headroom. The calculation reserves 4 ms before the renderer and caps the estimate at 22 ms. It does not apply to ordinary movement, border frames or speculative groups. These are scheduling targets. A single registration or the mandatory foreground can run longer.
- Most distant groups now retire only once the new area is ready. At 216 resident groups the game can retire up to eight per frame even during a landing. A turn discards requests outside the new priority list. The edge mask has 64 bits per planting cell so points on uniform terrain can skip all eight edge probes.
- The new directional patch extends the requested area from 118 to 134 m at speed. Its offset follows thirteen seconds of velocity up to 72 m. Dense and sparse draw distances stay at 46 and 54 m. The `trail_detail_instances` measurement excludes every cell already requested by the previous patches. It counts loaded details outside the field of view too.
- The story system keeps weak references to placement components in actor order, reads their live IDs on entry, and rebuilds the list after registration changes. Collision checks still reject duplicate prebirth sources and verify geometry against current assets.

### Other routes

The table covers movement only, excluding the separate screenshot run, initial cuts and stationary waits outside walking segments. Host load and process memory cover the full route.

| Route | Frames | FPS | p95 ms | p99 ms | Worst ms | Peak MiB | Host load | Peak extra instances |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Four landings | 456 | 60.0 | 18.3 | 22.4 | 29.6 | 3,380 | 12.2 | 406 |
| Repeated dense bank | 602 | 60.0 | 17.6 | 17.9 | 25.7 | 3,334 | 10.0 | 389 |
| Return teleports | 367 | 59.9 | 19.7 | 23.4 | 30.1 | 3,313 | 6.3 | 389 |
| Door, village and forest | 425 | 47.2 | 33.1 | 40.9 | 49.1 | 3,296 | 6.7 | 406 |
| Door, village and forest repeat | 538 | 58.4 | 21.5 | 27.2 | 32.6 | 3,288 | 12.9 | 406 |

Every outdoor leg loaded detail beyond the previous approach. Across 2,388 walking frames there were zero pending planting cells, first builds inside draw range or late visible scenery. All five runs recorded zero synchronous package loads. Counts indicate readiness throughout the radius. They do not measure individual mip or LOD transitions.

The two dense entries into 469 prepared nine collision bodies each. Within two frames of the three bank crossings, the worst frames were 25.7, 21.0 and 22.4 ms. The separate jump deeper into the bank at the end of that route took one frame (18 ms) to fill. The three direct returns on the teleport route required no cells to be built inside the draw radius. With `dink.PreloadScenery=0` the basic bank walk still passed, using 1,969 MiB peak, with three synchronous loads on the route, five late cells on the walks and a 66.6 ms worst walking frame.

The ordinary route still had a 49.1 ms frame on the house exit with 14.9 ms on the game thread. The slowest walking frame in the repeat was 32.6 ms in the forest. The repeat also had a 54.7 ms frame during the separate stream visit. Coverage was complete while walking in both runs.

### Verification and limits

The 49 selected Unreal checks passed, including all 85 original collision placements. The only Unreal test warning concerned an intentionally missing mesh. All 148 supporting Python and native tests passed. A separate numeric check ran the edge mask code against sampled positions on 386 screens that had both terrain and cover data. It preserved all 8,486,984 sampled offsets reaching low cover. The slow-frame allowance was exercised in the ordinary, teleport and stress runs. These local measurements do not isolate its effect.

The [rapid teleport check](rapid-teleports.txt) issued twelve cuts with 25 ms waits, disabled grass, then restored density 1. During the disabled segment the resident count fell to zero and stayed there. The reset rebuilt 61 batches and reached zero pending cells before the next walk. The character then crossed into 469 with no missing or late cells. This is a cancellation and reset check. The logical screen cannot keep up with cuts this close together. The slowest frame while grass was switched off took 171.7 ms, including 161.8 ms on the render thread.

### Forest arrival

The separate visual pass showed grass, flowers and reeds in place near the character after landing in the field and village. At 312 (301, 60), yaw −90°, pitch −13°, a pine crown obscured the character in the early screenshot. The follow camera now starts a blocking crown at its faded opacity on the cut. Normal walking, fixed cameras and recovery retain the gradual transition. Repeating the same camera path showed the character and ferns clearly in both early forest shots. The first view was brighter while exposure settled. Screenshots were excluded from timing data.

All six targeted Unreal checks rerun after the camera change passed, with one engine connectivity timeout. The final Linux build repeated the first-visit route with the camera change and no screenshots. It averaged 59.7 fps over 532 frames, with p95 of 18.8 ms, p99 of 23.5 ms and a peak of 26.5 ms. The field, woodland, village and bank took 120, 126, 60 and 137 ms respectively to fill. The game thread spent 232.5 ms updating grass across the route. All 455 walking frames had zero missing or late cells and the run had zero synchronous package loads. Together with the five runs above this gives 2,843 walking frames with full coverage. Preparing the 35 authored groups took 173 ms at startup. Peak process memory was 3,360 MiB and mean host load was 12.7.

## Teleport returns and the 118 m approach

The [teleport route](../../../Scripts/perf/teleport_walk.txt) starts with a first visit to 437. It crosses onto the crowded bank at 469, goes indoors to 229, returns to 437 and repeats the walk. It then jumps to the stream at 471, returns to 469 and crosses back to 437 before revisiting the stream. Timing includes the cut itself. Input starts 0.32 seconds after a jump to let the logical screen refresh. The house exit on the separate [scenery route](../../../Scripts/perf/scenery.txt) uses an actual door.

### How long the field took to fill

These are the completed reference and updated runs at 56.3 and 57.8 fps across the entire teleport route. Both used the same cooked files, Linux Development, Vulkan at 1280×720, the 60 fps cap, density 1, screen scripts enabled and sound disabled. The shared RX 6800 workstation had mean one-minute load readings of 17.0 and 16.4. Peak process memory was 3,441 and 3,294 MiB respectively. The updated build prepared 644 screens in 3.35 s at startup. The reference is the previous 102 m build.

| Arrival including the following walk, if any | Previous time with cells missing | Updated time | Previous cells built in range | Updated cells built in range |
|---|---:|---:|---:|---:|
| First visit to 437 | 963 ms | 309 ms | 169 | 163 |
| Return from the basement | 774 ms | 0 ms | 168 | 0 |
| First visit to the stream | 757 ms | 21 ms | 148 | 18 |
| Return to the bank | 659 ms | 0 ms | 136 | 0 |
| Return to the stream | 757 ms | 0 ms | 139 | 0 |

Time with cells missing sums frame durations whenever any part of the 54 m radius still needed work. This includes areas behind the character. The second measure counts cells first built inside draw range, even if they finished that frame. On the three returns and their walks, cumulative game-thread time in `UpdateGrass` fell from 901.0 to 94.5 ms, and the longest frame went from 31.5 to 26.2 ms. All 340 walking frames of the updated run had full coverage. The first walk still had a 41.6 ms frame with 40 ms on the render thread.

The first updated trial under heavier graphics load also reused all three returns with zero missing cells. Its first location took 878 ms to fill, including 18 frames after movement started. The route averaged 34.4 fps and one return frame took 108 ms. A previous-build run immediately afterwards averaged 33.6 fps and still had missing cells when the first stream visit ended after 1.5 s. It failed the coverage check. An intermediate build also recorded a 208 ms render stall on a return with no missing cells. These observations show that frame stalls can still occur with the field ready. Runs on this shared machine have variable CPU and GPU contention.

### Dense and ordinary walks

Only walking frames are timed in this table. The process memory peak covers the full route.

| Route | Frames | FPS | p95 ms | p99 ms | Worst ms | Over 33.4 ms | Peak MiB | Host load |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bank | 585 | 59.8 | 18.2 | 23.4 | 36.1 | 1 | 3,307 | 14.1 |
| Bank repeat | 548 | 55.4 | 24.0 | 28.6 | 38.5 | 3 | 3,309 | 18.3 |
| House, village and forest | 543 | 58.7 | 20.7 | 26.9 | 36.6 | 2 | 3,266 | 16.5 |

In the first [bank run](../../../Scripts/perf/dense_walk.txt), both approaches to 469 completed the nine fitted bodies. The slowest frames within two frames of the screen changes were 27.8 ms entering the bank, 23.1 ms going back and 26.0 ms entering it again. The 36.1 ms frame occurred elsewhere during the turn. The median draw count during the first approach was 2,977, compared with 3,104 on the earlier 102 m run. The final jump from the basement lands at a different point deeper on the bank. Ten cells there first built inside draw range and one frame still had cells pending for 23 ms. The earlier build spent 356 ms with cells missing on that jump. The repeat took 49 ms at that destination, and its longest walking frame was 38.5 ms on the reverse crossing.

Across these 1,676 walking frames, no cell was missing or first built in draw range. Every outdoor leg reached beyond the earlier seven-second patch. The extra area held up to 417 detail instances on the bank routes and 381 on the house, village and forest route. At most 159 grass batches were resident across these three runs. No visible scenery was late on the walks and the routes recorded zero synchronous package loads.

At the village crossing to 440 the worst frame was 36.6 ms. Screen entry peaked at 18.1 ms including 15.8 ms for placements. Grass updates peaked at 2.2 ms on that leg. A return to a location older than the one saved departure can also require new work. The jump from 471 to 439 after visiting the forest recorded 312 ms with missing cells.

### What changed

- Planting still uses 8 m cells, the original density, clearance and slope rules, and per-cell random seeds. Each mesh now shares a rendering component across a two-by-two group. Nearby components start with the correct shadow state. While moving, only one speculative group can advance per frame and at most two populated cells in it are sampled at once. A partial group is counted as missing until it registers. Immediate foreground takes priority.
- At speed, a third overlapping patch extends the requested area from 102 m to 118 m. It follows up to ten seconds of velocity with a 56 m cap on the offset. The texture streaming view uses that offset too. The dense grass and sparse detail limits remain 46 and 54 m. The new `horizon_detail_instances` counter excludes the complete earlier request area. It measures loaded instances, including those outside the camera view.
- Camera jumps keep one departure field within 70 m of the old focus. A separate texture request expires three seconds after the last visit. Indoors the nearest active exterior door prepares its destination. A room without an outdoor destination suspends field work. Density changes and changed clearings still invalidate cached work.
- Collision setup coalesces repeated rows and finds matching horizontal runs directly by column. Each fitted code now uses its own sorted pixel indices, avoiding a fresh 240,000-byte mask per code. The ordered output matched the previous implementation across 256 randomized scenes with repeated codes and overlapping stamps, before and after subtracting fitted pixels.

Both Linux Development targets built successfully. All 47 selected Unreal tests and 148 supporting tests passed. The Unreal warning came from an intentional missing-mesh case. Coverage includes 117 m probes, batch indexing across negative coordinates, preemption by nearby work, return retention and texture request expiry, screen loads and collision on all 85 placements. The packaged game used the rebuilt binary and the reference build’s byte-identical cooked content.

A separate run with `dink.PreloadScenery=0` passed the basic bank traversal checks. This mode still streams neighbours and has a shorter range. It recorded three synchronous loads on the initial jump and a 98.9 ms peak during the walks.

The separate screenshot pass showed grass along the house path, flowers in the village, ferns in the forest, and reeds along the crowded bank. At the return to 437, nearby grass and flowers were present in both the early and settled shots. The same held for the reeds at 471. The first shots caught the character finishing the landing. These samples and the cell counters cannot rule out every texture or mesh transition. Screenshots were excluded from all timings.

## Longer approaches and foliage transitions

The reference for this pass is the 86 m build from the earlier [dense crossing tests](#dense-crossings-and-directional-loading). Its [bank route](../../../Scripts/perf/dense_walk.txt) and the first updated run were back to back with identical route text, in-game settings, camera, collision scripts and cooked content. Both used Linux Development builds on a shared RX 6800 with Vulkan at 1280×720, grass density 1, sound disabled and a 60 fps cap. Walking times exclude loading, teleports and screenshots. Peak memory covers the full process route. Host load is the mean of one-minute system load samples.

| Build and route | Frames | FPS | p95 ms | p99 ms | Worst ms | Over 33.4 ms | Peak MiB | Host load |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Previous bank | 598 | 57.5 | 22.8 | 31.9 | 46.0 | 3 | 3,213 | 13.8 |
| Updated bank | 588 | 60.0 | 18.1 | 18.8 | 32.1 | 0 | 3,354 | 11.9 |
| Updated bank repeat | 602 | 60.0 | 17.7 | 18.5 | 25.8 | 0 | 3,350 | 5.3 |
| Updated house, village and forest | 545 | 60.0 | 17.7 | 18.7 | 24.0 | 0 | 3,337 | 4.9 |

In that pair, the slowest frames on the two approaches to 469 fell from 39.3 and 37.4 ms to 32.1 and 27.0 ms. The return to 437 fell from 30.3 to 22.9 ms. The game thread spent 15.7 and 9.8 ms entering 469, down from 19.2 and 18.5 ms. Calculating collision bounds on those visits went from 1.49 and 1.72 ms to 0.01 and 0.02 ms. The initial teleport and final teleport back to the bank took 0.38 and 0.36 s respectively to fill the draw radius, down from 0.47 and 0.49 s. Scenery preparation at startup took 2.05 s for 644 screens in the updated run.

The repeat bank run was under lighter load. The two dense entries peaked at 25.8 and 25.6 ms. On both bank runs the character had up to 299 additional detail instances in cells beyond the previous loading area. The [house, village and forest route](../../../Scripts/perf/scenery.txt) peaked at 334 beyond that area. Across all 1,735 walking frames, no cell was first built inside the draw radius, no grass cells were missing and no visible scenery was late. All three routes recorded zero synchronous package loads.

The previous build recorded a lower memory peak in this pair. Earlier runs with the same reference executable ranged from 3,241 to 3,350 MiB. Loading extra cells costs memory, and process peaks vary between runs. Launch with `-DPCVars=dink.PreloadScenery=0` for lower-memory streaming. These are local observations under variable system load.

### What the loading distance means

At full speed the leading edge moves from 86 m to 102 m from the camera. The second patch follows up to seven seconds of velocity, capped at 40 m. It overlaps the previous four-second patch. The 8 m buffer remains in all directions for turns. A second texture streaming view follows the longer prediction. While moving the game builds at most one advance cell per frame and skips that work on both physical and scripted crossings.

Sparse foliage draws within 54 m. The wind materials taper individual plants over 26.5–53 m using a stable seed for each cell and mesh. Rigid accents such as cattails and lupines shrink around their own pivots over 45–53 m. Every update starts with the original scale so a reversal restores the plant. The dense grass cutoff remains 46 m. These settings apply with scenery preloading enabled.

The new `far_detail_instances` counter is the subset of `ahead_detail_instances` in cells outside both the one-second buffer and the four-second patch. Counts include both sides of the path and represent loaded detail, independent of visibility. The `grass_built_in_range` counter detects a first build inside the draw radius even when nothing is pending at the end of the frame. Neither counter detects every texture or mesh LOD transition.

### Work at the crossing

On the nine-body approach, the number of ordered geometry comparisons dropped from 47 to 29. The inactive bodies now finish configuring before the single group readiness check. Each copy is checked independently and the whole group is checked again under the physics write lock. Reordering still fails the ordered check. The local XY hull and height range of all referenced vertices supply the exact extrema for upright rotations. Tilted poses can fall back to a full scan. The gameplay collision mesh is unchanged.

### Observations during development

An early version submitted a median of 2,039 draw calls in the village. Restoring whole-group culling outside each group’s fade range brought this down to 1,738. In that early build one village frame took 92.1 ms, with 3.7 ms on the game thread and 77.9 ms reported for the GPU. An earlier reference bank walk had a 77.4 ms frame. The timing runs used a shared machine with variable CPU, disk and graphics load.

In another trial a 571.7 ms rendering stall during the initial teleport left 28 cells waiting when the first walk started. Eight walking frames still had missing cells. The final build lets a stationary character use up to 3 ms of extra game-thread time while a visible backlog remains, bounded by measured headroom. The 3 ms moving target remains in place. This cannot prevent a stall in rendering or storage.

### Checks for the longer approach

All 45 selected Unreal tests and all 148 supporting Python and native checks passed. The Unreal warnings were an engine connectivity check timing out and a test intentionally requesting a missing mesh. The traversal test runs at 12 m/s and 30 Hz, reverses direction and withholds speculative work on crossing frames. Tests also cover the cold-start allowance, the 101 m sample in three directions, exact bounds against a full vertex scan and collision on all 85 placements.

A separate screenshot sequence followed the character through the village, forest and crowded bank, then turned back across the bank. The sampled frames showed flowers, ferns and reeds ahead with no obvious holes in nearby ground cover. The sequence used the same rendering changes before the final idle-budget adjustment. Capturing images stalls the game, so the screenshots provided no timing samples.

## Dense crossings and directional loading

The [bank route](../../../Scripts/perf/dense_walk.txt) walks south from 437 to 469, follows the bank, returns across the border and approaches it again. It ends with two teleports, which are measured separately. The earlier pilot hit an obstacle on the eastern approach from 470 with both builds. The bank route uses the dry northern approach for both visits. The reference here is the previous follow-up build. The Linux Development executables used identical cooked files on the same shared RX 6800 under Vulkan at 1280×720, with a 60 fps cap, scripts enabled, grass density 1 and sound disabled. The timings include the brief stops in the route and exclude screenshot runs.

### Walking measurements

| Build | Frames | FPS | p95 ms | p99 ms | Worst ms | Over 33.4 ms | Peak MiB | Host load |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Previous 1 | 554 | 55.7 | 26.3 | 36.5 | 80.8 | 7 | 3368 | 17.9 |
| Updated 1 | 593 | 59.5 | 19.3 | 21.5 | 38.5 | 3 | 3354 | 13.4 |
| Updated 2 | 601 | 60.0 | 17.8 | 18.4 | 29.6 | 0 | 3343 | 9.8 |
| Previous 2 | 587 | 59.4 | 18.6 | 20.8 | 71.3 | 3 | 3387 | 8.8 |

On the first pair of runs, the slowest frames entering 469 went from 80.8 and 80.6 ms to 38.5 and 36.6 ms. Entering 437 went from 45.4 to 34.1 ms. The game thread spent 20.6 and 17.8 ms entering 469, down from 62.2 and 61.5 ms. All three border crossings still had one frame above 33.4 ms. In the first updated run the final teleport back to 469 had 31 frames (0.53 s) with some vegetation still loading. The machine was busier during the first reference run. Load is the mean of one-minute system load samples. Peak memory covers the whole route.

The builds ran in reverse order for the second pair, with less variation in host load. At the two entries to 469, peak frame times fell from 71.3 and 63.4 ms to 29.1 and 29.6 ms. The return to 437 fell from 45.8 to 24.7 ms. Screen entry on the game thread took 11.8 and 11.6 ms for the two arrivals at 469, down from 53.9 and 46.5 ms.

The updated build peaked at 333 additional detail instances ahead on both runs. Across the two updated bank runs and the other four walking segments below, all 1,740 walking frames had zero synchronous loads, zero unfinished cells in the draw radius and zero late scenery in view. These observations apply to these routes on a shared machine.

The separate [house, village and forest route](../../../Scripts/perf/scenery.txt) averaged 60.0 fps on 546 walking frames, with a 19.5 ms p99, a 26.7 ms worst frame and no frames above 33.4 ms. The three outdoor walks peaked at 369, 435 and 304 additional detail instances ahead. No vegetation cells were missing during the walks. There were no synchronous package loads on the route. The stream teleport still took 44 frames (0.74 s) to fill the entire vegetation radius. Preparing scenery for 644 screens at startup took 1.91 s in this run and the process peaked at 3,331 MiB. Use `-DPCVars=dink.PreloadScenery=0` for the lower-memory mode.

### What changed

The camera still keeps an 8 m buffer beyond the 54 m outer detail range. While moving, the game also prepares a narrower patch up to 24 m past that buffer and requests textures along the same path. The old lead reached at most 70 m from the camera. The new patch can reach 86 m. The game loads nearby cells first and adds at most one advance cell per moving frame. A short grace period reduces rebuilding on reversals. The new counter records resident detail instances in cells beyond the previous request area. It does not measure visibility. Dense grass still draws to 46 m.

Screen entry now groups identical source geometry checks while independently validating every fitted collision body. Workers replace used copies one at a time per mesh. Live foundation comparisons use exact numeric triangle keys and preserve winding, duplicates and signed-zero equivalence. For low floors, the camera skips 240,000 traces when the entire body lies below the lowest trace endpoint.

### Repeated teleports

In the [stress route](return-trip.txt) the worst frames at 469 went from 62.2 and 50.2 ms to 38.8 and 40.5 ms. The game thread spent 25.6 and 22.7 ms entering the screen, down from 45.3 and 34.9 ms. Checking the foundation instances fell from 6.93 and 6.83 ms to 0.34 and 0.12 ms. The worst frames at 229 went from 42.3 and 41.8 ms to 36.2 and 35.2 ms. Both runs recorded zero synchronous package loads. Host load averaged 4.3 for the reference and 16.0 for the update. The six village walks in the updated run had a 41.8 ms worst frame, up from 34.6 ms. Cold arrivals can still leave vegetation filling in for several frames.

### Verification

The separate visual pass showed grass flanking the path immediately outside the house, flowers along the village border, ferns ahead in the forest and reeds on the bank just after entering 469. The visual pass recorded zero synchronous package loads.

All 43 selected Unreal tests passed, including the 85-placement collision check, camera tests and the ten-screen synchronous load check. One test deliberately requests a missing mesh. All 159 supporting Python and native tests passed.

## Follow-up on scripted crossings

The reference executable is the first optimized build below. The follow-up and reference used byte-identical cooked content. The walking segments cover the same four crossings. The last comparison runs used an 11-second stop at the stream, after the walking measurements, to cover the full idle timer. Earlier references used a 2-second stop. Capturing images blocks rendering, so screenshot runs are excluded from timing.

| Build | Walk frames | FPS | p99 ms | Worst ms | Over 33.4 ms | Mean GPU ms | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Prior 1 | 536 | 58.3 | 28.6 | 67.5 | 3 | 13.0 | 3236 |
| Prior 2 | 539 | 59.8 | 19.9 | 49.1 | 2 | 12.6 | 3221 |
| Follow-up 1 | 467 | 51.8 | 38.0 | 54.5 | 14 | 16.8 | 3304 |
| Prior 3 | 545 | 59.7 | 19.9 | 55.4 | 2 | 12.6 | 3221 |
| Follow-up 2 | 545 | 59.6 | 24.0 | 37.4 | 2 | 12.5 | 3324 |

These are all completed reference and final-build timing runs from this pass. The tests ran on a shared RX 6800 under Vulkan at 1280×720 with sound disabled, a 60 fps cap, scripts enabled and grass density 1. Memory is the peak for the full route. One interrupted launch stopped during engine initialization and produced no samples.

Prior 3 and Follow-up 2 ran back to back with the same extended route. The worst walking frame dropped from 55.4 to 37.4 ms. Both recorded two frames over 33.4 ms. The 99th percentile rose from 19.9 to 24.0 ms. At the two village crossings, initial placement work fell from 19.8 and 18.7 ms to 6.9 and 8.3 ms. Preparing the cooked meshes took 0.55 and 0.60 ms, down from 8.76 and 7.27 ms. Follow-up 1 had higher GPU time and considerably worse frame pacing. These runs show a reduction in collision work and variable rendering performance. They do not establish a consistent improvement in average fps.

Both follow-up runs reported zero synchronous package loads, zero late scenery and zero frames with missing vegetation cells during the four walks. The extended band held 591–1,426 detail instances on the outdoor walks. In the last pair the stream teleport had some cells still filling for 42 frames (about 0.71 s) at the longer draw distance, compared with 40 frames (0.67 s) previously. In the slower follow-up the same process took 46 frames (1.74 s). Ground and scenery preparation for the 644 screens took 1.87–2.27 s in the two follow-up runs. This startup timer excludes the earlier collision warmup. The lower-memory launch option remains available.

Before preloading idle clips, two screenshot runs each triggered a synchronous duck animation load near the water and another on return. Repeating the screenshot route with the final build recorded zero synchronous loads. The frames showed grass beside the path on leaving the house, lupines at the village border, ferns on both sides of the forest crossing and cattails at the stream.

A warm layer still requires the current file text and requested vision to match. Workers prepare independent collision meshes, and entering a screen verifies the live source, private copy and placement. The engine takes the original synchronous path if a slot is empty or its source has changed. The preloaded benchmark rejects this fallback on both Stonebrook walks.

The camera requests textures up to 8 m ahead of actual movement. Dense grass retains its 46 m draw distance. Flowers, shoreline props and forest accents can draw at 54 m. The extra instance count uses the centres of loaded cells in that outer band. It includes detail behind the camera and cannot measure how many plants are visible. The budget for ground cover is 3 ms while moving, with up to 1 ms more when stationary after a smooth frame. Foreground cells on a sudden arrival can exceed the target.

### Repeat crossings and dense destinations

A separate [stress route](return-trip.txt) repeats the two village walks three times, then teleports between screens 469 and 229 twice. This used the follow-up build just before the two duck idle clips were added to startup. The six walks reached the expected destinations and averaged 60.0 fps, with a 28.25 ms worst frame. The four teleports still had 44.3–53.3 ms peaks. Screen 469 prepared nine fitted bodies per visit and 229 prepared eight. Across the route all 46 fitted bodies used prepared geometry, with no new layer parses or synchronous package loads in those ten segments. The dense destinations still incur game-thread work to register and verify their bodies.

## First pass with scripts enabled

The route leaves the house for screen 439, walks from 439 to 440 and from 407 to 408, then crosses from woodland 312 to 280. Walking samples include the one-second pause after each crossing. The timing run has no screenshots. Each row measures one process. The two stock runs use the existing StridePlaytest Linux executable. The two optimized runs use the rebuilt Development executable with the same cooked files, verified byte for byte. Audio was disabled for all runs.

| Run | Frames | FPS | p99 ms | Worst ms | Frames over 33.4 ms | Sync loads | Peak grass update ms | Peak process MiB¹ | Host load² |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline A | 524 | 57.2 | 35.0 | 164.4 | 8 | 4 | 21.7 | 1932 | 3.8 |
| Baseline B | 524 | 55.9 | 39.2 | 232.0 | 12 | 3 | 24.3 | 1921 | 8.9 |
| Optimized A | 545 | 59.6 | 21.9 | 59.4 | 2 | 0 | 5.6 | 3217 | 7.8 |
| Optimized B | 545 | 59.4 | 24.8 | 54.8 | 3 | 0 | 6.0 | 3224 | 9.3 |

¹ Memory is the maximum over all recorded segments. ² Mean of the host's one-minute load samples. The shared machine's load varied. These are local observations on an RX 6800 with Vulkan at 1280×720, 60 fps cap and grass density 1. Results on other hardware can differ.

Neither optimized run had a walking frame waiting on a grass cell inside the draw radius or a screen still waiting for art. The camera captures in a separate pass showed grass along both sides of the path upon leaving the house, ferns and litter across the north forest edge, and the same cottage and meadow on a return to the village.

The remaining pauses were most noticeable when entering 440 and 408. Fitted collision setup still runs on the game thread before play can resume. In the optimized runs the initial placement work on these two screens took 22–26 ms, down from 103–152 ms. Optimized B also had a 37 ms frame at the forest crossing. These results do not establish steady 60 fps across the whole map.

## First pass cold travel and memory

| Run | Worst frame at the stream in ms | Worst frame on return in ms |
|---|---:|---:|
| Baseline A | 68.5 | 32.8 |
| Baseline B | 67.2 | 33.2 |
| Optimized A | 24.1 | 34.6 |
| Optimized B | 31.0 | 35.0 |

Reading the field collision mask at startup reduced the collision step at the stream from 39–41 ms to 2.2–2.4 ms. The return teleport still took about 35 ms for its slowest frame.

The optimized runs prepared 644 screens and 535 high-resolution ground meshes at startup. The scenery step took 2.45 and 2.18 seconds respectively. Launch with `-DPCVars=dink.PreloadScenery=0` for the lower-memory neighbour queue. The ground cover window prioritizes the foreground and fills out to its full distance over several frames after a teleport. On screen 471 the two runs recorded 40 and 50 frames with some cells pending, including cells behind the camera.

## Verification of the follow-up

All 39 Unreal tests for environment, landforms, card visibility, performance and collision passed. The five creature one-shot tests also passed. Warnings concerned the deliberately missing mesh in a release-visual test and actor teardown in two temporary test worlds. All 134 supporting Python and native tests passed.

## Reproduction

Use the full-world Linux Development stage. From the Unreal project, substitute the stage directory and choose an empty output directory. Use a copy of the stage if keeping personal settings, since the benchmark resets scalability.

```bash
DINK_RESX=1280 DINK_RESY=720 DINK_NOSOUND=1 DINK_EXCLUSIVE=1 \
  Saved/Gate2Coord/unreal_turn.sh Scripts/perf/run_bench.sh packaged "$STAGE" Scripts/perf/scenery.txt "$OUT"
python3 -I Scripts/perf/check_scenery.py --extended-path --max-collision-ms 10 "$OUT"

DINK_RESX=1280 DINK_RESY=720 DINK_NOSOUND=1 DINK_EXCLUSIVE=1 \
  Saved/Gate2Coord/unreal_turn.sh Scripts/perf/run_bench.sh packaged "$STAGE" Scripts/perf/dense_walk.txt "$DENSE_OUT"
python3 -I Scripts/perf/check_scenery.py --dense --extended-path --max-collision-ms 10 "$DENSE_OUT"

DINK_RESX=1280 DINK_RESY=720 DINK_NOSOUND=1 DINK_EXCLUSIVE=1 \
  Saved/Gate2Coord/unreal_turn.sh Scripts/perf/run_bench.sh packaged "$STAGE" Scripts/perf/teleport_walk.txt "$TELEPORT_OUT"
python3 -I Scripts/perf/check_scenery.py --teleport --extended-path --max-collision-ms 10 "$TELEPORT_OUT"

DINK_RESX=1280 DINK_RESY=720 DINK_NOSOUND=1 DINK_EXCLUSIVE=1 \
  Saved/Gate2Coord/unreal_turn.sh Scripts/perf/run_bench.sh packaged "$STAGE" Scripts/perf/first_visit.txt "$FIRST_OUT"
python3 -I Scripts/perf/check_scenery.py --first-visit --extended-path --max-collision-ms 10 "$FIRST_OUT"
```

For timing checks, add `--max-frame-ms 50` to the checker. A single long frame anywhere in the recording fails that check. Omit the limit when checking the foreground and path independently. For the separate cold-cache diagnostic set `DINK_COLD=1 DINK_TRACE=1` and use a fresh output directory. To combine both teleport routes, concatenate the first-visit route up to but excluding `end` with the return route starting at `segment room`. The combined diagnostic has two bank labels. Use the individual routes for crossing assertions.

For the four-CPU runs prefix the launcher with `DINK_CPUS=0-3`. To reproduce the 4K workload use the first-visit command with those CPUs, `DINK_RESX=3840 DINK_RESY=2160` and a fresh output directory. Keep the 0.32 s pauses. For the constrained 4K check, make a temporary copy of the first-visit route with only `t.MaxFPS 60` replaced by `t.MaxFPS 23`. The cap approximates the earlier number of frames per landing. It does not simulate a slow GPU. The `Dink.Art.Landscape.ArrivalBudget` automation also replays the five-frame limit with completed worker data independently of the GPU.

For the [rapid teleport check](rapid-teleports.txt), use the same command with `Docs/Verification/Scenery_15Dec2026/rapid-teleports.txt` as the route. In the CSV, inspect the `off` segment for a zero resident count, the end of `reset` for loaded batches with no backlog, and `field_walk` for the crossing from 437 to 469 without visible rebuilds.

The queue wrapper belongs to the shared workstation. On a standalone machine run `Scripts/perf/run_bench.sh` directly. The checker uses per-frame vegetation counts. Use `--extended-path` to require vegetation past all nine earlier patches on every outdoor walk. Use `--max-collision-ms 10` to check the worst collision setup, layer read and input verification times. Use `--path-ahead` with recordings made with the 214 m prediction to check beyond seven patches. The benchmark must also include runtime pipeline counters. Use `--distant` for the 182 m build. Use `--long-lead` for the 150 m build. For the 134 m build use `--extended` to check beyond the ten-second patch. The first-visit test requires a background batch at each landing, no missing cells by the end of each 0.32 s landing and no late cell builds while walking. Use `--first-visit` alone to measure an older baseline. For ten-second captures, `--horizon` requires detail beyond the seven-second patch and checks the resident batch count. It rejects cells first built inside draw range during the standard walks and on each immediate return. The teleport test allows pending cells on first visits, logs them separately and requires them to clear. Use `--teleport` alone to measure a seven-second baseline. On the other routes use `--forward` for the seven-second build, `--ahead` for the four-second build or `--preloaded` for captures with only the outer foliage count. Omit the distance flag for earlier captures. The stricter check also requires some extended detail on each outdoor walk and rejects entry-time layer parsing or mesh copying at the village crossings. The route must keep screen scripts enabled to exercise the fitted physics work on 440 and 408. The editor screen-entry test visits ten locations and counts synchronous package loads. It runs headlessly, so use the rendered route to assess foliage and pacing.
