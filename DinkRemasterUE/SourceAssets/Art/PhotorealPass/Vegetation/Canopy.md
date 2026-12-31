# Living pines, oaks and willows

The living tree settings are in `CANOPY` in `Scripts/import_photoreal_art.py`. The full vegetation import and the targeted refresh use the same values. The refresh checks the installed foliage parent and the four texture maps on each instance before saving. It changes no meshes, masks, texture assignments or wind inputs.

- Pine needles use cooler reflected light and a little more transmission. Depth shading separates the inner boughs from the outer sprays. The separate woodland instance in `DinkEnvironmentSubsystem.cpp` overrides these controls and shares the original crown shade and occlusion.
- Oak leaves let more light through. Brighter back faces and less crown occlusion keep overlapping leaf cards readable under the canopy.
- Willow leaves share one instance across the regular and large trees. A cooler green, lower specular response and more transmitted light separate the narrow sprays in shade. The original mask, wind weights and branch geometry stay in place.
- Dry pine needles retain the original tint and transmission. Their atlas and instance are separate from the living pine.

## Refresh and inspect

Run from DinkRemasterUE with the editor closed. Run the first command again in a fresh process to verify persistence. The second report in `Saved/PhotorealPass/import_photoreal.json` should have an empty `canopy_updated` list.

```sh
DINK_PHOTOREAL_ONLY=canopy bash Scripts/import_photoreal_art.sh
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/canopy.txt" -ForceRes
python3 -I Scripts/PhotorealQA/cal_compare.py canopy pine oak
```

Review the gameplay views on screens 183 and 664 first. The calibration shots on 299 raise each tree and camera together by 45 m to keep the surrounding trees out of the crown. Camera fading is off only for these shots. The two large trees use the lens, offsets and sun angles from the original review. Compare the central 3:2 crop with `Review/SM_Veg_Pine_Large_01_game.png` and `Review/SM_Veg_Oak_Large_01_game.png`. The color filter can include some hillside and bark. Use the figures alongside the near and backlit views. Inspect the dry pine as a control.

## Willow review

Run from DinkRemasterUE after the canopy refresh. The pond uses the regular willow from frame 32/3. Inspect the player view, trunk contact and the return from 471. Compare the regular and large tree at the end of the route in direct light and backlight. The calibration trees stand 45 m above the ground to isolate them from the scenery. The route leaves camera fading on for play and disables it for close inspection of the pond tree.

On screen 474, expect 33 hanging nuts during play. Frame 421/23 has its vertical origin at 11 pixels. S442_P18 starts at row 401 on the adjacent map and the game parks it. The debug check temporarily disables parking, verifies all 34 by ID and then restores normal visibility. Keep the falling nuts from the tree script independent.

```sh
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/willow.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_willow.py
```

## Stonebrook clearance

The southwest cottage roof reached the large variant of `VistaV4_Woodland_00` at LOD0 and LOD1. The runtime fit in `Scripts/build_vista_context.py` moves this tree 15 cm south. The original Blender compositions, room footprints, collision and swaps stay intact. A shift of 25 cm moves a root beyond the terrain.

```sh
python3 -I Scripts/build_vista_context.py --runtime --output Content/Dink/Data/Art/stonebrook_vista_v4.json --check
blender -b --factory-startup --python-exit-code 1 -P Scripts/PhotorealQA/check_vista_pines.py
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/stonebrook_pines.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_stonebrook_pines.py
```

## Matched review on 29 December

The table gives the brightness of the foliage pixels at the 5th, 25th, 50th, 75th and 95th percentiles. Each channel ranges from 0 to 255.

| Tree | Previous Unreal | Revised Unreal | Blender reference |
| --- | --- | --- | --- |
| Pine | 20 / 32 / 47 / 92 / 145 | 16 / 27 / 43 / 82 / 128 | 13 / 33 / 56 / 82 / 108 |
| Oak | 2 / 6 / 13 / 25 / 58 | 6 / 14 / 22 / 34 / 72 | 5 / 13 / 22 / 36 / 81 |

The oak shows more leaf detail in the shadow under the fork. The pine still has a wider spread between its middle tones and highlights than the reference. Trials that brought the brightest needles down to 97–106 also dropped the median to 24–27 and obscured the shaded boughs.
