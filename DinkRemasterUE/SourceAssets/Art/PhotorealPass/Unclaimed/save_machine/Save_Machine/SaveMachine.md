# Save machine

Sequence 449 in `bin/dink/dink.ini` plays pictures 1, 2, 3, 4, 5, 4,
3 and 2 at 135 ms per picture. The wooden spokes stay dark. The inside
of each curled iron strap and the band below the rim turn red and cool
again. The material samples world time once per frame and repeats after
1.08 seconds. Entering a screen can catch the machine partway through
its cycle.

The machine uses one draw section per detail level. The original
`SM_Save_Machine_PR.blend` supplies the collision hull. Its three baked
maps supply the oak and stone surfaces. The finishing script builds
the visible geometry, chooses UV patches inside that sheet and exports
three mesh levels plus the untouched UCX hull. Vertex red drives the
pulse. Green and blue control iron and brass. Alpha adjusts tone.
The innermost rails and the straps remain visible through the open base.

## Rebuild

From the Unreal project directory, with the Unclaimed kit installed, run

```sh
kit=SourceAssets/Art/PhotorealPass/Unclaimed
blender -b --factory-startup --python-exit-code 1 -P "$kit/tools/finish_machine.py"
DINK_KIT=Unclaimed DINK_KIT_FOLDER=Unclaimed DINK_KIT_SAVE_MACHINE=1 \
    bash Scripts/import_town_exteriors.sh
python3 -m unittest discover -s Scripts/tests -p test_save_machine.py
```

This updates the save machine entries in both manifests. Run the finish
after rebuilding the original bake or replacing the base blend. The
scoped import reuses the installed texture assets, builds a separate
parent for the pulsing inlay, updates the instance and installs the FBX.
It does not rebuild the other Unclaimed materials.

## Review

```sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/save_machine.txt" -ForceRes
python3 -I "$qa/check_save_machine.py" Saved/SaveMachine
```

Inspect the indoor and outdoor pulse frames on screens 37 and 408.
Check the silhouette at all ten sites, especially below the trees on
768, and the two forced detail levels. The route invokes the original
savebot talk procedure on S408_P25 and selects the second option to
leave without writing a save. This tests the menu and origin binding.
It does not test player input or writing to a slot.
