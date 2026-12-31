# Sea stars on the beaches

Sequence 92 frame 1 has 47 placement records. The family chooses between two poses. A is flatter, warmer and more tightly curved. B has a wider spread and a rust colour. Each arm sweeps away from one continuous disc. The pale off-centre plate, uneven spines, small marginal knobs and paired rows of tube feet come from the detailed surface in Blender.

## Rebuild from DinkRemasterUE

Use Blender 5.3 with Cycles. Keep the two steps together because the large versions use the source atlas. The second command opens the existing cluster scene, replaces the sea stars and preserves the clam collections. The focused importer checks the existing material and updates the three textures and both large meshes.

```sh
T=SourceAssets/Art/PhotorealPass/Terrain
blender -b --factory-startup -t 4 --python-exit-code 1 -P "$T/tools/scatter_build.py" -- Starfish
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$T/tools/scatter_clusters.py" -- --starfish
python3 Scripts/PhotorealQA/check_sea_stars.py
DINK_GPU=0 Saved/Gate2Coord/unreal_turn.sh env DINK_PHOTOREAL_ONLY=starfish bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p test_sea_stars.py
```

The meshes in Scatter_Starfish.blend are about 14 cm across. Scatter_Clusters.blend scales them by 2.1 for the game mesh. The existing family scale of 1.6 gives about 46 cm in play. Keep the base pivot, a single material slot at index zero and the family mapping. Each pose uses 1,440 near and 720 distant triangles with matching UV charts. The top and underside occupy separate halves of the 1,024 px atlas. The detail levels are built separately to keep the tips rounded.

## In-game review

Start with a fresh Saved/SeaStars folder. Preserve earlier output separately and supply it with `--before` for a comparison of bounds and surface heights. Remove private paths from Blender and imported asset metadata with the project scrubber before publication.

```sh
mkdir -p Saved/SeaStars
DINK_GPU=1 Saved/Gate2Coord/unreal_turn.sh bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/sea_stars.txt" -ForceRes
python3 Scripts/PhotorealQA/check_sea_stars.py --captures Saved/SeaStars --log Saved/PhotorealPass/lighting/tools/capture.log
```

Inspect the arm roots, disc and raised tips on 615 in the overhead and low views. In extreme close-ups some arm joints still show narrow dark creases. At the tide line, some tips can disappear under sand or water on slopes. Check the distant mesh against the near mesh at the same camera.

The last two views exercise S481_P02. This actor carries the original s5-sec1 script. The route enables screen scripts, approaches through 482, calls the dam-bom procedure, moves the player back and checks for the gold heart. This tests the explosion and reward presentation. It bypasses acquiring and equipping the bomb. Keep both sea stars free of mesh collision and let the original script remove the actor.
