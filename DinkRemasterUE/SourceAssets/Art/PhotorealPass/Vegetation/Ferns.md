# Ferns on dry ground

The third frame of sequence 65 dresses 18 visible map placements on land. The other 33 visible uses of the frame in open water have a separate [stream plant](../../StonebrookFields/ShorePlants/README.md). Screen 439 has its own dressing. The glade on screen 134, the shoreline and the environment scatter also use the two fern meshes.

Each frond grows from a single crown. Older fronds spread and bend down. Younger ones stand taller in the centre. The same seeded curves, UVs, wind phases and tips survive both switches. Each row of vertices follows the bend of the central rib. The side vertices give the leaflets a shallow fold and a twist. The shared two-sided Understory material supplies the individual leaflets. They move with the frond.

| Mesh | Fronds | Height | Near triangles | Middle | Far |
| --- | ---: | ---: | ---: | ---: | ---: |
| SM_Veg_Fern_01 | 13 | 57.8 cm | 1,248 | 416 | 208 |
| SM_Veg_Fern_02 | 9 | 35.4 cm | 864 | 288 | 144 |

The old far meshes had zero height. The smaller one was already flat at the middle level. The new versions spend more triangles at a distance to preserve the arch of every frond. They retain the original near bounds and one material slot. The ground-cover screen sizes correspond to 4.7 m and 9.5 m at horizontal FOV 90° and 16:9.

Three visual offsets in the fern row of `families.json` clear the split rails at S274_P09, S409_P24 and S617_P10. The first follows a slope, the second also clears a cottage wall and the third belongs to an instanced group. Check their roots against the rendered ground. The camera follows these three plants in the close views. Use the game views to see the change in position. Preserve the original placement records, scripts, collision and the stream plant overrides.

## Rebuild

Run from DinkRemasterUE. The focused Blender script replaces just the six objects in the shared VEG_under file. Wait for other vegetation exports to finish before updating the manifest timestamp.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_ferns.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_Fern_*_LOD?.fbx "$v/Blend/VEG_under.blend"
touch "$v/manifest.json"
OPENBLAS_NUM_THREADS=1 python3 -I "$qa/check_fern_exports.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=ferns "$coord" bash Scripts/import_photoreal_art.sh
OPENBLAS_NUM_THREADS=1 python3 -m unittest discover -s Scripts/tests -p 'test_ferns.py'
```

The FBX test checks every frond at quarter intervals and verifies the visible area through the alpha mask from eight directions at three elevations. Both the total area change and the local coverage error must stay below 8%. The test measures the source mask. Verify filtering, lighting and wind in the engine.

## Field review

Use a fresh directory for the 22 scene audits and 70 images. Screen 409 has a second vision. The route includes all 18 close views, four glade details, 21 game views, three wind views and eight forced detail sequences.

```bash
out=$(mktemp -d "$PWD/Saved/Ferns-XXXXXX")
sed "s|<PROJECT>/Saved/Ferns/|$out/|g" "$qa/ferns.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
cp Saved/PhotorealPass/lighting/tools/capture.log "$out/run.log"
python3 -I "$qa/check_ferns.py" "$out" "$out/run.log"
```

For the initial migration use `--before` with the field directory captured before both mesh and placement changes. The comparison checks the old 208 and 144 triangle models, the identity and bounds of every observed instance, and the three specified shifts. Counts for environment instances are observations, as neighbouring screens can show the same plants.
