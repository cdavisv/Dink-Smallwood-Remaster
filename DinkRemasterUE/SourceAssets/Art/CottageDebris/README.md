# Stonebrook cottage interior · screen 1

The same floor, raised roof, plaster and window openings carry all three stages. The six original damage marks (S001_P44 through P49) retain their rims and cavities. Keep the joints between the boards visible through the residue and the middle of the kitchen approach clear.

| Vision | Owner | Surface and debris |
| --- | --- | --- |
| 0 | None | Clean room |
| 1 | S001_P27 | Smoke gathers at the ridge and above the windows. Deposit is 0.72. |
| 2 | S001_P44 | Full soot, pale ash and 15 groups of fallen wood around the five floor marks and one wall mark |

The projection in `Scripts/import_house_soot.py` samples existing soot, charred bark and cold ash. The decal leaves the damage marks themselves alone. The wall streaks follow the plaster vertically. The floor and roof use plan coordinates. The floor projection follows the eight widths and staggered ends in [LaidOak](../Stonebrook/Refinements/LaidOak/build.py). The boards run along world Y. Char follows the fibres and collects at joints. Only the cooled surface gets a layer of fine ash. Keep the room centre, burn locations and board dimensions in sync if the layout changes.

## Placement and scale

`cottage_fire.details` in `Content/Dink/Data/Environment/environment.json` uses offsets in centimetres from map pixel (300, 250) on screen 1, yaw in degrees and uniform scale. The pivots sit at floor level. The vision actor controls visibility while the room centre supplies the transform. The parts have no runtime collision, overlaps or navigation effect. Leave the original damage marks and Mother's placement intact.

| Mesh | Unscaled bounds in cm | Triangles at LOD 0 / 1 / 2 |
| --- | --- | --- |
| Rafter | 142.3 × 79.7 × 12.9 | 1120 / 624 / 256 |
| Laths | 103.6 × 59.8 × 13.8 | 1120 / 624 / 256 |
| Cinders | 60.0 × 45.7 × 3.3 | 928 / 496 / 224 |

## Rebuild and verify

Run from `DinkRemasterUE`. The [exterior kit](../StonebrookRuins/README.md) supplies `MI_Ruin_Timber` and `T_Ruin_AshEmber_BC`. If either package is missing, run `bash Scripts/import_cottage_ruins.sh` first. The Blender build regenerates the scene, nine FBX files, manifest and validation report.

```sh
blender -b --factory-startup -t 2 --python-exit-code 1 -P SourceAssets/Art/CottageDebris/build.py
bash Scripts/import_cottage_debris.sh
bash Scripts/import_house_soot.sh
python3 -m unittest discover -s Scripts/tests -p 'test_cottage_*.py'
python3 -m unittest discover -s Scripts/tests -p 'test_ash_floor.py'
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/ash_floor.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_ash_floor.py
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/cottage_fire.txt"
python3 -I Scripts/PhotorealQA/check_cottage_fire.py
```

Review the floorboards, east windows, wall and ridge in the paired cameras. Check the room again after leaving for the yard. The burnt room should still have 15 groups, with no duplicates. A reset should restore clean boards, plaster and rafters.

In `Saved/AshFloor`, compare `east0`, `east1` and `east2`. Look for the warm strip of intact oak between two cooler patches. Check `ash2` at full size for flake scale, `west2` for the staggered joints and `entry2` for the view from the doorway. Use `eastreset` and `eastreturn` to check that the original finish and cooled ash each return once.
