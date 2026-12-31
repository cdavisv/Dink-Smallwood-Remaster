> This Unreal project lives in `DinkRemasterUE/` inside `cdavisv/Dink-Smallwood-Remaster`. Run the commands below from this directory. Extraction tools, the original game and the design bible live in the parent directory. The older standalone/sibling checkout layout remains supported.

# Dink Smallwood Remaster (Unreal Engine 5.8)

A free fan remaster of Dink Smallwood (1997) as a third-person 3D game, built with Unreal
Engine 5.8. The Unreal project lives inside the
[Dink-Smallwood-Remaster repository](../), alongside the design documents, original game data
and extraction pipeline. Read [the remaster plan](../doc/remaster/REMASTER_PLAN.md) first.

Status: release candidate. The whole original story can be played from the first morning in Stonebrook to the last fight:
all 644 screens of the 1997 map stand as one continuous 3D world, the original scripts run (converted to Ink, dialogue word
for word), and twenty chapter tests replay the story and compare every step with the original. Every creature and person runs
its original "brain"; the original engine's rules decide combat, magic, items, drops and levels. Models, materials, music,
effects and voices are new. The gore, the dark comedy and the optional nastiness of the original are all still there: the
game is for adults and says so before it starts.

## Play

Start `DinkRemaster.sh` in a packaged build (`Scripts/package.sh`), or press Play in the editor.

| | Keyboard and mouse | Gamepad |
| --- | --- | --- |
| Move, look | WASD, mouse | left stick, right stick |
| Walk, jump | hold Left Shift, Space | left shoulder, bottom face button |
| Talk, open, next line | E | see Controls in the main menu |
| Options | O or F10 | Y while the escape menu is open |

The game saves itself as you travel (one autosave, on the Continue page and in the load menus). As in 1997, the humming save machines
keep up to ten saves of your own.

The main menu has New Game, Continue, Options (picture, sound, look speed, text size), Controls (every key and button, and how
to change them) and Credits.

### What it needs

Linux (64-bit) with a Vulkan graphics card. Measured on a Radeon RX 6800, a six-core processor and 1920 x 1080, averaged over town, forest,
coast, cave, dungeon and a fight (31 December 2026):

| Quality | Frames per second | |
| --- | --- | --- |
| Epic | 63 | |
| High | 103 | |
| Medium | 152 | |
| Low | 280 | for cards about a quarter as fast as this one |

The game uses about 4.5 GB of graphics memory and 3.5 GB of main memory on High at 1280 x 720. It measures the machine during the first
minutes outdoors and picks a quality level; Options changes it. It also runs on the graphics built into a Ryzen 7000 desktop processor
(Radeon 610M, two compute units), but too slowly to play: 11 to 15 frames per second outdoors on Low at 1280 x 720. Cards of other makers and
Windows have not been tested; [Docs/WINDOWS_BUILD.md](Docs/WINDOWS_BUILD.md) says how to build there.

## Build and test (Linux, headless)

```
git lfs install --local
git lfs pull                            # fetch the versioned art/audio before building
python3 Scripts/verify_sources.py        # verify source syntax and every asset hash
Scripts/build.sh    # compiles DinkRemasterEditor (Linux, Development), about 30 s from clean
Scripts/test.sh     # runs the "Dink" automation tests with no display (see AGENTS.md for the count and time)
python3 Scripts/sync_story.py   # copies the converted Ink story from the data repository (after it changes)
python3 Scripts/sync_gameplay_data.py   # copies map.dat's sprite fields and dink.ini's hardboxes (after the data repo's dinkex output changes)
```

Both print one summary line and exit non-zero on failure. They expect the engine at
`~/UnrealEngine/UE_5.8.4` (override with `UE_ROOT`). See `AGENTS.md` for details, conventions and
known Linux issues.


Binary assets use **Git LFS**, as chosen by the owner. The source audit reads expected binary hashes from Git’s staged LFS pointers. `verify_sources.py --metadata-only` validates pointer metadata in a source-only checkout; the default requires and hashes the actual binary bytes.

The existing [development release pack](https://github.com/cdavisv/Dink-Smallwood-Remaster/releases/tag/unreal-house-assets-20261108-v1) is a historical recovery copy of the starting-house revision. It is optional, and is not the primary asset storage. If recovering that exact revision offline, `python3 Scripts/bootstrap_asset_pack.py --archive /path/to/unreal-house-assets-20261108-v1.tar.gz` verifies all bytes and refuses to overwrite modified local art.

## Walk the greybox

The extraction tools' outputs must be built in the parent repository (or in the older sibling data repository); see the parent `AGENTS.md`.

```
Scripts/build.sh
Scripts/import_greybox.sh --region stonebrook   # about 1 minute the first time (bundle export + import + tests)
Scripts/import_greybox.sh --region all          # the whole world, about 45 s more
```

Then open the project in the editor, File > Open Level >
`Content/Dink/_Generated/Maps/L_Greybox_World` (or `L_Greybox_Stonebrook`) and press Play. You
start in Dink's house. WASD and mouse to run (6 m/s), hold **Left Shift** to walk (2 m/s), **Space** for a small hop (hold briefly for more height), and scroll the **mouse wheel** to zoom in/out; the line at the top left names the original
screen you are on. Console commands: `dink.Goto <screen>` jumps to any original screen,
`dink.Vision <screen> <value>` shows a quest-state variant (try `dink.Vision 1 2`), `dink.Where`.

Gamepad: left shoulder holds walk, bottom face button jumps, and D-pad Up/Down adjusts zoom. Camera zoom blends smoothly and uses a shorter range indoors. Dialogue confirmations take priority over jumping.

Player movement has acceleration, braking, gravity and air control. Player and authored humanoid NPC meshes have bounded spring-driven weight shifts, cornering lean and subtle idle motion; the player also reacts to landings. NPC gait cadence continues to follow actual movement, including scripted movement.

Dink carries himself awkwardly: a slight hunch, uneven shoulder sway and shuffle, slower starts and turns, and a much lower jump. Substantial landings have a 30% chance of a brief off-balance catch-step. He recovers in 0.7 seconds while movement and attacks remain available; tiny steps do not trigger it. This procedural layer is specific to Dink.

## See a conversation

Press Play in `L_Greybox_Stonebrook` (or `_World`). On a new game Dink's mother (in the house
with you) runs her original `main`: after a second "Dink, would you go feed the pigs?" floats over
her in her colour, Dink answers, and you cannot walk until the scene ends. Space, Enter or E skips a
line. Then walk up to her and press **E**: her talk menu opens in the middle of the screen
(Up/Down or W/S and Enter, or the number keys). Other scripted placements talk the same way, e.g.
farmer SmileStein (placement `S003_P23`, `dink.Goto 3`). The mother's scene and talk have been checked in automated PIE tests and on the rendered desktop with the E key.

Console (`~`): `dink.Run <script> <procedure> [S001_P26|handle]` runs any converted procedure
(`dink.Run s1-h1-m talk`), `dink.Say <text>` makes Dink say something, `dink.Fact <name> [value]`
reads or writes a quest fact by its original name (`dink.Fact story`, `dink.Fact gold 500`),
`dink.Choose <n>`, `dink.Skip`, `dink.Story` (running scripts, texts, audio cues, errors),
`dink.ScreenScripts 0|1` (run screen `main` procedures on entry, default 1), `dink.SmokeRun`
(the whole-story smoke run, report in `Saved/Narrative/smoke_report.txt`). Approved music and sound cues play through the audio layer and are also logged (`LogDinkAudio`).

Everything the importer writes lives in `Content/Dink/_Generated/` (git-ignored, regenerable, never
edited by hand). `Saved/Import/coverage.csv` lists every original screen, placement and warp and
what it became. The questions the greybox should answer, and what is checked automatically versus
by eye, are in `AGENTS.md`, section "Greybox import".

## Play the gameplay rules

In `L_Greybox_Stonebrook`: **F** (or Left Ctrl) attacks with the armed item (fists on a new game;
the hit lands on the attack animation's hit frame, about 0.2 s later, 28 px of the original screen
in front of Dink), **Q** casts the armed spell, **E** talks. Walk onto the sack of
pig feed in Dink's house to pick it up; `dink.Inventory` lists items, `dink.Arm 2` arms slot 2 (or
`dink.Arm item-pig`), `dink.ArmMagic 1` arms a spell; in play the item screen (**I** or Enter) does it. Hit the
furniture in the houses (`S002_P21`, `S003_P16`), the pillbugs south of the village (`dink.Goto 278`)
or the AlkTree (`dink.Goto 474`). Dink’s fist action uses the authored animation with the original hit timing. Fireballs stop at walls and
fly over water, as in 1997. `dink.Attack`, `dink.Magic` and `dink.Seed <n>` do the same from the console.

Enemies and townsfolk move by the 1997 engine's rules ("Classic", in the original screen's pixels).
Hit a Bonca (`dink.Goto 29`) and it chases you and swings; its
hit lands on its attack animation's hit frame. A locked fight (`dink.Goto 302`, two Boncas) raises
grey slabs on the screen's open edges until both are dead (sound 43 in the audio log). The 3D
adaptation layer is on in play: before each attack a red sphere over the monster marks a 0.45 s
wind-up, and at most two monsters attack you at once; its numbers are in
`Content/Dink/Data/AI/adaptation.ini` (`Enabled=0` gives the original's rules).

## Art sources and rendered playtests

Every mesh, texture and animation has its source and its build script under `SourceAssets/Art/` (Blender, Python); start with [SourceAssets/Art/README.md](SourceAssets/Art/README.md) and, for the photoreal pass that the game shows today, the folders under `SourceAssets/Art/PhotorealPass/`. `SourceAssets/asset_ledger.csv` lists origin, licence and hash.

```
Scripts/import_stonebrook_art.sh        # import Blender kit, PBR materials, scale and collision settings
Scripts/import_stonebrook_exterior.sh   # cottage yard, after its Blender export exists
```

`UDinkArtSubsystem` applies the text manifests under `Content/Dink/Data/Art/` at play startup. It keeps original origin IDs and scripts, replaces the dressed screens' collision with the authored meshes, and leaves generated maps regenerable. For a greybox comparison, set `dink.ArtEnabled 0` in the console and reload the map with `open /Game/Dink/_Generated/Maps/L_Greybox_World`; use `dink.ArtEnabled 1` before reloading to restore art. The imported art uses source material maps with sRGB base colour, linear ORM, flipped OpenGL normal green, and restrained normal strength. The importer explicitly controls FBX units on repeated imports and rejects a scale mismatch.

A player collision regression now walks around the furniture, out of the house, through the outside door, and back to the starting side. It caught both the original oversized capsule and a synchronous warp-overlap bounce on reentry. The imported physical dimensions are tested separately. Real desktop keyboard routes, screenshots and interaction checks complement the headless suite; see [Scripts/Playtest/README.md](Scripts/Playtest/README.md). Evidence is in `Saved/Playtest/evidence` and `Saved/Playtests/Collision`.

## Layout

| Path | What |
|---|---|
| `DinkRemaster.uproject` | Project file (UE 5.8) |
| `Source/DinkRemaster` | Thin primary game module |
| `Plugins/DinkCore` | Runtime rules: facts, world overrides, origin IDs, stats/combat, inventory, save; the layout transform; greybox actors (screen volumes, placeholders, warps, character) |
| `Plugins/DinkParity` | Developer-only automation tests: original rules (`Dink.Core`), the import (`Dink.Import`), the story runtime (`Dink.Narrative`), the gameplay triggers (`Dink.Gameplay`, including a scripted Stonebrook playthrough in PIE), the brains (`Dink.AI`) |
| `Plugins/DinkNarrative` | Story runtime: the converted Ink story, script instances, the director that runs its commands, the original engine's gameplay rules (hit, touch, push, death, drops, items, magic, status) and brains (AI), floating text and menus; `Docs/director_status.csv` lists every command's status |
| `Plugins/Inkpot` | Third-party: the InkPlusPlus C++ Ink runtime from The Chinese Room's Inkpot (MIT), see `AGENTS.md` |
| `Plugins/DinkImport` | Editor importer: import bundle to the greybox (commandlets `DinkImportGreybox`, `DinkGreyboxCapture`) |
| `Plugins/DinkExpanded` | Content plugin for non-original content (disabled) |
| `Content/Dink/Data` | Text data read at run time: the original globals table, `Story/dink.json` (the compiled Ink story) and its name tables, `Gameplay/` (map.dat sprite fields, dink.ini frames, screen base scripts, every screen's hardness map), `AI/adaptation.ini` (the 3D adaptation layer's numbers) |
| `Content/Dink/_Generated` | Greybox generated by the importer (git-ignored) |
| `ImportData` | Import bundle exported from the data repository (git-ignored) |
| `Scripts` | Build, test, data-regeneration (`regen_globals.py`, `sync_story.py`, `sync_gameplay_data.py`), bundle export, import and capture scripts |

## Licence and rights

`Plugins/Inkpot` is third-party code under the MIT licence (`Plugins/Inkpot/LICENSE`,
Copyright (c) 2023 The Chinese Room).

Dink Smallwood is by Robinson Technologies (RTsoft). This remaster is a free fan project; the
rights position (permission, credits, asset ledger) is in section 0 of the data repository's
plan. Check it before distributing anything.

Fireplace source import supports `DINK_FIREPLACE_MODE=check` and `publish`. If an unpublished import was interrupted, restore its approved source bytes and use `DINK_FIREPLACE_MODE=resume Scripts/import_fireplace_refinement.sh`; this backs up and rebuilds only its six unique candidate packages. Resume refuses a published runtime refinement. Source bytes must match the ledger before import, check, render configuration or publication.
