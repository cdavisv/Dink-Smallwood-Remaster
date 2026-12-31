# Smashed oak barrel

Frame 6 of sequence 173 appears on the floor of room 193 and on a later visit after a barrel script saves the smashed picture. The replacement follows the splayed silhouette of that sprite and the curved staves in the archived V4 study. This is the resting state only. The hit, heart drop, saved picture, and all fitted intact barrels use the existing game logic.

The build lays down 13 bowed staves, three fragments of the lid, six splinters, four bent straps and three peened heads. The boards have chipped breaks at one end and a groove for the barrel head at the other. Each length unwraps along the grain. The cross sections sample the inside of the cut-end texture. UV1 carries wear and local occlusion. All three finishes are installed Stonebrook440 materials with instancing support.

The pile uses 5,980 triangles. Each part settles against earlier pieces using vertex and edge clearances. The source FBX keeps the original UCX hull and dimensions. The active family mesh keeps the empty collision aggregate and navigation settings of the older Unreal package. Movement still uses the gameplay collision data.

## Build from DinkRemasterUE

Run the following commands in an isolated checkout. The first command writes the editable Blender file, FBX and manifest. The second checks all 29 separate solids, the grain UVs, material paths, intersections and contact within 0.25 mm.

```sh
kit=SourceAssets/Art/Stonebrook/Refinements/Cooper
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
blender -b "$kit/Cooper.blend" --python-exit-code 1 -P "$kit/check.py"
```

The import mode requires a fresh destination. Keep the original Unclaimed FBX and package as the bound and collision references. For a checkout that already has the new package, use verification mode.

```sh
editor="$HOME/UnrealEngine/UE_5.8.4/Engine/Binaries/Linux/UnrealEditor-Cmd"
run_cooper() {
    DINK_COOPER_MODE="$1" "$editor" "$PWD/DinkRemaster.uproject" -run=pythonscript \
        -script="$PWD/Scripts/import_cooper.py" -nullrhi -unattended -nosound -nopause
}
run_cooper import
run_cooper verify
```

## Verify the game

```sh
python3 -I -m unittest discover -s Scripts/tests -p test_cooper.py
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/cooper.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_cooper.py
```

Inspect the fresh and saved states of S060_P08, the heart before leaving, and the timber floor at S193_P26. The two nearby barrels should remain intact. The room uses an instanced mesh, so also check the log for material fallback warnings.
