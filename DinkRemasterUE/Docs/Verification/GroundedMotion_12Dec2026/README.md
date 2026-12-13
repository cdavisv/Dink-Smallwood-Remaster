# Ground contact and pickup polish

12 December 2026 · Unreal Engine 5.8.4 · baseline `085741cb7`

This pass covers terrain boundaries, visible character movement, pickup art and a close camera crossing in the burning house. The simulation still owns the route, collision, timing and reward. No generated maps or build products belong in the patch.

## What to look for in play

| Scene | Check |
| --- | --- |
| SCR_122 to SCR_154 | Approach from both sides. Watch the ridge near map x = 75 while one terrain patch changes detail. No open slit or sharp lighting line should appear. |
| Slope with a walking NPC | Watch the boot soles and body during a stop, a fast turn into a run and a warp. NPCs follow the ground at their drawn positions. Warp resets must leave no old slope, spring kick or landing dip. |
| Hero and Mother | At medium secondary motion quality, compare hair and garment motion during a start and stop at 40 and 60 fps. Repeat with uneven frame times. |
| SCR_505 P15, SCR_537 P10–13, SCR_663 P03/P17/P18 | Find each single coin before touching it, especially in grass. Verify the sun stamp up close. Collect one and verify one gold, shrinking at a fixed base and no reappearance after revisiting. Check that the adjacent scatter on SCR_663 P16 remains distinct. |
| SCR_001, story 3 | At Dink's scripted walk past (183, 226), check the flame crossing reported in [Camera Cards](../CameraCards_30Nov2026/README.md). The wall flame fades per pixel from full at 80 cm to transparent at 20 cm. The room light and hearth keep their usual behavior. |
| Stairwell, both orientations | Check that the opening shows the descending flight when the stairs are drawn as instances. The importer and saved material include the instancing fix from `d9ab1f786`. |

## Geometry and motion

On 934 shared edges of the supplied heightfield, 308 originally had a potential gap over 1 cm. The largest was 8.46 cm. These are differences between the coarse straight edge and the fine spline midpoint. A gap could only be visible where neighboring detail levels differed. Both levels now draw the same border samples with normals averaged across incident surfaces. On an uncut patch the distant mesh grows from 4,800 to 5,000 triangles, while the near mesh remains at 19,200.

Walking releases a fast-moving foot after about 50 ms, with a guard against a single bad velocity sample. A turn interrupted by a run releases the remaining lift instead of planting mid-step. Height and ground normal ease together over missed traces. A steep face or unreachable prop no longer masks the step underneath. Medium quality springs carry fractional time between updates, and velocity changes use the interval between velocity samples.

## Coin

[Beauty render](../../../SourceAssets/Art/PhotorealPass/Unclaimed/gold_coin/Gold_Coin/render_beauty.png) · [Close render](../../../SourceAssets/Art/PhotorealPass/Unclaimed/gold_coin/Gold_Coin/render_close.png) · [Source manifest](../../../SourceAssets/Art/PhotorealPass/Unclaimed/gold_coin/Gold_Coin/manifest.json)

The 16 cm single pickup is deliberately oversized for readability. Its 768 triangles carry a raised lip and recessed field. The sun and beading are baked into the maps. Both renders are from Blender. The source validator returned zero errors and zero warnings. The coin, two other gold families, three hearts and three flasks opt into the script's shrinking animation. Only the visible mesh scales.

## Verification

The Linux Development editor built with zero warnings. Unreal ran headless with NullRHI in a private project copy. The changed plugin files, import script, runtime data and content packages match the worktree byte for byte. The checks below cover the affected systems. Rendered gameplay, frame pacing on target hardware and packaged builds remain unverified.

| Check | Result |
| --- | --- |
| `Scripts/build.sh -MaxParallelActions=4` | Initial build 196 s, incremental rebuild 13 s, both clean |
| `python3 -m unittest discover -s Scripts/tests` | 1,087 passed in 170 s |
| Focused native suite | 19/19 passed with no warnings after correcting the 144 fps accumulator |
| `Scripts/import_greybox.sh --region all --no-test` | 644 screens, 4,209 actors, 1,637 instances, 116 warps |
| `Scripts/import_greybox.sh --region stonebrook --no-test` | 61 screens, 641 actors, 133 instances, 13 warps |
| `Scripts/test.sh 'Dink.Animation+Dink.Physics+Dink.Movement+Dink.Art+Dink.Import'` | 154/154 passed in 247 s, including the 19 focused tests. The run covered 19 animation, 6 physics, 16 movement, 90 art and 23 import tests. See [test results](unreal-tests.csv). |
| `Dink.Movement.Landforms.SharedRims` | 535 terrain screens and 93,640 shared samples. The worst difference fell from 8.456 cm to 0.00014 cm. The largest normal difference rounded to 0.000000. |
| `Dink.Animation.Legs.InEngine` | 180° turn at 900°/s, two pivot steps, zero frames with both feet stepping, 0.000 cm/frame pinned ankle slide |
| `Dink.Physics.SpringCadence` | 30 medium-quality updates in one second at 30, 40, 50, 60, 75, 90, 120 and 144 fps |

Five creature tests reported 14 warnings about destroying actors in temporary worlds without a world context. The world importer also reported a missing optional `MI_Env_Clouds` override. The importer falls back to Unreal’s simple volumetric cloud material.

### Measured planted-foot slide

These measurements compare the leg layer disabled and enabled in the same build. They do not isolate the change since the previous build. Lower is better. The running clip has fewer planted samples than the walks, and the low-confidence run still has slightly more slide with the layer enabled.

| Confidence | Speed (cm/s) | Layer off (mean cm/frame) | Layer on (mean cm/frame) |
| --- | ---: | ---: | ---: |
| Low | 120 | 0.517 | 0.123 |
| Low | 170 | 0.509 | 0.130 |
| Low | 600 | 0.833 | 0.916 |
| High | 120 | 0.515 | 0.101 |
| High | 170 | 0.516 | 0.127 |
| High | 600 | 1.019 | 0.984 |

## Remaining release work

- [Coverage review by screen and origin](placeholder-review.csv) lists 358 placements, 303 screen grounds and 33 warp rows. The coverage tool reports 5,759 bound, 694 placeholder and 154 cut rows across 6,607 entries. Eight former placeholder rows now reference the single coin. Some entries are covered by runtime dressing or share a host, so a placeholder row does not necessarily mean an obvious visible defect.
- [Art standards findings](art-standards.csv) are unchanged from the baseline. The 270 findings span 253 assets. Of these, 227 concern the material library and 40 concern family declarations. The remaining three flag the Girl mesh at 35,672 triangles against a 35,000 cap and two 2,048 px scatter textures against a 1,024 px cap.
- Prioritize a rendered walk through the scenes above. Verify the young hero’s sprint, small items in grass, and the fade during the burning-house camera crossing. Check the cast of the fallback clouds and terrain transitions at play distance. Profile frame times during changes of terrain detail.
