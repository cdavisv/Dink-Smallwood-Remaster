# Sequence 178 gold pickups

The single, spill and heap share the 512 px base colour, normal and packed ORM maps from the single struck sun coin in `gold_coin/Gold_Coin`. The single coin owns the stamp source. The Blender script builds the other two models directly. It reads the single coin manifest and does not rebake the maps.

The heap uses 23 grounded stacks or loose pieces and two offset top pieces. A stack has one closed shell with a stamped cap. The edge shader draws each layer and fades the grooves at distance. The small spill uses eleven closed bevelled discs, including a pair and a stack of three. UV0 holds the faces and metal sample. On the rim, UV1 runs from 2 to 3 around the circumference and spans one unit vertically per coin. Keep this channel intact on import.

The number of visible layers is decorative. The original scripts determine rewards. Only the visual mesh tilts with the terrain. The actor, trigger, placement and script stay in their original coordinate system.

## Rebuild from DinkRemasterUE

Run with the existing single coin maps already installed. Use the project Unreal queue for the import and capture when working on a shared workstation.

```sh
kit=SourceAssets/Art/PhotorealPass/Unclaimed
blender -b --factory-startup --python-exit-code 1 -P "$kit/tools/finish_coins.py"
DINK_KIT=Unclaimed DINK_KIT_FOLDER=Unclaimed DINK_KIT_COIN_HEAPS=1 bash Scripts/import_town_exteriors.sh
python3 -m unittest discover -s Scripts/tests -p test_coin_heaps.py
bash Scripts/test.sh 'Dink.Movement.Landforms.VisualOnly+Dink.Art.Family.PickupShrink+Dink.Gameplay.Touch.GoldAndHeart'
qa=Scripts/PhotorealQA
mkdir -p Saved/CoinHeaps
bash "$qa/run_capture.sh" "$PWD/$qa/coin_heaps.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_coin_heaps.py" Saved/CoinHeaps
```

Review the sand contact in `rim` and the grass contact in `low`. Look for stamped faces in `over` and `scatter`, then check readability at play distance. The route calls the original touch scripts directly. It checks which objects disappear and how much gold is awarded. Walking into the pickups and saving the result require separate gameplay checks.
