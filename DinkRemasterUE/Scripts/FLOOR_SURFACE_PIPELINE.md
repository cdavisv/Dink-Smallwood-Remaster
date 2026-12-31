# Starting-house oak and underfloor refinements

## Staggered oak boards for screen 1

The current room uses `Stonebrook/Refinements/LaidOak` with the original 56 floor transforms. Keep the earlier FloorOakV1 package as the source of the two reviewed materials, simple collision shape and Nanite settings. The new floor has eight courses of different widths. Joints sit inside each module. The two halves join the next module at the same grain coordinates, without an extra bevel at the boundary. All 32 iron heads reach floor level. The oak sits 0.9 mm below the heads.

The 2048 px FloorOakV1 texture is a packed atlas. Keep each face inside its original patch, including the bevels. Sampling across the padding leaves pale bars in the grain. Check `pegs.png` and `worn.png` at full size.

### Rebuild and check

From DinkRemasterUE, in a disposable project with the V1 materials installed, rebuild the module in Blender. Import into a fresh destination. For an existing installation, skip the build and import lines and run the verification step alone. The importer refuses to replace an existing asset.

```bash
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook/Refinements/LaidOak/build.py
editor="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd"
DINK_OAK_MODE=import "$editor" "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_laid_oak.py" -nullrhi -unattended -nosound
DINK_OAK_MODE=verify "$editor" "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_laid_oak.py" -nullrhi -unattended -nosound
python3 -I Scripts/lay_home_floor.py
python3 -m unittest discover -s Scripts/tests -p test_laid_oak.py
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/cottage_furniture.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_cottage_furniture.py Saved/CottageFurniture Saved/PhotorealPass/lighting/tools/capture.log
```

The publisher updates the mesh references and size check. It retires the old flat ceiling check only when the eight pitched roof sections are present and the slab is unused. The original underfloor plan predates the world scale conversion. The tests use the current underfloor anchor and scale to compare every original placement with the current room.

The boards are floor geometry for the room background. They have no corresponding sprite sequence. The art standard currently requires a family for `kit_floor`, so this remains an open audit item.

## Original material and underfloor stages

`FloorOakV1` replaces only the oak material on a copy of the original floor mesh. The original geometry, UVs, per-face material indices, nail material, collision and Nanite settings remain intact. `UnderfloorV1` is a separate dark sheet below the boards, closing visible sky gaps. It uses a screen-owned render-only context with no collision, navigation, overlaps, hidden shadows or hidden GI. The original house and VistaV4 manifests remain the basis for placement; only the 57 floor mesh references change in the house manifest.

Source folders: `SourceAssets/Art/Stonebrook/Refinements/{FloorOakV1,UnderfloorV1}`. Their `REPRODUCE.txt` files describe Blender rebuilding. The source handoffs record the authoring checkpoint; native receipts describe the later import and runtime verification. The oak's generated albedo, prompt and calibration are retained in `FloorOakV1/Inputs` and `albedo_calibration.json`. Its coverage is art-directed, not a measured scan. The accepted 0.25 linear colour calibration and microrelief are baked into the textures; native colour gain and normal strength are both 1. Normal textures are OpenGL/Y+ with Unreal green-channel flip. Slot 1 retains the original WroughtIron nails.

After `git lfs pull` and `Scripts/build.sh`, verify the delivered native packages with UnrealEditor's Python commandlet. Run from the Unreal project directory, with no game/editor using that checkout:

```bash
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
DINK_FLOOR_MODE=verify DINK_FLOOR_REPORT="$PWD/Saved/Art/floor_surface_verified.json" \
  "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" "$PWD/DinkRemaster.uproject" \
  -run=pythonscript -script="$PWD/Scripts/import_floor_surface.py" -nullrhi -nosound -unattended
DINK_UNDERFLOOR_MODE=verify DINK_UNDERFLOOR_REPORT="$PWD/Saved/Art/underfloor_surface_verified.json" \
  "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" "$PWD/DinkRemaster.uproject" \
  -run=pythonscript -script="$PWD/Scripts/import_underfloor_surface.py" -nullrhi -nosound -unattended
python3 Scripts/publish_floor_surface.py --project "$PWD" \
  --verification "$PWD/Saved/Art/floor_surface_verified.json"
python3 Scripts/publish_underfloor_surface.py --project "$PWD" \
  --verification "$PWD/Saved/Art/underfloor_surface_verified.json"
```

Private validation uses a filesystem DDC (`-ddc=InstalledNoZenLocalFallback`), an explicit local cache path and its own `-UserDir`; it never modifies the shared engine or a running game's libraries. See the existing private QA and cook guidance for those switches. Normal cloning uses the LFS packages. New imports use `preflight`, then `import`, then a fresh `verify` process. Import refuses existing destinations, preserving published revisions. Inspect and preserve unpublished failed candidates before a scoped retry; create a new revision for published changes.

Publishers default to checking. Use `--apply` only after native verification to update the floor references or create the exact separate context JSON. They recheck source, saved-package and gameplay-data hashes immediately before publication. The underfloor binds the 56 floor transforms independently of their mesh paths. Its guide validation has one documented `COLLISION_MISSING` exception because this asset deliberately has no collision geometry; all other guide checks pass.

Material verification reads the saved property connections, texture/channel choices, UV channel, constants and complete input set. Python hides several material-property enum entries, and the engine library getter is unsafe on unsupported IDs. The editor-only `DinkMaterialArtLibrary` queries all inputs with native null checks, detecting reused nodes on WPO, emissive or hidden UV pins without editing the material. Native and Python regressions cover those links and stale publication receipts. Rendered walking and screenshots remain separate acceptance checks.

When the editor tests use a separate -UserDir, pass DINK_PIE_TRACE_DIR=<that-user-dir>/Saved/Narrative to packaged trace comparison. A PARITY ? line means the baseline was not found and does not prove parity.
