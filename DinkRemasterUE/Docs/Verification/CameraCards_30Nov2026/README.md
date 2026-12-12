# A67: closed, no code change (12 Dec 2026, camera-3) (the art PRs removed the cards the camera entered)

Bug row A67 (16 Nov): the play camera entered big 1997 pixel cards, which carry no camera collision: the SCR_536 chest card after the
bomb (a player's walk), and in the rendered probe the burning house's fire card (`&story` 3 -> 4, SCR_001), the chest cards of SCR_069,
101, 395, 536 and the gold-heart chests of SCR_184/209 (chapter 19).

Rendered check of 30 Nov 2026 (camera-2), master cf691e5ea plus a local card-stop variant switched OFF by `dink.CameraStopAtCards 0`
(that switch restores master's camera exactly), 1280x720, offscreen Vulkan, Dink placed beside each card with the camera on the card's
side (`dink.Goto` + `dink.View <yaw> -15`), then the same spot again with the card stop ON; `dink.CameraProbe` at every frame.

- `01_master_camera.jpg`: master's camera at every spot of the bug row (mean luminance per frame in `lum_master_camera.txt`).
- `02_card_stop_on.jpg`: the same spots with the card stop on (`lum_card_stop_on.txt`). The probe's card test found NO still card
  across the arm at any of the ten card spots (`card cap 0.0`), and those frames match the first sheet. The fire frames of this second
  pass are not a comparison: the story had moved past the scene (Dink outside the house after the first one); their cap is 0 too.

What the frames show:

| Spot | Then (bug row) | Now |
|---|---|---|
| SCR_069 323,180; SCR_101 320,180; SCR_395 339,192 | chest pixel card | a 3D chest prop; no card behind Dink |
| SCR_184 227,75; SCR_209 539,288 (gold-heart chests) | chest pixel card | 3D chest prop in the foreground, beside the arm |
| SCR_536 179,140 / 179,185 / 433,140 (both chests, from north and south) | chest pixel card | 3D chest props |
| SCR_536 413,120 / 413,150 (the cracked rock S536_P15, still a pixel card) | - | the card stands beside the arm, never across it, from both sides |
| SCR_001 burning house, `&story` 3, Dink walked by s1-h1-s among the fires (16 frames, 0.2 s apart) | fire card | photoreal flame effects; no pixel card |

Left over, not a card and not changed here: in the burning house one frame (`a67_fire_04`, Dink at 183,226 on his scripted walk) has
the camera's eye inside a flame effect (fire FX art) for an instant: for the art-fx side (a flame element that close to the lens).

A card-stop variant (`UDinkInteriorCameraComponent::ApplyCardCap`, the arm stops 20 cm in front of a big still card; tests
`Dink.Art.CameraCards.*` 2/2, build 0 warnings) exists on local branch `fix/a67-camera-cards` but is not proposed: on 30 Nov it changes
nothing on screen.
