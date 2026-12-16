# Dink in motion · 13 December 2026

## What changed

A timid stance was bending the spine and neck on top of the lean already present in each clip. The hand behind the hip at rest and the forearms crossing during the run were most apparent at low confidence. The revised pose keeps a smaller difference in posture between the two builds. It guides a free arm by rotating the shoulder, preserving reach and elbow bend. A held item retains its grip.

Dink looks ahead, leads a turn briefly, shifts weight over planted feet and occasionally glances around while standing. His breathing quickens during a run and settles after it. The eyelids close in 70 ms, pause for 23 ms and reopen over 112 ms. The independent blink cycle includes a double blink and uses no gameplay random numbers.

![Front and rear idle poses in Unreal, before then after for each angle](stance.jpg)

The front and back views each show the previous pose followed by the revised one. The next rows show the updated walk and run.

![Dink walking and running](gaits.jpg)

## Movement checks

The editor test `Dink.Animation.Hero.BearingAndRecovery` loads the imported hero and library. It samples 240 frames at 60 Hz per case after 30 settling frames. Head pitch uses the forward axis of the reference head relative to mesh space. Wrist clearance is the smaller signed lateral offset of either wrist from the pelvis, across all samples. A negative value means a crossover.

| Confidence | Speed (cm/s) | Average head pitch | Peak absolute pitch | Closest wrist to center |
| --- | ---: | ---: | ---: | ---: |
| Starting | 0 | −3.53° | 4.49° | 22.00 cm |
| Starting | 170 | −3.34° | 4.76° | 20.47 cm |
| Starting | 600 | −5.36° | 7.48° | 13.00 cm |
| Full | 0 | −1.62° | 2.66° | 22.00 cm |
| Full | 170 | −1.47° | 2.53° | 16.54 cm |
| Full | 600 | −3.66° | 5.00° | 13.00 cm |

At 30, 60 and 120 Hz the test checks lid motion, takeoff, descent, recovery while moving and the return to normal gait. It also tests a running jump past a ledge at 60 Hz. A separate target-tracking test measured 30.0° down, 19.6° up and up to 70.0° sideways.

For a separate gameplay check, the same screen 438 route ran before and after the changes. A 19-second `dink.Motion.Trace` capture at starting confidence recorded joint positions. For frames without an active action, removing the component rotation from the wrist-to-pelvis vector gives the lateral distances below. Traces sample separate runs, so the frame counts and exact strides differ.

| Movement | Earlier minimum | Updated minimum | Earlier / updated samples |
| --- | ---: | ---: | ---: |
| Idle below 1 cm/s | 7.6 cm | 19.3 cm | 333 / 581 |
| Walking at 145–260 cm/s | 15.9 cm | 20.0 cm | 214 / 225 |
| Running above 490 cm/s | −1.7 cm | 12.7 cm | 42 / 74 |

## Jump and stumble

The capsule’s vertical speed relative to launch speed determines the takeoff, apex and descent samples. A longer drop blends back to free fall. Landing selects a single recovery so a stumble can blend from the outgoing airborne pose. A moving stumble leaves the legs free to keep stepping, with a brief hitch and two quicker steps for a toe catch. The collision capsule, jump force, probability of stumbling and player controls are unchanged.

The first row shows a clean landing. The second shows the stagger and recovery.

![Jump and two landing outcomes](landings.jpg)

The next three rows show a walking toe catch, a running toe catch and a running jump with a forced stagger. These are sampled frames from the game, shown in sequence. Grass partially obscures the boots.

![Toe catches and a running jump](trips.jpg)

To inspect the actual landings on flat ground, run these console commands individually and allow the previous action to finish. For a toe catch, trigger the last command while walking or running.

```text
dink.HeroConfidence 0
dink.Hero.Mannerism jumpclean
dink.Hero.Mannerism jumpstagger
dink.Hero.Mannerism jumpfaceplant
dink.Hero.Mannerism trip
```

## Character mesh

The imported `Face_Blink` shape moves 1,344, 616, 417 and 344 vertices respectively on LODs 0 through 3. Both physique shapes also have deltas on all four detail levels. Blender’s export report has the same vertex and triangle counts and the same full-mesh UV overlap finding as the baseline. The [source notes](../../../SourceAssets/Art/PhotorealPass/Characters/Dink/manifest_extra.json) explain the five texture sets and shared hair strips and eyes. LOD0 remains over the soft triangle budget.


![Eyelids open, half closed and closed in Blender](blink.jpg)

These three close-ups are source mesh renders in Blender. The movement and posture images above come from Unreal.

## Verification

The Linux Development editor built with zero warnings. All 1,087 Python tests and all 155 Unreal tests in `Dink.Animation+Dink.Physics+Dink.Movement+Dink.Art+Dink.Import` passed. Five creature tests emitted world-context warnings during cleanup. The motion review uses one outdoor route and does not cover every outfit, camera angle or terrain transition.

The Linux Development package built with zero warnings and passed its content check for 3,034 assets referenced by path. An offscreen run of the staged launcher played `jumpstagger`, captured the four frames below and exited normally. The launch used a separate test profile on screen 438.

![Packaged game at rest, airborne, stumbling and back on its feet](packaged.jpg)

## Movement transitions · second pass

A change of heading starts at the chest and continues through the neck. The head keeps its turn limit. A free hand trails when accelerating and swings through when slowing down. Grips, jumps, action poses and teleports suppress or reset this response.

The foot slows into a toe catch and speeds up through the next step. Computing elapsed gait time from the difference in accumulated delay prevents a frame at the release point from adding or losing part of a stride. A jump cancels any remaining delay. On landing, the outgoing pose retains the leg extension and the hips settle according to the measured impact. Bodies without a movement component use time in the air as a fallback.

Hold Left Shift to run. Release movement to check the stop. Press Space while moving to test a jump. In the Development console, `dink.Hero.Mannerism trip` triggers a toe catch and `dink.Hero.Mannerism jumpstagger` forces a jump with a stumble. The commands leave normal gameplay probabilities unchanged.

The merged build’s animation test measured the following results. Dip is the requested pelvis displacement before the foot solver, at equal air times with impact values 0.25 and 0.80. The maximum residual step delay after recovery was 0.001 ms across these samples.

| Update rate | Peak hesitation | Light landing dip | Hard landing dip |
| ---: | ---: | ---: | ---: |
| 30 Hz | 75.33 ms | 2.32 cm | 7.42 cm |
| 60 Hz | 75.37 ms | 2.39 cm | 7.65 cm |
| 120 Hz | 75.75 ms | 2.40 cm | 7.68 cm |
| 144 Hz | 75.75 ms | 2.40 cm | 7.68 cm |

## Arm swing, takeoff and recovery · third pass

The new walk rotates the chest ahead of the free hand. The elbow bends along its own hinge, then opens behind the body. The sprint brings the trailing elbow down before it reaches shoulder height. The open hand gradually curls at running speed. Equipment and action poses still control the gripping hand.

During a jump the capsule carries the vertical travel. We keep a quarter of the clip’s vertical pelvis motion and delay the hand rise. The legs extend separately from the upper body so Dink can still be leaning forward when he hits the ground. As he recovers, the arm swing resumes before the back finishes straightening.

A catch now limits the stride delayed at the initial speed to 15 cm. At 600 cm/s the previous 75.75 ms delay held back about 45 cm of movement. The new test measures a peak delay of 24.86–25.00 ms at that speed and 75.33–75.75 ms at 170 cm/s across 30, 60, 120 and 144 Hz. At both speeds the full delay is returned to the gait cycle by the end of the catch.

### In-game measurements

Two separate 22-second `dink.Motion.Trace` runs on screen 438 used starting confidence. The baseline is `ccc161dda`. Both used the same route, skipping dialogue and forcing the same sequence of jumps and balance actions. The camera sampled 132 review frames per run. The table uses the continuous joint trace. The two runs are independent, so the sampled strides and exact frame counts differ.

| Measurement | Previous | Revised |
| --- | ---: | ---: |
| Left wrist fore/aft travel, 170 cm/s | 51.8 cm | 62.1 cm |
| Right wrist fore/aft travel, 170 cm/s | 49.3 cm | 59.1 cm |
| Minimum elbow drop below shoulder, 694 cm/s | −1.5 cm | 9.0 cm |
| Peak wrist speed relative to hips, first standing jump | 11.75 m/s | 5.54 m/s |
| Peak wrist speed relative to hips, clean landing | 4.81 m/s | 1.83 m/s |
| Peak wrist speed relative to hips, running jump | 11.81 m/s | 7.02 m/s |

The elbow value is negative when the elbow rises above the shoulder. The moving recovery keeps more of the run, with higher wrist speeds than the previous subdued swing. The same test route does not cover every obstacle, slope or item combination.

Run `Scripts/test.sh 'Dink.Animation+Dink.Physics+Dink.Movement+Dink.Art.HeroBow+Dink.Art.HeroWeapon+Dink.Art.PlayerAction'` after building the editor and importing the game maps. The bearing test checks opposite arm and leg timing, shoulder clearance, jump height, wrist speed, walk and run catch timing, and the return to a free swing.

## Stopping, changing direction and low camera angles

The previous walk inherited the scripted run limit after an idle. On the first press the player could speed past a walk, then slow down without changing input. The new speed limit eases down from the speed Dink has reached. The walking and running poses and foot reach blend over time. The step clock still uses speed and the authored stride lengths. Using the previous pose’s shorter step to advance the clock added extra phase during a change up to a run.

When Dink turns at speed his hips briefly trail his shoulders. The turn slows as he nears the new heading. Releasing the movement key lets his knees absorb the stop. If he stops as he lands, the stronger of braking and landing determines the knee bend. The rig test measured 3.29 cm of requested braking dip at 30, 60 and 120 Hz.

A downward trace checks for a walkable surface under the capsule during a running jump. The pose starts to reach for the next footfall in the final 140 ms when the ground is close. The time remaining and current step phase select the contact pose. A long fall without a floor keeps the falling animation. This leaves jump height, gravity, collision and the scripted movement rate unchanged.

### Low camera angles

The spring arm can pass under the visible terrain where the ground mesh has no collision. The outdoor camera samples the height field along the centre and sides of the orbit path before the existing wall and doorway checks. It raises the view immediately for a bank and eases it back once clear. A separate indoor bound uses the room floor height. Input can still turn away from the limit without unwinding a large hidden pitch.

Run `Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/low_orbit_and_stride.txt"` in a built project with the imported world. The script uses the mouse wheel to set the zoom limits and directional keys to drive Dink. It saves seven camera views and a 14-second motion trace in `Saved/LowOrbit`. Check the actual eye position and distance in the camera probe log. The control pitch records the requested angle.

### Packaged comparison against 51b46a4d1

Two Linux Development runs used the same input route with the starting build of the hero. The first walk peaked at 364 cm/s in the baseline and 170 cm/s after the fix. In both runs the subsequent sprint reached 694 cm/s. The motion traces have different frame counts, so the comparison uses the requested actions and camera positions. Individual strides in the images can be at different phases.

| Camera case | Old eye Z | Revised eye Z | Old pivot distance | Revised pivot distance |
| --- | ---: | ---: | ---: | ---: |
| Level field, normal pitch | 98 cm | 98 cm | 400 cm | 400 cm |
| Field, lowest view at far zoom | 12 cm | 58 cm | 100 cm | 650 cm |
| Field, lowest view at near zoom | 12 cm | 59 cm | 100 cm | 180 cm |
| Hill, screen 735 | −288 cm | 88 cm | 650 cm | 650 cm |
| Cottage, screen 1 | 12 cm | 84 cm | 197 cm | 323 cm |
| Forest, screen 312 | −267 cm | 208 cm | 650 cm | 650 cm |

Eye Z is measured from map zero. The camera stayed above the visible ground in both of the previously failing outdoor views. These samples cover four screens. Foliage can still cross the view, particularly at low angles.

All 62 checks in `Scripts/test.sh 'Dink.Animation+Dink.Physics+Dink.Movement+Dink.Art.HeroBow+Dink.Art.PlayerAction+Dink.Art.HeroWeapon+Dink.Art.Camera+Dink.Art.OutdoorCamera+Dink.Art.InteriorCamera'` passed without warnings.

## Speech and listening

The opening conversation uses the existing lines `s1-h1-m.main.008`, `.009` and `.010`. Their recordings last 2.24, 1.52 and 1.60 seconds. Dink's reply has two clear peaks with a pause between them. He turns his head toward a nearby speaker when standing still. His existing eyelid and physique controls remain independent of the mouth.

The cue builder measures the speech spectrum at 40 Hz. The first channel controls jaw opening. The second moves between rounded and spread lips. This approximates articulation from the audio. It does not identify phonemes. Each recording starts its animation when its audio component starts. The same tracker handles skips, replacement lines and dialogue that outlasts its subtitle. Opening the inventory pauses the face along with the voice. Without an audio device the text clock supplies the preview time.

Of the 2,088 published voice entries, 1,971 dialogue takes have motion curves. The other 117 are object and narration entries. Screen-positioned dialogue has no speaker body, so it cannot animate a face. Four scripted reactions have no recording and use a short breath if attached to a character.

The imported meshes use `Speech_Open`, `Speech_Round` and `Speech_Wide`. The open pose uses the normals at the lip fold to distinguish overlapping upper and lower lips. Changes are confined to skin sections. Nineteen human meshes have speech poses. Milder and the soldier share a distant fourth detail level without enough vertices for a mouth. Their first three levels retain the poses. A fully helmeted knight can nod but has no exposed mouth.

### Reproducing the check

Run `Scripts/test.sh 'Dink.Animation+Dink.Audio+Dink.Narrative.Presentation+Dink.Art.PlayerAction+Dink.Art.HeroWeapon+Dink.Art.HeroBow'` after the editor build. The 42 checks passed with no warnings, including the per-mesh targets, sampled curves, silent pause, dialogue turnover and voice pause checks.

Run `Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/speech.txt"` in the imported project for close-ups. Check `Saved/SpeechReview` and the `DINK SPEECH` entries in the capture log. The review camera and slow motion are confined to this script. The preview video pairs sampled Unreal frames with the corresponding game recordings and shortens the waits between lines.
