# Iron-bound treasure chests

All 18 placements use the Props chest when closed. The five FableF lid poses keep its UVs and normal and ORM maps. Their colour map darkens only the interior. In the original pictures the three iron bands stand out from the reddish wood even at play size. The shared `M_Struct_Baked_ChestIron` parent uses the metallic channel to restore steel reflections on the bands, corner plates and handle. The rougher oxidised patches retain their colour. There are no additional texture samples or lights.

The Props publisher assigns `chest_iron` to the integration row for `MI_Chest_Small`. The imported surface remains opaque. The FableF pose builder writes the same kind for `MI_Chest_Small_Open`. Rebuild the FableF kit manifest after changing the individual pose manifests. Keep the existing hinge and `stands_as` bindings, including for scripts that play another sequence on hit.

## Material refresh

Use the installed maps. Import Props first because FableF references its parent and two textures. From the UE project directory run

```bash
coord=Saved/Gate2Coord/unreal_turn.sh
python3 -I SourceAssets/Art/PhotorealPass/FableF/tools/make_kit_manifest.py --check
for kit in Props FableF; do
    DINK_GPU=0 DINK_KIT="$kit" DINK_KIT_FOLDER="$kit" DINK_KIT_CHESTS=1 \
        "$coord" bash Scripts/import_town_exteriors.sh || break
done
```

Each report should show one material and zero modules. Use the full kit imports when installing new texture sources.

## In-game review

```bash
qa=Scripts/PhotorealQA
out=$(mktemp -d "$PWD/Saved/Chests-XXXXXX")
sed "s|<PROJECT>/Saved/Chests|$out|g" "$qa/treasure_chests.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 "$qa/check_treasure_chests.py" "$out" Saved/PhotorealPass/lighting/tools/capture.log
python3 -m unittest discover -s Scripts/tests -p 'test_*chest*.py'
```

Run the checker before another capture replaces the log. Review the roadside rivets on 536, the handle in grass on 395 and the front under tree shadows on 284. The last hit should yield a gold heart and the other two should yield cycling megapotions. The survey then visits every placement with screen scripts off and records two views per site. A wide view can include foreground obstructions. Check the close view and the corresponding scene audit together.
