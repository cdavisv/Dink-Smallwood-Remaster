# Photoreal pass: capture and calibration tools

Review tools of the photoreal art pass (see `SourceAssets/Art/PhotorealPass/IMPORT.md`). They render offscreen
(no display, no input) and write captures below the ignored `Saved/` directory. All paths are derived
from this folder, so they run from any checkout. `UE_ROOT` names the engine (default `~/UnrealEngine/UE_5.8.4`).

- `run_capture.sh <ABSOLUTE script> [engine args]`: runs one capture script (`dink.CaptureScript`: `wait`, `shot`,
  `fps` lines and console commands). In the scripts kept here `<PROJECT>` stands for the `DinkRemasterUE` folder.
- `story_pictures.sh <chapter...>`: plays story chapters with the probe and keeps a picture of every beat and every five
  story seconds in `Saved/StoryPictures/`, to look through the whole game by eye.
- `round.sh <name> [--extra]`: the fixed review cameras into `Saved/PhotorealPass/lighting/<name>/` and a sheet.
- `cal.sh <tag> [--only ...] [--var name='cmd;cmd']` + `cal_compare.py <tag>`: foliage calibration against the
  Cycles review renders; `cal2_script.py`, `cal2_compare.py`, `cal2_patches.json`: structures.
- `pick6.py <out dir> <prefix> [name parts]`: a capture script from the camera blocks of `ingame5a.txt` / `ingame5b.txt`.
- `make_script.py`, `indoor_script.py`, `cal_script.py`: script generators; `*_sheet.py`, `contact_sheet.py`,
  `montage.py`: contact sheets (need Pillow; `cal*_compare.py` also numpy).
- `*.txt`: the capture scripts of the integration rounds as they were run (`ingame6a/b/c.txt` is the final set).

## Dungeon wall torches

Follow the [shield and flame rebuild](../../SourceAssets/Art/PhotorealPass/Props/TorchIron/README.md)
before changing the torch mesh or material. Run from the project root in
a rebuilt editor. Check the log before capturing another route.

```bash
qa=Scripts/PhotorealQA
bash Scripts/check_torch_iron.sh
python3 -m unittest discover -s Scripts/tests -p test_wall_torch.py
bash "$qa/run_capture.sh" "$PWD/$qa/wall_torch.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_wall_torch.py" Saved/Sconce Saved/PhotorealPass/lighting/tools/capture.log
```

The 1997 placement ID still selects the fixture. The art family records the middle
tile of each span. For shared walls, the torch follows the visible copy.
Each row of `indoor.props.wall_torch.wall_seats` gives the plate centre in local
Unreal XY centimetres and the outward yaw in degrees. The height is `mount_cm`.
Straight runs have two faces. The four curved tiles have one inside face each.
The coordinates follow the stone at bracket height, below the projecting coping.
The contact test samples nine points on the iron foot at both mesh detail levels.

Check the gap in profile at S073_P06, the bends in rooms 73, 74 and 202 and
the short block at S138_P06. Four offsets select real neighbouring seats
within 20 cm of their target. S170_P05 shares a span with S169_P02, S579_P18
meets a cross wall, and the closing walls stand in front of S577_P03 and
S610_P07. Review these four from inside the room. Scene audits count props
just past the edge and lights only inside, so match them across the full route.
The 18 rooms include the unlit control in 609. Each torch should have one
camera-facing flame, one room light and a short reflection on the ironwork.
Check the three forced mesh levels and all nine close-ups of S073_P06.
The last stop, room 38, must retain two crossed planes per lantern.

## Hanging lanterns

Run from the project root in a rebuilt editor. This surveys the ordinary interiors
and every authored cave lantern room. Inspect the ceiling joints in rooms 38, 70
and 260, the chains in 229 and the direct cave mounts in 98.

```bash
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/lantern_iron.txt" -ForceRes
python3 -I "$qa/check_lantern_scene.py" Saved/LanternIron
```

## Brick hearths

Capture rooms 38, 129 and 163 from the project root. Check the cold interiors for
stray firelight and the lit hearth for flame clearance below the arch. The route
includes three forced detail levels in the small and large rooms.

```bash
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/brick_hearth.txt" -ForceRes
python3 -I "$qa/check_brick_hearth_scene.py" Saved/BrickHearth
```

## Starting house

Run from `DinkRemasterUE` on a freshly built editor with Pillow installed. Use the default
1280 × 720 view. Run each check before starting another capture because the log is shared.

```bash
qa=Scripts/PhotorealQA
"$qa/run_capture.sh" "$PWD/$qa/cottage_hearth.txt" -ForceRes
python3 -I "$qa/check_cottage_hearth.py" Saved/CottageHearth
"$qa/run_capture.sh" "$PWD/$qa/cottage_fire.txt" -ForceRes
python3 -I "$qa/check_cottage_fire.py" Saved/CottageFire
"$qa/run_capture.sh" "$PWD/$qa/ash_floor.txt" -ForceRes
python3 -I "$qa/check_ash_floor.py" Saved/AshFloor
"$qa/run_capture.sh" "$PWD/$qa/cottage_meal.txt" -ForceRes
python3 -I "$qa/check_cottage_meal.py" Saved/CottageMeal Saved/PhotorealPass/lighting/tools/capture.log
```

For the [oak and ash review](../../SourceAssets/Art/CottageDebris/README.md),
compare east0–2 and west0–2 in Saved/AshFloor. Check ash2 at full resolution
for fine deposits, visible seams and wood grain. The route cycles the room
through the fire, resets it and returns from the yard to the burnt state.

At the front door on screen 439, compare across0–2 and lip0–2 for grass
through the stone, floating corners and the spread of ash from the doorway.
Compare top0–2 with middle and far. All eight stones should keep their places.
The exposed faces should darken in the aftermath and recover when the vision
resets. See the [home builder](../../SourceAssets/Art/PhotorealPass/Structures/VillageThatch.md#front-path-on-screen-439).

Look at bed0, bed1, bed2 and mantelEdge in Saved/CottageFire. Dink and the table
should stay visible as the camera passes the fireplace. The checker compares the
play camera with the front of S001_P19 across all three story states. The optional
replacement field `camera_box_cm` gives the center and half extents in mesh space.
The shelf runs out past the walking hulls, so its box blocks only the camera.
Run `Dink.Art.Navigation.ReplacementCameraBox` after changes to this binding.

Compare the three holder frames for changes in the outline of the foot and pan.
Check the pool and back views for gaps between the hanging drops and wax wall.
The mantel side view shows the same material away from the table light.

Compare fuel, fuelMiddle and fuelFar for pale slivers of wood. In ash and grate,
check the contact of the original coals with the ash between the bars. Only the
cracks in the char should glow. Inspect the upper return and both inner corners
from the firebox and oblique cameras.

The fireplace views use the original S001_P19 placement. Check the roof around the flue
in both directions and look for a gap above the last straight brick course. The mantel
candle stays unlit. The table views use S001_P22. Check that one flame meets the bent wick
from both sides and that the whole pie dish sits on the boards. The final walk approaches
the dish from the north. The original S001_P51 pickup should disappear and heal Dink
from 5 to 8, leaving the light and furniture in place. Inspect the woven top at all
three detail levels and both castle counters after pickup. The castle pies are instances
of the same [bakery mesh](../../SourceAssets/Art/Stonebrook/Refinements/Bakery/README.md).

### Window and door views

Run from `DinkRemasterUE`. The vista builder defaults to the original Blender layout.
Use `--runtime` to check the current room scale and the two fieldstone cottages.

```bash
qa=Scripts/PhotorealQA
python3 -I Scripts/build_vista_context.py --runtime --output Content/Dink/Data/Art/stonebrook_vista_v4.json --check
"$qa/run_capture.sh" "$PWD/$qa/cottage_vista.txt" -ForceRes
python3 -I "$qa/check_cottage_vista.py" Saved/CottageVista
```

Inspect the shutters and eaves through the windows and door. Check the stone steps
against the ground in both outside views. The route cycles the playable cottage
on screen 439 through its intact, burning and burnt states. Compare `entry.png`
with `returned.png` to confirm the neighbouring cottage still looks intact.

### Village wells

Use [the well export and review steps](../../SourceAssets/Art/PhotorealPass/Structures/VillageWell.md) for the five sequence 186 sites. The [route](wells.txt) includes close views of the drum, handle and shaft on screen 408.

### Save machine

The [save machine route](save_machine.txt) visits all ten sites and cancels the save dialogue in Stonebrook. See [export and review](../../SourceAssets/Art/PhotorealPass/Unclaimed/save_machine/Save_Machine/SaveMachine.md) for the pulse checks.

### Gold pickups

The [gold route](coin_heaps.txt) checks all four sequence 178 screens, including the beach and grass slopes. See [coin export and review](../../SourceAssets/Art/PhotorealPass/Unclaimed/CoinHeaps.md) for the material and pickup tests.

### Potion flasks

The [potion route](potion_flasks.txt) covers 35 flasks across 21 screens. Compare the cave and daylight colours, then check each reward. See the [shared glass material and pickup checks](../../SourceAssets/Art/PhotorealPass/Props/Potion_Flask/README.md).

### Heart pickups

The [heart route](heart_pickups.txt) covers the fifteen placements, two spawned pickups, and four rewards. See [heartbeat timing and verification](../../SourceAssets/Art/PhotorealPass/Unclaimed/HeartPickups.md) for the motion and reward checks.

## Thorn hedges

Follow the [bramble rebuild and checks](../../SourceAssets/Art/PhotorealPass/Vegetation/Brambles.md) when changing the two sequence 90 hedges. The export check measures coverage at all three detail levels. The 17-view route checks placement on four screens and walks into the damaging hedge on screen 58.

## Surf clam clusters

See the [surf clam rebuild and inspection](../../SourceAssets/Art/PhotorealPass/Terrain/SurfClams.md) for the two beach frames in sequence 92. The short route checks the lip, shell bed and open cups. The extended survey visits every screen with a clam placement.

### Beach and path stones

Use [the pebble bed route](pebble_beds.txt) and [export and capture checks](check_pebble_beds.py) for sequences 92 and 97. See [rebuild and review](../../SourceAssets/Art/PhotorealPass/Terrain/PebbleBeds.md) for the seven active clusters.

### Sea stars and the hidden heart

Use [the 28-view route](sea_stars.txt) and [export and placement checks](check_sea_stars.py) for the two poses of sequence 92 frame 1. The [rebuild notes](../../SourceAssets/Art/PhotorealPass/Terrain/SeaStars.md) include the bomb reveal on 481.
