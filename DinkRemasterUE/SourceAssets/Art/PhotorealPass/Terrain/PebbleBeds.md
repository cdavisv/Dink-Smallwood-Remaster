# Beach and inland pebble beds

Sequence 92 uses four rounded groups on the beach. Sequence 97 uses three angular groups on paths and cave floors. The original 281 beach and 238 inland placement records include rooms with custom dressing, so the number visible in play varies. Inland D remains outside the binding and the importer.

## Rebuild

Run from DinkRemasterUE with Blender 5.3. Each Scatter scene stores the original baked near mesh as a retained mesh datablock named `Baked_SM_*_LOD0`. The refit starts there on every run. After a fresh full scatter bake, run the refit again before importing. Review any changed source extents before updating the regression data.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Terrain/tools/refit_pebbles.py
python3 Scripts/PhotorealQA/check_pebble_beds.py
python3 -m unittest discover -s Scripts/tests -p test_pebble_beds.py
DINK_GPU=0 Saved/Gate2Coord/unreal_turn.sh env DINK_PHOTOREAL_ONLY=pebbles bash Scripts/import_photoreal_art.sh
```

The build welds clipping slivers and closes the cut. Only the beach stones receive smoothing and subdivision. Both detail levels use the baked atlas coordinates and restore each stone's individual bounds. The flat underside has a separate normal to keep the ground cut out of the highlights. The targeted import reuses the existing materials. It checks triangle counts, one section per level, no collision and a screen threshold based on a 3.6 m reference distance. Repeat the import to check that unchanged exports are skipped.

## In-game review

Use a fresh output folder for the route. Move any previous PebbleBeds captures aside first. For a comparison, keep the pre-refit directory and pass its path as `--before`.

```sh
mkdir -p Saved/PebbleBeds
DINK_GPU=1 Saved/Gate2Coord/unreal_turn.sh bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/pebble_beds.txt" -ForceRes
python3 Scripts/PhotorealQA/check_pebble_beds.py --captures Saved/PebbleBeds --log Saved/PhotorealPass/lighting/tools/capture.log
```

Inspect the 41 views for profile changes at the near and far settings, highlights on the dark basalt, sand contact in the low views, and small angular stones on uneven ground. Maps 154, 164 and 244 cover the inland beds. Maps 727, 733, 761 and 352 cover dry sand, water and the beach transition. The audit checks 107 patches, including individual actors on 244. It compares the surface samples exactly and allows one millimetre on the rounded world bounds because the old distant meshes could extend beyond the near ones.

The atlas still has pale scan flecks on basalt and some seams at grazing angles. The terrain cuts across each rigid patch on steep slopes. Check those in the gameplay views before changing the ground offset.
