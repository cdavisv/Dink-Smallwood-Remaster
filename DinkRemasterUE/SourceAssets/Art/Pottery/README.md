# Tableware and shore pottery

The 18 pictures of sequence 448 drive 18 models. Frame 16 always shows a wide
blue crock, including the five at the west wall on screen 225. Frame 7 shows
a pewter goblet and 17 a brass one. The frame numbers in `build.py` follow the
order of the project's `ImportData/sprites/448_*.png` references.

The models share one 1024 px BC, normal and ORM set. `kiln.py` defines the
surface from wheel lines, flecks, a combed wave, glaze breaks and a metal strip.
Each turned profile runs from the underside over the lip into the hollow.
The near mesh uses 32 radial segments. The lower levels use 22 and 14.
The screen sizes in the manifest delay those changes until the rim is small.

## Placement and collision

The class rows `bowl` and `jar_vase` retain the original meshes and variant order.
The frame rows use `class_blocker` for unscripted placements. The player hull
still follows the original class model, including the choice of variant and
the original yaw. Table and shore offsets apply to the visible model.
The option assumes a single unscaled class model at the card origin.

The venue checks use the following screens.

- 33, 34, 36, 195, 225 and 226 have dishes on tables or a counter.
- 409 includes a second crock in vision 1. Check both sides of the rail.
- 663 includes a background dish and the red crock by the post.
- 764 has three vessels above the wet sand and a fourth at a hut.

## Rebuild and inspect

Run from DinkRemasterUE with the full source assets and Blender 5.3.
The import writes only the pottery packages. The game reads the frame rows
from `Content/Dink/Data/Art/families.json`.

```sh
blender -b --factory-startup --python-exit-code 1 -P SourceAssets/Art/Pottery/build.py
p=SourceAssets/Art/Pottery
python3 -I Scripts/scrub_private_paths.py --fix "$p"/Pottery.blend "$p"/Export/*.fbx "$p"/Textures/*.png
bash Scripts/build.sh
bash Scripts/import_pottery.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/{Materials,Textures,Kits}/Pottery/*.uasset
python3 -m unittest discover -s Scripts/tests -p test_pottery.py
bash Scripts/test.sh 'Dink.Art.Family.+Dink.Gameplay.AuthoredGeometry+Dink.Art.Context+Dink.Movement.Goto'
```

Use a fresh capture directory. Keep the log with its matching frames.
For comparison with the former class-only presentation, pass `--before`
and its capture directory to the pottery checker. This compares the
serialized player polygons and walk masks across all 14 screens.

```sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/pottery.txt" -ForceRes
python3 -I "$qa/check_pottery.py" Saved/Pottery Saved/PhotorealPass/lighting/tools/capture.log
python3 Scripts/check_player_blockers.py Saved/Pottery
```
