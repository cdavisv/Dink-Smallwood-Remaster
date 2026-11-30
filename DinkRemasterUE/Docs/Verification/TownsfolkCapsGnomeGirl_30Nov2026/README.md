# Townsfolk follow-ups: the merchants' caps, the squat gnome, the girl as a child (30 November 2026)

Made by stream art-people-8 (Fable 5.2). Follow-ups of the Fable review of #263 (30 Nov) and the first figure of
townsfolk 2b. Art only: no C++.

## What changed

- **Merchants (pictures 341-399).** The blue, green and purple merchants wear the small round cap of their 1997
  pictures; the red one stays bare-headed, as in 1997. `Characters/Tools/townsfolk_cap.py` draws the cap over the hull of
  head and hair on every LOD (LOD0 +760 triangles: 32,002), rigid on the head bone, as faces of the Gear slot that show a
  disc of the coat's own cloth, so the twins' colours come with it. The Gear material of the merchant is masked; the red
  twin's Gear colour map (`T_MerchantRed_PR_Gear_BC.png`, `npc_variants.py`) has alpha 0 outside the boots and the pouch.
- **Gnome (561-569).** The review found him man-proportioned where 1997 is squat. `townsfolk_grow.py` gained `girth`
  (`girthlib.py`): the trunk grows about the spine (a belly), limbs about their bone's axis, hands as a whole, feet in
  length and width, and the skirt of the tunic comes down 13 cm on the rig so less leg shows. Bones do not move: the
  shared clips play as before. The beard is groomed again over the stout clothes. His bright violet cloth is now the dark
  indigo of the pictures (`gnome_outfit.py`). LOD0 29,713 triangles.
- **Girl (331-339).** The first pass was the Unclaimed child carried onto the adult rig: adult limbs and an adult face
  made small. She is now the maiden made a child (`girl_build.py`, `run_girl.sh`): a head 1.28 times larger set low on a
  short neck, a face short below the eyes, a slight build with a flat chest, placement 0.66 (about 1.2 m). Her skin, hair
  and eye texture sets are the maiden's, referenced where they are; her dress map is the Mother's in dark rose. LOD0
  34,754 triangles (cap 35,000). The five ported texture files of the old figure and its row in `npcs.py` are gone.
- `HAIR_LOOK['Girl']` (the maiden's look) and the variant flag `masked` in `Scripts/import_photoreal_art.py`; class row
  `npc_girl` scale 0.641 -> 0.66 (`bind_people_classes.py`); a test for the cap's mask in
  `Scripts/tests/test_people_class_binding.py`.

## Sheets

| sheet | what it shows |
|---|---|
| `01_gnome_1997_blender.jpg` | Blender: the 1997 pictures and the stout gnome from five sides and close |
| `02_merchant_cap_1997_blender.jpg` | Blender: the 1997 pictures and the cap from three sides, from above, the whole figure |
| `03_girl_1997_blender.jpg` | Blender: the 1997 pictures and the girl, whole and close |
| `04_game_gnome.jpg` | in the game: the 1997 pictures, the whole figure from 3.4 m, the head from eight sides |
| `05_game_merchant_blue.jpg`, `06_game_merchant_green.jpg` | in the game: the blue merchant and the green twin with their caps, whole and head from eight sides |
| `07_game_bar_purple_red.jpg` | in the game, the bar of Terris (SCR_034): the barkeep in purple with his cap, the man in red bare-headed (both made by scripts, never seen in the game before) |
| `08_game_girl.jpg` | in the game: the girl on SCR_126 and SCR_122, whole, head, and beside Dink at the play camera |

## How it was proven

Copy `Saved/FableC` = master cf691e5ea + this change (no C++ in it), 30 Nov 2026:

- editor build of master in that copy: OK, 0 warnings (157 s). No game-target build: the change has no C++.
- `import_photoreal_art.sh` (`npcs`): OK, 0 warnings; world import (`--region all --export`, enlarged world) OK.
- `Dink.Animation+Dink.Art+Dink.Movement`: 120/120 passed. `Dink.Gameplay.Probe`: 29/29 passed, twenty chapter md5s equal
  the table at the top of `Plugins/DinkParity/Docs/packaged_probe.md` (Ch1 ca319f4754 ... Ch20 be78df8ac3).
- python unit suite (`Scripts/tests`): 1085 tests, OK (3 skipped); the private-path test was run again on the scrubbed files.
- Frames: capture rounds `Saved/CharQA/t3a` (121 frames), `t3c` (34) of that copy, all looked at by the author.
  Kernel oops lines 0.

Seen in the game: the gnome is squat and indigo, hat and beard as before; the caps sit over the hair with no card through
the cloth, in the coat's colour on blue, green and purple; the red man has no cap; the girl reads as a small child with
the long yellow hair of her pictures.

The packages of textures whose sources did not change (`Merchant/Textures`, `Gnome/Textures` except the outfit colour map)
are master's; the import in the copy had saved them again with the same content.

## Not checked, known weak points

- The gnome's legs keep a man's proportion under the longer skirt; hat and beard are rigid on the head.
- The cap is a smooth soft shape without seams or folds of its own; under some lights the inside of its rim shows as a thin pale line.
- Play camera: the girl (08) and the bar with the purple and the red man (07) are in a play-camera frame; the gnome's entry frame does not have him in view and the blue merchant is half behind Dink (04, 05).
- The red man was caught only at room distance (07): no close frame of his head.
- The girl: no flowers and no basket (the 1997 girl carries both); her skin's fine detail is a grown woman's; she walks
  with the women's clip set at a child's size.
- The soldier and the silver knight of townsfolk 2b are not in this change.
