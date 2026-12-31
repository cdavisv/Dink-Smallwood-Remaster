# Starting-house chimney flashing

The north roof has a 106 × 66 cm opening in the original roof mesh. The enlarged house scales the roof by 8/7 in plan while the brick hearth and stack keep their physical dimensions. This folded lead sheet bridges the space between the two. Its inner lip overlaps the stack by about 1 cm. Its outer edge runs into the roof boards. The middle stays open for the flue.

The stack and mantel candle follow the fireplace on screen 1 at S001_P19. The separate roof sheet uses the same anchor. See `Content/Dink/Data/Art/stonebrook.json` for the three placements and `Scripts/world_scale_convert_art.py` for the conversion. The sheet has no collision, camera blocking or navigation effect.

## Rebuild

Run Blender 5.3 in a separate copy of this directory with `blender -b -t 2 --python-exit-code 1 -P build.py`. The script writes the editable blend, the FBX and the manifest. UV0 uses the shared two-metre material. UV1 selects the dull lead finish of `MI_Shared_IronLead2m`. Check for embedded local paths with `Scripts/scrub_private_paths.py` on the two exports before importing. Use the cleaned FBX so the source hash in Unreal matches.

Use a staging project with Python, Editor Scripting Utilities and the shared fireplace materials and textures. Keep the source and script at their project-relative paths. Set `DINK_FLASHING_MODE=import` only for an empty destination. From the project directory, set `UE_ROOT` to the engine installation and `PROJECT_FILE` to the absolute path of the uproject file. Run this command once to import and again in a fresh process with `DINK_FLASHING_MODE=verify` to check the saved package.

```bash
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" "$PROJECT_FILE" \
  -run=pythonscript -script="$PWD/Scripts/import_hearth_flashing.py" \
  -nullrhi -unattended -nosound -NoShaderCompile
```

Refresh the three binary hashes in `SourceAssets/asset_ledger.csv` after rebuilding. To inspect the installed assembly in the full project, run these commands in DinkRemasterUE.

```bash
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/cottage_hearth.txt"
python3 -I Scripts/PhotorealQA/check_cottage_hearth.py Saved/CottageHearth
```

Check the west and east views for daylight between the roof and stack. Check the lower brick joint from the table and the candle foot in the mantel close-up. The scene audit checks support heights and offsets. It cannot judge the rendered seams.
