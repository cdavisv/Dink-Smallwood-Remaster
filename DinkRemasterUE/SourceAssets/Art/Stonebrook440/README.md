# Stonebrook SCR_440: two-storey house, farm tools and yard dressing

Original Blender source art for screen 440 in Stonebrook, east of Dink's cottage (SCR_439). The project
notes said this screen "needs a taller house, tools and Quackers". This folder holds the house and the
tools. Quackers (S440_P02, `s1-oldd`, vision 2) is built by a separate agent; this layout leaves the duck live and does not change it.

## Standing tools, 29 December 2026

The upright models belong to the original layout study. The playable farm uses
the separate [ground poses](../FieldTools/README.md) at S440_P21 and S440_P22.
Keep the two tines of the upright fork distinct from the three on the field fork.

All four tools share the installed 512 px `MI_S440_HandTools` maps. Each has
three hand-built meshes with the same base-centre pivot and two original UCX
hulls on LOD0. Check the fork tips, the scythe's raised spine and two grips,
the bent neck of the hoe and the shovel's dished blade and D grip. The screen
size thresholds are 0.15 and 0.075. Nanite stays off for these meshes.

From the Unreal project, with the assembled kit and hand tool material installed,
run the following to rebuild just the standing variants. The import leaves
textures, materials and world placement alone.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/finish_upright.py
DINK_440_UPRIGHT_ONLY=1 bash Scripts/import_stonebrook440.sh
python3 -I Scripts/tests/test_upright_tools.py
```

## Two-storey house, 28 December 2026

The fieldstone house appears on 440 and 500 and spans 586 and 618 in Kernsin. Frame 5 on 500 mirrors the doorway. The house mesh owns the casements, door and step. Its pivot, real-world scale and five hulls are unchanged.

### Finishes

The four tileable sets apply to both storeys and every instance. `Scripts/thatch_weathering.py` builds the same surfaces for the kit and the material-only refresh.

- Lay the [scanned thatch](../PhotorealPass/Structures/Sets/Thatch/set.json) over the 2 m courses at its 1.08 m scale. The shell UVs measure distance around the eaves and up the pitch. V equals 1 at the lip in Unreal. Keep the lower outer edge darker. The roof still casts a mapped shadow. Only this house opts out of contact shadows because grazing rays strike the same slope.
- Keep the fitted rubble and its original mortar joints. The [field boulder](../PhotorealPass/Structures/Sets/FieldBoulder/set.json) supplies smaller mineral flecks and surface relief.
- Follow the plank axis with the installed OakLonggrain2m maps on the lintels, doors and casement frames.
- The 48 cm glass repeat contains four diamonds across and three high. Vary the tilt of each pane separately and retain the flat lead strips.

### Shared entrance

The smaller second house once projected through the roof on 618. The drawing S586_P04 now points to S618_cottage2. Screen 618 supplies the mesh, clearance, doorway and yard. Preserve both source drawings, all fences and the original hardness. The visible wall is five pixels inside the south lip of the S618_P11 trigger. The stone projects 59 cm beyond that wall. In the capture the step ends within 3 cm of the trigger edge.

### Rebuild and check

Run in `DinkRemasterUE` with the 440 kit, Structures maps and shared oak installed. The first command rebuilds four materials without touching the mesh or textures. Omit the environment variable for the roof alone. The assembler updates just the shared building and its grass clearance.

```sh
DINK_440_HOUSE_SURFACES=1 bash Scripts/import_thatch_weathering.sh
python3 -I Scripts/assemble_structures.py --kernsin-house
python3 -m unittest discover -s Scripts/tests -p test_two_storey.py
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/two_storey.txt"
python3 -I Scripts/PhotorealQA/check_two_storey.py
```

Run the checker before the next capture replaces the log. Pass `--before` with an earlier capture directory to compare the player masks and blocker shapes on both screens. Inspect the eaves, ridge and chimney from the farm, the mirrored entrance on 500 and both views of Kernsin. The walk starts on 618 and must use S618_P11 into 130. The route returns to Stonebrook after the crossing.

## Tied straw, 28 December 2026

The three instances of `SM_HayBale_01` stand on two 36 cm high cores with the
third bale laid across one of them. The 46.069 cm overall height includes
loose stalks. Keep the upper instance at 36 cm. Both closed loops fit inside
the core height and the stalks that survive each transition retain their exact
bends. The stack uses the original mesh bounds, pivot and collision hull.

`MI_S440_FieldStraw` samples the installed [Structures Thatch maps](../PhotorealPass/Structures/Sets/Thatch/set.json)
at a finer scale for the cut straw. The [source ledger](../PhotorealPass/ThirdParty/downloads.csv)
credits Rob Tuytel and Dimitrios Savva for Poly Haven’s CC0 `thatch_roof_angled`.
UV0 follows the stalk direction. UV1.U controls brightness on folds, ties and tips.
Keep the authored normals on the tapered ends. The Blender validator measures
1,122 px/m on the unscaled 2K sheet against its 512 px/m target.

Run from the Unreal project with the Structures textures already installed.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/finish_straw.py
python3 -m unittest discover -s Scripts/tests -p 'test_yard_joinery.py'
DINK_440_STRAW_ONLY=1 Scripts/import_stonebrook440.sh
```

Use the farm capture below. Check the two loops and the compressed faces in
`bands.png`, then check the stack and the separate bale in `straw.png`.
The older `rebake_straw.py` only applies to the archived baked mesh.

## Trough and wheelbarrow, 28 December 2026

The trough has fitted boards, iron hoops folded over the rim and a separate
water surface 405 mm above the ground. The wheelbarrow rests on both feet
and a round iron tyre. The raked front clears the tyre by about 10.5 mm at
all three detail levels. Both props keep their original bounds, pivots,
collision hulls and map placement.

The two meshes share `MI_S440_WorkedOak` and `MI_S440_WornIron` in
`/Game/Dink/Materials/Stonebrook440`. The oak uses the installed
[OakLonggrain2m maps](../SharedMaterials/manifest.json) in
`/Game/Dink/Materials/Shared/Textures`. UV0 follows each board. The U component
of UV1 (`UVMask`) darkens handled wood, damp areas and cut ends in Unreal.
Keep lightmap generation off to preserve that channel. The exterior iron
samples the existing Stonebrook440 wrought iron maps. The trough uses
`/Game/Dink/Materials/Stonebrook440/MI_Fields_StreamWater`, a shallow water
variant of the field shader. The native material uses Single Layer Water.
The shared stream maps contribute surface colour, roughness and one long
wave. Two smaller ripples sample the existing environment water normal and
drift in different directions. They fade at the timber. Pixel normal offset
refraction distorts the boards beneath the surface. The basin floor lies
275.5 mm below the water. The GLB provides a static preview.

The trough uses three conventional mesh LODs because Single Layer Water
cannot render on Nanite in this engine. Keep the water chart aligned with
the inside rim on all three levels. The original UCX and placements are unchanged.

For the trough alone, use `-- --trough-only` on the Blender command below
and `DINK_440_WATER_ONLY=1 Scripts/import_stonebrook440.sh` after installing the
oak, iron, stream maps and `/Game/Dink/Textures/Environment/T_Env_WaterNormal`.
This updates only the trough mesh and the local water material. Run
`Scripts/PhotorealQA/check_stonebrook_surfaces.py` with the Unreal Python
commandlet to verify the saved material and its connections.

Run from the Unreal project after installing the Stonebrook440 house, shared
maps and field kit. The scoped import rebuilds two meshes and three material
graphs without reimporting the shared textures.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/finish_yard.py
python3 -m unittest discover -s Scripts/tests -p 'test_yard_joinery.py'
DINK_440_YARD_ONLY=1 Scripts/import_stonebrook440.sh
qa=Scripts/PhotorealQA
"$qa/run_capture.sh" "$PWD/$qa/stonebrook_farm.txt" -ForceRes
python3 -I "$qa/check_stonebrook_farm.py" Saved/StonebrookFarm --log Saved/PhotorealPass/lighting/tools/capture.log
```

Compare `basin.png` through `basin4.png` for movement against the dry rim.
Inspect `overhead.png` and `low.png` for gaps at the waterline. The close-up
check rejects a static surface and repeating bands in the water.
Use `cart.png`, `tray.png` and `wheel.png` for the legs, planks and axle.
Pass `--before` with the previous capture directory to check placements.

## Chopping block, 28 December 2026

The axe shares the loose felling axe's ash handle, leather binding and forged head.
The chopping round has a flared base, a chipped rim and twelve tapered cuts at close
range. The blade sits about 47 mm below the top. All three levels retain the original
bounds. The map placement and collision hull are unchanged.
Use the three authored LODs for this prop. The vegetation parent lacks Nanite
support and can show the default material in a cooked build if Nanite is enabled.

Run from the Unreal project after installing the loose tools and the vegetation kit.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/finish_block.py
python3 -m unittest discover -s Scripts/tests -p 'test_stonebrook_farm.py'
DINK_440_BLOCK_ONLY=1 Scripts/import_stonebrook440.sh
```

Check `chop.png`, `round.png` and `bit.png` on the farm route below. The block
uses the installed `MI_S440_HandTools`, `MI_Veg_Deadwood` and `MI_Veg_DeadwoodEnd`.
The [vegetation source records](../PhotorealPass/ThirdParty/downloads.csv) cover
Dimitrios Savva's pine bark from Poly Haven and TreeEnd003 from ambientCG, both CC0.
The GLB embeds the nine maps. The export manifest points to their library files.
Blender's kit validator assumes a single square sheet at the longest edge.
The farm test measures each slot using the dimensions of its actual maps.

## Firewood rack, 28 December 2026

The two stakes, both bearers and all 102 billets use the Vegetation kit's
[Deadwood and DeadwoodEnd](../PhotorealPass/Vegetation/manifest.json) maps.
`MI_S440_Cordwood` wraps bark around the arcs and exposes checked grain on the
riven faces. `MI_S440_CutEnds` centres rings on the pith of each round, half
or quarter. Three cells per piece on an 18 × 18 grid keep UV0 islands unique.
Both materials repeat the shared maps at that scale. Unreal reads the weathering
multiplier from UV1.U. The GLB embeds the six library PNGs and their UV scale.
The older individual bake and loose copies are historical.

The close mesh rolls the yard-facing rims and both ends of the rack poles.
The wall-facing caps stay flat. Simplification preserves the contact edges and
every axis extremum. Wood fills 76.1% of the opening at LOD0 and LOD1, and
73.6% at LOD2. The rack keeps its footprint, bearer heights and original UCX.

Run from the Unreal project with Blender and `uv` on PATH. The collection's
`rack_profiles` stores the original unexpanded prisms from the former
`rack_rest` attribute. `settle_firewood.py` solves from these same profiles
on each build. The scoped import requires the installed Vegetation textures.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/finish_firewood.py
python3 -m unittest discover -s Scripts/tests -p 'test_firewood.py'
DINK_440_WOODPILE_ONLY=1 Scripts/import_stonebrook440.sh
```

Inspect `logs.png` and `split.png` on the farm route below for gaps under logs,
intersecting cut ends and alignment with both posts.

## Runtime update, 20 December 2026

The two-storey house and yard props are installed through `Scripts/import_stonebrook440.sh`.
The live positions come from `Scripts/assemble_structures.py`. The original layout in this
directory remains a study. The scene uses the original map hardness.

The three bales share the Structures Thatch set. The woodpile and chopping round share Vegetation bark and cut wood.
The previous bale, trough and wheelbarrow bakes remain as source history.
The Blender file links the resulting images and retains the earlier procedural graphs.

The loose felling axe, hatchet and tongs use one 512 px BC/N/ORM sheet. The two
axes share the ash, leather and forged edge strips. The tongs use the same steel
with a separate rivet. The old individual bakes remain as source history.
To regenerate only these three tools from the assembled kit and its exports, run

```sh
python3 -I SourceAssets/Art/Stonebrook440/tool_surfaces.py
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/finish_tools.py
DINK_440_TOOLS_ONLY=1 Scripts/import_stonebrook440.sh
```

Run the following from the Unreal project to rebake the split logs and check the yard.
The bake accepts an optional destination directory after `--` for comparisons.

```sh
blender -b --factory-startup -t 6 --python-exit-code 1 -P SourceAssets/Art/Stonebrook440/rebake_timber.py
Scripts/import_stonebrook440.sh
Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/stonebrook_farm.txt"
python3 -I Scripts/PhotorealQA/check_stonebrook_farm.py
```

Check the long faces, cut ends, twine, bales in shade, scored elm, split logs,
iron bindings, oak tray and ripples on the trough. The three flat tools share
the house actor. Only their modules set `clear_grass`. Keep their original map
positions and inspect the tongs again after the return from 439. The colour
check is calibrated for the four fixed daylight close-ups. The pitchfork and
scythe here are live family actors. The leaning props in the original layout
study below are separate meshes. Check the shaft and blade in `rail.png`
and `scythe.png`. The 86 cm visual offset on S440_P22 avoids the stone at the
fence post. Its original sprite and the pitchfork remain in place.

All thirteen kit members pass source validation. The three loose tools and four standing variants have
zero warnings. Current warnings on other members and the rendered checks are
recorded in the [art review](../../../Docs/Verification/ArtReview_19Dec2026/README.md).

## What the original screen shows

The composite of tiles and placements from `tools/dinkex/out/screens/SCR_440.json` shows the following:

| Original | Placement | Treatment here |
|---|---|---|
| two-storey thatched cottage `home-04` (seq 63/4, split into P03 background + P11 live) | S440_P03, S440_P11 | `SM_House_Stonebrook_TwoStorey_01` |
| door art + warp door (`warp_map` 3) | S440_P04, S440_P06 | modelled recessed double door; `warp_overrides` row for P06 |
| two small lattice windows (`cabin-03`) | S440_P08, S440_P09 | leaded-glass windows on the east face, lower and upper (plus others) |
| leaning pitchfork, leaning long hook/scythe | S440_P21, S440_P22 (live, hard) | lean against the east wall in the study only |
| axe, tongs, hatchet on the ground | S440_P23/P24/P25 | replacements at the original pixels |
| two `bar-sh` barrels | S440_P14, S440_P15 | existing `SM_Barrel_Oak_01`, original pixels, scripts retained |
| rail fence ×5, oak, weeds, tall grass | P01/P16/P18-20, P12, weeds | existing StonebrookExterior fence/oak/grass, reused by path |
| two tile-painted low rocks (Low hardness) | tiles | existing fieldstone boulder, scaled |

The house sprite has two stacked fieldstone storeys. A thick, rounded thatch pent roof skirts the lower
storey, and the upper storey is set back under a domed hipped thatch roof. Dark joist ends sit under both
eaves, with a planked double door and small dark windows. The 3D version keeps all of these at real scale:

- Lower storey 11.0 × 8.5 m, coursed fieldstone rubble, quoined corners and a 0.62 m wall thickness.
- Pent roof eave at 3.15 m with a rolled lip about 0.5 m thick. The upper storey is 8.8 × 6.3 m, set
  0.3 m north. The hipped roof's eave is at 6.9 m and the block-cut ridge with hazel liggers is at about
  10.5 m. A stone chimney at the back reaches 11.5 m.
- A recessed (46 cm) ledged oak double door with strap hinges, a threshold and a step stone. The lower
  and upper windows are leaded diamond-quarry casements with oak frames, stone sills, oak lintels and
  limewashed reveals.
- Like the SCR_439 cottage, the house is axis-aligned with the door to the south (Blender -Y, Unreal +Y).
  The door face centre sits on the original warp trigger (`layout_checks_440.json`).

Material language matches the SCR_439 cottage: fieldstone, limewash, oak, thatch and iron. The limewash and
wrought-iron sets are the existing `MI_Stonebrook_Limewash` / `MI_Stonebrook_WroughtIron`, reused by
relative path. The existing fieldstone, oak and thatch textures are 1024 px value-noise maps without
recognisable stones or straw, so this kit authors higher-fidelity sets with similar mean colours instead:

- rubble (2.4 m tile, angular coursed stones with pinning stones, lime joints and crustose lichen)
- combed thatch (2.0 m tile, course butt bands aligned with the geometry steps)
- weathered exterior oak
- leaded glass

The rubble and thatch height maps (`*_H.png`, 16-bit) also displace the wall and roof geometry, so the
silhouette relief matches the texture.

## Props

The props use a base-centre pivot. The original yard study used Cycles
bakes of procedural node materials driven by per-part mesh attributes.
Each wooden part stores its own grain frame, so ring and fibre direction follow
the part, and log ends show rings, radial checks and a bark ring. Hand-polish masks make the handle grips
darker and glossier. Edge masks mark sharpened metal. Rust follows cavities, and convex edges wear bright.
The procedural `SRC_S440_*` materials stay in the .blend with fake users for re-baking.

| Asset | Class | Size m (x × y × z) | LOD0 / LOD1 / LOD2 tris | UCX | Origin |
|---|---|---|---|---|---|
| `SM_House_Stonebrook_TwoStorey_01` | building | 13.27 × 10.78 × 11.61 | 143396 / 71697 / 35847 | 5 | house |
| `SM_Pitchfork_Ash_01` | prop | 0.19 × 0.08 × 1.66 | 2012 / 892 / 436 | 2 | layout study |
| `SM_Scythe_Ash_01` | prop | 0.81 × 0.24 × 1.56 | 2892 / 1376 / 812 | 2 | layout study |
| `SM_Hoe_Ash_01` | prop | 0.17 × 0.18 × 1.43 | 1976 / 886 / 476 | 2 | layout study |
| `SM_Shovel_Ash_01` | prop | 0.28 × 0.06 × 1.08 | 2804 / 1304 / 616 | 2 | layout study |
| `SM_Axe_Felling_01` | prop | 0.87 × 0.24 × 0.04 | 2308 / 1188 / 568 | 2 | S440_P23 |
| `SM_Hatchet_01` | prop_small | 0.41 × 0.17 × 0.04 | 1472 / 784 / 396 | 1 | S440_P25 |
| `SM_Tongs_Iron_01` | prop_small | 0.45 × 0.07 × 0.02 | 1368 / 680 / 420 | 1 | S440_P24 |
| `SM_ChoppingBlock_Axe_01` | prop | 0.92 × 0.58 × 0.85 | 3960 / 1830 / 766 | 1 | new dressing |
| `SM_Wheelbarrow_Oak_01` | prop | 0.65 × 1.69 × 0.77 | 5268 / 3356 / 1328 | 3 | new dressing |
| `SM_HayBale_01` | prop | 1.12 × 0.69 × 0.46 | 5806 / 3534 / 2008 | 1 | new dressing |
| `SM_WaterTrough_Oak_01` | prop | 1.50 × 0.66 × 0.50 | 2576 / 1456 / 384 | 1 | new dressing |
| `SM_Woodpile_Split_01` | prop | 2.20 × 0.47 × 1.12 | 5998 / 3804 / 2780 | 1 | new dressing |

## Files

- `make_textures_440.py`: host Python (numpy + Pillow); writes the tiling building PBR sets, seed 440.
- `build_440.py` (+ `lib440.py`, `mat440.py`, `house440.py`, `props440.py`): Blender. Builds every
  asset, bakes the props, makes 3 LODs with the companion `make_lods`, saves `KIT_Stonebrook440.blend`
  and writes `art_manifest.json`.
- `export_lods_440.py`: writes one FBX per LOD under `Export/LODs/`, because Unreal does not read the
  companion exporter's sibling LODs as a chain. It uses the companion `export_fbx`
  (`FBX_SCALE_ALL`, `apply_unit_scale=True`), parses every file for UnitScaleFactor 100 and zero-length
  normals, and writes `fbx_lod_export.json`.
- `Export/Game/...`, `Export/manifest.json`: output of `dink.py export_ue` (FBX with sibling LODs + GLB).
- `make_layout_440.py` writes three files:
  - `layout_440.json`: draft placement in original map pixels, same schema as
    `StonebrookExterior/exterior_layout.json`.
  - `runtime_manifest_440_draft.json`: the world_cm/offset_cm values the existing importer would publish.
  - `layout_checks_440.json`: checks against the original hardness and trigger.
- `render_previews.py` + `layout_preview.py`: Blender previews (below).
- `validation.json`: `dink.py validate` report. `ledger_rows_proposed.csv`: proposed rows with SHA-256.

Rebuild (from this directory):

```sh
python3 make_textures_440.py
blender -b --factory-startup -t 3 -P build_440.py              # ~13 min, mostly baking
python3 ../../../../tools/blender/dink.py validate --blend KIT_Stonebrook440.blend --report validation.json
python3 ../../../../tools/blender/dink.py export_ue --blend KIT_Stonebrook440.blend --out Export --formats fbx,gltf --source-root ..
blender -b --factory-startup -t 3 -P export_lods_440.py
python3 -I tool_surfaces.py
blender -b --factory-startup -t 3 --python-exit-code 1 -P finish_tools.py
python3 make_layout_440.py
for m in house props closeup layout; do blender -b --factory-startup -t 3 -P render_previews.py -- $m; done
python3 make_ledger_rows.py
```

## Original layout study and collision proposal

The original house hardness is a tile outline of the projected roof, roughly 25 × 20 m and hollow inside.
As on screen 439, the layout asks for `authored_collision_screens: [440]`, so the house blocks with its
own walls. Its UCX boxes keep the 46 cm door recess open, so the P06 trigger stays reachable. The band
between the stone footprint and the old roof outline becomes walkable yard under the eaves. The fence,
oak, boulders, barrels, tools and new dressing collide. Grass does not.

Leaning tools use full Unreal rotators, computed against `FRotationMatrix` and checked by round trip in
`make_layout_440.py`. `preview_layout.png` places every row with the same bilinear transform, FBX Y
mirror and rotator maths as the runtime.

The importer (`Scripts/import_stonebrook_art.py`) hard-codes its `warp_overrides` per screen. Screen 440
needs the row given here before this layout can be published.

## Original layout study checks

Verified in Blender only:
- The validator passes with 0 errors.
- Every LOD FBX has UnitScaleFactor 100 and zero zero-length normals.
- Dimensions are recorded in the manifest.
- The door centre lies inside the original trigger rect.

Not verified: Unreal import, Nanite/LOD behaviour, material bridge settings, Lumen, actual walking,
camera occlusion by the deep eaves, and rendered gameplay screenshots.

## Historical validation before the tool refit

- `dink.py validate` (after pass 2): 13 assets, 13 passed, **0 errors**. The 62 warnings break down as follows:
  - 54 `NAME_TEXTURE`: the validator reads the `.png` in Blender image names. The same applies to the existing kits.
  - 3 `NON_MANIFOLD` (building, allowed): open wall skins behind the quoins.
  - 1 `TRIS_OVER_TARGET`: the house has 145k LOD0 triangles against a 60k target; the hard limit is 200k.
  - 2 `TEXEL_DENSITY`: the shovel and axe exceed the 1024 px/m band, which is harmless.
  - 1 `COLLISION_BOUNDS`: the wheelbarrow hull is 7 cm beyond the mesh.
  - 1 `LOD_BOUNDS`: hay bale LOD2 dropped loose stalks.
- `dink.py export_ue`: all 13 assets exported to FBX + GLB (`Export/manifest.json`).
- `fbx_lod_export.json`: 39 per-LOD FBX files, all UnitScaleFactor 100, 0 zero-length normals.
- `cleanup_440.py` removed folded back-to-back face pairs from decimated LODs (bale LOD1/2, house LOD2),
  which otherwise exported cancelling normals.
- `layout_checks_440.json`: the door centre (312.5, 290) lies inside the original S440_P06 stamp
  [295, 263, 330, 293]. 23 % of the new stone footprint overlaps original solid/sprite/warp pixels,
  because the original house hardness is a hollow outline, not a filled area.

## Realism pass 2 (owner-approved refinement)

1. **Hay bale.** The original baked version used 12,912 triangles, including
   110 loose stalks. The tied straw pass above supersedes that mesh.
2. **Bark and end grain** (`mat440.wood_material`):
   - **Bark:** interlacing vertical furrows from two scales of ridged noise along the grain, cross-checks
     splitting the plates into irregular blocks, per-plate tone, moss in crevices, crustose grey-green
     lichen and rare orange lichen on the plates.
   - **End grain:** uneven ring widths, a sapwood/heartwood split, and tapered radial drying checks that
     widen toward the bark.
   - **Axe marks:** four sets of short criss-cross cuts on the chopping-block top (`chop` face attribute),
     with a worn, lighter cutting surface.
3. **Thatch:**
   - The strand coordinate is now taken per ring vertex from the eave ring, so strands fan smoothly round
     the hips with no projection seam. Displacement samples the same coordinate.
   - The hip "spikes" were actually corner quoins and buried wall tops poking through the rounded thatch
     corners. Quoins now stop below the roofs (lower storey 2.95 m, upper 4.7 to 6.5 m), and the wall skins
     drop their buried tops by up to 0.9 m near each corner.
   - The course sawtooth was halved and the butt bands toned down. Strand streaks are longer.
4. **Stone walls:**
   - The rubble generator now mixes angular blocks, water-rounded cobbles, bedded slabs, wedges, split
     pairs and stacked pairs.
   - The wall material is a stacked 2.4 × 4.8 m set (2048 × 4096 px) mapped by absolute height. Its lower
     copy carries:
     - damp darkening up to about 0.5 m and a fainter one to 1 m;
     - green algae in the bottom ~40 cm and moss in the low joints;
     - rain splash-back speckle up to about 0.8 m.
   - The upper storey and chimney sample only the clean copy. Quoins and sills map into the clean copy.
5. **Leaning tools:** `make_layout_440.py` now runs a real contact test:
   - `build_440.py` exports each tool's convex-hull vertices (`hull_points_m`) and the measured
     displacement of the east wall skin (`east_wall_relief`, 25 cm cells).
   - Every hull vertex is transformed with the Unreal rotator, and the tool slides until its first vertex
     touches the displaced stone surface.
   - Results are in `layout_checks_440.json` → `leaning_tool_contact`: minimum gap 0.0 cm for all four
     tools, contact at 1.03 to 1.45 m, feet 0.24 to 0.30 m from the wall.
   - The scythe was turned so its blade runs along the wall; it previously stood 1 m off.

`preview_detail.png` is the bale/block/woodpile close-up. `preview_eastwall_tools.png` shows the laid-out
east wall: tools in contact and the grime band.

`merge_assets_440.py` replaces single collections in the kit after a `build_440.py -- --only` build, so one
prop can be re-baked without the ~25 min full build. The full build reproduces everything from scratch.

## Honest quality notes

- The grime band is a texture gradient. It reads at the wall foot, but there is no geometric soil contact.
  The meadow meets the wall at a straight line.
- The thatch is seamless now, but at close range it still shows faint horizontal course banding. The strands
  converge strongly near the top of the hips, so the texture looks compressed there.
- One quoin face per corner maps onto a wedge-shaped stone from the atlas, which looks odd at ground level.
- The three bales share one mesh. Their larger surface details repeat at identical viewing angles.
- The bark is now furrowed and irregular. The firewood end grain is plausible but uniformly pale across
  pieces.
- Tool handles are clean ash with grip polish; the iron is dark forged steel with cavity rust.
- Leaning-tool contact uses the wall skin's stone displacement on a 25 cm grid. It does not account for
  texture-only normal detail, and the ground is treated as flat (z = 0).
- Preview lighting is a Blender sky and sun on a dark meadow, not Lumen.
