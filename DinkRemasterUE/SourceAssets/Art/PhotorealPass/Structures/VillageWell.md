# Village wells

The five placements of sequence 186 use one well. The Stonebrook master
supplies the shingled roof, posts, braces, shaft, wall and four collision
hulls. Run the finish after the base export. It rebuilds all three detail
levels from the master and updates the FBX and catalogues. It leaves the
master and the separate shaft cap alone.

The wall keeps all 46 stones. The reduction favours removing vertices
inside the wall, below the coping. Nine tapered slabs follow the curve
of the shaft. The front slab has a level bed 91.5 cm above the pivot.
The pail rests on that slab. Its twelve turns of line run from the drum
to a loop on the handle. At far distance a single wrap replaces the
coils. The crank and line stay still. The dark surface in the pail
uses the same opaque finish as the water in the shaft.

## Export and import

Run from the Unreal project directory with the shared field boulder,
fieldstone, oak and rope materials installed.

```sh
kit=SourceAssets/Art/PhotorealPass/Structures
blender -b --factory-startup --python-exit-code 1 -P "$kit/tools/well_finish.py"
DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 DINK_KIT=Structures/Stonebrook \
  DINK_KIT_ONLY=SM_Well_Stone_PR bash Scripts/import_town_exteriors.sh
python3 -m unittest discover -s Scripts/tests -p test_well_finish.py
```

## In the game

```sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/wells.txt" -ForceRes
python3 -I "$qa/check_wells.py" Saved/Wells
```

Check the player view and oblique view on screens 408, 432, 497, 600 and
766. The checker verifies the shaft cap alignment, material bindings and
frame coverage. In the Stonebrook close views, check the joins at the
crank, the curve of the rope and the gap between the water and the rim.
Compare the forced detail views against the normal view for changes in
the outline. The shaft itself extends 3.7 m below the pivot. These sites
use a cap because the terrain has no opening.
