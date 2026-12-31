# Potion flasks

Use the original bottles in sequences 55, 56 and 57 as the colour guide. The base mesh, its two reductions and its pivot come from `Props/tools/props_build.py`. All four finishes share that FBX. The flask stands 36 cm high in the source and 46.8 cm in game. The shared material uses vertex alpha to separate the stopper and binding from the glass.

| Pickup | Sequence | Colour | Effect |
| --- | --- | --- | --- |
| Defence | 55 | Blue | Defence +1 |
| Strength | 56 | Red | Strength +1 |
| Magic | 57 | Purple | Magic +1 |
| Megapotion | 75 | Blue, red and purple | All three +1 |

The original sequence runs for 14 pictures at 75 ms per picture. The material compresses near the ground and rises during the second half of the cycle. A rolling highlight follows the moving liquid. The glass uses an opaque surface with a simulated meniscus and internal reflections. The background does not refract through it. The cork and whipping are matte. All shading is procedural and uses no local light or per-flask textures.

The all-stat sequence borrows pictures from all three colours. Frame rows in `families.json` take precedence over a picture class, including for script-created pickups. Three placed megapotions start on ordinary sequences before their script runs. Keep the actor overrides for S127_P11, S352_P21 and S750_P02. S166_P01 starts directly on sequence 75. The gameplay scripts own the rewards and removal. The hop moves only the rendered vertices and scales down with the pickup.

## Rebuild and inspect

For source edits keep `Props/tools/notes.json`, the published material records and `potion_master` in `Scripts/import_town_exteriors.py` in sync. The normal Props publisher regenerates all records including these variants. The focused Blender export writes `Flask.blend`, one FBX and its source measurements. The focused publisher refreshes the four variants without rebuilding other props. Run from DinkRemasterUE with the editor closed.

```sh
export DINK_PP="$PWD/SourceAssets/Art/PhotorealPass"
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$DINK_PP/Props/tools/props_build.py" -- Potion
python3 -I "$DINK_PP/Props/tools/props_publish.py" --potions-only
python3 -I Scripts/scrub_private_paths.py --check "$DINK_PP/Props/Potion_Flask/Flask.blend"
DINK_KIT=Props DINK_KIT_FOLDER=Props DINK_KIT_POTIONS=1 bash Scripts/import_town_exteriors.sh
python3 -m unittest discover -s Scripts/tests -p 'test_potion_flasks.py'
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/potion_flasks.txt" -ForceRes
python3 -I "$qa/check_potion_flasks.py"
```

The 1280 × 720 route visits every placed bottle. Compare the cave on 166 with the bank on 352. Inspect the side reflections, the line of the liquid and the matte cork in close views. In the `glint` series check the hop, the changing all-stat colour and the steady red of the strength flask. The four scripted touches check the exact stat changes and confirm that only the selected bottle disappears.
