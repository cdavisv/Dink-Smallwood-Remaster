# Stonebrook pig pen on screen 407

The fitted layout has 135 environment elements. It uses the StonebrookExterior meadow, split rails, grass, fieldstones and trodden earth. The five live pigs keep their original positions, scripts and save IDs. Only ground and fences collide. Keep the west opening clear for the walk from the barn and the eastern corridor clear for Milder.

## Wheat

The two fixed spills at P37 and P59 sit at 0.21 cm on meadow whose top is at 0.20 cm. The thrown feed uses the original 60 cm root trajectory and a mesh offset of −59.46 cm. This puts the grains at 0.54 cm, just above the tallest soil at 0.496 cm.

The 25 × 18 cm scatter has a ground-centre pivot. Each kernel is 7–9 mm long. The three levels keep 80, 42 and 13 kernels with 1,280, 672 and 208 triangles. Surviving kernels keep their positions and UVs. Each has separate top and bottom islands on the shared 512 px wheat maps. Import the three individual FBXs with authored normals. The combined FBX and GLB are interchange files.

## Rebuild from the Unreal project directory

```bash
p=SourceAssets/Art/PigPen
python3 -I "$p/wheat_surface.py"
blender -b --factory-startup -t 4 --python-exit-code 1 -P "$p/build_feed_scatter.py"
python3 ../tools/blender/dink.py validate --blend "$p/KIT_PigPen.blend" --report "$p/validation.json"
python3 ../tools/blender/dink.py export_ue --blend "$p/KIT_PigPen.blend" --out "$p/Export" --formats fbx,gltf --source-root SourceAssets/Art
blender -b --factory-startup -t 4 --python-exit-code 1 -P "$p/export_feed_lods.py"
python3 -I "$p/generate_layout.py" --feed-only
Scripts/import_pigpen_art.sh
```

The scoped refresh keeps the installed world scale and gate alignment. A full layout rebuild changes the fence and soil arrangement. Reserve `DINK_ART_FEED_ONLY=0` for a reviewed full refit. Keep the pig manifest and the creature importer in sync if the transient feed height changes.

Use `preview_feed_scatter.png` for the Blender preview. For rendered checks run the grain route in the [art review](../../../Docs/Verification/ArtReview_19Dec2026/README.md).
