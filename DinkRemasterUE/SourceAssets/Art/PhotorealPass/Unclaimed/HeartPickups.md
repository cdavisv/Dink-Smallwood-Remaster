# Heart pickups

Sequences 52, 53 and 54 use the original full heal, permanent maximum life bonus and small heal scripts. Both sizes of ruby use the same model and material. Gold retains its own cast-metal bake. The two material instances share `M_Struct_Baked_HeartPulse`. The meshes, pivots, existing maps and footprint fit stay fixed.

## Motion

The heart sheets in `bin/dink/graphics/bonuses/heart/dir.ff` contain five poses. The reverse entries in `bin/dink/dink.ini` make the loop 1, 2, 3, 4, 5, 4, 3, 2 at 75 ms per frame. The shader interpolates over this 0.60 second cycle in game time. Pausing the world stops the effect.

| Original full-size frame | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|
| Coloured width in pixels | 27 | 28 | 30 | 32 | 34 |
| Coloured height in pixels | 20 | 19 | 19 | 18 | 18 |
| Top of colour in pixels | 0 | 2 | 3 | 5 | 6 |

The measurements omit the dithered shadow. Unreal casts a shadow from the moving mesh. The vertical scale accounts for the angled game camera and the depth of the lobes. The widest pose fits the original mesh bounds. The rise is relative to each object's radius, so the small heart travels about half as far. A warm reflection inside the surface follows the same cycle. The ruby simulates internal light on an opaque surface.

The idle effect is visual. It moves vertices relative to the centre of the rendered heart and leaves the actor, collision and script coordinates alone. The material clock is shared, so the hearts in the same room beat together.

On touch, brain 12 changes the size of each pickup. The presentation reads the new size relative to the first and scales the tagged visual around its bottom centre. This also handles the gold heart’s growth to 500 percent. Spawned hearts continue to use the existing sprite scale path. The route audits each placed mesh during collection, then checks that only the collected heart disappears.

## Import and verify from DinkRemasterUE

The import uses the installed BC, normal and ORM textures. Select only one group per run. Use the project Unreal queue on a shared workstation.

```sh
DINK_KIT=Unclaimed DINK_KIT_FOLDER=Unclaimed DINK_KIT_HEARTS=1 bash Scripts/import_town_exteriors.sh
python3 -m unittest discover -s Scripts/tests -p test_heart_pickups.py
bash Scripts/test.sh 'Dink.Art.Family.PickupShrink+Dink.Gameplay.Touch.GoldAndHeart'
qa=Scripts/PhotorealQA
mkdir -p Saved/HeartPickups
bash "$qa/run_capture.sh" "$PWD/$qa/heart_pickups.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_heart_pickups.py" Saved/HeartPickups
```

Review the calibrated views on 101, 106 and 190 for the width change and the gap below the point. Check the other gold hearts in daylight, on sand, and among tall grass. The route invokes the touch scripts on 101, 106 and 190. It also breaks the barrel on 60, bombs the slab on 535 and walks to its reward. The last pickup should take maximum life from 999 to 1009 once.
