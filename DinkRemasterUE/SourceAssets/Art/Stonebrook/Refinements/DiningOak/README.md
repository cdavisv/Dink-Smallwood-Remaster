# Cottage table and chairs

Screen 1 uses one table at `S001_P22` (sequence 87, frame 9) and two copies of the same chair at `Chair1` and `Chair2`. The standing reference for the chairs is sequence 461, frame 1. The furniture uses the existing `ShopShelves` 2048 px oak sheet and one `MI_Joinery_Oak` slot per mesh. Grain runs along each individual member.

Keep the earlier PhotorealPropsV1 exports and packages as collision and bounds references. Their original publication checks cover a different set of bindings. Run the dining fit after that base set is in place. It changes only the five furniture references and the two size declarations in `stonebrook.json`. The original table measures 90 cm high in both the FBX and Unreal. The earlier declaration of 90.6 cm was 6 mm too tall.

## Rebuild and verify

Run from an isolated copy of DinkRemasterUE with LFS sources present. Use Blender 5.3 and UE 5.8.4. Start the import with an empty DiningOak destination under Content in that copy. For an existing import run only the verify step. Set `UE_CMD` to the UnrealEditor-Cmd executable.

```sh
kit=SourceAssets/Art/Stonebrook/Refinements/DiningOak
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit/"*.fbx "$kit/DiningOak.blend"
for mode in import verify
do
    DINK_DINING_MODE="$mode" "$UE_CMD" "$PWD/DinkRemaster.uproject" \
        -run=pythonscript -script="$PWD/Scripts/import_dining_oak.py" \
        -nullrhi -unattended -nopause -nosound -nosplash || exit 1
done
python3 -I Scripts/fit_dining_oak.py
python3 -m unittest discover -s Scripts/tests -p test_dining_oak.py
python3 -m unittest discover -s Scripts/tests -p 'test_cottage_*.py'
```

The Blender build checks each timber for closed geometry and connected joinery. It carries over the 18 table and 16 chair hulls. The importer compares saved collision, bounds, material and detail levels against the originals. The fit checks source and package hashes from the fresh verification run before writing the room. Publish the two FBXs, Blender file, manifest, two Unreal packages and room together.

The original single detail level remains. Turned profiles and bevels bring the table to 10,024 triangles and each chair to 7,652, above the 6,000 soft target and below the 20,000 prop cap. These are three fixed instances in one interior. Check all three `Scripts/PhotorealQA` routes and their corresponding checkers after edits. Use `cottage_furniture` for approaches, retreats, both aisles and return travel, `cottage_meal` for the lit candle, dish and single heal, and `cottage_hearth` for both candle supports.
