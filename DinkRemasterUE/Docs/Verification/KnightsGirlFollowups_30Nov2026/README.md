# Knights first pass, the girl's fists and bouquet, the soldier seen in the game (30 Nov 2026, art-people-10, Fable 5.2)

Art only, no C++. Art by art-people-10 (Fable 5.2, 30 Nov); the mechanical finish (rebase, re-import, gates, frames) by
art-finish-2 (Opus, 12 Dec) on copy `Saved/Fin2People` = master 085741cb7 + this change. The art waits for the Fable
reviewer: the frames below are for that review, not a verdict. The commit was rebased afterwards onto master 844d17fff
(#280, #281, #282: C++ and the stair material; no file in common with this change).

## What changed
1. **The knights** (`Unclaimed/tools/build_knight.py`, one source for all four colours; pictures 271-309, 712-748).
   - Plates: rolled lips on every limb plate, the fauld lames, the tassets, the bevor, the gorget and the helm's rim; a brow
     band, liner rivets and visor pivots on the helm; rivets on the pauldron lames, the fauld and the tassets.
   - Straps: a leather strap with a plate buckle over each shoulder, on the backs of the upper arm, forearm, thigh and
     greave, and two on each tasset.
   - Weapon: the 1997 pole axe (two flaring bits left and right of the haft, a short top spike, an iron shoe with a point
     at the butt) in grey steel with ground bits, in place of the one-sided halberd. `build_tools.iron_mat` takes a centre
     for its ground band. `npc_port.py` keeps the shoe on the pole.
   - The silver knight (S408_P04 and his twins): dark steel instead of polished aluminium. `npc_variants.py
     silver_knight()` writes his own colour map (the blue paint turned to a dark neutral steel) and his own ORM map (the
     roughness raised, so the harness mirrors less of the blue sky); the tint of 2.5 is gone.
   - Source LOD0 19,306 triangles; ported `SK_Knight_Photoreal` 21,086 / 11,432 / 6,606 / 4,096.
2. **The girl** (follow-ups of #271's review).
   - Black shards in the bouquet: the unbaked texels of the source atlas were black in the NORMAL map too; they are flat
     now, and the stems and leaves lie on one clean green patch (`girl_build.py gear`, `STEM_UV`).
   - Bouquet loose of her fist: `girl_props.py fist()` curls the four fingers of both hands in the mesh and binds them to
     the hand bone, the stems and the basket's handle lie in the hollow of the fist.
   - 2 % over the budget: the dress of LOD0 gives up the triangles the two pieces add: LOD0 34,880 (was 35,672).
3. **The soldier** of SCR_410 (S410_P07, vision 1): no change, but SEEN IN THE GAME for the first time with
   `dink.Vision 410 1` (sheet 04): #271's dark blue neck cloth and dark hair.

## Sheets (frames for the Fable reviewer)
- `01_knight_1997_blender.jpg` (by the author, 30 Nov) 1997 pictures, master's source, this pass in Blender (Cycles).
- `02_game_knights.jpg` (12 Dec, copy Fin2People) 1997 knight pictures; master's frames (t4b); the silver knight of SCR_408
  (S408_P04) from eight sides, helm, chest, legs, axe; the blue knights of the castle hall (S070_P13); the red knights of
  the robbery of SCR_374 (`dink.Vision 374 1`, S374_P03/P04) beside master's frames of the same spot; play cameras.
- `03_game_soldier_girl.jpg` (12 Dec) 1997 pictures; master's frames (t4b); the soldier of SCR_410 (vision 1) whole and
  head from eight sides; the girl of SCR_126 whole and her hands from eight sides, master's hands above; play cameras.
- `capture_F2.txt`, `capture_F2r.txt` the capture scripts (paths shortened to `<copy>/`).

## Proven (12 Dec, copy `Saved/Fin2People` = master 085741cb7 + this change, clean build)
- Editor build 0 warnings; NPC import (`DINK_PHOTOREAL_ONLY=npcs Scripts/import_photoreal_art.sh`) OK, 0 warnings; the
  harvested packages are the five changed folders Girl, Knight, KnightGold, KnightRed, KnightSilver (the new silver
  maps `T_KnightSilver_PR_Outfit_BC/ORM` replace `T_Knight_PR_Silver_BC`).
- `Dink.Animation+Dink.Art+Dink.Movement` 120/120; probe `Dink.Gameplay.Probe` 29/29, trace md5 20 of 20 equal to the
  table of `Plugins/DinkParity/Docs/packaged_probe.md` (Ch1 ca319f4754 ... Ch20 be78df8ac3).
- Python unit suites: `DinkRemasterUE/Scripts/tests` 1087 run, the one failure inherited from master 085741cb7
  (`MI_Stair_Pit` without the instanced usage flag, fixed on master by #281, which this branch now includes); `tools/coord/tests` OK.
- `scrub_private_paths.py --fix` then `--check` on the changed paths: clean (the exports held the author's
  machine paths: 22 binaries fixed); `check_public_paths.py` 0; `verify_sources.py --metadata-only` passed.
- Frames: 63 shots `capture_F2.txt` + 11 shots `capture_F2r.txt`, frames 1280x720, kernel Oops 0.

## NOT done, faults left
- The gold knight was not seen in the game (his map is rebuilt from the new blue map by the same recolour as before).
  The red knights of SCR_149 are baked background sprites (no actor, `DINK CAL: no actor of S149_P05`): the red knights
  were captured in the robbery of SCR_374 instead.
- The knight is still a harness of rigid solids on one bone each: mitten gauntlets, painted sights, no hinges; the pole
  axe stands on the root bone beside him and the idle clip closes his fist on it (a walking knight lets go of it).
- The girl's thumbs stay open; her petals have one side.
- Milder's collar corners and pauldron rims (review of #271): three tries in Blender, all reverted, nothing of Milder
  changed. Diagnosis (author's notes): over each shoulder the collar's side lies under the leather's shoulder cap along a
  jagged line; neither more room under the pauldron nor a finer collar mesh moves it.
- Not touched: the gnome's sleeve seam, the dark patch above the red man's ear, the inherited Knight creature class.
