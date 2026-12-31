# Lattice pie on cobalt pottery

Sequence 421 frame 11 uses the blue dish and golden pastry of the [original picture](../PhotorealPieV1/V4_ReferenceAlbedo/Inputs/Original_421_11.png). Ten folded strips cross over fruit preserves. The two ends of each strip close inside the fluted crust. The nearest mesh includes fruit pieces in the openings. Keep the contact ring on the tabletop and the underside of the dish clear of the wood.

The new pastry trim is shared across rolled dough, crimped edges and preserves. The three 1024 px maps cover base colour, normal and packed occlusion, roughness and metalness. The plate uses the [pottery kit](../../../Pottery/README.md) with its existing cobalt glaze. Its UVs follow the turned foot through the shoulder and bead into the shallow bowl.

| Detail | Triangles | Screen size |
| --- | ---: | ---: |
| Near | 4,684 | 1 |
| Middle | 2,228 | 0.0448 |
| Far | 1,208 | 0.0224 |

The plate is 50.225 cm across and the assembly is 12.358 cm high. The original actor at S001_P51 owns the pickup. Both castle placements, S070_P24 and S070_P25, remain decorative instances at scale 1.17. The old photoreal mesh remains the reference for bounds, navigation, empty collision and detail thresholds. Leave its packages intact.

## Rebuild and review

Run from DinkRemasterUE with the pottery kit installed. Close the editor before importing. The importer uses a temporary empty layout and leaves the two persistent art manifests alone.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook/Refinements/Bakery/build.py
bash Scripts/import_bakery.sh
bash Scripts/check_bakery.sh
python3 -I Scripts/tests/test_bakery.py
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_meal.txt" -ForceRes
python3 -I "$qa/check_cottage_meal.py" Saved/CottageMeal Saved/PhotorealPass/lighting/tools/capture.log
```

Inspect all three forced levels for broken crossings and projecting ends. Check the candle, the plate and the table edge from both sides. Walk to the pie with five health points. The original script should remove it and restore three points. The route then visits both counters on screen 70.
