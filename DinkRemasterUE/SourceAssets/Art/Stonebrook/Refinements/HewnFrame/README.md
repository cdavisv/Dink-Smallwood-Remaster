# Stonebrook timber framing

The first room uses 22 braced walls, six window bays and one doorway. The three models keep the Stonebrook kit origin at the left foot, the 3.5 m eaves and all eight collision boxes. Each exported FBX starts at its own origin. The Blender file places the models side by side for inspection.

The roof and walls share the 2 m oak and lime textures. The long grain follows local V on each timber. End grain covers the cut faces and the exposed ends of the oak pegs. A continuous plaster mesh surrounds each opening. Bevels belong on the timbers. Splitting or beveling the plaster at the sill leaves a horizontal seam across the wall.

These are conventional static meshes with one level of detail, like the indoor roof. The two shared oak surfaces and their camera variants need to work when the camera cuts through a wall. Enabling Nanite on the bays can leave a cooked game drawing the default material even when the editor recompiles the shader successfully.

## Rebuild

Run the commands from DinkRemasterUE in a scratch checkout. Build and import into an empty HewnFrame content folder. The original wall kit and shared materials must be present. The importer copies the original simple collision and validates it again on readback. For an existing installation start at the verification command after setting the editor path.

```bash
editor="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd"
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook/Refinements/HewnFrame/build.py
DINK_FRAME_MODE=import "$editor" "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_hewn_frame.py" -nullrhi -unattended -nosound
DINK_FRAME_MODE=verify "$editor" "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_hewn_frame.py" -nullrhi -unattended -nosound
python3 -I Scripts/fit_home_frame.py
python3 -m unittest discover -s Scripts/tests -p test_hewn_frame.py
```

## Check in game

Run each check before the next capture replaces the log. Inspect the sunlit brace, sill, lintel and west window at full resolution. Compare the corner before the fire, under the smoke and after reset. The upper wall should darken and then clear without a shift in the openings.

```bash
qa=Scripts/PhotorealQA
log=Saved/PhotorealPass/lighting/tools/capture.log
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_frame.txt" -ForceRes
python3 -I "$qa/check_cottage_frame.py" Saved/CottageFrame --log "$log"
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_furniture.txt" -ForceRes
python3 -I "$qa/check_cottage_furniture.py" Saved/CottageFurniture "$log"
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_fire.txt" -ForceRes
python3 -I "$qa/check_cottage_fire.py" Saved/CottageFire --log "$log"
bash Scripts/test.sh 'Dink.Art.InteriorCamera.+Dink.Art.HouseWalls.+Dink.Art.Camera.+Dink.Gameplay.AuthoredGeometry+Dink.Art.Underfloor.'
```
