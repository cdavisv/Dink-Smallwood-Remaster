# Woven goods in Stonebrook

The pig feed on screen 1 belongs to `S001_P52`, sequence 422 frame 12. Leave the `s1-sack` touch event and the inventory logic in place. The basket beside the bed is a separate decorative element named `WickerBasket`. The yard uses the same sack as an `EnvSwapVisual` at `S439_P45`. Keep its original kit mesh as the blocker. The fit changes four mesh references in the house and only the visual reference in the yard.

Both pieces use existing town materials. The sack has a flat base, stitched seams, a madder border and a folded opening held by three turns of cord. The two tails follow the filled surface. The basket has 24 uprights, 15 alternating courses, a woven base, wrapped handles and 12 bindings over the lip. The fibre direction in the Thatch maps is V.

| Prop | Triangles | Earlier mesh | Slots | Convex hulls |
| --- | ---: | ---: | ---: | ---: |
| Feed sack | 14,176 | 19,644 | 3 | 1 |
| Wicker basket | 19,864 | 19,680 | 2 | 1 |

Both exceed the 6,000 soft target and remain below the 20,000 hard limit. Use them at the authored sites only. Keep the original PhotorealBasketV1 and PhotorealFeedSackV1 exports and packages as bounds and collision references.

## Build and check

Use an isolated copy of DinkRemasterUE with the LFS files present. Run from the project root with Blender 5.3. The generator uses helpers from DiningOak and Stonebrook440. It reads the existing Props Hessian set and Structures Thatch set.

```sh
kit=SourceAssets/Art/Stonebrook/Refinements/FarmWeave
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit/"*.fbx "$kit/FarmWeave.blend"
blender -b "$kit/FarmWeave.blend" --python-exit-code 1 -P "$kit/check_weave.py"
```

The contact check uses triangle intersections to find detached components and strips that pass through themselves. The reopened master must resolve its relative texture paths. The Blender materials preview the tints. Check the final dirt and wear masks in Unreal.

## Import and fit

Set `UE_CMD` to UE 5.8.4 UnrealEditor-Cmd. Use a fresh FarmWeave destination for import. Use only verify for an existing package.

```sh
for mode in import verify
do
    DINK_WEAVE_MODE="$mode" "$UE_CMD" "$PWD/DinkRemaster.uproject" \
        -run=pythonscript -script="$PWD/Scripts/import_farm_weave.py" \
        -nullrhi -unattended -nosound -nosplash -nopause || exit 1
done
python3 -I Scripts/fit_farm_weave.py
python3 -m unittest discover -s Scripts/tests -p test_farm_weave.py
bash Scripts/test.sh Dink.Gameplay.Controls.PigFeedingByInput
```

Verify in a new process to check saved collision, navigation, bounds, triangle counts and material assignments. The fit checks the source and package hashes before changing either room. Publish both rooms alongside the source, FBXs and Unreal packages.

Run the `cottage_furniture.txt` and `stonebrook_yard.txt` routes in `Scripts/PhotorealQA` with their matching checkers. Inspect both handles and the base in the cottage window light. In the yard look for the tied cord lying on the shoulder of the sack. Check that the sack remains visible with the correct blocker after both barrels break and after travelling to the pig pen and back.
