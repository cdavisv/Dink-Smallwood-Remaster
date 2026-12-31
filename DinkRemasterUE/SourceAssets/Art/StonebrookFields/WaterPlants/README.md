# Stonebrook stream

The original cards under `ImportData/sprites` guide the shape of each fan. The model numbers follow sequence 65. The [field inventory](../inventory_471.json) records the three origins.

| Origin | Frame | Blade count | Triangle counts from near to far |
| --- | --- | ---: | --- |
| S471_P05 | 65/5 | 12 | 1152, 288, 72 |
| S471_P06 | 65/6 | 14 | 1344, 336, 84 |
| S471_P07 | 65/1 | 70 | 6720, 1680, 420 |

All nine meshes share MI_Veg_GroundCover and its blade strips. The root and tip vertices stay in place as the folded leaves simplify. The Wind colour channel keeps the base still. The source FBX pivot stays at the foot of the clump. The authored field uses the original water height of −80 cm. When the terrain replaces those tiles, DinkLandforms seats the roots 6 cm below its +3 cm water surface and restores the authored height when it unloads.

The track from the screen 439 farmhouse tapers into grass above the stream. Its two worn ruts and uneven shoulders use the same [lane material](../../../../Scripts/import_lane.py) as the room vista. Keep the separate pig pen soil on 407.

## Rebuild

Run these commands from DinkRemasterUE in a disposable project with the shared vegetation kit and the lane material installed. Build the track and plants together. The import expects new destination packages. Use verify alone in an existing installation.

```sh
kit=SourceAssets/Art/StonebrookFields/WaterPlants
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
blender -b --factory-startup --python-exit-code 1 -P "$kit/track.py"
blender -b "$kit/WaterPlants.blend" --python-exit-code 1 -P "$kit/check.py"
bash Scripts/build.sh
editor="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd"
for mode in import verify
do
    DINK_PLANTS_MODE="$mode" "$editor" "$PWD/DinkRemaster.uproject" -run=pythonscript \
        -script="$PWD/Scripts/import_stream_plants.py" -nullrhi -unattended -nosound -nopause
done
```

After regenerating the original kit layouts, run `python3 -I Scripts/fit_stream_plants.py --write`. This restores three stream plants and replaces the two overlapping rectangular strips with a single track. The refit retains the location of the cottage threshold.

## Check the field

```sh
python3 -I Scripts/fit_stream_plants.py
python3 -I Scripts/tests/test_stream_plants.py
bash Scripts/test.sh 'Dink.Import.Fields.+Dink.Art.Landscape+Dink.Movement.Landforms'
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/stream_plants.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_stream_plants.py
```

Look across the water from both sides of each plant. Check the end of the track from the stream and the fence. After the trip to the pond and back, check that all three crowns remain visible.
