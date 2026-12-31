# Spiral shells on the strand

The original sprite for sequence 92 frame 4 shows a pale flared opening and a chestnut band. Two new shells use the existing T_Seashell_Conch_PR cream, chestnut and salmon bake. Their openings turn towards the player. Both have a curved siphonal canal, an irregular row of shoulder knobs, a rounded lip and a recessed inner wall. They share MI_Seashell_Conch_PR. Keep the central, occluded whorls of the original bake out of the visible UV strips.

| Shell | Length | Roll | Near triangles | Far triangles | Instances |
| --- | ---: | ---: | ---: | ---: | ---: |
| SM_Conch_Striped_A | 21.6 cm | 36° | 1392 | 816 | 15 |
| SM_Conch_Striped_B | 19.6 cm | −41° | 1392 | 816 | 14 |

The family retains stable yaw and uses the pivot to seat the shell 12 mm into the ground. Five instance choices vary the tunnel and neighbouring shorelines and separate pairs on 551 and 761. All 29 original placements keep their positions and scripts. The original Conch folder provides the source maps and the earlier mesh. Run the Strand build to reproduce the two active meshes.

## Rebuild and inspect

Run from DinkRemasterUE with the original maps hydrated. The import uses the existing material instance and loads the two meshes into /Game/Dink/Photoreal/Unclaimed.

```bash
kit=SourceAssets/Art/PhotorealPass/Unclaimed/seashell_conch/Strand
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$kit/build.py"
python3 -I Scripts/scrub_private_paths.py --fix "$kit"/*.fbx "$kit/Strand.blend"
python3 -I "$qa/check_conch.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=conch "$coord" bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p 'test_conch.py'
```

Blender checks for intersections between nonadjacent faces. The export review checks closed edges, winding, normal directions, the rolled rim, throat depth, atlas samples and silhouette overlap from 36 directions. Inspect the lip from the side. At normal play distance both silhouettes should remain distinct from beach pebbles.

## Review all 27 screens

```bash
out=$(mktemp -d "$PWD/Saved/Conch-XXXXXX")
sed "s|<PROJECT>/Saved/Conch/|$out/|g" "$qa/conch.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
cp Saved/PhotorealPass/lighting/tools/capture.log "$out/run.log"
python3 -I "$qa/check_conch.py" "$out"
```

The route takes 117 views. It temporarily disables virtual shadow caching for the eight forced detail pairs. Otherwise the previous level’s shadow can remain on a different surface. Each pair restores automatic detail and shadow caching before the next overhead or coast view. Check the dark tunnel at 257, grazing light at 385, water at 614 and 764, and the paired placements at 761.

For the initial migration, append `--before` and the directory from the same positions on the original 14 cm conch. The checker compares all 29 centres and seating depths. Screens 257 and 679 have level floors. Other sites use signed terrain heights, including the underwater slopes.
