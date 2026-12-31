# Lantern ironwork

The plate on the original chain sits 66.5 cm over the wick. In plaster rooms
the lamp hangs at 215 cm, leaving 18.5 cm between plate and ceiling. The same
fixture needs a 74.5 cm drop in the castle and a 218.5 cm drop in the church.
Short, Hall and Vault have their own shaft lengths and collars. All three use
the shared wrought iron from Stonebrook440.

BuildIndoor places the hook, flame and light together. The hanger origin is
the hook. Its lower boss covers the turn of the hook and its upper flange
seats 4.5 mm into the ceiling. The 8 cm clearance from the ceiling timbers
includes the full radius of the flange at any yaw. In the caves the lanterns
are mounted to the roof directly and have no extension.

Lighting channel 0 carries the original room light. The lantern receives
the existing room fill on channel 1 and a short, shadowless warm fill on
channel 2. This keeps detail in the iron bars without exposing the surrounding
masonry or the character to a second lamp. The original flame and horn material
remain on the hanging fixture.

## Rebuild

Run from DinkRemasterUE with Blender 5.3 and Unreal 5.8. The importer only
writes these three meshes and uses the existing material package. The three
detail levels share their end heights. Each FBX is exported on its own pivot
before the Blender objects are spaced apart for inspection.

```bash
kit=SourceAssets/Art/Stonebrook/Refinements/LanternIron
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
bash Scripts/build.sh
bash Scripts/import_lantern_iron.sh
python3 -I Scripts/tests/test_lantern_iron.py
bash Scripts/check_lantern_iron.sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/lantern_iron.txt" -ForceRes
python3 -I "$qa/check_lantern_scene.py" Saved/LanternIron
```

Check that the flanges sit against the ceiling, the curls meet the ferrule
and the bars are distinct from the bright panes. Compare the hook from below
at all three detail levels and the full shaft against the church vault.
