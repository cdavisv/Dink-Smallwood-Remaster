# Mog's scripted remains, picture 785 (art-gore-7, 30 November 2026; frames and gates 12 December 2026, art-finish-2)

FRAMES FOR FABLE. The C++ fix is by art-gore-7 (Fable 5.2, 30 November). art-finish-2 (Opus 5.5) did the mechanical work only:
rebase, builds, tests, the capture and this sheet. It judges no art.

## The fault and the fix

`en-gmog.c:44-53`: Mog's `die` sets brain 0 and `sp_pseq 785` on the LIVING sprite (he goes on talking), so `add_kill_sprite`
never runs. The kill path of `UDinkCreaturePresenter` therefore never left the `goblin_horned` corpse row
(`SM_Goblin_Horned_Corpse_PR` + pool decal): master showed only the hit blood (sheet row 2, art-finish-1's frames of 26 November).

`UDinkCreaturePresenter` now treats a living class body whose still picture (`seq` 0, `pseq`) is a corpse sequence of its own
class row as scripted remains: `LeaveCorpse` and the death clip once, the standing body hidden while the picture stays, the
script sprite's grey marker kept hidden (the director shows it again when the picture changes to one no layer draws), all
cleared with the screen. It reads the sprite only; the simulation is untouched (probe md5 unchanged).
Test: `Dink.Art.CreatureClass.ScriptShownCorpsePictureLeavesTheCorpse`.

## Frames (12 December, copy `Saved/Fin2Mog`, 1280 x 720)

`01_mog_remains_785_1997_before_after.jpg`: picture 785 and SCR_680 as the original draws them; master before; this change at
the play camera (Mog stands, the blow, the remains, the game camera), three death-clip frames, and the remains close up from
seven sides. Recipe: `capture_mog_f2.txt` (`<copy>` = the private copy's `DinkRemasterUE` folder; four goblins killed with
`dink.HurtSprite`, Mog killed, time slowed before the remains shots because Mog's death warps Dink away after about 9 s).
The game log has `DINK CREATURE CLASS: goblin_horned corpse at V(X=31796.22, Y=82914.25)`.

Mechanical fact, checked by eye at full size: the grey marker cylinder of the script sprite (seen beside the carcass in
art-gore-7's round 3) is NOT visible in any of the eight remains frames.

NOT judged here: how the carcass, the pool and the death clip look against the 1997 picture (Fable reviewer).
NOT looked at: night, a packaged build, Mog's remains after a screen change and return (they go with the screen by design).

## Proof

Copy `Saved/Fin2Mog` = master `e12df7211` (#276; `085741cb7` adds docs only) + this change, clean builds:
- editor build 0 warnings (the build log shows `DinkCreaturePresenter.cpp` and `DinkCreatureClassTests.cpp` compiling);
- game target (DinkRemaster Linux Development) 0 warnings, 0 errors;
- full `Dink` suite 426/426 (19 with the standing warnings), the new test among them;
- `Dink.Gameplay.Probe` inside the suite: twenty layer-off md5s equal to the world-scale table of `packaged_probe.md`
  (Ch1 `ca319f4754` ... Ch20 `be78df8ac3`);
- python unit suite: no python change here; master's suite (run on the master tree on 12 December) is 1087 run, 1 failure
  inherited from master (`MI_Stair_Pit` usage flag, fixed since by #281), 3 skipped;
- scrub clean, `check_public_paths` 0, `verify_sources` passed; kernel: no Oops.

The commit stands on a newer master (`844d17fff`: #280 A68 probe stand spots, #281 stair-pit flag, #282 screen-entry hitches,
C++ that touches none of this change's files; the md5 table is unchanged). A re-run of the builds and the suite on that base is
queued; the PR says when it is done.
