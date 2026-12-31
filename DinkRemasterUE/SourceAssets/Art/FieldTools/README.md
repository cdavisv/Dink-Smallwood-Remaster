# Field tools

Sequence 447 uses these ground models at 11 placements on nine screens.
The three family rows in `Content/Dink/Data/Art/families.json` choose the models.
The upright studies in Stonebrook440 have a different pose. Only their shared
`MI_S440_HandTools` material and 512 px trim sheet are needed at runtime here.

`build.py` models three levels of detail for each tool. It reads the original
Unclaimed FBX files for the footprint, pivot reference and UCX hull. Keep those
inputs available. Each level shares a single material slot. The scythe has an
existing offset on 440. The pitchforks on 440 and 762 and the rake on 409 have
additional visual offsets to clear fences. Script placement IDs stay fixed.

## Rebuild

Run from DinkRemasterUE with Blender 5.3 and the Stonebrook materials installed.
The import writes the three packages under Content/Dink/Kits/FieldTools.

```sh
blender -b --factory-startup --python-exit-code 1 -P SourceAssets/Art/FieldTools/build.py
python3 -I Scripts/scrub_private_paths.py --fix SourceAssets/Art/FieldTools/FieldTools.blend SourceAssets/Art/FieldTools/Export/*.fbx
bash Scripts/import_field_tools.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/Kits/FieldTools/*.uasset
python3 -m unittest discover -s Scripts/tests -p 'test_field_tools.py'
```

## Check in Unreal

Run each checker before the next capture replaces the log. Use a fresh capture
directory for each run. Pass `--before` and the previous capture directory
to compare against the earlier Unclaimed meshes.

```sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/field_tools.txt" -ForceRes
python3 -I "$qa/check_field_tools.py" Saved/FieldTools Saved/PhotorealPass/lighting/tools/capture.log
```

Review the three `-fixed` camera views for clearance. The other cameras
follow the tool. Use `stonebrook_farm.txt` and `check_stonebrook_farm.py`
to check the surrounding yard on screen 440.
