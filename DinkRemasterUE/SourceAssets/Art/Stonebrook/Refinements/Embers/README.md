# Banked fire in the Stonebrook cottage

The insert dresses the inside of the screen 1 fireplace. It shares the local pivot of S001_P19. The original V4 assembly supplies the brickwork, iron grate, firewood and collision. S001_P20 still owns the animated flame. The insert has no gameplay collision, camera blocking or navigation role.

The three charcoal shells follow the original billets, including the slanted top log. The bed supports all 52 original pieces of coal. The soot lining turns under the lintel and leaves the throat open. The first half of the reusable 2048 px trim sheet carries firebrick in running bond. The second half contains checked wood and loose ash. The packed mask stores occlusion, roughness, metalness and heat in RGBA order. Only fissures on charred surfaces emit. The assembly uses one extra material slot.

| Detail | Triangles | Screen size |
| --- | ---: | ---: |
| Near | 2,978 | 1 |
| Middle | 1,590 | 0.16 |
| Far | 814 | 0.065 |

## Rebuild and review

Run from DinkRemasterUE with the editor closed. Keep the original [fired clay source](../FireplaceFiredClayV4/README.md) and the V4 native packages intact. The importer uses an empty temporary layout. The installed Firebox_01 element in stonebrook.json follows the hearth when the room changes size.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook/Refinements/Embers/build.py
bash Scripts/import_embers.sh
bash Scripts/check_embers.sh
python3 -I Scripts/tests/test_embers.py
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_hearth.txt" -ForceRes
python3 -I "$qa/check_cottage_hearth.py" Saved/CottageHearth
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_fire.txt" -ForceRes
python3 -I "$qa/check_cottage_fire.py"
```

In the close cameras, look under the grate for hovering embers and at the two ends of each log for pale seams. Compare the forced detail levels against the near shot. Verify the lining stays within the opening and the original fire still rises between the logs. Check both candles, both sides of the flue and the room after the story fire resets.
