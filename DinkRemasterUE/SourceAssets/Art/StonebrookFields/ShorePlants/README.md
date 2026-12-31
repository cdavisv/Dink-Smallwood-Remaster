# Stream plants

Sequence 65 uses the same sprites on land and in water. At the waterline the long, curved blades form small fans. Compare the shapes with `ImportData/sprites/65_01.png` through `65_06.png` and the stream on screen 471. The land versions include meadow grass, ferns, plantain, dock and nettles.

| Frame | Kit | Shape | Blades | Water placements |
| --- | --- | --- | ---: | ---: |
| 1 | WaterPlants | Tall central crest | 70 | 35 |
| 2 | ShorePlants | Forked tuft | 14 | 47 |
| 3 | ShorePlants | Low patch with two crowns | 54 | 33 |
| 4 | ShorePlants | Upright fan with bent offshoot | 12 | 53 |
| 5 | WaterPlants | Two fans | 12 | 45 |
| 6 | WaterPlants | Three shoots | 14 | 36 |

The four rows in `families.json` use the original placement IDs. Use `check_shore_plants.binding_paths()` to derive the overrides from the exported map. Check for a water surface, ground mask alpha below 0.4 at the card centre and terrain below the 3 cm sheet. That leaves 249 water placements across 55 screens, including nine in alternate visions. Of the 577 source records, 306 visible dry plants retain their land variants, 20 belong to authored screens 407, 439 and 471, and two are outside the map.

Grouped plants can change order when a mesh changes. Match them to the original rotated card centres. For stream plants only, `LiftScreenDecor` holds the roots at or above zero like the actor placements. The riverbed can lie well below the surface. Check S671_P14 and S507_P15 in particular. The dry plant at S244_P35 retains its bank offset.

## Rebuild and inspect

Run from DinkRemasterUE. The shared builder lives in WaterPlants. The three new shapes use the existing ground cover material with the blade atlas and wind weights. Each blade keeps its root and tip through all three levels, with 96, 24 and 6 triangles respectively.

```bash
kit=SourceAssets/Art/StonebrookFields/ShorePlants
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup --python-exit-code 1 -P "$kit/build_shore.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"/ShorePlants.blend "$kit"/*.fbx
PYTHONPATH=Scripts python3 -m unittest discover -s Scripts/tests -p 'test_*stream_plants.py'
PYTHONPATH=Scripts python3 -m unittest discover -s Scripts/tests -p 'test_shore_plants.py'
```

Build the editor with the landform changes. Run the importer in an isolated project with empty destinations for frames 2–4. It refuses to replace existing meshes. For a checkout with the assets installed, run the verification step alone. The original kit still uses `DINK_PLANTS_MODE=verify`.

```bash
editor="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd"
args=("$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_stream_plants.py" -nullrhi -unattended -nosound -nopause)
DINK_GPU=0 DINK_PLANTS_MODE=shore "$coord" "$editor" "${args[@]}"
DINK_GPU=0 DINK_PLANTS_MODE=verify_shore "$coord" "$editor" "${args[@]}"
```

## Compare in the game

The combined route visits 126 screens and seven alternate states. Run it before and after the change with separate output directories. The detail route has its own directory because the two camera sets share some filenames. Save each log as soon as its capture finishes.

```bash
out=$(mktemp -d "$PWD/Saved/StreamQA-XXXXXX")
mkdir "$out/field" "$out/detail"
cat "$qa"/{roadside_herbs,shore_plants,roadside_details}.txt |
  sed -e "s|<PROJECT>/Saved/Herbs/|$out/field/|g" -e "s|<PROJECT>/Saved/ShorePlants/|$out/field/|g" \
      -e 's/^wait \.76$/wait 1.76/' > "$out/field.txt"
sed "s|<PROJECT>/Saved/ShorePlants/|$out/detail/|g" "$qa/shore_detail.txt" > "$out/detail.txt"
for name in field detail; do
  DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/$name.txt" -ForceRes "-LogCmds=LogDink Verbose"
  cp Saved/PhotorealPass/lighting/tools/capture.log "$out/$name.log"
done
cp "$out/field/"*.jsonl "$out/detail/"
python3 -I "$qa/check_roadside_herbs.py" "$out/field" "$out/field.log"
python3 -I "$qa/check_shore_plants.py" "$out/detail" --detail-log "$out/detail.log"
```

For the initial migration add `--before` with the earlier field directory to both checks. The stream check expects land models in that baseline. Check the 109 detail images for submerged tips, gaps at the waterline and abrupt changes between detail levels. They include 80 close views, eight gameplay views, three wind views and the three forced levels of all six shapes. Reflections and the animated water surface can change between runs.
