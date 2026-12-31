# Remaster art review, 19 December 2026

This review covers the Unreal editor and selected routes in a Linux Development package. It uses the original map coordinates, script actors, trigger rectangles and hardness. It does not certify a packaged release.

## What changed

| Location | Art and interaction checks |
|---|---|
| Dink’s house | The authored exposure takes priority over general room lighting. Check the sunlit wall, the mother’s face and the fire in the opening conversation. |
| Goodheart, 70 and 102 | Masonry, columns, banners and a recessed arch frame the throne. The ceiling covers both screens. Fifteen food items sit on four counters. The exit has a stone causeway, arch and paired doors. Walk south through the guards to 402. |
| AlkTree and the roadblock | One shared willow carries 34 nuts. The rims of adjoining screens agree on the owner even when the tree has a script. Check that the rocks disappear in the cleared vision. |
| Church and log cabins | Screen 188 owns the church shared with 187. Check nine stained glass windows, the west door and the walk to 260. The cabin on 251 has a clear route to 6. Check the reflected cabin geometry and the second cabin on 270. |
| Kernsin and Windemere | Ten arrows sit on the shop counter. Four lean into the field. Pitch is specified per placement, so the change leaves the projectile and bow poses alone. |
| Snow Castle | Fourteen source screens draw the fortress. The physical wall also crosses screen 46. The gate uses the east side of the original trigger, clear of the spur in front of its centre. Walk from 80 to 202 and back. |
| Cave entrances | Nine openings share the 5 and 10 pixel terrain grid edges. Keep the 144 to 112 return approach on the west side. The original shoreline blocks an approach from the south. The raised lava frame on 85 uses its own dark floor. A plank cover spans the disused shaft on 671. |
| Underground rooms | Four shale modules form the walls of all 16 cave rooms. Overlapping corners and a ceiling hide the room shell. Lanterns hang from the ceiling except in the cellar, which uses its existing room lighting. The walk route checks five crossings and six exits. |
| Rock pits | The five former upright cards have stone rims and a recessed opening. Check the bank on 180, the change from vision 0 to 1 and back on 243, and the push on 277. The boulder moves east with its actor while the pit stays in place. Walking into the exposed pit leads to 131. The other three active entrances lead from 180 to 166, 209 to 198 and 243 to 182. Approach 180 from the north because the original collision blocks the south side. The map export marks 132 as unreached. Its pit was checked visually only. |
| Field art | Check the scorch marks on 66, the lantern and cave wall on 100, remains on 521, thorn damage on 192 and both fires and the gate trigger on 366. |
| Mainland cliffs | Check the gravel path, both sides of the ledges, crest crossing from 285 to 286, shafts on 182 and 248 and the push into 131. |
| Northern snow ledge | The debug route on 149 checks the house, both closed doors, two static guards and the offscreen willow. |

## Verification results

The Windemere editor build succeeded and all 1,116 Python tests passed. The previous pine pass also passed its 1,113 Python tests. All 128 Unreal tests covering art, ground openings, push, spells and door transitions passed. Five tests warned when destroying actors in temporary worlds without a world context. A separate Unreal commandlet reopened all 39 props and four shop signs. The final stump adjustment followed the wider run and was checked with the rendered route. An earlier combined art and gameplay probe run passed 145 tests with seven warnings. The final run did not repeat the full story probe. The terrain and room structure check found no overlap with walkable ground for the solid cores it measures. Rebuilding the selected structure sets reproduced the saved JSON byte for byte.

The 16 cave rooms were reviewed from the gameplay camera and from inside the ceiling at an elevated angle. All 16 had their rock variants, lamps and real materials. The audit found no missing textures, default materials, floating or sunken objects, script markers or coplanar overlaps in these views. Twelve rooms still have hard-edge warnings. The wall review is recorded in `ground_review.json`. It applies to the cave wall class alone.

## Reproduce

Run from the Unreal project with the current imported world and matching hardness collision meshes. The selected screens avoid rewriting unrelated structures still at older scales.

```bash
python3 -I Scripts/assemble_structures.py --screens=14,15,16,17,18,46,47,48,49,50,69,70,78,79,80,81,85,98,99,100,101,102,112,131,132,144,164,165,166,182,187,188,198,209,227,229,248,251,254,257,258,259,270,483,625,671
python3 -I Scripts/PhotorealQA/structure_walk_check.py
python3 -m unittest discover -s Scripts/tests
Scripts/build.sh
DINK_TEST_RUN=ArtRoutes Scripts/test.sh 'Dink.Art+Dink.Movement.Landforms.Holes+Dink.Gameplay.Push+Dink.Gameplay.Probe'
```

Before a repeat run, preserve any existing `Saved/Automation/BarrelCookGame.surface.bin` and `BarrelCookGame.txt` outside that folder. The cooked barrel test protects existing files.

Run the following routes serially. They share a capture log. Use a fresh capture directory for each run or check the modification dates of the output files. The scene audit appends one line per sample.

```bash
for route in room_detail arrows snow_castle guardroom shafts cave_walk rock_pits pit_walk
do
    Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/$route.txt"
    cp Saved/PhotorealPass/lighting/tools/capture.log "Saved/$route.log"
done
python3 -I Scripts/PhotorealQA/visual_sweep.py "$PWD/Saved/CaveReview" --static --wait=2.2 --screens=69,98,99,100,101,131,132,164,165,166,198,227,229,257,258,259
Scripts/PhotorealQA/run_capture.sh "$PWD/Saved/CaveReview/sweep.txt"
python3 -I Scripts/PhotorealQA/check_art_routes.py
python3 -I Scripts/art_coverage.py --out Saved/art_coverage.csv
python3 -I Scripts/art_standard_check.py
```

Review the frames in `Saved/RoomDetail`, `Saved/ArrowDetail`, `Saved/SnowCastle`, `Saved/Guardroom`, `Saved/Shafts`, `Saved/CaveWalk`, `Saved/RockPits` and `Saved/CaveReview`. The checks validate the recorded scenes and destinations. They cannot judge lighting, material detail or seams.

### Source and import notes

The four 6 m wall variants in `SourceAssets/Art/PhotorealPass/Caverns/Caverns.blend` share the FieldBoulder texture set. Their three exported detail levels have 6,940, 3,400 and 1,560 triangles. The source deliberately retains more vertices around rock joints than a regular grid wall. All four stay below the hard limit. The kit uses `M_Town_Surface` from Structures. Its `surface_parent` entry prevents a partial import from replacing the shared graph.

The source generator and importer can rebuild these modules in a working copy with the Structures materials installed.

```bash
blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Caverns/build_caverns.py
DINK_KIT=Caverns DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
```

The rock pit has 3,168, 1,536 and 600 triangles across three detail levels. The rim is continuous at the inset disc. A ray from the camera intersects the inside of a cylinder beneath the plane. This keeps the opening attached to the active placement without cutting a hole in the terrain when a script hides it. The top surface on 180 follows the bank at 16 degrees. The dense radial segments preserve the outline close to the camera, above the floor kit’s soft target and below its hard limit. The boulder on 277 uses its original actor and a child mesh without extra collision.

```bash
blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Sinkhole/build_sinkhole.py
DINK_KIT=Sinkhole DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
```

The source audit now reads the `lod0_triangles` field. This exposed nine existing static corpse meshes over the 20,000 triangle prop limit. The audit still fails on 85 source assets. There are also 37 missing family declarations, 54 material findings and two texture findings. Some assets have more than one finding. The shared terrain rows document existing texture sets. The two bows retain their bake documentation on the 30 rigid pieces that use the same materials. These changes affect the source records only.

## Town blocks, 20 December

The old street assembly repeated whole sections of wall at screen boundaries. The rebuilt blocks have 16 continuous street fronts and 40 rear wings around service lanes and courts. Rear buildings on the Terris and Windemere banks have masonry foundations. All 218 wall, gable and roof placements are within one 2.5 m bay of a body in their own block. The shortened northern wing on 219 leaves the pine on 187 in the gap between roofs.

The fronts use 15 studded leaves for 16 original door placements. The locked and unlocked states on 497 share a single leaf. Of these entrances, 14 lead to interiors. The fifteenth is the mother's speaking door on 505. All 14 walks use screen scripts. The test visits 497 last with thief set to 2. Ryan leads Dink into 68 as part of the quest. The earlier test that forced the open vision with scripts off sometimes left movement held. The second story route checks the locked vision and the answering door.

The walk checker uses the collision export and original warp destinations, including the strips of ground across screen boundaries. It checks the core 60 cm inside the walls. Run both sizes because the conversion to map pixels can round differently. Both the 28 cm and 30 cm checks found zero reachable samples inside the cores of the 56 runs. The final rendered log counts 5,531 modules and 260 hidden cards on 36 screens, including the structures sharing those screens. The town kit alone contributes 5,485 modules and hides 242 cards.

```bash
python3 -I Scripts/assemble_town_houses.py
python3 -I Scripts/PhotorealQA/town_walk_check.py --radius-cm 28
python3 -I Scripts/PhotorealQA/town_walk_check.py --radius-cm 30
python3 -m unittest Scripts.tests.test_town_house_coverage
for route in town_entries town_blocks town_story
do
    Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/$route.txt"
    cp Saved/PhotorealPass/lighting/tools/capture.log "Saved/$route.log"
    python3 -I Scripts/PhotorealQA/town_log_check.py "Saved/$route.log"
done
python3 -I Scripts/PhotorealQA/check_town_entries.py --story Saved/TownStory --log Saved/town_story.log
python3 -I Scripts/art_coverage.py --out Saved/art_coverage.csv
python3 -I Scripts/PhotorealQA/town_table.py Saved/town_table.csv Saved/art_coverage.csv
```

Review the doorway views in `Saved/TownEntries`, the roof lines in `Saved/TownBlocks` and the reactions and shorelines in `Saved/TownStory`. Recheck grass, roof seams and wall decorations after any terrain or kit change. The bank at the western bend on 472 needs a more convincing connection to the waterfront buildings. No new paths or gameplay collision were added.

## Shop signs and warehouse corners

The four double-sided signs cover all eight active placements of sequence 458. The original pictures show a tankard, a cross, a fish and a tan mark with a tapered base. The last is treated as a trade badge. The unused violet bottle has no placement in the imported map. The two hidden story duplicates on 504 and 538 remain excluded. Each sign shares the world transform of its actual door, even when the neighbouring screen owns the façade.

The Blender source has closed meshes, three detail levels, a forged bracket with interlocking links, a raised emblem on each face and no collision. The in-game model uses the existing OakWeathered texture set and the Town surface parent. The old loose healer sign is no longer placed. The first building on 538 stops one bay short so that the crate and its hit animation stay at the same spot. Two decorative sacks are offset along the gable on 539.

```bash
blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/ShopSigns/build_signs.py
DINK_KIT=ShopSigns DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
python3 -I Scripts/assemble_town_houses.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/shop_signs.txt"
python3 -I Scripts/PhotorealQA/check_shop_signs.py
python3 -I Scripts/PhotorealQA/town_log_check.py Saved/PhotorealPass/lighting/tools/capture.log
```

Check the two faces and approach of each sign in `Saved/ShopSigns`. The emblem and metal straps should be clear of the plank seams. Check `crate.png` and `sacks.png` against the ends of the warehouses. The two clearance checks use the recorded mesh bounds.

## Props at the play camera

Unreal's imported screen sizes of 0.75 and 0.5625 showed missing slats on the large crate at a distance of five metres. The problem persisted with grass disabled. The middle and far meshes now use whole timber boards derived from the baked game mesh in the merge step. The large crate has 312, 228 and 132 triangles. The small one has 300, 216 and 120. Both keep the original detailed model and textures. All 39 props and the four shop signs use the same 10 and 20 metre transition distances as the generated kit levels at 90 degrees and 16:9. The actual distance changes with field of view and mesh scale.

The mesh-only import uses installed materials. A clean content build needs the full kit first. After changing the joinery, merge the five bakes into `Props/_build/Props.blend`, publish the updated FBX files and triangle counts, and scrub the exported paths before importing.

```bash
p=SourceAssets/Art/PhotorealPass/Props
blender -b "$p/_build/Props.blend" --python-exit-code 1 --python "$p/tools/props_merge.py" -- SM_Crate_Large_PR SM_Crate_Small_PR SM_Chair_Oak_PR SM_Bench_Oak_PR SM_Table_Oak_Long_PR
python3 -I "$p/tools/props_publish.py"
python3 -I Scripts/scrub_private_paths.py --fix "$p/_build/Props.blend" "$p"/{Crate_Large,Crate_Small,Chair_Oak,Bench_Oak,Table_Oak_Long}/SM_*.fbx "$p"/_build/SM_{Crate_Large,Crate_Small,Chair_Oak,Bench_Oak,Table_Oak_Long}_PR.fbx
touch "$p/manifest.json"
DINK_KIT_MESH_ONLY=1 DINK_KIT=Props DINK_KIT_FOLDER=Props Scripts/import_town_exteriors.sh
DINK_KIT_MESH_ONLY=1 DINK_KIT=ShopSigns DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd" "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/PhotorealQA/check_prop_lods.py" -nullrhi -unattended -nosound -nosplash -stdout
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/crate_lods.txt"
python3 -I Scripts/PhotorealQA/check_prop_views.py crates Saved/PhotorealPass/lighting/tools/capture.log
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/furniture_lods.txt"
python3 -I Scripts/PhotorealQA/check_prop_views.py furniture Saved/PhotorealPass/lighting/tools/capture.log
python3 -I Scripts/PhotorealQA/prop_silhouettes.py
```

The commandlet verifies all three levels and their screen sizes, every section's material and the triangle counts for both crates, all four signs and three furniture meshes. In `Saved/CrateReview`, compare the automatic camera view with the three forced levels for each size. The far level keeps the four outward texture faces on each of three stacked timbers and uses two recessed spacers for the gaps. No level should expose the ground through the crate.

The crate regression test projects the outer faces onto a grid from each side, ignoring the recessed backing. It identified missing sides in both original reductions for each size. The new exports pass all six directions at every level.

The table keeps its legs, aprons, lower rails and stretcher. The bench loses only the proud tenons and extra loops in its seat. The chair keeps all its braces and the crest rail, with fewer sections in each bent leg. Compare the three levels in `Saved/FurnitureReview`. Spawn at map y 289 for rooms 162 and 196. At 339 the exit can trigger before the camera settles. The view checker verifies the active screen and detail level at each shot. The camera in 162 looks between the barrels to see the chair.

In the Terris tavern, the red merchant's standing cylinder originally overlapped bench S034_P29 by 10.1 cm. The 18 cm visual offset leaves 7.9 cm of clearance without changing the authored hardbox. The checker reads the cylinder and the bench bounds in the captured scene. The final checks cover the five meshes in Blender, material slots and distances on all 43 Unreal packages, the family and town tests, and the in-game views.

| Prop | Near, middle, far triangles | Previous loss | Revised loss |
|---|---|---:|---:|
| Long table | 252, 204, 168 | 39.7% | 1.0% |
| Bench | 160, 112, 96 | 37.7% | 1.2% |
| Chair | 328, 248, 208 | 32.6% | 6.7% |

Loss measures the largest fraction of the near mesh silhouette missing on the far mesh in five orthographic views. The script rasterizes triangles on a 512 px square using Pillow and writes `Saved/PropSilhouettes.csv`. Review the standing brazier, wall torch, stool and lantern next. The measurement ignores textures, cutouts and internal details.

## Hidden pine passages

| Original host | Script | Room | Return exit |
|---|---|---:|---|
| S307_P13 | s2-sec1 | 101 | S101_P01 |
| S659_P06 | s2-sec3 | 69 | S069_P01 |
| S710_P14 | s3-sec1 | 227 | S227_P01 |

The original scroll grants fireball magic. Casting at each dry pine starts sequence 20 and a one-second burn before the shock effect. Picture 89/10 replaces the trunk with the split stump and timber stair. The midpoint of the new touch rectangle is ten map pixels west and ten north of the original sprite point. The shaft scales separately on each axis. Its footprint clears the grass while open. The tree returns on re-entry because the attached script returns from `dam-fire.c` before the ordinary tree's editor override.

The shoring, ash bank, roots, stump and treads form one mesh with 3,772, 2,516 and 1,376 triangles. The close view exceeds the 1,000-triangle floor target and stays within the 4,000 hard cap. The lower steps use the shared view-dependent stairwell shader. The ground, original hardboxes, trigger coordinates and DinkC files remain unchanged.

A walk from the north could carry Dink straight back through the exit one frame after arrival. The previous teleport guard only handles overlaps during placement. Successful script loads now discard the pending input and stop the pawn's velocity, matching the stop in `load_map`. Check that Dink stays in the room until the next walk, that the scripted touch fires without the greybox fallback and that the return restores the standing pine.

```bash
kit=SourceAssets/Art/PhotorealPass/SecretPassage
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/build_passage.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
touch "$kit/manifest.json"
Scripts/build.sh
DINK_KIT=SecretPassage DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/secret_pines.txt"
python3 -I Scripts/PhotorealQA/check_secret_pines.py
DINK_TEST_RUN=SecretTrail Scripts/test.sh 'Dink.Import.Greybox.DoorOverlapIntentRetry+Dink.Import.Greybox.LoadScreenPlacementDoesNotWarp+Dink.Import.Greybox.ScriptNoHardWarpOverlap+Dink.Art.Family+Dink.Gameplay.Probe.ChJBowLore'
```

The targeted run passed all 31 tests, including the chapter 19 bow-lore route. The wider run also covered the room exits and spell behavior. The test sets overlap. Inspect the fire, step edges and ground contact in `Saved/SecretPines`. The scene audit records the trunk during the burn. It omits billboard effects, so the flame needs a visual check.

The final 30 fps route passed all three return walks. The 24 captures show the fire and the cleared stair edges after the stump adjustment. Turning the camera back into rooms 101 and 69 while standing against the exit puts Dink’s head close to the lens. Keep those two views open for the interior camera review.

## Windemere stones, 20 December

The red stone at the duck enclosure splits along two faults. The flanking rock stays intact when the gate opens. Three granite placements use the same mossy stone. The southern slab at the cliff has horizontal bedding. These four Blender meshes have three closed detail levels each, with 3,120 to 5,680 triangles in the nearest view. Their materials reuse the FieldBoulder texture set.

| Screen | What to check |
|---|---|
| 536 | Walk north from (381,133). Before the fix Dink went inside the cracked stone to y=46.5. He now stops at y=70.5. After the bomb he reaches y=41.1. The script removes 15, 16 and 26. Check the gap after re-entry with s4-duck 1 and the monument with s4-duck 2. |
| 535 | Place the bomb at (86,389). Move west first, then walk back to the exposed heart. The original cliff at y=339 blocks the northern approach. Maximum life increases by ten. The rock stays gone on a later visit. |
| 601 | At strength 3 the stone stays over the barrel. At strength 8 it moves east and exposes the barrel. Check both return visits. The original s1-roc script uses engine x values of 350 and 285. The map coordinates shown by the debug console are 330 and 265. The imported stone begins at map x=295. The westward push goes past the original point. |

The actor models in families.json keep the original sprite owners. They follow visibility, position and removal. Their authored orientation replaces the random yaw only on the named actors. The same family can still use a different mesh on ordinary placements. Script-created hearts now fit their first picture at 2.5 cm per pixel, with the script's size applied afterwards. The gold heart used to be 11 cm wide and hidden in grass. It is now 82.5 cm wide. The fuse and bomb in this route still use the original picture presentation.

The level importer builds the legacy solid collision from vision 0. Comparing the selected vision with itself missed the entire row of gated stones. The pawn now gets the differences from the imported collision even when a script changes the vision without a redraw. The script simulation continues to read the selected map. This applies to other legacy screens with alternate visions. Screens that own their runtime hardness projection use their existing path. No DinkC, hardness export or hardbox was edited.

Run from the Unreal project. Each art import writes the same structures report. Check the four module names, three LODs and material slots before another import. The capture runs dam-bom directly to exercise the fuse, hits and rewards. The chapter 9 probe covers buying and arming the item.

```bash
kit=SourceAssets/Art/PhotorealPass/Windemere
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/build_stones.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
touch "$kit/manifest.json"
DINK_KIT=Windemere DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/windemere_stones.txt"
python3 -I Scripts/PhotorealQA/check_windemere_stones.py
```

The walk audit tests the capsule against each body. Penetration exceeded 1.8 m in the two vision-gated rocks before the correction and measured zero for all four gate stones after it. A walk into the intact stone ends with a timeout. The checker uses Dink's stop coordinates to distinguish that result from an unexpected obstruction.

## Koka fish, 20 December

Eight fish breach in the marshes on 634, 665 and 697 and at the Koka crossing on 727. The fish are hidden between jumps. Each 700 ms clip carries the body 30 pixels west and one pixel south to the splash position in `fish1.c`. Sequence 433 uses three stages of foam and spray, including the initial frame before the animation advances. Sequences 439 and 441 use four resting silver and gold trout on 734 and 760. The rig, resting meshes and spray have three levels of detail.

The western lip on 727 previously showed dry sand at the landing. The revised water mask and 23 interior terrain vertices expose the shallow channel. No edge vertex, trigger, hardbox or script changed. Walk south from 222,320 to 759. Keep the full terrain export in a comparison directory. Its current inputs also change unrelated screens. Only the 727 patch belongs to this pass. `Scripts/export_import_bundle.py` applies `koka_tidepool` when emitting the water mask. After a mask change, run `Scripts/import_greybox.sh --region koka_isle --no-test` and restore the world coverage report before counting open rows.

```bash
kit=SourceAssets/Art/PhotorealPass/Unclaimed
blender -b --factory-startup -t 3 --python-exit-code 1 --python "$kit/tools/export_fish_ue.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit/fish/Fish/Export"
DINK_PHOTOREAL_ONLY=fish Scripts/import_photoreal_art.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/koka_fish.txt"
python3 -I Scripts/PhotorealQA/check_koka_fish.py
```

All 115 focused Python and 48 Unreal tests passed. Five Unreal tests logged temporary world teardown warnings. The imported fish has seven bones and the three body meshes each have 1,800, 900 and 450 triangles across their detail levels. The rendered check covers 131 frames on six screens and the walk to 759. Check for missing jumps, misplaced spray and any flash of the old artwork. The earlier Windemere regression passed 165 tests including all 20 story chapters, with warnings in seven tests. That run predates the fish changes.

## Broken floors and roof damage, 20 December

The original first four pictures of sequence 89 stood upright. Three rooms on screens 5, 66 and 193 now use broken oak planks. Five placements on 154 share four shapes of exposed shale. The second picture also has an offscreen collision proxy at S154_P44 which needs no art. The indoor and outdoor uses of picture 89/3 share a family. The `instance_meshes` entries select the correct surface for the background placements. A missing override leaves the original component visible for the whole group. The room on 5 has an actor, so it keeps the default oak mesh.

Each model carries a broken edge, small splinters or stone fragments and a surface that follows the view into the gap. The ground stays continuous underneath. The close meshes use 3,316 triangles, over the 1,000 soft target for ground modules and below the 4,000 hard cap. The next two levels use 1,360 and 492. Blender checks the seams and winding before export.

On 439 the intact roof gives way to exposed glowing rafters and finally to the burnt house. The burning roof already carries the ember material. The animated damage mark at S439_P29 previously remained visible over it. Both marks now leave the burning house and all eleven leave the ruins. Twelve of these marks were already hidden by state swaps. The audit now checks the authored cottage, the screen tag, the base visual, the state model, the actor and its vision before counting that work. The route also returns to the intact cottage.

```bash
kit=SourceAssets/Art/PhotorealPass/Fissures
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/build_fissures.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
touch "$kit/manifest.json"
DINK_KIT=Fissures DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/fissures.txt"
python3 -I Scripts/PhotorealQA/check_fissures.py
```

The final route passed all 18 views. The two hard edges stopped Dink at y=157.62 on screen 5 and y=148.12 on 154. At y=61 on 154 a two-pixel stripe of original map collision stops the approach from x=444 at x=430.12. From x=419, between the stripes, Dink reached the target at x=383 through the open fissure.

The editor rebuilt without warnings. All 1,126 Python tests and 137 Unreal tests passed. Five Unreal tests warned during temporary world cleanup and the fitted lifecycle test warned when looking up a missing test mesh. The full story run cited above predates this pass. Comparing the coverage CSVs before and after the floor and cottage changes found exactly eight openings and thirteen damage marks changed.

## Story structures and Stonebrook rails, 20 December

On 489 the Cast camp tent, its yard and the barrier share the original actors' visibility. The west end stays open for the scripted walk into the camp. On 731 six actors draw 26 bamboo fence sections. The long side pictures used to overlap. Each pair now shares one joint. The assembler fits each section to the world endpoints of its map line, including the skew of the Koka beach. Test both screens with vision 1 and then vision 0. Also check the arena by setting the duck game fact and entering through the normal screen script.

The optional `vision` field in a structure set requires one source actor with that vision on that screen. Its actor owns the entire set. A missing mesh keeps the old picture visible. No additional collision, navigation or grass clearing remains when the actor leaves. For the bridge, `deck_cm` gives length, half width, base, rise and ramp length in centimetres along local X. The first mesh owns the shore pivot. The character, foot placement and camera follow the raised deck. Its collision stays flat on the original map.

The south approach to the gap on 533 stops Dink at map y=211.46 while story is 9. The map blocks y=157 through 209. With story 10 the two halves meet at y=200. Dink reaches the north bank at y=60. The player surface is 52 cm above the water over a bed 34 cm below it. The audit uses the script for these walks and also checks manually selected states, including the empty state. The `windemere_bed` adjustment changes 187 interior vertices on 533 and `windemere_channel` opens the water mask. Preserve the seam vertices, gameplay data and all other screens. After changing the mask, refresh the Windemere region with `Scripts/import_greybox.sh --region windemere --no-test` and restore the world coverage CSV.

The new pieces use individual planks, piles, ties and braces. Their highest detail levels use 6,296 to 9,512 triangles, over the 3,000 soft target and below the 10,000 hard cap for kit pieces. Each span is 6 m wide and 7 to 12 m long. Each has three authored levels of detail. The rope and timber materials come from the installed Structures and SecretPassage kits. Use mesh-only import to preserve those shared materials.

The two north-south rails far below screen 375 at y=601 and 602 duplicate the pen on 407. The coverage check requires the hidden records, nearby matching origins on 407, their actual rails and the photoreal swap assets. The visual rail uses the 4.18 m source length and 4 m replacement post spacing. Keep the original collision mesh and the gap at the west gate. The pen route looks back at both fence lines and enters the beach game by its story fact.

```bash
kit=SourceAssets/Art/PhotorealPass/RiverBridge
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/build_bridge.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
touch "$kit/manifest.json"
DINK_KIT=RiverBridge DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
python3 -I Scripts/assemble_structures.py --screens=489,533,731
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/story_structures.txt"
python3 -I Scripts/PhotorealQA/check_story_structures.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/stonebrook_pen.txt"
python3 -I Scripts/PhotorealQA/check_stonebrook_pen.py
```

All 1,131 Python tests and 140 Unreal tests passed in the wider run, including Ch8Knights and Ch9Windemere. Five tests warned during temporary world teardown and FittedLifecycle warned on a missing test mesh. After the center rope and pigpen adjustments, 35 focused Python tests and 18 Unreal tests passed, with the same missing test mesh warning. The 28-view route checked 12 scene logs. The extra pen route checked seven views on three screens. Scoped regeneration reproduced the published structure sets byte for byte.

## Field art and scripted hazards, 20 December

In Nadine’s room on 66, the two scorch marks were behind the north wall. Pictures 158/2 and 158/3 now project onto the matching plaster panels. The family rows accept the original `box-e` script and restrict the effect to the specified origins. The checker compares the two projections with individual wall instances. SceneAudit also lists the original components, whose main and depth passes are disabled. Check the cottage states on 439 separately after edits to sequence 158.

Pictures 121/4 and 127/4 show fallen duck heads. They use the landed model and scale from screen 145, centered at their original map points. A lantern lights the remains on 100. Approach from the north. A direct debug jump to (501,282) starts inside the rock. Walking south from (501,195) stopped at (499.3,253.8) before the blocked rows at y=258 through 260.

The authored briar on 192 has six canes and three levels of detail at 4,960, 2,420 and 960 triangles. Only S192_P05 gets this model. Its buried root follows the damage point. Check 15 damage from that actor directly because nearby slimes can change total health.

On 366 the two stationary fires sit in the bone sockets, with angled inner layers and a flickering light on each pole. Scripted missiles still take the Hellfire material. Both poles remain inside their original map footprints. Run the screen script so the table used for the gate trigger stays hidden. Holding a walk into the gate produced five contacts for five health each and repelled Dink to y=139.26. Timing can change the count. The check compares health with contact cues.

```bash
kit=SourceAssets/Art/PhotorealPass/Briar
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/build_briar.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
touch "$kit/manifest.json"
DINK_KIT=Briar DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Photoreal/Structures/*Briar*.uasset
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/field_art.txt"
python3 -I Scripts/PhotorealQA/check_field_art.py
```

The 22 field views passed the art and interaction checks. A second route checked 18 views including the four cottage states. All 1,136 Python tests and 138 Unreal tests passed. Five temporary worlds logged actor teardown warnings. FittedLifecycle logged its missing test mesh.

## Northern snow ledge, 20 December

Screen 149 sits outside the exported playable route. Use a debug jump to inspect it. No warp, actor, terrain height, collision or script changes are required. The lodge uses the existing FBXs and bakes for pictures 96/1, 96/2, 96/3 and 96/10. The closed door fits the two steps built into the lower storey. Each module samples a different point on the snow. The two thresholds need different offsets to sit on the same 24 cm step height. The second storey and slate roof share the centre of the walls, excluding the projecting steps. A separate snow layer follows the four roof slopes.

The two red guards are background pictures. Their poses come from the original project knight rig with adjustments to the legs, upper bodies and axe grips. Each uses the red armour bake and additional finger plates in the nearest view. The far model drops the collapsed faces of one helmet rivet. Keep the rows restricted to placed pictures 273/2 and 279/4. The scripted actors on 342 and 374 still use frame 1 and their live character models.

The willow on 149 has script `big` and sits entirely beyond the east edge at map x=753. It stays hidden under the normal offscreen rule. The last three images show it hidden, exposed for inspection with `dink.ParkedPlacements 0`, then hidden again after restoring the setting. Its centre is beyond the volume of the scene audit.

```bash
kit=SourceAssets/Art/PhotorealPass/SnowLedge
blender -b --factory-startup -t 3 --python-exit-code 1 --python "$kit/pose_guards.py"
blender -b --factory-startup -t 3 --python-exit-code 1 --python "$kit/roof_snow.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
python3 -I "$kit/assemble_kit.py"
DINK_KIT=SnowLedge DINK_KIT_FOLDER=SnowLedge Scripts/import_town_exteriors.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Photoreal/SnowLedge
python3 -I Scripts/assemble_structures.py --screens=149
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/snow_ledge.txt"
python3 -I Scripts/PhotorealQA/check_snow_ledge.py
```

The 16 final views passed. SceneAudit confirmed 19,906 triangles per guard and 2,720 for the roof snow at the highest detail level, reduced from 20,586 and 8,960. All three meshes have three imported detail levels. The lodge still has opaque windows and a closed exterior. The guards are static just like the original background pictures.

30 December: both guards wear the rebuilt knight armour. `pose_guards.py` now poses the knight's own hands round the axe, so the separate finger plates are gone, and it takes the knight's first three reduced models. A guard has 15,210, 7,564 and 3,576 triangles at the three detail levels.

All 138 Unreal tests passed before the final reduction. Six tests logged 15 warnings, 14 during temporary-world teardown and one for the FittedLifecycle test mesh. The rendered checks used the reduced assets. In the first Python run one test still expected the offscreen willow to have no binding. The revised test checks its sole placement, original coordinates and absence of an executable script. The 1,138 functional tests passed on rerun. The two repository-wide privacy checks had passed in the full run. The changed files also passed a separate scan.

## Mainland escarpment, 20 December

Tile sheets 6 and 7 depict an escarpment with a gravel path and a cut through it. The 1997 map blocks narrow outlines at the foot and lip. It leaves wide portions of the face walkable, including the route east of the movable boulder on 277. Lifting only unreachable ground left the ridge nearly level on 278 and 285. The new profile raises the walkable core, narrows around passages and returns to the previous height at boundaries and protected features. The same grid still drives the drawn body and camera lift. Collision and script coordinates stay on the original plane.

The two sheets occur on 36 screens. The four settlement screens retain their existing heights. Across 32 outdoor screens, 30,784 vertex heights changed. The exporter fits the grade on the raster, then bounds each new steepening using the physical distance between adjacent vertices, including diagonals on the sheared layout. The steepest increased grade was 30%. The world raster check reported 20 walkable samples over 20 degrees before and after this work. No camera rays were blocked in 6,765,984 samples. Shared grid rims had zero height mismatch.

The fitted ledges use five sandstone pieces at 1,152, 520 and 240 triangles. Their roots follow the solid pixels. A run breaks where the original wall stops and leaves space around scripted actors. There are 705 instances on 27 screens. The assembly keeps other sets on 182, 248 and 274 intact. The CliffRock set uses the installed rock scans with fractured beds in the base colour, normals, height and ambient occlusion. The new texture-only import uses the existing 2.7 m physical scale. Rebuild the materials and generated maps separately if the scale or other shared parameters change.

The route captures 50 frames. On 285 the lower approach stopped at (218.22,274.02) and the upper approach at (207.88,261.98). The east walk entered 286 at y=125. The two shaft rims remained in place and the pit on 243 followed its vision. Pushing the boulder on 277 revealed the way to 131. All 142 Unreal tests passed. Six tests logged 15 warnings from temporary worlds and the missing FittedLifecycle mesh. All 1,143 functional Python tests passed. The whole-tree privacy tests were excluded from that count.

The ordinary full export differs from the installed atlas on 105 screens even before the ridge work. Use the scoped refresh below. Keep a copy of the previous atlas and its header to check the area of change on first application. For a repeat run, compare the two atlas files directly and run the view checker without `--before`.

```bash
env_dir=Content/Dink/Data/Environment
kit=SourceAssets/Art/PhotorealPass/Escarpment
terrain=SourceAssets/Art/PhotorealPass/Terrain
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/build_escarpment.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"
touch "$kit/manifest.json"
DINK_KIT=Escarpment DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
python3 -I "$terrain/tools/build_sets.py" --refresh CliffRock
DINK_ENV_LAYER=CliffRock Scripts/import_environment_materials.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Photoreal/Structures/*Escarpment*.uasset Content/Dink/Textures/Environment/T_Env_CliffRock_*.uasset
python3 -I Scripts/assemble_structures.py --escarpment
python3 -I Scripts/export_landforms.py --preserve-outside-escarpment "$env_dir" --check
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/escarpment.txt"
python3 -I Scripts/PhotorealQA/check_escarpment.py
```

The `cliff_face` review remains open. The long slopes still need stronger outcrop silhouettes, particularly away from the lower ledge. The high view of 178 also exposes a straight edge on the adjacent terrain. Inspect the smaller ridges on tile sheet 5, the snow, the Darklands and the rock masses independently.

## Granite outcrops, 20 December

The first models stood in rows of tall columns. The second pass lowered the shoulders, broke up parallel joints and placed small stones near the foot. Two narrow snow bands needed a finer sampling grid. Six closed meshes use three authored detail levels and two materials from the field boulder textures. Blender checks the faces, winding and intersections on all three levels.

The installer packs 1,677 pieces on 59 of the 76 rock screens plus the upper edges on 288 and 395. It follows the original closed outlines across seams and rejects exterior, reachable and warp-connected space. The full rotated footprint of every stone fits within the remaining area. The map still controls walking and missiles. Each imported model gets one convex hull for the play camera. Existing structures, terrain heights and scripts are unchanged.

Repeat the asset build from the Unreal project, with the import bundle and connectivity export present.

```sh
blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Outcrops/build_outcrops.py
DINK_KIT=Outcrops DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
python3 -I Scripts/assemble_structures.py --outcrops
python3 -m unittest Scripts.tests.test_outcrops
Scripts/build.sh
Scripts/test.sh 'Dink.Art+Dink.Gameplay.Hardness+Dink.Movement.Landforms+Dink.Gameplay.Push+Dink.Gameplay.Prop+Dink.Gameplay.EastWilds+Dink.Import.Greybox.LoadScreenPlacementDoesNotWarp'
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/outcrop_survey.txt"
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/outcrops.txt"
python3 -I Scripts/PhotorealQA/check_outcrops.py --survey Saved/OutcropSurvey
```

The close route includes the northward stops on 445, 510 and 596 and a walk from 562 to 563. The stops stayed within one map pixel of their original positions. The normal 4 m camera shortened to 3.70 m on 445 and 2.34 m on 596 with Dink still visible. The first survey point on 112 dropped through the shaft to 144. The repeat starts beside it.

Keep the ground review open. On 494 and 496 the narrow bands still show large patches of soil. Snow needs softer transitions around the stone on 149. The 17 remaining rock screens are 58, 59, 92, 122, 124, 160, 276, 277, 348, 349, 377, 505, 523, 573, 735, 765 and 766. Review the scripted body on 58, the push route on 277 and open edges before adding any large stones there.

## Gravel and snow around granite, 20 December

`GraniteScree` uses the existing CC0 rock_ground, rock_face_04 and rock_face sources. Small tilted flakes contribute to colour, normals, occlusion and height together. A shifted patch crosses the source texture seams. The material repeats every 3.65 m. The maximum ratio of the roughness and occlusion texture's average edge step to its median interior step fell from 1.99 to 0.94.

The terrain exporter reads the installed outcrop centres, scales and angles after assembly. It keeps gravel around the bases, letting snow or grass through between stones. The waterline limits that blend. On a screen with all four material slots occupied, drawing the two sides of one ridge as different types of rock left a visible break on 494. Short rock banks now use the granite too. On 277 the two grasses share a channel to keep both the sandstone cliff and the gravel below.

All 76 rock maps have a granite layer. The 94 changed ground records include adjacent screens. The 1,040 outdoor joins stayed within 3/255 by material and 1/255 for shore distance. The shoreline itself, placement data, warps, sprites, samples and collision matched the previous export. The new mask changed the decorative bank scatter on 596 from 64 pieces to 55. The control export already differed from the installed shore placements on 533 and 727. This pass preserved both installed sets.

The ignored analysis cache held an older layout. Rebuilding it reproduced the original bundle inputs including world layout SHA-1 `6ff8ae3f3c7632f328d5eaa23b2f47c9442731e6`. Compare the inputs before importing. Run from the Unreal project after assembling the outcrops. Save the previous ImportData for the optional `--before` comparison. Check the shore placement diff on 533 and 727 after a full export.

```bash
terrain=SourceAssets/Art/PhotorealPass/Terrain
python3 -I "$terrain/tools/build_sets.py" --refresh GraniteScree
DINK_ENV_LAYER=GraniteScree Scripts/import_environment_materials.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Textures/Environment/T_Env_GraniteScree_*.uasset
Scripts/import_greybox.sh --region all --export
python3 -I Scripts/PhotorealQA/ground_mask_seams.py ImportData --check
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/rock_ground_survey.txt"
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/rock_ground.txt"
python3 -I Scripts/PhotorealQA/check_rock_ground.py --survey Saved/RockGroundSurvey
```

The 98 checked frames include the overview survey and 47 final captures. The latter cover the revised material joins, the bank, the play camera and views 1.1 m above the terrain. The survey ran before the final texture seam polish. Screens 112 and 149 no longer have brown discs in snow. On 494 and 496 the gravel follows the stone. The open formations still need attention, especially 122, 276–277, 348–349, 377 and 523. The low view of 58 led to the contact correction below.

## Placed bodies and Joppa, 20 December

The low view on screen 58 exposed a peak under the centre of the pool. Its edge hung in the air. The height atlas now supports the whole sheet at 342 mm and eases back into the slope. Nine outdoor placements share this treatment across screens 58, 91, 92, 94, 157, 158, 222 and 238. All 535 grids were checked against the previous atlas. Water beds and shared rims stayed fixed. This is a render surface. Original walkability, script coordinates and trigger areas stay in the map.

The nine posed human meshes have three authored levels each. Together their nearest levels use 175,482 triangles, down from 431,615. Each still exceeds the soft target of 6,000 and fits the hard limit of 20,000. Dink and Milder use new 2048 px bakes from the rigged sources. Their former UV layouts collapsed at the edge of the image. Picture 436 also uses a rougher pool with a stained perimeter. The new source covers 4.47 square metres within a 3.49 m span. The original Blender sculpts remain intact. Rebuild with the fitting tool so that the exported levels include the repaired normals and tangent space.

For a refresh of the installed kit, run from the Unreal project directory with Blender 5.3 and the source bundle present.

```sh
kit=SourceAssets/Art/PhotorealPass/Corpses
python3 -I "$kit/tools/build_dink_pool.py"
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$kit/tools/fit_bodies.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"/*/SM_Corpse_*.fbx "$kit"/Dink_Dead/*.fbx
python3 -I "$kit/tools/make_kit_manifest.py"
DINK_KIT=Corpses DINK_KIT_FOLDER=Corpses DINK_KIT_REFIT_BODIES=1 Scripts/import_town_exteriors.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Photoreal/Corpses
python3 -I Scripts/export_landforms.py --pool-beds Content/Dink/Data/Environment --out Saved/BodyGround
```

Compare the generated PNG and JSON with the installed files before replacing them. A second application should be byte-identical. The narrow import uses installed master materials and updates only the nine models and the three revised texture sets.

```sh
Scripts/build.sh
Scripts/test.sh 'Dink.Art.Bodies+Dink.Gore'
Scripts/PhotorealQA/run_capture.sh Scripts/PhotorealQA/placed_bodies.txt
python3 -I Scripts/PhotorealQA/check_placed_bodies.py
```

The route takes two angles for each of 12 placements and five story frames. The talk on 58 removes S058_P06 through a return visit. On screen 419 the route starts the real family scripts and applies damage to s5-fmom. Picture 365 resolves to the Joppa model, keeps the same bounds as the camera moves and clears on exit. A death with no explicit compatible mesh still has the sprite fallback. This test drives the failure scene directly and does not play through the whole rescue. Pass `--before DIR` to the checker for a comparison with the atlas before the edit.

Low angles also exposed plain walls on screens 86 and 100, investigated below. The ground survey on 58 predates this correction.

## Hellfire Cave and the dragon recess, 20 December

Screens 85 and 86 share an 81 by 27 metre room. The original turf strip still runs from the shaft to Milder. The basalt columns and talus follow the far side of the lava and frame the arena. The roof hangs from above five metres. A 14.3 metre shadow enclosure keeps sunlight off the column tops. The walls and freestanding stacks block camera sweeps only. Walkability, the shaft and the story still come from the original map.

Two raised lava beds use the installed LavaCrust textures. Their heat comes from the lower parts of the crust, with a moving current under a stationary surface. A separate light pass at 14 points gives firelight on nearby stone. While a bed is installed its underlying terrain material has the original glow disabled to keep white cracks off the turf. The worn lane, the boarded shaft and Milder's pool have clearings in the short grass. The indoor grass verdict covers these two rooms. Screen 134 retains its own open finding.

On screen 100 the former continuous south wall hid S100_P34. The rock lintel, pillars and sill frame the opening. A fourth suspended lantern lights the recess. Only the model is offset 3.8 metres north of the original map point. The original solid line stops Dink at the entrance.

Regenerate from the project root with the FieldBoulder and LavaCrust texture sets installed. All eight meshes include three authored detail levels. Basalt and Lava use separate kits in the Structures folder.

```sh
Scripts/build.sh
root=SourceAssets/Art/PhotorealPass
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$root/Basalt/build_basalt.py"
blender -b --factory-startup -t 4 --python-exit-code 1 --python "$root/Lava/build_flow.py"
python3 -I Scripts/scrub_private_paths.py --fix "$root/Basalt" "$root/Lava"
DINK_KIT=Basalt DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
DINK_KIT=Lava DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
dest=Content/Dink/Photoreal/Structures
python3 -I Scripts/scrub_private_paths.py --fix "$dest"/{SM_Basalt_*,SM_Lava_Flow_*,MI_Hellfire_Basalt,M_Hellfire_Flow}.uasset
python3 -I Scripts/assemble_structures.py --screens=85,86,100
python3 -m unittest Scripts.tests.test_hellfire
Scripts/test.sh 'Dink.Art.Hellfire+Dink.Art.InteriorCamera'
Scripts/PhotorealQA/run_capture.sh Scripts/PhotorealQA/hellfire.txt
python3 -I Scripts/PhotorealQA/check_hellfire.py
Scripts/PhotorealQA/run_capture.sh Scripts/PhotorealQA/field_art.txt
python3 -I Scripts/PhotorealQA/check_field_art.py
```

Check the edge camera stops, the low lava view two seconds apart, both directions of the cave crossing, the warp to 254 and the return. The route walks against the original obstacle in front of the dragon, then checks Milder with screen scripts running at stages 14 and 15. This is a direct state check. It does not play the entire boss fight. The test for the lava joint compares the 65 heights at the seam in every rendered level. The map test compares the full rock footprints against reachable floor in both rooms and the alcove. The broader structure audit also reports the vision-dependent camp and arena sets on 489 and 731, which need their own story routes.

## Darklands chasms, 20 December

The old depression was less than 1.2 m deep, with a visible soil bed and an ocean just below it. All 910 chasm tiles across 34 screens now share a fractured rim with a 32 m drop into shadow. The plateau on 93 keeps its small isolated top. The new crown reaches 1.404 m. Only 107 installed heights changed, all on that island. The deep walls belong to the drawn mesh. No gameplay collision, placement, warp or script changed.

The export measures distance inside the black artwork and the solid fill over the joined Darklands. Each displaced vertex needs all four adjacent cells on solid fill. The exported cuts affect 2,487,725 map pixels, with no overlap among the 6,517,423 pixels reached from the inbound warps. Keep the clearance under the blood on 94 and the thorns on 155, 156 and 192.

The cliff patches keep the 5 px grid at both viewing distances. The original shaft on 254 still cuts its triangles first. A separate material projects the installed cliff scans on the faces and reduces both colour and reflections towards the base. Nearby eroded ridges stay fixed to the island. The normal moving sea and mountains return when the camera leaves. Check screen 640 after the return through the shaft.

The development review compared 47 before and after views, including all 34 screens, with 19 additional frames of the island, both banks, the outer rim, the exit and the mainland. Six of the 34 screens are outside the exported routes. Use a review camera for these. The chasm verdict clears 27 and 125. The other 32 still need cliff, rock or void review.

```bash
envdir=Content/Dink/Data/Environment
python3 -I Scripts/export_landforms.py --chasm-island "$envdir"
python3 -I Scripts/export_chasms.py
python3 -I Scripts/export_chasms.py --check
python3 -I -m unittest discover -s Scripts/tests -p test_chasms.py
Scripts/build.sh
Scripts/import_chasm.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Materials/Environment/M_Env_Chasm.uasset
Scripts/test.sh 'Dink.Art.Landscape+Dink.Movement.Landforms+Dink.Import.Greybox.BackdropFan'
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/darklands.txt"
python3 -I Scripts/PhotorealQA/check_darklands.py
```

The development editor and game targets built without compiler warnings. All 158 Unreal tests passed, with the same nine tests reporting warnings as before. The cliff test measured 3,754 shared rim vertices with a maximum gap of 0.000143 cm. The 535-screen terrain test measured 93,640 shared samples across both viewing distances. The functional Python run passed 1,162 tests. A separate privacy scan covered the changed files for this pass.

The route checks both directions along the north and south banks, the outer rim, the locked encounter on 156 and the shaft between 254 and 85. It uses review damage on the dragon, Slayer and Bonca to test the return after the lock releases. Test combat balance separately.

## Stonebrook pen and outdoor dirt, 20 December

The three original dirt areas cover 48 tiles. Screen 407 uses an authored pig pen. Its 28 soil strips and three approaches now share a single worn edge. The material reads the positions, scales and angles from the installed pen layout. Rebuild it after changing those transforms. Keep the 8 × 2 m source mesh and its corner pivot. The material masks the outer margin and blends darker, damper hollows through the centre. It preserves the overlapping strips, their height under the grain and the existing gate collision.

At 694 and 713 the existing blended soil reads clearly under the three pigs and the goblin guards. Both screens kept their original terrain. The tilled flower-bed material and its source textures are unchanged. The separate review of unused interior 134 still fails. Pine branches fill the camera, and the grass and four cliff tiles are hard to see.

```bash
Scripts/import_pen_soil.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Materials/Environment/M_Env_Terrain_EarthPen.uasset
Scripts/build.sh
Scripts/test.sh 'Dink.Art.PigPenFeedScatterLODAndMaterial+Dink.Art.CreaturePresentation.OriginalPigActorsAndDeathPersistence+Dink.Art.Landscape+Dink.Gameplay.Stonebrook.PigFeeding+Dink.Gameplay.Controls.PigFeedingByInput+Dink.Movement.Landforms.SharedRims'
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/dirt.txt"
python3 -I Scripts/PhotorealQA/check_dirt.py
```

Both development targets compiled. The 22 targeted tests passed. The existing pig persistence test reported a warning. The 29-frame run checked all three locations, including elevated and low views. Dink walked to the sack on 1, equipped it and travelled by review command to the west approach on 407. He walked between the gate stones into the pen and threw the grain. The third scatter appeared with its base 0.6 cm above the flat floor. The highest soil strip tops out at 0.496 cm. The script loaded Milder and reported story stage 1.

## Room floors and exits, 20 December

The original black tiles around rooms used a masonry texture. Lights picked out the bricks beyond the wall, and exits exposed the greybox checkerboard. Walking west on screen 3 passed through a solid-looking plaster panel. The door on 289 shares a corridor with a separate route to 290.

The room table in `Content/Dink/Data/Environment/environment.json` now fits 31 plank floors and two stone floors to the walls. A second rectangle describes a wing or landing, with boards aligned across the booth join. The border turns around the ends of the boards. The shaders reduce grain, highlights and reflected light at the outside edge. Screens 133 and 197 are fully solid and stay black without lamps. The separate house on 1 keeps its authored floor. The single dark tile in 579 includes walking space, so the stone continues underfoot there.

The side strips use per-placement lengths in `span_cm` and world offsets in `families.json`. The church has fitted returns at the two curved corners. Thirty triggers have recessed openings. Plain oak, oak with a compass rose and leaves, and the church stone arch each have three authored detail levels. The dark backing takes no lamplight. The booth has a boarded reverse because the corridor wraps behind it. Keep the walking strip along y 176–214 clear of the East Wilds exit. The checkerboard walls are hidden only for the lifetime of the indoor set. These changes leave the existing collision and gameplay in place.

The two outdoor cases use forest floor on 145 and chasm rock on 256. The chasm covers all 55,000 pixels of the 22 original black tiles on 256. The stair steps on the cliff lip remain under `cliff_face`. The export changed seven outdoor palettes or masks. The world import updated 14 assets and no actors. Placement, warp, collision and coverage exports matched the previous files byte for byte. All 1,040 outdoor joins met the mask tolerances.

Rebuild the thresholds from the project directory. Check the generated Blender source for private paths before sharing it. Run the world export when the terrain class mapping changes. Use a fresh output directory for each capture because scene audits append to existing files. Check each log before starting the next route.

```sh
blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Thresholds/build_thresholds.py
DINK_KIT=Thresholds DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
Scripts/import_room_floors.sh
Scripts/import_greybox.sh --region all --export
python3 -I Scripts/PhotorealQA/ground_mask_seams.py ImportData --check
python3 -m unittest Scripts/tests/test_room_edges.py Scripts/tests/test_screen_ground_coverage.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/room_edges.txt"
python3 -I Scripts/PhotorealQA/check_room_edges.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/room_join.txt"
python3 -I Scripts/PhotorealQA/check_room_edges.py --join
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/water_banks.txt"
python3 -I Scripts/PhotorealQA/check_water_banks.py
```

The main room route checks 68 scene audits and 130 frames. Six doorway walks and the staircase lead to 499, 251, 188, 440, 469, 350 and 37. The second route walks both ways between 289 and 290 before taking the church exit. Both routes disable screen scripts to isolate geometry and warps. `Dink.Gameplay.EastWilds` checks the original quest route separately.

The first overhead views exposed square turns at 465 and 633, a dark strip offshore on 385 and 736, and water inside the wall on 385. The shoreline pass below revisits those cameras.

The editor and game targets built successfully. All 1,170 Python tests passed. The 159 Unreal checks passed with the same warnings on nine tests as the chasm run. After the last mesh import, five focused Unreal tests passed without warnings. The room checker also tests the rendered panels behind the booth and the curved return beside the church font. The coverage audit now requires the fitted floor, arch, black material and separate shore material wherever they apply. All 76 previous source-standard findings remain open.

## Shorelines and Joppa, 20 December

Run these commands from the Unreal project. The world export takes its shore drawing from the original tile artwork. The fitted bed uses that export and the installed height atlas. Preserve the atlas before a new landscape experiment. The scoped bed update leaves the earlier shafts and island intact.

```sh
python3 -I Scripts/assemble_structures.py --screens=385,386,387,388,417,420,449,450,451,452
Scripts/build.sh
Scripts/import_greybox.sh --region all --export --no-test
python3 -I Scripts/export_landforms.py --sheet-beds Content/Dink/Data/Environment
python3 -I Scripts/PhotorealQA/ground_mask_seams.py ImportData --check
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/water_banks.txt"
python3 -I Scripts/PhotorealQA/check_water_banks.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/joppa.txt"
python3 -I Scripts/PhotorealQA/check_joppa.py
python3 -I Scripts/check_player_blockers.py Saved/Joppa
```

The river mouth widens into 464. A sloping bank follows the marsh on 633. Both sides measure shallow water from the same final outlines, including where a filled channel meets a separate sheet. For the river, marsh and Koka shore, update the shared vertices on both screens together. The Joppa inlet ends on the beach outside the wall.

The offshore mesh uses the full sea material from 353. Its strips fill the space outside the map quads at water height. In the fixed overhead views the largest colour step fell from 95 to 3.4 on Joppa and from 40 to 2.4 at Koka. The 34 views include the six separate sheets, the Stonebrook pond, the neighbouring banks and open water. All 1,040 ground joins passed. The placements, collision, warps and ground classes matched the previous export byte for byte.

The 59 unscripted wall placements on ten screens have continuous stone walls, curved returns, buttresses and an aligned pair of arches. The arch in the WallKits source has a recessed mortar ring behind the stones at both detail levels. Build it with `WallKits/tools/wallkit_build.py` under Blender. The wall importer in `Scripts/import_photoreal_art.py` reads the FBX and both detail levels. The gate check looks for daylight inside the ring.

Keep screen scripts on for the walk on 417. The six walks cover the doorway from 418 to 226 and back, both directions through 451 and the service alley between 417 and 449. Both gate pillars and each curve have separate convex sections that stop only Dink. The stone doorstep on 418 rises about 16 cm and remains walkable. Check the 29 views, 22 scene audits and the walk masks for all twelve island screens. The access check tests the story objects separately.

The game and editor builds passed. All 1,176 Python tests passed. The 160 Unreal checks reported warnings on the same nine tests as the room pass. After fitting the wall sections all 38 focused Unreal checks passed, including the player blockers. The 76 previous source-standard findings are unchanged.

## Snow Castle and the lake, 20 December

The earlier winter review predates the level lake material. The December cameras still showed a repeating fracture pattern, a rectangular cut from ice to open water and streaky snow under the castle wall. The new 30 m ice field has branching fractures, frost and air bubbles. Snow uses the fine crust from ambientCG Snow008A with rounded drift crests and cooler hollows over 6 m. Both sets stay at 2,048 pixels. The smallest cracks soften in the distance and the snow relief comes from the material. The ice has sky reflections and surface roughness without physical refraction.

The frozen extension uses the all-ice ground material of 13 at floor level. The northern shore on 14–17 slopes into it. A low curtain wall joins the two corner towers behind the castle. Two smaller towers break up the span and granite shelves support the ends. The changes to the structure sets kept the same source IDs. The four terrain grids share their edge heights. All 34 added pieces are clear of the flood from 144 and 202, including overhangs on adjacent screens.

```sh
python3 -I SourceAssets/Art/PhotorealPass/Terrain/tools/build_sets.py --refresh Ice Snow
DINK_ENV_LAYER=Ice Scripts/import_environment_materials.sh
DINK_ENV_LAYER=Snow Scripts/import_environment_materials.sh
python3 -I Scripts/assemble_structures.py --screens=14,15,16,17
Scripts/build.sh
Scripts/import_greybox.sh --region all --export --no-test
python3 -I Scripts/export_landforms.py --lake-edge Content/Dink/Data/Environment
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/winter.txt"
python3 -I Scripts/PhotorealQA/check_winter.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/winter_banks.txt"
python3 -I Scripts/PhotorealQA/check_winter.py --banks
```

The first route takes 62 views on all 31 screens with snow or ice tiles. Eight are reachable in the map export. The other cameras are for inspection. Some screens have only procedural ground and no static meshes for the scene audit. Check the frames themselves as well. The strongest horizontal correlation at the old 12 m spacing dropped from 0.265 to 0.022 across the four lake cameras. The second route checks the north bank, the castle trip from 80 to 202 and back, and six neighbouring screens whose material instances also reference snow. No snow contributes to the final mask on 117. Its camera looks across the water from 149. The hard outline near the northern mainland ledge remains part of the cliff review.

The standalone and editor builds passed. The 38 focused Unreal checks passed with one existing warning. The Python suite passed 1,180 tests and the five winter tests passed after the final slope check was added. The 34 water views were checked again after extending the lake.

The static `structure_walk_check.py` compares the visible core against exported hardness. It flags eight sets, including the 388 seawall and seven vision-dependent camp and lattice sets on 489 and 731. It does not simulate the extra player blockers or script states. On 388 the running game reported zero allowed samples in the 36 dungeon wall modules. The twelve-screen island check found no inaccessible story targets. Keep the static findings visible when checking those routes.

## Open granite, Windemere walls and thorn hedges, 20 December

The granite review now covers 76 screens. Closed outcrops cover 59 of them. The other 17 use 1,598 fitted stones in 17 meshes. The assembly follows the 10 px height grid and the original exposed patches. On traversable ground the stone crowns rise less than 5 cm above the visual surface. Only the closed pockets on 58 and 348 have taller chips. The bed geometry has no collision. It disappears with `dink.Landforms 0`.

The terrain rose on 15 screens. The area beside the Windemere houses on 505 stayed level and the ground on 573 already rose around the willow. The paired edges at 276–277, 348–349 and 765–766 agree down to the millimetre. The grade limit applies to new inclines. The first set of broad plates looked like paving. Smaller broken edges and exposed gravel replaced it. Tapering the hidden undersides and giving the broadest lips more detail brought the total from 105,468 to 47,768 triangles at the nearest level. No bed exceeds 3,000.

In the relief data, the fifth value 1 selects granite. The tall clusters on 735 and 766 now have buried roots and camera hulls. The extra cluster on 719 is distinct from the 33 assembled stones there. On 765 the runtime rejects the point over open ground and keeps the red boulder. The scripted boulder on 277 still moves away from the pit. The walk reaches 131.

Rebuild from the Unreal project with the original connectivity data installed. Save the pre-pass terrain header and PNG before a first application. Use `--before DIR` on the bed checker for that comparison. Repeat the survey after any terrain change under a bed.

```sh
python3 -I Scripts/export_landforms.py --rock-beds Content/Dink/Data/Environment
python3 -I Scripts/rock_beds.py
blender -b -t 4 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/RockBeds/build_beds.py
python3 -I Scripts/assemble_structures.py --rock-beds
Scripts/build.sh
DINK_KIT=RockBeds DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
python3 -m unittest Scripts.tests.test_rock_beds
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/rock_ground_survey.txt"
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/rock_ground.txt"
python3 -I Scripts/PhotorealQA/check_rock_ground.py --survey Saved/RockGroundSurvey
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/rock_beds.txt"
python3 -I Scripts/PhotorealQA/check_rock_beds.py
```

The ground survey and close route returned 98 frames. The separate 65-view bed route includes walks over 122 and 124, the debug switch, six reverse cameras and the push on 277. All four camera contacts stayed between 2.56 and 3.84 m. The earlier body test also passed on the raised terrain. It covers the placement on 58 and its removal after talking.

On 505 the camera previously passed behind a timber brace at (396, 290) facing −77°. Solid plain, window and gable bays now have camera-only hulls. Keep the door modules open. Four contacts on the seven-view route stopped the camera between 2.57 and 3.50 m from the pivot. The entrance and story routes passed all 14 walks into rooms, the locked Terris door and the Windemere reply.

```sh
DINK_KIT_REFIT_WALLS=1 Scripts/import_town_exteriors.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/town_cameras.txt"
python3 -I Scripts/PhotorealQA/check_town_cameras.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/town_entries.txt"
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/town_story.txt"
python3 -I Scripts/PhotorealQA/check_town_entries.py Saved/TownEntries --story Saved/TownStory --log Saved/PhotorealPass/lighting/tools/capture.log
```

The thorn hedges now retain curved canes at distance. The old middle-detail selection never emitted a thorn. The new hooks follow the reduced stem and alternate sides. All levels use the same origin. Keep every cane in the sparse version to preserve the endpoints of the hazard. All 34 parts on 58, 122 and 124 matched the original positions, bounds, near triangles and material. The test walk into S058_P02 stopped near (382, 297) and took damage. The 142 bush placements include 138 with the thorn script. The separate branch mesh remains unchanged.

```sh
blender -b -t 4 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Vegetation/src/refit_thorns.py
DINK_PHOTOREAL_ONLY=thorns Scripts/import_photoreal_art.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/thorn_bushes.txt"
python3 -I Scripts/PhotorealQA/check_thorn_bushes.py --before Saved/RockBeds
```

## Pine clearing on 134, 20 December

The isolated map uses a room slot but depicts a forest. It has no incoming warp. The inspection route enters with the debug console. Keep its original classification, short camera orbit, collisions and tree actors. The `open_air_rooms` list selects daylight and suppresses the indoor lanterns, roof and wall visuals. Leaving the screen restores the wall visuals. No new playable entrance was added.

Two pine variants put the live branches above the camera. All 43 placements keep their anchors. In the test vision 33 show. The western cliff continues beyond the edge of the map. A forest bank and two rows of trees surround the playable meadow. The first version showed a checkerboard on the sloping ground. The scene audit still named the correct materials. The Unreal log exposed the missing shader for instanced meshes. Both the incremental import and the complete terrain rebuild now enable that shader. The terrain material catalogue supplies the two installed layers used on the bank.

```sh
blender -b -t 4 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Glade/build_glade.py
Scripts/build.sh
DINK_KIT=Glade DINK_KIT_FOLDER=Vegetation DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
python3 -I Scripts/assemble_structures.py --screens=134
python3 -m unittest Scripts.tests.test_glade_art Scripts.tests.test_photoreal_material_references
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/glade.txt"
python3 -I Scripts/PhotorealQA/check_glade.py
```

The 13 views include the walk west past the rock shelf and the return to the tree at x 144. The lane remained open, the tree stopped Dink, and the room lights returned on 226. The two further changes of scene went back to 134 and out to the street on 505. The Blender manifest records the full bounds over all three detail levels. The distant needle cards extend farther than the close sprays. The final import reported zero warnings.

## Mainland headlands, snow and cliff rock, 20 December

The 173 cliff screens divide into 69 small mainland ridges, 36 larger mainland slopes, 23 snowy banks and 45 Darklands surfaces. Fourteen mainland screens carry both types of ridge. The 1997 map allows walking over much of the large painted rock face. Keep the original hardboxes and the grade of the fitted terrain.

The LowCliffs and Scarps kits use the same Blender builder. It tests the complete projected footprint against the map. Taller formations require an enclosed pocket clear of the reachable area, actors and warp arrivals. For shallow plates the builder samples every triangle at edge midpoints and at its centre, shrinking any footprint that spans a hollow. The measured clearance limit at those samples is 71 mm. The 7,763 smaller ledge pieces and 8,974 pieces on the other slopes have three detail levels. Sandstone follows the mainland ridges, granite borders the snow and basalt breaks up the worn Darklands tracks. Each kit uses one component per screen.

Broad walkable stones split along the local bedding planes. The new breaks reuse the close and middle triangle budgets. In the Darklands, a displaced vertex excludes all four adjoining 5 px cells. Inspect both directions along the opening on 26. On screens 252, 275, 276 and 277, the sandstone and granite share a terrain mask channel. A second mesh section draws the northern or western patch in sandstone. The split crosses an empty band of the channel and preserves the granite in the adjoining patch.

On the offshore islands the shadow volumes use distance field resolution scale 0.16. The LowCliffs and Scarps sets use 0.125. In an eight-mesh sample present in both build logs the reported distance fields totalled 18.0 MB before and 2.1 MB after. The estimates exclude texture memory and mesh buffers. Verify all three LODs and material slots on reimport.

Headlands covers 54 sides on 40 screens. At 48 shared corners the two banks meet at the same height and follow the same direction. The five sides with reachable ground in the first 24 pixels keep their rock lip seaward. The bed at 117 and 298 drops into the surrounding water and retains its common row with 149 and column with 299. Broken shingle adds 200 smaller stones along the three island banks. The water still follows the hardboxes. A few stretches of the beach have a straight outline, especially on the sandbar. The inlet on 117 takes the colour of open sea. Only isolated water fills touching an unconnected mainland edge take this override. Check the shaded coves on 117, 298 and 299 and the river entering 426. The inland fence at the church keeps all 25 sections. The 14 sections generated beyond the north edge were removed. The background pines of 253 stand over solid forest north of the teleporter.

Rebuild the three kits from the final terrain atlas. Changes to the atlas can invalidate the stored fit signatures. The commands below refresh only their own rows. A change to the yard generator also needs a refresh of screens 187 and 188.

```sh
python3 -I Scripts/export_landforms.py --islet-beds Content/Dink/Data/Environment
python3 -I Scripts/low_cliffs.py
python3 -I Scripts/scarps.py
python3 -I Scripts/headlands.py
art_dir=SourceAssets/Art/PhotorealPass
blender -b -t 4 --python-exit-code 1 -P "$art_dir/LowCliffs/build_cliffs.py"
blender -b -t 4 --python-exit-code 1 -P "$art_dir/Scarps/build_scarps.py"
blender -b -t 4 --python-exit-code 1 -P "$art_dir/Headlands/build_headlands.py"
Scripts/build.sh
for kit in LowCliffs Scarps Headlands
do
  DINK_KIT="$kit" DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
done
python3 -I Scripts/assemble_structures.py --low-cliffs
python3 -I Scripts/assemble_structures.py --scarps
python3 -I Scripts/assemble_structures.py --headlands
python3 -m unittest Scripts.tests.test_low_cliffs Scripts.tests.test_headlands Scripts.tests.test_shallow_banks
```

The coast route includes the machine on 253 and the warp to 154. Screen 298 has no player anchor so its three water views use a fixed camera from 299. The optional mesh name in `dink.SceneAudit` includes the indicated mesh when its centre is outside the current screen. The regular screen audit keeps the original bounds filter. The cliff route takes 173 survey views and six close views. The focused `low_cliffs.txt` route covers just the 83 sandstone meshes and the six close views.

```sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/headlands.txt"
python3 -I Scripts/PhotorealQA/check_headlands.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/scarps.txt"
python3 -I Scripts/PhotorealQA/check_low_cliffs.py --all
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/escarpment.txt"
python3 -I Scripts/PhotorealQA/check_escarpment.py
```

## Separated map sheets and source families, 20 December

Three old placements beyond the snow on 153 belong to the adjacent Darklands screen 154. Their original anchors coincide on the map grid. In the remaster the two sheets are far apart. Both the ground point and the anchor must be off the first screen and inside the owner. The script, family, picture and size must match. The owner controls picture changes on its own sheet. The route checks the snow coast, the dragon statue, the two sections of thorn hedge and the glass shrine, then returns to the snow.

The family manifests beside the older exports identify the installed mesh and the original sprite class or sequence. They do not add new runtime replacements. Seth uses the pictures loaded by `s7-mil`. In room 1 the script `s1-sack` identifies the grain sack even though the original picture also serves as a basket. The five opening angles of the iron-bound chest use one private colour bake for the dark interior and the original normal and ORM maps. The 15 exported lid meshes match the hinge rotation at all three detail levels.

```sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/sheet_copies.txt"
python3 -I Scripts/PhotorealQA/check_sheet_copies.py
python3 -m unittest Scripts.tests.test_source_families Scripts.tests.test_chest_family_rows
```

## Stonebrook fire and field stones, 20 December

The four fires on 439 now rise from the break in the thatch and the two adjacent slopes. Their original actors still own the light, smoke, timing and vision. Check all four sides, especially the east hip. The view through the opening should show the glowing laths.

The stain inside the house is projected from a box centred on the room at map pixel (300,250). The floor marks follow the five original damaged boards. The walls darken above the fires, with the strongest deposit at the upper beams. The shader uses the shared soot and charred bark sets. Each vision has a separate projection attached to a gated actor. The intact room has neither. Check the west wall during the last reset, the sky through both windows, and the camera as it crosses a wall.

```sh
Scripts/build.sh
Scripts/import_house_soot.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/cottage_fire.txt"
python3 -I Scripts/PhotorealQA/check_cottage_fire.py
```

The cottage route selects the original visions directly for reproducible comparisons. This checks the visuals independently of the story scripts that normally trigger the fire.

The large field boulder is also a family variant. To refresh its surface from the source rock scan, use the installed Blender file as the UV reference. The surface pass keeps all three mesh levels and the existing convex hull. The enlarged stone on 277 makes a useful check of the moss cover and the roughness of exposed rock.

```sh
stone_dir=SourceAssets/Art/PhotorealPass/Structures
blender -b -t 4 --python-exit-code 1 -P "$stone_dir/tools/boulder_bake.py" -- surface-A
DINK_KIT=Structures/Stonebrook DINK_KIT_FOLDER=Structures DINK_KIT_TEXTURE_SET=MI_Boulder_Field_A_PR Scripts/import_town_exteriors.sh
python3 -m unittest Scripts.tests.test_field_boulder
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/field_stone.txt"
python3 -I Scripts/PhotorealQA/check_field_stone.py
```

## Shrub roots and ground checks, 20 December

The old scene audit used the flat collision plane for every object. Compare the bottom of each visible instance with the drawn surface at its centre as well. Raise or lower the individual shrubs relative to the terrain under their own anchor. Keep their x and y positions, blockers, damage origins and gameplay collision unchanged. Check the return to the original height with landforms disabled and the return to the fitted slope after enabling them.

The route checks 41 pieces across 154, 182, 192, 243 and 254. It also checks the previous hedge route, with 34 pieces across 58, 122 and 124. On 58 the hedge stopped Dink at (382,297.122) and took his health from 999 to 924.

```sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/shrub_roots.txt"
python3 -I Scripts/PhotorealQA/check_shrub_roots.py
out=Saved/SlopeReview
screens=144,154,180,182,186,192,209,218,243,248,254,277,307,366,465,466,489,507,555,601,625,634,659,665,671,697,727,731,734,760
python3 -I Scripts/PhotorealQA/visual_sweep.py "$out" --screens="$screens" --static --wait=2.3 --instances=2048
DINK_RESX=1088 DINK_RESY=612 Scripts/PhotorealQA/run_capture.sh "$PWD/$out/sweep.txt"
python3 -I Scripts/PhotorealQA/visual_sweep_report.py "$out" --log=Saved/PhotorealPass/lighting/tools/capture.log --sheets="$out/sheets"
```

Use the higher instance limit for dense groups of grass. The default remains 300 per component. The sweep disables wind and screen scripts for repeatable views. Use the hedge route to check damage.

## Stonebrook yard, 20 December

The two barrels and feed sack on 439 keep the old authored mesh as the original query surface. The card still answers attack sweeps. The attached models inherit its placement and are fitted to its local bounds. They have no collision or overlap events. The shipped family fit and the indoor props are unchanged. Start with `dink.EnvMeshSwaps 0` to compare against the earlier kit.

When a barrel breaks, its script saves sequence 173, frame 6. On return, the spent barrel uses a pile of staves, broken heads and sprung hoops. The Cooperage kit reduces the 25 pieces of the existing V4 study separately to preserve the gaps around the iron. It uses the shared oak long grain, end grain and wrought iron. Its three levels have 5,770, 2,838 and 1,330 triangles. Keep the source study and its archived export unchanged.

```sh
blender -b --factory-startup -t 4 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Cooperage/build_staves.py
DINK_KIT=Cooperage DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/stonebrook_yard.txt"
python3 -I Scripts/PhotorealQA/check_stonebrook_yard.py
```

The 13 views follow both impacts. The route walks towards each barrel until blocked, uses the fist attack and leaves for the pig pen before returning. The debris trace ignores the barrel that broke so chips land at ground level. Once they land, they lie flat. Check the first broken barrel while the second is still standing. Each walk ends about 70 cm from the target centre.

## Stonebrook farm on 440

The two axes and the hatchet have oiled handles, a ground bevel and oxide on the cheeks.
The chopping round has deep strokes across the grain. The firewood uses each billet’s radius
to vary ring spacing, bark and drying checks. The wheelbarrow and trough use board-local grain.
Soil darkens the feet, water marks follow the level in the trough and the water surface has
small ripples. The [farm kit](../../../SourceAssets/Art/Stonebrook440/README.md) gives the
Blender commands for these and the three tied bales.

The felling axe, tongs and hatchet were below the grass. Their source placements are
S440_P23 to S440_P25. These three modules opt into grass clearance, with 20 cm of room
for overhanging blades before the regular soft edge. The other house instances keep
their grass. The three flags were the only changes to the published set on 440.
A general rebuild of that screen also changed five fence runs. Preserve the current
fences when refreshing only the yard props.

```sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/stonebrook_farm.txt"
python3 -I Scripts/PhotorealQA/check_stonebrook_farm.py
python3 -m unittest Scripts.tests.test_stonebrook_farm
```

The 25 views include the player approach, the three tools in the grass and a return
from 439. Compare the nine mesh groups and their bounds with the original capture
using `--before`. The daylight colour test failed on all three obscured tools.
The first pass still left grass over the tongs and failed on that view. The final
views passed, including the return. All five fence sets and the cottage on 440 had
zero walkable core. The eight static findings on other screens are described above.

## Packaged Linux art checks, 20 December

The Linux Development cook processed 15,278 packages. The stage listed 15,016 packages,
including all 3,374 assets looked up by string path. The first packaged scene audit crashed
when it sampled tangent data after upload. The rebuilt command keeps triangle counts,
bounds, support and materials in the packaged game. It reports -1 for both normal-based
measures. Use editor captures for hard-edge or faceting comparisons. Rebuilding the
executable and staging the same cook with `-skipcook` was sufficient for this code change.

Run the following from the project with a new output directory. The per-route scene
audits append records, so each run needs an empty folder. Use a new location for
the packaged game to leave other staged builds intact.

```bash
set -eu
out=$(mktemp -d "$PWD/Saved/ArtPackage.XXXXXXXX")
qa=Scripts/PhotorealQA
Scripts/build.sh
Scripts/package.sh "$out/stage"
review_packaged_art() {
    local route=$1 folder=$2
    shift 2
    local shots="$out/$route"
    mkdir "$shots"
    sed "s|<PROJECT>/Saved/$folder/|$shots/|g" "$qa/$route.txt" >"$shots/play.txt"
    "$qa/run_packaged_capture.sh" "$out/stage" "$shots/play.txt" "$@" >"$shots/result"
    cp "$out/stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log" "$shots/run.log"
    grep -qx 'exit 0' "$shots/result"
    python3 -I "$qa/check_$route.py" "$shots" --log "$shots/run.log"
}
review_packaged_art stonebrook_farm StonebrookFarm
review_packaged_art stonebrook_yard StonebrookYard
review_packaged_art cottage_fire CottageFire
review_packaged_art escarpment Cliffs
```

The offscreen display on this machine defaults to 1280 × 720. Check the actual PNG
dimensions. Pass `-ForceRes` as the third argument to the function for the launcher's
2560 × 1440 setting. The yard test retains the original movement stop, both fist
hits and the two changes of saved picture. The cottage test covers three exterior
states, four roof fires, six interior scorch marks and the return to the intact house.

The farm passed at both resolutions, including the return trip. Across the 25 views
at 1280 × 720, the largest per-frame mean absolute RGB difference between editor
and packaged output was 0.40 of 255 after box filtering to 96 × 54. The seven
timber and tool materials and nine model groups retained the editor bounds.
The barrel route passed 13 views and the cottage passed 21. Packaging issued no
warnings. At runtime Vulkan reported two unused bindless options. The cottage and cliff
runs also reported an unreleased image at shutdown, as in the
[earlier Vulkan checks](../VulkanShaderPrintCook8/README.md).

On screens 445, 510 and 596 the old centre points were inside the loop of blocked
pixels around the granite. On 121 the player stood on solid fill. The revised
escarpment route uses the southern approaches and the northeastern strip on 121.
Calibration offsets keep the overhead cameras on the same ground. The checker
requires clearance around each player position and an open path to a screen edge.
All 50 cliff views passed, including both movement stops, the east crossing,
two shafts, pit visibility and the boulder passage into 131. Across all four routes
and the higher resolution farm run, 42 scene audits recorded 7,556 primitive
observations with no fallback materials or bad texture flags. These counts include
repeated observations of the same objects.

## Coverage and remaining work

| Coverage row | Previously bound | Now bound | Open |
|---|---:|---:|---:|
| Placements | 5,401 | 5,743 | 0 |
| Warp hosts | 32 | 65 | 0 |
| Screen grounds | 341 | 644 | 0 |
| Start | 1 | 1 | 0 |
| Total | 5,775 | 6,453 | 0 |

There are also 154 intentional cuts. Warp rows can refer to the same origin as a placement. The coverage tool calls a bound row final. That label describes wiring and does not grant visual approval.

The 85-screen survey targeted screens with open placement rows before the island and exit work. It found no missing texture or default material flags. The pebble overlap on 132 came from the empty space between instances in a batch. Checking each instance separately cleared it. The 30 screens with potential floating objects were recaptured after seating the shrubs. There were no floating or coplanar flags across 373,823 samples. The 29 deep intersections on 11 screens were foundations, hole rims and stone formations embedded in the slope. On 26 screens it also flagged hard edges, including dressed stonework and doors.

The outdoor cliff review covered 149 reachable screens and 24 unreached in the export. The camera route checked 179 views and 187 fitted meshes. The coast route checked 77 views and 40 banks. The 50-view escarpment walk checked both stops, the east crossing, two shafts and the passage through the pit to 131.

Screen 184 also had a transition covering 4.61 tiles of dirt. Its four channels previously sent that path to the forest floor. The north side of the mask now uses EarthPath where the southern side uses RockyGrass. Both are clear of the join at y=160. The two draws share their normals and use the same vertices as before. All four main tile layers remain. Compared with the original export only the mask and woodland cover on 184 changed. The water alpha stayed identical. The full refresh checked the fitted rocks again on 183 and 184. Check the strip of dirt passing the chest and the rocky grass south of it. All 1,040 borders passed the mask check with a maximum difference of 3/255.

After the woodland path change the focused run passed 37 Unreal tests without warnings.
After the farm update both Linux Development targets built. All 1,213 Python tests and
173 Unreal tests in the world, art, blockers, landforms, hardness, push, props and
selected import and gameplay runs passed. Eight tests warned about actors destroyed
in temporary worlds and the fitted lifecycle test looked for a missing test asset.
The source audit and full 6,607-row art coverage export matched their earlier results.

Keep checking walks and story states as surrounding terrain changes. The source standard flags 52 assets, with 49 material findings, eight family findings and one texture over its cap. An asset can have more than one finding. This includes source studies and older kits. The packaged checks cover selected routes. The remaining regions still need packaged review.

## Joppa gate and seawall footings, 20 December

The sign on 451 names Joppa the Island of Dragons in `s5-sign1.c`. The two
gate arches carry facing pairs of red standards. The dragons, border and
field share a continuous folded surface at each of three detail levels.
The madder dye uses the installed Linen maps. The pole, collars and pins
use the ShopSigns oak and iron finish. Other red banners keep their existing art.

Three four-metre sections form the granite rain channels along the town
side of the seawall. The high edge beds into the wall. The low lip adjoins
the cobbles. The 31 gratings sit between the buttresses and the open gate
keeps its original width. Both kits attach to the wall sets as decoration
without adding player or camera hulls.

Rebuild with the shared Props, Outcrops and ShopSigns materials installed.

```sh
art=SourceAssets/Art/PhotorealPass
blender -b -t 4 --factory-startup --python-exit-code 1 -P "$art/Standards/build_standards.py"
blender -b -t 4 --factory-startup --python-exit-code 1 -P "$art/Drainage/build_drainage.py"
DINK_KIT=Standards DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
DINK_KIT=Drainage DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
python3 -I Scripts/assemble_structures.py --screens=385,386,387,388,417,420,449,450,451,452
python3 -I -m unittest discover -s Scripts/tests -p test_joppa_standards.py
```

Use fresh capture directories for each run. Run the editor route above first.
For a staged Linux Development build set `stage` to the folder containing
`Linux/DinkRemaster.sh` and use the same revision of the game and assets.

```sh
qa=Scripts/PhotorealQA
out=$(mktemp -d "$PWD/Saved/JoppaCooked.XXXXXX")
sed "s|<PROJECT>/Saved/Joppa|$out|g" "$qa/joppa.txt" > "$out/play.txt"
bash "$qa/run_packaged_capture.sh" "$stage" "$out/play.txt" -ForceRes
cp "$stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log" "$out/run.log"
python3 -I "$qa/check_joppa.py" "$out" --log "$out/run.log" --editor-reference Saved/Joppa
python3 -I Scripts/check_player_blockers.py "$out"
```

In a cooked build the wall meshes may have released the CPU copy of
their triangles. The walk audit then measures a bounding box. Such a box
covers the empty space beneath an arch or inside a curved wall. The
paired check requires the same wall inventory, centres, dimensions,
ground heights, sample spacing and all twelve walk masks. It uses
triangle measurements from the editor for those eight concave pieces
and keeps the 20 cm limit for every piece. A second set of bounding
boxes cannot serve as the reference.

The editor and packaged game each passed 33 views, 22 scene audits, 430
wall measurements, both gate directions, the two alley crossings and
the shop round trip. The 1,608 primitive observations in each run had
no default materials or missing texture flags. All 12 walk masks also
matched the editor capture before the edit. Both reachability checks
found zero blocked destinations. The game captured at 2560 × 1440 with
`-ForceRes`. The two alley exit views have a small difference in Dink's
stopping position after a screen transition.

The fresh Linux Development build staged all 3,379 string-path assets.
All 1,217 Python tests passed. The source audit checked 1,168 assets
and reported the same 52 assets as before. Of the 6,607 coverage rows,
only the evidence descriptions for the 59 wall placements changed.
All 173 targeted Unreal tests passed. Nine tests emitted the same
temporary-world and missing test asset warnings as in the farm run.

## Long hair and dress seams, 20 December

The blue, brown and red dresses share the Maiden mesh. The old locks
followed the head down to the waist. On a turn the shoulder would emerge
through the middle of the hair. The belt also cut through the gathered
skirt, exposing a pale patch of the shared outfit atlas. The bottom edge
of the bodice was uneven by up to 56 mm.

The body stage in `Characters/Tools/run_maiden.sh` now runs
`maiden_fit.py` once on the fresh assembly. It shortens the undercap,
blends the lower hair into the neck and upper spine, fits both pieces
of cloth against the inside of the leather, and moves the upper pleats
off the unpainted patch. It leaves the Mother's textures, the twins'
colour maps, the root and all 89 bones in place. Use the following
checks from the project root. The narrow import requires the base and
all three costumes to be installed. It keeps their physics assets and
material instances and rebuilds the speech shapes.

```sh
ch=SourceAssets/Art/PhotorealPass/Characters
qa=Scripts/PhotorealQA
DINK_CPU=1 PR_CPU=1 bash "$ch/Tools/run_maiden.sh" body,export
blender -b -t 4 "$ch/NPC/Maiden/SK_Maiden_Photoreal.blend" --python-exit-code 1 -P "$qa/check_maiden_poses.py"
DINK_PHOTOREAL_ONLY=maiden_fit Scripts/import_photoreal_art.sh
python3 -I -m unittest discover -s Scripts/tests -p test_villager_fit.py
```

The Blender check tests the outfit against the hair and the complete
belt including the buckle. It uses 13 body-space poses per level and
casts rays at 1° intervals every 2 mm up the resting waist. Inspect
the rear stitching and the outer locks on both sides in Unreal too.
The capture selects the placed actors by origin. Vision 1 on 410 is
required to see the brown dress. Each actor gets six fixed views and
four real-time idle frames. Use a fresh folder for each pass.

```sh
qa=Scripts/PhotorealQA
out=$(mktemp -d "$PWD/Saved/VillagersEditor.XXXXXX")
sed "s|<PROJECT>/Saved/Villagers|$out|g" "$qa/villagers.txt" > "$out/play.txt"
"$qa/run_capture.sh" "$out/play.txt"
python3 -I "$qa/check_villagers.py" "$out" --log Saved/PhotorealPass/lighting/tools/capture.log

# Set stage to a fresh Linux Development package.
out=$(mktemp -d "$PWD/Saved/VillagersCooked.XXXXXX")
sed "s|<PROJECT>/Saved/Villagers|$out|g" "$qa/villagers.txt" > "$out/play.txt"
bash "$qa/run_packaged_capture.sh" "$stage" "$out/play.txt" -ForceRes
python3 -I "$qa/check_villagers.py" "$out" --log "$stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log"
```

The first two percent of the skirt island sampled the outline of the
old belt in the shared occlusion map. Disabling contact shadows and
directional shadows separately left the rectangular marks visible.
The fitted version starts the top of the pleats at V 0.0254 and tapers
the offset to zero at V 0.13. The Blender check guards that boundary.
The rendered check looks for pale spots across the back seam and for
blocks of dark pixels below the outdoor belts.

There is still an export finding for overlapping UVs. The whole-mesh
test counts 3,529 triangles before and after fitting. The per-slot
report records 608 overlapping texels on the outfit at 1,024 square
in both versions. The eyes and hair use shared texture space. The
Interchange importer also reports its LOD naming warning and a
time-zero bind pose fallback. The separate native check compares the
skeleton hierarchy and rest transforms before assigning the common rig.

The revised assembly passed all 52 pose and level combinations with
zero detected crossings between hair and outfit or belt and outfit.
All 59,040 radial samples hit cloth or leather. The original Linux
Development package showed 50, 313 and 225 pale pixels in the seam
test for blue, brown and red. All three counts fell to zero in both
the editor and the fresh package. The six fixed and four moving views
for each colour passed at 1,280 × 720 and 2,560 × 1,440 respectively.
All three scene audits retained the same mesh inventory across the
two packages. None of the 258 primitive observations had a default
material or missing texture flag. The audit of 1,168 source assets
retains the previous 52 flagged assets. Coverage is unchanged.

## Merchant mantles and farmer neck cloth, 20 December

The old merchant roll crossed the throat. The throat also showed
through a triangular opening in the fur below the roll. The new
shape dips under the chin and rises around the nape. The outer edge
of the mantle folds into the shirt. Its lining takes the bone weights
of the underlying sleeve at each point of contact.

The farmer's scarf used inward-facing triangles. Its two ends sank
into the front of the coat. The roll now has outward faces and a
sloped cross section over the shoulders. The tails meet the knot
at different depths. The folded leather around each armhole follows
the sleeve. These are skinned garments with no cloth simulation.

Use the assembled source files for checks. To rebuild from the current
work meshes first run `bash "$ch/Tools/run_townsfolk.sh" "$n" body,export`
for each name. The fit runs once after assembly and any cap stage.
Use the narrow reimport on an installed set of costumes. It retains
the existing material instances, physics assets and the mannequin rig.

```bash
ch=SourceAssets/Art/PhotorealPass/Characters
qa=Scripts/PhotorealQA
for n in Merchant Peasant; do
  blender -b -t 3 "$ch/NPC/$n/SK_${n}_Photoreal.blend" --python-exit-code 1 -P "$qa/check_tailor_poses.py"
done
DINK_PHOTOREAL_ONLY=merchant_fit,peasant_fit Scripts/import_photoreal_art.sh
report=Saved/PhotorealPass/import_photoreal.json
out=$(mktemp -d "$PWD/Saved/TailorsEditor.XXXXXX")
sed "s|<PROJECT>/Saved/Tailors|$out|g" "$qa/tailors.txt" > "$out/play.txt"
"$qa/run_capture.sh" "$out/play.txt"
python3 -I "$qa/check_tailors.py" "$out" --import-report "$report" --log Saved/PhotorealPass/lighting/tools/capture.log

# Set stage to a fresh Linux Development package.
out=$(mktemp -d "$PWD/Saved/TailorsCooked.XXXXXX")
sed "s|<PROJECT>/Saved/Tailors|$out|g" "$qa/tailors.txt" > "$out/play.txt"
bash "$qa/run_packaged_capture.sh" "$stage" "$out/play.txt" -ForceRes
python3 -I "$qa/check_tailors.py" "$out" --log "$stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log"
```

All 13 poses passed at each of four levels on both bodies. The Blender
test checks that both rolls are closed and face outward, both tails
touch the knot and the mantle touches its collar. It checks separation
from face and neck, clearance between tails and coat, and intersections
within the rolls, mantle and folded armholes. It excludes the vest's
overlapping centre panels from the self-intersection test. All five
meshes retain the 89-bone mannequin with no unweighted vertices and at
most four influences per vertex. The detailed merchant has 32,186
triangles and the farmer has 33,943.

The placed route covers the two farmers on 3 and 38, the blue merchants
on 290 and 374, and the green merchants on 164 and 227. A fixed camera
samples the highlight on the rolled scarf, both scarf ends and the
patch of fur below the merchant's throat. This check rejected the six
original close-ups. With the refit, all 36 fixed views and 12 idle
frames passed in the editor at 1,280 × 720 and the Linux Development
package at 2,560 × 1,440. Both packages had the same meshes for all
385 scene observations, with no default material or missing texture
flags. The four-level speech build also ran on each imported mesh.

Both export reports still have the whole-mesh UV overlap finding.
The merchant's outfit had zero overlapping texels at 1,024 square.
The farmer's folded armhole reuses an edge strip and brings the outfit
from 3,957 to 4,532 overlapping texels at that resolution. A thin pale
edge remains visible in the close side view on 38. The shared hair and
eye texture layouts are unchanged. Interchange still reports the LOD
naming pattern and time-zero bind pose fallback before the native
skeleton check. The art audit and coverage exports match the previous
reports, including 52 assets with standards findings.

### Story actors in the tavern

Screen 34 supplies the two merchants absent from the placement list.
Keep screen scripts enabled. The tavern makes the purple barkeep
and red patron with `create_sprite` and assigns their pictures later.
Their class components are outside the nearest-humanoid camera list.
Use the ground offsets measured from the stationary player at (112, 297).
The reverse views are backlit. The checker measures the coat colours
and the skin opening on the lit front views.

```bash
qa=Scripts/PhotorealQA
out=$(mktemp -d "$PWD/Saved/Tavern.XXXXXX")
sed "s|<PROJECT>/Saved/Tailors|$out|g" "$qa/tailors_tavern.txt" > "$out/play.txt"
bash "$qa/run_packaged_capture.sh" "$stage" "$out/play.txt" -ForceRes
python3 -I "$qa/check_tailors.py" "$out" --tavern --log "$stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log"
```

The first packaged tavern audit showed four default-material cylinders.
The barkeep, patron, server and farmer each had a visible Marker
component alongside the character mesh. When a script first assigned a
picture, the director could restore the cylinder of a previously blank
sprite even after the class presenter had hidden it. Keep the marker
hidden when a class body or feed mesh owns the picture. The actor,
collision, touch, hardness and story logic stay in place. Run
`Scripts/test.sh Dink.Art.Family.ScriptSpriteShowsFamilyMesh` after
touching that branch. The headless fixture attaches a class component
directly because automatic class art is disabled in headless PIE.

The corrected tavern passed six views per merchant in the editor
and the Linux Development build. All 63 other mesh observations
remained, with zero markers, default materials or missing textures
reported. The new front-view measurement rejected both previous
collars. The marker check rejected all four original cylinders.

## Milder and Soldier armour (20 December)

The diagonal strap used to vanish into the chest, reappear over the cowl
and stop short at the back. The old shoulder shells showed bare skin
between the plates. In the last reduction the pauldrons disappeared,
the collar had eight triangles and the jerkin had 34.

The fitted mesh tucks the strap under the stitched cloth at both ends.
The high collar returns into the neckline, the leather closes the
armholes, and two overlapping plates below each dome follow the arm.
The wrist straps, belt, fingers and mail skirt retain whole components
across the lower reductions. At the last level keep the opaque scalp,
eyebrows and every third outer lock. The body and hand skin now have
1,393 triangles at that level, up from 115 including the old
duplicate patches. The four complete meshes have 34,905,
19,642, 11,484 and 8,446 triangles. The detailed mesh remains above
the 20,000 soft target and below the 35,000 limit. The old levels
used 34,987, 19,242, 10,926 and 5,699 triangles. The extra 2,747
triangles on the last level preserve the armour, hands and face.

Use the checked-in fitted source for verification. For a fresh assembly
run `bash "$ch/Tools/run_char.sh" Milder 8 10` from the project root.
Stage 8 runs `milder_fit.py` after the Burly build. The fit expects
the original packed charts. This pass left the texture sets alone.
The geometry reimport retains installed material instances, including
the darker hair and slate cowl on Soldier, and rebuilds the speech
shapes against the shared mannequin rig.

```bash
ch=SourceAssets/Art/PhotorealPass/Characters
qa=Scripts/PhotorealQA
blender -b -t 3 "$ch/Milder/SK_Milder_Photoreal.blend" --python-exit-code 1 -P "$qa/check_harness_poses.py"
DINK_PHOTOREAL_ONLY=milder_fit Scripts/import_photoreal_art.sh
report=Saved/PhotorealPass/import_photoreal.json
for actor in soldier milder; do
  route=armour
  if [ "$actor" = milder ]; then route=milder; fi
  out=$(mktemp -d "$PWD/Saved/Armour.XXXXXX")
  sed "s|<PROJECT>/Saved/Armour|$out|g" "$qa/$route.txt" > "$out/play.txt"
  "$qa/run_capture.sh" "$out/play.txt"
  python3 -I "$qa/check_armour.py" "$out" "$actor" --report "$report" --log Saved/PhotorealPass/lighting/tools/capture.log
done
```

For a Linux Development stage in `$stage`, repeat the loop in fresh
directories with `bash "$qa/run_packaged_capture.sh" "$stage" "$out/play.txt" -ForceRes`
and the log at `$stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log`.
Keep the report from the paired geometry import. Run the checker before
the next capture replaces the log.

The Blender check tests 13 head and spine poses plus four opposing
arm swings per level. It checks self-intersection, separation between
successive plates, and 546 radial samples per pose across the exposed
steel. The smallest sampled margins over the skin were 8.2, 9.5, 10.4
and 12.7 mm. The turned edges and the undersides of the garments seat
inside the body. These figures apply to the sampled arcs only.

The old arm and hand seams had duplicate skin patches. Removing the
redundant faces cleared the five winding conflicts on each level.
The whole-mesh UV validator still reports overlap. At 1,024 square
the separate outfit and skin charts have zero overlapping texels.
Gear reuses 0.25 percent of its sampled area. Eyes and hair still
share texture space within their respective materials.

The placed soldier is S410_P07. The live Milder route throws feed
on 407 and follows the scripted actor. His starting position can be
outside the player’s audited screen. Check the camera anchor at each
shot. Returning to normal speed early let Milder walk out of the frame
before the shutter. Require blue cloth in each movement and detail view
as well as a difference between frames.

The corrected routes passed 18 views per character in the editor and
18 each at 2560 × 1440 in the Linux Development package. The packaged
walk covers the arm swing and the shoulder from both sides. The package
built without warnings. Each packaged run logged two Vulkan startup
warnings about unused uniform buffers and defragmentation, with no
errors or ensures. The coverage table has the same 6,607 entries. The
standards check flags the same 52 assets. Its only report change is
the 82-triangle reduction in Milder’s detailed mesh.

At close range the shoulder can still show angular highlights under
direct sun. Inspect the waist and knee plates separately on deep bends.
The coarser face also loses definition in the forced close-up.

## Seth at the entrance on screen 86 (20 December)

The last reduction used 10,484 of its 11,403 triangles for hair.
Seth had 14 triangles for both eyes. The blue shirt came through the
coat, the belt broke up and the eyes turned into red slits. Keep the
scalp, brows and lashes intact. Drop the inner locks at level 2 and
keep every other outer lock at level 3. Only Seth opts into this
sampling. At level 3 the hair now has 6,432 triangles, the eyes 59
and the skin 1,075. The four levels use 66,924, 33,437, 19,845 and
11,285 triangles. The detailed mesh is above the 40,000 soft target
and below the 70,000 limit. Whole-mesh UV overlap is still flagged.

The Blender test samples the centres of 49,536 triangles at full
detail, finds the nearest point on the same material at each lower
level and checks the hair layers separately. Distances are millimetres
in the source mesh before the 1.45 placement scale.

| Level 3 material | Previous 95th percentile | Revised 95th percentile | Revised maximum |
| --- | ---: | ---: | ---: |
| Skin | 15.11 | 2.79 | 9.22 |
| Eyes | 21.38 | 3.69 | 6.85 |
| Outfit | 9.14 | 2.04 | 4.71 |
| Gear | 11.46 | 2.26 | 7.98 |

The straps now clear the shoulders and the left wrist rests outside
the opposite sleeve. The pose check skins the detailed mesh at each
of the 241 samples of the eight-second loop. It tests both gloves and
the exposed portion of each strap against the shirt and coat. Below
1.36 m in the rest mesh the straps tuck away under the arms. The
check excludes that portion. Only the `Seth_Pose` clip changed.

The first shoulder adjustment cleared the cloth but left the top of
one strap 28.61 mm away in the opening pose. The new bend follows
both edges of the leather over the collar. Transfer the displacement
from the nearest triangle on the original strap to each lower level.
The furthest sampled vertex over the shoulder was 14.98 mm away,
including the rolled edge of the leather. The check caps this at 16 mm.

At 1,024 square the skin has no overlapping texels. The outfit reuses
0.23 percent of sampled texels and the gear 0.85 percent. Both eyes
use the same chart and the hair cards reuse the groom atlas. The
exporter still flags the combined UV layout. The bracers leave a
narrow strip of wrist visible. The lower levels still have an angular
neckline when forced into a close camera.

Run the checks on the saved source from the project root.

```bash
ch=SourceAssets/Art/PhotorealPass/Characters
sd=$ch/NPC/Seth
sb=$sd/SK_Seth_Photoreal.blend
qa=Scripts/PhotorealQA
ap=SourceAssets/Art/Characters/Animations/AnimationPassV1
for check in lods pose; do
  blender -b -t 3 "$sb" --python-exit-code 1 -P "$qa/check_seth_${check}.py"
done
```

For geometry changes, assemble from the configuration first. The
head and strap adjustments run once on a fresh assembly. Preserve the
import report for the captures.

```bash
blender -b -t 3 --python-exit-code 1 -P "$ch/Tools/dink_06_assemble.py" -- "$PWD/$sd/cfg/assemble.json"
blender -b -t 3 "$sb" --python-exit-code 1 -P "$ch/Tools/seth_build.py"
blender -b -t 3 "$sb" --python-exit-code 1 -P "$ch/Tools/export_char.py" -- "$sd/Export" "$sd/export_report.json" character_hero
python3 -I "$ch/Tools/seth_manifest.py"
DINK_PHOTOREAL_ONLY=seth_fit Scripts/import_photoreal_art.sh
report=Saved/PhotorealPass/import_photoreal.json
```

For edits to the pose, regenerate the one clip. Scrub the FBX and
refresh its recorded hash together before importing.

```bash
blender -b -t 3 --python-exit-code 1 -P "$ap/Tools/build.py" -- --only Seth_Pose --export
python3 -I Scripts/scrub_private_paths.py --fix "$ap/Export/A_Seth_Pose.fbx" "$ap/animation_manifest.json"
DINK_ANIM_ONLY=Seth_Pose Scripts/import_animation_pass.sh
```

The route starts at 261, 244 with story 14 and talks to S086_P01.
After eleven skips choose 1 and advance six more lines. Seth spawns
on the creature component of a script sprite. The NPC anchor follows
the wrong actor here. Use the offset 263, −635 from the player.

```bash
out=$(mktemp -d "$PWD/Saved/Seth.XXXXXX")
sed "s|<PROJECT>/Saved/Seth|$out|g" "$qa/seth.txt" > "$out/play.txt"
"$qa/run_capture.sh" "$out/play.txt"
python3 -I "$qa/check_seth.py" "$out" --log Saved/PhotorealPass/lighting/tools/capture.log --report "$report"
```

Repeat in a fresh directory with the packaged capture command and
log described under Milder and Soldier. Keep the four detail cameras
identical so the coat coverage test can compare the red area.

The screen 86 editor route passed ten views. Level 3 kept 3,374
red pixels against 3,486 at level 0 in the fixed measurement window.
The original package failed this check at 3,344 against 3,782.
The script’s import report was clean. Unreal Interchange logged two
warnings per FBX about the level suffix and a fallback to the time-zero
bind pose. The importer assigns each level explicitly and checks the
skeleton. Verify all five material slots and the in-game pose after
each mesh import.

The revised Linux Development package passed ten views at 2560 × 1440.
Red coverage was 3,492, 3,483, 3,458 and 3,409 pixels. Packaging had
zero warnings and included all 3,379 string-path assets. Coverage
remained at 6,607 rows. The same 52 assets failed the standards check.

Vulkan reported an unreleased ImageRT at shutdown on the original,
intermediate and final packaged captures. Keep this separate from
the two startup notices about unused buffer and defragmentation options.
The runtime warning remains open.

## Dink's leather pack and waist (20 December)

The original flap split across the crown on the broad build. Its lower
edge reached the buckles, and the shoulder straps twisted where they
met the bag. The new flap rolls over the crown, with separate leather
and lining, a folded handle, two studded tabs and buckles. The straps
follow the chest between their attachment points. The pack uses the
existing Gear textures. The belt tip now follows the lower edge of the
coat. The belt, trousers and coat share the bend at the hip so that
lifting a thigh during a run keeps the layers in order.

Use the saved head, groom and packed garments in Dink/Work. Rebuild
the mesh from those sources before creating the body and eyelid keys.
The geometry pass runs once on each detail level.

```bash
ch=SourceAssets/Art/PhotorealPass/Characters
ct=$ch/Tools
hd=$ch/Dink
mesh=$hd/SK_Dink_Photoreal.blend
qa=Scripts/PhotorealQA
blender -b --python-exit-code 1 -P "$ct/dink_06_assemble.py" -- "$PWD/$hd/cfg/assemble.json"
blender -b --python-exit-code 1 -P "$ct/dink_07_physique.py"
blender -b "$mesh" --python-exit-code 1 -P "$qa/check_hero_pack_poses.py"
blender -b "$mesh" --python-exit-code 1 -P "$ct/export_char.py" -- "$hd/Export" "$hd/export_report.json" character_hero
python3 -I "$ct/write_manifest.py" "$hd" Dink "$hd/manifest_extra.json"
python3 -I Scripts/scrub_private_paths.py --fix "$hd"/{Export/*.fbx,SK_Dink_Photoreal.blend,manifest.json,physique_report.json,export_report.json}
DINK_PHOTOREAL_ONLY=hero_fit Scripts/import_photoreal_art.sh
report=Saved/PhotorealPass/import_photoreal.json
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Photoreal/Characters/Dink/SK_Dink_Photoreal.uasset
```

The Blender check passed all 12 combinations of physique and detail
level in the rest pose. It also passed 6,804 samples across the timid
and confident idle, walk and run clips. It checks the harness against
the coat, the exposed upper straps against the shirt, and the waist
layers against the coat. The hinge enters the sack by design. Check
the flap face, tab attachments and lower edge independently. Combat
and the raised-arm pinch remain outside this locomotion test.

The player uses the shared 89-bone rig, five materials, both physique
targets, blink and three speech shapes. The four meshes have 61,504,
30,114, 17,466 and 10,553 triangles. The first exceeds the 40,000 soft
target and stays below the 70,000 cap. The whole-mesh UV overlap finding
remains open. The material sets occupy separate atlases, with shared
eye and hair charts. In a 1024-square sampling of the full mesh, the
two shoulder straps, flap and closing tabs each had zero interior
samples with overlapping faces within their respective groups.

```bash
out=$(mktemp -d "$PWD/Saved/HeroFit.XXXXXX")
sed "s|<PROJECT>/Saved/HeroFit|$out|g" "$qa/hero_pack.txt" > "$out/play.txt"
"$qa/run_capture.sh" "$out/play.txt"
python3 -I "$qa/check_hero_pack.py" "$out" --log Saved/PhotorealPass/lighting/tools/capture.log --report "$report"

# Set stage to a fresh Linux Development package.
out=$(mktemp -d "$PWD/Saved/HeroFit.XXXXXX")
sed "s|<PROJECT>/Saved/HeroFit|$out|g" "$qa/hero_pack.txt" > "$out/play.txt"
"$qa/run_packaged_capture.sh" "$stage" "$out/play.txt" -ForceRes
python3 -I "$qa/check_hero_pack.py" "$out" --log "$stage/Linux/DinkRemaster/Saved/Logs/DinkPackagedCapture.log" --report "$report"
```

Review the stitched lower edge and both studs at the first two
confidence settings, the crown and handle at full confidence, and
the belt at the farmhand setting. Compare each pair of front and rear
views at the same camera distance. Check all six travel shots for
popping, then confirm arrival on 438. The player is absent from the
scene primitive list. The log confirms that the remastered mesh was
active, and the frames verify its visible details.

Use distance along the fold when assigning the flap UVs. The ambient
occlusion texture has two dark strips ending near row 216 at half
resolution. Assign the bottom of the flap first so that each shadow
sits behind its leather tab. A uniform scale over the full curve
exposed both strips above the studs. The screen check caught this
intermediate mesh. Check the grain on the exposed side separately
in Blender to catch stretching around the bend.

The Gear slot had 5,446 shared samples among 637,425 occupied at
1024 × 1024, including shared hardware and bag texels. All four levels
had texture coordinates inside the unit square. The import report
confirmed all six shapes on each level. Interchange still warned
about the FBX level suffix and used the time-zero bind pose on each
file. The explicit level assignments and the native skeleton check
passed. The 6,607 coverage records matched the prior build. The
standards scan returned the same 52 flagged assets. The only change
in its output was Dink's triangle count.

The editor and Linux Development routes each passed 29 views on 438.
The package included all 3,379 assets referenced by path and reported
zero packaging warnings. The 2560 × 1440 capture ended six centimetres
from the travel target. The stitched lip, both studs and the exposed
leather above the tabs passed in both runs. A small light patch below
the buckle is visible on the lowest detail front view. Inspect the
centre seam and the raised armhole again in the next character pass.
Vulkan reported unused dynamic uniform buffers and defragmentation
options at startup.

## Hand tools and terrain displacement on 440 (20 December)

The felling axe, hatchet and iron tongs replace the three loose yard tools in the
assembled [farm kit](../../../SourceAssets/Art/Stonebrook440/README.md).
They share the ash, leather and metal strips of `MI_S440_HandTools`. Each of the
three detail levels is modelled from profiles, including the tool ends, and keeps
the original pivot, envelope and hulls. The original individual bakes are unused
on these three meshes. The chopping block still carries its own embedded axe.

| Original | Asset | Triangles from near to far | Collision hulls in the base export |
|---|---|---|---|
| S440_P23 | Felling axe | 2308 / 1188 / 568 | 2 |
| S440_P24 | Iron tongs | 1368 / 680 / 420 | 1 |
| S440_P25 | Hatchet | 1472 / 784 / 396 | 1 |

Rebuild in the Unreal project with the existing assembled kit and export records.
The finishing step rewrites only these tools in the collection and the exports.
It validates all thirteen kit members, including the unused studies. The tools pass
without warnings. The rest of this kit has 45 texture name warnings, three house
topology warnings, two triangle target warnings, one collision bounds warning on
the barrow and a texel density warning on the shovel. The GLB exporter warns that
its optional MeshOptimizer library is missing on this machine. Unreal uses the
separate checked FBX files.

```sh
kit=SourceAssets/Art/Stonebrook440
python3 -I "$kit/tool_surfaces.py"
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$kit/finish_tools.py"
DINK_440_TOOLS_ONLY=1 Scripts/import_stonebrook440.sh
python3 -m unittest Scripts.tests.test_stonebrook_farm
qa=Scripts/PhotorealQA
"$qa/run_capture.sh" "$PWD/$qa/stonebrook_farm.txt"
python3 -I "$qa/check_stonebrook_farm.py"
```

The hand tools exposed a second problem on the ground. Small steps in the
macro map were bending the near terrain into long bands. In `M_Env_Terrain`
the 23 m noise lookup now samples mip 3, around 36 cm per texel. The default
`UVWarpCm` is 24. Base colour, roughness, normals and height keep their original
sampling. The graph source lives in `Scripts/import_environment_materials.py`.
The installed master was updated in place at the noise sampler and scalar.
This also smooths the coarse noise input to the ground masks. There are no
edits to the mask files, terrain geometry or ground height.

For a broader review, run the generated script with the packaged capture helper.
This covers forest floor, snow, sand, cobbles, earth, scorched soil, mixed meadow
and the east edge of 439. The comparison run used the standard 16 second farm
intro, disabled wind and screen scripts, then the generated screen and border views.

```sh
out="$PWD/Saved/FarmGround"
python3 "$qa/terrain_layers_script.py" "$out" --screens=134,440,407,505,144,149,555,124,482,417 --borders=439:440
"$qa/run_packaged_capture.sh" "$stage" "$out/terrain.txt" -ForceRes
```

The fork and scythe remain separate family actors. In the old overhead and
reverse views, the shaft ran through the fence post and the stones at its base.
The scythe model on S440_P22 now sits 86 cm north, on the yard side. Only this
origin has a visual offset. The mesh has no entry in `player_blockers.json`.
The fork, fence, sprite coordinates, collision and scripts are unchanged.
The route checks the two actors on arrival, at the bales and after returning
from 439. For a pre-refit comparison pass `--before` with the earlier capture
directory. This permits only the former loose tool materials, the three changed
tool triangle counts and the known scythe translation in the reference.

The hatchet check samples the turf on both sides of the handle. It compares the
mean absolute horizontal and vertical gradients after scaling to 1280 × 720.
Each direction must retain at least four brightness levels of mean contrast,
and the higher value must be less than 1.55 times the lower one. This catches
both the old directional smear and a flat replacement.

Verification on Linux Development covered all 28 farm views in the editor
at 1280 × 720 and the package at 2560 × 1440. The packaged vertical to
horizontal contrast ratios beside the hatchet went from 2.52 to 1.29 and
from 1.69 to 0.99. Both yard audits and the return trip matched the baseline
with the expected changes above. The package check found all 3,379 assets
loaded by path and reported no cook warnings.

The terrain pass compared 32 packaged views on ten screens and the border
between 439 and 440. Some automatically chosen player views were obstructed
by buildings. Five follow-up pairs on 417, 439, 440, 505 and 555 showed the
nearby surfaces from clear angles. The 3D grass still forms visible bands
around 439 and 440. The terrain texture change alone does not resolve those.

All 1,246 Python tests passed. The coverage export was byte-identical at
6,607 rows, including 154 cuts and zero placeholders. The art standard check
now reports 49 flagged assets out of 1,168. Only the three loose tools
left the list.

The Unreal run `FarmToolsDec20` passed all 162 tests in
`Dink.Art+Dink.Animation+Dink.Movement`. The same five tests as in
`HeroPackDec20` logged warnings during temporary world cleanup. Packaging
and automation reports are separate.

A follow-up capture at 439 and 440 kept the bands with shadows disabled,
and removed them with grass density set to zero at 440. Both settings were
local to the capture process. A Blender trial bending the root lines of the
tall grass patches was inconclusive. The next pass replaced the six grass meshes.

## Meadow grass, 20 December

Forcing each detail level at the same camera on 439 exposed two problems.
The automatic thresholds selected crossed planes close to Dink. Backfaces
also turned nearly black. The new grass keeps 16 clumps at close range,
eight at medium distance and four in the distance. Each remaining clump
retains its root position, atlas tile and wind phase. The base pivot is
shared by all levels. LOD0 uses 68 triangles for tall and dry patches and
36 for short ones. The other two levels use 16 and eight triangles.

The importer derives screen sizes from the patch radius for nominal
transitions at 4.7 and 9.5 metres at 90 degrees horizontal FOV and 16:9.
The foliage normal switch compensates for backface inversion on the
meadow scatter instance. A fresh editor process read it back as enabled
there and disabled on the source meadow, ground cover scatter and
understory scatter instances.

Run from the Unreal project with the atlas and parent material installed.
For a new project, import the full vegetation group first.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
blender -b --factory-startup --python-exit-code 1 -P "$v/src/refit_meadow.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v/Blend/VEG_meadow.blend" "$v"/Export/SM_Veg_GrassPatch_{Tall,Short,Dry}_*.fbx
touch "$v/manifest.json"
DINK_PHOTOREAL_ONLY=meadow DINK_PHOTOREAL_FORCE=1 Scripts/import_photoreal_art.sh
qa=Scripts/PhotorealQA
"$qa/run_capture.sh" "$PWD/$qa/meadow.txt"
python3 -I "$qa/check_meadow.py" Saved/Meadow --log Saved/PhotorealPass/lighting/tools/capture.log
```

Use a fresh capture folder for each run. With a Linux Development package,
expand `<PROJECT>` to the absolute project path in a copy of the route and
use `run_packaged_capture.sh` with `-ForceRes`. Pass the packaged log to
the checker. An optional `--before` folder checks the old per-variant counts.

The 2560 × 1440 package retained all 27,225 instances at the cottage,
including a trip through 440 and 604 and back. The walking check reached
the fence. In fixed foreground crops, the standard deviation of luminance
after a six-pixel blur at 1280 × 720 fell from 27.5 to 16.4 at the cottage
and from 21.1 to 11.9 at the farm. Fine blade contrast remained visible.
These comparisons use fixed wind and camera settings. Very close views
can still show several blades bending together.

One farm launch failed with SIGSEGV on the opening screen before any
farm commands ran. The log supplied no symbolic stack. The same package
passed all 28 farm views on retry. The cause remains unconfirmed.

## Wheat and feeding on 407, 28 December

Use the [pig pen rebuild instructions](../../../SourceAssets/Art/PigPen/README.md) when changing the kernel mesh or maps. Check the two fixed spills against meadow and the thrown actor against the soil. The route compares all three levels of detail, restores automatic selection, collects the sack, enters through the west gate and checks that feeding brings Milder and advances the story to 1.

```bash
python3 -m unittest discover -s Scripts/tests -p test_pigpen_feed.py
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/grain.txt"
python3 -I Scripts/PhotorealQA/check_grain.py Saved/Grain --log Saved/PhotorealPass/lighting/tools/capture.log
```

The Linux Development capture at 2560 × 1440 showed both spills and a drop in warm pixel coverage at each lower level. The dirt route also checked 31 soil strips across 407, 694 and 713. Scene bounds verify the thrown actor independently of the direction of the throw.
