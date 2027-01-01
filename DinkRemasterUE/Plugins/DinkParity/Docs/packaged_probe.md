# The probe in a packaged game (done 7 Nov 2026)

> **Re-baselined with A96 (init `load_sequence_now` reloads an active sequence, PR `fix/a96-init-reload`; 30 Nov 2026, PIE, master
> cf691e5ea + the branch, private copy, clean build, world imported).** figure_out (source/dink/dink.cpp:2343-2366: ReadFromLoadSequenceString,
> FreeSequence, ReloadSequence) gives every picture of a sequence dink.ini already defines the init line's hardbox (LoadSpriteSingleFrame
> 1899-1922). The remaster had read only lines for sequences dink.ini lacks, so Seth's walks kept the green gnome's boxes and Dink kept the
> fists' boxes with any weapon armed. `Dink.Gameplay.Probe` twice from a new game, layer off: twenty of twenty chapters complete and all
> twenty md5s equal in both runs; chapters 1-15 keep their md5s.
> Ch1 ca319f4754, Ch2 d9d836afef, Ch3 a797a40812, Ch4 1bb9f4986f, Ch5 085ede4dd4, Ch6 25ea8cd985, Ch7 c3fdfa1869, Ch8 a20ff963c1,
> Ch9 1d3a1516cc, Ch10 c44c7280ee, Ch11 2a91042a40, Ch12 42d42beb77, Ch13 1d5dde4638, Ch14 f17e952d2c, Ch15 190fded2bf, Ch16 b20d3dc4e2,
> Ch17 e3bdefefdf, Ch18 eb17468653, Ch19 685f32c681, Ch20 be3fb38fdf.
> - Ch16, first difference (trace event 1078, 40.8 s into `ChGSlayers`): `hit 1 by 7 strength 20 damage 11`, where the old run had the
>   probe's next `squad strike` line. Dink's picture is 106 (the sword swing); item-sw1.c's arm line reloads 106 as
>   `d-sa6- 106 75 33 92 -18 -14 18 10`, where the remaster had kept dink.ini's last 106 line (`ds-h6-`, the fists, `-18 -10 18 10`). With
>   the taller 1997 box the slayer's blow reaches Dink.
> - Ch17, Ch18, Ch19 follow from Ch16 through the saved state: Ch17 heals 9 life less at the Windemere healer ("$14" instead of "$23"), Ch18's
>   trace is event for event the same with its times shifted, Ch19 finds Dink at full life (no heal at the Terris healer).
> - Ch20, its own difference: Seth's bomb (missile 10) hits Seth 133 ms earlier, because his walks 581-589 now have s7-mil.c:9-12's boxes
>   (581: `-19 -16 23 16`; the green gnome's dink.ini box was `-15 -7 17 17`). Seth still dies and `&story` reaches 16.
> - No bot change was needed. The table below (the world-scale table) stays as history.
> - Packaged run: not run yet (PIE only; three identical layer-off runs, 30 Nov twice and 12 Dec on master 863972c5c content).

> **LAYER-ON reference (physical play layer on: `physical_play.ini` Mode=2 + `dink.CreatureClassArt=2`; NOT the layer-off gate above; 14 Dec 2026,
> PIE, master 51b46a4d1 + PR `fix/probe-knights-squad`, private copy, world imported).** The chained layer-on run had stopped at chapter 8 step 9
> (the knights of SCR_521) since #270 shifted chapter 2's s2-cbon fight by one frame: a refuge in SCR_521's south-west corner plus `PathCheb`
> 70 left the fight with nobody hurt for 69 s until the step's 300 s ran out. With `SquadFight` pressing a stalled fight (`PressAfterSec` 15)
> and the step's timeout 200 s (400 s layer on): twenty of twenty chapters complete, twice, every md5 equal in both runs (the knights fall
> in 149 s; two presses, each ended when Dink was hurt). Same result on master 6636427a1 (knights 132 s), and chapter 8 wins on drifted
> streams too (three reseeds, two creatures.json variants). Layer-on md5s move with any art or creature change (chaotic drift): they are a
> reference for a run on this master, not a gate. `Dink.Gameplay.Probe.Repeatable` fails with the layer on (chapter 1's Bonca), as on 30 Nov.
> Ch1 42c5a7e64c, Ch2 a9a4b9cdfd, Ch3 872aa5fee3, Ch4 ba68d4bd74, Ch5 8dd973dac2, Ch6 cc05a33a1d, Ch7 24c3493fbe, Ch8 eb180146e5,
> Ch9 d81a586135, Ch10 854d77d705, Ch11 66871070ea, Ch12 80983811c1, Ch13 e25e3ab05a, Ch14 1026853e42, Ch15 7a63eb02a7, Ch16 d9646616eb,
> Ch17 4472655994, Ch18 8acd5ec242, Ch19 4f95dc8191, Ch20 9bbc0cce92.

> **Re-baselined with the enlarged world ON (PR #238, owner decision 23 Nov 2026 "Yes, approved ratios", option A of
> `doc/remaster/WORLD_SCALE.md` section 11; 26 Nov 2026, PIE, master bc26c8ecf + the branch, private copy, clean build). The 1997 rules
> are unchanged; only the probe's timing and the bot's tactics moved.** `Dink.Gameplay.Probe` twice from a new game, layer off: twenty of
> twenty chapters complete and all twenty md5s equal in both runs; a third run on master f590bc730 (after #246, #247) equal again, the
> full `Dink` suite 413/413, and the packaged game (`package.sh` + `run_packaged_tests.sh`, 26 Nov 2026) PARITY OK 20/20 with these md5s.
> Ch1 ca319f4754, Ch2 d9d836afef, Ch3 a797a40812, Ch4 1bb9f4986f, Ch5 085ede4dd4, Ch6 25ea8cd985, Ch7 c3fdfa1869, Ch8 a20ff963c1,
> Ch9 1d3a1516cc, Ch10 c44c7280ee, Ch11 2a91042a40, Ch12 42d42beb77, Ch13 1d5dde4638, Ch14 f17e952d2c, Ch15 190fded2bf, Ch16 bab2842735,
> Ch17 a4da0466da, Ch18 8154bb7fa9, Ch19 11a71bbf4b, Ch20 be78df8ac3.
> - Why every chapter moved although no rule did: Dink's 1997 pixel is read back from his physical pawn, and the enlarged layout changes
>   the floating-point residue of that readback (WORLD_SCALE.md s13: arriving on SCR_439 the current world reads x 364.99965, an exact
>   similarity of it 365.00000; that alone costs one 16.7 ms frame on the next walk, and every later time stamp moves; with the readback
>   rounded to 1/1000 px the two worlds gave byte-identical traces in every chapter both ran). At the approved per-kind ratios the screens
>   also change shape, so Dink's paths in pixels through physics differ a little more. The scripts, hardness, warps, placements, combat
>   and brain code are the same as on master (no file of the rules is touched by the PR).
> - Bot tactics changed (probe code only; details in WORLD_SCALE.md 14.2): chapter 8's gold step finishes beside an idle healer loop when
>   its target is met; chapter 8's knights' loot answers the level-up with Attack in both runs; DuelFight strikes a finishing blow from
>   where Dink stands when the least blow kills (Jack, chapter 11); feud steps answer every healer menu they open (chapter 11); a barrel
>   fitted to its mesh is struck a pixel nearer after a blow that does not land (SCR_209, chapter 19). Layer on only: LayerAssist's lunge
>   state lives in the probe state, so Dink steps back after a blow (chapter 12's dragons); loot in SCR_480's pen is left when nothing is
>   alive (chapter 11); Dink is set down south of SCR_190's hardness band (chapter 17).
> - The A41 table below stays as the history of the reference scale.

> **Packaged ch20 = PIE again (pkg-parity-1, 25 Nov 2026, branch fix/pkg-seth-parity).** Cause of 5dc0ee9655: `UDinkGameplay::DragonBrain`
> (brain 10, Seth) ran the ATTACK script, found the sprite again and returned when `After != &S`. Seth's attack makes two sprites (the 166
> spark and the "Magic resisted." text); when that grows the `TMap<int32, FDinkSprite>`, whether the realloc keeps the storage's address
> depends on the allocator and the heap's history, which differ between the editor and the game process. In the package the storage moved,
> the brain skipped `AutoMove` on the attack frame, and Seth was one 3 px move behind. 1997 `dragon_brain` (source/dink/dink.cpp:13234) runs
> ATTACK and walks on in the same frame, so the PIE run (no move of the storage) was the faithful one. Fix: the brain goes on with the sprite
> it found again (stops only when the script removed it); no address compare. PIE md5s unchanged (PIE never took the early return here).
> The same branch makes master package again: #229's `WarmEffects` called `FMaterial::IsCompilationFinished` / `FinishCompilation`, which
> exist only in editor builds (package.sh exit 6); that block is now `#if WITH_EDITOR` (a cooked game has its shader maps).
> Rule: never decide simulation by a sprite's address; after a script call, find the sprite again by handle and use that.

> **Packaged run on master 7af842d73, 25 Nov 2026 (pkg-tools-1; the first packaged run since 14 Nov, and the first on the A41 table).**
> `Scripts/package.sh` with `DINK_PACKAGE_ZEN=off` (cook with `-SkipZenStore`, PR #243): PACKAGE OK in 49 s, 0 warnings, content check
> 3033/3033 string-path assets. `Scripts/run_packaged_tests.sh` (twenty processes): every chapter PASSED, `&story` 16. In the same copy the full
> `Dink` suite gave 409/409 with the PIE probe at the A41 table. The packaged parity check against those PIE traces gave 19 `PARITY OK` and one
> `PARITY DIFF`:
> Ch1 cff64df9d1, Ch2 cd7b944503, Ch3 b8d36c7e33, Ch4 31dc2e4cdf, Ch5 520a520c60, Ch6 9348377915, Ch7 bce737d38b, Ch8 1cb5418715,
> Ch9 a1a6ffebb9, Ch10 01eebeee82, Ch11 13291066e1, Ch12 e860cb9d4c, Ch13 5722adefab, Ch14 4f5aaa0069, Ch15 bd8d0e2734, Ch16 0556293b76,
> Ch17 439d45f04f, Ch18 c1c94903e0, Ch19 0ed879a446 (all equal to the A41 table), **Ch20 5dc0ee9655 (PIE b27010b31e)**.
> - Ch20 still wins in the package (Seth dies, the King, `&story` 16), but the traces part in the Seth fight. The first difference is trace line
>   1431, the probe's `bow drawn` line at 3368750.176 ms: Seth at 542,191 in PIE and at 542,188 packaged. Lines 1-1430 are identical. The last
>   common lines are Seth's `on_attack` at 3368616.842 (`unfreeze 4`, `sp_attack_wait 4 5388`, "Magic resisted.").
> - The packaged result repeats: chapter 20 run again alone from the staged saves gave 5dc0ee9655 again. The PIE result in the same copy is
>   b27010b31e, as in other copies of master (for example `Saved/Blockages6`).
> - Seth walks 3 px a frame (`my 3`), so packaged Seth makes one move fewer in the 8 frames after his attack. He stays exactly 3 px behind
>   (191/188, 236/233, ... until the wall at y 368); the next arrow hits one frame later, and the fight gets longer (2257 PIE events, 4079 packaged).
>   Cause not found yet: a one-frame difference in Seth's think around `on_attack` / `unfreeze` between the editor and the game build.
>   Packaged ch20 was equal to PIE on 14 Nov (84f33687af), so the difference came in after 14 Nov; no packaged run was made between then and 25 Nov.
> - Packaging itself: the Zen-store cook (the engine default) hangs in the stage step. See section 2, item 7.

> **Re-baselined with A41 (DinkC parity, PR `fix/dinkc-a41`; 22 Nov 2026, PIE, master 11290aa3e + the branch, private copy,
> clean build).** A41: `create_sprite` gives add_sprite_dumb's defaults (speed 0, timing 0, base_* -1; dink.cpp:9041-9051, 3089-3135), so
> every script-made sprite thinks every frame as in 1997 (Jack chases at 120 px/s straight, 170 on diagonals). `Dink.Gameplay.Probe` 29/29
> chained from a new game, and again inside the full `Dink` suite (387/387 on a clean build, 0 warnings): all twenty md5s equal in both runs.
> Ch1 cff64df9d1, Ch2 cd7b944503, Ch3 b8d36c7e33, Ch4 31dc2e4cdf, Ch5 520a520c60, Ch6 9348377915, Ch7 bce737d38b, Ch8 1cb5418715,
> Ch9 a1a6ffebb9, Ch10 01eebeee82, Ch11 13291066e1, Ch12 e860cb9d4c, Ch13 5722adefab, Ch14 4f5aaa0069, Ch15 bd8d0e2734, Ch16 0556293b76,
> Ch17 439d45f04f, Ch18 c1c94903e0, Ch19 0ed879a446, Ch20 b27010b31e.
> - Every chapter moved: from chapter 1 on, created sprites (shadows, pickups, Jack, the cult girls, missiles) run at the 1997 timing, and the
>   route changed with it.
> - The game rule was not weakened; only the bot's route and tactics changed (probe code): Jack (optional, nothing reads `&s2-aunt` 4) is no
>   longer fought in chapter 1, where a level-2 Dink with 13 life cannot kite him, but at the end of chapter 11 with the longsword (DuelFight);
>   Mary is talked to from her north side (the scripted walk home then starts high on SCR_238); feuds heal in Terris below 40 % life (a pen
>   Bong of SCR_480 wore Dink down in chapter 4); chapter 4 collects 1140 gold instead of 1060, so chapter 8 buys its four elixirs without
>   feuds (its feud screens were last swept ~120 s of game time before, and a 5-minute wait there brings the sanctuary goblins back too,
>   editor_type 6, so the last goblin's death spawns no Mog, s3-gs.c:64-71).

> **Re-baselined with A40 + A44 (DinkC parity, PR `fix/dinkc-a40-a44`; 21 Nov 2026, PIE, master 7eccb89ff + the branch, private copy,
> clean build).** A40: `set_callback_random` timers end on wait / the say_stop family / say_xy and before talk, hit and damage
> (kill_returning_stuff, dink.cpp:5049-5070); A44: `stop_entire_game` pauses brains, moves, touch damage and waits under the level-up menu
> (10099-10108, 17414-17444). `Dink.Gameplay.Probe` 29/29 chained from a new game, and again inside the full `Dink` suite: all twenty md5s equal in both runs (suite 385/386 on a clean build; the one failure, `Dink.Narrative.Director.Vocabulary`, was the A44 commit's stale `load_screen` row in director_status.csv, regenerated, and passed alone).
> Ch1 1c7c0d3550, Ch2 35edbed6ab, Ch3 16cbda06dc, Ch4 452ef566e5, Ch5 364f07321b, Ch6 b81f06f63a, Ch7 f85c1cb51b, Ch8 1b7883106e,
> Ch9 471f21740b, Ch10 be33c8b030, Ch11 4625e5426e, Ch12 797e2a29bd, Ch13 de90b5299c, Ch14 eda28fe3e2, Ch15 8923f64d60, Ch16 6a6b7a391c,
> Ch17 5f513c49f2, Ch18 0a29e2c831, Ch19 19588a9355, Ch20 f3f762dafd.
> - Every chapter moved, and the cause is the intended fix: from chapter 1 on, A40 ends set_callback_random timers where the engine does
>   (s1-caves stops roaring after its first wait), so fewer callbacks fire and fewer `rand()` draws are made; A44 freezes the world under
>   every level-up menu.
> - Bot tactics for the new stream (probe code only): chapter 7 ends only after a late level-up is answered (its save would otherwise hold
>   an open menu); chapter 8 first collects gold on chapter 4's feud screens until 110 (this stream reached it with 44, one elixir, and
>   lost to Mog), and a feud screen without its pair is skipped after 6 s; on SCR_156 (chapters 15 and 19) a slayer or bong within 70 px
>   is fought before the dragon (the bong pinned Dink at the west edge while he waited for the dragon).
> - A41 (`create_sprite` = add_sprite_dumb) was then still held back (merged 22 Nov 2026, entry above).

> **Re-baselined with PR #140 (gore parity, owner decision A25; 21 Nov 2026, PIE, private copy, world regenerated with
> `import_greybox.sh --region all --export` and `--region stonebrook`).** The simulation now draws as 1997 does: random_blood's `rand() % 3`
> after every damaging hit (dink.cpp:6693), the headless duck's 1-in-100 bleed roll (12798-12802) and human_brain's hurt-sound `rand() % 2`
> (14706). `Dink.Gameplay.Probe` 29/29 on master 9d044b61b + #140 and again on master 7bc37ca1f + #140 (rebased), and a third time inside the full
> `Dink` suite (383/383): all twenty md5s equal in all three runs. Packaged parity was not run for this PR. Ch1 63c006c4c0, Ch2 b2e258c5c8, Ch3 80900b0e93, Ch4 3d675ccbae, Ch5 feed0cabe0,
> Ch6 0cf3be48b3, Ch7 01ac8b0b86, Ch8 aa03a84772, Ch9 d2702b28d8, Ch10 3ae72a786e, Ch11 2f777bf3d5, Ch12 7955dee2bf, Ch13 04ef7b1e78,
> Ch14 961becb5cf, Ch15 24c8599d7f, Ch16 1ff0ee43c6, Ch17 341f81a0f7, Ch18 20f045e7e2, Ch19 fb9c69e245, Ch20 174759fb0b.
> - Every chapter moved (Ch1 was cc2e12fb5c): the first damaging hit draws one more `rand()`, and from there the shared stream is the 1997 one.
> - The bot's tactics were fixed where the new stream broke a chapter (probe code only, game rules untouched; details in
>   `Docs/Verification/GoreParity_21Nov2026/README.md`): Ch8 (Mog's step hands off after his death; four elixirs; SquadFight walled-in
>   fallback, evade from a coming touch, kite to the open middle and to lines of fire), Ch11 (a fenced feud survivor with no line is left
>   after 20 s), Ch15 (a late level-up answered "Increase Attack": one strength short, the bow did 0 to Seth), Ch19 (a drop by the thorn
>   bush of SCR_156 is left). The SquadFight log line gains `cells reachable/walkable`. Chapter 20 ends with `&story` 16.

> **Re-baselined with PR #141 (DinkC parity A43, A45, A47; 16 Nov 2026, master 84e045b0 + #141, PIE, private copy, world regenerated with
> `import_greybox.sh --region all --export` and `--region stonebrook`).** `Scripts/test.sh Dink` 320/320, then `Dink.Gameplay.Probe`
> 29/29 again: all twenty md5s equal in both runs (and equal to a third and fourth run on master 5d8a4a1f + #141). Packaged parity was not
> run for this PR (the packaged run on master follows separately). Ch1 cc2e12fb5c, Ch2 bc267a0dfc, Ch3 bbd401167c, Ch4 8740518c57,
> Ch5 d987c043f6, Ch6 2df37e4a27, Ch7 a16d1d23b8, Ch8 764e9d330f, Ch9 dd1e2662fa, Ch10 23fd57dfdc, Ch11 f69c75447b, Ch12 3540ee8dd7,
> Ch13 ce2e8979e1, Ch14 20dc28bd96, Ch15 9f32c71ded, Ch16 f719041788, Ch17 c8b5b537a6, Ch18 e9b93c613a, Ch19 8c362880f0, Ch20 be28390b9d.
> - Ch1 (was b4ad88c02c): A47, `script_attach(n)` sets the instance's sprite, which `&current_sprite` reads (dink.cpp:8075-8087), and sp_* on
>   1000 do nothing (change_sprite, 5396-5403). The one trace line that moves is dam-icee.c:77-78 (the ice of the SCR_177 prison rescue,
>   attached to 1000 at line 46): `sp_brain(&current_sprite, 12)` now goes to 1000. Martridge's scroll (s1-mh-f.c:37-40) still shrinks away:
>   that script is the owner-approved exception of 16 Nov 2026 (`UDinkStorySubsystem::CurrentSpriteField`, DINKC_PARITY.md deviations).
> - Ch2-Ch10 unchanged.
> - Ch11 (was 0d70cebfcd) to Ch18 (was d33886b797): A45, a brain's move reads `get_hard` (dink.cpp:13503, 527-546), which keeps a map.dat
>   warp's hardbox (a door) hard; only Dink's walk reads `get_hard_play` (548-580). This reverses item (1) of the 14 Nov re-baseline below:
>   that item cited 569-575 (inside `get_hard_play`) as `get_hard`'s, so the bow-shop keeper of SCR_097 (s3-st2p, brain 16) bounces off the
>   exit door again instead of entering its box, and the random sequence differs from the second visit to SCR_583 on, as before 14 Nov.
> - Ch19 (was 45b399bac8), Ch20 (was 84f33687af): with A45 Dink comes to chapter 19 with the gold already, so the probe skipped the Darklands
>   visits and their level-up; at strength 29 item-b1's arrow does (power / 100) * (strength / 5) = 5 a hit, not 6 (item-b1.c:70-89), and Seth
>   outlasted eleven elixirs. Probe tactic only: the visits now also run until Dink is level 6 (`DarklandsDone`), and the loot step is skipped
>   with the visit. Chapter 20 then wins as before (`&story` 16).

> **Re-baselined 14 Nov 2026 (alpha QA: master 8ba0e903 + PR #102 + the alpha-qa parity fixes; world regenerated).** `Scripts/test.sh` 263/263 in 895 s,
> `Scripts/package.sh` (752 s; content check 655/655), `Scripts/run_packaged_tests.sh`: twenty chapters, every one `PARITY OK`. Ch1-Ch10 unchanged;
> Ch11 0d70cebfcd, Ch12 79c8ce55f9, Ch13 98a2e17ba0, Ch14 f1ddbaab7b, Ch15 7e3dbbd0b1, Ch16 48e797069a, Ch17 4277c65c35, Ch18 d33886b797,
> Ch19 45b399bac8, Ch20 84f33687af. Why, by experiment on Ch11 alone (one change at a time): (1) sprites cross a map.dat warp's hardbox as get_hard
> reads it (`dink.cpp:569-575`): the bow-shop keeper (s3-st2p, brain 16) who wanders SCR_097 for 300 s may enter the exit door's box instead of
> bouncing, so the random sequence differs from the second visit to SCR_583 on (master 46604e11ea, this change alone 9f785b8f88); (2) the save's
> editor_type hardness applies when a screen loads (update_play_changes, `5974`, `5801-5805`, `5829-5830`): the tree dam-fire burnt on SCR_632
> (editor_type 4, editor_seq 20 / frame 29) stamps the stump's hardbox on the next visit instead of the tree's (this change alone f0d106b0e6).
> Both are the original's behaviour; the probe still completes `&story` 16.

> **Re-verified 13 Nov 2026 (master 5d12e469 + the load re-arm fix + the probe re-cut; the world regenerated with the PR #82 importer).**
> `Scripts/build.sh`, `Scripts/import_greybox.sh --region all` and `--region stonebrook`, `Scripts/test.sh` (259/259 in 913 s),
> `Scripts/package.sh` (543 s) and `Scripts/run_packaged_tests.sh` (twenty processes): every chapter `PARITY OK`. Every hash moved:
> Ch1 b4ad88c02c, Ch2 bc267a0dfc, Ch3 bbd401167c, Ch4 8740518c57, Ch5 d987c043f6, Ch6 2df37e4a27, Ch7 a16d1d23b8, Ch8 764e9d330f, Ch9 dd1e2662fa, Ch10 23fd57dfdc, Ch11 46604e11ea, Ch12 0f1138097d, Ch13 526b5a6b8e, Ch14 7310981258, Ch15 02bfdc508a, Ch16 c65b521238, Ch17 be907b9a20, Ch18 ca7035d487, Ch19 77a2fa5d99, Ch20 cc16518259.
> Why: on the 38 screens the importer now tags `DinkHardnessWorldV1`, mains start in the original's rank order (`dink.cpp:5978-6003`)
> and `force_vision` rebuilds the screen (8490); PR #82 had also changed the bot (chapters 4 and 6) without re-baselining; and a load
> now restarts the screen as `load_game` does (`dink.cpp:1308-1462`), so the chapter boundaries were re-cut to points it resumes and
> the probe checks that at every save and load (`probe_route.md` 8.2). Step counts: Ch3 12, Ch7 4, Ch8 8, Ch9 7, Ch12 5, Ch15 3,
> Ch16 3, Ch17 4, Ch18 3 (the rest as before). The alpha gate's first condition holds again.
> Re-run the same day with PR #94 (an editor override clears the placement's script, `dink.cpp:5831`) on master 95df4848 and a
> freshly regenerated world: the same twenty md5s in PIE and packaged, every chapter `PARITY OK`.
>
> Before: **Re-verified 9 Nov 2026, late night (master 9758852: PR #50 East Wilds doorway, Codex's PRs #47-#49 hero growth and camera headroom, PR #51 hero defect fixes).**
> `Scripts/build.sh`, `Scripts/test.sh` (193/193 in 719 s), `Scripts/package.sh` (239 s, first cook after the hero meshes changed) and
> `Scripts/run_packaged_tests.sh` (twenty processes): every chapter `PARITY OK`. Only chapter 1 moved, with the booth doorway
> (merging the two booth interiors removed a 40 m gap in the interior layout, so the SCR_579 teleport lands one frame earlier; same
> end state): Ch1 0ba0ba5b7e; Ch2-Ch20 as below. The hero fixes moved nothing. An intermediate run on e417231 (PR #50 alone) gave
> 190/190 and the same twenty packaged hashes. Two false starts on 9758852 are recorded as UE AGENTS.md pitfalls 81 and 82:
> a quiet `git lfs pull` left the new hero meshes as pointer files (22 tests and the cook failed on an unloadable `SK_Dink`), and a
> `pgrep -f` editor gate counted Codex's sandbox command lines as engines for four hours.
>
> Before: **Re-verified 9 Nov 2026, night (master 72fa9c0: PR #44 owner decisions OD1/OD2, four typo switches on and `sp_prop` defined).**
> `Scripts/build.sh` (32 s), `Scripts/test.sh` (188/188 in 677 s, PIE traces rewritten), `Scripts/package.sh` (72 s),
> `Scripts/run_packaged_tests.sh` (twenty processes): every chapter `PARITY OK`. Every hash moved, all through chapter 1's save
> (Jack's newly spoken line ends his scene one frame later and the bar's `random(2,1)` then creates the thief on both visits; with
> instance numbers masked chapters 2-20 are byte-identical to the evening traces): Ch1 bf7710e26c, Ch2 ce04e3bd3b, Ch3 f494822cad,
> Ch4 ae86ef33c8, Ch5 86794bccac, Ch6 8517d2eced, Ch7 b5d649bc14, Ch8 d4b45b0834, Ch9 85eeac1fff, Ch10 8f29d08d8d, Ch11 5a5fa26db2,
> Ch12 fee1bf79a6, Ch13 0ca00d888f, Ch14 df7e479d7b, Ch15 463bce5fed, Ch16 1604da6d56, Ch17 dba045baa4, Ch18 dbfaba7399,
> Ch19 bec655a025, Ch20 7fdc482332. The alpha gate's first condition still holds.
>
> Before: **Re-verified 9 Nov 2026, evening (master 5d65ed8: PR #40 art-family layer + PR #41 hardness parity and Seth margin).**
> `Scripts/build.sh` (31 s), `Scripts/test.sh` (185/185 in 696 s, the full suite in PIE, which rewrote the editor traces),
> `Scripts/package.sh` (76 s) and `Scripts/run_packaged_tests.sh` (twenty processes, 1-13 s each): every chapter `PARITY OK`.
> Chapters 1-8 kept their md5s; 9-20 moved with the hardness fix (`s4-rock.c` opens the duck pen) and the Seth margin:
> Ch9 ddb1e8e0ca, Ch10 14ca319593, Ch11 c8b2f7a4e8, Ch12 046bb827cd, Ch13 5fed08d60c, Ch14 1c3d697ab4, Ch15 c7c4af9aab,
> Ch16 69a1ea6352, Ch17 9c6e339f47, Ch18 7f3c7355c6, Ch19 cec10fd7f8, Ch20 2298aad2ce. Seth now dies with 8 of 11 elixirs
> left (30/95 life, 41 arrows, 100 s). The alpha gate's first condition still holds.
>
> Before: **Re-verified 9 Nov 2026 (master 8175f75, twenty chapters).** All twenty probe chapters pass in the packaged Linux
> Development build, one game process each, and every trace md5 equals the editor's: Ch1 b3760d52d7, Ch2 253e6f7268,
> Ch3 e9fce770bc, Ch4 d431e6780f, Ch5 6c709d1069, Ch6 9e87080221, Ch7 d50e5111f6, Ch8 f5307af4fa, Ch9 4c4c432a45,
> Ch10 809895c44e, Ch11 6a5dade988, Ch12 09476c84be, Ch13 ee634f9e54, Ch14 a1cbe40b59, Ch15 28cb65b182,
> Ch16 8e95e960eb, Ch17 2ccc105f5e, Ch18 e4355a5505, Ch19 579f75b840, Ch20 eae2c35f54. The bot therefore completes
> `&story` 0-16 on a packaged build (the alpha gate's first condition).

Goal (alpha gate): "Bot completes &story 0-16 on a packaged build." The bot is the automation test family
`Dink.Gameplay.Probe.*` (`Plugins/DinkParity/Source/DinkProbe/Private/DinkProbeTests.cpp`). This note began as a design written from
the code on the morning of 7 Nov 2026; it was then carried out, and it now says what was done, what the design got wrong, and how
the packaged run is kept identical to the editor's.

**Result.** `Scripts/package.sh` cooks and packages the `DinkRemaster` game target (Linux, Development) and
`Scripts/run_packaged_tests.sh` runs the probe chapters in the packaged game, one process per chapter, headless. Each chapter's
event trace is byte-identical to the editor's PIE trace (md5, first 10 digits; the probe prints it and writes `*_trace.txt`).

**Update, 8 Nov 2026 (the build change and chapters 11-18): eighteen chapters, all `PARITY OK`.** `Scripts/package.sh` (26 s, incremental cook; a first attempt hung for 15 minutes at "Reading oplog from http://[::1]:8558/..." while another agent's UAT waited for the mutex: AGENTS.md pitfall 72) then `Scripts/run_packaged_tests.sh` (default chapter list now `Ch1Stonebrook .. Ch9Windemere ChAJoppa ChBKit ChCDragons ChDCastle ChEEdge ChFDarklands ChGSlayers ChHDucks ChISeth`; 4 + 2 + 2 + 12 + 2 + 2 + 1 + 3 + 3 + 3 + 1 s for chapters 8-18, the first seven as before). The editor's PIE traces were taken from the second of two full editor runs of `Dink.Gameplay.Probe` (20/20 both times, all eighteen traces byte-identical between the two runs). Chapters 1-7 kept their hashes, chapters 8-10 moved (level 4 on Attack instead of Defense; chapter 10 now ends in the basement), 11-18 are new:

| Chapter | PIE trace md5 (run A = run B) | Packaged trace md5 | Events |
|---|---|---|---|
| 1 `Ch1Stonebrook` (47 steps) | b3760d52d7 | b3760d52d7 | 4338 |
| 2 `Ch2Terris` | 253e6f7268 | 253e6f7268 | 3092 |
| 3 `Ch3Roads` | e9fce770bc | e9fce770bc | 430 |
| 4 `Ch4Gold` | d431e6780f | d431e6780f | 2121 |
| 5 `Ch5Bow` | 6c709d1069 | 6c709d1069 | 120 |
| 6 `Ch6Goblins` | 9e87080221 | 9e87080221 | 462 |
| 7 `Ch7Sanctuary` | d50e5111f6 | d50e5111f6 | 2589 |
| 8 `Ch8Knights` | f5307af4fa | f5307af4fa | 1443 |
| 9 `Ch9Windemere` | 4c4c432a45 | 4c4c432a45 | 2323 |
| 10 `ChAJoppa` | 809895c44e | 809895c44e | 309 |
| 11 `ChBKit` | 6a5dade988 | 6a5dade988 | 3454 |
| 12 `ChCDragons` | 09476c84be | 09476c84be | 706 |
| 13 `ChDCastle` | ee634f9e54 | ee634f9e54 | 349 |
| 14 `ChEEdge` | a1cbe40b59 | a1cbe40b59 | 157 |
| 15 `ChFDarklands` | 28cb65b182 | 28cb65b182 | 1033 |
| 16 `ChGSlayers` | 8e95e960eb | 8e95e960eb | 1149 |
| 17 `ChHDucks` | 2ccc105f5e | 2ccc105f5e | 988 |
| 18 `ChISeth` | e4355a5505 | e4355a5505 | 193 |

**Re-verified 8 Nov 2026 (evening, after the probe grew to eighteen chapters): all eighteen `PARITY OK`, hashes unchanged from the table above.** `Scripts/build.sh` (2 s), `Scripts/package.sh` (55 s, 5,198 packages, staged 1.5 GB), `Scripts/run_packaged_tests.sh` (18 processes, 1-10 s each); every packaged md5 equals the editor's trace in `Saved/Narrative` (confirmed with md5sum beforehand).

**Update, 7 Nov 2026 night (after the `sp_script` parity fix, AGENTS.md pitfall 53): nine chapters, all `PARITY OK`.** `Scripts/package.sh` (28 s, incremental cook) then
`Scripts/run_packaged_tests.sh`; the chapters 7-9 were packaged for the first time (the script's default chapter list now ends with `Ch9Windemere`). Every hash moved with the fix (the
mains of the scripts `sp_script` attaches now run in the caller's turn) and PIE and packaged moved together:

| Chapter | PIE trace md5 | Packaged trace md5 | Events |
|---|---|---|---|
| 1 `Ch1Stonebrook` (47 steps) | b3760d52d7 | b3760d52d7 | 4338 |
| 2 `Ch2Terris` | a5cfdf70bc | a5cfdf70bc | 3092 |
| 3 `Ch3Roads` | e9fce770bc | e9fce770bc | 430 |
| 4 `Ch4Gold` | cd1b3bf820 | cd1b3bf820 | 2121 |
| 5 `Ch5Bow` | 6c709d1069 | 6c709d1069 | 120 |
| 6 `Ch6Goblins` | 9e87080221 | 9e87080221 | 462 |
| 7 `Ch7Sanctuary` | 7cc6e2fe93 | 7cc6e2fe93 | 2589 |
| 8 `Ch8Knights` | 6697a02e52 | 6697a02e52 | 1443 |
| 9 `Ch9Windemere` | 0ea9677ee2 | 0ea9677ee2 | 344 |

The earlier table (before the fix, kept for history; chapter 7 was not packaged then):

| Chapter | PIE trace md5 | Packaged trace md5 |
|---|---|---|
| 1 `Ch1Stonebrook` (47 steps) | 50091fcc80 | 50091fcc80 |
| 2 `Ch2Terris` | 103b0331f1 | 103b0331f1 |
| 3 `Ch3Roads` | e0b643193a | e0b643193a |
| 4 `Ch4Gold` | 230f594539 | 230f594539 |
| 5 `Ch5Bow` | 6c709d1069 | 6c709d1069 |
| 6 `Ch6Goblins` | 6d33d4a177 (7471375e32 after a healer step another agent added to chapter 6 at 13:05; PIE and packaged agree on that too) | 6d33d4a177 (7471375e32, same source) |

**Update, 7 Nov 2026 late night (after the `external`/`spawn` parity fix, AGENTS.md pitfall 56): ten chapters, all `PARITY OK`.** `Scripts/package.sh` (51 s, incremental cook) then `Scripts/run_packaged_tests.sh` (its default chapter list now ends with `ChAJoppa`, the chapter 10 whose test name sorts after `Ch9Windemere`). Chapters 2, 4, 7, 8 and 9 moved with the fix (1, 3, 5, 6 did not), chapter 9 now includes the 27 ducks and chapter 10 is new; PIE and packaged agree on every one:

| Chapter | PIE trace md5 | Packaged trace md5 | Events |
|---|---|---|---|
| 1 `Ch1Stonebrook` (47 steps) | b3760d52d7 | b3760d52d7 | 4338 |
| 2 `Ch2Terris` | 253e6f7268 | 253e6f7268 | 3092 |
| 3 `Ch3Roads` | e9fce770bc | e9fce770bc | 430 |
| 4 `Ch4Gold` | d431e6780f | d431e6780f | 2121 |
| 5 `Ch5Bow` | 6c709d1069 | 6c709d1069 | 120 |
| 6 `Ch6Goblins` | 9e87080221 | 9e87080221 | 462 |
| 7 `Ch7Sanctuary` | d50e5111f6 | d50e5111f6 | 2589 |
| 8 `Ch8Knights` | 28406402c0 | 28406402c0 | 1443 |
| 9 `Ch9Windemere` (6 steps: + the ducks) | 1db62e4adb | 1db62e4adb | 2323 |
| 10 `ChAJoppa` (7 steps) | c532805f11 | c532805f11 | 442 |

The first `package.sh` of the night **failed to compile** (`redefinition of 'Inside'`, `'NAME_Main'`): adaptive unity bundled DinkNarrative files differently once the project was committed in the fork. `Source/DinkRemaster.Target.cs` now switches unity builds off, like the editor target (pitfall 61); the staged build that run left behind was the old one (its parity lines were stale hashes, not a real difference).

(The gate itself, `&story 16`, still needs the remaining chapters authored: `probe_route.md`; the probe now stops at the Joppa dragons, route step 36: a kit (strength 20+) the run does not have, AGENTS.md "Where the probe stops, and why".)

## 1. What was changed

* **New module `DinkProbe`** (`Plugins/DinkParity/Source/DinkProbe/`, type `DeveloperTool`, deps `Core, CoreUObject, Engine, DinkCore,
  DinkNarrative, InkPlusPlus`, plus `UnrealEd` only `if (Target.bBuildEditor)`). `DinkProbeTests.cpp` moved there from `DinkParity`
  (the file's code is unchanged except the points below). `DeveloperTool` modules are built when `bBuildDeveloperTools` is true: the
  editor and a Development/DebugGame game, never Shipping/Test (`ModuleDescriptor.cpp`; no automation tests exist there anyway).
  `Developer` (no "Tool") would be editor/program only; `Runtime` would ship the probe.
* **`DinkParity` stays editor-only** (`DinkParity.uplugin`: module type `Editor`; it depends on `UnrealEd`). `DinkRemaster.uproject`:
  the `TargetAllowList: ["Editor"]` was removed from the `DinkParity` plugin entry, so the game target builds `DinkProbe` and skips
  `DinkParity` by module type. `DinkImport`, `PythonScriptPlugin`, `ModelingToolsEditorMode` keep their allow-lists.
* **`DinkTestHelpers.h` was not moved.** The probe used only its `DINK_TEST_FLAGS` macro, which is now defined (under `#ifndef`) at the
  top of `DinkProbeTests.cpp`; the other 28 test files still include the original in `DinkParity`.
* **`DinkProbeTests.cpp`:** `Editor.h`, `FileHelpers.h`, `Tests/AutomationEditorCommon.h` behind `#if WITH_EDITOR`; `ProbeWorld()` (the PIE world
  in the editor, the one `EWorldType::Game` context in a game) replaces `GEditor->PlayWorld`; `RunChapterTest` has a `#if !WITH_EDITOR`
  branch (no `LoadMap`, no PIE: checks `FPackageName::DoesPackageExist(WorldMap)` and that the running world is the world map, and
  makes a missing map an **error**, never a skip); the two repeat tests (two PIE sessions in one process) exist only in the editor;
  the trace writer lower-cases the event kind (section 4); one `AddInfo` says at which story clock the probe began.
  Not touched: every `FProbeCommand` step, tactic, constant and the report format.
* **`DinkProbeHold.{h,cpp}` + `DinkProbeModule.cpp`** (new): the packaged start-up alignment of section 3, active only in a game started
  with `-DinkProbeHold`.
* **The same probe in the editor binary with `-game`** (31 Dec 2026): `UsesPIE()` asks at run time whether there is an editor, so a chapter
  also runs in `UnrealEditor ... -game -DinkProbeHold`, rendered, without packaging. `-DinkBeatShots=<folder>` keeps a picture of every
  beat and `-DinkBeatPeriod=<seconds>` one more every so many story seconds: `Scripts/PhotorealQA/story_pictures.sh <chapter...>`.
* **`DinkStorySubsystem.cpp`** (outside the probe, no behaviour change): the event texts built from FNames are lower-cased
  (`Script.ToString().ToLower()` etc., four places; section 4).
* **Scripts:** `package.sh` (see section 2), `run_packaged_tests.sh` (`-DinkProbeHold`, `Automation ...; Now; Quit`, report path).
  `Config/DefaultGame.ini` only had its comment updated.

A wrapper (the probe stays an automation test) was kept instead of a `dink.Probe <n>` console driver: the same class runs in both worlds,
so parity follows from shared code, and `index.json`, the exit code (0 on success, 255 on failure) and `Scripts/test.sh`'s contract are
the same. The two repeatability tests became "two process runs and the same md5" (the parity check, and two packaged runs gave
identical hashes).

## 2. The cook and the package (what it tripped over)

`Scripts/package.sh`: RunUAT `BuildCookRun`, `-clientconfig=Development -cook -stage -pak -iostore -compressed`, one map to cook
(`L_Greybox_World`; its nine sublevels are cooked by reference), `-cookdir=` for the content that is only loaded by string path.
Measured on the dev machine: **cook of 5,189 packages 22 s from an empty `Saved/Cooked`** (42 s in the first, failing run; the design expected a long
shader compile: the shaders came out of the shared DDC), UAT total 40 s from an empty `Saved/Cooked`, 30-65 s incremental; stage `Saved/StagedBuilds`
1.5 GB (`Content/Paks`: 575 MB `.ucas`, 11 MB `.pak` with the raw `Dink/Data`; binary 300 MB + 296 MB `.debug`/`.sym`).

1. **`-SkipCookingEditorContent` made the cook fail** (exit 25, `Error_UnknownCookFailure`, 16 "Content is missing from cook" errors): the
   engine's *Landmass* plugin (loaded by the cook commandlet as a startup package; not ours) has two materials that reference
   `/Engine/EditorMaterials/*` and `/Engine/EditorResources/S_Terrain`. Fix: the flag is gone from `package.sh` (cooking those few
   editor packages costs seconds). Nothing of ours is involved; no Codex file was touched.
2. **`-cookdir=` with absolute directories works** (UAT splits at `+` and hands the cook one `-CookDir=` per directory). The string-loaded
   content cooked and loads: the packaged game logs `DINK ART OK`, `DINK CHARACTER ART OK`, `DINK CREATURE ART OK` (Kits, Creatures, NPC, Hero
   meshes found through `LoadObject`). `Input` was added to the directory list (the pawn's soft references to `/Game/Input/*`).
3. **`Dink/Data` staging works**: 644 hardness files, the story, the CSVs and the Art/Audio JSON are in `DinkRemaster-Linux.pak` and read through
   the pak platform file with plain `FFileHelper` calls (as `DirectoriesToAlwaysStageAsUFS` promised; `IFileManager::FindFiles` on
   `Data/Art/*.json` also works there). The cooked assets are in `.utoc/.ucas`, so loose `.umap` files do not exist in the package:
   hence the `DoesPackageExist` check.
4. The git-ignored generated map was present; `package.sh` still refuses to run without it.
5. **Preflight too wide:** `pgrep 'Binaries/Linux/UnrealEditor'` also matched the other agent's visible playtest game
   (`UnrealEditor ... -game` of `~/Work/DinkPlaytestStage`), a different project. It now stops for headless editors/UBT/UAT anywhere and for an
   editor or game of *this* project only.
6. **`package.sh`'s "is the story in the pak" check always warned**: `grep -q` closed the pipe, `UnrealPak -List` died of SIGPIPE and `pipefail`
   reported failure. The listing is captured first now.
7. **"Reading oplog from Zen..." hangs (8, 23 and 25 Nov 2026).** The first explanation was that another agent's editor restarted the
   shared Zen server, or that no server was running. On 25 Nov the server was started first and answered `/health/ready`, and the oplog URL
   returned 9.4 MB in 18 ms to curl, but the stage still made no progress. The real cause is in UE 5.8.4's UAT. `OplogReader` parses the
   oplog in a `Parallel.ForEach`, and every entry downloads its attachment with a synchronous `HttpClient.Send` plus
   `ReadAsByteArrayAsync().Wait()` (`Scripts/Oplog/OplogEntry.cs`, `DownloadAttachment`). With ~10,000 packages the .NET thread pool
   starves: 775 threads, 760 open connections to :8558, 2 % CPU. Fix (PR #243): `package.sh` cooks with `-SkipZenStore` by default
   (`DINK_PACKAGE_ZEN=off`: loose cooked files, `packagestore.manifest`, no oplog); `DINK_PACKAGE_ZEN=launch` keeps the Zen store and starts
   and checks the server itself. A no-progress watchdog (`DINK_PACKAGE_STALL_SECS`) stops a stuck UAT.
8. Not a problem here: Inkpot has no content, `DinkExpanded` is disabled, `DinkImport` is allow-listed to the editor, nothing links it; the
   `.umap` imports of `/Script/UnrealEd` did not matter. `BuildConfiguration=PPBC_Shipping` in `DefaultGame.ini` only affects the editor's Package
   menu (it would remove the automation tests).

## 3. Start-up alignment (why plain "run it in a game" gave a different trace)

The first packaged run passed its tests but its trace differed from PIE's (md5 `dddf03c204`, 2,775 events, and chapter 1 stopped at step
36: it was not the same game). Everything below was found by comparing the traces and by logging the story and greybox ticks; the
fix is packaging/runtime plumbing in the DinkProbe module, nothing in the gameplay, brain, director, story or probe-tactic code.

1. **Case.** `FName` display case is preserved only in editor builds (`WITH_CASE_PRESERVING_NAME`). In a cooked game `FName("main")` shows as the engine's
   own `Main`, `"game"` as `Game`, `"start"`, `"cmd"`, `"say"`... The trace (kind column, `script.proc` in `idle`/`end` lines, say-call and command
   names) printed `Game`, `Start`, `newgame.Main`. Fix: lower-case those strings where they are written (the kind in the probe's writer; four
   `ToString().ToLower()` in `DinkStorySubsystem.cpp`). In the editor they were all lower case already, so the PIE traces are unchanged
   (verified: the six md5s).
2. **The test started 300 frames late.** The automation controller waits 5 s of ticker time (`DefaultDelayTimer` in
   `AutomationCommandline.cpp`; frames are 1/60 s under `-UseFixedTimeStep`) before it looks for workers, and the world ticked all that time:
   the new game's scene was 5 s old when the probe began. `Automation RunTests X; Now; Quit` (the `Now` sub-command zeroes the timer; a
   separate `Automation Now` is an unknown command) starts it at engine frame 5. (`-UseFixedTimeStep -FPS=60` give the game 1/60 s frames from its
   first tick: confirmed, the first story tick is `dt = 0.016666668`.)
3. **The probe must begin right after the world's first frame** (PIE: story clock 16.667 ms, world time 0.016667 s; the new game then starts at 33.333 ms).
   The hold: `-DinkProbeHold` makes `FCoreDelegates::OnFEngineLoopInitComplete` (before the first tick) pause the world
   (`SetGamePaused`), and the probe's first `Update` releases it, so the probe's second `Update` comes after exactly one world frame.
4. **Tick order.** In PIE the story subsystem ticks before the greybox subsystem in each frame (a screen change is seen by the story two
   frames after the probe's teleport); in the game process it is the other way round (one frame), so every later timestamp was one frame early
   and the floating-point phase of the story clock moved, which moved the draws of the one shared `rand()` (the first visible divergence: the
   `findduck` roll). Cause (read from `Tickable.cpp`, consistent with the logs): `UGameInstance::InitializeStandalone` creates a throwaway
   default world first; its greybox subsystem's place in the engine's tickable list is reused by the real world's greybox, ahead of the story.
   Fix in the hold: while the world is paused, take both subsystems out of the tickable list (`SetTickableTickType(Never)`) and put them back
   story first. (A first idea, hiding the pawn from the greybox for the first frame, was not tried once the tick order was understood.)
5. The loaded-chapter gate (`GetNowMs() > 10000`, "the previous PIE session's world") needed no change: with the hold the clock is small.
6. **Where the files go:** `FPaths::ProjectSavedDir()` is `<stage>/Linux/DinkRemaster/Saved` (the build is not "installed"): `SaveGames/probe_chN.sav`,
   `Narrative/*`, `Automation/Report_<chapter>/index.json`, `Logs/DinkPackagedTest.log`. The staged Saved folder is separate from the project's,
   so PIE and packaged runs cannot overwrite each other. The report's HTML template is not staged ("Failed to load test report html
   template - No report will be generated" is logged as an error by the controller and is harmless; `index.json` is written).

Checks that hold: `Automation RunTests` finds the `DeveloperTool` module's tests in a Development game; exit code 0 on success and 255 on
failure (seen with the first, failing runs); `-ReportExportPath` writes `index.json`.

## 4. Proving parity (what `run_packaged_tests.sh` does)

One game process per chapter (a packaged process has one GameInstance for its life; chapter N loads `probe_ch<N-1>.sav` from the staged Saved
folder, as in the editor). After the chapters it compares `md5sum` of each packaged `*_trace.txt` with the editor's in `Saved/Narrative`
(`DINK_PIE_TRACE_DIR`) and prints `PARITY OK`/`PARITY DIFF` with the first differing line. A "skipped" test counts as a failure in
the packaged run. To debug a divergence: diff the two traces with the time column removed and lower-cased (the early differences are
usually case or a one-frame offset), then look at the first behavioural line.

## 5. Where this does not go yet

* The two repeat tests (`Repeatable`, `RepeatableChapter`) are editor-only; packaged repeatability is two runs with equal md5s.
* Only `L_Greybox_World` is cooked; the Stonebrook-only fallback of the editor probe does not exist in the package.
* The other test files (import, art, audio, narrative PIE tests) are `DinkParity`: editor only.
* A Shipping package has no automation tests by design.
* The design note's first version said chapter 4's hash was `0b98f37de3` (an older run; it is `230f594539`), expected a long first cook
  (it was 22-42 s), expected a 10,000 ms story-clock gate to need relaxing (it did not), and listed five edits to the probe file (it took the
  start-up alignment too). All of this is corrected above.
