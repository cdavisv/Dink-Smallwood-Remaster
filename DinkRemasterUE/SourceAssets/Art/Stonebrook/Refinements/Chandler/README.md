# Dipped tallow on a pricket stand

Both cottage candles, the unscripted candle family and the indoor holder entry share one mesh. The stem, drip pan and foot use the existing Stonebrook 440 worn iron finish. The tallow trim wraps horizontally around the wax. V runs from the cooled foot through the sides and lip to a glossy pool near 0.75. Above 0.85 the sheet carries burnt cotton. The three 1024 px maps store base colour, tangent normals and packed occlusion, roughness and metalness.

The table flame belongs to the room. Leave its wick at (0.8, −0.1, 44.5) cm and the mantel unlit. The indoor prop retains its independent socket at (0.3, 0, 45.2) cm. Each mesh keeps the old 45.0254 cm height and asymmetric foot. Keep both original photoreal packages available for comparison. Their saved Unreal collision bodies are empty.

| Detail | Triangles | Screen size |
| --- | ---: | ---: |
| Near | 1,486 | 1 |
| Middle | 1,060 | 0.0435 |
| Far | 488 | 0.0218 |

## Rebuild and review

Run from DinkRemasterUE with the editor closed. The build uses the Stonebrook wrought iron textures and the worn iron material from Stonebrook440. The importer uses a temporary empty layout to leave authored placements intact.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook/Refinements/Chandler/build.py
bash Scripts/import_chandler.sh
bash Scripts/check_chandler.sh
python3 -I Scripts/tests/test_chandler.py
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_meal.txt" -ForceRes
python3 -I "$qa/check_cottage_meal.py" Saved/CottageMeal Saved/PhotorealPass/lighting/tools/capture.log
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_hearth.txt" -ForceRes
python3 -I "$qa/check_cottage_hearth.py" Saved/CottageHearth
```

Compare the flame against the fireplace and the window. Check the cold wax on the mantel and the rounded drops on the lit wall of wax. Look down into the pool and check the foot, pan and wick at all three forced detail levels.
