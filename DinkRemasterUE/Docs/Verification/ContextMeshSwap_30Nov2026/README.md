# A207: the render-only context manifests run the photoreal mesh swap (presentation only)

Branch `fix/a207-context-swap` (wiring-2 30 Nov 2026, finished by wiring-3 12 Dec 2026).

`01_vista_before_after.jpg`: screen 1 (Dink's house) and the Stonebrook vista around it, the same eight views both times:
left = master cf691e5ea (copy Saved/WiringM, 30 Nov), right = this branch on master 085741cb7 (copy Saved/WiringA207,
12 Dec). Rendered through `unreal_turn.sh` with `Scripts/PhotorealQA/run_capture.sh`. Views: start, door south, west window,
east (floor), overview south and west, overhead, outside the door.

What changed: the vista's oaks, pines, field boulders and split-rail fence draw the photoreal meshes that `environment.json`
`mesh_swaps` gives authored screens (log: `render-only context of screen 1: 292 of 359 elements show photoreal meshes`).
The two old vista cottages stay (`mesh_swap_only_tag`). Nothing stops the player: no blocker, no collision (test
`Dink.Art.Context.MeshSwapPresentationOnly`).

Frames for Fable (art judgement not made here): the grass tufts of the vista read much sparser after the swap (the
photoreal meadow grass at the element's 0.7 placement scale is smaller than the old tuft card), and the tall clumps by the
fence outside the door are gone; the trees now differ in species and size from the 1997-scaled old ones (the oaks fuller,
the pines bushier). Whether the vista grass needs its own scale is a look decision.
