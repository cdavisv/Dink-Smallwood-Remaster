# Cottage beds

The two beds on screen 1 share `SM_Bed_Oak_01`. Their pillow ends face the windows. Keep the original `S001_P23` and `S001_P24` bindings, scripts, opposite rotations and all 13 convex hulls. The previous PhotorealPropsV1 package and FBX supply the reference bounds and collision. Keep those files alongside the replacement.

Each oak frame has five mattress slats, turned posts, pegged rails and a shallow arch on both ends. The green blanket folds over the mattress on both sides. Its stripes and the pillowcase share the existing town linen at 40 cm per tile. The other two surfaces use the ShopShelves oak and Stonebrook linen maps. The mesh carries neutral vertex masks to keep the white linen clean. There are three material slots and one detail level. Both beds use the same maps and geometry.

## Build and inspect

Use an isolated copy of DinkRemasterUE with LFS hydrated. The build imports joinery helpers from DiningOak. It also reads Stonebrook440, the ShopShelves atlas and the PhotorealPass linen set. Use Blender 5.3. Run the following from the Unreal project root.

```sh
kit=SourceAssets/Art/Stonebrook/Refinements/CottageBeds
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit/SM_Bed_Oak_01.fbx" "$kit/CottageBeds.blend"
blender -b "$kit/CottageBeds.blend" --python-exit-code 1 -P "$kit/check_bedding.py"
```

The contact test checks the actual triangle surfaces. The slats must support the ticking and the pillow and cover must both touch it. Their upper faces must stay clear of the ticking. The test also checks all nine relative texture references when reopening the Blender file.

## Install

Set `UE_CMD` to the UE 5.8.4 UnrealEditor-Cmd executable. Import into an empty CottageBeds destination in the isolated copy. Start with just `verify` to check an existing package.

```sh
for mode in import verify
do
    DINK_BEDS_MODE="$mode" "$UE_CMD" "$PWD/DinkRemaster.uproject" \
        -run=pythonscript -script="$PWD/Scripts/import_cottage_beds.py" \
        -nullrhi -unattended -nosound -nosplash -nopause || exit 1
done
python3 -I Scripts/fit_cottage_beds.py
python3 -m unittest discover -s Scripts/tests -p 'test_cottage_*.py'
```

The fresh verify process compares the saved collision, materials, bounds and render triangle count. The fit checks hashes of the Blender file, FBX, manifest and package. Only the three mesh paths in `stonebrook.json` change. The two placements still use their original script and collision settings.

Run the `Scripts/PhotorealQA/cottage_furniture.txt` capture route and its checker after installation. Compare the linen border and welt in both directions. Check for window glare on the east rail at floor height and confirm both beds remain reachable after travelling to screen 439 and back. The current mesh exceeds the soft target of 6,000 triangles, stays below the 20,000 hard cap and uses fewer triangles than its predecessor.
