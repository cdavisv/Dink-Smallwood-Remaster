#include "Misc/ScopeExit.h"
// Dink.Gameplay.Probe.Stonebrook: a scripted playthrough of Stonebrook in PIE on the generated greybox,
// from a new game, using only what a player can do: walk (teleport stands in for walking), talk (the E
// key's TryTalk), attack (the F key's PlayerAttack), touch (standing on a sprite), arm an item (the
// inventory screen's stand-in) and skip text. No fact is written by the probe. It advances &story as
// far as the wired systems allow and writes where and why it stopped to
// Saved/Narrative/stonebrook_probe.txt (and every event of the run, in game time, to stonebrook_probe_trace.txt).
// The stopping point is the result; the test fails only when it stops earlier than the last recorded run (a
// regression). Deterministic: the editor runs a fixed 60 Hz step during the probe and every probe timing (step
// timeouts, retries, punch cadence, walking) is game time, so seed 1997 plays the same game in every run.

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "UObject/Package.h"
#include "DinkFactSubsystem.h"
#include "DinkWorldStateSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Engine/OverlapResult.h"
#include "DinkDirector.h"
#include "DinkGameplay.h"
#include "DinkProbeStandSpot.h"
#include "HAL/IConsoleManager.h"
#include "DinkInventoryComponent.h"
#include "DinkSaveSubsystem.h"
#include "DinkStatsComponent.h"
#include "DinkWorldStateSubsystem.h"
#include "Misc/SecureHash.h"
#include "Kismet/GameplayStatics.h"
#include "DinkStorySubsystem.h"
#include "DinkOriginComponent.h"
#include "EngineUtils.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "Greybox/DinkWarpComponent.h"
#include "UObject/UObjectIterator.h"
#include "AssetCompilingManager.h"
#if WITH_EDITOR
#include "Editor.h"
#include "FileHelpers.h"
#endif
#include "GameFramework/Pawn.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/WorldSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#if WITH_EDITOR
#include "Tests/AutomationEditorCommon.h"
#endif
#include "DinkProbeHold.h"
#include "DinkBeatCapture.h"
#include "DinkProbeLoadOracle.h"
#include "DinkProbeContactRoute.h"
#include "DinkArtFamilySubsystem.h"
#include "DinkProbeLoadTransformDiagnostic.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/Parse.h"

// The probe is its own module (DinkProbe) so it can be compiled into a Development game target and run in a packaged
// build (Plugins/DinkParity/Docs/packaged_probe.md). Same flags as DinkTestHelpers.h's, which stays in DinkParity (editor-only).
#ifndef DINK_TEST_FLAGS
#define DINK_TEST_FLAGS (EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter)
#endif

namespace DinkProbeTest
{
	// The whole world when imported (the toll bridge, SCR_404, belongs to Goodheart Castle, not to the
	// Stonebrook import), else Stonebrook.
	const TCHAR* WorldMap = TEXT("/Game/Dink/_Generated/Maps/L_Greybox_World");
	const TCHAR* StonebrookMap = TEXT("/Game/Dink/_Generated/Maps/L_Greybox_Stonebrook");

	/** Whether the probe starts a PIE session: in the editor. A packaged game and the editor binary's -game play in the process's own world. */
	inline bool UsesPIE()
	{
#if WITH_EDITOR
		return GEditor != nullptr;
#else
		return false;
#endif
	}

	/**
	 * The world the probe plays in: the PIE world in the editor, the one game world of a packaged (or -game) process.
	 * A packaged process has a single GameInstance for its whole life, so there is no second PIE-like session: the
	 * chapters run one process each and hand over through their save slots (Scripts/run_packaged_tests.sh).
	 */
	inline UWorld* ProbeWorld()
	{
#if WITH_EDITOR
		if (GEditor)
		{
			return GEditor->PlayWorld.Get();
		}
#endif
		if (GEngine)
		{
			for (const FWorldContext& Context : GEngine->GetWorldContexts())
			{
				if (Context.WorldType == EWorldType::Game && Context.World())
				{
					return Context.World();
				}
			}
		}
		return nullptr;
	}

	/**
	 * The probe runs the editor with a fixed 60 Hz time step: every frame is 1/60 s of game time whatever the machine
	 * does, so script waits, the 100 ms status update, the brains' 60 Hz frames and the probe's own actions fall on the
	 * same frames in every run. (With the real-time step a frame's length was the wall clock's, and where a wait ended
	 * or a monster's step landed relative to the probe's punches and casts changed from run to run.)
	 */
	struct FTimeStepGuard
	{
		bool bSaved = false;
		bool bWasFixed = false;
		double WasDelta = 1.0 / 30.0;
	};
	inline FTimeStepGuard& TimeStep()
	{
		static FTimeStepGuard Guard;
		return Guard;
	}
	inline void UseFixedTimeStep()
	{
		FTimeStepGuard& G = TimeStep();
		if (!G.bSaved)
		{
			G.bSaved = true;
			G.bWasFixed = FApp::UseFixedTimeStep();
			G.WasDelta = FApp::GetFixedDeltaTime();
		}
		FApp::SetFixedDeltaTime(1.0 / 60.0);
		FApp::SetUseFixedTimeStep(true);
	}
	inline void RestoreTimeStep()
	{
		FTimeStepGuard& G = TimeStep();
		if (G.bSaved)
		{
			FApp::SetUseFixedTimeStep(G.bWasFixed);
			FApp::SetFixedDeltaTime(G.WasDelta);
			G.bSaved = false;
		}
	}

	/** What the player keeps between frames (the probe's own memory, not game state). */
	struct FProbeState
	{
		/**
		 * LayerAssist's lunge (physical play layer): a blow in flight was stepped to the drawn body from LungeFrom to LungeTo. Kept here, not in
		 * the per-frame FCtx (25 Nov 2026: in FCtx it was reset every frame, so the designed step back after the blow never ran; with the
		 * world scale on that left Dink 93 cm from a dragon, inside the bot's touch grid, "evading" beside it until he died).
		 */
		bool bLunged = false;
		FVector LungeFrom = FVector::ZeroVector, LungeTo = FVector::ZeroVector;
		// Test-only bounded pre-death route evidence; never enters the gameplay event queue.
		TArray<FString> Ch6RouteRows;
		int32 Ch6RouteNext = 0;
		bool bCh6RouteFrozen = false;
		/** One punch per swing (game ms). */
		double NextPunchMs = 0.0;
		/** Game time of Dink's last walking step, and the end of the cast animation (sp_nocontrol). */
		double LastWalkMs = -1.0;
		/** KiteAndCast with the physical play layer on: where the chaser last moved and when (a chaser that stands still is stalled). */
		FVector2D ChaserAt = FVector2D(-1.0, -1.0);
		/** DuelFight with the physical play layer on: the foe of the duel and since when it has given no gate. */
		int32 DuelTarget = 0;
		TMap<int32, double> SquadQuietSinceMs;
		double DuelQuietSinceMs = 0.0;
		double ChaserMovedMs = 0.0;
		double HoldUntilMs = 0.0;
		/** KiteAndCast: where the target last moved and since when it has stood there (a chaser that stands still). */
		FVector2D KiteTargetAt = FVector2D(-1.0, -1.0);
		/** The duck step: the duck chased now, its hit points and since when neither changed (one that cannot be reached is stood by). */
		int32 DuckTarget = 0;
		int32 DuckTargetHp = -1;
		double DuckTargetSinceMs = 0.0;
		double KiteTargetStillSinceMs = 0.0;
		/** Walkable cells of the fight screen: Cell px apart, no hardness within WalkRadius px. */
		int32 GridScreen = 0;
		int32 GridVision = -1;
		TArray<uint8> Free;
		int32 Casts = 0;
		/** OrbitFight: the way round the track (+1 / -1), chosen when the fight begins; 0 = not chosen. */
		int32 OrbitDir = 0;
		double LastLogMs = -1000.0;
				/** A value a step noted when it began (gold, strength...), to compare with what it should become; -1 = none. */
				int32 Mark = -1;
						/** Game time (ms) of the last elixir the probe drank (the dragons' fight): the use is a script, the new life shows a frame later. */
						double LastDrinkMs = -100000.0;
						/** Game time (ms) a wait step ends; -1 = not waiting. */
						double WaitUntilMs = -1.0;
						/** AddHitAndPickup: blows struck at the container so far (each one that did not land is struck a pixel nearer). */
						int32 Swings = 0;
						/** A monster has died and left loot on the screen of the current sweep (so the sweep did something). */
						bool bSawDrop = false;
						/** Game time (ms) the loot of the current sweep began to lie there; -1 = none. */
						double LootSinceMs = -1.0;
						/** AddFeud: when Dink came onto the feud's screen (game ms; -1 off it). */
						double FeudSinceMs = -1.0;
		/** BowDuel: game time (ms) Seth's bomb wind-up was first seen (-1 = none), the draw began (-1 = not drawing), arrows let go, draws given up. */
		double BombStartMs = -1.0;
		double DrawStartMs = -1.0;
		int32 Arrows = 0;
		int32 Aborts = 0;
		/** BowDuel: the cell Dink walks to and stands on to draw (-1 = none), chosen at most every 100 ms. */
		int32 BowGoal = -1;
		double BowGoalMs = -1000.0;
		/** StallBreak: the monsters' hit points summed, and since when they have not changed (game ms). */
		int32 StallHp = -1;
		double StallSinceMs = -1.0;
		/**
		 * SquadFight's own stall clock (FSquadOpts::PressAfterSec): the monsters' summed hit points, their number and Dink's life as last seen,
		 * since when they have not changed and when SquadFight last saw them (game ms); whether it presses, and Dink's life when it began.
		 */
		int32 SquadStallKey = -1;
		double SquadStallSinceMs = 0.0;
		double SquadSeenMs = -1.0e9;
		bool bSquadPress = false;
		int32 SquadPressLife = 0;
		/**
		 * KiteFight's stall clock (FFightOpts::UnstickAfterSec): since when every step Dink was sent on has not moved him, when KiteFight last
		 * ran (game ms), and whether a step that does not move him now makes its cell a wall.
		 */
		double KiteStuckSinceMs = 0.0;
		double KiteSeenMs = -1.0e9;
		bool bKiteUnstick = false;
	};

	/**
	 * Knobs of KiteFight beyond the cult's (the defaults are the cult's behaviour exactly, so chapter 2 plays as before).
	 * bNoStrike: keep away, never hit anything (two monsters that have targeted each other kill each other: en-bong.c main
	 * targets get_sprite_with_this_brain(9), so a player who stays out of it takes no part). StandDist: with every threat that
	 * far away he stands still. Pull: a neutral sprite he strikes first (a peaceful goblin: its `hit` makes only it hostile).
	 * Wanderers: peaceful brain-16 sprites with touch damage are kept away from. PaceFactor: chasers' pace for the safety
	 * test (a diagonal step moves x and y by the full speed, D:5640: 1.41 times a straight one). FireLeadSec: extra
	 * distance a strike needs, in seconds of the chaser's walking. Goto: walk to these pixels (a drop) when it is safe.
	 */
	struct FFightOpts
	{
		bool bNoStrike = false;
		double StandDist = 0.0;
		int32 Pull = 0;
		bool bWanderers = false;
		double PaceFactor = 1.0;
		double FireLeadSec = 0.0;
		/** Room to the screen edge a strike needs behind him (50: the chasers rush him after a hit). */
		double MinEdge = 50.0;
		/** Strikes only a target with at most this many hitpoints (the first fireball does 6 at least: a lone Bong with 6 left dies of it and cannot hunt him). */
		int32 StrikeMaxHp = MAX_int32;
		/** A chaser that has not targeted Dink hurts by touch only: keep this far (centre to centre) from it instead of its attack reach. 0 = off. */
		double WanderDist = 0.0;
		/** Extra standoff, in seconds of the threat's walking, on top of its attack reach (a wanderer closes 85 px in a second: a bare reach leaves him boxed in). */
		double PaceMarginSec = 0.0;
		/** With no safe cell at all he walks to the reachable cell farthest from the threats instead of standing (cornered, he was touched to death). */
		bool bFlee = false;
		/** Ch6 only: static walkability plus exact current script-touch exclusion. */
		bool bContactSafeFlee = false;
		/** Dink keeps inside this rectangle of engine pixels (cells outside it are walls for him), and prefers (OpenWeight) and strikes only from cells with room to run. */
		bool bArena = false;
		FIntRect Arena = FIntRect(0, 0, 640, 400);
		double OpenWeight = 0.0;
		bool bGoto = false;
		/** Go for the Goto spot even when the clock says a threat could reach it first (a wanderer that is not after him: the worst is a touch of 5). */
		bool bForceGoto = false;
		/** A cell the threat cannot walk to (another walled-off part of the screen: SCR_480's pen) has no time limit: he may stand and fire across the fence. */
		bool bWalkReach = false;
		FIntPoint GotoAt = FIntPoint(0, 0);
		/**
		 * The stall clock (0 = off). A walk step that the pawn refuses (the checked teleport finds the capsule against something the 1997
		 * hardness does not have) only marks its cell a wall when Dink lands more than 3 px from where he was sent, and one frame's step is
		 * 3 px: a refused step is tried again every frame. When no step has moved him for this many seconds, every step that does not move
		 * him makes the path's next cell a wall for the rest of the fight, so the walk is planned round it.
		 */
		double UnstickAfterSec = 0.0;
	};

	/** Knobs of FCtx::OrbitFight (the knights: three chasers that cannot be out-fought on foot). */
	struct FOrbitOpts
	{
		/** The track: an ellipse RadiusX wide and Radius high round (CentreX, CentreY). */
		double CentreX = 322.0, CentreY = 200.0, Radius = 178.0;
		/** Horizontal half-axis (the track is an ellipse Radius px high). */
		double RadiusX = 272.0;
		/** How far ahead on the track (px) Dink aims: he runs the circle at 180 px/s while the chasers, who steer at where he is, settle on a smaller circle inside it. */
		double LookPx = 70.0;
		/** A chaser closer than this (Chebyshev px) is in blow range: stop everything and run from it. */
		double Danger = 95.0;
		/** A charged fireball goes along a row or column through a chaser (px off the line). */
		double LineTol = 14.0;
		/** Seconds the cast animation holds him. */
		double CastHoldSec = 0.25;
		/** He fires only with every chaser at least this far (Chebyshev px): the cast holds him still and they close in meanwhile. */
		double FireClear = 108.0;
	};

	/** Knobs of FCtx::DuelFight (the melee duel). */
	struct FDuelOpts
	{
		/** Pixels kept from the touch box and the blow's box, on top of the capsule. */
		double Margin = 3.0;
		/** The other sprites that hurt by touch get this much more (a wanderer walks 85 px/s on a diagonal). */
		double WanderMargin = 12.0;
		/** The fist must hit with this much to spare (the target walks while the punch is in the air). */
		double FistMargin = 4.0;
		/**
		 * A monster's attack cannot begin before its attack_wait: a punch (the 0.4 s lock) plus the step out of the blow's box (0.2 s) plus
		 * 60 ms must fit between now and the blow, which lands (frames before the special one x frame delay) after the attack starts. 0 = from
		 * the monster's own animation: 660 ms less that delay (gs 385, gh 285, Mog 410).
		 */
		double GateMs = 0.0;
		/** Hit it at range with a charged fireball while it is farther than this (Chebyshev px); 0 = never. */
		double CastFrom = 0.0;
		/**
		 * The other sprites that hurt by touch (the goblins still walking about: a punch that reaches one makes it hostile too, and its
		 * touch is 8 a time; a goblin sitting down shows a picture whose hardbox is 124 px wide). Each is a chaser of pace speed x 1000 / timing
		 * (x1.42 on a diagonal): he only goes to, and strikes from, cells no such sprite reaches before he has walked there and stood for HoldSec
		 * (0.7 s: the punch locks him 0.4 s), prefers cells with time to spare, and with one that could reach him within FleeSec he walks to the
		 * nearest cell that is safe by that clock first.
		 */
		/** Pull a peaceful target with a fireball first (Pull in the step: brain 16). */
		bool bPull = true;
		/**
		 * The target never swings (the Joppa dragons, brain 10, cast `harm` from where they stand: en-drag.c `attack`): there is no blow's box to keep out
		 * of, so every cell is safe from it; only its touch box (touch_damage) and the other sprites remain. Off = the melee duel of chapter 7 exactly.
		 */
		bool bCaster = false;
		/**
		 * Do not strike, wait or cast within AvoidR px (Chebyshev) of this point: the last goblin's death starts Mog's scene (s3-mog.c: Dink
		 * frozen for ~5 s, Mog created at 317,301 with touch damage 8), and a Dink frozen next to him is touched every 0.4 s. 0 = off.
		 */
		double AvoidX = 0.0, AvoidY = 0.0, AvoidR = 0.0;
		double FleeSec = 1.3;
		/** Look-ahead (s) at the monster walking on along its heading when standing, and (HoldSec - 0.1) when striking. */
		double TouchSec = 0.35;
		double HoldSec = 0.9;
		/** Stand this far (Chebyshev px) from the monster while nothing can be hit (its attack starts inside sp_distance). */
		double StageCheb = 60.0;
		int32 Range = 0;
		/** Log the choice every this many ms. */
		double LogMs = 100.0;
	};

	/** Knobs of FCtx::SquadFight (several hostile monsters at once: the three knights of SCR_521). */
	struct FSquadOpts
	{
		/** Pixels kept from the touch boxes and the blows' boxes, on top of the capsule. */
		double Margin = 3.0;
		/** The fist must hit with this much to spare. */
		double FistMargin = 4.0;
		/** A monster whose attack_wait is this far ahead (ms) cannot attack within a punch and a step out: 0 = from its own animation (660 less the blow delay). */
		double GateMs = 0.0;
		/** Hit with a charged fireball along a clear row or column while every monster is farther than this (Chebyshev px); 0 = never. */
		double CastFrom = 0.0;
		/** Look-ahead (s) at a monster walking on along its heading when standing, and (HoldSec - 0.1) when striking. */
		double TouchSec = 0.35;
		double HoldSec = 0.9;
		/** Wait this far (Chebyshev px) from the nearest monster outside every blow's box: its attack starts inside sp_distance, so it swings (and the others around it are in its way). */
		double BaitCheb = 58.0;
		/** Strike at all (fists); false = only bait, dodge and cast. */
		bool bStrike = true;
		/** Walks keep this far (Chebyshev px) from every monster unless Dink is already nearer (0 = only the touch boxes). */
		double PathCheb = 0.0;
		/** Below this share of lifemax (0 = never) Dink runs from the squad instead of baiting or striking. */
		double KiteBelow = 0.0;
		/**
		 * A fight in which neither the monsters' hit points nor Dink's life have changed for this many seconds presses (0 = never): the walks may
		 * close in on the squad (PathCheb is lifted), and Dink waits and baits no farther than BaitCheb + 12 px from the nearest monster, so a
		 * strike cell beside one that has given a gate can be reached. It presses until Dink is hurt, then plans as before and the clock starts
		 * again. Off while the plan works: it only acts after a stall longer than any the fight has when it wins.
		 */
		double PressAfterSec = 0.0;
		int32 Range = 0;
		/** Log the choice every this many ms. */
		double LogMs = 100.0;
	};

	/**
	 * Knobs of FCtx::BowDuel (Seth, s7-boss.c: brain 10, he wanders in straight cardinal lines and casts from where he stands; touch 30;
	 * every 2-6 s a bomb on the spot where Dink stood 0.5 s into the wind-up, or "greater harm" 30 that cannot be dodged).
	 */
	struct FBowOpts
	{
		/** Pixels kept from his touch box on top of the touch rule's 2 px and the capsule. */
		double SafeMargin = 16.0;
		/** A draw is let go unshot (and Dink walks off) when his touch box could reach Dink within this many seconds. */
		double AbortSec = 0.45;
		/** Lines of fire are wanted this far (px) from him at least, and at most. */
		double MinDist = 45.0;
		double MaxDist = 340.0;
		/** A full draw held this long without a line is let go and Dink stands elsewhere. */
		double HoldMaxSec = 6.0;
		/** Clearance (Chebyshev px) from the bomb's spot (the explosion's box, 22 x 14, plus its range 30, plus a margin). */
		double BombClear = 70.0;
		/** Drink an elixir (item-eli: life +20) at this life or less: one more harm (30 - defense) must not kill. */
		int32 DrinkAt = 0;
		double LogMs = 250.0;
	};

	struct FCtx
	{
		FProbeState* P = nullptr;
		UWorld* World = nullptr;
		APawn* Pawn = nullptr;
		UDinkStorySubsystem* S = nullptr;
		UDinkDirector* D = nullptr;
		UDinkGameplay* G = nullptr;
		UDinkGreyboxSubsystem* GB = nullptr;
		UDinkFactSubsystem* F = nullptr;

		int32 Fact(const TCHAR* N) const { return F->GetFact(N); }
		bool Idle() const { return !D->GetDink().bFrozen && !S->GetActiveMenu(); }
		/** No procedure is running, waiting or choosing, Dink is free and no menu is open: a moment a 1997 save could hold. */
		bool Quiet() const { return BoundaryViolations().IsEmpty(); }
		/**
		 * A script of the screen's base (sprite 0) or of a placement that the restarted screen starts again (init_scripts, D:11690):
		 * its main, or any of its procedures idling in a plain wait (s2-healp.c's talk ends with `goto mainloop`, so after a talk
		 * the talk keeps running main's wait(500) loop; a load runs that loop from main again).
		 */
		bool RestartedByLoad(const FDinkScriptInstance& I) const
		{
			if (I.Screen != D->GetDink().Screen) { return false; }
			const FDinkSprite* Owner = I.Sprite == 0 ? nullptr : D->FindSprite(I.Sprite);
			if (I.Sprite != 0 && !(Owner && Owner->Origin.IsValid() && Owner->Origin.Screen == I.Screen)) { return false; }
			return I.Procedure == FName(TEXT("main")) || (I.State == EDinkInstanceState::Blocked && I.Block == EDinkBlock::Time);
		}
		/**
		 * What a load of a save taken now would lose of the moment itself. The original's load_game (dink.cpp:1308-1420) kills every
		 * sprite and script and restarts the screen (its base script and place_sprites_game, then init_scripts): a procedure in flight,
		 * a frozen Dink and an open menu are not there after it. (Sprites: SpriteCensus before the save and after a load of it.)
		 */
		FString BoundaryViolations() const
		{
			TArray<FString> Out;
			if (D->GetDink().bFrozen) { Out.Add(TEXT("Dink is frozen")); }
			if (S->GetActiveMenu()) { Out.Add(TEXT("a choice menu is open")); }
			for (const TUniquePtr<FDinkScriptInstance>& I : S->GetInstances())
			{
				// A base or placement main still looping (a healer's idle chatter) starts again with the restarted screen; anything else
				// (a talk, a hit, a spawned scene's main) is not run again by the load.
				if (I->IsAlive() && I->State != EDinkInstanceState::Idle && !RestartedByLoad(*I))
				{
					Out.Add(FString::Printf(TEXT("script %s.%s is in flight (instance %d, sprite %d)"), *I->Script.ToString(), *I->Procedure.ToString(), I->Id, I->Sprite));
				}
			}
			return FString::Join(Out, TEXT("; "));
		}
		/** The live sprites of Dink's screen by script and brain (positions wander; a restarted screen makes the same ones again). */
		TMap<FString, int32> SpriteCensus() const
		{
			TMap<FString, int32> Out;
			const int32 Screen = D->GetDink().Screen;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& Sp = Pair.Value;
				if (Pair.Key == 1 || !Sp.bActive || Sp.bText || Sp.Screen != Screen)
				{
					continue;
				}
				++Out.FindOrAdd(FString::Printf(TEXT("%s/brain %d"), Sp.Script.IsNone() ? TEXT("(no script)") : *Sp.Script.ToString(), Sp.GetProp(TEXT("brain"))));
			}
			return Out;
		}
		/** Time dilation (slomo): the story clock follows the world's. Only while nothing is fought. */
		void Dilate(float Factor) const { UGameplayStatics::SetGlobalTimeDilation(World, Factor); }
		bool Busy() const
		{
			for (const TUniquePtr<FDinkScriptInstance>& I : S->GetInstances())
			{
				if (I->State == EDinkInstanceState::Blocked && I->Block != EDinkBlock::Button)
				{
					return true;
				}
			}
			return false;
		}
		bool OnScreen(int32 Screen) const
		{
			const ADinkScreenVolume* V = GB->GetCurrentScreen();
			return V && V->ScreenNumber == Screen && Fact(TEXT("player_map")) == Screen;
		}
		/** Teleport (walking stand-in) to engine pixel X/Y (with the 20 px bar) on Screen, or the nearest free spot around it. */
		bool Goto(int32 Screen, double X, double Y) const
		{
			const ADinkScreenVolume* Destination = GB->FindScreen(Screen);
			const UCapsuleComponent* Capsule = Pawn ? Pawn->FindComponentByClass<UCapsuleComponent>() : nullptr;
			if (!Destination || !Capsule)
			{
				return false;
			}
			// A successful TeleportTo can synchronously overlap an exit and arrive on another
			// screen. Reject real trigger/capsule intersections before trying a candidate;
			// keep ordinary blocking collision and warp handling authoritative.
			TArray<const UDinkWarpComponent*> Exits;
			for (TObjectIterator<UDinkWarpComponent> It; It; ++It)
			{
				if (It->GetWorld() == World && It->SourceScreen == Screen && It->bTriggerEnabled &&
					It->IsQueryCollisionEnabled() && It->GetGenerateOverlapEvents())
				{
					Exits.Add(*It);
				}
			}
			const FCollisionShape Shape = FCollisionShape::MakeCapsule(
				Capsule->GetScaledCapsuleRadius() + 1.f, Capsule->GetScaledCapsuleHalfHeight() + 1.f);
			const auto TouchesExit = [&](const FVector& Position)
			{
				for (const UDinkWarpComponent* Exit : Exits)
				{
					if (Exit->OverlapComponent(Position, Capsule->GetComponentQuat(), Shape)) { return true; }
				}
				return false;
			};
			for (int32 Ring = 0; Ring <= 8; ++Ring)
			{
				for (int32 K = 0; K < (Ring == 0 ? 1 : 8); ++K)
				{
					const double A = K * PI / 4.0;
					const double Px = X + Ring * 12.0 * FMath::Cos(A);
					const double Py = Y + Ring * 12.0 * FMath::Sin(A);
					if (Px <= 25.0 || Px >= 615.0 || Py <= 5.0 || Py >= 395.0) { continue; }
					const FVector Target = Destination->MapPixelToWorld(Px - 20.0, Py) +
						FVector(0.0, 0.0, Capsule->GetScaledCapsuleHalfHeight() + 2.0);
					if (TouchesExit(Target) || !GB->GotoScreen(Screen, Px - 20.0, Py)) { continue; }
					// TeleportTo has processed overlaps now. Check the actual physical screen,
					// rather than the cached screen/facts which update on the next normal tick.
					const ADinkScreenVolume* Arrived = GB->FindScreenAt(Pawn->GetActorLocation());
					if (Arrived == Destination && !TouchesExit(Capsule->GetComponentLocation())) { return true; }
				}
			}
			return false;
		}
		void Face(int32 Screen, double X, double Y, int32 Dir) const
		{
			static const FIntPoint V[10] = { {0,0}, {-1,1}, {0,1}, {1,1}, {-1,0}, {0,0}, {1,0}, {-1,-1}, {0,-1}, {1,-1} };
			FVector A, B;
			if (D->PixelToWorld(Screen, X, Y, A) && D->PixelToWorld(Screen, X + V[Dir].X * 20.0, Y + V[Dir].Y * 20.0, B))
			{
				Pawn->SetActorRotation(FRotator(0.0, (B - A).Rotation().Yaw, 0.0));
			}
		}
		/**
		 * Physical play layer on (review of PR #160): the bot aims by the 1997 boxes, the layer lands a blow or a pickup only at the
		 * drawn body. Every frame, while Dink's blow is pending (between the key and its hit frame) and the 1997 blow box holds a
		 * target, or Dink stands in a pickup's 1997 touch box, and the layer's own test would not pass, Dink steps to that drawn body
		 * (the closest point AuthoredGeometryMatches uses): his capsule 40 cm off it for a blow (in his reach, out of a foe's touch damage), against it for a pickup, facing it, on
		 * free walkable ground (the side he came from first, then the seven others). A target with no free spot next to its drawn body
		 * is logged once as DINK PROBE LAYER UNREACHABLE (a defect for a human player too). With the layer off this does nothing.
		 */
		void LayerAssist() const
		{
			if (!Pawn || !G->IsPhysicalPlayActive()) return;
			const UCapsuleComponent* Capsule = Pawn->FindComponentByClass<UCapsuleComponent>();
			if (!Capsule) return;
			const FDinkSprite& Me = D->GetDink();
			const bool bSwing = G->HasPendingHit(1);
			// A blow is a lunge: once its hit frame has passed, Dink steps back to the spot the bot chose (its plan, its 1997 grid),
			// unless the bot has moved him since. The bot holds still while its blow is in the air, so a smaller move is the foe's body
			// pushing him: 120 cm (25 Nov 2026, world scale on, chapter 12: a dragon walks 1.27 times as many cm a second in the enlarged
			// world and pushed Dink more than 30 cm during the blow; he stayed beside it, inside its drawn touch, dodging and "evading" for 30 s).
			if (P->bLunged && !G->HasPendingHit(1))
			{
				P->bLunged = false;
				if (FVector::Dist2D(Pawn->GetActorLocation(), P->LungeTo) < 120.0)
				{
					Pawn->SetActorLocation(P->LungeFrom, false, nullptr, ETeleportType::TeleportPhysics);
				}
			}
			const FVector From = Pawn->GetActorLocation();
			// Drawn contact for both (part CreatureReach): a foe that is swinging at Dink (its attack sequence, or its wind-up) while he
			// stands in its drawn reach is dodged: Dink steps straight back out of its reach, as a player would, and does not lunge in.
			auto Swinging = [](const FDinkSprite& Foe)
			{
				const int32 BA = Foe.GetProp(TEXT("base_attack"), -1), Seq = Foe.GetProp(TEXT("seq"));
				return BA > 0 && (Foe.bWindingUp || (Seq > BA && Seq < BA + 10));
			};
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& Foe = Pair.Value;
				FDinkDrawnBody Body;
				if (Pair.Key == 1 || !Foe.bActive || Foe.Screen != Me.Screen || !Foe.Actor.IsValid() || !UDinkGameplay::CreatureDrawnBody(*Foe.Actor, Body)) continue;
				FVector Away;
				double Need = 0.0;
				FVector Near;
				if (Foe.GetProp(TEXT("target")) == 1 && Swinging(Foe) && G->CreatureReachesDink(Foe, Foe.Dir))
				{
					Away = (From - Body.Frame.GetLocation()).GetSafeNormal2D();
					Need = G->CreatureReachRadiusCm(Foe) + 20.0 - FVector::Dist2D(From, Body.Frame.GetLocation());
				}
				// a body that hurts by touch walking into him (a dragon): out of its drawn touch (21 Nov 2026, chapter 12)
				else if (Foe.GetProp(TEXT("touch_damage")) > 0 && Foe.GetProp(TEXT("hitpoints")) > 0 && G->DrawnClosestPoint(Pair.Key, From, Near) &&
					FVector::Dist2D(From, Near) < Capsule->GetScaledCapsuleRadius() + 25.0)
				{
					Away = (From - Near).GetSafeNormal2D();
					if (Away.IsNearlyZero()) Away = (From - Body.Frame.GetLocation()).GetSafeNormal2D();
					Need = Capsule->GetScaledCapsuleRadius() + 70.0 - FVector::Dist2D(From, Near);
				}
				else continue;
				// A lunge that the foe walks into is called off: back to the spot the bot chose (its 1997 grid, out of the touch box), not a
				// short step back from the lunge's end (25 Nov 2026, world scale on, chapter 12: a dragon walks 1.27 times as many cm a second
				// in the enlarged world, reached Dink inside the lunge, and the 46 cm steps from there kept him in its touch for 30 s while
				// the bot "evaded" beside it).
				if (P->bLunged)
				{
					P->bLunged = false;
					Pawn->SetActorLocation(P->LungeFrom, false, nullptr, ETeleportType::TeleportPhysics);
					UE_LOG(LogTemp, Display, TEXT("DINK PROBE LAYER DODGE: sprite %d (%s) on screen %d: the lunge called off, back to the bot's spot"), Pair.Key, *Foe.Script.ToString(), Me.Screen);
					return;
				}
				FCollisionQueryParams DodgeParams(SCENE_QUERY_STAT(DinkProbeLayerDodge), false, Pawn);
				DodgeParams.AddIgnoredActor(Foe.Actor.Get());
				for (const int32 K : { 0, 1, -1, 2, -2 })
				{
					const FVector Spot = From + Away.RotateAngleAxis(30.0 * K, FVector::UpVector) * FMath::Max(Need, 20.0);
					FHitResult Block;
					if (World->SweepSingleByChannel(Block, From, Spot, Capsule->GetComponentQuat(), ECC_Pawn, FCollisionShape::MakeCapsule(Capsule->GetScaledCapsuleRadius() - 2.0, Capsule->GetScaledCapsuleHalfHeight() - 2.0), DodgeParams) && Block.bBlockingHit) continue;
					Pawn->SetActorLocation(Spot, false, nullptr, ETeleportType::TeleportPhysics);
					P->bLunged = false;
					UE_LOG(LogTemp, Display, TEXT("DINK PROBE LAYER DODGE: sprite %d (%s) swings on screen %d: %.0f cm back"), Pair.Key, *Foe.Script.ToString(), Me.Screen, FMath::Max(Need, 20.0));
					return;
				}
			}
			const int32 Ax = FMath::RoundToInt32(Me.X), Ay = FMath::RoundToInt32(Me.Y);
			int32 Best = 0;
			bool bBestHit = false;
			double BestDist = TNumericLimits<double>::Max();
			FVector BestPoint = FVector::ZeroVector;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& T = Pair.Value;
				if (Pair.Key == 1 || !T.bActive || T.Screen != Me.Screen) continue;
				// a foe with a drawn reach: the bot waits outside it (KiteAndPunch), beyond the 1997 fist box, so a swing at it while
				// facing it from there is aimed at it too
				bool bAimed = false;
				if (bSwing && T.Actor.IsValid() && T.GetProp(TEXT("base_attack"), -1) != -1)
				{
					const double Reach = G->CreatureReachRadiusCm(T);
					const FVector To = (T.Actor->GetActorLocation() - From) * FVector(1, 1, 0);
					bAimed = Reach > 0.0 && To.Size() < Reach + 120.0 && FVector::DotProduct(To.GetSafeNormal(), Pawn->GetActorForwardVector().GetSafeNormal2D()) > 0.5;
				}
				// (a sprite with no script and no hit points, a fence or a rock in the 1997 blow box, is nothing a blow does anything to)
				const bool bHit = bSwing && (T.GetProp(TEXT("nohit")) != 1 || !T.Script.IsNone()) && (!T.Script.IsNone() || T.GetProp(TEXT("hitpoints")) > 0) &&
					(bAimed || G->LegacyHitBoxContains(T, Ax, Ay, Me.Dir, Me.GetProp(TEXT("range"))));
				bool bTouch = false;
				int32 L = 0, Tp = 0, R = 0, B = 0;
				if (!bHit && T.GetProp(TEXT("touch_damage")) == -1 && !T.Script.IsNone() && G->GetHardbox(T, L, Tp, R, B))
					bTouch = Ax >= L - 8 && Ax <= R + 8 && Ay >= Tp - 8 && Ay <= B + 8;
				if ((!bHit && !bTouch) || G->DrawnInteractionLands(Pair.Key, bHit) || (bHit && Swinging(T))) continue;
				FVector Near;
				if (!G->DrawnClosestPoint(Pair.Key, From, Near)) continue;
				// a living foe first (the bot swings at the monster; a script sprite in the same 1997 box, e.g. a cave's controller, is
				// not what it aims at), then the nearest
				// a foe (brain 9/10 or one with an attack) first, then anything living, then the rest: the family of the Joppa
				// dragon fight stands in the same 1997 box and is not what the bot swings at
				const int32 Brain = T.GetProp(TEXT("brain"));
				const bool bFoe = Brain == 9 || Brain == 10 || T.GetProp(TEXT("base_attack"), -1) != -1;
				const double Dist = FVector::DistSquared2D(Near, From) + (bHit ? (bFoe ? 0.0 : T.GetProp(TEXT("hitpoints")) > 0 ? 1.0e12 : 2.0e12) : 0.0);
				if (Dist < BestDist) { BestDist = Dist; Best = Pair.Key; bBestHit = bHit; BestPoint = Near; }
			}
			if (!Best) return;
			const FDinkSprite* T = D->FindSprite(Best);
			FVector N = (From - BestPoint).GetSafeNormal2D();
			if (N.IsNearlyZero()) N = -Pawn->GetActorForwardVector().GetSafeNormal2D();
			const double Radius = Capsule->GetScaledCapsuleRadius();
			FCollisionQueryParams Params(SCENE_QUERY_STAT(DinkProbeLayerAssist), false, Pawn);
			if (T && T->Actor.IsValid()) Params.AddIgnoredActor(T->Actor.Get());
			const FCollisionShape Shape = FCollisionShape::MakeCapsule(Radius - 2.0, Capsule->GetScaledCapsuleHalfHeight() - 2.0);
			static const int32 Order[8] = { 0, 1, -1, 2, -2, 3, -3, 4 };
			// a blow from 40 cm: inside the fist reach (85 cm), outside a foe's touch (5 cm); from 65 cm at a foe with touch damage,
			// which walks on into Dink while his blow is in the air (21 Nov 2026: the cave Bonca bit him at 23-33 cm). Where no spot
			// that far is free (a body pinned in a corner, 22 Nov 2026: SCR_190's duck-bugs), nearer ones, as a player would stand.
			const double FirstGap = T && T->GetProp(TEXT("touch_damage")) > 0 ? 65.0 : 40.0;
			TArray<double> Gaps;
			if (bBestHit) { Gaps = { FirstGap, 40.0, 20.0, 8.0 }; } else { Gaps = { 1.0 }; }
			FString Blocked; // the unreachable report: what stops the nearest spot in each direction
			for (int32 Slot = 0; Slot < Gaps.Num() * 8; ++Slot)
			{
				const double Gap = Gaps[Slot / 8];
				if (Slot >= 8 && Gap >= Gaps[Slot / 8 - 1]) continue;
				const int32 K = Order[Slot % 8];
				const FVector Side = N.RotateAngleAxis(45.0 * K, FVector::UpVector);
				FVector Spot = BestPoint + Side * (Radius + Gap);
				Spot.Z = From.Z;
				const bool bLast = Slot / 8 == Gaps.Num() - 1;
				if (World->OverlapBlockingTestByChannel(Spot, Capsule->GetComponentQuat(), ECC_Pawn, Shape, Params))
				{
					if (bLast)
					{
						TArray<FOverlapResult> Overs;
						World->OverlapMultiByChannel(Overs, Spot, Capsule->GetComponentQuat(), ECC_Pawn, Shape, Params);
						FString What;
						for (const FOverlapResult& O : Overs) if (O.bBlockingHit && O.GetComponent()) What += FString::Printf(TEXT("%s%s.%s"), What.IsEmpty() ? TEXT("") : TEXT("+"), O.GetActor() ? *O.GetActor()->GetName() : TEXT("-"), *O.GetComponent()->GetName());
						Blocked += FString::Printf(TEXT(" %d:%s"), K * 45, What.IsEmpty() ? TEXT("?") : *What);
					}
					continue;
				}
				// walk there, as a player would: the capsule swept from where Dink stands must reach the spot (an overlap test
				// does not see the screen's hardness trimesh; a sweep does, as the character's own moves do)
				FHitResult Block;
				if (World->SweepSingleByChannel(Block, From, Spot, Capsule->GetComponentQuat(), ECC_Pawn, Shape, Params) && Block.bBlockingHit)
				{
					const FVector Reached = Block.bStartPenetrating ? From : Block.Location;
					if (FVector::Dist2D(Reached, BestPoint) > Radius + (bBestHit ? 80.0 : 25.0)) // stopped out of reach
					{
						if (bLast) Blocked += FString::Printf(TEXT(" %d:walk(%s)"), K * 45, Block.GetComponent() ? *FString::Printf(TEXT("%s.%s"), Block.GetActor() ? *Block.GetActor()->GetName() : TEXT("-"), *Block.GetComponent()->GetName()) : TEXT("?"));
						continue;
					}
					Spot = FVector(Reached.X, Reached.Y, From.Z);
				}
				if (bBestHit)
				{
					if (!P->bLunged) P->LungeFrom = From;
					P->bLunged = true;
					P->LungeTo = Spot;
				}
				Pawn->SetActorLocation(Spot, false, nullptr, ETeleportType::TeleportPhysics);
				Pawn->SetActorRotation(FRotator(0.0, (BestPoint - Spot).Rotation().Yaw, 0.0));
				UE_LOG(LogTemp, Display, TEXT("DINK PROBE LAYER ASSIST: %s sprite %d (%s) on screen %d: %.0f cm -> %.0f cm from its drawn body"),
					bBestHit ? TEXT("blow at") : TEXT("pickup of"), Best, T ? *T->Script.ToString() : TEXT("-"), Me.Screen,
					FVector::Dist2D(From, BestPoint), FVector::Dist2D(Spot, BestPoint));
				return;
			}
			const FString Key = FString::Printf(TEXT("%d:%d"), Me.Screen, Best);
			if (!LayerUnreachable.Contains(Key))
			{
				LayerUnreachable.Add(Key);
				UE_LOG(LogTemp, Warning, TEXT("DINK PROBE LAYER UNREACHABLE: screen %d sprite %d script %s origin %s (%s): no free spot beside its drawn body"),
					Me.Screen, Best, T ? *T->Script.ToString() : TEXT("-"), T ? *T->Origin.ToString() : TEXT("-"), bBestHit ? TEXT("blow") : TEXT("pickup"));
				UE_LOG(LogTemp, Display, TEXT("DINK PROBE LAYER UNREACHABLE DETAIL: Dink px %.0f,%.0f at %s; sprite px %.0f,%.0f; drawn point %s; at %.0f cm:%s"),
					Me.X, Me.Y, *From.ToCompactString(), T ? T->X : 0.0, T ? T->Y : 0.0, *BestPoint.ToCompactString(), Radius + Gaps.Last(), *Blocked);
			}
		}
		mutable TSet<FString> LayerUnreachable;
		/** Stands Gap px west of the sprite's hardbox (or on it), facing east (6). */
		bool StandBy(int32 Handle, int32 Gap, bool bOnIt = false) const
		{
			const FDinkSprite* T = D->FindSprite(Handle);
			int32 L = 0, Tp = 0, R = 0, B = 0;
			if (!T)
			{
				return false;
			}
			const double X = bOnIt ? T->X : (G->GetHardbox(*T, L, Tp, R, B) ? L - Gap : T->X - Gap);
			const double Y = T->Y;
			Goto(T->Screen, X, Y);
			Face(T->Screen, X, Y, 6);
			return true;
		}
		/** Stands Gap px below the sprite's hardbox, on its x, facing east (6) as StandBy does: a healer's counter (DinkProbeStandSpot.h, alpha bug A68). */
		bool StandSouthOf(int32 Handle, int32 Gap) const
		{
			const FDinkSprite* T = D->FindSprite(Handle);
			double X = 0.0, Y = 0.0;
			if (!T || !DinkProbeStandSpot::SouthOf(*G, *T, Gap, X, Y))
			{
				return StandBy(Handle, Gap);
			}
			Goto(T->Screen, X, Y);
			Face(T->Screen, X, Y, 6);
			return true;
		}
		int32 Placement(int32 Screen, int32 Index) const { return D->HandleForPlacement(Screen, Index); }
		/**
		 * A player's spacing in a fight: stand Gap px west (or east, if that spot is hard) of the sprite on its
		 * row, face it and punch. A Bonca attacks inside 50 px and its reach ends at 47; Dink's fist reaches 62.
		 * Hold > 0: Dink already within Hold px of his spot stays where he is (no teleport), so a target that jitters in place (a duck against a corner) is
		 * not followed pixel by pixel through the punch.
		 */
		bool KiteAndPunch(int32 Handle, int32 Gap, bool bPunch = true, int32 Hold = 0) const
		{
			const FDinkSprite* T = D->FindSprite(Handle);
			if (!T || !T->bActive)
			{
				return false;
			}
			const int32 X = FMath::RoundToInt32(T->X), Y = FMath::RoundToInt32(T->Y);
			// Physical play layer, part CreatureReach (drawn contact for both): a foe's blow reaches as far as its drawn body plus its
			// weapon, which for a long Bonca is more than the 1997 spacing. Wait outside that reach; the blow itself is a lunge to
			// the drawn body (LayerAssist) and back. Layer off: the 1997 spacing, unchanged.
			if (const double Reach = T->GetProp(TEXT("base_attack"), -1) != -1 ? G->CreatureReachRadiusCm(*T) : 0.0; Reach > 0.0)
			{
				FVector A, B;
				if (D->PixelToWorld(T->Screen, X, Y, A) && D->PixelToWorld(T->Screen, X + 10, Y, B) && FVector::Dist2D(A, B) > 1.0)
				{
					const int32 Was = Gap;
					Gap = FMath::Max(Gap, FMath::CeilToInt32((Reach + 30.0) / (FVector::Dist2D(A, B) / 10.0)));
					static int32 LastGapLogged = -1;
					if (LastGapLogged != Handle * 1000 + Gap) { LastGapLogged = Handle * 1000 + Gap; UE_LOG(LogTemp, Display, TEXT("DINK PROBE LAYER GAP: sprite %d reach %.0f cm, %.1f cm/px: gap %d -> %d px"), Handle, Reach, FVector::Dist2D(A, B) / 10.0, Was, Gap); }
				}
			}
			// West, east, then (cornered) the far side of the screen: never within its touch box.
			bool bPlaced = false;
			bool bWest = true;
			if (Hold > 0)
			{
				const FDinkSprite& Dk = D->GetDink();
				for (const int32 Side : { -1, 1 })
				{
					if (Dk.Screen == T->Screen && FMath::Abs(Dk.X - (X + Side * Gap)) <= Hold && FMath::Abs(Dk.Y - Y) <= Hold)
					{
						bPlaced = true;
						bWest = Side < 0;
						Face(T->Screen, Dk.X, Dk.Y, bWest ? 6 : 4);
						break;
					}
				}
			}
			for (const int32 Side : { -1, 1 })
			{
				if (bPlaced)
				{
					break;
				}
				const double Px = X + Side * Gap;
				if (Px > 25.0 && Px < 615.0 && Clear(T->Screen, FMath::RoundToInt32(Px), Y) && GB->GotoScreen(T->Screen, Px - 20.0, Y))
				{
					G->SyncDinkFromActor();
					const FDinkSprite& Dk = D->GetDink();
					if (FMath::Abs(Dk.X - Px) < 6.0 && FMath::Abs(Dk.Y - Y) < 6.0)
					{
						bPlaced = true;
						bWest = Side < 0;
						Face(T->Screen, Px, Y, bWest ? 6 : 4);
						break;
					}
				}
			}
			if (!bPlaced)
			{
				// Back off to the farthest clear spot and let it come.
				const FIntPoint Spots[] = { {X < 320 ? 520 : 120, Y}, {X < 320 ? 520 : 120, Y < 200 ? 300 : 100}, {320, Y < 200 ? 300 : 100} };
				for (const FIntPoint& Spot : Spots)
				{
					if (Clear(T->Screen, Spot.X, Spot.Y) && GB->GotoScreen(T->Screen, Spot.X - 20.0, Spot.Y))
					{
						break;
					}
				}
				return true;
			}
			G->SyncDinkFromActor();
			S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: Dink %.0f,%.0f life %d; %d at %d,%d hp %d target %d seq %d"), D->GetDink().X, D->GetDink().Y,
				Fact(TEXT("life")), Handle, X, Y, T->GetProp(TEXT("hitpoints")), T->GetProp(TEXT("target")), T->GetProp(TEXT("seq"))));
			// One punch per swing: the original lets Dink attack again only when the punch animation is over.
			// (This was a function-level static that outlived the PIE session: leftover state between runs.)
			if (!bPunch)
			{
				return true;
			}
			// Physical play layer (drawn contact for both): a blow is a lunge into the foe's reach, so a player strikes between its
			// swings: not while it is swinging (its attack sequence) or winding up, so its blow meets air outside its reach.
			if (const int32 BaseAttack = T->GetProp(TEXT("base_attack"), -1); BaseAttack > 0 && G->CreatureReachRadiusCm(*T) > 0.0)
			{
				const int32 Seq = T->GetProp(TEXT("seq"));
				if (T->bWindingUp || (Seq > BaseAttack && Seq < BaseAttack + 10))
				{
					return true;
				}
			}
			if (S->GetNowMs() >= P->NextPunchMs && ArmFists())
			{
				G->PlayerAttack();
				P->NextPunchMs = S->GetNowMs() + 450.0;
			}
			return true;
		}

		// ---- A ranged fight on foot (Jack): walk at Dink's speed, keep clear of the chaser, cast along a clear line ----

		static constexpr int32 Cell = 6;
		static constexpr int32 Cols = 100; // engine x 20..619
		static constexpr int32 Rows = 67;  // y 0..401
		static constexpr int32 WalkRadius = 10;
		/** Dink walks dinkspeed 3 px per 60 Hz frame (dink.cpp D:17311-17318): 180 px/s. */
		static constexpr double WalkPxPerMs = 0.18;

		static FIntPoint CellCentre(int32 I) { return FIntPoint(20 + Cell / 2 + (I % Cols) * Cell, Cell / 2 + (I / Cols) * Cell); }
		static int32 CellAt(double X, double Y)
		{
			const int32 Cx = FMath::Clamp(FMath::FloorToInt32((X - 20.0) / Cell), 0, Cols - 1);
			const int32 Cy = FMath::Clamp(FMath::FloorToInt32(Y / Cell), 0, Rows - 1);
			return Cy * Cols + Cx;
		}
		void BuildGrid(int32 Screen) const
		{
			const int32 Vision = Fact(TEXT("vision"));
			if (P->GridScreen == Screen && P->GridVision == Vision && P->Free.Num() == Cols * Rows)
			{
				return;
			}
			P->GridScreen = Screen;
			P->GridVision = Vision;
			P->Free.Init(0, Cols * Rows);
			TArray<FBox> Triggers;
			for (TObjectIterator<UDinkWarpComponent> It; It; ++It)
			{
				if (It->GetWorld() == World && It->SourceScreen == Screen && It->bTriggerEnabled)
				{
					Triggers.Add(It->Bounds.GetBox().ExpandBy(FVector(Pawn->GetSimpleCollisionRadius() + 20.0, Pawn->GetSimpleCollisionRadius() + 20.0, 0.0)));
				}
			}
			for (int32 I = 0; I < Cols * Rows; ++I)
			{
				const FIntPoint C = CellCentre(I);
				if (C.X < 20 + WalkRadius || C.X > 619 - WalkRadius || C.Y < WalkRadius || C.Y > 399 - WalkRadius)
				{
					continue;
				}
				bool bFree = true;
				for (int32 Dy = -WalkRadius; Dy <= WalkRadius && bFree; Dy += 4)
				{
					for (int32 Dx = -WalkRadius; Dx <= WalkRadius && bFree; Dx += 4)
					{
						bFree = G->GetHard(Screen, C.X + Dx, C.Y + Dy) == 0;
					}
				}
				// Walking into a warp trigger (the door, the stairs) leaves the screen, and with it the fight; the
				// trigger reaches past its hardbox, so ask the world for the real boxes (plus the capsule).
				if (bFree)
				{
					FVector At;
					if (D->PixelToWorld(Screen, C.X, C.Y, At))
					{
						for (const FBox& Box : Triggers)
						{
							bFree = bFree && !(At.X >= Box.Min.X && At.X <= Box.Max.X && At.Y >= Box.Min.Y && At.Y <= Box.Max.Y);
						}
					}
				}
				P->Free[I] = bFree ? 1 : 0;
			}
		}
		/** Walking distance (px) from Start over free cells, 8 neighbours; Dist < 0 = unreachable. Parent for paths. */
		void WalkDistances(int32 Start, double StartCost, TArray<double>& Dist, TArray<int32>* Parent) const
		{
			Dist.Init(-1.0, Cols * Rows);
			if (Parent)
			{
				Parent->Init(INDEX_NONE, Cols * Rows);
			}
			// Start from the nearest free cell (the sprite may stand closer to a wall than WalkRadius).
			if (!P->Free[Start])
			{
				int32 Best = INDEX_NONE;
				double BestD = 0.0;
				const FIntPoint S0 = CellCentre(Start);
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (P->Free[I])
					{
						const double Dd = FVector2D::Distance(FVector2D(CellCentre(I)), FVector2D(S0));
						if (Best == INDEX_NONE || Dd < BestD)
						{
							Best = I;
							BestD = Dd;
						}
					}
				}
				if (Best == INDEX_NONE)
				{
					return;
				}
				StartCost += BestD;
				Start = Best;
			}
			typedef TPair<double, int32> FNode;
			TArray<FNode> Heap;
			Dist[Start] = StartCost;
			Heap.HeapPush(FNode(StartCost, Start), [](const FNode& A, const FNode& B) { return A.Key < B.Key; });
			while (Heap.Num() > 0)
			{
				FNode N;
				Heap.HeapPop(N, [](const FNode& A, const FNode& B) { return A.Key < B.Key; });
				if (N.Key > Dist[N.Value] + 1e-9)
				{
					continue;
				}
				const int32 Cx = N.Value % Cols, Cy = N.Value / Cols;
				for (int32 Dy = -1; Dy <= 1; ++Dy)
				{
					for (int32 Dx = -1; Dx <= 1; ++Dx)
					{
						const int32 Nx = Cx + Dx, Ny = Cy + Dy;
						if ((Dx == 0 && Dy == 0) || Nx < 0 || Ny < 0 || Nx >= Cols || Ny >= Rows)
						{
							continue;
						}
						const int32 J = Ny * Cols + Nx;
						// Diagonal steps only between free orthogonal neighbours (no cutting wall corners).
						if (!P->Free[J] || (Dx != 0 && Dy != 0 && (!P->Free[Cy * Cols + Nx] || !P->Free[Ny * Cols + Cx])))
						{
							continue;
						}
						const double D2 = N.Key + (Dx != 0 && Dy != 0 ? Cell * UE_SQRT_2 : Cell);
						if (Dist[J] < 0.0 || D2 < Dist[J] - 1e-9)
						{
							Dist[J] = D2;
							if (Parent)
							{
								(*Parent)[J] = N.Value;
							}
							Heap.HeapPush(FNode(D2, J), [](const FNode& A, const FNode& B) { return A.Key < B.Key; });
						}
					}
				}
			}
		}
		/** Hardboxes (inflated by a missile's range, 10) of every live sprite on Screen but Dink and the target. */
		TArray<FIntRect> MissileObstacles(int32 Screen, int32 Target) const
		{
			TArray<FIntRect> Out;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				int32 L, Tp, R, B;
				if (Pair.Key == 1 || Pair.Key == Target || !O.bActive || O.bText || O.Screen != Screen || O.GetProp(TEXT("nohit")) == 1 || O.bNoTouch
					|| !G->GetHardbox(O, L, Tp, R, B))
				{
					continue;
				}
				Out.Add(FIntRect(L - 10, Tp - 10, R + 10, B + 10));
			}
			return Out;
		}
		/**
		 * Would a fireball thrown from (X, Y) towards Dir (2, 4, 6, 8) reach the target's hardbox? item-fb.c starts it 30 px
		 * ahead of Dink for 4 and 6, at Dink for 2 and 8, 6 px a frame; missile_brain (D:14240) ends it on any hardness but
		 * low (2) and on the first live sprite whose hardbox, inflated by its range (10), holds it.
		 */
		bool LineClear(int32 Screen, int32 X, int32 Y, int32 Dir, int32 Target, const TArray<FIntRect>& Obstacles) const
		{
			const FDinkSprite* T = D->FindSprite(Target);
			int32 TL = 0, TT = 0, TR = 0, TB = 0;
			if (!T || !G->GetHardbox(*T, TL, TT, TR, TB))
			{
				return false;
			}
			const FIntRect Box(TL - 10, TT - 10, TR + 10, TB + 10);
			const FIntPoint Step = Dir == 6 ? FIntPoint(6, 0) : Dir == 4 ? FIntPoint(-6, 0) : Dir == 2 ? FIntPoint(0, 6) : FIntPoint(0, -6);
			FIntPoint M(X + (Dir == 6 ? 30 : Dir == 4 ? -30 : 0), Y);
			for (int32 N = 0; N < 120 && M.X > 0 && M.X < 640 && M.Y > -20 && M.Y < 420; ++N, M += Step)
			{
				if (M.X >= Box.Min.X && M.X <= Box.Max.X && M.Y >= Box.Min.Y && M.Y <= Box.Max.Y)
				{
					return true;
				}
				const int32 Hard = G->GetHard(Screen, M.X, M.Y);
				if (Hard != 0 && Hard != 2)
				{
					return false;
				}
				for (const FIntRect& R : Obstacles)
				{
					if (M.X >= R.Min.X && M.X <= R.Max.X && M.Y >= R.Min.Y && M.Y <= R.Max.Y)
					{
						return false;
					}
				}
			}
			return false;
		}
		/** No hardness on the straight way from A to B, 8 px either side (a walker of Jack's width). */
		bool StraightClear(int32 Screen, double Ax, double Ay, double Bx, double By) const
		{
			const FVector2D A(Ax, Ay), B(Bx, By);
			const double Len = FVector2D::Distance(A, B);
			if (Len < 1.0)
			{
				return true;
			}
			const FVector2D Dir = (B - A) / Len;
			const FVector2D Side(-Dir.Y, Dir.X);
			for (double Tt = 0.0; Tt <= Len; Tt += 3.0)
			{
				for (const double Off : { -8.0, 0.0, 8.0 })
				{
					const FVector2D Q = A + Dir * Tt + Side * Off;
					if (G->GetHard(Screen, FMath::RoundToInt32(Q.X), FMath::RoundToInt32(Q.Y)) != 0)
					{
						return false;
					}
				}
			}
			return true;
		}
		/** The pawn's capsule radius in this screen's pixels: the touch box gets it added in 3D (CapsuleMarginPixels). */
		double CapsulePx(int32 Screen, double X, double Y) const
		{
			FVector A, B;
			if (!D->PixelToWorld(Screen, X, Y, A) || !D->PixelToWorld(Screen, X + 10.0, Y, B))
			{
				return 0.0;
			}
			const double CmPerPixel = FVector::Dist2D(A, B) / 10.0;
			return CmPerPixel > KINDA_SMALL_NUMBER ? Pawn->GetSimpleCollisionRadius() / CmPerPixel : 0.0;
		}
		/**
		 * The Jack fight as a player plays it. Dink walks (at most 180 px/s, over walkable pixels) and never comes nearer
		 * the chaser than his touch box plus a margin, choosing spots he reaches well before Jack. With the spell charged
		 * he walks to the nearest such spot level with Jack (row or column) that has a clear line, faces him and casts;
		 * after a cast he stands for the cast animation (item-fb.c sp_nocontrol). While Jack has not been hit yet (he
		 * sits and strolls, brain 16, harmless) and no line is clear, Dink walks up and punches him once to start the fight.
		 */
		/** For every cell the share of free cells within 12 cells (72 px): 1 = open ground, small = a dead end, a corridor, a pocket. */
		void OpennessMap(TArray<float>& Out) const
		{
			TArray<int32> Sum;
			Sum.Init(0, (Cols + 1) * (Rows + 1));
			for (int32 Y = 0; Y < Rows; ++Y)
			{
				for (int32 X = 0; X < Cols; ++X)
				{
					Sum[(Y + 1) * (Cols + 1) + X + 1] = P->Free[Y * Cols + X] + Sum[Y * (Cols + 1) + X + 1] + Sum[(Y + 1) * (Cols + 1) + X] - Sum[Y * (Cols + 1) + X];
				}
			}
			Out.SetNumUninitialized(Cols * Rows);
			for (int32 I = 0; I < Cols * Rows; ++I)
			{
				const int32 Cx = I % Cols, Cy = I / Cols;
				const int32 X0 = FMath::Max(Cx - 12, 0), X1 = FMath::Min(Cx + 13, Cols), Y0 = FMath::Max(Cy - 12, 0), Y1 = FMath::Min(Cy + 13, Rows);
				Out[I] = float(Sum[Y1 * (Cols + 1) + X1] - Sum[Y0 * (Cols + 1) + X1] - Sum[Y1 * (Cols + 1) + X0] + Sum[Y0 * (Cols + 1) + X0]) / 625.0f;
			}
		}
		void KiteAndCast(int32 Handle) const
		{
			const FDinkSprite* T = D->FindSprite(Handle);
			if (!T || !T->bActive)
			{
				return;
			}
			G->SyncDinkFromActor();
			const FDinkSprite& Dk = D->GetDink();
			const int32 Screen = T->Screen;
			const double Now = S->GetNowMs();
			const double Dt = P->LastWalkMs < 0.0 ? 17.0 : FMath::Clamp(Now - P->LastWalkMs, 0.0, 100.0);
			P->LastWalkMs = Now;
			if (Now < P->HoldUntilMs)
			{
				return;
			}
			BuildGrid(Screen);
			TArray<float> Open;
			OpennessMap(Open);
			int32 HL = 0, HT = 0, HR = 0, HB = 0;
			G->GetHardbox(*T, HL, HT, HR, HB);
			const int32 HL0 = HL, HT0 = HT, HR0 = HR, HB0 = HB; // the 1997 box: where a fireball is aimed from
			// Physical play layer (part Touch): his touch is his drawn body, which on this screen's layout scale stands out of his
			// 1997 box (21 Nov 2026: he touched Dink 17 px below his sprite point). Keep clear of the larger of the two.
			if (G->IsPhysicalPlayActive() && T->Actor.IsValid())
			{
				FDinkDrawnBody Body;
				FVector A, B;
				if (UDinkGameplay::CreatureDrawnBody(*T->Actor, Body) && D->PixelToWorld(T->Screen, T->X, T->Y, A) && D->PixelToWorld(T->Screen, T->X + 10, T->Y, B) && FVector::Dist2D(A, B) > 1.0)
				{
					const double CmPerPx = FVector::Dist2D(A, B) / 10.0;
					const FVector Off = Body.Frame.GetLocation() - A;
					const double Half = FMath::Max(Body.Extent.X, Body.Extent.Y) / CmPerPx;
					const FVector Px = (B - A).GetSafeNormal2D();
					const double Cx = T->X + FVector::DotProduct(Off, Px) / CmPerPx;
					const double Cy = T->Y + FVector::DotProduct(Off, FVector(-Px.Y, Px.X, 0.0)) / CmPerPx * (D->PixelToWorld(T->Screen, T->X, T->Y + 10, B) && FVector::DotProduct(B - A, FVector(-Px.Y, Px.X, 0.0)) < 0 ? -1.0 : 1.0);
					HL = FMath::Min(HL, FMath::FloorToInt32(Cx - Half)); HR = FMath::Max(HR, FMath::CeilToInt32(Cx + Half));
					HT = FMath::Min(HT, FMath::FloorToInt32(Cy - Half)); HB = FMath::Max(HB, FMath::CeilToInt32(Cy + Half));
					static FIntRect LastLogged;
					if (LastLogged != FIntRect(HL, HT, HR, HB)) { LastLogged = FIntRect(HL, HT, HR, HB);
						UE_LOG(LogTemp, Display, TEXT("DINK PROBE LAYER CLEARANCE: sprite %d at %.0f,%.0f: 1997 box %d,%d-%d,%d, with its drawn body (%.0f x %.0f cm, %.1f cm/px) %d,%d-%d,%d"),
							Handle, T->X, T->Y, HL0, HT0, HR0, HB0, Body.Extent.X * 2, Body.Extent.Y * 2, CmPerPx, HL, HT, HR, HB); }
				}
			}
			const bool bChasing = T->GetProp(TEXT("brain")) == 9;
			// A chaser made by create_sprite has base_attack 0, and pill_brain (D:12933) treats seq 0 as "still attacking":
			// when his walk cycle ends he stands still until a script changes his sequence again (his `hit` does). The
			// original's behaviour, kept; a player can walk past him then.
			bool bStalled = bChasing && T->GetProp(TEXT("seq")) == 0 && T->GetProp(TEXT("base_attack"), -1) == 0;
			// Physical play layer on: a chaser that has not moved for 3 s stands as still as a stalled one (21 Nov 2026: Jack stood at
			// 155,173 for 280 s walking into a wall while the bot waited for him to come)
			if (G->IsPhysicalPlayActive() && bChasing)
			{
				const FVector2D At2(T->X, T->Y);
				if (FVector2D::Distance(At2, P->ChaserAt) > 2.0) { P->ChaserAt = At2; P->ChaserMovedMs = S->GetNowMs(); }
				else if (S->GetNowMs() - P->ChaserMovedMs > 3000.0) bStalled = true;
			}
			// Touch: Jack's hardbox + 2 px + the capsule radius holds Dink (RunThroughTouchDamageList); keep 20 px more
			// (6 while he stands still).
			const double TouchPx = 2.0 + CapsulePx(Screen, Dk.X, Dk.Y);
			// 34 px while he walks: paths are planned against where he stands now, and he closes in at a third of Dink's pace while
			// Dink walks round him (20 was enough for one random stream and not for the one A25's hit-blood draws give, 16 Nov 2026).
			const double Reach = TouchPx + (bStalled ? 6.0 : 34.0);
			auto Clearance = [&](double X, double Y)
			{
				const double Dx = FMath::Max3(HL - X, 0.0, X - HR);
				const double Dy = FMath::Max3(HT - Y, 0.0, Y - HB);
				return FMath::Max(Dx, Dy);
			};
			// Jack walks speed 2 per think. create_sprite gives timing 0 (add_sprite_dumb D:3124; bug A41), so he thinks every 60 Hz
			// frame: 120 px/s, two thirds of Dink's 180. (Before A41 the remake gave him timing 33: 60 px/s, a third.) The probe now fights Jack with the sword (chapter 11).
			const double SpeedRatio = 1.5;
			TArray<double> DistJack, DistDink;
			TArray<int32> Parent;
			WalkDistances(CellAt(T->X, T->Y), 0.0, DistJack, nullptr);
			const int32 DinkCell = CellAt(Dk.X, Dk.Y);
			{
				// Dink's paths never pass through Jack's reach (cells too near him are walls for this search).
				const TArray<uint8> Walkable = P->Free;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					const FIntPoint C = CellCentre(I);
					if (P->Free[I] && I != DinkCell && Clearance(C.X, C.Y) < Reach)
					{
						P->Free[I] = 0;
					}
				}
				WalkDistances(DinkCell, 0.0, DistDink, &Parent);
				P->Free = Walkable;
			}
			// A chaser that has stood on one spot for 3 s does not race Dink to a cell (it stands until a script or a hit moves it again).
			if (FVector2D::Distance(P->KiteTargetAt, FVector2D(T->X, T->Y)) > 1.0)
			{
				P->KiteTargetAt = FVector2D(T->X, T->Y);
				P->KiteTargetStillSinceMs = Now;
			}
			const bool bStandingStill = Now - P->KiteTargetStillSinceMs > 3000.0;
			auto Safe = [&](int32 I)
			{
				const FIntPoint C = CellCentre(I);
				return P->Free[I] && DistDink[I] >= 0.0 && Clearance(C.X, C.Y) >= Reach
					&& (!bChasing || bStalled || bStandingStill || DistJack[I] < 0.0 || DistDink[I] / SpeedRatio + 30.0 < DistJack[I]);
			};
			const bool bCharged = Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost"));
			int32 Goal = INDEX_NONE;
			int32 FireDir = 0;
			const TArray<FIntRect> Obstacles = MissileObstacles(Screen, Handle);
			// Two passes: open ground first; if no such cell is level with him (16 Nov 2026: Jack stood in a narrow part of the house and
			// Dink waited, charged, for the rest of the step), any walkable cell will do.
			// A third pass, only at a chaser that has stood still for 3 s: 60 px (50 stalled) past his touch box; seen 16 Nov 2026 with Jack
			// standing in SCR_036's south-east corner, where no level cell 90 px off had a clear line.
			for (int32 Pass = 0; bCharged && Goal == INDEX_NONE && Pass < (bStandingStill ? 3 : 2); ++Pass)
			{
				double Best = 0.0;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (!Safe(I) || Open[I] < (Pass == 0 ? 0.4f : 0.0f))
					{
						continue;
					}
					const FIntPoint C = CellCentre(I);
					const double Dx = T->X - C.X, Dy = T->Y - C.Y;
					int32 Dir = 0;
					// with the layer on (its drawn touch keeps fewer cells safe) any line through his 1997 box, which the fireball hits
					const double AlignY = G->IsPhysicalPlayActive() ? FMath::Max(6.0, (HB0 - HT0) * 0.5 - 2.0) : 6.0;
					const double AlignX = G->IsPhysicalPlayActive() ? FMath::Max(6.0, (HR0 - HL0) * 0.5 - 2.0) : 6.0;
					if (FMath::Abs(Dy) <= AlignY && FMath::Abs(Dx) <= 260.0)
					{
						Dir = Dx > 0 ? 6 : 4;
					}
					else if (FMath::Abs(Dx) <= AlignX && FMath::Abs(Dy) <= 260.0)
					{
						Dir = Dy > 0 ? 2 : 8;
					}
					// The fireball makes him a chaser (or wakes him, or sets a stalled one walking again for a cycle): fire from
					// far enough away to walk off before he arrives: 90 px past his touch box, 80 when he stands stalled. (Was 70/40:
					// with A25's draws a stalled Jack woke by the fireball touched Dink 130 ms later, during the cast, 16 Nov 2026.)
					double FireFrom = Pass < 2 ? (bStalled ? 80.0 : 90.0) : (bStalled ? 50.0 : 60.0);
					// layer on: a chaser stuck for 15 s (no spot that far has a clear line) is fired at from nearer
					if (G->IsPhysicalPlayActive() && bStalled && Now - P->ChaserMovedMs > 15000.0) FireFrom = 25.0;
					// layer on: the 1997 box decides where a fireball is aimed from, his drawn body (Clearance) where Dink may stand
					const double Box1997 = FMath::Max(FMath::Max3(double(HL0 - C.X), 0.0, double(C.X - HR0)), FMath::Max3(double(HT0 - C.Y), 0.0, double(C.Y - HB0)));
					if (Dir == 0 || Box1997 < TouchPx + FireFrom || Clearance(C.X, C.Y) < Reach || !LineClear(Screen, C.X, C.Y, Dir, Handle, Obstacles))
					{
						continue;
					}
					if (Goal == INDEX_NONE || DistDink[I] < Best)
					{
						Goal = I;
						Best = DistDink[I];
						FireDir = Dir;
					}
				}
			}
			bool bPunch = false;
			// layer on: a chaser stuck where no fireball line reaches him (against a wall) is woken with the fists too
			if (Goal == INDEX_NONE && (!bChasing || (G->IsPhysicalPlayActive() && bStalled && S->GetNowMs() - P->ChaserMovedMs > 8000.0)) && bCharged)
			{
				// Start the fight with the fists: level with him, 26 px off his hardbox (the fist reaches 28 px + 5).
				double Best = 0.0;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					const FIntPoint C = CellCentre(I);
					const bool bWest = FMath::Abs(C.X - (HL - 26)) <= 3, bEast = FMath::Abs(C.X - (HR + 26)) <= 3;
					if (!P->Free[I] || DistDink[I] < 0.0 || FMath::Abs(C.Y - T->Y) > 4.0 || !(bWest || bEast))
					{
						continue;
					}
					if (Goal == INDEX_NONE || DistDink[I] < Best)
					{
						Goal = I;
						Best = DistDink[I];
						FireDir = bWest ? 6 : 4;
						bPunch = true;
					}
				}
			}
			// Physical play layer on: a chaser stuck where neither a fireball line nor the side punch spots reach him (against
			// furniture) is punched from any free cell beside him on his row or column; LayerAssist lunges to his drawn body.
			if (Goal == INDEX_NONE && G->IsPhysicalPlayActive() && bStalled && S->GetNowMs() - P->ChaserMovedMs > 8000.0)
			{
				double BestNear = 0.0;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					const FIntPoint C = CellCentre(I);
					const double Dx = T->X - C.X, Dy = T->Y - C.Y;
					const bool bRow = FMath::Abs(Dy) <= 4.0 && FMath::Abs(Dx) >= 18.0 && FMath::Abs(Dx) <= 45.0;
					const bool bCol = FMath::Abs(Dx) <= 4.0 && FMath::Abs(Dy) >= 14.0 && FMath::Abs(Dy) <= 35.0;
					if (!P->Free[I] || DistDink[I] < 0.0 || !(bRow || bCol)) continue;
					if (Goal == INDEX_NONE || DistDink[I] < BestNear)
					{
						Goal = I;
						BestNear = DistDink[I];
						FireDir = bRow ? (Dx > 0 ? 6 : 4) : (Dy > 0 ? 2 : 8);
						bPunch = true;
					}
				}
			}
			// A walking chaser stalls when his walk cycle ends with his direction unchanged (bStalled): standing still,
			// or walking straight away from him, keeps his direction, so he stops short of Dink.
			const int32 JackDir = UDinkDirector::DirFromPixelDelta(Dk.X - T->X, Dk.Y - T->Y);
			if (Goal == INDEX_NONE && bChasing && !bStalled)
			{
				const double StillToWalk = (11 - FMath::Clamp(T->GetProp(TEXT("frame")), 0, 10)) * 6.0 + 6.0;
				if (Clearance(Dk.X, Dk.Y) - TouchPx > StillToWalk + 8.0)
				{
					return; // stand: he stops before he gets here
				}
			}
			if (Goal == INDEX_NONE)
			{
				// Keep away: the spot Dink reaches first that is farthest (by walking) from the chaser, up to 200 px.
				// Not past him: the straight way there keeps 30 px more than his reach while he walks (16 Nov 2026: the farthest spot
				// lay behind Jack and the walk there passed within his touch).
				auto WayClear = [&](const FIntPoint& To)
				{
					if (!bChasing || bStalled) return true;
					const double Len = FVector2D::Distance(FVector2D(Dk.X, Dk.Y), FVector2D(To));
					const int32 N = FMath::Max(1, FMath::CeilToInt32(Len / 4.0));
					for (int32 K = 1; K <= N; ++K)
					{
						const double A = double(K) / N;
						if (Clearance(Dk.X + (To.X - Dk.X) * A, Dk.Y + (To.Y - Dk.Y) * A) < Reach + 30.0 && Clearance(Dk.X + (To.X - Dk.X) * A, Dk.Y + (To.Y - Dk.Y) * A) < Clearance(Dk.X, Dk.Y)) return false;
					}
					return true;
				};
				double Best = -1e9;
				FireDir = 0;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (!Safe(I) || !WayClear(CellCentre(I)))
					{
						continue;
					}
					// Out of his way, not across the house: far enough (up to 120 px of walking), as near as possible, and
					// in the direction he is already walking (so his direction holds and he stalls).
					const FIntPoint C = CellCentre(I);
					const double Away = DistJack[I] < 0.0 ? 250.0 : FMath::Min(DistJack[I], 250.0);
					const bool bSameWay = UDinkDirector::DirFromPixelDelta(C.X - T->X, C.Y - T->Y) == JackDir;
					const double Score = Away - 0.3 * DistDink[I] + (bChasing && bSameWay ? 60.0 : 0.0) + 300.0 * Open[I]; // not into a pocket: a dead end is where he was cornered
					if (Score > Best)
					{
						Best = Score;
						Goal = I;
					}
				}
			}
			if (Goal == INDEX_NONE)
			{
				// Nothing is safe by the clock: the reachable cell farthest from him by walking (the walk graph without his zone).
				TArray<double> DistAll;
				WalkDistances(DinkCell, 0.0, DistAll, &Parent);
				double BestFar = -1e9;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistAll[I] >= 0.0 && DistJack[I] >= 0.0)
					{
						const double Far = FMath::Min(DistJack[I], 250.0) - 0.1 * DistAll[I] + 300.0 * Open[I];
						if (Far > BestFar)
						{
							BestFar = Far;
							Goal = I;
						}
					}
				}
			}
			if (Goal == INDEX_NONE)
			{
				return; // cornered: stand
			}
			// Walk towards the goal along the path, as far as Dink walks in Dt.
			TArray<int32> Path;
			for (int32 I = Goal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
			{
				Path.Insert(I, 0);
				if (Path.Num() > Cols * Rows)
				{
					break;
				}
			}
			if (Path.Num() == 0)
			{
				Path.Add(Goal); // already in the goal's cell: step onto its centre
			}
			double Budget = WalkPxPerMs * Dt;
			double X = Dk.X, Y = Dk.Y;
			for (const int32 I : Path)
			{
				const FIntPoint C = CellCentre(I);
				const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
				if (Seg <= Budget)
				{
					X = C.X;
					Y = C.Y;
					Budget -= Seg;
				}
				else
				{
					const double A = Budget / FMath::Max(Seg, 1e-6);
					X += (C.X - X) * A;
					Y += (C.Y - Y) * A;
					break;
				}
			}
			const FIntPoint GoalC = CellCentre(Goal);
			if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
			{
				GB->GotoScreen(Screen, X - 20.0, Y);
				G->SyncDinkFromActor();
				if (FMath::Abs(D->GetDink().X - X) > 3.0 || FMath::Abs(D->GetDink().Y - Y) > 3.0)
				{
					// The capsule did not fit there (the 3D collision is a little wider than the hardness): not walkable.
					P->Free[CellAt(X, Y)] = 0;
				}
			}
			const FDinkSprite& Dk2 = D->GetDink();
			S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: Dink %.0f,%.0f life %d charge %d; %d at %.0f,%.0f hp %d brain %d target %d; goal %d,%d%s"), Dk2.X, Dk2.Y,
				Fact(TEXT("life")), Fact(TEXT("magic_level")), Handle, T->X, T->Y, T->GetProp(TEXT("hitpoints")), T->GetProp(TEXT("brain")), T->GetProp(TEXT("target")),
				GoalC.X, GoalC.Y, bPunch ? TEXT(" (to punch)") : FireDir ? TEXT(" (to fire)") : TEXT("")));
			if (FireDir == 0 || FMath::Abs(Dk2.X - GoalC.X) > 4.0 || FMath::Abs(Dk2.Y - GoalC.Y) > 4.0)
			{
				return;
			}
			Face(Screen, Dk2.X, Dk2.Y, FireDir);
			if (bPunch)
			{
				if (Now >= P->NextPunchMs && ArmFists())
				{
					G->PlayerAttack();
					P->NextPunchMs = Now + 450.0;
					P->HoldUntilMs = Now + 175.0; // until the punch lands (fists: hit frame at 175 ms)
				}
			}
			else if (LineClear(Screen, FMath::RoundToInt32(Dk2.X), FMath::RoundToInt32(Dk2.Y), FireDir, Handle, Obstacles) && G->PlayerCastMagic())
			{
				++P->Casts;
				// The cast animation (seq 32x: 5 frames of 30 ms, dink.ini) holds Dink: item-fb.c sp_nocontrol(1, 1).
				P->HoldUntilMs = Now + 150.0;
			}
		}
			/** The most hitpoints a live monster on Screen has. */
		int32 MostHp(int32 Screen) const
		{
			int32 Most = 0;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				const int32 Brain = O.GetProp(TEXT("brain"));
				if (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == Screen && (Brain == 9 || Brain == 10))
				{
					Most = FMath::Max(Most, O.GetProp(TEXT("hitpoints")));
				}
			}
			return Most;
		}
	/** Live monsters (brain 9 or 10 with hitpoints) on Screen. */
		int32 Hostiles(int32 Screen) const
		{
			int32 N = 0;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				const int32 Brain = O.GetProp(TEXT("brain"));
				N += (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == Screen && (Brain == 9 || Brain == 10) && O.GetProp(TEXT("hitpoints")) > 0) ? 1 : 0;
			}
			return N;
		}
		/**
		 * A fight against several chasers at once (the cult girls, then Bishop Nelson; later the goblins and knights). The
		 * player never comes nearer a chaser than its touch box plus its attack reach plus a margin, and walks at 180 px/s
		 * (the chasers: speed x 1000 / timing px/s, 15-60). Each frame he takes the cheapest walk to a spot that is safe
		 * from every chaser and, from the nearest one's side, lets him strike: a clear fireball line when the spell is
		 * charged, else 54 px level with it (his fist reaches 62, a chaser's bite 47: the cave Bonca's spacing). With no such
		 * spot he keeps away: the safe spot farthest from them all. Friends on the screen (Mary, Nelson before he turns)
		  * are never in the line of fire or the fist's reach: a hit on Mary ends the game (s2-culg.c:110). A sprite running
		  * FutureHostile (Nelson's s2-cman: he turns into a slayer when the last girl dies, at the spot where he stands) is
		  * kept away from as if he were one already, FutureDistance being the attack distance his script will set.
		  */
		void KiteFight(FName FutureHostile = NAME_None, int32 FutureDistance = 70, const FFightOpts& Opt = FFightOpts()) const
		{
			G->SyncDinkFromActor();
			const FDinkSprite& Dk = D->GetDink();
			const int32 Screen = Dk.Screen;
			const double Now = S->GetNowMs();
			const double Dt = P->LastWalkMs < 0.0 ? 17.0 : FMath::Clamp(Now - P->LastWalkMs, 0.0, 100.0);
			P->LastWalkMs = Now;
			// The stall clock (Opt.UnstickAfterSec): it runs only while every frame sends Dink on a step that does not move him (below); a
			// frame that moves him, or sends him nowhere, starts it again. A gap of more than 1 s between calls is a new fight.
			const double StuckSinceMs = P->KiteStuckSinceMs;
			if (Opt.UnstickAfterSec > 0.0)
			{
				if (Now - P->KiteSeenMs > 1000.0)
				{
					P->bKiteUnstick = false;
				}
				P->KiteSeenMs = Now;
				P->KiteStuckSinceMs = Now;
			}
			FString Route = TEXT("entry");
			FString RouteDetail;
			const bool bRecordRoute = Screen == 680 && Opt.Pull != 0 && !P->bCh6RouteFrozen;
			ON_SCOPE_EXIT
			{
				if (bRecordRoute)
				{
					const FDinkSprite& Actual = D->GetDink();
					const FString Row = FString::Printf(TEXT("ms=%.17g dt=%.17g route=%s life=%d pull=%d actual=%.17g,%.17g charge=%d nocontrol=%d hold=%.17g casts=%d weapon=%s magic=%s %s"), Now, Dt, *Route, Fact(TEXT("life")), Opt.Pull, Actual.X, Actual.Y, Fact(TEXT("magic_level")), Actual.GetProp(TEXT("nocontrol")), P->HoldUntilMs, P->Casts, *D->GetInventory()->GetArmedItem().ToString(), *D->GetInventory()->GetArmedMagic().ToString(), *RouteDetail);
					if (P->Ch6RouteRows.Num() < 4096) { P->Ch6RouteRows.Add(Row); }
					else { P->Ch6RouteRows[P->Ch6RouteNext] = Row; P->Ch6RouteNext = (P->Ch6RouteNext + 1) % 4096; }
					P->bCh6RouteFrozen = Fact(TEXT("life")) <= 0;
				}
			};
			if (Now < P->HoldUntilMs)
			{
				Route = TEXT("hold");
				return;
			}
			BuildGrid(Screen);
			// The arena and openness (opt-in): the walk graph the whole function sees, put back on every way out.
			struct FMaskGuard { TArray<uint8>* Free; TArray<uint8> Saved; ~FMaskGuard() { if (Saved.Num() > 0) { *Free = Saved; } } };
			FMaskGuard MaskGuard{ &P->Free, TArray<uint8>() };
			if (Opt.bArena)
			{
				MaskGuard.Saved = P->Free;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					const FIntPoint C = CellCentre(I);
					if (C.X < Opt.Arena.Min.X || C.X > Opt.Arena.Max.X || C.Y < Opt.Arena.Min.Y || C.Y > Opt.Arena.Max.Y)
					{
						P->Free[I] = 0;
					}
				}
			}
			TArray<int32> FreeSum;
			if (Opt.OpenWeight > 0.0)
			{
				FreeSum.Init(0, (Cols + 1) * (Rows + 1));
				for (int32 Y = 0; Y < Rows; ++Y)
				{
					for (int32 X = 0; X < Cols; ++X)
					{
						FreeSum[(Y + 1) * (Cols + 1) + X + 1] = P->Free[Y * Cols + X] + FreeSum[Y * (Cols + 1) + X + 1] + FreeSum[(Y + 1) * (Cols + 1) + X] - FreeSum[Y * (Cols + 1) + X];
					}
				}
			}
			/** The share of free cells within 12 cells (72 px) of cell I: 1 = open ground, small = a dead end or a corridor. */
			auto Openness = [&FreeSum](int32 I)
			{
				const int32 Cx = I % Cols, Cy = I / Cols;
				const int32 X0 = FMath::Max(Cx - 12, 0), X1 = FMath::Min(Cx + 13, Cols), Y0 = FMath::Max(Cy - 12, 0), Y1 = FMath::Min(Cy + 13, Rows);
				const int32 N = FreeSum[Y1 * (Cols + 1) + X1] - FreeSum[Y0 * (Cols + 1) + X1] - FreeSum[Y1 * (Cols + 1) + X0] + FreeSum[Y0 * (Cols + 1) + X0];
				return double(N) / 625.0;
			};
			const double TouchPx = 2.0 + CapsulePx(Screen, Dk.X, Dk.Y);
			struct FThreat { int32 Handle; int32 L, T, R, B; double X, Y, Pace, Reach, Dist, StrikeDist; bool bFuture = false; bool bNeutral = false; };
			TArray<FThreat> Th, Future;
			TArray<FIntPoint> Friends;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				int32 L, Tp, R, B;
				if (Pair.Key == 1 || !O.bActive || O.bText || O.Screen != Screen || !G->GetHardbox(O, L, Tp, R, B))
				{
					continue;
				}
				const int32 Brain = O.GetProp(TEXT("brain"));
				if ((Brain == 9 || Brain == 10) && O.GetProp(TEXT("hitpoints")) > 0)
				{
					FThreat T;
					T.Handle = Pair.Key;
					T.L = L; T.T = Tp; T.R = R; T.B = B;
					T.X = O.X; T.Y = O.Y;
					T.Pace = O.GetProp(TEXT("speed"), 1) * 1000.0 / FMath::Max(O.GetProp(TEXT("timing"), 33), 17) * Opt.PaceFactor;
					// Out of its touch box (+ capsule + 6) and out of its attack distance: pill_brain starts an attack only when the target is
					// nearer than sp_distance (centre to centre), and the blow lands 330 ms later only where Dink still is.
					T.Reach = TouchPx + 6.0;
					// A blow lands 47 px from the attacker's centre with the default range (the cave Bonca: reach 47, attacks inside 50), more with a longer
					// sp_range (Nelson's 60 reaches 79).
					T.StrikeDist = FMath::Max<double>(FMath::Max(O.GetProp(TEXT("distance"), 50), 40), 47 + FMath::Max(O.GetProp(TEXT("range")) - 28, 0)) + 4.0 + T.Pace * Opt.FireLeadSec;
					// Passing and waiting keep 10 px more (it walks towards him and his steps are 3 px): only the one he strikes at is closer.
					T.Dist = T.StrikeDist + 10.0 + T.Pace * Opt.PaceMarginSec;
					if (Opt.WanderDist > 0.0 && O.GetProp(TEXT("target")) != 1)
					{
						T.StrikeDist = T.Dist = Opt.WanderDist;
					}
					Th.Add(T);
				}
				else if (!FutureHostile.IsNone() && O.Script == FutureHostile)
				{
					FThreat T;
					T.Handle = Pair.Key;
					T.L = L; T.T = Tp; T.R = R; T.B = B;
					T.X = O.X; T.Y = O.Y;
					T.Pace = 1000.0 / 66.0; // speed 1 at timing 66 (s2-cslay.c:39-42)
					T.Reach = TouchPx + 6.0;
					T.StrikeDist = FutureDistance + 4.0;
				T.Dist = T.StrikeDist + 10.0;
					T.bFuture = true;
					Future.Add(T);
					Friends.Add(FIntPoint(FMath::RoundToInt32(O.X), FMath::RoundToInt32(O.Y)));
				}
				else if (O.GetProp(TEXT("nohit")) != 1 && O.Script != NAME_None && (O.GetProp(TEXT("hitpoints")) > 0 || Brain == 16))
				{
					if ((Opt.bWanderers && Brain == 16 && O.GetProp(TEXT("touch_damage")) != 0 && O.GetProp(TEXT("hitpoints")) > 0) || Pair.Key == Opt.Pull)
					{
						// A peaceful wanderer (people_brain, D:13087): it hurts by touch only, but it walks where it likes.
						FThreat T;
						T.Handle = Pair.Key;
						T.L = L; T.T = Tp; T.R = R; T.B = B;
						T.X = O.X; T.Y = O.Y;
						T.Pace = O.GetProp(TEXT("speed"), 1) * 1000.0 / FMath::Max(O.GetProp(TEXT("timing"), 33), 17) * Opt.PaceFactor;
						T.Reach = TouchPx + 6.0;
						T.StrikeDist = FMath::Max<double>(FMath::Max(O.GetProp(TEXT("distance"), 50), 40), 47 + FMath::Max(O.GetProp(TEXT("range")) - 28, 0)) + 4.0 + T.Pace * Opt.FireLeadSec;
						T.Dist = T.StrikeDist + 10.0 + T.Pace * Opt.PaceMarginSec;
						T.bNeutral = true;
						Th.Add(T);
					}
					if (Pair.Key != Opt.Pull)
					{
						Friends.Add(FIntPoint(FMath::RoundToInt32(O.X), FMath::RoundToInt32(O.Y)));
					}
				}
			}
			int32 NumChasers = 0;
			bool bPullHere = false;
			for (const FThreat& T : Th)
			{
				NumChasers += T.bNeutral ? 0 : 1;
				bPullHere = bPullHere || (T.bNeutral && T.Handle == Opt.Pull);
			}
			if (NumChasers == 0 && !bPullHere)
			{
				return;
			}
			// He only becomes dangerous when the last chaser dies (his script runs then, where he stands, and holds Dink for the whole
			// scene): until then he is a friend to keep out of the fire; with one chaser left he is kept away from like the rest.
			if (NumChasers <= 1)
			{
				Th.Append(Future);
			}
			auto Clearance = [](const FThreat& T, double X, double Y)
			{
				return FMath::Max(FMath::Max3(T.L - X, 0.0, X - T.R), FMath::Max3(T.T - Y, 0.0, Y - T.B));
			};
			int32 TargetHandle = 0;
			auto TooNear = [&Clearance, &TargetHandle](const FThreat& T, double X, double Y)
			{
				return Clearance(T, X, Y) < T.Reach || FVector2D::Distance(FVector2D(T.X, T.Y), FVector2D(X, Y)) < (T.Handle == TargetHandle ? T.StrikeDist : T.Dist);
			};
			// The nearest chaser is the target: the ones behind it are farther from Dink than it is.
			int32 Target = INDEX_NONE;
			auto DistToDink = [&Dk](const FThreat& T) { return FVector2D::Distance(FVector2D(T.X, T.Y), FVector2D(Dk.X, Dk.Y)); };
			for (int32 I = 0; I < Th.Num(); ++I)
			{
				if (!Th[I].bFuture && !Th[I].bNeutral && (Target == INDEX_NONE || DistToDink(Th[I]) < DistToDink(Th[Target]) - 1e-6))
				{
					Target = I;
				}
			}
			if (Target == INDEX_NONE)
			{
				for (int32 I = 0; I < Th.Num(); ++I)
				{
					if (Th[I].Handle == Opt.Pull)
					{
						Target = I;
					}
				}
			}
			if (Target == INDEX_NONE)
			{
				return;
			}
			if (Opt.bNoStrike && !Opt.bGoto && Opt.StandDist > 0.0)
			{
				bool bFar = true;
				for (const FThreat& T : Th)
				{
					bFar = bFar && DistToDink(T) >= Opt.StandDist;
				}
				if (bFar)
				{
					return; // nothing near him: stand
				}
			}
			const FThreat Tg = Th[Target];
			TargetHandle = Tg.Handle;
			const int32 DinkCell = CellAt(Dk.X, Dk.Y);
			TArray<double> DistDink;
			TArray<int32> Parent;
			{
				const TArray<uint8> Walkable = P->Free;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (!P->Free[I] || I == DinkCell)
					{
						continue;
					}
					const FIntPoint C = CellCentre(I);
					for (const FThreat& T : Th)
					{
						if (TooNear(T, C.X, C.Y))
						{
							P->Free[I] = 0;
							break;
						}
					}
				}
				WalkDistances(DinkCell, 0.0, DistDink, &Parent);
				P->Free = Walkable;
			}
			TArray<TArray<double>> ThreatReach;
			if (Opt.bWalkReach)
			{
				ThreatReach.SetNum(Th.Num());
				for (int32 K = 0; K < Th.Num(); ++K)
				{
					WalkDistances(CellAt(Th[K].X, Th[K].Y), 0.0, ThreatReach[K], nullptr);
				}
			}
			auto Safe = [&](int32 I)
			{
				if (!P->Free[I] || DistDink[I] < 0.0)
				{
					return false;
				}
				const FIntPoint C = CellCentre(I);
				for (int32 K = 0; K < Th.Num(); ++K)
				{
					const FThreat& T = Th[K];
					const double Far = FVector2D::Distance(FVector2D(T.X, T.Y), FVector2D(C)) - (T.Handle == TargetHandle ? T.StrikeDist : T.Dist);
					if (TooNear(T, C.X, C.Y) || (!(Opt.bWalkReach && ThreatReach[K][I] < 0.0) && DistDink[I] / (WalkPxPerMs * 1000.0) + 0.15 >= Far / FMath::Max(T.Pace, 1.0)))
					{
						return false;
					}
				}
				return true;
			};
			const bool bCharged = Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost"));
			const TArray<FIntRect> Obstacles = MissileObstacles(Screen, Tg.Handle);
			int32 Goal = INDEX_NONE;
			int32 StrikeDir = 0;
			bool bFist = false;
			double Best = 0.0;
			const FDinkSprite* TgSprite = D->FindSprite(Tg.Handle);
			const bool bMayStrike = !Opt.bNoStrike && TgSprite && TgSprite->GetProp(TEXT("hitpoints")) <= Opt.StrikeMaxHp;
			for (int32 I = 0; I < Cols * Rows && bMayStrike; ++I)
			{
				if (!Safe(I))
				{
					continue;
				}
				const FIntPoint C = CellCentre(I);
				const double Dx = Tg.X - C.X, Dy = Tg.Y - C.Y;
				int32 Dir = 0;
				bool bByFist = false;
				if (Opt.OpenWeight > 0.0 && Openness(I) < 0.45)
				{
					continue; // a strike from a dead end is the last one
				}
				// Never strike from against a wall: the chaser answers a hit by rushing him, and he needs room to walk away (a cast from
				// x 605 left him pinned on the east edge, with the capsule not fitting the 3D wall: bitten for 9).
				if (FMath::Min(FMath::Min(C.X - 20.0, 619.0 - C.X), FMath::Min<double>(C.Y, 399.0 - C.Y)) < Opt.MinEdge)
				{
					continue;
				}
				if (bCharged && FMath::Abs(Dy) <= 6.0 && FMath::Abs(Dx) <= 260.0 && FMath::Abs(Dx) >= 40.0)
				{
					Dir = Dx > 0 ? 6 : 4;
				}
				else if (bCharged && FMath::Abs(Dx) <= 6.0 && FMath::Abs(Dy) <= 260.0 && FMath::Abs(Dy) >= 40.0)
				{
					Dir = Dy > 0 ? 2 : 8;
				}
				if (Dir != 0 && !LineClear(Screen, C.X, C.Y, Dir, Tg.Handle, Obstacles))
				{
					Dir = 0;
				}
				if (Dir == 0 && FMath::Abs(Dy) <= 4.0 && FMath::Abs(Dx) >= 54.0 && FMath::Abs(Dx) <= 60.0)
				{
					Dir = Dx > 0 ? 6 : 4;
					bByFist = true;
				}
				if (Dir == 0)
				{
					continue;
				}
				// A friend near the fist or the line ruins it (Mary dying ends the run).
				bool bFriendNear = false;
				for (const FIntPoint& FriendPoint : Friends)
				{
					bFriendNear = bFriendNear || FVector2D::Distance(FVector2D(FriendPoint), FVector2D(C)) < (bByFist ? 90.0 : 40.0);
				}
				if (bFriendNear)
				{
					continue;
				}
				if (Goal == INDEX_NONE || DistDink[I] < Best)
				{
					Goal = I;
					Route = TEXT("strike");
					Best = DistDink[I];
					StrikeDir = Dir;
					bFist = bByFist;
				}
			}
			if (Goal == INDEX_NONE && Opt.bGoto && Safe(CellAt(Opt.GotoAt.X, Opt.GotoAt.Y)))
			{
				Goal = CellAt(Opt.GotoAt.X, Opt.GotoAt.Y); // a drop he can reach before anything can reach him
			}
			if (Goal == INDEX_NONE && Opt.bGoto && Opt.bForceGoto)
			{
				TArray<double> DistAll;
				WalkDistances(DinkCell, 0.0, DistAll, &Parent); // the walk graph without the threats' zones
				double Nearest = 1e9; // the loot may lie within a walk radius of a wall: the nearest cell he can stand on
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					const double Gap = FVector2D::Distance(FVector2D(CellCentre(I)), FVector2D(Opt.GotoAt));
					if (DistAll[I] >= 0.0 && Gap < Nearest)
					{
						Nearest = Gap;
						Goal = I;
					}
				}
			}
			if (Goal == INDEX_NONE)
			{
				Route = TEXT("safe-search");
				// Keep away: the safe spot the farthest from every chaser (and not far to walk to).
				Best = -1e9;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (!Safe(I))
					{
						continue;
					}
					const FIntPoint C = CellCentre(I);
					double Away = 250.0;
					for (const FThreat& T : Th)
					{
						Away = FMath::Min(Away, FVector2D::Distance(FVector2D(T.X, T.Y), FVector2D(C)) - T.Dist);
					}
					// Not the corner: the farthest cell from a crowd is always a corner, and the crowd follows him into it. A comfortable ring
					// round them (130 px past their attack distance), the nearest cell on it, and room to run on every side.
					const double EdgeRoom = FMath::Min(FMath::Min(C.X - 20.0, 619.0 - C.X), FMath::Min<double>(C.Y, 399.0 - C.Y));
					const double Score = FMath::Min(Away, 130.0) - 0.25 * DistDink[I] + 0.3 * FMath::Min(EdgeRoom, 60.0) + (Opt.OpenWeight > 0.0 ? Opt.OpenWeight * Openness(I) : 0.0);
					if (Score > Best)
					{
						Best = Score;
						Goal = I;
					}
				}
			}
			std::vector<DinkProbeContactRoute::Rect> ContactBoxes;
			bool bContactFallback = false;
			const DinkProbeContactRoute::Grid ContactGrid{Cols,Rows,Cell,20,0};
			if (Goal == INDEX_NONE && Opt.bFlee)
			{
				Route = TEXT("flee-search");
				// Nothing is safe by the clock: the reachable cell with the most room round it (the walk graph without the threats' zones).
				TArray<double> DistAll;
				if (Opt.bContactSafeFlee)
				{
					bContactFallback = true;Route += TEXT("/contact-safe");
					const auto* ContactFamilies = G->GetWorld() ? G->GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>() : nullptr;
					if (!ContactFamilies || ContactFamilies->HasCollisionFitPolicyError()) { Route += TEXT("/unsupported-policy");return; }
					const int32 Margin = 2 + FMath::CeilToInt32(CapsulePx(Screen,Dk.X,Dk.Y));
					for (const auto& Pair : D->GetSprites())
					{
						const FDinkSprite& Other = Pair.Value;
						// Same positive-damage LiveSprites population: no HP/nohit/script/aggro filter.
						if (!DinkProbeContactRoute::DamageContact(Pair.Key,UDinkDirector::HandleNoSprite,Other.bActive,Other.bText,Other.Screen,Screen,Other.GetProp(TEXT("touch_damage")))) continue;
						const AActor* OtherActor = Other.Actor.Get();
						const auto* OriginComponent = OtherActor ? OtherActor->FindComponentByClass<UDinkOriginComponent>() : nullptr;
						// UsesAuthoredGeometry also selects fitted candidates. Public requested-policy
						// checks conservatively refuse even an unregistered requested fit; no physics queries.
						if ((OtherActor && OtherActor->ActorHasTag(TEXT("DinkAuthoredArt"))) || ContactFamilies->IsCollisionFitRequested(Other.Origin) ||
							(OriginComponent && ContactFamilies->IsCollisionFitRequested(OriginComponent->OriginId)))
						{ Route += TEXT("/unsupported-authored-touch");RouteDetail=FString::Printf(TEXT("handle=%d"),Pair.Key);return; }
						int32 L,Tp,R,B;
						if (!G->GetHardbox(Other,L,Tp,R,B)) continue; // production legacy touch skips it too
						if (L>R || Tp>B) { Route += TEXT("/invalid-touch-box");return; }
						ContactBoxes.push_back(DinkProbeContactRoute::TouchRect(L,Tp,R,B,Margin));
					}
					std::vector<unsigned char> StaticFree(P->Free.GetData(),P->Free.GetData()+P->Free.Num());
					std::vector<double> ContactDist;std::vector<int> ContactParent;
					DinkProbeContactRoute::Distances(ContactGrid,StaticFree,DinkCell,{Dk.X,Dk.Y},ContactBoxes,ContactDist,ContactParent);
					DistAll.Append(ContactDist.data(),static_cast<int32>(ContactDist.size()));
					Parent.Reset();Parent.Append(ContactParent.data(),static_cast<int32>(ContactParent.size()));
				}
				else WalkDistances(DinkCell, 0.0, DistAll, &Parent);
				Best = -1e9;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistAll[I] < 0.0 || (bContactFallback && !DinkProbeContactRoute::PointClear(ContactGrid.Centre(I),ContactBoxes)))
					{
						continue;
					}
					const FIntPoint C = CellCentre(I);
					double Room = 1e9;
					for (const FThreat& T : Th)
					{
						Room = FMath::Min(Room, FVector2D::Distance(FVector2D(T.X, T.Y), FVector2D(C)) - T.Dist);
					}
					const double Score = FMath::Min(Room, 300.0) - 0.1 * DistAll[I];
					if (Score > Best)
					{
						Best = Score;
						Goal = I;
					}
				}
			}
			if (Goal == INDEX_NONE)
			{
				Route += TEXT("/no-goal");
				return; // cornered: stand
			}
			TArray<int32> Path;
			for (int32 I = Goal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
			{
				Path.Insert(I, 0);
				if (Path.Num() > Cols * Rows)
				{
					break;
				}
			}
			if (Path.Num() == 0)
			{
				Path.Add(Goal);
			}
			if (bContactFallback)
			{
				const std::vector<int> ContactPath(Path.GetData(),Path.GetData()+Path.Num());
				if (!DinkProbeContactRoute::RouteSafe(ContactGrid,{Dk.X,Dk.Y},ContactPath,ContactBoxes)) { Route += TEXT("/unsafe-parent");return; }
			}
			double Budget = WalkPxPerMs * Dt;
			double X = Dk.X, Y = Dk.Y;
			for (const int32 I : Path)
			{
				const FIntPoint C = CellCentre(I);
				const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
				if (Seg <= Budget)
				{
					X = C.X;
					Y = C.Y;
					Budget -= Seg;
				}
				else
				{
					const double A = Budget / FMath::Max(Seg, 1e-6);
					X += (C.X - X) * A;
					Y += (C.Y - Y) * A;
					break;
				}
			}
			if (bContactFallback && !DinkProbeContactRoute::EdgeSafe({Dk.X,Dk.Y},{X,Y},ContactBoxes)) { Route += TEXT("/unsafe-paced-step");return; }
			if (bRecordRoute) { RouteDetail += FString::Printf(TEXT("target=%d hostile_count=%d threat_count=%d budget=%.17g "), Tg.Handle, NumChasers, Th.Num(), WalkPxPerMs * Dt); }
			if (bRecordRoute) RouteDetail += FString::Printf(TEXT("selected_goal=%d selected_path_count=%d selected_next=%d selected_strike=%d contact_boxes=%d "),Goal,Path.Num(),Path[0],StrikeDir,static_cast<int32>(ContactBoxes.size()));
			if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
			{
				const double BeforeX = D->GetDink().X, BeforeY = D->GetDink().Y;
				const bool bGotoResult = GB->GotoScreen(Screen, X - 20.0, Y);
				G->SyncDinkFromActor();
				if (bRecordRoute)
				{
					RouteDetail += FString::Printf(TEXT("before=%.17g,%.17g logical_requested=%.17g,%.17g api_requested_map=%.17g,%.17g goto=%d after=%.17g,%.17g goal=%d path_count=%d next=%d strike=%d fist=%d mismatch=%d threats="), BeforeX, BeforeY, X, Y, X-20.0, Y, bGotoResult, D->GetDink().X, D->GetDink().Y, Goal, Path.Num(), Path[0], StrikeDir, bFist, FMath::Abs(D->GetDink().X-X)>3.0 || FMath::Abs(D->GetDink().Y-Y)>3.0);
					for (const FThreat& T : Th) { const FDinkSprite* V = D->FindSprite(T.Handle); RouteDetail += FString::Printf(TEXT("[%d xy=%.17g,%.17g box=%d,%d,%d,%d neutral=%d future=%d brain=%d target=%d hp=%d]"), T.Handle,T.X,T.Y,T.L,T.T,T.R,T.B,T.bNeutral,T.bFuture,V?V->GetProp(TEXT("brain")):0,V?V->GetProp(TEXT("target")):0,V?V->GetProp(TEXT("hitpoints")):0); }
				}
				if (FMath::Abs(D->GetDink().X - X) > 3.0 || FMath::Abs(D->GetDink().Y - Y) > 3.0)
				{
					P->Free[CellAt(X, Y)] = 0; // the capsule did not fit: not walkable
				}
				// 14 Dec 2026, layer on: a drifted chapter 2 left Dink at 516,53 in SCR_238's north-east corner, inside the last slayer's keep-away
				// ring, fleeing to the far west by a path whose first cell (515,45) lies north of a wall the pawn meets at y 53.09 (the 1997 hardness
				// is open there). Each frame's 3 px step was refused and landed 2.99 px off, under the 3 px rule above, so the same step was tried
				// for 500 s while the slayer milled 55-70 px off without a blow, until the step's 600 s ran out.
				if (Opt.UnstickAfterSec > 0.0 && FVector2D::Distance(FVector2D(BeforeX, BeforeY), FVector2D(D->GetDink().X, D->GetDink().Y)) < 0.5)
				{
					P->KiteStuckSinceMs = StuckSinceMs;
					if (!P->bKiteUnstick && Now - StuckSinceMs > Opt.UnstickAfterSec * 1000.0)
					{
						P->bKiteUnstick = true;
						S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: kite unstick: no step has moved Dink from %.0f,%.0f for %.1f s (goal %d,%d); a step that does not move him makes its cell a wall"),
							BeforeX, BeforeY, (Now - StuckSinceMs) / 1000.0, CellCentre(Goal).X, CellCentre(Goal).Y));
					}
					if (P->bKiteUnstick && Path[0] != DinkCell)
					{
						P->Free[Path[0]] = 0;
					}
				}
			}
			const FDinkSprite& Dk2 = D->GetDink();
			const FIntPoint GoalC = CellCentre(Goal);
			if (Now - P->LastLogMs >= 100.0)
			{
				P->LastLogMs = Now;
				const FDinkSprite* TgNow = D->FindSprite(Tg.Handle);
				S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: Dink %.0f,%.0f life %d charge %d; %d chasers, target %d at %.0f,%.0f hp %d; goal %d,%d%s"), Dk2.X, Dk2.Y, Fact(TEXT("life")),
					Fact(TEXT("magic_level")), Th.Num(), Tg.Handle, Tg.X, Tg.Y, TgNow ? TgNow->GetProp(TEXT("hitpoints")) : 0, GoalC.X, GoalC.Y,
					StrikeDir == 0 ? TEXT("") : bFist ? TEXT(" (to punch)") : TEXT(" (to fire)")));
			}
			if (StrikeDir == 0 || FMath::Abs(Dk2.X - GoalC.X) > 4.0 || FMath::Abs(Dk2.Y - GoalC.Y) > 4.0)
			{
				Route += TEXT("/not-at-strike");
				return;
			}
			Face(Screen, Dk2.X, Dk2.Y, StrikeDir);
			if (bFist)
			{
				if (Now >= P->NextPunchMs && ArmFists())
				{
					Route += TEXT("/punch-called");
					G->PlayerAttack();
					P->NextPunchMs = Now + 450.0;
					P->HoldUntilMs = Now + 175.0;
				}
			}
			else if (G->PlayerCastMagic())
			{
				Route += TEXT("/cast-true");
				++P->Casts;
				P->HoldUntilMs = Now + 150.0; // the cast animation holds him (item-fb.c sp_nocontrol)
			}
			else { Route += TEXT("/cast-false"); }
		}
		// ---- The melee duel (the goblins of SCR_680, Mog, the knights): one hostile monster, fists, a dance of reach boxes ----

		struct FReach
		{
			double L = 0, T = 0, R = 0, B = 0;
			bool Has(double X, double Y) const { return X >= L && X <= R && Y >= T && Y <= B; }
		};
		/**
		 * run_through_tag_list's test box (D:15460-15540): the victim's hardbox +5/+5/+5/+10, widened along the ATTACKER's dir by its
		 * range (28 by default, 36 up and down) and 10 px on both sides across it. The attacker's point (x, y) must lie inside.
		 */
		static FReach ReachBox(double L, double T, double R, double B, int32 Dir, int32 Range)
		{
			const int32 Amount = Range == 0 ? 28 : Range;
			const int32 AmountY = Range == 0 ? 36 : Range + Range / 6;
			const int32 RangeAmount = Range / 8;
			FReach Bx{ L - 5, T - 5, R + 5, B + 10 };
			switch (Dir)
			{
			case 6: Bx.T -= 10 + (Range != 0 ? RangeAmount : 0); Bx.B += 10 + (Range != 0 ? RangeAmount : 0); Bx.L -= Amount; break;
			case 4: Bx.T -= 10 + (Range != 0 ? RangeAmount : 0); Bx.B += 10 + (Range != 0 ? RangeAmount : 0); Bx.R += Amount; break;
			case 2: Bx.R += 10 + (Range != 0 ? RangeAmount : 0); Bx.L -= 10 + (Range != 0 ? RangeAmount : 0); Bx.T -= AmountY; break;
			case 8: Bx.R += 10; Bx.L -= 10; Bx.B += AmountY; break; // the engine's right edge widens and narrows by the same amount (D:15521)
			default: break;
			}
			return Bx;
		}
		/**
		 * A duel on foot with one hostile monster (brain 9, chasing Dink). Its blow lands where Dink is when its animation reaches the special
		 * frame (D:17050), by the boxes above, 5 frames after it starts; the monster stands still meanwhile, and an attack starts only when it
		 * is within sp_distance (Chebyshev) and sp_attack_wait has passed (D:12935). A fist (reach box from the victim's picture, 0.175 s after
		 * the swing begins, Dink locked for 0.4 s) hits where the blow cannot: below the target (his box ends 10 px lower for a fist than for
		 * the monster's own blow), or ahead of an attack whose time has not come. So each frame: a cell where the fist hits and the expected blow
		 * does not (or cannot start yet: attack_wait ahead by GateMs), reached by a walk that never touches a touch box (the monster's, or
		 * any other sprite that hurts by touch); with none, the nearest cell out of the blow's box; and the blow already under way is dodged
		 * by the shortest walk out of its box. Walks at 180 px/s on a 6 px grid like KiteFight.
		 */
		/**
		 * Physical play layer on: a sprite's 1997 box grown to hold its drawn body (pixels of its screen), so a player who keeps out of
		 * its touch keeps out of the drawn one (a dragon's or a knight's drawn body stands out of its 1997 box). Layer off: unchanged.
		 */
		void GrowByDrawnBody(const FDinkSprite& O, int32& L, int32& Tp, int32& R, int32& B) const
		{
			FDinkDrawnBody Body;
			FVector A, Bx, By;
			if (!G->IsPhysicalPlayActive() || !O.Actor.IsValid() || !UDinkGameplay::CreatureDrawnBody(*O.Actor, Body) ||
				!D->PixelToWorld(O.Screen, O.X, O.Y, A) || !D->PixelToWorld(O.Screen, O.X + 10, O.Y, Bx) || !D->PixelToWorld(O.Screen, O.X, O.Y + 10, By)) return;
			const FVector Ux = (Bx - A) / 10.0, Uy = (By - A) / 10.0; // world cm per pixel along x and y
			if (Ux.SizeSquared2D() < 1e-4 || Uy.SizeSquared2D() < 1e-4) return;
			for (int32 I = 0; I < 4; ++I)
			{
				const FVector Corner = Body.Frame.TransformPositionNoScale(FVector(I & 1 ? Body.Extent.X : -Body.Extent.X, I & 2 ? Body.Extent.Y : -Body.Extent.Y, 0.0)) - A;
				const double Px = O.X + FVector::DotProduct(Corner, Ux) / Ux.SizeSquared2D();
				const double Py = O.Y + FVector::DotProduct(Corner, Uy) / Uy.SizeSquared2D();
				L = FMath::Min(L, FMath::FloorToInt32(Px)); R = FMath::Max(R, FMath::CeilToInt32(Px));
				Tp = FMath::Min(Tp, FMath::FloorToInt32(Py)); B = FMath::Max(B, FMath::CeilToInt32(Py));
			}
		}
		void DuelFight(int32 Handle, const FDuelOpts& Opt = FDuelOpts()) const
		{
			G->SyncDinkFromActor();
			const FDinkSprite& Dk = D->GetDink();
			const int32 Screen = Dk.Screen;
			const double Now = S->GetNowMs();
			const double Dt = P->LastWalkMs < 0.0 ? 17.0 : FMath::Clamp(Now - P->LastWalkMs, 0.0, 100.0);
			P->LastWalkMs = Now;
			if (Now < P->HoldUntilMs)
			{
				return;
			}
			const FDinkSprite* T = D->FindSprite(Handle);
			int32 TL = 0, TT = 0, TR = 0, TB = 0;
			if (!T || !T->bActive || !G->GetHardbox(*T, TL, TT, TR, TB))
			{
				return;
			}
			BuildGrid(Screen);
			const double Cap = CapsulePx(Screen, Dk.X, Dk.Y);
			const double TouchM = 2.0 + Cap + Opt.Margin;
			const double Tx = FMath::RoundToDouble(T->X), Ty = FMath::RoundToDouble(T->Y);
			const int32 TRange = T->GetProp(TEXT("range"));
			const int32 TDistance = T->GetProp(TEXT("distance"), 50);
			const int32 Seq = T->GetProp(TEXT("seq"));
			const int32 BaseAttack = T->GetProp(TEXT("base_attack"), -1);
			const bool bAttacking = BaseAttack > 0 && Seq > 0 && (Seq / 10) * 10 == BaseAttack;
			double BlowInMs = -1.0; // ms until its blow lands; < 0 = not attacking or already landed
			if (bAttacking)
			{
				const int32 Frame = T->GetProp(TEXT("frame"));
				int32 Special = 0;
				for (int32 Fr = 1; Fr <= 30; ++Fr)
				{
					const FDinkFrameInfo* Fi = G->GetData().FindFrame(Seq, Fr);
					if (!Fi) { break; }
					if (Fi->bSpecial) { Special = Fr; break; }
				}
				if (Special > 0 && Frame < Special)
				{
					const int32 Fixed = T->GetProp(TEXT("frame_delay"));
					const double Fd = Fixed != 0 ? Fixed : G->GetData().FrameDelay(Seq, FMath::Max(Frame, 1));
					BlowInMs = Frame < 1 ? Special * Fd : FMath::Max(0.0, T->FrameDelayMs - G->GetBrainClockMs()) + (Special - Frame - 1) * Fd;
				}
			}
			const double WaitAhead = T->GetProp(TEXT("attack_wait")) - Now; // > 0: no attack can start for that long
			double BlowDelayMs = 275.0; // from the start of its attack animation to its special frame
			if (BaseAttack > 0)
			{
				for (int32 Fr = 1; Fr <= 30; ++Fr)
				{
					const FDinkFrameInfo* Fi = G->GetData().FindFrame(BaseAttack + 6, Fr);
					if (!Fi) { break; }
					if (Fi->bSpecial)
					{
						const int32 Fixed = T->GetProp(TEXT("frame_delay"));
						BlowDelayMs = (Fr - 1) * (Fixed != 0 ? double(Fixed) : double(G->GetData().FrameDelay(BaseAttack + 6, 1)));
						break;
					}
				}
			}
			const double GateMs = Opt.GateMs > 0.0 ? Opt.GateMs : 660.0 - BlowDelayMs;
			// Physical play layer, part CreatureReach: its blow starts only at drawn contact, so from the 1997 spacing it never swings
			// and attack_wait never opens the gate; the strike is a lunge to its drawn body (LayerAssist), dodged while it swings.
			// So with the layer on, a duel that has had no gate for 8 s (the foe neither swings nor waits) opens one.
			const bool bGate1997 = !bAttacking && WaitAhead >= GateMs;
			if (bGate1997 || bAttacking || P->DuelTarget != Handle) { P->DuelTarget = Handle; P->DuelQuietSinceMs = Now; }
			const bool bGate = bGate1997 || (!bAttacking && G->CreatureReachRadiusCm(*T) > 0.0 && Now - P->DuelQuietSinceMs > 8000.0);
			// Touch boxes (Dink's point + capsule inside the hardbox + 2): the monster's, and every other sprite that hurts by touch.
			TArray<FReach> Touch;
			TArray<FReach> Others;
			TArray<double> OtherPace; // px/s a wanderer can close in (diagonal steps move x and y at full speed)
			TArray<FReach> OtherBoxes; // everything else a fist could land on (a peaceful sprite turns hostile when hit)
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				int32 L, Tp, R, B;
				if (Pair.Key == 1 || !O.bActive || O.bText || O.Screen != Screen || !G->GetHardbox(O, L, Tp, R, B))
				{
					continue;
				}
				if (Pair.Key != Handle && O.GetProp(TEXT("nohit")) != 1 && (O.GetProp(TEXT("hitpoints")) > 0 || O.Script != NAME_None))
				{
					// (The family of Joppa walks about: against a caster the boxes get 10 px more, the sword's blow lands 0.2 s after the swing starts.)
					const double Mg = Opt.bCaster ? 10.0 : 0.0;
					OtherBoxes.Add(FReach{ L - Mg, Tp - Mg, R + Mg, B + Mg });
				}
				if (O.GetProp(TEXT("touch_damage")) == 0 || O.GetProp(TEXT("hitpoints")) <= 0)
				{
					continue;
				}
				GrowByDrawnBody(O, L, Tp, R, B); // its touch is its drawn body with the layer on
				if (Pair.Key != Handle)
				{
					Others.Add(FReach{ double(L), double(Tp), double(R), double(B) });
					OtherPace.Add(1.42 * O.GetProp(TEXT("speed"), 1) * 1000.0 / FMath::Max(O.GetProp(TEXT("timing"), 33), 17));
				}
				const double M = TouchM + (Pair.Key == Handle ? 0.0 : Opt.WanderMargin);
				Touch.Add(FReach{ L - M, Tp - M, R + M, B + M });
			}
			/** Seconds before the nearest other sprite that hurts by touch could reach q (its touch box, plus the capsule). */
			auto OtherTime = [&Others, &OtherPace, TouchM](double X, double Y)
			{
				double Best = 999.0;
				for (int32 K = 0; K < Others.Num(); ++K)
				{
					const FReach& O = Others[K];
					const double Clear = FMath::Max(FMath::Max(FMath::Max3(O.L - X, 0.0, X - O.R), FMath::Max3(O.T - Y, 0.0, Y - O.B)) - TouchM, 0.0);
					Best = FMath::Min(Best, Clear / FMath::Max(OtherPace[K], 1.0));
				}
				return Best;
			};
			auto InTouch = [&Touch](double X, double Y) { for (const FReach& B : Touch) { if (B.Has(X, Y)) { return true; } } return false; };
			auto InAvoid = [&Opt](double Qx, double Qy) { return Opt.AvoidR > 0.0 && FMath::Max(FMath::Abs(Qx - Opt.AvoidX), FMath::Abs(Qy - Opt.AvoidY)) < Opt.AvoidR; };
			// Where the monster walks: its heading (mx, my px per think; every frame at timing 0) goes on after an attack or a wander turn,
			// and it re-aims at Dink every 200 ms. Still while it swings (to its blow and the animation's end).
			const double ThinkMs = FMath::Max<double>(T->GetProp(TEXT("timing")), 1000.0 / 60.0);
			const double Vx = T->GetProp(TEXT("mx")) * 1000.0 / ThinkMs, Vy = T->GetProp(TEXT("my")) * 1000.0 / ThinkMs;
			const double StillMs = bAttacking ? (BlowInMs >= 0.0 ? BlowInMs + 80.0 : 80.0) : 0.0;
			const double TouchTM = TouchM; // capsule + 2 + margin: the touch box of the monster
			int32 GrL = TL, GrT = TT, GrR = TR, GrB = TB; // its touch box, grown to its drawn body with the layer on
			GrowByDrawnBody(*T, GrL, GrT, GrR, GrB);
			// Would the monster, walking on, touch q within Sec seconds? (its hardbox now, moved along its heading)
			auto TouchSoon = [&](double Qx, double Qy, double Sec, double Extra = 0.0)
			{
				for (double Tau = 0.0; Tau <= Sec + 1e-6; Tau += 0.033)
				{
					const double Run = FMath::Max(0.0, Tau * 1000.0 - StillMs) / 1000.0;
					const double Mx = Vx * Run, My = Vy * Run;
					if (Qx >= GrL + Mx - TouchTM - Extra && Qx <= GrR + Mx + TouchTM + Extra && Qy >= GrT + My - TouchTM - Extra && Qy <= GrB + My + TouchTM + Extra) { return true; }
				}
				return false;
			};
			// The monster's dir when it attacks from q: the larger axis towards q (get_distance_and_dir, smooth_follow off).
			auto AttackDirFrom = [&](double Qx, double Qy)
			{
				const double Dx = FMath::Abs(Tx - Qx), Dy = FMath::Abs(Ty - Qy);
				return Dx > Dy ? (Tx > Qx ? 4 : 6) : (Ty > Qy ? 8 : 2);
			};
			const int32 CommittedDir = T->Dir;
			// Would its blow land on Dink at q? (his picture while punching: -19..19 x -10..10, plus the margin)
			auto BlowHits = [&](double Qx, double Qy)
			{
				if (Opt.bCaster) { return false; }
				const int32 Dir = bAttacking ? CommittedDir : AttackDirFrom(Qx, Qy);
				const double M = Opt.Margin;
				return ReachBox(Qx - 19 - M, Qy - 10 - M, Qx + 19 + M, Qy + 10 + M, Dir, TRange).Has(Tx, Ty);
			};
			auto FaceDirTo = [&](double Qx, double Qy)
			{
				const double Dx = Tx - Qx, Dy = Ty - Qy;
				return FMath::Abs(Dx) >= FMath::Abs(Dy) ? (Dx > 0 ? 6 : 4) : (Dy > 0 ? 2 : 8);
			};
			auto FistHits = [&](double Qx, double Qy)
			{
				FReach Bx = ReachBox(TL, TT, TR, TB, FaceDirTo(Qx, Qy), Opt.Range);
				const double M = Opt.FistMargin;
				return Qx >= Bx.L + M && Qx <= Bx.R - M && Qy >= Bx.T + M && Qy <= Bx.B - M;
			};
			// Walks: the grid without the touch boxes.
			const int32 DinkCell = CellAt(Dk.X, Dk.Y);
			TArray<float> Open;
			OpennessMap(Open); // 1 = open ground, small = a dead end or a corridor: the fight is drawn to open ground
			TArray<double> DistDink;
			TArray<int32> Parent;
			{
				const TArray<uint8> Walkable = P->Free;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (P->Free[I] && I != DinkCell)
					{
						const FIntPoint C = CellCentre(I);
						if (InTouch(C.X, C.Y)) { P->Free[I] = 0; }
					}
				}
				WalkDistances(DinkCell, 0.0, DistDink, &Parent);
				P->Free = Walkable;
			}
			const double Cheb0 = FMath::Max(FMath::Abs(Tx - Dk.X), FMath::Abs(Ty - Dk.Y));
			// A charged fireball at range, along a clear row or column (the monster walks up to him meanwhile).
			if (Opt.CastFrom > 0.0 && T->GetProp(TEXT("brain")) == 9 && !bAttacking && !InAvoid(Dk.X, Dk.Y) && Cheb0 >= Opt.CastFrom && Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost")))
			{
				int32 Dir = 0;
				const double Dx = Tx - Dk.X, Dy = Ty - Dk.Y;
				if (FMath::Abs(Dy) <= 6.0 && FMath::Abs(Dx) >= 40.0 && FMath::Abs(Dx) <= 260.0) { Dir = Dx > 0 ? 6 : 4; }
				else if (FMath::Abs(Dx) <= 6.0 && FMath::Abs(Dy) >= 40.0 && FMath::Abs(Dy) <= 260.0) { Dir = Dy > 0 ? 2 : 8; }
				if (Dir != 0 && LineClear(Screen, FMath::RoundToInt32(Dk.X), FMath::RoundToInt32(Dk.Y), Dir, Handle, MissileObstacles(Screen, Handle)))
				{
					Face(Screen, Dk.X, Dk.Y, Dir);
					if (G->PlayerCastMagic())
					{
						++P->Casts;
						P->HoldUntilMs = Now + 150.0;
						return;
					}
				}
			}
			// The goal.
			auto Safe = [&](double Qx, double Qy) { return bGate || !BlowHits(Qx, Qy); };
			// A punch from q that would also reach another sprite (it turns hostile) is no strike.
			auto HitsOthers = [&](double Qx, double Qy)
			{
				const int32 Dir = FaceDirTo(Qx, Qy);
				for (const FReach& Ob : OtherBoxes)
				{
					const FReach Bx = ReachBox(Ob.L, Ob.T, Ob.R, Ob.B, Dir, Opt.Range);
					if (Bx.Has(Qx, Qy)) { return true; }
				}
				return false;
			};
			int32 Goal = INDEX_NONE;
			const TCHAR* Mode = TEXT("stand");
			const bool bNowInBlow = BlowHits(Dk.X, Dk.Y);
			const double OtherNow = OtherTime(Dk.X, Dk.Y);
			const double WalkSecPerPx = 1.0 / (WalkPxPerMs * 1000.0);
			const auto NoExtra = [](int32, const FIntPoint&) { return 0.0; };
			// The cheapest (walk + Extra) cell Ok accepts, INDEX_NONE if none.
			auto Nearest = [&](TFunctionRef<bool(int32, const FIntPoint&)> Ok, TFunctionRef<double(int32, const FIntPoint&)> Extra)
			{
				int32 Pick = INDEX_NONE;
				double Best = 1e9;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistDink[I] < 0.0) { continue; }
					const FIntPoint C = CellCentre(I);
					if (!Ok(I, C)) { continue; }
					const double Cost = DistDink[I] + Extra(I, C);
					if (Cost < Best) { Best = Cost; Pick = I; }
				}
				return Pick;
			};
			// A cell no other wanderer reaches before Dink has walked there and stood for HoldSec.
			auto OthersLate = [&](int32 I, const FIntPoint& C, double HoldSec) { return OtherTime(C.X, C.Y) >= DistDink[I] * WalkSecPerPx + HoldSec; };
			auto Isolation = [&](int32 I, const FIntPoint& C) { return 120.0 * FMath::Max(0.0, 2.5 - OtherTime(C.X, C.Y)) + 200.0 * FMath::Max(0.0, 0.6 - double(Open[I])); };
			// A peaceful target (brain 16: a goblin walking about) is pulled first: a charged fireball from a cell level with it, 100-230 px off,
			// with a clear line, where no other goblin reaches him first and there is room to run. Its `hit` then makes only it hostile.
			if (T->GetProp(TEXT("brain")) != 9 && Opt.bPull)
			{
				const TArray<FIntRect> Obstacles = MissileObstacles(Screen, Handle);
				const bool bCharged = Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost"));
				auto LineDir = [&](double Qx, double Qy)
				{
					const double Dx = Tx - Qx, Dy = Ty - Qy;
					if (FMath::Abs(Dy) <= 3.0 && FMath::Abs(Dx) >= 100.0 && FMath::Abs(Dx) <= 230.0) { return Dx > 0 ? 6 : 4; }
					if (FMath::Abs(Dx) <= 3.0 && FMath::Abs(Dy) >= 100.0 && FMath::Abs(Dy) <= 230.0) { return Dy > 0 ? 2 : 8; }
					return 0;
				};
				// LineClear sees the sprites where they stand. The fireball is in the air for up to 0.75 s: item-fb.c waits 100 ms, then
				// 6 px a frame at timing 0 (360 px/s), and missile_brain (D:14240) ends it on the first live sprite whose hardbox,
				// inflated by its range (10), holds it. So a walker that can step into the line before the ball passes would take the
				// ball (and its `hit` makes it hostile too: s3-gs.c). Every other live sprite that can be hit gets its walking reach then.
				struct FFlight { double L, T, R, B, Pace; };
				TArray<FFlight> Walkers;
				for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
				{
					const FDinkSprite& O = Pair.Value;
					int32 L, Tp, R, B;
					if (Pair.Key == 1 || Pair.Key == Handle || !O.bActive || O.bText || O.Screen != Screen || O.GetProp(TEXT("nohit")) == 1 || O.bNoTouch
						|| O.GetProp(TEXT("speed")) <= 0 || !G->GetHardbox(O, L, Tp, R, B))
					{
						continue;
					}
					Walkers.Add(FFlight{ L - 10.0, Tp - 10.0, R + 10.0, B + 10.0,
						1.42 * O.GetProp(TEXT("speed"), 1) * 1000.0 / FMath::Max(O.GetProp(TEXT("timing"), 33), 17) });
				}
				auto FlightClear = [&](double Qx, double Qy, int32 Dir)
				{
					const FIntPoint Step = Dir == 6 ? FIntPoint(6, 0) : Dir == 4 ? FIntPoint(-6, 0) : Dir == 2 ? FIntPoint(0, 6) : FIntPoint(0, -6);
					FVector2D M(Qx + (Dir == 6 ? 30 : Dir == 4 ? -30 : 0), Qy);
					const double Reached = Dir == 6 || Dir == 4 ? FMath::Abs(Tx - Qx) : FMath::Abs(Ty - Qy);
					for (int32 N = 0; N * 6.0 <= Reached + 6.0; ++N, M += FVector2D(Step))
					{
						const double Sec = 0.1 + N * 6.0 / 360.0 + 0.1; // the wait, the flight so far, a frame or so of slack
						for (const FFlight& W : Walkers)
						{
							const double Away = FMath::Max(FMath::Max3(W.L - M.X, 0.0, M.X - W.R), FMath::Max3(W.T - M.Y, 0.0, M.Y - W.B));
							if (Away <= W.Pace * Sec) { return false; }
						}
					}
					return true;
				};
				const int32 PullGoal = Nearest([&](int32 I, const FIntPoint& C)
				{
					const int32 Dir = LineDir(C.X, C.Y);
					return Dir != 0 && Open[I] >= 0.5f && OthersLate(I, C, 1.5) && LineClear(Screen, C.X, C.Y, Dir, Handle, Obstacles)
						&& FlightClear(C.X, C.Y, Dir);
				}, Isolation);
				if (PullGoal != INDEX_NONE)
				{
					const FIntPoint GC = CellCentre(PullGoal);
					TArray<int32> PullPath;
					for (int32 I = PullGoal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
					{
						PullPath.Insert(I, 0);
						if (PullPath.Num() > Cols * Rows) { break; }
					}
					double Budget = WalkPxPerMs * Dt;
					double X = Dk.X, Y = Dk.Y;
					for (const int32 I : PullPath)
					{
						const FIntPoint C = CellCentre(I);
						const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
						if (Seg <= Budget) { X = C.X; Y = C.Y; Budget -= Seg; }
						else { const double A = Budget / FMath::Max(Seg, 1e-6); X += (C.X - X) * A; Y += (C.Y - Y) * A; break; }
					}
					if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
					{
						GB->GotoScreen(Screen, X - 20.0, Y);
						G->SyncDinkFromActor();
					}
					const FDinkSprite& DkP = D->GetDink();
					if (Now - P->LastLogMs >= Opt.LogMs)
					{
						P->LastLogMs = Now;
						S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: duel pull Dink %.0f,%.0f life %d; %d at %.0f,%.0f hp %d charge %d goal %d,%d other %.2f"), DkP.X, DkP.Y, Fact(TEXT("life")), Handle, T->X, T->Y,
							T->GetProp(TEXT("hitpoints")), Fact(TEXT("magic_level")), GC.X, GC.Y, OtherNow));
					}
					if (bCharged && FMath::Abs(DkP.X - GC.X) <= 3.5 && FMath::Abs(DkP.Y - GC.Y) <= 3.5)
					{
						const int32 Dir = LineDir(DkP.X, DkP.Y);
						// Checked again where he stands now, with the sprites where they are now.
						if (Dir != 0 && LineClear(Screen, FMath::RoundToInt32(DkP.X), FMath::RoundToInt32(DkP.Y), Dir, Handle, Obstacles) && FlightClear(DkP.X, DkP.Y, Dir))
						{
							Face(Screen, DkP.X, DkP.Y, Dir);
							if (G->PlayerCastMagic()) { ++P->Casts; P->HoldUntilMs = Now + 150.0; }
						}
					}
					return;
				}
			}
			if (bAttacking && BlowInMs >= 0.0 && bNowInBlow)
			{
				Mode = TEXT("dodge"); // the nearest cell out of the blow's box (the time is whatever is left)
				Goal = Nearest([&](int32, const FIntPoint& C) { return !BlowHits(C.X, C.Y); }, Isolation);
			}
			else if (OtherNow < Opt.FleeSec)
			{
				Mode = TEXT("flee"); // another goblin is coming: draw the fight away from it
				Goal = Nearest([&](int32 I, const FIntPoint& C) { return !BlowHits(C.X, C.Y) && OthersLate(I, C, 1.0); }, NoExtra);
				if (Goal == INDEX_NONE)
				{
					// None is safe by the clock: the cell with the most time before anything reaches it.
					double Best = -1e9;
					for (int32 I = 0; I < Cols * Rows; ++I)
					{
						if (DistDink[I] < 0.0) { continue; }
						const FIntPoint C = CellCentre(I);
						if (BlowHits(C.X, C.Y)) { continue; }
						const double Score = OtherTime(C.X, C.Y) - DistDink[I] * WalkSecPerPx;
						if (Score > Best) { Best = Score; Goal = I; }
					}
				}
				// Physical play layer on (drawn touch bodies are larger than the 1997 boxes): a flee that finds no better cell than his own
				// is no move at all; the other modes decide instead (22 Nov 2026, chapter 12: Dink stood 30 s "fleeing" next to the
				// second dragon while the first had 3 hit points left, and the family died meanwhile).
				if (Goal == DinkCell && G->IsPhysicalPlayActive()) { Goal = INDEX_NONE; Mode = TEXT("stand"); }
			}
			if (Goal == INDEX_NONE && TouchSoon(Dk.X, Dk.Y, Opt.TouchSec))
			{
				Mode = TEXT("sidestep"); // it is walking into him: out of its way (across its heading), not away along it
				Goal = Nearest([&](int32 I, const FIntPoint& C) { return !TouchSoon(C.X, C.Y, Opt.TouchSec + 0.3, 10.0) && Safe(C.X, C.Y) && OthersLate(I, C, 0.3); }, Isolation);
				if (Goal == INDEX_NONE)
				{
					Goal = Nearest([&](int32, const FIntPoint& C) { return !TouchSoon(C.X, C.Y, Opt.TouchSec, 4.0); }, Isolation);
				}
			}
			if (Goal == INDEX_NONE)
			{
				Mode = TEXT("strike");
				Goal = Nearest([&](int32 I, const FIntPoint& C) { return !InAvoid(C.X, C.Y) && Safe(C.X, C.Y) && FistHits(C.X, C.Y) && OthersLate(I, C, Opt.HoldSec) && !HitsOthers(C.X, C.Y) && !TouchSoon(C.X, C.Y, Opt.HoldSec - 0.1, 6.0); },
					[&](int32 I, const FIntPoint& C)
					{
						return Isolation(I, C) + (FMath::Min(FMath::Min(C.X - 20.0, 619.0 - C.X), FMath::Min<double>(C.Y, 399.0 - C.Y)) < 14.0 ? 40.0 : 0.0);
					});
			}
			// A finishing blow (25 Nov 2026, world scale on, chapter 11: Jack at 3 hit points stood on Dink in Aunt Maria's house, every cell
			// round him inside Jack's touch box, so no strike cell was safe and Dink "evaded" on the spot for 2 s until the touch killed him):
			// when the least blow (strength / 2 + 1 less its defense, run_through_tag_list D:15567) kills it and the sword reaches it from where
			// he stands, he strikes there and takes the touch.
			if (Goal == INDEX_NONE)
			{
				const int32 Hp = T->GetProp(TEXT("hitpoints"));
				if (Hp > 0 && Hp <= Fact(TEXT("strength")) / 2 + 1 - T->GetProp(TEXT("defense")) && !InAvoid(Dk.X, Dk.Y) && FistHits(Dk.X, Dk.Y) && !HitsOthers(Dk.X, Dk.Y))
				{
					Mode = TEXT("finish");
					Goal = DinkCell;
				}
			}
			if (Goal == INDEX_NONE)
			{
				// Nothing to hit from safely: wait where he is if that is out of its reach (it comes to him), else the nearest cell that is
				// (Chebyshev StageCheb from it: its attack starts inside sp_distance).
				const bool bStayOk = !InAvoid(Dk.X, Dk.Y) && !BlowHits(Dk.X, Dk.Y) && Cheb0 >= Opt.StageCheb - 6.0 && !TouchSoon(Dk.X, Dk.Y, Opt.TouchSec);
				if (bStayOk)
				{
					Mode = TEXT("wait");
					Goal = DinkCell;
				}
				else
				{
					Mode = TEXT("stage");
					Goal = Nearest([&](int32 I, const FIntPoint& C) { return !InAvoid(C.X, C.Y) && !BlowHits(C.X, C.Y) && OthersLate(I, C, 0.3) && !TouchSoon(C.X, C.Y, Opt.TouchSec, 8.0) && FMath::Max(FMath::Abs(Tx - C.X), FMath::Abs(Ty - C.Y)) >= Opt.StageCheb; }, Isolation);
					if (Goal == INDEX_NONE)
					{
						Mode = TEXT("evade");
						Goal = Nearest([&](int32, const FIntPoint& C) { return !BlowHits(C.X, C.Y); }, Isolation);
					}
				}
			}
			if (Goal == INDEX_NONE)
			{
				Goal = DinkCell;
			}
			TArray<int32> Path;
			for (int32 I = Goal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
			{
				Path.Insert(I, 0);
				if (Path.Num() > Cols * Rows) { break; }
			}
			double Budget = WalkPxPerMs * Dt;
			double X = Dk.X, Y = Dk.Y;
			for (const int32 I : Path)
			{
				const FIntPoint C = CellCentre(I);
				const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
				if (Seg <= Budget) { X = C.X; Y = C.Y; Budget -= Seg; }
				else { const double A = Budget / FMath::Max(Seg, 1e-6); X += (C.X - X) * A; Y += (C.Y - Y) * A; break; }
			}
			if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
			{
				GB->GotoScreen(Screen, X - 20.0, Y);
				G->SyncDinkFromActor();
				if (FMath::Abs(D->GetDink().X - X) > 3.0 || FMath::Abs(D->GetDink().Y - Y) > 3.0)
				{
					P->Free[CellAt(X, Y)] = 0; // the capsule did not fit: not walkable
				}
			}
			const FDinkSprite& Dk2 = D->GetDink();
			const FIntPoint GoalC = CellCentre(Goal);
			if (Now - P->LastLogMs >= Opt.LogMs)
			{
				P->LastLogMs = Now;
				S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: duel %s Dink %.0f,%.0f life %d; %d at %.0f,%.0f hp %d dir %d seq %d frame %d attack in %.0f blow in %.0f touch %d other %.2f; goal %d,%d step %.1f,%.1f v %.0f,%.0f hold %d"),
					Mode, Dk2.X, Dk2.Y, Fact(TEXT("life")), Handle, T->X, T->Y, T->GetProp(TEXT("hitpoints")), T->Dir, Seq, T->GetProp(TEXT("frame")),
					WaitAhead, BlowInMs, Touch.Num(), OtherNow, GoalC.X, GoalC.Y, X, Y, Vx, Vy, int32(P->HoldUntilMs - Now)));
			}
			if ((FCString::Strcmp(Mode, TEXT("strike")) != 0 && FCString::Strcmp(Mode, TEXT("finish")) != 0) || FMath::Abs(Dk2.X - GoalC.X) > 3.5 || FMath::Abs(Dk2.Y - GoalC.Y) > 3.5)
			{
				return;
			}
			// At the strike cell: face the target and swing (one punch per animation: 0.4 s, Dink cannot move meanwhile: sp_nocontrol).
			// Against a caster the family wanders into the swing: hold it while the blow would reach one of them (or the other dragon).
			if (Opt.bCaster && HitsOthers(Dk2.X, Dk2.Y)) { return; }
			const int32 FaceDir = FaceDirTo(Dk2.X, Dk2.Y);
			Face(Screen, Dk2.X, Dk2.Y, FaceDir);
			if (Now >= P->NextPunchMs && ArmFists())
			{
				G->PlayerAttack();
				P->NextPunchMs = Now + 450.0;
				P->HoldUntilMs = Now + 400.0;
			}
		}
		/**
		 * Several hostile monsters at once (brain 9, chasing Dink): the three knights of SCR_521 (40 hp, defense 6, strength 12, range 50, distance 62, 60 px/s).
		 * DuelFight's model for each of them: a blow already under way lands where Dink stands when its animation reaches the special frame (the monster
		 * stands still meanwhile); one that is not attacking and whose attack_wait has passed (or is near) could start a blow at any cell within sp_distance
		 * of it. Their blows hit every sprite in the box (the melee rule), each other included, so a Dink who is never in a box, and who stands where the
		 * monsters come together to swing at him, lets them kill each other (traced: a dead Dink standing still saw two of three dead in 150 s). Each frame,
		 * in order: (1) dodge a pending blow, by the shortest walk out of every pending box; (2) a monster walking into him: sidestep; (3) a cell in the
		 * potential box of one that could attack: leave it; (4) a charged fireball along a clear row or column when every monster is far; (5) a punch from a
		 * cell where the fist reaches one and no pending or potential blow reaches him; (6) wait outside every box, about BaitCheb from the nearest monster.
		 */
		void SquadFight(const FSquadOpts& Opt = FSquadOpts()) const
		{
			G->SyncDinkFromActor();
			const FDinkSprite& Dk = D->GetDink();
			const int32 Screen = Dk.Screen;
			const double Now = S->GetNowMs();
			const double Dt = P->LastWalkMs < 0.0 ? 17.0 : FMath::Clamp(Now - P->LastWalkMs, 0.0, 100.0);
			P->LastWalkMs = Now;
			if (Now < P->HoldUntilMs)
			{
				return;
			}
			struct FFoe
			{
				int32 H = 0;
				const FDinkSprite* T = nullptr;
				int32 L = 0, Tp = 0, R = 0, B = 0;
				double X = 0.0, Y = 0.0;
				int32 Range = 0, Distance = 62, Hp = 0, Dir = 0;
				bool bAttacking = false, bGate = false;
				double BlowInMs = -1.0, WaitAhead = 0.0, Vx = 0.0, Vy = 0.0, StillMs = 0.0, Pace = 85.0;
			};
			TArray<FFoe> Foes;
			TArray<FReach> Touch;
			const double CapPx = CapsulePx(Screen, Dk.X, Dk.Y);
			const double TouchM = 2.0 + CapPx + Opt.Margin;
			TArray<int32> Handles;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				if (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == Screen && O.GetProp(TEXT("hitpoints")) > 0 && O.GetProp(TEXT("brain")) == 9)
				{
					Handles.Add(Pair.Key);
				}
			}
			Handles.Sort();
			for (const int32 H : Handles)
			{
				FFoe Fo;
				Fo.H = H;
				Fo.T = D->FindSprite(H);
				if (!Fo.T || !G->GetHardbox(*Fo.T, Fo.L, Fo.Tp, Fo.R, Fo.B))
				{
					continue;
				}
				const FDinkSprite& T = *Fo.T;
				Fo.X = FMath::RoundToDouble(T.X);
				Fo.Y = FMath::RoundToDouble(T.Y);
				Fo.Range = T.GetProp(TEXT("range"));
				Fo.Distance = T.GetProp(TEXT("distance"), 50);
				Fo.Hp = T.GetProp(TEXT("hitpoints"));
				Fo.Dir = T.Dir;
				const int32 Seq = T.GetProp(TEXT("seq"));
				const int32 BaseAttack = T.GetProp(TEXT("base_attack"), -1);
				Fo.bAttacking = BaseAttack > 0 && Seq > 0 && (Seq / 10) * 10 == BaseAttack;
				if (Fo.bAttacking)
				{
					const int32 Frame = T.GetProp(TEXT("frame"));
					int32 Special = 0;
					for (int32 Fr = 1; Fr <= 30; ++Fr)
					{
						const FDinkFrameInfo* Fi = G->GetData().FindFrame(Seq, Fr);
						if (!Fi) { break; }
						if (Fi->bSpecial) { Special = Fr; break; }
					}
					if (Special > 0 && Frame < Special)
					{
						const int32 Fixed = T.GetProp(TEXT("frame_delay"));
						const double Fd = Fixed != 0 ? Fixed : G->GetData().FrameDelay(Seq, FMath::Max(Frame, 1));
						Fo.BlowInMs = Frame < 1 ? Special * Fd : FMath::Max(0.0, T.FrameDelayMs - G->GetBrainClockMs()) + (Special - Frame - 1) * Fd;
					}
				}
				Fo.WaitAhead = T.GetProp(TEXT("attack_wait")) - Now;
				double BlowDelayMs = 275.0;
				if (BaseAttack > 0)
				{
					for (int32 Fr = 1; Fr <= 30; ++Fr)
					{
						const FDinkFrameInfo* Fi = G->GetData().FindFrame(BaseAttack + 6, Fr);
						if (!Fi) { break; }
						if (Fi->bSpecial)
						{
							const int32 Fixed = T.GetProp(TEXT("frame_delay"));
							BlowDelayMs = (Fr - 1) * (Fixed != 0 ? double(Fixed) : double(G->GetData().FrameDelay(BaseAttack + 6, 1)));
							break;
						}
					}
				}
				const double GateMs = Opt.GateMs > 0.0 ? Opt.GateMs : 660.0 - BlowDelayMs;
				Fo.bGate = !Fo.bAttacking && Fo.WaitAhead >= GateMs;
				// physical play layer on (part CreatureReach): a foe that has given no gate for 8 s opens one (see DuelFight)
				{
					double& Quiet = P->SquadQuietSinceMs.FindOrAdd(Fo.H, Now);
					if (Fo.bGate || Fo.bAttacking) Quiet = Now;
					else if (Now - Quiet > 8000.0 && G->CreatureReachRadiusCm(T) > 0.0) Fo.bGate = true;
				}
				const double ThinkMs = FMath::Max<double>(T.GetProp(TEXT("timing")), 1000.0 / 60.0);
				Fo.Vx = T.GetProp(TEXT("mx")) * 1000.0 / ThinkMs;
				Fo.Vy = T.GetProp(TEXT("my")) * 1000.0 / ThinkMs;
				Fo.StillMs = Fo.bAttacking ? (Fo.BlowInMs >= 0.0 ? Fo.BlowInMs + 80.0 : 80.0) : 0.0;
				Fo.Pace = 1.42 * T.GetProp(TEXT("speed"), 1) * 1000.0 / FMath::Max(T.GetProp(TEXT("timing"), 33), 17);
				Touch.Add(FReach{ double(Fo.L) - TouchM, double(Fo.Tp) - TouchM, double(Fo.R) + TouchM, double(Fo.B) + TouchM });
				Foes.Add(Fo);
			}
			if (Foes.IsEmpty())
			{
				return;
			}
			// The stall clock (Opt.PressAfterSec). 13 Dec 2026, layer on: a drifted chapter 8 left one knight at 7 hp milling 70-80 px from Dink in
			// SCR_521's south-west corner (Dink "waited" at 47,339 for 69 s; something between them stopped the knight's straight chase) and PathCheb
			// kept every walk from closing in, so the step timed out with nobody hurt. A fight that has stalled presses until Dink is hurt.
			bool bPress = false;
			if (Opt.PressAfterSec > 0.0)
			{
				const int32 Life = Fact(TEXT("life"));
				int32 HpSum = 0;
				for (const FFoe& Fo : Foes) { HpSum += FMath::Max(Fo.Hp, 0); }
				const int32 Key = (FMath::Min(HpSum, 99999) * 16 + FMath::Min(Foes.Num(), 15)) * 1024 + FMath::Clamp(Life, 0, 1023);
				if (Now - P->SquadSeenMs > 1000.0)
				{
					// a new fight, or SquadFight was not run for a while (an elixir, StallBreak): the clock starts again
					P->bSquadPress = false;
					P->SquadStallKey = Key;
					P->SquadStallSinceMs = Now;
				}
				else if (Key != P->SquadStallKey)
				{
					if (P->bSquadPress && Life < P->SquadPressLife)
					{
						P->bSquadPress = false;
						S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: squad press ends: Dink hurt (life %d, was %d)"), Life, P->SquadPressLife));
					}
					P->SquadStallKey = Key;
					P->SquadStallSinceMs = Now;
				}
				P->SquadSeenMs = Now;
				if (P->bSquadPress) { P->SquadPressLife = FMath::Max(P->SquadPressLife, Life); }
				if (!P->bSquadPress && Now - P->SquadStallSinceMs > Opt.PressAfterSec * 1000.0)
				{
					P->bSquadPress = true;
					P->SquadPressLife = Life;
					S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: squad press: %d monsters' hit points (%d) and Dink's life (%d) unchanged for %.1f s"),
						Foes.Num(), HpSum, Life, (Now - P->SquadStallSinceMs) / 1000.0));
				}
				bPress = P->bSquadPress;
			}
			const double PathCheb = bPress ? 0.0 : Opt.PathCheb;
			BuildGrid(Screen);
			// Dink's picture while punching or standing: -19..19 x -10..10 (plus the margin).
			auto HitBy = [&](const FFoe& Fo, int32 FoeDir, double Qx, double Qy)
			{
				const double M = Opt.Margin;
				return ReachBox(Qx - 19 - M, Qy - 10 - M, Qx + 19 + M, Qy + 10 + M, FoeDir, Fo.Range).Has(Fo.X, Fo.Y);
			};
			auto AttackDirFrom = [&](const FFoe& Fo, double Qx, double Qy)
			{
				const double Dx = FMath::Abs(Fo.X - Qx), Dy = FMath::Abs(Fo.Y - Qy);
				return Dx > Dy ? (Fo.X > Qx ? 4 : 6) : (Fo.Y > Qy ? 8 : 2);
			};
			// A blow under way that has not landed yet and would hit q.
			auto Pending = [&](double Qx, double Qy)
			{
				for (const FFoe& Fo : Foes) { if (Fo.bAttacking && Fo.BlowInMs >= 0.0 && HitBy(Fo, Fo.Dir, Qx, Qy)) { return true; } }
				return false;
			};
			// A monster that could begin a blow at q (inside its sp_distance, attack_wait passed or near) and whose blow would hit q.
			auto Potential = [&](double Qx, double Qy)
			{
				for (const FFoe& Fo : Foes)
				{
					if (Fo.bAttacking || Fo.bGate) { continue; }
					if (FMath::Max(FMath::Abs(Fo.X - Qx), FMath::Abs(Fo.Y - Qy)) >= Fo.Distance + 8.0) { continue; }
					if (HitBy(Fo, AttackDirFrom(Fo, Qx, Qy), Qx, Qy)) { return true; }
				}
				return false;
			};
			auto InTouch = [&Touch](double X, double Y) { for (const FReach& Bx : Touch) { if (Bx.Has(X, Y)) { return true; } } return false; };
			// Would a monster, walking on along its heading, touch q within Sec seconds?
			auto TouchSoon = [&](double Qx, double Qy, double Sec, double Extra = 0.0)
			{
				for (const FFoe& Fo : Foes)
				{
					for (double Tau = 0.0; Tau <= Sec + 1e-6; Tau += 0.033)
					{
						const double Run = FMath::Max(0.0, Tau * 1000.0 - Fo.StillMs) / 1000.0;
						const double Mx = Fo.Vx * Run, My = Fo.Vy * Run;
						if (Qx >= Fo.L + Mx - TouchM - Extra && Qx <= Fo.R + Mx + TouchM + Extra && Qy >= Fo.Tp + My - TouchM - Extra && Qy <= Fo.B + My + TouchM + Extra) { return true; }
					}
				}
				return false;
			};
			auto FaceDirTo = [&](const FFoe& Fo, double Qx, double Qy)
			{
				const double Dx = Fo.X - Qx, Dy = Fo.Y - Qy;
				return FMath::Abs(Dx) >= FMath::Abs(Dy) ? (Dx > 0 ? 6 : 4) : (Dy > 0 ? 2 : 8);
			};
			auto FistHits = [&](const FFoe& Fo, double Qx, double Qy)
			{
				const FReach Bx = ReachBox(Fo.L, Fo.Tp, Fo.R, Fo.B, FaceDirTo(Fo, Qx, Qy), Opt.Range);
				const double M = Opt.FistMargin;
				return Qx >= Bx.L + M && Qx <= Bx.R - M && Qy >= Bx.T + M && Qy <= Bx.B - M;
			};
			/** Seconds before the nearest monster could reach q's touch box. */
			auto FoeTime = [&](double X, double Y)
			{
				double Best = 999.0;
				for (const FFoe& Fo : Foes)
				{
					const double Clear = FMath::Max(FMath::Max(FMath::Max3(Fo.L - X, 0.0, X - Fo.R), FMath::Max3(Fo.Tp - Y, 0.0, Y - Fo.B)) - TouchM, 0.0);
					Best = FMath::Min(Best, Clear / FMath::Max(Fo.Pace, 1.0));
				}
				return Best;
			};
			auto NearestCheb = [&](double X, double Y)
			{
				double Best = 1e9;
				for (const FFoe& Fo : Foes) { Best = FMath::Min(Best, FMath::Max(FMath::Abs(Fo.X - X), FMath::Abs(Fo.Y - Y))); }
				return Best;
			};
			const int32 DinkCell = CellAt(Dk.X, Dk.Y);
			TArray<float> Open;
			OpennessMap(Open);
			TArray<double> DistDink;
			TArray<int32> Parent;
			{
				const TArray<uint8> Walkable = P->Free;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (P->Free[I] && I != DinkCell)
					{
						const FIntPoint C = CellCentre(I);
						// Opt.PathCheb: the walk keeps this far (Chebyshev px) from every monster too, so no goal is reached past them
						// (19 Nov 2026: "leave" walked between the knights to a cell behind them and all three swung at once).
						if (InTouch(C.X, C.Y) || (PathCheb > 0.0 && NearestCheb(C.X, C.Y) < PathCheb && NearestCheb(C.X, C.Y) < NearestCheb(Dk.X, Dk.Y))) { P->Free[I] = 0; }
					}
				}
				WalkDistances(DinkCell, 0.0, DistDink, &Parent);
				P->Free = Walkable;
				// Walled in by those rules (21 Nov 2026: at the south edge with a knight 30 px off, Dink's own cell was the only one left and he
				// stood in the knight's touch): plan on the walkable ground alone.
				int32 Reachable = 0;
				for (int32 I = 0; I < Cols * Rows && Reachable < 8; ++I) { Reachable += DistDink[I] >= 0.0 ? 1 : 0; }
				if (Reachable < 8) { WalkDistances(DinkCell, 0.0, DistDink, &Parent); }
			}
			const double WalkSecPerPx = 1.0 / (WalkPxPerMs * 1000.0);
			// A charged fireball along a clear row or column at the nearest monster that has one, when no monster is close.
			double MinCheb = NearestCheb(Dk.X, Dk.Y);
			if (Opt.CastFrom > 0.0 && MinCheb >= Opt.CastFrom && !Pending(Dk.X, Dk.Y) && Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost")))
			{
				for (const FFoe& Fo : Foes)
				{
					int32 Dir = 0;
					const double Dx = Fo.X - Dk.X, Dy = Fo.Y - Dk.Y;
					if (FMath::Abs(Dy) <= 6.0 && FMath::Abs(Dx) >= 40.0 && FMath::Abs(Dx) <= 260.0) { Dir = Dx > 0 ? 6 : 4; }
					else if (FMath::Abs(Dx) <= 6.0 && FMath::Abs(Dy) >= 40.0 && FMath::Abs(Dy) <= 260.0) { Dir = Dy > 0 ? 2 : 8; }
					if (Dir != 0 && LineClear(Screen, FMath::RoundToInt32(Dk.X), FMath::RoundToInt32(Dk.Y), Dir, Fo.H, MissileObstacles(Screen, Fo.H)))
					{
						Face(Screen, Dk.X, Dk.Y, Dir);
						if (G->PlayerCastMagic())
						{
							++P->Casts;
							P->HoldUntilMs = Now + 150.0;
							return;
						}
					}
				}
			}
			auto Isolation = [&](int32 I, const FIntPoint& C) { return 120.0 * FMath::Max(0.0, 1.0 - FoeTime(C.X, C.Y)) + 200.0 * FMath::Max(0.0, 0.6 - double(Open[I]))
				// the screen's edge is a wall three knights pin him against (seen 16 Nov 2026: dodged to y 15 on SCR_521 and cut down there)
				// (150 within 45 px was too weak: "leave" still walked him into the north-east corner, 19 Nov 2026)
				+ 600.0 * FMath::Max(0.0, 1.0 - FMath::Min(FMath::Min(C.X - 20.0, 619.0 - C.X), FMath::Min<double>(C.Y, 399.0 - C.Y)) / 80.0); };
			const auto NoExtra = [](int32, const FIntPoint&) { return 0.0; };
			auto Nearest = [&](TFunctionRef<bool(int32, const FIntPoint&)> Ok, TFunctionRef<double(int32, const FIntPoint&)> Extra)
			{
				int32 Pick = INDEX_NONE;
				double Best = 1e9;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistDink[I] < 0.0) { continue; }
					const FIntPoint C = CellCentre(I);
					if (!Ok(I, C)) { continue; }
					const double Cost = DistDink[I] + Extra(I, C);
					if (Cost < Best) { Best = Cost; Pick = I; }
				}
				return Pick;
			};
			int32 Goal = INDEX_NONE;
			const TCHAR* Mode = TEXT("stand");
			if (Pending(Dk.X, Dk.Y))
			{
				Mode = TEXT("dodge");
				Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y) && !Potential(C.X, C.Y); }, Isolation);
				if (Goal == INDEX_NONE)
				{
					Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y); }, Isolation);
				}
			}
			if (Goal == INDEX_NONE && TouchSoon(Dk.X, Dk.Y, Opt.TouchSec))
			{
				Mode = TEXT("sidestep");
				Goal = Nearest([&](int32, const FIntPoint& C) { return !TouchSoon(C.X, C.Y, Opt.TouchSec + 0.3, 10.0) && !Pending(C.X, C.Y) && !Potential(C.X, C.Y); }, Isolation);
				if (Goal == INDEX_NONE)
				{
					Goal = Nearest([&](int32, const FIntPoint& C) { return !TouchSoon(C.X, C.Y, Opt.TouchSec, 4.0) && !Pending(C.X, C.Y); }, Isolation);
				}
			}
			// Hurt (below 60 % of lifemax) with the squad near: run, not strike. The cell within 150 px of walking that is farthest from the
			// nearest monster, away from the screen's edge; a charged fireball is still thrown from the cast check above once they are
			// 90 px off. (19 Nov 2026: in A25's random stream the knights wore an 18-life Dink down while he stood to strike.)
			if (Goal == INDEX_NONE && Opt.KiteBelow > 0.0 && Fact(TEXT("life")) < Opt.KiteBelow * Fact(TEXT("lifemax")) && MinCheb < 150.0)
			{
				Mode = TEXT("kite");
				double BestK = -1e9;
				const bool bKiteCharged = Opt.CastFrom > 0.0 && Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost"));
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistDink[I] < 0.0 || DistDink[I] > 150.0) { continue; }
					const FIntPoint C = CellCentre(I);
					if (Pending(C.X, C.Y)) { continue; }
					const double Edge = FMath::Min(FMath::Min(C.X - 20.0, 619.0 - C.X), FMath::Min<double>(C.Y, 399.0 - C.Y));
					// 120 px from the nearest is far enough; past that the open middle counts as much (21 Nov 2026: with 200 / 0.8 x 80 the
					// kite ran into the west edge again and again and the knights caught Dink there)
					double Score = 1.5 * FMath::Min(NearestCheb(C.X, C.Y), 120.0) + FMath::Min(Edge, 100.0) - 0.15 * DistDink[I];
					// charged: a cell in a row or column with a monster 90-260 px off, where the cast check above throws (21 Nov 2026: the
					// last two knights stood and Dink kited at 8 life for 80 s without a line of fire)
					if (bKiteCharged && NearestCheb(C.X, C.Y) >= FMath::Max(Opt.CastFrom, 90.0))
					{
						for (const FFoe& Fo : Foes)
						{
							const double Ax = FMath::Abs(Fo.X - C.X), Ay = FMath::Abs(Fo.Y - C.Y);
							if ((Ay <= 4.0 && Ax <= 260.0) || (Ax <= 4.0 && Ay <= 260.0)) { Score += 80.0; break; }
						}
					}
					if (Score > BestK) { BestK = Score; Goal = I; }
				}
			}
			if (Goal == INDEX_NONE && Potential(Dk.X, Dk.Y))
			{
				Mode = TEXT("leave");
				Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y) && !Potential(C.X, C.Y) && !TouchSoon(C.X, C.Y, Opt.TouchSec, 6.0); }, Isolation);
			}
			int32 StrikeFoe = INDEX_NONE;
			if (Goal == INDEX_NONE && Opt.bStrike)
			{
				Mode = TEXT("strike");
				Goal = Nearest([&](int32, const FIntPoint& C)
				{
					bool bReach = false;
					for (const FFoe& Fo : Foes) { bReach = bReach || FistHits(Fo, C.X, C.Y); }
					return bReach && !Pending(C.X, C.Y) && !Potential(C.X, C.Y) && !TouchSoon(C.X, C.Y, Opt.HoldSec - 0.1, 6.0);
				}, Isolation);
			}
			if (Goal == INDEX_NONE)
			{
				// Pressing: wait and bait within BaitCheb + 12 px of the nearest monster (where it can start a blow, so it swings or gives a gate), not
				// in a far cell it does not come to; where no such cell is reachable, as before.
				const double PressCheb = Opt.BaitCheb + 12.0;
				const bool bStayOk = !Pending(Dk.X, Dk.Y) && !Potential(Dk.X, Dk.Y) && !TouchSoon(Dk.X, Dk.Y, Opt.TouchSec) && MinCheb >= Opt.BaitCheb - 6.0 && (!bPress || MinCheb <= PressCheb);
				if (bStayOk)
				{
					Mode = TEXT("wait");
					Goal = DinkCell;
				}
				else
				{
					Mode = TEXT("bait");
					if (bPress)
					{
						Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y) && !Potential(C.X, C.Y) && !TouchSoon(C.X, C.Y, Opt.TouchSec, 8.0) && NearestCheb(C.X, C.Y) >= Opt.BaitCheb && NearestCheb(C.X, C.Y) <= PressCheb; }, Isolation);
					}
					if (Goal == INDEX_NONE)
					{
						Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y) && !Potential(C.X, C.Y) && !TouchSoon(C.X, C.Y, Opt.TouchSec, 8.0) && NearestCheb(C.X, C.Y) >= Opt.BaitCheb; }, Isolation);
					}
					if (Goal == INDEX_NONE)
					{
						// Out of a touch that is coming first (21 Nov 2026: with only "not in a blow's box" the nearest such cell was Dink's own,
						// and he stood at the screen's south edge while a knight walked into him, touch 5 every 400 ms).
						Mode = TEXT("evade");
						Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y) && !TouchSoon(C.X, C.Y, Opt.TouchSec, 4.0); }, Isolation);
						if (Goal == INDEX_NONE)
						{
							Goal = Nearest([&](int32, const FIntPoint& C) { return !Pending(C.X, C.Y); }, Isolation);
						}
					}
				}
			}
			if (Goal == INDEX_NONE)
			{
				Goal = DinkCell;
			}
			TArray<int32> Path;
			for (int32 I = Goal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
			{
				Path.Insert(I, 0);
				if (Path.Num() > Cols * Rows) { break; }
			}
			double Budget = WalkPxPerMs * Dt;
			double X = Dk.X, Y = Dk.Y;
			for (const int32 I : Path)
			{
				const FIntPoint C = CellCentre(I);
				const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
				if (Seg <= Budget) { X = C.X; Y = C.Y; Budget -= Seg; }
				else { const double A = Budget / FMath::Max(Seg, 1e-6); X += (C.X - X) * A; Y += (C.Y - Y) * A; break; }
			}
			if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
			{
				GB->GotoScreen(Screen, X - 20.0, Y);
				G->SyncDinkFromActor();
				if (FMath::Abs(D->GetDink().X - X) > 3.0 || FMath::Abs(D->GetDink().Y - Y) > 3.0)
				{
					P->Free[CellAt(X, Y)] = 0; // the capsule did not fit: not walkable
				}
			}
			const FDinkSprite& Dk2 = D->GetDink();
			const FIntPoint GoalC = CellCentre(Goal);
			if (Now - P->LastLogMs >= Opt.LogMs)
			{
				P->LastLogMs = Now;
				FString FoeText;
				for (const FFoe& Fo : Foes)
				{
					FoeText += FString::Printf(TEXT(" [%d %.0f,%.0f hp %d %s wait %.0f blow %.0f]"), Fo.H, Fo.X, Fo.Y, Fo.Hp, Fo.bAttacking ? TEXT("atk") : (Fo.bGate ? TEXT("gate") : TEXT("rdy")), Fo.WaitAhead, Fo.BlowInMs);
				}
				int32 Reach = 0, Walk = 0;
				for (int32 I = 0; I < Cols * Rows; ++I) { Reach += DistDink[I] >= 0.0 ? 1 : 0; Walk += P->Free[I] ? 1 : 0; }
				S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: squad %s Dink %.0f,%.0f life %d;%s goal %d,%d step %.1f,%.1f hold %d cells %d/%d%s"),
					Mode, Dk2.X, Dk2.Y, Fact(TEXT("life")), *FoeText, GoalC.X, GoalC.Y, X, Y, int32(P->HoldUntilMs - Now), Reach, Walk, bPress ? TEXT(" press") : TEXT("")));
			}
			if (FCString::Strcmp(Mode, TEXT("strike")) != 0 || FMath::Abs(Dk2.X - GoalC.X) > 3.5 || FMath::Abs(Dk2.Y - GoalC.Y) > 3.5)
			{
				return;
			}
			// At the strike cell: face the monster whose fist box holds the cell (the lowest hit points first) and swing.
			for (int32 K = 0; K < Foes.Num(); ++K)
			{
				if (FistHits(Foes[K], Dk2.X, Dk2.Y) && (StrikeFoe == INDEX_NONE || Foes[K].Hp < Foes[StrikeFoe].Hp)) { StrikeFoe = K; }
			}
			if (StrikeFoe == INDEX_NONE)
			{
				return;
			}
			Face(Screen, Dk2.X, Dk2.Y, FaceDirTo(Foes[StrikeFoe], Dk2.X, Dk2.Y));
			if (Now >= P->NextPunchMs && ArmFists())
			{
				G->PlayerAttack();
				P->NextPunchMs = Now + 450.0;
				P->HoldUntilMs = Now + 400.0;
			}
		}
		/**
		 * Running circles (the three knights of SCR_521: 100 hit points each as the remake runs s3-camps.c, defense 6, 60 px/s straight, and a
		 * fireball does 2-3). Dink walks 180 px/s, the chasers steer at where he is (pure pursuit at 85 px/s at best): on a circle of radius R
		 * they settle on a smaller one inside, and stay at least about 0.7 R from him (simulated). So he runs the track, never stopping except
		 * to fire: the moment a charged fireball has a clear row or column through a chaser (40-260 px) he turns and casts, else he runs on.
		 * A chaser inside Danger sends him to the free cell farthest from all of them. The walk goes over the same 6 px grid as the others.
		 */
		void OrbitFight(const FOrbitOpts& Opt = FOrbitOpts()) const
		{
			G->SyncDinkFromActor();
			const FDinkSprite& Dk = D->GetDink();
			const int32 Screen = Dk.Screen;
			const double Now = S->GetNowMs();
			const double Dt = P->LastWalkMs < 0.0 ? 17.0 : FMath::Clamp(Now - P->LastWalkMs, 0.0, 100.0);
			P->LastWalkMs = Now;
			if (Now < P->HoldUntilMs)
			{
				return;
			}
			BuildGrid(Screen);
			struct FChaser { int32 Handle; double X, Y; };
			TArray<FChaser> Ks;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				const int32 Brain = O.GetProp(TEXT("brain"));
				if (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == Screen && (Brain == 9 || Brain == 10) && O.GetProp(TEXT("hitpoints")) > 0)
				{
					Ks.Add(FChaser{ Pair.Key, O.X, O.Y });
				}
			}
			if (Ks.Num() == 0)
			{
				return;
			}
			auto Cheb = [](double Ax, double Ay, double Bx, double By) { return FMath::Max(FMath::Abs(Ax - Bx), FMath::Abs(Ay - By)); };
			auto Nearest = [&Ks, &Cheb](double X, double Y)
			{
				double Best = 1e9;
				for (const FChaser& K : Ks) { Best = FMath::Min(Best, Cheb(K.X, K.Y, X, Y)); }
				return Best;
			};
			const double R = Opt.Radius;
			const double Ang = FMath::Atan2((Dk.Y - Opt.CentreY) / R, (Dk.X - Opt.CentreX) / Opt.RadiusX); // the ellipse's parameter
			/** The parameter's step for Px px along the track at the current parameter. */
			auto Step = [&Opt, R](double A, double Px) { return Px / FMath::Max(FMath::Sqrt(FMath::Square(Opt.RadiusX * FMath::Sin(A)) + FMath::Square(R * FMath::Cos(A))), 1.0); };
			auto OnTrack = [&Opt, R](double A) { return FVector2D(Opt.CentreX + Opt.RadiusX * FMath::Cos(A), Opt.CentreY + R * FMath::Sin(A)); };
			if (P->OrbitDir == 0)
			{
				// The way round that keeps him farthest from the chasers over the next 2 s (they close in on where he started at 85 px/s).
				double BestMin = -1.0;
				for (const int32 Way : { 1, -1 })
				{
					double Min = 1e9;
					for (double Tau = 0.0; Tau <= 2.0; Tau += 0.1)
					{
						const FVector2D Q = OnTrack(Ang + Way * Step(Ang, 180.0 * Tau));
						for (const FChaser& K : Ks)
						{
							const double Dx = Dk.X - K.X, Dy = Dk.Y - K.Y;
							const double L = FMath::Max(FMath::Sqrt(Dx * Dx + Dy * Dy), 1.0);
							const double Moved = FMath::Min(85.0 * Tau, L);
							Min = FMath::Min(Min, FVector2D::Distance(Q, FVector2D(K.X + Dx / L * Moved, K.Y + Dy / L * Moved)));
						}
					}
					if (Min > BestMin) { BestMin = Min; P->OrbitDir = Way; }
				}
			}
			const double Near = Nearest(Dk.X, Dk.Y);
			const bool bCharged = Fact(TEXT("magic_cost")) > 0 && Fact(TEXT("magic_level")) >= Fact(TEXT("magic_cost"));
			if (bCharged && Near >= Opt.FireClear)
			{
				int32 Pick = 0, Dir = 0;
				double Gap = 1e9;
				for (const FChaser& K : Ks)
				{
					const double Dx = K.X - Dk.X, Dy = K.Y - Dk.Y;
					int32 D1 = 0;
					if (FMath::Abs(Dy) <= Opt.LineTol && FMath::Abs(Dx) >= 40.0 && FMath::Abs(Dx) <= 260.0) { D1 = Dx > 0 ? 6 : 4; }
					else if (FMath::Abs(Dx) <= Opt.LineTol && FMath::Abs(Dy) >= 40.0 && FMath::Abs(Dy) <= 260.0) { D1 = Dy > 0 ? 2 : 8; }
					if (D1 != 0 && FMath::Max(FMath::Abs(Dx), FMath::Abs(Dy)) < Gap
						&& LineClear(Screen, FMath::RoundToInt32(Dk.X), FMath::RoundToInt32(Dk.Y), D1, K.Handle, MissileObstacles(Screen, K.Handle)))
					{
						Pick = K.Handle;
						Dir = D1;
						Gap = FMath::Max(FMath::Abs(Dx), FMath::Abs(Dy));
					}
				}
				if (Pick != 0)
				{
					Face(Screen, Dk.X, Dk.Y, Dir);
					if (G->PlayerCastMagic())
					{
						++P->Casts;
						P->HoldUntilMs = Now + Opt.CastHoldSec * 1000.0;
						S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: orbit fire Dink %.0f,%.0f dir %d at %d (%.0f px)"), Dk.X, Dk.Y, Dir, Pick, Gap));
						return;
					}
				}
			}
			// Where to: the point on the track ahead of him, as near as a free cell gets; in blow range, the free cell farthest from every chaser.
			const int32 DinkCell = CellAt(Dk.X, Dk.Y);
			TArray<double> DistDink;
			TArray<int32> Parent;
			WalkDistances(DinkCell, 0.0, DistDink, &Parent);
			const FVector2D Aim = OnTrack(Ang + P->OrbitDir * Step(Ang, Opt.LookPx));
			int32 Goal = INDEX_NONE;
			const TCHAR* Mode = TEXT("run");
			double Best = 1e9;
			if (Near < Opt.Danger)
			{
				Mode = TEXT("flee");
				Best = -1e9;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistDink[I] < 0.0 || DistDink[I] > 160.0) { continue; }
					const FIntPoint C = CellCentre(I);
					// Not the corner (the farthest cell from three chasers always is one, and they follow him in): room on every side counts.
					const double Edge = FMath::Min(FMath::Min(C.X - 20.0, 619.0 - C.X), FMath::Min<double>(C.Y, 399.0 - C.Y));
					const double Score = FMath::Min(Nearest(C.X, C.Y), 200.0) + 0.8 * FMath::Min(Edge, 70.0) - 0.15 * DistDink[I];
					if (Score > Best) { Best = Score; Goal = I; }
				}
			}
			else
			{
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistDink[I] < 0.0) { continue; }
					const FIntPoint C = CellCentre(I);
					const double Gap = FVector2D::Distance(FVector2D(C), Aim) + (Nearest(C.X, C.Y) < Opt.Danger + 10.0 ? 400.0 : 0.0);
					if (Gap < Best) { Best = Gap; Goal = I; }
				}
			}
			if (Goal == INDEX_NONE)
			{
				return;
			}
			TArray<int32> Path;
			for (int32 I = Goal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
			{
				Path.Insert(I, 0);
				if (Path.Num() > Cols * Rows) { break; }
			}
			double Budget = WalkPxPerMs * Dt;
			double X = Dk.X, Y = Dk.Y;
			for (const int32 I : Path)
			{
				const FIntPoint C = CellCentre(I);
				const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
				if (Seg <= Budget) { X = C.X; Y = C.Y; Budget -= Seg; }
				else { const double A = Budget / FMath::Max(Seg, 1e-6); X += (C.X - X) * A; Y += (C.Y - Y) * A; break; }
			}
			if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
			{
				GB->GotoScreen(Screen, X - 20.0, Y);
				G->SyncDinkFromActor();
				if (FMath::Abs(D->GetDink().X - X) > 3.0 || FMath::Abs(D->GetDink().Y - Y) > 3.0)
				{
					P->Free[CellAt(X, Y)] = 0; // the capsule did not fit: not walkable
				}
			}
			if (Now - P->LastLogMs >= 100.0)
			{
				P->LastLogMs = Now;
				const FIntPoint GC = CellCentre(Goal);
				S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: orbit %s Dink %.0f,%.0f life %d charge %d; %d chasers, nearest %.0f; aim %.0f,%.0f goal %d,%d"), Mode, D->GetDink().X, D->GetDink().Y,
					Fact(TEXT("life")), Fact(TEXT("magic_level")), Ks.Num(), Near, Aim.X, Aim.Y, GC.X, GC.Y));
			}
		}
		/** No hardness within 24 px: not in a wall and clear of warp hardboxes, whose triggers reach past them. */
		bool Clear(int32 Screen, int32 X, int32 Y) const
		{
			for (int32 Dy = -24; Dy <= 24; Dy += 4)
			{
				for (int32 Dx = -24; Dx <= 24; Dx += 4)
				{
					if (G->GetHard(Screen, X + Dx, Y + Dy) != 0)
					{
						return false;
					}
				}
			}
			return true;
		}
		bool ArmFists() const
		{
			// A sword (chapter 11 buys and arms the longsword) is the melee weapon from then on: the fists are only armed over anything else (a bomb, the bow).
			const FName Armed = D->GetInventory()->GetArmedItem();
			if (Armed == TEXT("item-sw1") || Armed == TEXT("item-sw2") || Armed == TEXT("item-sw3"))
			{
				return true;
			}
			if (Armed != TEXT("item-fst"))
			{
				const int32 FistSlot = Slot(TEXT("item-fst"));
				return FistSlot != 0 && G->ArmItemSlot(FistSlot);
			}
			return true;
		}
		int32 SpriteWithScript(const TCHAR* Script) const
		{
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				if (Pair.Value.bActive && Pair.Value.Script == FName(Script))
				{
					return Pair.Key;
				}
			}
			return 0;
		}
		bool Said(const TCHAR* Text) const
		{
			return S->Events.ContainsByPredicate([Text](const FDinkNarrativeEvent& E) { return E.Kind == TEXT("say") && E.Text == Text; });
		}
		/**
		 * The harm casts of the dragons (en-drag.c, s7-drag.c `attack`) hurt for their strength - defense wherever Dink stands: no range, no dodge. He drinks an
		 * elixir (item-eli, life +20, Terris 25 gold) as soon as one more cast would kill him (life <= Damage), and takes up the sword again afterwards.
		 * Returns true when this frame was spent on the elixir.
		 */
		/** An elixir at this life or less (item-eli: +20), then the item armed before it (the fists by default) once it is drunk. */
		bool DrinkAndRearm(int32 DrinkAt, const TCHAR* Keep = TEXT("item-fst")) const
		{
			const double NowMs = S->GetNowMs();
			if (Fact(TEXT("life")) > 0 && Fact(TEXT("life")) <= DrinkAt && NowMs - P->LastDrinkMs > 500.0)
			{
				if (const int32 Eli = Slot(TEXT("item-eli")))
				{
					G->ArmItemSlot(Eli);
					if (G->PlayerAttack()) { P->LastDrinkMs = NowMs; }
					return true;
				}
			}
			if (D->GetInventory()->GetArmedItem() != Keep && NowMs - P->LastDrinkMs > 200.0 && NowMs - P->LastDrinkMs < 5000.0)
			{
				if (const int32 Item = Slot(Keep)) { G->ArmItemSlot(Item); }
			}
			return false;
		}
		bool DrinkAndKeepSword(int32 CastStrength) const
		{
			const double NowMs = S->GetNowMs();
			const int32 Damage = FMath::Max(1, CastStrength - Fact(TEXT("defense")));
			if (Fact(TEXT("life")) > 0 && Fact(TEXT("life")) <= Damage && NowMs - P->LastDrinkMs > 500.0)
			{
				if (const int32 Eli = Slot(TEXT("item-eli")))
				{
					G->ArmItemSlot(Eli);
					if (G->PlayerAttack()) { P->LastDrinkMs = NowMs; }
					return true;
				}
			}
			if (D->GetInventory()->GetArmedItem() != TEXT("item-sw1") && NowMs - P->LastDrinkMs > 200.0)
			{
				if (const int32 Sword = Slot(TEXT("item-sw1"))) { G->ArmItemSlot(Sword); }
			}
			return false;
		}
		/**
		 * The elixir with the bow armed: a drawn bow is let go first (Dink's brain reads no other key while it is drawn, dink.cpp:14761-14766), then
		 * the elixir is armed and used (item-eli.c: life +20, kill_cur_item) and the bow taken up again. Returns true when this frame went to the elixir.
		 */
		bool DrinkAndKeepBow(int32 DrinkAt) const
		{
			const double NowMs = S->GetNowMs();
			if (Fact(TEXT("life")) > 0 && Fact(TEXT("life")) <= DrinkAt && NowMs - P->LastDrinkMs > 500.0)
			{
				if (const int32 Eli = Slot(TEXT("item-eli")))
				{
					if (G->IsBowActive())
					{
						G->PlayerAttackRelease();
						P->DrawStartMs = -1.0;
						++P->Aborts;
						return true;
					}
					G->PlayerAttackRelease();
					G->ArmItemSlot(Eli);
					if (G->PlayerAttack())
					{
						P->LastDrinkMs = NowMs;
						S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: elixir at life %d (%d left)"), Fact(TEXT("life")), CountItem(TEXT("item-eli")) - 1));
					}
					return true;
				}
			}
			if (D->GetInventory()->GetArmedItem() != TEXT("item-b1") && !G->IsBowActive() && NowMs - P->LastDrinkMs > 200.0)
			{
				if (const int32 Bow = Slot(TEXT("item-b1")))
				{
					G->ArmItemSlot(Bow);
				}
			}
			return false;
		}

		/**
		 * The bow against one target that wanders in straight lines and casts from where it stands (Seth). Every frame:
		 *  - his walk is predicted frame by frame (mx/my per think, sp_timing, turned back by hardness: dragon_brain, check_if_move_is_legal);
		 *  - a bomb's wind-up (he freezes on his pose, s7-boss.c:45-66) takes the spot where Dink stands 500 ms into it: Dink lets a draw go, stands
		 *    still until then, and walks off that spot (and every explosion's reach) before it bursts 800 ms later;
		 *  - drawn: a full draw (500) is let go the frame an arrow from here, in one of the four directions, would meet his predicted box (the arrow:
		 *    item-b1.c, 30 px ahead for 4 and 6, 6 px a frame, range 10, flying over low hardness); a draw is given up when his walk would touch Dink
		 *    within AbortSec, or held longer than HoldMaxSec;
		 *  - not drawn: walk (180 px/s) to the cell that stays clear of his walk until the draw is full and a little after, preferring cells whose row
		 *    or column he crosses then; there, press the attack key and hold it (the draw: ~1.3 s).
		 */
		static int32 DinkCellNow(const FDinkSprite& Dk) { return CellAt(Dk.X, Dk.Y); }
		void BowDuel(int32 Handle, const FBowOpts& Opt = FBowOpts()) const
		{
			const FDinkSprite* T = D->FindSprite(Handle);
			const double Now = S->GetNowMs();
			if (!T || !T->bActive || T->GetProp(TEXT("hitpoints")) <= 0)
			{
				G->PlayerAttackRelease();
				P->DrawStartMs = -1.0;
				return;
			}
			if (!G->IsBowActive() && G->IsAttackHeld() && P->DrawStartMs < 0.0)
			{
				G->PlayerAttackRelease(); // a press that drew nothing (the bow was not armed that frame)
			}
			G->SyncDinkFromActor();
			const FDinkSprite& Dk = D->GetDink();
			const int32 Screen = T->Screen;
			const double Dt = P->LastWalkMs < 0.0 ? 17.0 : FMath::Clamp(Now - P->LastWalkMs, 0.0, 100.0);
			P->LastWalkMs = Now;
			BuildGrid(Screen);
			// His box: the walking pictures (581-589) have dink.ini's hardboxes. The pose 580 of the wind-up has none here (only s7-mil.c's init() line
			// defines it, and the remaster records init lines without loading them), so an arrow passes him then; its clearance uses the walking box.
			int32 BoxL = -15, BoxT = -7, BoxR = 17, BoxB = 17;
			bool bHittable = false;
			{
				int32 L = 0, Tp = 0, R = 0, B = 0;
				if (G->GetHardbox(*T, L, Tp, R, B))
				{
					const int32 X0 = FMath::RoundToInt32(T->X), Y0 = FMath::RoundToInt32(T->Y);
					BoxL = L - X0;
					BoxT = Tp - Y0;
					BoxR = R - X0;
					BoxB = B - Y0;
					bHittable = true;
				}
			}
			const double TouchPx = 2.0 + CapsulePx(Screen, Dk.X, Dk.Y);
			// His walk, predicted: mx/my per think, a think every ceil(timing / 16.7 ms) frames, straight on, turned back by any hardness (he does not fly:
			// the low walls of the room hold him) or the screen's edge.
			constexpr int32 H = 240;
			TArray<FVector2D> Path;
			Path.SetNum(H + 1);
			const bool bStill = T->bFrozen || T->bMoving;
			{
				const int32 Timing = T->GetProp(TEXT("timing"));
				const double PerThink = Timing <= 0 ? 1.0 : FMath::Max(1.0, FMath::CeilToDouble(Timing / UDinkGameplay::EngineFrameMs - 1e-6));
				double Vx = bStill ? 0.0 : T->GetProp(TEXT("mx")) / PerThink;
				double Vy = bStill ? 0.0 : T->GetProp(TEXT("my")) / PerThink;
				FVector2D Q(T->X, T->Y);
				Path[0] = Q;
				for (int32 Fr = 1; Fr <= H; ++Fr)
				{
					const FVector2D N = Q + FVector2D(Vx, Vy);
					if (N.X < 20.0 || N.X > 619.0 || N.Y < 0.0 || N.Y > 399.0 || G->GetHard(Screen, FMath::RoundToInt32(N.X), FMath::RoundToInt32(N.Y)) != 0)
					{
						Vx = -Vx;
						Vy = -Vy;
					}
					else
					{
						Q = N;
					}
					Path[Fr] = Q;
				}
			}
			auto Clearance = [&](double X, double Y, int32 Fr)
			{
				const FVector2D& Q = Path[FMath::Clamp(Fr, 0, H)];
				const double Dx = FMath::Max3(Q.X + BoxL - X, 0.0, X - (Q.X + BoxR));
				const double Dy = FMath::Max3(Q.Y + BoxT - Y, 0.0, Y - (Q.Y + BoxB));
				return FMath::Max(Dx, Dy);
			};
			auto MinClearance = [&](double X, double Y, int32 Fr0, int32 Fr1, int32 Step)
			{
				double M = 1e9;
				for (int32 Fr = Fr0; Fr <= Fr1; Fr += Step)
				{
					M = FMath::Min(M, Clearance(X, Y, Fr));
				}
				return FMath::Min(M, Clearance(X, Y, Fr1));
			};
			// Explosions (dam-bom2's brain-17 sprite running dam-bomn: it hits Dink while his box + its range 30 holds it: 14 + 30 across, 9 + 30 up and down).
			TArray<FVector2D> Blasts;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				if (Pair.Value.bActive && Pair.Value.Screen == Screen && Pair.Value.Script == FName(TEXT("dam-bomn")))
				{
					Blasts.Add(FVector2D(Pair.Value.X, Pair.Value.Y));
				}
			}
			// s7-boss.c:45-51: `freeze` and the pose 580 (only the bomb's wind-up freezes him; his animator may still show a walking seq).
			const bool bWindUp = T->bFrozen && T->GetProp(TEXT("pseq")) == 580;
			// A new wind-up also when the last bomb's state is still up (two bombs 2 s apart: random(4000, 2000)). The wind-up is seen at the earliest
			// when its pframe turns 2 (s7-boss.c:52-56), which is the moment the spot is taken: the start was 500 ms before (standing for the spot
			// then only wastes the 800 ms the blast leaves to walk off it).
			if (bWindUp && (P->BombStartMs < 0.0 || Now > P->BombStartMs + 1500.0))
			{
				P->BombStartMs = T->GetProp(TEXT("pframe")) == 2 ? Now - 500.0 : Now;
				S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: Seth winds up a bomb; Dink at %.0f,%.0f"), Dk.X, Dk.Y));
			}
			if (!bWindUp && Blasts.Num() == 0 && P->BombStartMs >= 0.0 && Now > P->BombStartMs + 1500.0)
			{
				P->BombStartMs = -1.0;
			}
			const bool bBomb = P->BombStartMs >= 0.0;
			// s7-boss.c:52-54: the spot is where Dink stands 500 ms into the wind-up (&save_x, &save_y); the explosion follows 800 ms later (:55-69).
			if (bBomb && Now >= P->BombStartMs + 520.0 && Now <= P->BombStartMs + 1500.0)
			{
				Blasts.Add(FVector2D(Fact(TEXT("save_x")), Fact(TEXT("save_y"))));
			}
			auto BlastClearance = [&](double X, double Y)
			{
				double M = 1e9;
				for (const FVector2D& B : Blasts)
				{
					M = FMath::Min(M, FMath::Max(FMath::Abs(X - B.X) - 44.0, FMath::Abs(Y - B.Y) - 39.0));
				}
				return M;
			};
			const TArray<FIntRect> Obstacles = MissileObstacles(Screen, Handle);
			// The direction (6, 4, 2, 8) in which an arrow let go now meets his predicted box; 0 = none.
			auto ShotDir = [&]() -> int32
			{
				if (!bHittable)
				{
					return 0;
				}
				for (const int32 Dir : { 6, 4, 2, 8 })
				{
					const FVector2D Step = Dir == 6 ? FVector2D(6, 0) : Dir == 4 ? FVector2D(-6, 0) : Dir == 2 ? FVector2D(0, 6) : FVector2D(0, -6);
					FVector2D A(Dk.X + (Dir == 6 ? 30.0 : Dir == 4 ? -30.0 : 0.0), Dk.Y);
					for (int32 Fr = 1; Fr <= 100; ++Fr)
					{
						A += Step;
						if (A.X < 0.0 || A.X > 640.0 || A.Y < 0.0 || A.Y > 400.0)
						{
							break;
						}
						const int32 Hard = G->GetHard(Screen, FMath::RoundToInt32(A.X), FMath::RoundToInt32(A.Y));
						if (Hard != 0 && Hard != 2)
						{
							break;
						}
						bool bBlocked = false;
						for (const FIntRect& R : Obstacles)
						{
							bBlocked |= A.X >= R.Min.X && A.X <= R.Max.X && A.Y >= R.Min.Y && A.Y <= R.Max.Y;
						}
						if (bBlocked)
						{
							break;
						}
						const FVector2D& Q = Path[FMath::Min(Fr + 1, H)];
						// The arrow's range is 10 (item-b1.c:98); 3 px of it are kept as a margin for his next think.
						if (A.X >= Q.X + BoxL - 7 && A.X <= Q.X + BoxR + 7 && A.Y >= Q.Y + BoxT - 7 && A.Y <= Q.Y + BoxB + 7)
						{
							// A shot across his walk is only taken when it is short: over a long flight he turns (1 in 12 at the end of a walk cycle,
							// dragon_brain) and the arrow misses (chapter 20's first full fights: about half the long crossing shots missed).
							const FVector2D V = Path[FMath::Min(Fr + 1, H)] - Path[FMath::Min(Fr, H)];
							const double Across = FMath::Abs(Step.X != 0.0 ? V.Y : V.X);
							if (Across < 0.3 || Fr <= 30)
							{
								return Dir;
							}
							break;
						}
					}
				}
				return 0;
			};
			auto Log = [&](const TCHAR* What)
			{
				if (Now - P->LastLogMs >= Opt.LogMs)
				{
					P->LastLogMs = Now;
					S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: bow %s; Dink %.0f,%.0f life %d power %d arrows %d aborts %d; Seth %.0f,%.0f hp %d mx %d my %d timing %d%s"), What,
						Dk.X, Dk.Y, Fact(TEXT("life")), G->GetBowPower(), P->Arrows, P->Aborts, T->X, T->Y, T->GetProp(TEXT("hitpoints")), T->GetProp(TEXT("mx")), T->GetProp(TEXT("my")),
						T->GetProp(TEXT("timing")), bBomb ? TEXT(" (bomb)") : TEXT("")));
				}
			};
			if (G->IsBowActive())
			{
				const int32 Power = G->GetBowPower();
				const int32 Dir = Power >= UDinkGameplay::BowMaxPower ? ShotDir() : 0;
				const bool bDanger = MinClearance(Dk.X, Dk.Y, 1, FMath::RoundToInt32(Opt.AbortSec * 60.0), 1) < TouchPx + 4.0;
				const bool bTooLong = P->DrawStartMs >= 0.0 && Now - P->DrawStartMs > (Opt.HoldMaxSec + 1.4) * 1000.0;
				if (Dir != 0)
				{
					Face(Screen, Dk.X, Dk.Y, Dir);
					G->PlayerAttackRelease();
					++P->Arrows;
					P->DrawStartMs = -1.0;
					S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: arrow %d facing %d from %.0f,%.0f at Seth %.0f,%.0f hp %d"), P->Arrows, Dir, Dk.X, Dk.Y, T->X, T->Y, T->GetProp(TEXT("hitpoints"))));
				}
				else if (bBomb || bDanger || bTooLong)
				{
					G->PlayerAttackRelease();
					++P->Aborts;
					P->DrawStartMs = -1.0;
					Log(bBomb ? TEXT("let go for the bomb") : bDanger ? TEXT("let go, he comes") : TEXT("let go, no line"));
				}
				else
				{
					Log(TEXT("drawn"));
				}
				return;
			}
			// A bomb on its way and its spot not taken yet: stand (the spot is where he stands at 500 ms; he walks off it after). Never inside an explosion.
			if (bBomb && Now < P->BombStartMs + 520.0 && BlastClearance(Dk.X, Dk.Y) > 0.0)
			{
				Log(TEXT("stands for the bomb's spot"));
				return;
			}
			// Draw where he stands if his walk leaves this spot clear until the draw is full and a little after: a full draw is held, and let go the
			// frame he crosses one of the four lines (a fast Seth crosses the room every second or two).
			if (!bBomb && Blasts.Num() == 0 && MinClearance(Dk.X, Dk.Y, 0, 110, 2) >= TouchPx + Opt.SafeMargin && D->GetInventory()->GetArmedItem() == TEXT("item-b1"))
			{
				const FVector2D& Q = Path[90];
				const double Dx = Q.X - Dk.X, Dy = Q.Y - Dk.Y;
				Face(Screen, Dk.X, Dk.Y, FMath::Abs(Dx) >= FMath::Abs(Dy) ? (Dx > 0 ? 6 : 4) : (Dy > 0 ? 2 : 8));
				if (G->PlayerAttackPress())
				{
					P->DrawStartMs = Now;
					P->BowGoal = DinkCellNow(Dk);
					Log(TEXT("draws where he stands"));
				}
				else
				{
					G->PlayerAttackRelease();
				}
				return;
			}
			// Where to draw next.
			TArray<double> DistDink;
			TArray<int32> Parent;
			const int32 DinkCell = CellAt(Dk.X, Dk.Y);
			{
				const TArray<uint8> Walkable = P->Free;
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (P->Free[I] && I != DinkCell)
					{
						const FIntPoint C = CellCentre(I);
						// (Only his touch box is a wall for the walk: an explosion is walked out of, through its own reach if need be.)
						if (Clearance(C.X, C.Y, 0) < TouchPx + 6.0)
						{
							P->Free[I] = 0;
						}
					}
				}
				WalkDistances(DinkCell, 0.0, DistDink, &Parent);
				P->Free = Walkable;
			}
			const double Need = TouchPx + Opt.SafeMargin;
			int32 Goal = INDEX_NONE;
			double Best = -1e18;
			for (int32 I = 0; I < Cols * Rows; ++I)
			{
				if (DistDink[I] < 0.0 || (I != DinkCell && I != P->BowGoal && ((I % Cols) % 2 != 0 || (I / Cols) % 2 != 0)))
				{
					continue;
				}
				const FIntPoint C = CellCentre(I);
				const int32 Arrive = FMath::CeilToInt32(DistDink[I] / (WalkPxPerMs * UDinkGameplay::EngineFrameMs));
				const int32 Ready = Arrive + 80; // hitme within 7 frames, then 72 pulls
				if (Ready + 30 > H)
				{
					continue;
				}
				const double Safe = MinClearance(C.X, C.Y, Arrive, Ready + 30, 3);
				if (Safe < Need || BlastClearance(C.X, C.Y) < Opt.BombClear - 44.0)
				{
					continue;
				}
				// He crosses this cell's row or column while the draw is full: a line (the release itself is decided frame by frame).
				int32 When = -1;
				bool bAlong = false;
				for (int32 Fr = Ready; Fr <= FMath::Min(H, Ready + 100) && When < 0; Fr += 3)
				{
					const FVector2D& Q = Path[Fr];
					const FVector2D V = Path[Fr] - Path[FMath::Max(Fr - 1, 0)];
					const bool bRow = C.Y >= Q.Y + BoxT - 3 && C.Y <= Q.Y + BoxB + 3 && FMath::Abs(Q.X - C.X) >= Opt.MinDist && FMath::Abs(Q.X - C.X) <= Opt.MaxDist;
					const bool bCol = C.X >= Q.X + BoxL - 3 && C.X <= Q.X + BoxR + 3 && FMath::Abs(Q.Y - C.Y) >= Opt.MinDist && FMath::Abs(Q.Y - C.Y) <= Opt.MaxDist;
					if (bRow || bCol)
					{
						When = Fr - Ready;
						// Along his walk (in his row while he walks east or west, in his column while he walks north or south, or he stands): an arrow
						// along his own line meets him whatever his pace; one across it must be timed, and the prediction misses more.
						bAlong = V.IsNearlyZero(0.01) || (bRow && FMath::Abs(V.X) > FMath::Abs(V.Y)) || (bCol && FMath::Abs(V.Y) > FMath::Abs(V.X));
					}
				}
				// Near and safe first (walking is time not drawing), a line second, the goal of the last frames kept unless another is much better.
				const double Score = (When >= 0 ? 150.0 + (bAlong ? 150.0 : 0.0) : 0.0) + 2.0 * FMath::Min(Safe, 120.0) - 1.5 * DistDink[I] + (I == P->BowGoal ? 120.0 : 0.0);
				if (Score > Best)
				{
					Best = Score;
					Goal = I;
				}
			}
			if (Goal == INDEX_NONE)
			{
				// Nothing is safe by the clock: the reachable cell farthest from his walk.
				for (int32 I = 0; I < Cols * Rows; ++I)
				{
					if (DistDink[I] >= 0.0)
					{
						const FIntPoint C = CellCentre(I);
						const double Score = FMath::Min(MinClearance(C.X, C.Y, 0, 60, 3), BlastClearance(C.X, C.Y) + 44.0) - 0.2 * DistDink[I];
						if (Score > Best)
						{
							Best = Score;
							Goal = I;
						}
					}
				}
			}
			P->BowGoal = Goal;
			if (Goal == INDEX_NONE)
			{
				Log(TEXT("cornered"));
				return;
			}
			TArray<int32> Way;
			for (int32 I = Goal; I != INDEX_NONE && I != DinkCell; I = Parent[I])
			{
				Way.Insert(I, 0);
				if (Way.Num() > Cols * Rows)
				{
					break;
				}
			}
			const FIntPoint GoalC = CellCentre(Goal);
			if (Way.Num() == 0 && (FMath::Abs(Dk.X - GoalC.X) > 1.0 || FMath::Abs(Dk.Y - GoalC.Y) > 1.0))
			{
				Way.Add(Goal);
			}
			double Budget = WalkPxPerMs * Dt;
			double X = Dk.X, Y = Dk.Y;
			for (const int32 I : Way)
			{
				const FIntPoint C = CellCentre(I);
				const double Seg = FVector2D::Distance(FVector2D(X, Y), FVector2D(C));
				if (Seg <= Budget)
				{
					X = C.X;
					Y = C.Y;
					Budget -= Seg;
				}
				else
				{
					const double A = Budget / FMath::Max(Seg, 1e-6);
					X += (C.X - X) * A;
					Y += (C.Y - Y) * A;
					break;
				}
			}
			if (FMath::Abs(X - Dk.X) > 0.01 || FMath::Abs(Y - Dk.Y) > 0.01)
			{
				GB->GotoScreen(Screen, X - 20.0, Y);
				G->SyncDinkFromActor();
				if (FMath::Abs(D->GetDink().X - X) > 3.0 || FMath::Abs(D->GetDink().Y - Y) > 3.0)
				{
					P->Free[CellAt(X, Y)] = 0; // the capsule did not fit there
				}
				Log(TEXT("walks"));
				return;
			}
			// On the spot: draw, if his walk and the bombs leave it clear until the draw is full.
			const FDinkSprite& Dk2 = D->GetDink();
			if (!bBomb && MinClearance(Dk2.X, Dk2.Y, 0, 90, 2) >= TouchPx + Opt.SafeMargin * 0.5 && BlastClearance(Dk2.X, Dk2.Y) >= 10.0
				&& D->GetInventory()->GetArmedItem() == TEXT("item-b1"))
			{
				// Face where he will cross (the release faces the line anyway).
				const FVector2D& Q = Path[90];
				const double Dx = Q.X - Dk2.X, Dy = Q.Y - Dk2.Y;
				Face(Screen, Dk2.X, Dk2.Y, FMath::Abs(Dx) >= FMath::Abs(Dy) ? (Dx > 0 ? 6 : 4) : (Dy > 0 ? 2 : 8));
				if (G->PlayerAttackPress())
				{
					P->DrawStartMs = Now;
					Log(TEXT("draws"));
				}
				else
				{
					G->PlayerAttackRelease();
				}
				return;
			}
			Log(TEXT("waits"));
		}

		int32 CountItem(FName Item) const
		{
			int32 N = 0;
			for (int32 i = 0; i < FDinkInventoryState::NumItemSlots; ++i)
			{
				N += D->GetInventory()->GetItemAt(i) == Item ? 1 : 0;
			}
			return N;
		}
		/**
		 * A squad fight whose last monster nobody can reach: SquadFight struck from 66 px at a slayer that walked back and forth in SCR_157's
		 * south-east corner (screen edge, diagonal wander) for 200 s. With one monster left and its hit points unchanged for 8 s, Dink
		 * stands level with it and strikes (KiteAndPunch, 46 px: the sword's reach). Returns true when it acted this frame.
		 */
		/** Game ms since the monsters' summed hit points on Screen last changed (StallBreak's clock; 0 when none is left). */
		double StalledMs(int32 Screen) const
		{
			int32 Sum = 0, N = 0;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				const int32 Brain = O.GetProp(TEXT("brain"));
				if (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == Screen && (Brain == 9 || Brain == 10) && O.GetProp(TEXT("hitpoints")) > 0) { Sum += O.GetProp(TEXT("hitpoints")); ++N; }
			}
			const double Now = S->GetNowMs();
			if (N == 0 || Sum != P->StallHp) { P->StallHp = N == 0 ? -1 : Sum; P->StallSinceMs = Now; return 0.0; }
			return Now - P->StallSinceMs;
		}
		bool StallBreak(int32 Screen) const
		{
			int32 Sum = 0, Last = 0, N = 0;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
			{
				const FDinkSprite& O = Pair.Value;
				const int32 Brain = O.GetProp(TEXT("brain"));
				if (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == Screen && (Brain == 9 || Brain == 10) && O.GetProp(TEXT("hitpoints")) > 0)
				{
					Sum += O.GetProp(TEXT("hitpoints"));
					Last = Pair.Key;
					++N;
				}
			}
			const double Now = S->GetNowMs();
			if (N == 0 || Sum != P->StallHp)
			{
				P->StallHp = N == 0 ? -1 : Sum;
				P->StallSinceMs = Now;
				return false;
			}
			if (N == 1 && Now - P->StallSinceMs > 8000.0)
			{
				KiteAndPunch(Last, 46);
				return true;
			}
			return false;
		}
		int32 MagicSlot(FName Spell) const
		{
			for (int32 i = 0; i < FDinkInventoryState::NumMagicSlots; ++i)
			{
				if (D->GetInventory()->GetMagicAt(i) == Spell)
				{
					return i + 1;
				}
			}
			return 0;
		}
		int32 Slot(FName Item) const
		{
			for (int32 i = 0; i < FDinkInventoryState::NumItemSlots; ++i)
			{
				if (D->GetInventory()->GetItemAt(i) == Item)
				{
					return i + 1;
				}
			}
			return 0;
		}
		/**
		 * Everything a save must bring back, as sorted text lines: screen, pawn position, every fact, the stats component,
		 * both inventories and what is armed, every world override, the world clock, the live script instances. A chapter
		 * writes it when it ends and the next chapter compares it with the same dump taken right after loading the slot.
		 */
		FString StateDump() const
		{
			TArray<FString> L;
			const ADinkScreenVolume* V = GB->GetCurrentScreen();
			L.Add(FString::Printf(TEXT("screen player_map %d greybox %d"), Fact(TEXT("player_map")), V ? V->ScreenNumber : 0));
			const FVector At = Pawn->GetActorLocation();
			L.Add(FString::Printf(TEXT("pawn %.1f %.1f %.1f yaw %.1f"), At.X, At.Y, At.Z, Pawn->GetActorRotation().Yaw));
			TArray<FName> Names;
			F->GetAllFacts().GetKeys(Names);
			Names.Sort([](const FName& A, const FName& B) { return A.LexicalLess(B); });
			for (const FName& N : Names)
			{
				L.Add(FString::Printf(TEXT("fact %s=%d"), *N.ToString(), F->GetFact(N)));
			}
			if (const UDinkStatsComponent* St = Pawn->FindComponentByClass<UDinkStatsComponent>())
			{
				const FDinkStats& K = St->Stats;
				L.Add(FString::Printf(TEXT("stats str %d def %d magic %d life %d/%d level %d exp %d gold %d charge %d/%d"), K.Strength, K.Defense, K.Magic, K.Life, K.LifeMax, K.Level, K.Exp, K.Gold, K.MagicLevel, K.MagicCost));
			}
			const UDinkInventoryComponent* Inv = D->GetInventory();
			for (int32 i = 0; i < FDinkInventoryState::NumItemSlots; ++i)
			{
				L.Add(FString::Printf(TEXT("item %d %s"), i + 1, *Inv->GetItemAt(i).ToString()));
			}
			for (int32 i = 0; i < FDinkInventoryState::NumMagicSlots; ++i)
			{
				L.Add(FString::Printf(TEXT("magic %d %s"), i + 1, *Inv->GetMagicAt(i).ToString()));
			}
			L.Add(FString::Printf(TEXT("armed %s slot %d, spell %s slot %d"), *Inv->GetArmedItem().ToString(), Inv->GetArmedItemSlot(), *Inv->GetArmedMagic().ToString(), Inv->GetArmedMagicSlot()));
			if (const UDinkWorldStateSubsystem* W = World->GetGameInstance()->GetSubsystem<UDinkWorldStateSubsystem>())
			{
				L.Add(FString::Printf(TEXT("world clock %lld ms, %d overrides"), W->GetGameTimeMs(), W->NumOverrides()));
				for (const FDinkWorldOverride& O : W->ExportOverrides())
				{
					L.Add(FString::Printf(TEXT("override %s type %d at %lld variant %s"), *O.Origin.ToString(), static_cast<int32>(O.Type), O.SetAtMs, *O.Variant.ToString()));
				}
				for (const FDinkScreenExitTime& E : W->ExportScreenExitTimes())
				{
					L.Add(FString::Printf(TEXT("exit screen %d at %lld"), E.Screen, E.ExitedAtMs));
				}
			}
			TArray<FString> Live;
			for (const TUniquePtr<FDinkScriptInstance>& I : S->GetInstances())
			{
				if (I->IsAlive())
				{
					Live.Add(FString::Printf(TEXT("instance %s attached %d screen %d state %d"), *I->Script.ToString(), I->AttachedTo, I->Screen, static_cast<int32>(I->State)));
				}
			}
			Live.Sort();
			L.Append(Live);
			return FString::Join(L, TEXT("\n"));
		}
		FString State() const
		{
			const ADinkScreenVolume* V = GB->GetCurrentScreen();
			FString Out = FString::Printf(TEXT("greybox screen %d, Dink sprite screen %d, pawn at %s; "), V ? V->ScreenNumber : 0, D->GetDink().Screen, *Pawn->GetActorLocation().ToCompactString());
			Out += FString::Printf(TEXT("wizard_see %d, wizard_again %d, s2-aunt %d, caveguy %d, strength %d, defense %d, magic %d, level %d, spell charge %d/%d, "), Fact(TEXT("wizard_see")), Fact(TEXT("wizard_again")),
				Fact(TEXT("s2-aunt")), Fact(TEXT("caveguy")), Fact(TEXT("strength")), Fact(TEXT("defense")), Fact(TEXT("magic")), Fact(TEXT("level")), Fact(TEXT("magic_level")), Fact(TEXT("magic_cost")));
			Out += FString::Printf(TEXT("story %d, pig_story %d, old_womans_duck %d, nuttree %d, letter %d, gold %d, life %d/%d, exp %d, player_map %d, vision %d, Dink %s at %.0f,%.0f, menu %s; scripts:"),
				Fact(TEXT("story")), Fact(TEXT("pig_story")), Fact(TEXT("old_womans_duck")), Fact(TEXT("nuttree")), Fact(TEXT("letter")), Fact(TEXT("gold")),
				Fact(TEXT("life")), Fact(TEXT("lifemax")), Fact(TEXT("exp")), Fact(TEXT("player_map")), Fact(TEXT("vision")),
				D->GetDink().bFrozen ? TEXT("frozen") : TEXT("free"), D->GetDink().X, D->GetDink().Y, S->GetActiveMenu() ? TEXT("open") : TEXT("none"));
			for (const TUniquePtr<FDinkScriptInstance>& I : S->GetInstances())
			{
				if (I->State != EDinkInstanceState::Idle)
				{
					Out += FString::Printf(TEXT(" %s.%s(state %d block %d"), *I->Script.ToString(), *I->Procedure.ToString(), static_cast<int32>(I->State), static_cast<int32>(I->Block));
					Out += I->State == EDinkInstanceState::Blocked && I->Block == EDinkBlock::Time ? FString::Printf(TEXT(" until %.0f)"), I->BlockUntilMs) : FString(TEXT(")"));
				}
			}
			Out += FString::Printf(TEXT("; game time %.0f ms, update_status %d, status ticks %lld"), S->GetNowMs(), Fact(TEXT("update_status")), G->StatusTicks);
			if (const int32 Jack = SpriteWithScript(TEXT("s2-jack")))
			{
				const FDinkSprite* J = D->FindSprite(Jack);
				Out += FString::Printf(TEXT("; Jack (%d) at %.0f,%.0f hp %d brain %d target %d touch %d"), Jack, J->X, J->Y, J->GetProp(TEXT("hitpoints")), J->GetProp(TEXT("brain")),
					J->GetProp(TEXT("target")), J->GetProp(TEXT("touch_damage")));
			}
			TArray<FString> Last;
			for (int32 i = S->Events.Num() - 1; i >= 0 && Last.Num() < 4; --i)
			{
				if (S->Events[i].Kind == TEXT("say"))
				{
					Last.Insert(TEXT("\"") + S->Events[i].Text + TEXT("\""), 0);
				}
			}
			Out += TEXT("; last lines: ") + FString::Join(Last, TEXT(" / "));
			TArray<FString> Game;
			for (int32 i = S->Events.Num() - 1; i >= 0 && Game.Num() < 40; --i)
			{
				if (S->Events[i].Kind == TEXT("game"))
				{
					Game.Insert(FString::Printf(TEXT("%.0f %s"), S->Events[i].TimeMs, *S->Events[i].Text), 0);
				}
			}
			Out += TEXT("\n  last gameplay events: ") + FString::Join(Game, TEXT(" | "));
			return Out;
		}
	};

	/** One step: Act runs once when it starts (and again every Retry seconds if set); Done ends it. */
	struct FStep
	{
		FString Name;
		TFunction<void(FCtx&)> Act;
		TFunction<bool(FCtx&)> Done;
		double Timeout = 30.0;
		double Retry = 0.0;
		/** A fight: the player keeps acting while other scripts wait (a spell's explosion, a hit line), only not while Dink is frozen or a menu is open. */
		bool bFight = false;
		/** Menu answers by option text, in order. */
		TArray<FString> Answers;
	};

	/** One chapter of the play-through: where it starts (a new game, or the slot the previous chapter wrote), where it saves. */
	struct FChapterSpec
	{
		int32 Number = 1;
		FString Title;
		FString LoadSlot;
		FString SaveSlot;
		/** Report file stem under Saved/Narrative. */
		FString Stem;
	};
	inline FChapterSpec MakeChapter(int32 Number, const TCHAR* Title)
	{
		FChapterSpec C;
		C.Number = Number;
		C.Title = Title;
		// Discovery mode (DINK_PROBE_SEEDS=1 in the environment): every chapter starts from its seed save seed_ch<N-1> (copies of a passing
		// run's probe_ch<N-1>.sav and its state/census files), so one run shows every chapter whose tactics fail, not only the first.
		// For finding bot weaknesses only: the seeds carry another build's random stream, so these md5s are not a baseline.
		static const bool bSeeds = !FPlatformMisc::GetEnvironmentVariable(TEXT("DINK_PROBE_SEEDS")).IsEmpty();
		C.LoadSlot = Number > 1 ? (bSeeds ? TEXT("seed_ch") : TEXT("probe_ch")) + FString::FromInt(Number - 1) : FString();
		C.SaveSlot = FString::Printf(TEXT("probe_ch%d"), Number);
		C.Stem = Number == 1 ? FString(TEXT("stonebrook_probe")) : FString::Printf(TEXT("probe_ch%d"), Number);
		return C;
	}


    // The original load restarts scripts synchronously; never compare their old
    // handles/states as persistent playerInfo. Unknown restart effects fail closed.
    bool CheckOriginalLoad(FAutomationTestBase& Test,UDinkSaveGame& Saved,UDinkSaveSubsystem& Saves,
        APawn& Pawn,UDinkStorySubsystem& Story,UDinkGreyboxSubsystem& Greybox,int32 EventStart,const DinkProbeLoadDiagnostic::FBoundary& BeforeLoad)
    {
        auto* G=Story.GetGameplay();auto* D=Story.GetDirector();
        const auto AfterLoad=DinkProbeLoadDiagnostic::Capture(Pawn,Story,Greybox);
        UDinkSaveGame* Actual=Saves.CaptureSnapshot(&Pawn,D->GetDink().Screen);
        if(!Test.TestNotNull(TEXT("actual post-load save capture"),Actual))return false;
        const auto Expected=DinkProbeLoadOracle::Narrative(Saved);
        if(!Test.TestTrue(TEXT("actual saved narrative JSON exists"),Expected.IsValid()))return false;
        if(!Test.TestTrue(TEXT("load projection boundary has no advancing frame/world tick"),
            BeforeLoad.Frame==AfterLoad.Frame&&BeforeLoad.WorldSeconds==AfterLoad.WorldSeconds))return false;
        if(!Test.TestTrue(TEXT("load preserves qualified root class/attachment/socket/absolute/registration"),
            BeforeLoad.PawnClass==AfterLoad.PawnClass&&BeforeLoad.RootClass==AfterLoad.RootClass&&
            BeforeLoad.Parent==AfterLoad.Parent&&BeforeLoad.Socket==AfterLoad.Socket&&BeforeLoad.Registered==AfterLoad.Registered&&
            BeforeLoad.AbsoluteLocation==AfterLoad.AbsoluteLocation&&BeforeLoad.AbsoluteRotation==AfterLoad.AbsoluteRotation&&
            BeforeLoad.AbsoluteScale==AfterLoad.AbsoluteScale))return false;
        TArray<uint8> SavedBytesBefore,SavedBytesAfter;
        if(!Test.TestTrue(TEXT("serialize untouched loaded save before reference"),UGameplayStatics::SaveGameToMemory(&Saved,SavedBytesBefore)))return false;
        FTransform Applied;FString ProjectionReason;
        if(!Test.TestTrue(TEXT("exact same-class/root stock transform reference qualified"),
            DinkProbeLoadDiagnostic::StockProjection(Pawn,BeforeLoad,Saved.PlayerTransform,Applied,ProjectionReason)))
        {Test.AddError(ProjectionReason);return false;}
        Test.AddInfo(TEXT("load transform reference qualified: exact preload seed, registered same-class root, no controller/BeginPlay, stock setter success"));
        auto* AppliedExpected=DuplicateObject<UDinkSaveGame>(&Saved,GetTransientPackage());
        AppliedExpected->PlayerTransform=Applied;
        const FString ProjectionPath=DinkProbeLoadDiagnostic::RecordQualifiedProjection(BeforeLoad,Saved.PlayerTransform,Applied,Actual->PlayerTransform);
        if(!Test.TestFalse(TEXT("qualified projection receipt saved"),ProjectionPath.IsEmpty()))return false;
        Test.AddInfo(TEXT("qualified load projection evidence: ")+ProjectionPath);
        const auto Differences=DinkProbeLoadOracle::PersistentDifferences(*AppliedExpected,*Actual);
        if(!Test.TestTrue(TEXT("serialize loaded save after detached reference"),UGameplayStatics::SaveGameToMemory(&Saved,SavedBytesAfter))||
           !Test.TestTrue(TEXT("saved bytes unchanged by reference projection"),SavedBytesBefore==SavedBytesAfter))return false;
        for(const auto& Difference:Differences)Test.AddError(Difference);
        if(!Differences.IsEmpty())
        {
            const FString Path=DinkProbeLoadDiagnostic::Write(Saved,*Actual,Pawn,Story,Greybox,BeforeLoad,AfterLoad,EventStart);
            if(Path.IsEmpty())Test.AddError(TEXT("cannot save exact load transform diagnostic"));else Test.AddInfo(TEXT("exact load transform evidence: ")+Path);
            return false;
        }
        const auto* Physical=Greybox.FindScreenAt(Pawn.GetActorLocation());
        if(!Test.TestTrue(TEXT("loaded physical/cache/director/player_map agree with saved screen"),
            Physical&&Greybox.GetCurrentScreen()==Physical&&Physical->ScreenNumber==Saved.CurrentScreen&&
            D->GetDink().Screen==Saved.CurrentScreen&&Story.GetFacts()->GetFact(TEXT("player_map"))==Saved.CurrentScreen&&
            !G->IsHardnessLoading()))return false;
        const int32 SavedNext=Expected->GetIntegerField(TEXT("nextInstanceId"));
        TSet<int32> OldIds;
        for(const auto& Value:Expected->GetArrayField(TEXT("instances")))OldIds.Add(Value->AsObject()->GetIntegerField(TEXT("id")));
        TArray<DinkProbeLoadOracle::FProcedureStart> Starts;
        TArray<DinkProbeLoadOracle::FProcedureCall> Calls;
        if(!Test.TestTrue(TEXT("restart events available without truncation"),Story.bRecordEvents&&EventStart<=Story.Events.Num()&&Story.Events.Num()<Story.MaxEvents))return false;
        for(int32 Index=EventStart;Index<Story.Events.Num();++Index)
        {
            const auto& Event=Story.Events[Index];
            if(Event.Kind==TEXT("cmd"))
            {const auto Line=FDinkStoryLine::Parse(Event.Text,{TEXT("cmd")});Calls.Add({Event.InstanceId,Index,Line.Command,Line.Args});}
            if(Event.Kind!=TEXT("start"))continue;
            int32 Id=0,Sprite=0;
            if(FParse::Value(*Event.Detail,TEXT("instance="),Id)&&FParse::Value(*Event.Detail,TEXT("sprite="),Sprite))Starts.Add({Id,Sprite,Index,Event.Text});
        }
        TSet<int32> Qualified;
        auto RequireStart=[&](FName Script,FName Procedure,int32 Sprite)
        {
            if(Script.IsNone()||!Story.HasProcedure(Script,Procedure))return true;
            const FString Path=DinkNarrative::EntryPath(Script.ToString(),Procedure.ToString());
            bool Found=false;
            for(const auto& Start:Starts)if(Start.Id>=SavedNext&&Start.Sprite==Sprite&&Start.Path==Path){Qualified.Add(Start.Id);Found=true;}
            return Test.TestTrue(TEXT("source-qualified fresh procedure ")+Path,Found);
        };
        const auto* Volume=Greybox.FindScreen(Saved.CurrentScreen);
        const FName Base=G->GetData().GetBaseScript(Saved.CurrentScreen);
        if(!Test.TestTrue(TEXT("imported screen base script matches independent gameplay source"),Volume&&Volume->BaseScript==Base))return false;
        if(!RequireStart(Base,TEXT("main"),0))return false;
        // Reconstruct persisted update_play_changes independently of the live
        // runtime cache. Every nonzero saved override clears the source script.
        auto ExpectedBirth=[&](const FDinkPlacementInfo& Source)
        {
            int32 Override=0,SavedSeq=0,SavedFrame=0;
            for(const auto& Entry:Saved.Overrides)if(Entry.Origin==Source.Origin)Override=static_cast<int32>(Entry.Type);
            const auto& Pictures=Expected->GetObjectField(TEXT("gameplay"))->GetArrayField(TEXT("hardnessEditorPicturesV1"));
            for(const auto& Value:Pictures)
            {
                const auto Picture=Value->AsObject();
                if(Picture->GetStringField(TEXT("origin"))==Source.Origin.ToString())
                {SavedSeq=Picture->GetIntegerField(TEXT("seq"));SavedFrame=Picture->GetIntegerField(TEXT("frame"));}
            }
            return DinkProbeLoadOracle::BirthExpectation(Source.Type,Source.Hard,Source.Seq,Source.Frame,Source.Script,Override,SavedSeq,SavedFrame);
        };
        TSet<int32> ClearedRawStarts;
        // Immutable actor provenance must remain source-bound. Current sprite
        // picture/script may already differ through a legitimate source command.
        for(const auto& Pair:D->GetSprites())
        {
            const auto& Sprite=Pair.Value;
            if(!Sprite.bActive||!Sprite.Origin.IsValid()||Sprite.Screen!=Saved.CurrentScreen)continue;
            const auto* Source=G->GetData().FindPlacement(Sprite.Origin);
            if(!Test.TestNotNull(TEXT("fresh placement retains source origin"),Source))return false;
            const auto Birth=ExpectedBirth(*Source);
            const auto* Actor=Sprite.Actor.Get();
            const auto* Origin=Actor?UDinkOriginComponent::FindOnActor(Actor):nullptr;
            if(!Test.TestTrue(TEXT("fresh live placement is source-bound and obeys saved effective birth fields"),
                !Birth.Removed&&Birth.Type==1&&Actor&&Origin&&Origin->OriginId==Source->Origin&&
                Origin->ScriptName==Source->Script&&Origin->PlacementType==Source->Type&&Origin->Sequence==Source->Seq&&Origin->Frame==Source->Frame))return false;
            if(!RequireStart(Birth.Script,TEXT("main"),Pair.Key))return false;
            if(Birth.Script.IsNone()&&!Source->Script.IsNone())
            {
                const FString RawMain=DinkNarrative::EntryPath(Source->Script.ToString(),TEXT("main"));
                for(const auto& Start:Starts)if(Start.Sprite==Pair.Key&&Start.Path==RawMain)ClearedRawStarts.Add(Start.Id);
            }
        }
        auto Armed=[&](int32 Id,int32 Slot,const TArray<FName>& Items)
        {
            const FName Script=Items.IsValidIndex(Slot)?Items[Slot]:NAME_None;
            if(Script.IsNone())return Test.TestEqual(TEXT("empty armed slot has no runtime instance"),Id,0);
            const auto* Instance=Story.FindInstance(Id);
            if(!Test.TestTrue(TEXT("armed script freshly detached from saved inventory"),Instance&&Instance->IsAlive()&&
                Instance->Id>=SavedNext&&Instance->Script==Script&&Instance->Sprite==UDinkDirector::HandleNoSprite&&Instance->AttachedTo==UDinkDirector::HandleNoSprite))return false;
            if(Story.HasProcedure(Script,TEXT("arm"))&&!Test.TestTrue(TEXT("armed source arm procedure actually invoked on that fresh instance"),
                DinkProbeLoadOracle::HasExactStart(Starts,Id,UDinkDirector::HandleNoSprite,DinkNarrative::EntryPath(Script.ToString(),TEXT("arm")))))return false;
            if(!Test.TestTrue(TEXT("saved armed script has a usable source procedure"),Story.HasProcedure(Script,TEXT("use"))))return false;
            Qualified.Add(Id);return true;
        };
        if(!Armed(G->GetWeaponInstance(),Saved.Inventory.ArmedItemSlot,Saved.Inventory.Items)||
           !Armed(G->GetMagicInstance(),Saved.Inventory.ArmedMagicSlot,Saved.Inventory.Magic))return false;
        // Trace literal external/spawn/sp_script calls from already qualified
        // fresh procedures. Dynamic unresolvable targets fail rather than being
        // accepted as arbitrary globals. The source parser preserves arguments.
        Qualified=DinkProbeLoadOracle::QualifySourceCalls(MoveTemp(Qualified),Starts,Calls,SavedNext,UDinkDirector::HandleNoSprite);
        for(int32 Id:ClearedRawStarts)
            if(!Test.TestTrue(TEXT("override-cleared raw main only runs through an explicit source call"),Qualified.Contains(Id)))return false;
        TArray<DinkProbeLoadOracle::FFreshIdentity> Fresh;
        for(const auto& Instance:Story.GetInstances())if(Instance->IsAlive())
            Fresh.Add({Instance->Id,Instance->Screen,Qualified.Contains(Instance->Id)});
        FString Error;
        const bool Valid=DinkProbeLoadOracle::FreshIdentities(OldIds,SavedNext,Saved.CurrentScreen,Fresh,Error);
        if(!Test.TestTrue(TEXT("saved runtime instances replaced by source-qualified fresh identities: ")+Error,Valid))return false;
        Test.AddInfo(FString::Printf(TEXT("original-load oracle: persistent domains exact; %d old IDs gone, %d fresh alive instances, source entry/armed/global provenance verified"),OldIds.Num(),Fresh.Num()));
        return true;
    }

	class FProbeCommand : public IAutomationLatentCommand
	{
	public:
		/**
		 * StopAfterSteps: end the run (successfully) once that many steps are done; TraceOut: keep the trace in memory
		 * instead of writing the report and trace files (the repeatability test compares two runs).
		 */
		FProbeCommand(FAutomationTestBase* InTest, const FChapterSpec& InSpec, int32 InExpectedSteps, int32 InStopAfterSteps = INDEX_NONE, FString* InTraceOut = nullptr)
			: Test(InTest), Spec(InSpec), ExpectedSteps(InExpectedSteps), StopAfterSteps(InStopAfterSteps), TraceOut(InTraceOut), Began(FPlatformTime::Seconds())
		{
			BuildSteps();
		}

		int32 NumSteps() const { return Steps.Num(); }

		virtual bool Update() override
		{
			const double Wall = FPlatformTime::Seconds();
			if (!bWallBegun)
			{
				// The wall-clock start-up limits count from the first frame of this command, not from its construction: a test that queues two
				// runs builds both up front, and the second run's limit was spent by the first (RepeatableChapter failed so on a loaded machine).
				bWallBegun = true;
				Began = Wall;
			}
			FCtx C;
			C.P = &Probe;
			C.World = ProbeWorld();
			// A packaged (or editor binary's -game) process started with -DinkProbeHold waits here, paused, until the probe starts (see DinkProbeHold.h).
			if (!UsesPIE() && DinkProbeHold::Process(C.World))
			{
				return false;
			}
			APlayerController* PC = C.World ? C.World->GetFirstPlayerController() : nullptr;
			C.Pawn = PC ? PC->GetPawn() : nullptr;
			C.S = C.World && C.World->GetGameInstance() ? C.World->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
			if (!C.Pawn || !C.S || !C.S->IsReady())
			{
				if (Wall - Began > 60.0)
				{
					RestoreTimeStep();
					Test->AddError(TEXT("PIE did not start"));
					return true;
				}
				return false;
			}
			C.D = C.S->GetDirector();
			C.G = C.S->GetGameplay();
			C.GB = C.World->GetSubsystem<UDinkGreyboxSubsystem>();
			C.F = C.S->GetFacts();
			// Every time below is game time (the story clock, which follows the world's), never the wall clock: the
			// editor runs with a fixed 60 Hz step (see RunTest), so the same seed plays the same game every run.
			const double Now = C.S->GetNowMs() / 1000.0;
			if (!Spec.LoadSlot.IsEmpty() && !bLoaded)
			{
				// A chapter after the first starts from the slot the previous chapter wrote. The editor starts a new game
				// first (newgame.c, the mother's scene): let that begin, then load over it, as a player would from the title.
				// (&story 1: the mother's opening scene has begun, so newgame.c has run: a load before that was undone by the new game starting
				// after it, in the second PIE session of one editor. A story clock past 10 s is the previous session's world still
				// being torn down: PlayWorld pointed at it for a few frames and the save was loaded into a world that then vanished.)
				if (C.S->bNewGamePending || !C.GB->GetCurrentScreen() || C.Fact(TEXT("story")) < 1
					|| C.S->GetNowMs() > 10000.0)
				{
					if (Wall - Began > 60.0)
					{
						// Failure evidence only; capture before RestoreTimeStep changes the measured state.
						const bool Pending = C.S->bNewGamePending;const auto* StartupScreen = C.GB->GetCurrentScreen();
						const int32 StoryFact = C.Fact(TEXT("story"));const double StoryNow = C.S->GetNowMs();
						const FString StartupFacts = FString::Printf(TEXT("chapter=%d pending=%d missing_screen=%d current_screen=%d story=%d story_below1=%d story_ms=%.17g clock_above10000=%d wall_elapsed=%.17g world=%s screen_actor=%s world_seconds=%.17g fixed_step=%d fixed_delta=%.17g app_delta=%.17g world_delta=%.17g"),
							Spec.Number,Pending,StartupScreen==nullptr,StartupScreen?StartupScreen->ScreenNumber:0,StoryFact,StoryFact<1,StoryNow,StoryNow>10000.0,Wall-Began,
							*GetPathNameSafe(C.World),*GetPathNameSafe(StartupScreen),static_cast<double>(C.World->GetTimeSeconds()),FApp::UseFixedTimeStep(),FApp::GetFixedDeltaTime(),FApp::GetDeltaTime(),static_cast<double>(C.World->GetDeltaSeconds()));
						const FString StartupDir = FPaths::ProjectSavedDir()/TEXT("Automation/Ch6StartupReadiness");
						const FString StartupFile = StartupDir/(FGuid::NewGuid().ToString(EGuidFormats::Digits)+TEXT(".txt"));
						IFileManager::Get().MakeDirectory(*StartupDir,true);
						const bool StartupWritten = FFileHelper::SaveStringToFile(StartupFacts+TEXT("\n"),*StartupFile,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,&IFileManager::Get(),FILEWRITE_NoReplaceExisting);
						Test->AddInfo(StartupFacts+FString::Printf(TEXT(" diagnostic_written=%d diagnostic=%s"),StartupWritten,*StartupFile));
						RestoreTimeStep();
						Test->AddError(TEXT("the new game did not start"));
						return true;
					}
					return false;
				}
				UDinkSaveSubsystem* Saves = C.World->GetGameInstance()->GetSubsystem<UDinkSaveSubsystem>();
				const int32 LoadEventStart = C.S->Events.Num();
                const auto LoadBoundary = DinkProbeLoadDiagnostic::Capture(*C.Pawn,*C.S,*C.GB);
				UDinkSaveGame* Loaded = Saves ? Saves->LoadFromSlot(Spec.LoadSlot, C.Pawn) : nullptr;
				if (!Loaded)
				{
					RestoreTimeStep();
					Test->AddError(FString::Printf(TEXT("save slot '%s' is missing or does not load: run chapter %d first (its test writes it)"), *Spec.LoadSlot, Spec.Number - 1));
					return true;
				}
				bLoaded = true;
				LoadedScreen = Loaded->CurrentScreen;
				const auto SavedNarrative = DinkProbeLoadOracle::Narrative(*Loaded);
                const bool RequiredLoad = C.G->RequiresOriginalHardnessScreen(SavedNarrative.IsValid()?SavedNarrative->GetIntegerField(TEXT("lastScreen")):Loaded->CurrentScreen);
                const bool OriginalLoad = SavedNarrative.IsValid()?DinkProbeLoadOracle::OriginalMode(*SavedNarrative,RequiredLoad):RequiredLoad;
                if (OriginalLoad && !CheckOriginalLoad(*Test,*Loaded,*Saves,*C.Pawn,*C.S,*C.GB,LoadEventStart,LoadBoundary))
                { RestoreTimeStep();return true; }
                // Legacy saves retain their exact live-runtime snapshot comparison.
                if (!OriginalLoad)
                {
                // What was loaded must be what was saved: the same state dump, taken before a frame runs.
				const FString Before = FPaths::ProjectSavedDir() / FString::Printf(TEXT("Narrative/%s_state.txt"), *Spec.LoadSlot);
				FString Expected;
				if (FFileHelper::LoadFileToString(Expected, *Before))
				{
					const FString RestoredDump = C.StateDump();
                    Test->TestTrue(TEXT("legacy exact saved runtime lines"),DinkProbeLoadOracle::LegacyLinesEqual(Expected,RestoredDump));
					TArray<FString> A, B;
					Expected.ParseIntoArrayLines(A, false);
					RestoredDump.ParseIntoArrayLines(B, false);
					int32 Bad = 0;
					for (int32 i = 0; i < FMath::Max(A.Num(), B.Num()); ++i)
					{
						const FString& X = A.IsValidIndex(i) ? A[i] : FString(TEXT("(missing)"));
						const FString& Y = B.IsValidIndex(i) ? B[i] : FString(TEXT("(missing)"));
						if (X != Y && Bad++ < 8)
						{
							Test->AddError(FString::Printf(TEXT("loading '%s' did not restore the saved game: saved \"%s\", loaded \"%s\""), *Spec.LoadSlot, *X, *Y));
						}
					}
					Test->AddInfo(FString::Printf(TEXT("loaded slot '%s': %d state lines compared with chapter %d's end, %d differ"), *Spec.LoadSlot, A.Num(), Spec.Number - 1, Bad));
				}
				else
				{
					Test->AddWarning(FString::Printf(TEXT("no %s: the loaded game was not compared with the saved one"), *Before));
				}
                } // legacy exact snapshot
				Test->TestEqual(TEXT("the greybox is on the saved screen right after the load"), C.GB->GetCurrentScreen() ? C.GB->GetCurrentScreen()->ScreenNumber : 0, LoadedScreen);
				// The trace of a loaded chapter starts at the load: what the new game played in the frames before it (the mother's scene, a
				// number of frames that depends on how long PIE took to start) is not part of this chapter's game.
				C.S->Events.Reset();
				return false;
			}
			if (!bStarted)
			{
				if (!Spec.LoadSlot.IsEmpty() && !bBoundaryChecked)
				{
					// The load restarts the saved screen (load_game, dink.cpp:1308): on a marked world its placements and mains wait for the
					// runtime hardness to be admitted (the story clock stands still meanwhile). Then count what came back.
					if (C.G->IsHardnessLoading() && ++LoadWaitFrames < 600) { return false; }
					bBoundaryChecked = true;
					CheckBoundaryCensus(C);
				}
				bStarted = true;
				// Where in the game's life the probe began: the same in PIE and in a packaged process (the parity check needs it).
				Test->AddInfo(FString::Printf(TEXT("probe begins at story clock %.4f ms, world time %.6f s"), C.S->GetNowMs(), C.World->GetTimeSeconds()));
				C.G->Adaptation.bEnabled = false; // the probe plays the original's rules (Classic) from a fixed seed
				if (Spec.LoadSlot.IsEmpty())
				{
					C.G->SetRandomSeed(1997); // a loaded chapter continues the saved stream (the save holds the generator's state)
				}
				// Robustness runs (DINK_PROBE_RESEED=<n> in the environment, never in the probe proper): the chapter from its save on
				// another random stream, so one chapter can be played several different ways (22 Nov 2026, the Joppa dragons)
				const FString Reseed = FPlatformMisc::GetEnvironmentVariable(TEXT("DINK_PROBE_RESEED"));
				if (!Reseed.IsEmpty() && FCString::Atoi(*Reseed) > 0)
				{
					C.G->SetRandomSeed(FCString::Atoi(*Reseed));
					Test->AddInfo(FString::Printf(TEXT("robustness run: random stream reseeded with %d"), FCString::Atoi(*Reseed)));
				}
				C.S->MaxEvents = 2000000; // keep every event for the trace
				StepStart = Now;
				StartedWall = Wall;
			}
			// The player skips text and answers menus the step asks for.
			C.S->SkipDialogue();
			if (const FDinkMenu* Menu = C.S->GetActiveMenu(); Menu && Steps.IsValidIndex(Current))
			{
				TArray<FString>& Answers = Steps[Current].Answers;
				int32 Pick = INDEX_NONE;
				for (int32 a = 0; a < Answers.Num() && Pick == INDEX_NONE; ++a)
				{
					for (int32 i = 0; i < Menu->Choices.Num(); ++i)
					{
						if (Menu->Choices[i].Text == Answers[a])
						{
							Pick = i;
							Answers.RemoveAt(a);
							break;
						}
					}
				}
				C.S->Choose(Pick == INDEX_NONE ? Menu->Choices.Num() - 1 : Pick);
			}
			if (!Steps.IsValidIndex(Current))
			{
				// A chapter that the next one loads ends at a quiet moment: the last step's lines and walks play out first (at most 15 s).
				if (!TraceOut && Spec.Number < LastChapter && !C.Quiet())
				{
					if (SettleStart < 0.0) { SettleStart = Now; }
					if (Now - SettleStart < 15.0) { return false; }
				}
				return Finish(C, TEXT("every step done"));
			}
			C.LayerAssist(); // physical play layer on: step to the drawn body the 1997 box aims at (no-op with the layer off)
			FStep& Step = Steps[Current];
			const double Elapsed = Now - StepStart;
			if (!bActed || (Step.Retry > 0.0 && Now - LastAct >= Step.Retry && C.Idle() && (Step.bFight || !C.Busy())))
			{
				if (Step.Act && (C.Idle() || !bActed))
				{
					Step.Act(C);
					C.LayerAssist(); // the act may have put Dink back on its 1997 spot: the drawn body again before the hit frame
				}
				bActed = true;
				LastAct = Now;
				if (!Step.bFight)
				{
					return false;
				}
				// A fight acts every frame: it must still finish and time out (the old loop never reached the
				// checks below while a fight's retry was due on every frame).
			}
			if (Step.Done(C))
			{
				Log.Add(FString::Printf(TEXT("OK   %2d %s (%.1f s game time, done at %.3f s)"), Current + 1, *Step.Name, Elapsed, Now));
				DinkBeatCapture::Request(FString::Printf(TEXT("ch%d_step%02d"), Spec.Number, Current + 1), Step.Name, 2);
				UE_LOG(LogTemp, Display, TEXT("DINK PROBE STEP: ch%d %d %s (done at %.3f s)"), Spec.Number, Current + 1, *Step.Name, Now);
				++Current;
				bActed = false;
				StepStart = Now;
				if (StopAfterSteps != INDEX_NONE && Current >= StopAfterSteps)
				{
					return Finish(C, FString::Printf(TEXT("stopped after %d steps"), StopAfterSteps));
				}
				return false;
			}
			// Physical play layer on: a fight at drawn contact is a lunge-and-dodge brawl, slower than the 1997 spacing (the knights of
			// chapter 8 fall in about 200 s), so a fight gets twice its time. Layer off: the 1997 timeouts.
			const double Timeout = Step.Timeout * (Step.bFight && C.G->IsPhysicalPlayActive() ? 2.0 : 1.0);
			if (Elapsed > Timeout)
			{
				return Finish(C, FString::Printf(TEXT("step %d \"%s\" did not complete in %.0f s of game time. %s"), Current + 1, *Step.Name, Timeout, *C.State()));
			}
			return false;
		}

	private:
		/** The previous chapter's sprites against what its save's load brought back: a sprite a script made (a scene's actors, a
		 * crowd) is not there after a 1997 load, so a chapter must not end with one the next chapter needs. */
		void CheckBoundaryCensus(FCtx& C)
		{
			const FString File = FPaths::ProjectSavedDir() / FString::Printf(TEXT("Narrative/%s_census.txt"), *Spec.LoadSlot);
			TArray<FString> Lines;
			if (!FFileHelper::LoadFileToStringArray(Lines, *File))
			{
				Test->AddWarning(FString::Printf(TEXT("no %s: what the load of chapter %d's save brought back was not counted"), *File, Spec.Number - 1));
				return;
			}
			const TMap<FString, int32> After = C.SpriteCensus();
			TArray<FString> Lost;
			for (const FString& L : Lines)
			{
				FString Count, Key;
				if (!L.Split(TEXT("\t"), &Count, &Key)) { continue; }
				const int32 Was = FCString::Atoi(*Count), Back = After.FindRef(Key);
				if (Back < Was) { Lost.Add(FString::Printf(TEXT("%d of %d sprites %s"), Was - Back, Was, *Key)); }
			}
			Test->TestTrue(FString::Printf(TEXT("chapter %d ends where a 1997 load resumes it (load_game restarts the screen, dink.cpp:1308)%s%s"),
				Spec.Number - 1, Lost.IsEmpty() ? TEXT("") : TEXT("; lost by the load: "), *FString::Join(Lost, TEXT("; "))), Lost.IsEmpty());
		}
		bool Finish(FCtx& C, const FString& Why)
		{
			if (Spec.Number == 6 && C.P->Ch6RouteRows.Num() > 0)
			{
				TArray<FString> Ordered;
				for (int32 I = 0; I < C.P->Ch6RouteRows.Num(); ++I) { Ordered.Add(C.P->Ch6RouteRows[(C.P->Ch6RouteNext + I) % C.P->Ch6RouteRows.Num()]); }
				const FString RouteDir = FPaths::ProjectSavedDir() / TEXT("Automation/Ch6RouteTelemetry");
				IFileManager::Get().MakeDirectory(*RouteDir, true);
				const FString RouteFile = RouteDir / (FGuid::NewGuid().ToString() + TEXT(".txt"));
				if (FFileHelper::SaveStringArrayToFile(Ordered, *RouteFile)) { Test->AddInfo(TEXT("Ch6 route telemetry: ") + RouteFile); }
				else { Test->AddWarning(TEXT("Could not write Ch6 route diagnostic")); }
			}
			RestoreTimeStep();
			C.Dilate(1.0f);
			if (C.G)
			{
				C.G->PlayerAttackRelease(); // a chapter never ends with the attack key held (the bow, chapter 20)
			}
			Log.Add(Current >= Steps.Num() ? TEXT("DONE ") + Why : TEXT("STOP ") + Why);
			// The whole run, event by event in game time: two runs with the same seed must give the same lines
			// (diff two copies to find where runs part).
			TArray<FString> Trace;
			Trace.Reserve(C.S->Events.Num() + 1);
			Trace.Add(FString::Printf(TEXT("# Dink.Gameplay.Probe.%s trace: %d of %d steps; %d events"), Spec.Number == 1 ? TEXT("Stonebrook") : *FString::Printf(TEXT("Ch%d"), Spec.Number), Current, Steps.Num(), C.S->Events.Num()));
			for (const FDinkNarrativeEvent& E : C.S->Events)
			{
				// (Kind is an FName: lower case, as the editor shows it; a cooked game shows the engine's own "Game", "Start", "Cmd".)
				Trace.Add(FString::Printf(TEXT("%.3f %d %s %s %s"), E.TimeMs, E.InstanceId, *E.Kind.ToString().ToLower(), *E.Text, *E.Detail));
			}
			C.S->MaxEvents = 4096;
			if (TraceOut)
			{
				*TraceOut = FString::Join(Trace, TEXT("\n"));
				Test->AddInfo(FString::Printf(TEXT("repeat run ended: %s"), *Why.Left(900)));
				Test->TestTrue(FString::Printf(TEXT("the run reaches step %d (reached %d)"), StopAfterSteps, Current), Current >= StopAfterSteps);
				return true;
			}
			const FString Dir = FPaths::ProjectSavedDir() / TEXT("Narrative/");
			const FString TraceFile = Dir + Spec.Stem + TEXT("_trace.txt");
			FFileHelper::SaveStringArrayToFile(Trace, *TraceFile);
			const FString Md5 = LexToString(FMD5Hash::HashFile(*TraceFile)).Left(10);
			const FString Text = FString::Printf(TEXT("Dink.Gameplay.Probe chapter %d (%s): %d of %d steps in %.1f s of game time (%.1f s wall); trace md5 %s, %d events; final %s\n\n"), Spec.Number, *Spec.Title,
				Current, Steps.Num(), C.S->GetNowMs() / 1000.0, FPlatformTime::Seconds() - StartedWall, *Md5, C.S->Events.Num(), *C.State()) + FString::Join(Log, TEXT("\n")) + TEXT("\n");
			FFileHelper::SaveStringToFile(Text, *(Dir + Spec.Stem + TEXT(".txt")));
			Test->AddInfo(FString::Printf(TEXT("chapter %d: %d of %d steps, trace md5 %s (%d events)"), Spec.Number, Current, Steps.Num(), *Md5, C.S->Events.Num()));
			// A scripted walk past the map's edge (s2-culg.c: Dink at y 480) used to drop the pawn out of the world (no ground there, gravity on).
			Test->TestTrue(FString::Printf(TEXT("the pawn is still on the ground at the end of chapter %d (Z %.0f)"), Spec.Number, C.Pawn->GetActorLocation().Z), C.Pawn->GetActorLocation().Z > -1000.0);
			if (Current >= ExpectedSteps)
			{
				// The next chapter starts from this save, and compares what it loads with this dump.
				const FString InFlight = Spec.Number < LastChapter ? C.BoundaryViolations() : FString();
				const TMap<FString, int32> Before = C.SpriteCensus();
				UDinkSaveSubsystem* Saves = C.World->GetGameInstance()->GetSubsystem<UDinkSaveSubsystem>();
				const bool bSaved = Saves && Saves->SaveToSlot(Spec.SaveSlot, C.Pawn, C.Fact(TEXT("player_map")));
				Test->TestTrue(FString::Printf(TEXT("the end of chapter %d is saved to slot '%s'"), Spec.Number, *Spec.SaveSlot), bSaved);
				FFileHelper::SaveStringToFile(C.StateDump(), *(Dir + FString::Printf(TEXT("probe_ch%d_state.txt"), Spec.Number)));
				// So it must end where a 1997 load resumes it: a boundary that saved a scene in flight only resumed while the remaster's
				// load restored more than the original's does. What is in flight now is named here; the sprites the load must bring back
				// are written down for the next chapter, which counts them once its load has restarted the screen.
				if (bSaved && Spec.Number < LastChapter)
				{
					Test->TestTrue(FString::Printf(TEXT("chapter %d ends where a 1997 load resumes it (load_game restarts the screen, dink.cpp:1308)%s%s"),
						Spec.Number, InFlight.IsEmpty() ? TEXT("") : TEXT("; in flight at the save: "), *InFlight), InFlight.IsEmpty());
					TArray<FString> Census;
					for (const TPair<FString, int32>& B : Before) { Census.Add(FString::Printf(TEXT("%d\t%s"), B.Value, *B.Key)); }
					Census.Sort();
					FFileHelper::SaveStringArrayToFile(Census, *(Dir + FString::Printf(TEXT("probe_ch%d_census.txt"), Spec.Number)));
				}
			}
			else
			{
				// A failed chapter must not leave a slot for the next one to load: that chapter then fails with "run chapter N first".
				UGameplayStatics::DeleteGameInSlot(Spec.SaveSlot, 0);
				IFileManager::Get().Delete(*(Dir + FString::Printf(TEXT("probe_ch%d_state.txt"), Spec.Number)));
			}
			for (const FString& L : Log)
			{
				Test->AddInfo(L);
			}
			Test->TestTrue(FString::Printf(TEXT("the probe gets at least as far as before (%d steps; reached %d)"), ExpectedSteps, Current), Current >= ExpectedSteps);
			return true;
		}

		void BuildSteps()
		{
			switch (Spec.Number)
			{
			case 1: BuildChapter1(); break;
			case 2: BuildChapter2(); break;
			case 3: BuildChapter3(); break;
			case 4: BuildChapter4(); break;
			case 5: BuildChapter5(); break;
			case 6: BuildChapter6(); break;
			case 7: BuildChapter7(); break;
			case 8: BuildChapter8(); break;
			case 9: BuildChapter9(); break;
			case 10: BuildChapter10(); break;
			case 11: BuildChapter11(); break;
			case 12: BuildChapter12(); break;
			case 13: BuildChapter13(); break;
			case 14: BuildChapter14(); break;
			case 15: BuildChapter15(); break;
			case 16: BuildChapter16(); break;
			case 17: BuildChapter17(); break;
			case 18: BuildChapter18(); break;
			case 19: BuildChapter19(); break;
			case 20: BuildChapter20(); break;
			default: break;
			}
		}

		void Add(const TCHAR* Name, TFunction<void(FCtx&)> Act, TFunction<bool(FCtx&)> Done, double Timeout = 30.0, TArray<FString> Answers = {}, double Retry = 0.0, bool bFight = false)
		{
			FStep S;
			S.Name = Name;
			S.Act = MoveTemp(Act);
			S.Done = MoveTemp(Done);
			S.Timeout = Timeout;
			S.Answers = MoveTemp(Answers);
			S.Retry = Retry;
			S.bFight = bFight;
			Steps.Add(MoveTemp(S));
		}

		// ---- Chapter 1: Stonebrook, Martridge's trial, the toll, Jack, the prisoner's cave (new game -> SCR_625) ----
		void BuildChapter1()
		{
			Add(TEXT("new game: fists armed, mother's opening scene on SCR_001 (&story 1)"), nullptr,
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 1 && C.Idle() && !C.Busy() && C.D->GetInventory()->GetArmedItem() == TEXT("item-fst"); }, 60.0);
			Add(TEXT("touch the sack of pig feed (S001_P52, s1-sack touch)"),
				[](FCtx& C) { C.StandBy(C.Placement(1, 52), 0, true); },
				[](FCtx& C) { return C.Slot(TEXT("item-pig")) != 0 && C.Idle(); }, 20.0, {}, 3.0);
			Add(TEXT("the sack's actor is gone (brain 12 vanish) and stays gone (editor_type 1)"), nullptr,
				[](FCtx& C)
				{
					for (TActorIterator<AActor> It(C.World); It; ++It)
					{
						const UDinkOriginComponent* O = UDinkOriginComponent::FindOnActor(*It);
						if (O && O->OriginId == FDinkOriginId(1, 52))
						{
							return It->IsHidden() && C.D->HandleForPlacement(1, 52) == 0;
						}
					}
					return false;
				}, 10.0);
			Add(TEXT("arm the feed (inventory)"),
				[](FCtx& C) { C.G->ArmItemSlot(C.Slot(TEXT("item-pig"))); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedItem() == TEXT("item-pig"); }, 10.0);
			Add(TEXT("walk to the pig pen (SCR_407)"),
				[](FCtx& C) { C.Goto(407, 300, 250); },
				[](FCtx& C) { return C.OnScreen(407) && C.Idle() && !C.Busy(); }, 20.0);
			Add(TEXT("throw feed in the pen (item-pig use) -> the bully's scene (&pig_story 1)"),
				[](FCtx& C) { C.Goto(407, 300, 250); C.Face(407, 300, 250, 2); C.G->PlayerAttack(); },
				[](FCtx& C) { return C.Fact(TEXT("pig_story")) == 1 && C.Idle() && !C.Busy(); }, 60.0, {}, 8.0);
			Add(TEXT("walk to Ethel's house (SCR_002)"),
				[](FCtx& C) { C.Goto(2, 330, 200); },
				[](FCtx& C) { return C.OnScreen(2) && C.Idle() && !C.Busy(); }, 20.0);
			Add(TEXT("talk to Ethel: ask after her pet, agree (&old_womans_duck 1)"),
				[](FCtx& C) { C.StandBy(C.Placement(2, 23), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("old_womans_duck")) == 1 && C.Idle() && !C.Busy(); }, 40.0,
				{ TEXT("Ask after her pet"), TEXT("Agree whole heartedly") }, 6.0);
			Add(TEXT("search the woods for the duck (SCR_440/441, findduck: one visit in four)"),
				[this](FCtx& C) { const int32 Next = (++Searches % 2) ? 440 : 441; C.Goto(Next, 300, 250); },
				[](FCtx& C) { return (C.OnScreen(440) || C.OnScreen(441)) && C.Fact(TEXT("vision")) == 2; }, 120.0, {}, 2.0);
			Add(TEXT("talk to the duck: yell at it (s1-oldd, &old_womans_duck 2)"),
				[](FCtx& C) { const int32 Screen = C.Fact(TEXT("player_map")); C.StandBy(C.Placement(Screen, Screen == 440 ? 2 : 11), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("old_womans_duck")) == 2 && C.Idle() && !C.Busy(); }, 40.0, { TEXT("Yell at it") }, 6.0);
			Add(TEXT("back to Ethel's: the duck is home (&old_womans_duck 4)"),
				[](FCtx& C) { C.Goto(2, 330, 200); },
				[](FCtx& C) { return C.Fact(TEXT("old_womans_duck")) == 4 && C.Idle() && !C.Busy(); }, 30.0);
			Add(TEXT("home: mother asks for AlkTree nuts (s1-h1-m main, &story 2)"),
				[](FCtx& C) { C.Goto(1, 334, 161); },
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 2 && C.Idle() && !C.Busy(); }, 40.0);
			Add(TEXT("arm the fists (inventory)"),
				[](FCtx& C) { C.G->ArmItemSlot(C.Slot(TEXT("item-fst"))); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedItem() == TEXT("item-fst"); }, 10.0);
			Add(TEXT("walk to the AlkTree (SCR_474)"),
				[](FCtx& C) { C.Goto(474, 300, 200); },
				[](FCtx& C) { return C.OnScreen(474) && C.Idle() && !C.Busy(); }, 20.0);
			Add(TEXT("hit the AlkTree (S474_P01, s1-ntree hit) until a nut falls"),
				[](FCtx& C) { C.StandBy(C.Placement(474, 1), 12); C.G->PlayerAttack(); },
				[](FCtx& C) { const int32 Nut = C.SpriteWithScript(TEXT("s1-nut")); return Nut != 0 && !C.D->IsMoving(Nut); }, 40.0, {}, 2.0);
			Add(TEXT("pick up the nut (s1-nut touch: &story 3)"),
				[](FCtx& C) { C.StandBy(C.SpriteWithScript(TEXT("s1-nut")), 0, true); },
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 3 && C.Idle(); }, 20.0, {}, 3.0);
			Add(TEXT("outside the house: it burns (SCR_439, s1-h1-o main)"),
				[](FCtx& C) { C.Goto(439, 600, 250); },
				[](FCtx& C) { return C.Said(TEXT("She's still in there!!")) && C.Idle() && !C.Busy(); }, 40.0);
			Add(TEXT("into the burning house (SCR_001, s1-h1-s main: &story 4)"),
				[](FCtx& C) { C.Goto(1, 334, 161); },
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 4 && C.Idle() && !C.Busy(); }, 60.0);
			Add(TEXT("outside: the villagers (SCR_439, s1-h1-o main: &story 5)"),
				[](FCtx& C) { if (C.Fact(TEXT("story")) < 5) { C.Goto(439, 600, 250); } },
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 5 && C.Idle() && !C.Busy(); }, 60.0);
			Add(TEXT("walk to the gravedigger (SCR_408)"),
				[](FCtx& C) { C.Goto(408, 400, 200); },
				[](FCtx& C) { return C.OnScreen(408) && C.Idle() && !C.Busy(); }, 20.0);
			Add(TEXT("talk to him: a letter came (s1-gg talk: &letter 1)"),
				[](FCtx& C) { C.StandBy(C.Placement(408, 4), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("letter")) == 1 && C.Idle() && !C.Busy(); }, 40.0, {}, 6.0);
			Add(TEXT("home: read the letter (s1-h1-s, s1-ltr: &story 6)"),
				[](FCtx& C) { C.Goto(1, 334, 161); },
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 6 && C.Idle() && !C.Busy(); }, 60.0);
			// Martridge's trial (s1-magic, s1-wiz, s1-mh-m, s1-cavem, s1-mh-s, s1-mh-f): where Stonebrook's gold comes from.
			Add(TEXT("walk into the apparition's clearing (SCR_376, s1-magic/s1-wiz scene: &wizard_again 1)"),
				[](FCtx& C) { C.Goto(376, 320, 380); },
				[](FCtx& C) { return C.Fact(TEXT("wizard_again")) == 1 && C.SpriteWithScript(TEXT("s1-wiz")) == 0 && C.Idle() && !C.Busy(); }, 90.0);
			Add(TEXT("walk to Martridge's hidden cabin (SCR_006)"),
				[](FCtx& C) { C.Goto(6, 330, 300); },
				[](FCtx& C) { return C.OnScreen(6) && C.Idle() && !C.Busy(); }, 20.0);
			Add(TEXT("talk to Martridge: tell him you're worthy (s1-mh-m talk: red potion, &wizard_see 2)"),
				[](FCtx& C) { C.StandBy(C.Placement(6, 23), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("wizard_see")) == 2 && C.Idle() && !C.Busy(); }, 90.0, { TEXT("Tell him you're worthy") }, 6.0);
			Add(TEXT("drink the red potion (rpotion touch: &strength + 1)"),
				[](FCtx& C) { C.StandBy(C.SpriteWithScript(TEXT("rpotion")), 0, true); },
				[](FCtx& C) { return C.Fact(TEXT("strength")) >= 4 && C.Idle(); }, 20.0, {}, 3.0);
			Add(TEXT("walk into the Bonca's cave west of the hills (SCR_100, s1-cavem main)"),
				[](FCtx& C) { C.Goto(100, 150, 230); },
				[](FCtx& C) { return C.OnScreen(100) && C.SpriteWithScript(TEXT("s1-cavem")) != 0 && C.Idle() && !C.Busy(); }, 30.0);
			Add(TEXT("kill the Bonca with the fists, keeping its distance (s1-cavem die: &wizard_see 3)"),
				[](FCtx& C) { C.KiteAndPunch(C.SpriteWithScript(TEXT("s1-cavem")), 54); },
				[](FCtx& C) { return C.Fact(TEXT("wizard_see")) == 3 && C.Idle() && !C.Busy(); }, 180.0, {}, 0.05, true);
			Add(TEXT("back to the cabin: Martridge is gone, his scroll lies there (s1-mh-s main: &vision 1)"),
				[](FCtx& C) { C.Goto(6, 330, 300); },
				[](FCtx& C) { return C.OnScreen(6) && C.Fact(TEXT("vision")) == 1 && C.Idle() && !C.Busy(); }, 30.0);
			Add(TEXT("read the scroll (s1-mh-f talk: 200 gold, +1 magic, fireball, &wizard_see 4)"),
				[](FCtx& C) { C.StandBy(C.Placement(6, 24), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("wizard_see")) == 4 && C.Fact(TEXT("gold")) >= 200 && C.Idle() && !C.Busy(); }, 90.0, {}, 6.0);
			Add(TEXT("walk to the toll bridge (SCR_404)"),
				[](FCtx& C) { C.Goto(404, 300, 200); },
				[](FCtx& C) { return C.OnScreen(404) && C.Idle() && !C.Busy(); }, 20.0);
			Add(TEXT("pay the toll (s1-brg2 talk, 100 gold: &story 7)"),
				[](FCtx& C) { const int32 Guard = C.SpriteWithScript(TEXT("s1-brg2")); if (Guard) { C.StandBy(Guard, 25); } C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("story")) >= 7 && C.Idle(); }, 40.0, { TEXT("Pay the toll") }, 6.0);
			// Healed before Jack (coordinator review, 16 Nov 2026): Dink comes here with life 10 of 13 in either random stream (his level-up
			// raised lifemax, not life), and Jack's touch is 10, so one touch killed him. At 13 he lives through one. The Terris healer
			// (SCR_033 s2-healp: "Get healed", 1 gold per missing life, s2-healp.c:113-132) costs 3 of his 100 gold.
			Add(TEXT("the healer in Terris before Jack (SCR_033, s2-healp talk: \"Get healed\": 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(33)) { C.Goto(33, 300, 250); return; }
					if (const int32 Healer = C.Placement(33, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			// Terris (s2-aunt, s2-auntp, s2-h2-s, s2-jack).
			Add(TEXT("over the bridge to Terris: Aunt Maria's house, Jack and Maria (SCR_036, s2-auntp main: &s2-aunt 1)"),
				[](FCtx& C) { C.Goto(36, 300, 230); /* inside, clear of the door warp S036_P18 */ },
				[](FCtx& C) { return C.Fact(TEXT("s2-aunt")) >= 1 && C.Idle() && !C.Busy(); }, 90.0, {}, 4.0);
			Add(TEXT("upstairs to the room she prepared (SCR_037, s2-h2-s main: &s2-aunt 2)"),
				[](FCtx& C) { C.Goto(37, 250, 280); /* clear of the stairs warp S037_P13 */ },
				[](FCtx& C) { return C.Fact(TEXT("s2-aunt")) >= 2 && C.Idle() && !C.Busy(); }, 40.0, {}, 4.0);
			Add(TEXT("back down: Jack beats Maria (s2-auntp main: &s2-aunt 3)"),
				[](FCtx& C) { C.Goto(36, 300, 230); /* inside, clear of the door warp S036_P18 */ },
				[](FCtx& C) { return C.Fact(TEXT("s2-aunt")) >= 3 && C.Idle() && !C.Busy(); }, 120.0, {}, 4.0);
			Add(TEXT("arm the fireball (inventory: magic slot 1)"),
				[](FCtx& C) { C.G->ArmMagicSlot(1); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedMagic() == TEXT("item-fb"); }, 10.0);
			// Jack is fought later in the route (chapter 11, with the longsword): since A41 (create_sprite = add_sprite_dumb, timing 0; 21 Nov
			// 2026) he chases at 120 px/s straight and 170 px/s on diagonals, and a level-2 Dink with 13 life cannot kite him in SCR_036.
			// Nothing in the story reads &s2-aunt 4 (probe_route.md).
		Add(TEXT("the prisoner's cave (SCR_579, s2-cave main: &caveguy 1)"),
				[](FCtx& C) { C.Goto(579, 300, 300); },
				[](FCtx& C) { return C.Fact(TEXT("caveguy")) >= 1 && C.Idle() && !C.Busy(); }, 60.0, {}, 4.0);
			Add(TEXT("the bar in Terris (SCR_034, s2-bar main: the cave cult scene, &caveguy 2)"),
				[](FCtx& C) { C.Goto(34, 300, 300); },
				[](FCtx& C) { return C.Fact(TEXT("caveguy")) >= 2 && C.Idle() && !C.Busy(); }, 120.0, {}, 4.0);
			Add(TEXT("the magic teacher (S038_P22, s2-mh-m talk: &caveguy 3, or 4 with Acid Rain at &magic 5)"),
				[](FCtx& C) { C.Goto(38, 300, 260); C.StandBy(C.Placement(38, 22), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("caveguy")) >= 3 && C.Idle() && !C.Busy(); }, 60.0, {}, 6.0);
			// The teacher wants &magic > 4 and Dink has 2: each ppotion (ppotion.c: &magic += 1) is a pickup the probe walks
			// onto. The three nearest Terris: the fields east of the castle (SCR_273), the southern dam country (SCR_597),
			// the cobbler's meadows (SCR_352: on foot since the owner's booth doorway of 9 Nov 2026, over the Koka bridge,
			// SCR_734's door, the booth's two rooms and S289_P19; a long detour but open at this point; probe_route.md 1).
			auto TouchPotion = [](FCtx& C, int32 Screen, double X, double Y)
			{
				const int32 Potion = C.OnScreen(Screen) ? C.SpriteWithScript(TEXT("ppotion")) : 0;
				if (Potion)
				{
					C.StandBy(Potion, 0, true);
				}
				else
				{
					C.Goto(Screen, X, Y);
				}
			};
			Add(TEXT("a potion of magic in the fields near Terris (SCR_273, ppotion touch: &magic 3)"),
				[TouchPotion](FCtx& C) { TouchPotion(C, 273, 300, 300); },
				[](FCtx& C) { return C.Fact(TEXT("magic")) >= 3 && C.Idle(); }, 30.0, {}, 3.0);
			Add(TEXT("a potion of magic in the southern dam country (SCR_597, ppotion touch: &magic 4)"),
				[TouchPotion](FCtx& C) { TouchPotion(C, 597, 300, 280); },
				[](FCtx& C) { return C.Fact(TEXT("magic")) >= 4 && C.Idle(); }, 30.0, {}, 3.0);
			Add(TEXT("a potion of magic in the cobbler's meadows (SCR_352, ppotion touch: &magic 5)"),
				[TouchPotion](FCtx& C) { TouchPotion(C, 352, 300, 300); },
				[](FCtx& C) { return C.Fact(TEXT("magic")) >= 5 && C.Idle(); }, 30.0, {}, 3.0);
			Add(TEXT("learn Acid Rain from him (s2-mh-m talk needs &magic > 4: &caveguy 4)"),
				[](FCtx& C) { C.Goto(38, 300, 260); C.StandBy(C.Placement(38, 22), 25); C.S->TryTalk(C.Pawn); },
				[](FCtx& C) { return C.Fact(TEXT("caveguy")) >= 4 && C.Idle() && !C.Busy(); }, 30.0, {}, 6.0);
			Add(TEXT("arm Acid Rain (inventory: magic slot 2, item-ice: cost 1000)"),
				[](FCtx& C) { C.G->ArmMagicSlot(2); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedMagic() == TEXT("item-ice"); }, 10.0);
			Add(TEXT("free the prisoner: cast Acid Rain at the idol in his cave (SCR_579, item-ice -> dam-ice -> dam-icee: &caveguy 5)"),
				// 1000 at &magic 5 charges in 200 status steps (20 s). The spell flies east from Dink and bursts on the
				// idol's hardbox (it starts at x 336), inside dam-icee's box 300,195-388,244. The burst has touch damage 4:
				// Dink stands 100 px back (from 290 it killed him: "you shall burn and kill yourself with it").
				[](FCtx& C)
				{
					C.Goto(579, 230, 218);
					C.Face(579, 230, 218, 6);
					if (C.Fact(TEXT("magic_cost")) > 0 && C.Fact(TEXT("magic_level")) >= C.Fact(TEXT("magic_cost")))
					{
						C.G->PlayerCastMagic();
					}
				},
				[](FCtx& C) { return C.Fact(TEXT("caveguy")) >= 5 && C.Idle() && !C.Busy(); }, 90.0, {}, 0.5);
			Add(TEXT("on into the next room (SCR_578, s2-cave2 main: the cult's ambush, the Mordavia scroll: &caveguy 6)"),
				// Not again once the scene has run: its scripted warp (&player_map = 625; load_screen()) put Dink on SCR_625, and a retry
				// of the walk would drag him back into the cave (the old run did that on its last frame, so its save would have been in the cave).
				[](FCtx& C) { if (C.Fact(TEXT("caveguy")) < 6) { C.Goto(578, 300, 300); } },
				[](FCtx& C) { return C.Fact(TEXT("caveguy")) >= 6 && C.OnScreen(625) && C.Idle() && !C.Busy(); }, 90.0, {}, 4.0);
		}

		// ---- Chapter 4: gold for the bow (Act B step 15's missing 227): monsters that kill each other, collected after 5-minute waits ----
		/** The loot a monster leaves (emake: mgold, lgold, gold200, sgold, 1gold, small heart, full heart, food) lying on the screen, or 0. A food drop (1 in 20 of a large one) pays nothing, but a sweep that waited for gold that never came stood in a corner for 130 s (chapter 11). */
		/** Drops(C) without one that lies within 50 px of a standing thing that hurts by touch (a thorn bush: touch 15, no hit points). */
		static int32 SafeDrops(FCtx& C)
		{
			for (const TCHAR* Script : { TEXT("mgold"), TEXT("lgold"), TEXT("gold200"), TEXT("sgold"), TEXT("1gold"), TEXT("sheart"), TEXT("heart"), TEXT("sfood") })
			{
				for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
				{
					const FDinkSprite& Dr = Pair.Value;
					if (!Dr.bActive || Dr.Script != FName(Script)) { continue; }
					bool bThorn = false;
					for (const TPair<int32, FDinkSprite>& O : C.D->GetSprites())
					{
						const FDinkSprite& T = O.Value;
						bThorn = bThorn || (O.Key != 1 && T.bActive && T.Screen == Dr.Screen && T.GetProp(TEXT("touch_damage")) > 0 && T.GetProp(TEXT("brain")) != 9
							&& T.GetProp(TEXT("brain")) != 10 && FMath::Max(FMath::Abs(T.X - Dr.X), FMath::Abs(T.Y - Dr.Y)) < 50.0);
					}
					if (!bThorn) { return Pair.Key; }
				}
			}
			return 0;
		}
		static int32 Drops(FCtx& C)
		{
			for (const TCHAR* Script : { TEXT("mgold"), TEXT("lgold"), TEXT("gold200"), TEXT("sgold"), TEXT("1gold"), TEXT("sheart"), TEXT("heart"), TEXT("sfood") })
			{
				if (const int32 Drop = C.SpriteWithScript(Script)) { return Drop; }
			}
			return 0;
		}

		/**
		 * One sweep of a monster screen for its loot (Feud: see BuildChapter4's comment), until gold reaches GoldTarget (and exp ExpTarget). Shared by chapters 4 and 11.
		 * Level-up menus that open during it are answered LevelUps.
		 */
		void AddFeud(const TCHAR* Name, int32 Screen, double X, double Y, int32 Expected, bool bPen, int32 GoldTarget, const TArray<FString>& LevelUps, int32 ExpTarget = 0)
		{
			Add(Name,
				[this, Screen, X, Y, Expected, bPen, GoldTarget, ExpTarget](FCtx& C)
				{
					if (C.Fact(TEXT("gold")) >= GoldTarget && C.Fact(TEXT("exp")) >= ExpTarget) { return; }
					// Hurt below 40 %: healed in Terris first (21 Nov 2026, A41's stream: a pen Bong of SCR_480 wore Dink down to 3 life and killed him).
					if (C.Fact(TEXT("life")) * 10 < C.Fact(TEXT("lifemax")) * 4 || (C.OnScreen(33) && C.Fact(TEXT("life")) < C.Fact(TEXT("lifemax"))))
					{
						C.P->Mark = -1; C.P->bSawDrop = false; C.P->LootSinceMs = -1.0; C.P->FeudSinceMs = -1.0;
						if (!C.OnScreen(33)) { C.Goto(33, 300, 250); return; }
						if (const int32 Healer = C.Placement(33, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
						return;
					}
					if (!C.OnScreen(Screen)) { C.P->Mark = -1; C.P->bSawDrop = false; C.P->LootSinceMs = -1.0; C.P->FeudSinceMs = -1.0; C.Goto(Screen, X, Y); return; }
					if (C.P->FeudSinceMs < 0.0) { C.P->FeudSinceMs = C.S->GetNowMs(); }
					const int32 Alive = C.Hostiles(Screen);
					if (C.P->Mark < 0 && Alive >= Expected) { C.P->Mark = Alive; } // all of them have run their main
					FFightOpts O;
					// Two of them: let them fight (they walk 170 px/s on diagonals, as fast as he does: nothing could be kited). The
					// survivor wanders (nobody has targeted Dink) and is shot only when the first fireball kills it (6 damage at least), else left.
					O.bNoStrike = Alive >= 2 && !bPen;
					O.StrikeMaxHp = bPen ? MAX_int32 : 6; // fenced in (low hardness, SCR_480): they cannot come out, he shoots them across the fence
					O.bWalkReach = bPen;
					O.WanderDist = Alive >= 2 ? 0.0 : 42.0;
					O.StandDist = 170.0;
					O.PaceFactor = Alive >= 2 ? 1.42 : 0.5; // a wanderer walks where it likes: it is not coming for him
					O.MinEdge = 14.0; // the survivor sits in a corner: the only lines at it start at a wall
					if (const int32 Drop = Drops(C))
					{
						C.P->bSawDrop = true;
                        if (C.P->LootSinceMs < 0.0)
                        {
                            C.P->LootSinceMs = C.S->GetNowMs();
                            if (bPen && Alive>0)
                            {
                                FString HostileFacts;
                                for(const auto& Pair:C.D->GetSprites())
                                {
                                    const auto& Enemy=Pair.Value;
                                    if(!Enemy.bActive||Enemy.Screen!=Screen||!(Enemy.Script.ToString().StartsWith(TEXT("en-"))||Enemy.GetProp(TEXT("brain"))==9))continue;
                                    HostileFacts+=FString::Printf(TEXT(" [id=%d script=%s xy=%.9g,%.9g hp=%d brain=%d nohit=%d target=%d]"),Pair.Key,*Enemy.Script.ToString(),double(Enemy.X),double(Enemy.Y),Enemy.GetProp(TEXT("hitpoints")),Enemy.GetProp(TEXT("brain")),Enemy.GetProp(TEXT("nohit")),Enemy.GetProp(TEXT("target")));
                                }
                                Test->AddInfo(FString::Printf(TEXT("FENCED_LOOT_DEFER screen=%d alive=%d life=%d hero=%.9g,%.9g pawn=%s drop=%d hostile%s"),Screen,Alive,C.Fact(TEXT("life")),double(C.D->GetDink().X),double(C.D->GetDink().Y),*C.Pawn->GetActorLocation().ToString(),Drop,*HostileFacts));
                            }
                        }
                        // A fenced survivor cannot wander outside the pen. Finish
                        // the existing real ranged fight before entering for loot.
                        if (!bPen || Alive==0)
                        {
                            O.bForceGoto = C.S->GetNowMs() - C.P->LootSinceMs > 10000.0;
                            const FDinkSprite* Loot = C.D->FindSprite(Drop);
                            O.bGoto = Loot != nullptr;
                            if (Loot)
                            {
                                O.GotoAt = FIntPoint(FMath::RoundToInt32(Loot->X), FMath::RoundToInt32(Loot->Y));
                                if (FVector2D::Distance(FVector2D(Loot->X, Loot->Y), FVector2D(C.D->GetDink().X, C.D->GetDink().Y)) < 30.0) { C.StandBy(Drop, 0, true); return; }
                            }
                        }
					}
					if (Alive == 0)
					{
						if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); } // nothing left to fear: he walks onto it (a teleport stands in)
						return;
					}
					C.KiteFight(NAME_None, 70, O);
				},
				[Screen, bPen, GoldTarget, ExpTarget](FCtx& C)
				{
					const bool bGold = C.Fact(TEXT("gold")) >= GoldTarget && C.Fact(TEXT("exp")) >= ExpTarget;
					// A fenced survivor with no line at it (21 Nov 2026, A25's stream: a Bong stood at y 16 in SCR_480's pen, against the top edge,
					// for 140 s) is left, with the loot by it, once nothing has been hurt for 20 s; the next round comes back for it.
					const bool bPenStall = bPen && C.OnScreen(Screen) && C.StalledMs(Screen) > 20000.0;
					// Fewer than the pair on the screen (21 Nov 2026: SCR_583's Boncd had not come back): no feud to wait for, the step is skipped.
					const bool bNoFeud = C.OnScreen(Screen) && C.P->Mark < 0 && C.P->FeudSinceMs >= 0.0 && C.S->GetNowMs() - C.P->FeudSinceMs > 6000.0;
					const bool bDone = bGold || (C.OnScreen(Screen) && C.P->Mark >= 0 && C.P->bSawDrop && C.Hostiles(Screen) < C.P->Mark && Drops(C) == 0 && (C.Hostiles(Screen) == 0 || (!bPen && C.MostHp(Screen) > 6)))
						|| (bPenStall && C.P->Mark >= 0 && C.Hostiles(Screen) < C.P->Mark) // its loot lies by it in the pen and stays there
						|| bNoFeud
						// Physical play layer on: a pickup lands at drawn contact, and loot that fell inside SCR_480's pen (food) cannot be reached
						// through the fence once both Bongs are dead (26 Nov 2026, world scale on, chapter 11 round 2: 467 s beside the pen). Left
						// after 30 s with nothing alive; the layer-off run picks such loot up by its 1997 touch box and is unchanged.
						|| (C.G->IsPhysicalPlayActive() && C.OnScreen(Screen) && C.Hostiles(Screen) == 0 && C.P->LootSinceMs >= 0.0 && C.S->GetNowMs() - C.P->LootSinceMs > 30000.0);
					// Target already met: nothing of the feud is waited on, so a base script idling in a plain wait on Dink's screen (the Terris
					// healer's main, s2-healp.c's wait(500) loop) does not hold the step (25 Nov 2026, world scale on: chapter 7's last duel hurt
					// Dink, so it ended beside the healer, and chapter 8's gold step, already at 150 of 110, waited on that loop for 240 s).
					if (bDone && C.Idle() && (!C.Busy() || (bGold && C.Quiet()))) { C.P->Mark = -1; C.P->FeudSinceMs = -1.0; return true; }
					return false;
				// "Get healed" four times: each menu takes its answer off the list, and a step can heal more than once (25 Nov 2026, world
				// scale on, chapter 11 round 2: the second heal found no answer, the menu's last line "Leave" was taken, the talk began again
				// and the step span on the healer's menu for 240 s).
				}, 240.0, [LevelUps]() { TArray<FString> A = LevelUps; for (int32 i = 0; i < 4; ++i) { A.Add(TEXT("Get healed")); } return A; }(), 0.001, true);
		}

		// Waits in Arturous's shop (nothing there to hurt him) at 8x time dilation: game time is what the respawn clock counts, and
		// nothing is fought meanwhile.
		void AddShopWait(const TCHAR* Name, double Seconds, int32 GoldTarget, int32 ExpTarget = 0)
		{
			Add(Name,
				[Seconds, GoldTarget, ExpTarget](FCtx& C)
				{
					if (C.Fact(TEXT("gold")) >= GoldTarget && C.Fact(TEXT("exp")) >= ExpTarget) { return; }
					if (C.P->WaitUntilMs < 0.0) { C.P->WaitUntilMs = C.S->GetNowMs() + Seconds * 1000.0; }
					if (!C.OnScreen(97)) { C.Goto(97, 300, 230); } // inside, clear of the door's warp
					C.Dilate(8.0f);
				},
				[GoldTarget, ExpTarget](FCtx& C)
				{
					if ((C.Fact(TEXT("gold")) >= GoldTarget && C.Fact(TEXT("exp")) >= ExpTarget) || C.S->GetNowMs() >= C.P->WaitUntilMs)
					{
						C.P->WaitUntilMs = -1.0;
						C.Dilate(1.0f);
						return true;
					}
					return false;
				}, Seconds + 30.0);
		}

		void BuildChapter4()
		{
			// 1000 for the bow (s3-st2p.c:45) and 60 for the healer before the goblins (1 gold per missing life, s2-healp.c:132), and 80 more
			// for chapter 8's elixirs (22 Nov 2026, A41: the route skips Jack in chapter 1, so this stream reaches chapter 8 only ~120 s after
			// chapter 4's last feud round and its feud screens are empty; a 5-minute wait there would bring the sanctuary goblins back too,
			// editor_type 6, and the last goblin's death would not spawn Mog, s3-gs.c:64-71).
			const int32 GoldTarget = 1140;
			const int32 GoldNeeded = 1060;
			// Dink is stronger now (strength 8) and the level-up menu is answered "Increase Attack" (probe_route.md 2.4).
			const TArray<FString> LevelUps = { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") };
			// en-bong.c and en-boncd.c main: each targets get_sprite_with_this_brain(9), the other monster of the screen, so the pair fights
			// itself from the first second (the old run saw the Bong hit the Boncd for 6 and 5) and nobody hunts Dink until he hits one of
			// them (`hit` re-targets the attacker). A player who stays out of it lets them fight, and a monster killed by another still runs
			// its `die` and drops its loot (en-bong.c:89 emake large). The screen's monsters come back 5 minutes after Dink leaves it.
			auto Feud = [this, LevelUps, GoldTarget](const TCHAR* Name, int32 Screen, double X, double Y, int32 Expected, bool bPen = false)
			{
				AddFeud(Name, Screen, X, Y, Expected, bPen, GoldTarget, LevelUps);
			};
			auto Wait = [this, GoldTarget](const TCHAR* Name, double Seconds)
			{
				AddShopWait(Name, Seconds, GoldTarget);
			};
			for (int32 Round = 1; Round <= 3; ++Round)
			{
				if (Round > 1)
				{
					Wait(*FString::Printf(TEXT("round %d: wait 5 minutes in the shop (8x), the screens' monsters come back (editor_type 6)"), Round), 302.0);
				}
				Feud(*FString::Printf(TEXT("round %d: SCR_583, Bong and Boncd fight, he waits, then takes the loot"), Round), 583, 570, 60, 2);
				Feud(*FString::Printf(TEXT("round %d: SCR_480, two Bongs"), Round), 480, 570, 60, 2, true);
				Feud(*FString::Printf(TEXT("round %d: SCR_632, two Bongs"), Round), 632, 60, 380, 2);
			}
			Add(TEXT("to Arturous's shop (SCR_097), gold counted"),
				[](FCtx& C) { if (!C.OnScreen(97)) { C.Goto(97, 300, 230); } },
				[GoldNeeded](FCtx& C) { return C.OnScreen(97) && C.Idle() && !C.Busy() && C.Fact(TEXT("gold")) >= GoldNeeded; }, 10.0, {}, 1.0);
		}

		// ---- Chapter 5: the bow (Act B steps 15, 16, 20): Arturous, arm it, the goblin gate guard ----
		void BuildChapter5()
		{
			Add(TEXT("buy the bow from Arturous (SCR_097, s3-st2p talk: \"Buy a Bow and some arrows for $1000\": gold >= 1000, a free slot)"),
				[](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("gold")); }
					if (!C.OnScreen(97)) { C.Goto(97, 300, 230); return; }
					if (const int32 Seller = C.SpriteWithScript(TEXT("s3-st2p"))) { C.StandBy(Seller, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Slot(TEXT("item-b1")) != 0 && C.P->Mark >= 1000 && C.Fact(TEXT("gold")) == C.P->Mark - 1000 && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Buy a Bow and some arrows for $1000") }, 4.0);
			Add(TEXT("arm the bow (inventory: item-b1; the guard checks the armed weapon, s3-gobg.c:80)"),
				[](FCtx& C) { C.G->ArmItemSlot(C.Slot(TEXT("item-b1"))); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedItem() == TEXT("item-b1"); }, 10.0);
			Add(TEXT("the goblin gate guard (SCR_712, s3-gobg talk: \"Ask the Goblin guard to let you in\": armed bow, &mayor 3, &gobpass 1)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(712)) { C.Goto(712, 250, 380); return; }
					if (const int32 Guard = C.SpriteWithScript(TEXT("s3-gobg"))) { C.StandBy(Guard, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("gobpass")) == 1 && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Ask the Goblin guard to let you in") }, 4.0);
		}

		// ---- Chapter 6: the goblin sanctuary (Act B steps 21, 22): four goblins one at a time, then Mog ----
		void BuildChapter6()
		{
			const TArray<FString> LevelUps = { TEXT("Increase Magic"), TEXT("Increase Magic"), TEXT("Increase Magic") };
			Add(TEXT("the healer in Terris (SCR_033, s2-healp talk: \"Get healed\": 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(33)) { C.Goto(33, 300, 250); return; }
					if (const int32 Healer = C.Placement(33, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); } // the bench the script is attached to
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true); // the healer's main loops on wait(500) for ever: Busy() is always true there
			// A goblin is pulled by one fireball (its `hit` makes only it hostile, s3-gh.c:32); the others walk about (brain 16) and hurt by touch.
			auto Pull = [this, LevelUps](const TCHAR* Name, int32 Index)
			{
				Add(Name,
					[Index](FCtx& C)
					{
						if (!C.OnScreen(680)) { C.Goto(680, 600, 385); return; } // the bottom strip, from the south gate (the west lane x 20-70 is a walled-off dead end)
						FFightOpts O;
						O.Pull = C.Placement(680, Index);
						O.bWanderers = true;
						O.PaceFactor = 1.42;
						O.FireLeadSec = 0.4;
						O.MinEdge = 20.0;
						O.PaceMarginSec = 0.5;
						O.bFlee = true;
						O.bContactSafeFlee = true;
						C.KiteFight(NAME_None, 70, O);
						},
						[Index](FCtx& C) { return C.OnScreen(680) && C.Placement(680, Index) == 0 && C.Idle() && !C.Busy(); }, 150.0, LevelUps, 0.001, true);
			};
			Pull(TEXT("goblin S680_P13 (s3-gh, 40 hp, 15 px/s): pulled by a fireball from the east end of the strip, killed (+150 exp, editor_type 6)"), 13);
			Add(TEXT("out of the sanctuary to the south gate (SCR_712): the other three goblins are still walking about"),
				[](FCtx& C) { if (!C.OnScreen(712)) { C.Goto(712, 250, 380); } },
				[](FCtx& C) { return C.OnScreen(712) && C.Idle() && !C.Busy(); }, 20.0, {}, 1.0);
			// The other three goblins and Mog are chapter 7 (BuildChapter7): the goblins cannot be kited in this corridor, they are fought with
			// `DuelFight` (reach boxes, healer trips between the fights).
		}

		/** The healer of Terris (SCR_033) between the sanctuary's fights. */
		void AddTerrisHeal(const TCHAR* Name)
		{
			Add(Name,
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(33)) { C.Goto(33, 300, 250); return; }
					if (const int32 Healer = C.Placement(33, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
		}
		/** One goblin of the sanctuary (SCR_680, placement Index) in melee; bLast: its death starts Mog. */
		void AddSanctuaryGoblin(const TCHAR* Name, int32 Index, bool bLast = false)
		{
			const TArray<FString> LevelUps = { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") };
			Add(Name,
				[Index, bLast](FCtx& C)
				{
					if (!C.OnScreen(680)) { C.Goto(680, 600, 385); return; }
					const int32 H = C.Placement(680, Index);
					const FDinkSprite* T = H ? C.D->FindSprite(H) : nullptr;
					if (!T) { return; }
					FDuelOpts O;
					O.CastFrom = 90.0;
					if (bLast) { O.AvoidX = 317.0; O.AvoidY = 301.0; O.AvoidR = 110.0; } // Mog appears there when this one dies (s3-mog.c:10)
					C.DuelFight(H, O);
				},
				[Index](FCtx& C) { return C.OnScreen(680) && C.Placement(680, Index) == 0 && C.Idle() && !C.Busy(); }, 150.0, LevelUps, 0.001, true);
		}

		// ---- Chapter 7: two of the other three goblins of the sanctuary one at a time in melee, with the healer between (Act B step 21) ----
		void BuildChapter7()
		{
			AddSanctuaryGoblin(TEXT("goblin S680_P14 (s3-gh, 40 hp)"), 14);
			AddTerrisHeal(TEXT("the healer in Terris (1 gold per missing life)"));
			AddSanctuaryGoblin(TEXT("goblin S680_P11 (s3-gs, 60 hp)"), 11);
			AddTerrisHeal(TEXT("the healer in Terris (1 gold per missing life)"));
			// A level-up can open there a moment later (21 Nov 2026, A40's stream: lraise at 900 exp after the heal): answered, and the chapter
			// ends only when nothing is in flight.
			Add(TEXT("nothing in flight (a late level-up answered)"), nullptr,
				[](FCtx& C)
				{
					const double Now = C.S->GetNowMs();
					if (C.P->WaitUntilMs < 0.0) { C.P->WaitUntilMs = Now + 2500.0; }
					const bool bOk = Now >= C.P->WaitUntilMs && C.Quiet();
					if (bOk) { C.P->WaitUntilMs = -1.0; }
					return bOk;
				}, 20.0,
				{ TEXT("Increase Attack"), TEXT("Increase Attack") }, 1.5);
			// Chapter 7 ends here, healed in Terris with nothing in flight: the last goblin's death starts Mog (s3-gs.c:71), his death the warp
			// to the Cast camp (s3-camp.c) and the camp walks Dink over the screen's edge into the ambush (s3-camps.c) in one scene, so no
			// later point before the knights is one a 1997 load resumes (load_game restarts the screen, dink.cpp:1308). Chapter 8 plays it.
		}

		// ---- Chapter 8: the last goblin (Act B step 21), Mog (22), the Cast camp (23), the ambush of the three Cast knights (24), the Mayor's scroll and the parade (25, &story 10) ----
		void BuildChapter8()
		{
			// The last goblin, Mog, the Cast camp and the ambush are one scene from the goblin's death to the knights' attack (see chapter 7).
			// Two elixirs first, at the Terris healer where chapter 7 ends (s2-healp: "Buy a bottle of elixer for $25", item-eli life +20):
			// the knights hit 7-12 a blow against Dink's 29 (strength 12, defense 0), and in A25's random stream two blows land together
			// (19 Nov 2026: four discovery runs lost the fight). 10 gold kept. Up to four (21 Nov 2026: A25's stream ends chapter 7 with
			// 128 gold; with two, both went in Mog's duel and Dink met the knights with none).
			// Gold for them first when chapter 7 ended poor (21 Nov 2026, A40's stream: 44 gold, one elixir, Mog won): chapter 4's feud
			// screens once, until 110 gold (skipped when it is already there).
			{
				const TArray<FString> FeudLevelUps = { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") };
				AddFeud(TEXT("gold for elixirs: SCR_632, two Bongs"), 632, 60, 380, 2, false, 110, FeudLevelUps);
				AddFeud(TEXT("gold for elixirs: SCR_480, two Bongs"), 480, 570, 60, 2, true, 110, FeudLevelUps);
				AddFeud(TEXT("gold for elixirs: SCR_583, Bong and Boncd fight, he waits, then takes the loot"), 583, 570, 60, 2, false, 110, FeudLevelUps);
			}
			AddElixirs(TEXT("up to four elixirs for Mog and the ambush (SCR_033 s2-healp, $25 each)"), 4, 10);
			AddSanctuaryGoblin(TEXT("goblin S680_P12 (s3-gs, 60 hp): the last, its death starts Mog (s3-gs.c:71)"), 12, true);
			Add(TEXT("Mog (s3-mog.c scene, en-gmog.c: 50 hp, defense 4, range 45, screenlock): the duel; his death is the warp to SCR_489 (&gobpass 5)"),
				[](FCtx& C)
				{
					if (C.OnScreen(489)) { return; }
					// Mog's `die` (en-gmog.c): freeze, two lines, fade_down, &gobpass 5, load_screen(489). Hands off from his death on: a
					// fireball cast in the frame of that load pulled Dink's sprite back onto 680 through SyncDinkFromActor before the
					// greybox moved the pawn, and the step waited 120 s on a screen the story had left (21 Nov 2026).
					if (C.Fact(TEXT("gobpass")) == 5 || C.Fact(TEXT("player_map")) == 489) { return; }
					if (const int32 Mog = C.SpriteWithScript(TEXT("en-gmog")))
					{
						if (const FDinkSprite* Dead = C.D->FindSprite(Mog); Dead && Dead->GetProp(TEXT("hitpoints")) < 1) { return; }
						// the elixirs bought at the start of the chapter: Mog's blow takes up to 18 (19 Nov 2026, A25's stream)
						if (C.DrinkAndRearm(19)) { return; }
						// Nearly dead Mog (20 hp or less, a fireball's worth): keep away and throw (KiteAndCast) instead of standing in his
						// touch (19 Nov 2026: Dink stood on the sanctuary's south edge with Mog at 10 hp and took his touch every 400 ms).
						if (const FDinkSprite* M = C.D->FindSprite(Mog); M && M->GetProp(TEXT("hitpoints")) <= 20 && C.Fact(TEXT("magic")) > 0)
						{
							if (C.D->GetInventory()->GetArmedMagic() != TEXT("item-fb")) { if (const int32 Fb = C.MagicSlot(TEXT("item-fb"))) { C.G->ArmMagicSlot(Fb); } }
							C.KiteAndCast(Mog);
							return;
						}
						FDuelOpts O;
						O.CastFrom = 90.0;
						C.DuelFight(Mog, O);
					}
				},
				[](FCtx& C) { return C.Fact(TEXT("gobpass")) == 5 && C.OnScreen(489); }, 150.0, { TEXT("Increase Attack") }, 0.001, true);
			Add(TEXT("the Cast camp (SCR_489, s3-camp.c: Dink frozen, scripted walk and fade_down; the move over the screen's edge to SCR_521)"), nullptr,
				[](FCtx& C) { return C.OnScreen(521); }, 120.0);
			Add(TEXT("the ambush begins (SCR_521, s3-camps.c: fade_up, the scripted walk, dialogue, screenlock, three knights s3-dorks, &mayor 3 -> 4)"),
				nullptr,
				[](FCtx& C)
				{
					const int32 Knight = C.SpriteWithScript(TEXT("s3-dorks"));
					const FDinkSprite* K = Knight ? C.D->FindSprite(Knight) : nullptr;
					return C.OnScreen(521) && C.Fact(TEXT("mayor")) == 4 && C.D->bScreenLocked && K && K->GetProp(TEXT("hitpoints")) > 0 && C.Idle();
				}, 120.0);
			// The knights have the original's 40 hit points since sp_script runs main at once (pitfall 53). Their blows hit every sprite in the box, each other
			// too: `SquadFight` never stands in a blow's box (dodging those under way, keeping out of the potential box of any that could start one) and waits
			// where they come together to swing, so they kill each other (and a punch or fireball from a safe cell finishes what is left).
			Add(TEXT("the three knights (s3-dorks: 40 hp, defense 6, strength 12, touch 5): SquadFight"),
				[](FCtx& C)
				{
					FSquadOpts O;
					O.CastFrom = 90.0;
					// 8 px from the blows' and touch boxes (was the default 3): in A25's random stream the knights' blows caught Dink five
					// times in 2.4 s at the 3 px margin (16 Nov 2026).
					O.Margin = 8.0;
					O.KiteBelow = 0.6;
					O.PathCheb = 70.0;
					// A stalled fight presses (13 Dec 2026, layer on: a knight that could not get at Dink in SCR_521's south-west corner kept the
					// step waiting for 69 s, nobody hurt, until the step timed out). 15 s: the longest stall of the layer-off fight that wins is
					// 11.6 s, so the layer-off run never presses.
					O.PressAfterSec = 15.0;
					// An elixir when one more blow (12) could kill, then the fists again.
					if (C.DrinkAndRearm(12)) { return; }
					C.SquadFight(O);
				},
				// 200 s (was 150; the layer-off fight takes 149 s and the layer-on one, twice the time, took 261 s before the press)
				[](FCtx& C) { return C.SpriteWithScript(TEXT("s3-dorks")) == 0 && !C.D->bScreenLocked && C.Idle(); }, 200.0, { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") }, 0.001, true);
			// The last knight's kill (exp 900, lraise) can open the level-up menu 50 ms after the fight's step is done, and with no answer here
			// the menu takes its last line, "Increase Magic" (bot tactics, no game rule). One strength short (29: item-b1.c's arrow is
			// power/100 * strength/5 = 25 against Seth's defense 25), chapter 20's arrows do nothing but the power shots and Dink dies to Seth.
			// First seen in the layer-on run (23 Nov 2026, PR #233, then answered there only); with the world scale on (25 Nov 2026) the
			// layer-off run meets the same timing, so the answer is given in both runs.
			Add(TEXT("the knights' loot (emake.large: gold lying where each fell; the screen is unlocked)"),
				[](FCtx& C) { if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); } },
				[](FCtx& C) { return Drops(C) == 0 && C.Idle() && !C.Busy(); }, 30.0, { TEXT("Increase Attack") }, 0.5);
			Add(TEXT("the Mayor in Hiram's Bookstore (SCR_067, s3-mayor talk at &mayor 4: \"Show him the scroll with the plans\": &mayor 5, the parade on SCR_586 (s3-tc.c): &story 10, &mayor 6)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(67) && C.Fact(TEXT("mayor")) == 4) { C.Goto(67, 360, 250); return; }
					if (const int32 Mayor = C.SpriteWithScript(TEXT("s3-mayor"))) { C.StandBy(Mayor, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("story")) == 10 && C.Fact(TEXT("mayor")) == 6 && C.Idle() && !C.Busy(); }, 150.0, { TEXT("Show him the scroll with the plans") }, 4.0);
			// Not at the parade: its crowd is made by s3-tc.c, and a load there (which restarts the screen, load_game, dink.cpp:1308)
			// would not make it again. Chapter 9 starts in Windemere at Pete's.
			Add(TEXT("to Blistering Pete's in Windemere (SCR_196), where chapter 9 begins"),
				[](FCtx& C) { if (!C.OnScreen(196)) { C.Goto(196, 300, 250); } },
				[](FCtx& C) { return C.OnScreen(196) && C.Quiet(); }, 20.0, {}, 1.0);
		}

		// ---- Chapter 9: Windemere (Act C of Docs/probe_route.md, steps 26-30): Pete's bomb, the two all-potion chests, the cracked rock ----
		void BuildChapter9()
		{
			Add(TEXT("Blistering Pete's (SCR_196, s4-st3p talk: \"See what's for sale\", \"Bomb - $20\": gold - 20, item-bom)"),
				[](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("gold")); }
					if (!C.OnScreen(196)) { C.Goto(196, 300, 250); return; }
					if (const int32 Pete = C.SpriteWithScript(TEXT("s4-st3p"))) { C.StandBy(Pete, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { const bool bOk = C.Slot(TEXT("item-bom")) != 0 && C.P->Mark >= 20 && C.Fact(TEXT("gold")) == C.P->Mark - 20 && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 60.0, { TEXT("See what's for sale"), TEXT("Bomb - $20") }, 4.0);
			// A chest of the enclosure (SCR_536): the fists' hit makes the potion (ch1-ap hit: make.apotion), standing on it raises magic, strength and defense by one.
			auto Chest = [this](int32 Index, double X, double Y)
			{
				Add(*FString::Printf(TEXT("the all-potion chest S536_P%02d (ch-ap hit: apotion appears; touch: magic, strength and defense +1)"), Index),
					[Index, X, Y](FCtx& C)
					{
						if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("strength")); }
						if (!C.OnScreen(536)) { C.Goto(536, X, Y); return; }
						if (const int32 Potion = C.SpriteWithScript(TEXT("apotion"))) { C.StandBy(Potion, 0, true); return; }
						if (C.Placement(536, Index)) { C.StandBy(C.Placement(536, Index), 12); C.G->PlayerAttack(); }
					},
					[](FCtx& C) { const bool bOk = C.P->Mark >= 0 && C.Fact(TEXT("strength")) >= C.P->Mark + 1 && C.Idle() && !C.SpriteWithScript(TEXT("apotion")); if (bOk) { C.P->Mark = -1; } return bOk; }, 40.0, {}, 1.0);
			};
			Chest(31, 179, 200);
			Chest(29, 433, 200);
			Add(TEXT("plant the bomb by the cracked rock (SCR_536 S536_P15 s4-rock, vision 1): arm item-bom, attack: dam-bom is spawned and the bomb leaves the inventory"),
				[](FCtx& C)
				{
					if (C.Slot(TEXT("item-bom")) == 0) { return; }
					if (!C.OnScreen(536)) { C.Goto(536, 413, 120); return; }
					const int32 Rock = C.SpriteWithScript(TEXT("s4-rock"));
					if (!Rock) { return; }
					if (C.D->GetInventory()->GetArmedItem() != TEXT("item-bom")) { C.G->ArmItemSlot(C.Slot(TEXT("item-bom"))); }
					C.StandBy(Rock, 20);
					C.G->PlayerAttack();
				},
				[](FCtx& C) { return C.Slot(TEXT("item-bom")) == 0 && C.Idle(); }, 30.0, {}, 1.0);
			Add(TEXT("walk away from the fuse (3 s): the explosion hits the rock (s4-rock hit, &missle_source dam-bomn): &s4-duck 1"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("s4-duck")) == 1) { return; }
					const int32 Rock = C.SpriteWithScript(TEXT("s4-rock"));
					const FDinkSprite* R = Rock ? C.D->FindSprite(Rock) : nullptr;
					if (R && FMath::Max(FMath::Abs(R->X - C.D->GetDink().X), FMath::Abs(R->Y - C.D->GetDink().Y)) < 90.0) { C.Goto(536, 413, 300); }
				},
				[](FCtx& C) { return C.Fact(TEXT("s4-duck")) == 1 && C.Idle(); }, 30.0, {}, 0.5);
			// Act C step 31: the 27 ducks (brain 3, s4-duck, 5 hp). The first hit makes `die` (the head flies off, the body runs on headless), the second `duckdie`:
			// external("make", "foodduck") (a food sprite), and when no brain-3 sprite is left spawn("s4-end"): &s4-duck 2, &story 11, the scene of Kelly and the guard
			// (s4-end.c, Dink frozen, about 25 s). Needs `external`/`spawn` to run their script at once (pitfall 56, fixed 7 Nov 2026 night): until then the last
			// `duckdie` was cut short by the removal of the duck's sprite and the scene never started.
			Add(TEXT("the 27 ducks of the enclosure (SCR_536, s4-duck: die, then duckdie each; the last one's duckdie reaches spawn(\"s4-end\")): &s4-duck 2, &story 11"),
				[](FCtx& C)
				{
					if (!C.OnScreen(536)) { C.Goto(536, 413, 300); return; }
					if (!C.Idle()) { return; }
					int32 Target = 0;
					double Best = 1e18;
					const FDinkSprite& Dk = C.D->GetDink();
					for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
					{
						const FDinkSprite& O = Pair.Value;
						if (Pair.Key != 1 && O.bActive && !O.bText && O.Screen == 536 && O.GetProp(TEXT("brain")) == 3)
						{
							const double Dist = FMath::Square(O.X - Dk.X) + FMath::Square(O.Y - Dk.Y);
							if (Dist < Best) { Best = Dist; Target = Pair.Key; }
						}
					}
					// Since the rock's hardness goes with it (s4-rock.c: sp_hard 1, draw_hard_map; pitfall 77), ducks wander out of the pen through the gap and
					// one can jitter against the screen's north-west corner: Dink holds his spot (4 px) instead of following it pixel by pixel.
					if (Target)
					{
						// A duck the walk cannot reach (A25's stream, 16 Nov 2026: two of the 27 stood where KiteAndPunch found no cell and the
						// step waited 600 s): after 20 s on the same duck with its hit points unchanged, stand by it and strike.
						const FDinkSprite* Tg = C.D->FindSprite(Target);
						const int32 Hp = Tg ? Tg->GetProp(TEXT("hitpoints")) : -1;
						const double NowMs = C.S->GetNowMs();
						if (Target != C.P->DuckTarget || Hp != C.P->DuckTargetHp)
						{
							C.P->DuckTarget = Target;
							C.P->DuckTargetHp = Hp;
							C.P->DuckTargetSinceMs = NowMs;
						}
						if (NowMs - C.P->DuckTargetSinceMs > 20000.0 && Tg)
						{
							if (NowMs - C.P->LastLogMs > 5000.0)
							{
								C.P->LastLogMs = NowMs;
								C.S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: duck %d out of reach at %.0f,%.0f hp %d brain %d: stand by it"), Target, Tg->X, Tg->Y, Hp, Tg->GetProp(TEXT("brain"))));
							}
							C.StandBy(Target, 22);
							// one blow at a time: a new attack every frame restarted the swing before its hit frame (19 Nov 2026)
							if (NowMs >= C.P->NextPunchMs && C.G->PlayerAttack()) { C.P->NextPunchMs = NowMs + 900.0; }
							return;
						}
						C.KiteAndPunch(Target, 30, true, 4);
						return;
					}
					// None left in the pen but the story is not done: a duck can be on another screen or have lost brain 3 before its
					// hit (16 Nov 2026, A25's stream: two of the 27 were never found). Go to any s4-duck still alive.
					for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
					{
						const FDinkSprite& O = Pair.Value;
						if (Pair.Key != 1 && O.bActive && !O.bText && O.Script == FName(TEXT("s4-duck")) && O.GetProp(TEXT("hitpoints")) > 0)
						{
							if (O.Screen > 0 && O.Screen != Dk.Screen) { C.Goto(O.Screen, O.X, O.Y); }
							else { C.KiteAndPunch(Pair.Key, 30, true, 4); }
							C.S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: stray duck %d on screen %d at %.0f,%.0f brain %d"), Pair.Key, O.Screen, O.X, O.Y, O.GetProp(TEXT("brain"))));
							return;
						}
					}
					// Nothing to hit and the story not done: say every sprite that ran s4-duck's main, every 10 s (a diagnosis for the probe log).
					if (C.S->GetNowMs() - C.P->LastLogMs > 10000.0)
					{
						C.P->LastLogMs = C.S->GetNowMs();
						FString Seen;
						for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
						{
							const FDinkSprite& O = Pair.Value;
							if (O.Script == FName(TEXT("s4-duck")) || O.GetProp(TEXT("brain")) == 3)
							{
								Seen += FString::Printf(TEXT(" [%d act %d scr %d %.0f,%.0f brain %d hp %d %s]"), Pair.Key, O.bActive ? 1 : 0, O.Screen, O.X, O.Y, O.GetProp(TEXT("brain")),
									O.GetProp(TEXT("hitpoints")), *O.Script.ToString());
							}
						}
						C.S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: no duck to hit; s4-duck %d story %d;%s"), C.Fact(TEXT("s4-duck")), C.Fact(TEXT("story")), *Seen));
					}
				},
				[](FCtx& C) { return C.Fact(TEXT("s4-duck")) == 2 && C.Fact(TEXT("story")) == 11 && C.Idle() && !C.Busy(); }, 700.0, {}, 0.001, true);
			// Chapter 10 starts at the healer of Windemere: the chapter ends there, not beside the duck pen's chests and the ducks' scene
			// (found while the legacy placement path still kept an opened chest's script; update_play_changes clears it, dink.cpp:5831).
			Add(TEXT("to the healer's house in Windemere (SCR_195), where chapter 10 begins"),
				[](FCtx& C) { if (!C.OnScreen(195)) { C.Goto(195, 300, 250); } },
				[](FCtx& C) { return C.OnScreen(195) && C.Quiet(); }, 20.0, {}, 1.0);
		}

		/** A permanent pickup (potion, heart) touched by standing on it, or a chest opened by a punch whose potion is then touched: Fact must rise by one. */
		void AddPickup(const TCHAR* Name, int32 Screen, double X, double Y, const TCHAR* Script, const TCHAR* Fact, int32 ChestIndex)
		{
			Add(Name,
				[=](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(Fact); }
					if (!C.OnScreen(Screen)) { C.Goto(Screen, X, Y); return; }
					if (const int32 Potion = C.SpriteWithScript(Script)) { C.StandBy(Potion, 0, true); return; }
					if (ChestIndex && C.Placement(Screen, ChestIndex)) { C.StandBy(C.Placement(Screen, ChestIndex), 12); C.G->PlayerAttack(); }
				},
				[=](FCtx& C) { const bool bOk = C.P->Mark >= 0 && C.Fact(Fact) >= C.P->Mark + 1 && C.Idle() && !C.SpriteWithScript(Script); if (bOk) { C.P->Mark = -1; } return bOk; }, 30.0, {}, 0.5);
		}

		// ---- Chapter 10 (test `ChAJoppa`, see the name rule in AGENTS.md): the rest of Windemere's errands and Joppa Isle (Acts C-D of Docs/probe_route.md, steps 28, 32-35) ----
		void BuildChapter10()
		{
			// Step 28: the healer of Windemere (SCR_195, s4-healp: "Get healed", 1 gold per missing life). Dink left the ducks at 15/29.
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			// Step 32 (optional): the three permanent pickups of the wilds and the sanctuary village: +1 strength (SCR_663 rpotion), +1 defense (SCR_603 bpotion),
			// +1 strength (SCR_742 chest box2-sp, whose potion is make.spotion = rpotion). A pickup is touched by standing on it; the chest is opened by a punch.
			auto Pickup = [this](const TCHAR* Name, int32 Screen, double X, double Y, const TCHAR* Script, const TCHAR* Fact, int32 ChestIndex)
			{
				AddPickup(Name, Screen, X, Y, Script, Fact, ChestIndex);
			};
			Pickup(TEXT("the strength potion of the Windemere wilds (SCR_663 S663_P06 rpotion: strength +1)"), 663, 352, 100, TEXT("rpotion"), TEXT("strength"), 0);
			Pickup(TEXT("the defense potion of the marshes (SCR_603 S603_P02 bpotion: defense +1)"), 603, 80, 300, TEXT("bpotion"), TEXT("defense"), 0);
			Pickup(TEXT("the chest of the sanctuary village (SCR_742 S742_P16 box2-sp: a punch, then the potion it makes: strength +1)"), 742, 460, 190, TEXT("rpotion"), TEXT("strength"), 16);
			// Step 33: Joppa. The route walks the tunnel (SCR_537 door -> 163 -> 259 -> 258 -> 257 -> 483 -> 451 -> 419); the probe teleports to SCR_419, whose base
			// script `s5-jops` says "Weird.  This town looks deserted." (&s5-jop 0 -> 1) after 900 ms. Needs &story > 10 (the stairs of SCR_163 only exist then).
			Add(TEXT("Joppa (SCR_419, s5-jops: &s5-jop 0 -> 1, \"Weird.  This town looks deserted.\")"),
				[](FCtx& C) { if (!C.OnScreen(419)) { C.Goto(419, 300, 300); } },
				[](FCtx& C) { return C.OnScreen(419) && C.Fact(TEXT("s5-jop")) == 1 && C.Idle(); }, 30.0, {}, 0.5);
			// Step 34: the basement (door S419_P02 -> SCR_228 -> stairs S228_P23 -> SCR_229, base `s5-base`: the hiding parents, `s5-guy` main, 12 s, Dink frozen): &s5-jop 2.
			Add(TEXT("the basement (SCR_229, s5-base creates s5-guy and s5-mom, the scene of the hiding parents): &s5-jop 1 -> 2"),
				[](FCtx& C) { if (!C.OnScreen(229) && C.Fact(TEXT("s5-jop")) == 1) { C.Goto(229, 466, 160); } },
				[](FCtx& C) { return C.OnScreen(229) && C.Fact(TEXT("s5-jop")) == 2 && C.Idle() && !C.Busy(); }, 90.0, {}, 0.5);
			// Step 35 (back up to SCR_419: s5-jops makes the family, s5-fguy's scene, the two dragons) is the first step of chapter 12 (BuildChapter12): once the
			// scene has run the dragons are alive and casting, so a chapter that ended there left no time for anything else. s5-jops does it again on every entry
			// while &s5-jop is 2. Chapter 11 (BuildChapter11) is the kit the dragons need: the fourth level-up on Attack, two all-potions, the longsword.
		}

		// ---- Chapter 11 (test `ChBKit`): the kit for the Joppa dragons (probe_route.md 2.4/2.5): gold, two all-potions, Pete's longsword ----
		void BuildChapter11()
		{
			// Strength at the dragons is 13 + 1 (the level-up of chapter 8, now Attack) + 2 (the two all-potions below) + 4 (the longsword armed, item-sw1.c:44).
			// 400 gold for the sword (s4-st3p.c:36-49); this run has 205. One round of chapter 4's Feud pays about 200, a second (after the 5-minute wait) the rest.
			const int32 GoldTarget = 480; // 400 + 3 elixirs of 25 + a little
			// And exp: the dragons' 800 must make level 5 (1600) for chapter 13. Since the cracked rock's hardness goes with it (chapter 9, pitfall 77) the
			// random stream here differs and two rounds paid the gold with only 440 exp (three: 680); the rounds go on until both are there, four at most.
			const int32 ExpTarget = 800;
			const TArray<FString> LevelUps = { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") };
			for (int32 Round = 1; Round <= 4; ++Round)
			{
				if (Round > 1)
				{
					AddShopWait(*FString::Printf(TEXT("round %d: wait 5 minutes in Arturous's shop (8x), the screens' monsters come back (editor_type 6)"), Round), 302.0, GoldTarget, ExpTarget);
				}
				AddFeud(*FString::Printf(TEXT("round %d: SCR_583, Bong and Boncd fight, he waits, then takes the loot"), Round), 583, 570, 60, 2, false, GoldTarget, LevelUps, ExpTarget);
				AddFeud(*FString::Printf(TEXT("round %d: SCR_480, two Bongs"), Round), 480, 570, 60, 2, true, GoldTarget, LevelUps, ExpTarget);
				AddFeud(*FString::Printf(TEXT("round %d: SCR_632, two Bongs"), Round), 632, 60, 380, 2, false, GoldTarget, LevelUps, ExpTarget);
			}
			// Route step 6/38 (probe_route.md 2.3): the all-potion chest of Murkwood (SCR_395 S395_P03 ch1-ap, with a flying pill bug beside it: touch 4) and the potion on the
			// south coast (SCR_750 S750_P02): +1 strength, defense and magic each.
			AddPickup(TEXT("the all-potion chest of Murkwood (SCR_395 S395_P03 ch1-ap: a punch, then the potion: strength, defense, magic +1)"), 395, 339, 262, TEXT("apotion"), TEXT("strength"), 3);
			AddPickup(TEXT("the all-potion of the south coast (SCR_750 S750_P02: strength, defense, magic +1)"), 750, 174, 250, TEXT("apotion"), TEXT("strength"), 0);
			Add(TEXT("Pete's (SCR_196, s4-st3p talk: \"See what's for sale\", \"Longsword - $400\": gold - 400, item-sw1)"),
				[](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("gold")); }
					if (!C.OnScreen(196)) { C.Goto(196, 300, 250); return; }
					if (const int32 Pete = C.SpriteWithScript(TEXT("s4-st3p"))) { C.StandBy(Pete, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { const bool bOk = C.Slot(TEXT("item-sw1")) != 0 && C.P->Mark >= 400 && C.Fact(TEXT("gold")) == C.P->Mark - 400 && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 60.0, { TEXT("See what's for sale"), TEXT("Longsword - $400") }, 4.0);
			// The dragons' harm cannot be dodged (20 - defense 5 = 15 a cast, 29 life): elixirs (Terris healer SCR_033, "Buy a bottle of elixer for $25", life +20) drunk in the fight.
			// Three at least; more when the rounds paid more (the Joppa dragons' casts are a lottery, pitfall 71: with the random stream of the rock's
			// hardness fix, three were not enough). Gold kept for the healer.
			AddElixirs(TEXT("elixirs from the Terris healer (SCR_033 s2-healp: \"Buy a bottle of elixer for $25\", three or more, up to six; 20 gold kept)"), 6, 20);
			Add(TEXT("arm the longsword (item-sw1 arm: strength +4, sp_distance 50, sp_range 40)"),
				[](FCtx& C) { if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("strength")); } C.G->ArmItemSlot(C.Slot(TEXT("item-sw1"))); },
				[](FCtx& C) { const bool bOk = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") && C.P->Mark >= 0 && C.Fact(TEXT("strength")) == C.P->Mark + 4 && C.Idle(); if (bOk) { C.P->Mark = -1; } return bOk; }, 10.0);
			// Jack (route step 13, moved here on 21 Nov 2026): since A41 he chases at the 1997 pace (create_sprite = add_sprite_dumb, timing 0), which a
			// level-2 Dink cannot kite in chapter 1; with the longsword (strength 20+) he is a duel. s2-jack: 50 hp, touch 10; die: &s2-aunt 4, +100 exp.
			Add(TEXT("Jack in Aunt Maria's house (SCR_036, s2-jack: 50 hp, touch 10 once hit): DuelFight with the longsword"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("s2-aunt")) >= 4) { return; }
					if (!C.OnScreen(36)) { C.Goto(36, 300, 230); return; }
					const int32 Jack = C.SpriteWithScript(TEXT("s2-jack"));
					if (!Jack) { return; }
					FDuelOpts O;
					O.bPull = false;
					O.Range = 40; // item-sw1: sp_range 40
					O.StageCheb = 60.0;
					C.DuelFight(Jack, O);
				},
				[](FCtx& C) { return (C.Fact(TEXT("s2-aunt")) >= 4 || (C.OnScreen(36) && C.SpriteWithScript(TEXT("s2-jack")) == 0)) && C.Fact(TEXT("life")) > 0 && C.Idle() && !C.Busy(); },
				150.0, { TEXT("Increase Attack"), TEXT("Increase Attack") }, 0.001, true);
			AddTerrisHeal(TEXT("the healer in Terris after Jack (1 gold per missing life)"));
		}

		// ---- Chapter 12 (test `ChCDragons`): the two dragons of Joppa (Act D step 36) and the epilogue (37, &story 12) ----
		void BuildChapter12()
		{
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			Add(TEXT("back to Joppa (SCR_419, s5-jops with &s5-jop 2: s5-fguy's scene, two dragons en-drag, screenlock): the fight can begin"),
				[](FCtx& C) { if (!C.OnScreen(419)) { C.Goto(419, 422, 264); } },
				[](FCtx& C)
				{
					int32 Dragons = 0;
					for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites()) { Dragons += (Pair.Value.bActive && Pair.Value.Script == FName(TEXT("en-drag"))) ? 1 : 0; }
					return C.OnScreen(419) && Dragons == 2 && C.D->bScreenLocked && C.Idle(); }, 120.0, {}, 0.5);
			Add(TEXT("the two dragons (en-drag: 80 hp, defense 8, touch 10, harm 20 by cast): DuelFight with the sword, family alive; the last death spawns s5-end: &story 12"),
				[](FCtx& C)
				{
					// The dragon in front of him until it is dead, then the other.
					int32 Target = C.P->Mark;
					const FDinkSprite* T = Target > 0 ? C.D->FindSprite(Target) : nullptr;
					// Physical play layer on: the other dragon walking into him (its drawn touch keeps him off the first) becomes the target
					// once it is much nearer (22 Nov 2026: a 30 s stalemate beside it, the first dragon at 3 hit points out of reach)
					bool bNearer = false;
					if (T && C.G->IsPhysicalPlayActive())
					{
						const FDinkSprite& Dk = C.D->GetDink();
						const double Mine = FMath::Max(FMath::Abs(T->X - Dk.X), FMath::Abs(T->Y - Dk.Y));
						for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
						{
							const FDinkSprite& O = Pair.Value;
							if (Pair.Key != Target && O.bActive && O.Script == FName(TEXT("en-drag")) && O.GetProp(TEXT("hitpoints")) > 0 &&
								FMath::Max(FMath::Abs(O.X - Dk.X), FMath::Abs(O.Y - Dk.Y)) + 50.0 < Mine) { bNearer = true; }
						}
					}
					if (!T || !T->bActive || T->GetProp(TEXT("hitpoints")) <= 0 || bNearer)
					{
						Target = 0;
						double Best = 1e18;
						const FDinkSprite& Dk = C.D->GetDink();
						for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
						{
							const FDinkSprite& O = Pair.Value;
							if (O.bActive && O.Script == FName(TEXT("en-drag")) && O.GetProp(TEXT("hitpoints")) > 0)
							{
								const double Dist = FMath::Square(O.X - Dk.X) + FMath::Square(O.Y - Dk.Y);
								if (Dist < Best) { Best = Dist; Target = Pair.Key; }
							}
						}
						C.P->Mark = Target;
					}
					if (!Target) { return; }
					// The harm cast (en-drag.c `attack`) hurts for 20 - defense wherever Dink stands (no range, no dodge), a dragon's first one the moment he first hits it
					// (`hit` targets him and its attack_wait is long past) and then every 3-8 s while he keeps hitting it (the target callback, 0.5-2 s, re-rolls 1 in 9 for
					// Dink): he drinks an elixir when one more cast would kill him (FCtx::DrinkAndKeepSword).
					if (C.DrinkAndKeepSword(20)) { return; }
					FDuelOpts O;
					O.bCaster = true;
					O.bPull = false;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					O.StageCheb = 40.0;
					C.DuelFight(Target, O);
				},
				[](FCtx& C) { const bool bOk = C.Fact(TEXT("story")) == 12 && C.Fact(TEXT("life")) > 0 && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 150.0, { TEXT("Increase Attack"), TEXT("I saved all of you, actually.") }, 0.001, true);
			Add(TEXT("the dragons' loot (emake.xlarge), and the level-up of the second 400 exp (level 5: Attack)"),
				[](FCtx& C) { if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); } },
				// (level 5 only when the exp is there: chapter 11's rounds may have paid less than 800, and the level-up then comes in the Darklands)
				[](FCtx& C) { return Drops(C) == 0 && (C.Fact(TEXT("level")) >= 5 || C.Fact(TEXT("exp")) < 1600) && C.Idle() && !C.Busy(); }, 40.0, { TEXT("Increase Attack") }, 0.5);
			// Not in Joppa's square: the family's scene and the dragons' gold are made by scripts (s5-end.c, emake), and a load there
			// (which restarts the screen, load_game, dink.cpp:1308) makes neither again, so the loot is taken here and chapter 13
			// starts at the castle gate.
			Add(TEXT("to the castle gate (SCR_402), where chapter 13 begins"),
				[](FCtx& C) { if (!C.OnScreen(402)) { C.Goto(402, 321, 300); } },
				[](FCtx& C) { return C.OnScreen(402) && C.Quiet(); }, 20.0, {}, 1.0);
		}

		// ---- Chapter 13 (test `ChDCastle`): after the dragons: their loot, the level-up, the castle guard, the King (&story 12 -> 13 -> 14), the dungeon's potions (Act D end, Act E steps 39-41) ----
		void BuildChapter13()
		{
			// The two dragons' death spots hold emake.xlarge (gold200 and the like); the second kill's 400 exp reach 1600 (100 * 4 * 4): level 5, the menu "YOU ARE NOW LEVEL 5".
			Add(TEXT("the castle gate (SCR_402, s2-ca-g talk at &story 12: \"Request an audience with King Daniel\": enter() -> SCR_102)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(402)) { C.Goto(402, 321, 300); return; }
					if (const int32 Guard = C.Placement(402, 5)) { C.StandBy(Guard, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.OnScreen(102) && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Request an audience with King Daniel") }, 4.0);
			Add(TEXT("the King (SCR_070, king.c talk at &story 12: the greeting sets 13, the menu: \"Offer to help Milder\": &story 14)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(70)) { C.Goto(70, 300, 260); return; }
					if (const int32 King = C.Placement(70, 3)) { C.StandBy(King, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("story")) == 14 && C.Idle() && !C.Busy(); }, 90.0, { TEXT("Offer to help Milder") }, 4.0);
			AddPickup(TEXT("the defense potion of the King's hall (SCR_070 S070_P22 bpotion: defense +1)"), 70, 110, 240, TEXT("bpotion"), TEXT("defense"), 0);
			AddPickup(TEXT("the magic chest of the castle's back rooms (SCR_069 S069_P02 ch1-mp: a punch, then the potion: magic +1)"), 69, 323, 255, TEXT("ppotion"), TEXT("magic"), 2);
			AddPickup(TEXT("the gold-heart chest (SCR_101 S101_P02 ch1-gh: a punch, then the heart: lifemax +10)"), 101, 320, 255, TEXT("gheart"), TEXT("lifemax"), 2);
			// Chapter 14 starts at the Edge: the chapter ends there, not beside the opened gold-heart chest of SCR_101 (found while the legacy
			// placement path still kept an opened chest's script; update_play_changes clears it, dink.cpp:5831).
			Add(TEXT("to the Edge of the World (SCR_243), where chapter 14 begins"),
				[](FCtx& C) { if (!C.OnScreen(243)) { C.Goto(243, 330, 160); } },
				[](FCtx& C) { return C.OnScreen(243) && C.Quiet(); }, 20.0, {}, 1.0);
		}

		// ---- Chapter 14 (test `ChEEdge`): the Edge of the World and the ancients' machine to the Darklands (Act E steps 42-45) ----
		void BuildChapter14()
		{
			AddPickup(TEXT("the defense potion at the Edge's entrance (SCR_243 S243_P01 bpotion: defense +1)"), 243, 330, 160, TEXT("bpotion"), TEXT("defense"), 0);
			AddPickup(TEXT("the strength potion on the way to the machine (SCR_248 S248_P03 rpotion: strength +1)"), 248, 250, 140, TEXT("rpotion"), TEXT("strength"), 0);
			Add(TEXT("the pit (SCR_243 S243_P13 s6-hole, there at &story > 13: touch: Dink falls, fade_down, &player_map = 182, load_screen)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(243)) { C.Goto(243, 470, 360); return; }
					// The pit's hardbox is 457-487 x 293-317 and its hardness stamp is solid (a wall of its own): touch -1 runs the script when Dink's point is within the
					// box plus 2 + the capsule's margin (4) = 323 from the south. A ring search (`Goto`) stood at 326 and never touched it; asking for the exact pixel does
					// (316 and 317 are refused, the capsule overlaps the stamp; 318 gets in and touches). UNVERIFIED: whether a walking Dink gets that close.
					if (C.SpriteWithScript(TEXT("s6-hole")))
					{
						const int32 Attempt = FMath::Max(C.P->Mark, 0);
						C.P->Mark = Attempt + 1;
						C.GB->GotoScreen(243, 472.0 - 20.0, 318.0 + (Attempt % 5));
						C.G->SyncDinkFromActor();
					}
				},
				[](FCtx& C) { const bool bOk = C.OnScreen(182) && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 30.0, {}, 0.5);
			Add(TEXT("the machine (SCR_253 s6-warp talk: \"Press the red button\": the spinner, fade_down, &player_map = 154, load_screen): the Darklands"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("player_map")) == 154) { return; } // arrived (the retry fires on the frame the scene ends)
					if (!C.OnScreen(253)) { C.Goto(253, 263, 395); return; }
					if (const int32 Machine = C.Placement(253, 6)) { C.StandBy(Machine, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.OnScreen(154) && C.D->GetDink().Screen == 154 && C.Idle() && !C.Busy() && C.Fact(TEXT("story")) == 14; }, 90.0, { TEXT("Press the red button") }, 4.0); // (player_map turns 154 before the script moves Dink and freezes him)
		}

		// ---- Chapter 15 (test `ChFDarklands`): the first Darklands room, SCR_156: the Bong, the Slayer and the Dragon (Act F step 47) ----
		void BuildChapter15()
		{
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			Add(TEXT("SCR_156 (s7-bong 40 hp, s7-slay 100 hp, s7-drag 80 hp with harm 30; screenlock): the dragon first (it casts at him half the time), then the slayer and the bong"),
				[](FCtx& C)
				{
					if (!C.OnScreen(156)) { C.Goto(156, 60, 250); return; }
					if (C.DrinkAndKeepSword(30)) { return; }
					int32 Target = 0;
					for (const TCHAR* Script : { TEXT("s7-drag"), TEXT("s7-slay"), TEXT("s7-bong") })
					{
						const int32 H = C.SpriteWithScript(Script);
						const FDinkSprite* T = H ? C.D->FindSprite(H) : nullptr;
						if (T && T->GetProp(TEXT("hitpoints")) > 0) { Target = H; break; }
					}
					// One that is at him first (21 Nov 2026, A40's stream: the dragon walked off east and the bong touched Dink, pinned on
					// the west edge, every 400 ms while he waited for the dragon).
					for (const TCHAR* Script : { TEXT("s7-slay"), TEXT("s7-bong") })
					{
						const int32 H = C.SpriteWithScript(Script);
						const FDinkSprite* T = H ? C.D->FindSprite(H) : nullptr;
						const FDinkSprite& Dk = C.D->GetDink();
						if (T && T->GetProp(TEXT("hitpoints")) > 0 && FMath::Max(FMath::Abs(T->X - Dk.X), FMath::Abs(T->Y - Dk.Y)) < 70.0) { Target = H; break; }
					}
					if (!Target) { return; }
					FDuelOpts O;
					O.bCaster = C.D->FindSprite(Target)->GetProp(TEXT("brain")) == 10;
					O.bPull = false;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					O.StageCheb = 60.0;
					C.DuelFight(Target, O);
				},
				[](FCtx& C) { return C.OnScreen(156) && C.SpriteWithScript(TEXT("s7-slay")) == 0 && C.SpriteWithScript(TEXT("s7-bong")) == 0 && !C.D->bScreenLocked && C.Fact(TEXT("life")) > 0 && C.Idle(); }, 150.0, { TEXT("Increase Attack") }, 0.001, true);
			// The room's loot is made by scripts (emake) and a load does not make it again: it is taken before the chapter ends.
			Add(TEXT("SCR_156's loot (emake: the gold, the heart and the food where the monsters fell)"),
				[](FCtx& C) { if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); } },
				// The kill's level-up can open after the fight's step is done (21 Nov 2026, A25's stream: level 5 came here, and with no answer
				// the menu took "Increase Magic"; one strength short, Seth's arrows did 0 against his defense 25 in chapter 20).
				[](FCtx& C) { return Drops(C) == 0 && C.Idle() && !C.Busy(); }, 30.0, { TEXT("Increase Attack") }, 0.5);
		}

		// ---- Chapter 16 (test `ChGSlayers`): SCR_157, the four Slayers and the gold heart (Act F step 48) ----
		void BuildChapter16()
		{
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			Add(TEXT("SCR_157: the four slayers (s7-slay 100 hp, defense 5, strength 20, range 45; screenlock): SquadFight with the sword"),
				[](FCtx& C)
				{
					if (!C.OnScreen(157)) { C.Goto(157, 60, 250); return; }
					// StallBreak as on the chapter 19 visits: with A25's hit-blood draws the last slayer wandered in the south-east corner
					// out of the squad's reach for the whole 200 s (16 Nov 2026).
					if (C.DrinkAndKeepSword(27) || C.StallBreak(C.D->GetDink().Screen)) { return; }
					FSquadOpts O;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					C.SquadFight(O);
				},
				[](FCtx& C) { return C.OnScreen(157) && C.SpriteWithScript(TEXT("s7-slay")) == 0 && !C.D->bScreenLocked && C.Fact(TEXT("life")) > 0 && C.Idle(); }, 200.0, { TEXT("Increase Attack") }, 0.001, true);
			// Their gold is made by a script (emake) and a load does not make it again: it is taken before the chapter ends.
			Add(TEXT("the slayers' loot (emake.xlarge x4) lying on SCR_157"),
				[](FCtx& C) { if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); } },
				[](FCtx& C) { return Drops(C) == 0 && C.Idle() && !C.Busy(); }, 40.0, {}, 0.5);
			// (The fight of chapter 16 can walk Dink over it: then it is taken already.)
		}

		// ---- Chapter 17 (test `ChHDucks`): the slayers' loot and gold heart, SCR_190's three duck-bugs and the full heart (Act F steps 48-49) ----
		void BuildChapter17()
		{
			Add(TEXT("the gold heart of the locked room (SCR_157 S157_P09 gheart: lifemax +10)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(157)) { C.Goto(157, 267, 215); return; }
					if (const int32 Heart = C.SpriteWithScript(TEXT("gheart"))) { C.StandBy(Heart, 0, true); }
				},
				[](FCtx& C) { return C.OnScreen(157) && !C.SpriteWithScript(TEXT("gheart")) && C.Idle(); }, 30.0, {}, 0.5);
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			Add(TEXT("SCR_190: the three duck-bugs (s7-duck 50 hp, no defense, touch 25; screenlock): SquadFight with the sword"),
				[](FCtx& C)
				{
					// Physical play layer on: 60,250 lies on the hardness band across the west of SCR_190 (y 240-257), and with the world scale on
					// the capsule (fewer pixels) fits a one-row slit inside it at y 249: Dink landed there and could only walk east and west for
					// 400 s (26 Nov 2026). He is set down south of the band, where the reference scale's teleport put him (68,260). Layer off: as before.
					if (!C.OnScreen(190)) { C.Goto(190, 60, C.G->IsPhysicalPlayActive() ? 262 : 250); return; }
					if (C.DrinkAndKeepSword(27)) { return; }
					FSquadOpts O;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					C.SquadFight(O);
				},
				[](FCtx& C) { return C.OnScreen(190) && C.Hostiles(190) == 0 && !C.D->bScreenLocked && C.Fact(TEXT("life")) > 0 && C.Idle(); }, 200.0, { TEXT("Increase Attack") }, 0.001, true);
			Add(TEXT("the ducks' loot and the full heart (SCR_190 S190_P10 heart: life = lifemax)"),
				[](FCtx& C) { if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); } },
				[](FCtx& C) { return Drops(C) == 0 && C.Idle() && !C.Busy(); }, 40.0, {}, 0.5);
		}

		// ---- Chapter 18 (test `ChISeth`): Milder and the start of the Seth fight (Act F steps 51-52; the fight is the stop, step 53) ----
		void BuildChapter18()
		{
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, { TEXT("Get healed") }, 0.5, true);
			// The route goes SCR_222 (barrels), SCR_254 (save machine, the hole S254_P04) -> SCR_085 -> east to SCR_086; the probe teleports to SCR_086.
			Add(TEXT("Milder (SCR_086 s7-mil talk at &story 14: \"Take his advice\", the dialogue, the explosion, Seth appears and gets s7-boss): the fight begins"),
				[](FCtx& C)
				{
					if (C.SpriteWithScript(TEXT("s7-boss"))) { return; } // Seth is there: a second talk would only say "Milder, wake up!"
					if (!C.OnScreen(86)) { C.Goto(86, 250, 300); return; }
					if (const int32 Milder = C.SpriteWithScript(TEXT("s7-mil"))) { C.StandBy(Milder, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.OnScreen(86) && C.SpriteWithScript(TEXT("s7-boss")) != 0 && C.Idle() && !C.Busy(); }, 120.0, { TEXT("Take his advice") }, 4.0);
			// The chapter ends with Seth there (his first bomb on its way). The sword cannot win (defense 25: 0.5 net a swing); chapter 19 (BuildChapter19) walks out, gets
			// the kit (strength 26 without the sword, bow lore, eleven elixirs) and arms the bow (UDinkGameplay's bow: activate_bow, process_bow); chapter 20 talks to Milder
			// again (his `main` sets &fighting 0 on every load of SCR_086) and fights Seth with arrows (FCtx::BowDuel).
			// Not where this chapter's last step leaves him: Seth is made by Milder's scene (s7-mil.c, s7-boss) and a load makes him again only through that talk, as chapter 20 does. A load restarts the screen (load_game, dink.cpp:1308).
			Add(TEXT("out of the Darklands to SCR_209, where chapter 19 begins"),
				[](FCtx& C) { if (!C.OnScreen(209)) { C.Goto(209, 540, 340); } },
				[](FCtx& C) { return C.OnScreen(209) && C.Quiet(); }, 20.0, {}, 1.0);
		}

		// ---- Shared by chapters 19 and 20 ----

		/** The healer of Windemere (SCR_195 s4-healp: "Get healed", 1 gold per missing life); skipped at full life. Extra answers for a level-up menu that opens meanwhile. */
		void AddWindemereHealer(const TArray<FString>& Extra = {})
		{
			TArray<FString> Answers = { TEXT("Get healed") };
			Answers.Append(Extra);
			Add(TEXT("the healer in Windemere (SCR_195 s4-healp, 1 gold per missing life)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
					if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax")) && C.Idle(); }, 60.0, Answers, 0.5, true);
		}


		/** Elixirs (item-eli, life +20) from the Terris healer (SCR_033 s2-healp: "Buy a bottle of elixer for $25") until Dink holds Count, or gold would fall below Keep. */
		void AddElixirs(const TCHAR* Name, int32 Count, int32 Keep, const TArray<FString>& Extra = {})
		{
			TArray<FString> Answers;
			for (int32 i = 0; i < Count; ++i) { Answers.Add(TEXT("Buy a bottle of elixer for $25")); }
			Answers.Append(Extra);
			Add(Name,
				[Count, Keep](FCtx& C)
				{
					if (C.CountItem(TEXT("item-eli")) >= Count || C.Fact(TEXT("gold")) < Keep + 25) { return; }
					if (!C.OnScreen(33)) { C.Goto(33, 300, 250); return; }
					if (const int32 Healer = C.Placement(33, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
				},
				[Count, Keep](FCtx& C) { return (C.CountItem(TEXT("item-eli")) >= Count || C.Fact(TEXT("gold")) < Keep + 25) && C.Idle(); }, 90.0, Answers, 0.5, true); // the healer's main loops on wait: a fight step (pitfall 43)
		}

		/**
		 * A pit whose `touch` (touch_damage -1) drops Dink into a room below (s1-hole3, s6-hole2: freeze, a 2 s fall, load_screen). The pit's hardbox
		 * is stamped into the hardness, so the capsule stops short of the touch box (pitfall 70): the probe asks for exact pixels below it, as chapter 14 does.
		 */
		void AddPit(const TCHAR* Name, int32 Screen, int32 Index, int32 X, int32 Y, int32 Room, const TArray<FString>& Answers)
		{
			Add(Name,
				[Screen, Index, X, Y, Room](FCtx& C)
				{
					if (C.Fact(TEXT("player_map")) == Room) { return; }
					if (!C.OnScreen(Screen)) { C.P->Mark = -1; C.Goto(Screen, X, Y + 20); return; }
					const int32 Attempt = FMath::Max(C.P->Mark, 0);
					C.P->Mark = Attempt + 1;
					C.GB->GotoScreen(Screen, X - 20.0, Y + (Attempt % 6));
					C.G->SyncDinkFromActor();
				},
				[Room](FCtx& C) { const bool bOk = C.OnScreen(Room) && C.D->GetDink().Screen == Room && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 30.0, Answers, 0.3);
		}

		/** Every pickup and drop lying on Screen (Scripts), touched one after the other. */
		void AddCollect(const TCHAR* Name, int32 Screen, TArray<FString> Scripts, const TArray<FString>& Answers)
		{
			Add(Name,
				[Screen, Scripts](FCtx& C)
				{
					if (!C.OnScreen(Screen)) { return; }
					for (const FString& Script : Scripts)
					{
						if (const int32 H = C.SpriteWithScript(*Script)) { C.StandBy(H, 0, true); return; }
					}
					if (const int32 Drop = Drops(C)) { C.StandBy(Drop, 0, true); }
				},
				[Screen, Scripts](FCtx& C)
				{
					bool bLeft = Drops(C) != 0;
					for (const FString& Script : Scripts) { bLeft |= C.SpriteWithScript(*Script) != 0; }
					return C.OnScreen(Screen) && !bLeft && C.Idle() && !C.Busy();
				}, 60.0, Answers, 0.5);
		}

		/**
		 * A barrel or chest hit from one side (Dink at engine X/Y of Screen facing Dir, a blow) until its script has run, then the potion it made (Script, raising
		 * Fact by one) picked up; also every placed sprite with that script on Screen. An elixir when one more Darklands harm (30 - defense) would kill.
		 * Guard: a monster with that script nearer than GuardClear px to X/Y is first led away (Dink waits at LureX/LureY until it has followed him).
		 */
		void AddHitAndPickup(const TCHAR* Name, int32 Screen, int32 Index, double X, double Y, int32 Dir, const TCHAR* Script, const TCHAR* Fact, const TArray<FString>& Answers,
			const TCHAR* Guard = nullptr, double LureX = 0.0, double LureY = 0.0, double GuardClear = 0.0)
		{
			const FName GuardName(Guard ? Guard : TEXT(""));
			Add(Name,
				[=](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(Fact); C.P->Swings = 0; }
					if (!C.OnScreen(Screen)) { C.Goto(Screen, Guard ? LureX : X, Guard ? LureY : Y); return; }
					if (C.DrinkAndKeepSword(30)) { return; }
					if (Guard)
					{
						bool bNear = false;
						for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
						{
							const FDinkSprite& O = Pair.Value;
							bNear |= O.bActive && O.Screen == Screen && O.Script == GuardName && FMath::Max(FMath::Abs(O.X - X), FMath::Abs(O.Y - Y)) < GuardClear;
						}
						if (bNear) { C.Goto(Screen, LureX, LureY); return; }
					}
					const int32 Box = C.Placement(Screen, Index);
					const FDinkSprite* B = Box ? C.D->FindSprite(Box) : nullptr;
					const FDinkPlacementInfo* P = C.G->GetData().FindPlacement(FDinkOriginId(Screen, Index));
					if (B && P && B->bActive && B->Script == P->Script)
					{
						// A container fitted to its drawn mesh (a collision_fit barrel) is hit where the sword reaches the mesh in cm, also with the
						// layer off (UsesAuthoredGeometry). The 1997 spot is farther from it in cm in the enlarged world (25 Nov 2026, chapter 19: SCR_209's
						// food barrel 26 px = 2.5 m away, ten blows into the air): after each blow that did not land, a pixel nearer (at most 20).
						const int32 Near = FMath::Min(FMath::Max(C.P->Swings - 1, 0), 20);
						const double Sx = X + (Dir == 6 ? Near : Dir == 4 ? -Near : 0), Sy = Y + (Dir == 2 ? Near : Dir == 8 ? -Near : 0);
						++C.P->Swings;
						C.GB->GotoScreen(Screen, Sx - 20.0, Sy);
						C.G->SyncDinkFromActor();
						C.Face(Screen, Sx, Sy, Dir);
						C.G->PlayerAttack();
						return;
					}
					if (const int32 Potion = C.SpriteWithScript(Script)) { C.StandBy(Potion, 0, true); }
				},
				[=](FCtx& C)
				{
					const FDinkPlacementInfo* P = C.G->GetData().FindPlacement(FDinkOriginId(Screen, Index));
					const int32 Box = C.Placement(Screen, Index);
					const FDinkSprite* B = Box ? C.D->FindSprite(Box) : nullptr;
					const bool bHit = !(B && P && B->bActive && B->Script == P->Script);
					const bool bOk = C.P->Mark >= 0 && bHit && C.Fact(Fact) >= C.P->Mark + 1 && !C.SpriteWithScript(Script) && C.Idle();
					if (bOk) { C.P->Mark = -1; }
					return bOk;
				}, 40.0, Answers, 0.5, true);
		}

		/** The sprites with these scripts on Screen picked up one after the other (teleported onto, as StandBy does); Dink arrives at engine X/Y. An elixir when one more Darklands harm would kill. */
		void AddTake(const TCHAR* Name, int32 Screen, double X, double Y, TArray<FString> Scripts, const TArray<FString>& Answers)
		{
			Add(Name,
				[=](FCtx& C)
				{
					if (!C.OnScreen(Screen)) { C.Goto(Screen, X, Y); return; }
					if (C.DrinkAndKeepSword(30)) { return; }
					for (const FString& Script : Scripts)
					{
						if (const int32 H = C.SpriteWithScript(*Script)) { C.StandBy(H, 0, true); return; }
					}
				},
				[=](FCtx& C)
				{
					bool bLeft = false;
					for (const FString& Script : Scripts) { bLeft |= C.SpriteWithScript(*Script) != 0; }
					return C.OnScreen(Screen) && !bLeft && C.Fact(TEXT("life")) > 0 && C.Idle() && !C.Busy();
				}, 60.0, Answers, 0.5, true);
		}

		/** Waits at the Windemere healer (nothing there to hurt him) at 8x until the Darklands rooms are back (editor_type 6: 5 minutes after Dink last left them). */
		/** The Darklands visits of chapter 19 are skipped only when the gold is there AND Dink has reached this level: its level-up (on Attack) takes
		 *  strength from 29 to 30, and item-b1's arrow does (power / 100) * (strength / 5) (item-b1.c:70-89), so 30 is what makes Seth's 300 hp
		 *  fall to the elixirs Dink can carry. Since A45 (16 Nov 2026) Dink comes to chapter 19 with the gold already, and without the level-up
		 *  of these fights he lost to Seth with all eleven elixirs drunk. */
		static constexpr int32 DarklandsMinLevel = 6;
		static bool DarklandsDone(FCtx& C, int32 GoldTarget)
		{
			return C.Fact(TEXT("gold")) >= GoldTarget && C.Fact(TEXT("level")) >= DarklandsMinLevel;
		}

		void AddRespawnWait(const TCHAR* Name, int32 GoldTarget, const TArray<FString>& Answers)
		{
			auto Due = [](FCtx& C) -> int64
			{
				int64 Last = 0;
				if (const UDinkWorldStateSubsystem* W = C.World->GetGameInstance()->GetSubsystem<UDinkWorldStateSubsystem>())
				{
					for (const FDinkScreenExitTime& E : W->ExportScreenExitTimes())
					{
						if (E.Screen == 156 || E.Screen == 157 || E.Screen == 190) { Last = FMath::Max(Last, E.ExitedAtMs); }
					}
				}
				return Last + 300000 + 2000;
			};
			auto Now = [](FCtx& C) -> int64
			{
				const UDinkWorldStateSubsystem* W = C.World->GetGameInstance()->GetSubsystem<UDinkWorldStateSubsystem>();
				return W ? W->GetGameTimeMs() : 0;
			};
			Add(Name,
				[GoldTarget, Due, Now](FCtx& C)
				{
					if (DarklandsDone(C, GoldTarget) || Now(C) >= Due(C)) { C.Dilate(1.0f); return; }
					if (!C.OnScreen(195)) { C.Goto(195, 300, 250); }
					C.Dilate(8.0f);
				},
				[GoldTarget, Due, Now](FCtx& C)
				{
					if (DarklandsDone(C, GoldTarget) || Now(C) >= Due(C)) { C.Dilate(1.0f); return C.Idle(); }
					return false;
				}, 400.0, Answers, 1.0, true);
		}

		/** One visit of the three Darklands rooms (chapters 15-17's fights and their loot), skipped once gold reaches GoldTarget and Dink has
		 *  DarklandsMinLevel. */
		void AddDarklandsVisit(int32 Visit, int32 GoldTarget, const TArray<FString>& LevelUps)
		{
			auto Rich = [GoldTarget](FCtx& C) { return DarklandsDone(C, GoldTarget); };
			auto Heal = [this, Rich, LevelUps](int32 Room)
			{
				TArray<FString> Answers = { TEXT("Get healed") };
				Answers.Append(LevelUps);
				Add(*FString::Printf(TEXT("before SCR_%03d: the healer in Windemere (SCR_195 s4-healp)"), Room),
					[Rich](FCtx& C)
					{
						if (Rich(C) || C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) { return; }
						if (!C.OnScreen(195)) { C.Goto(195, 300, 250); return; }
						if (const int32 Healer = C.Placement(195, 19)) { C.StandSouthOf(Healer, 6); C.S->TryTalk(C.Pawn); }
					},
					[Rich](FCtx& C) { return (Rich(C) || C.Fact(TEXT("life")) >= C.Fact(TEXT("lifemax"))) && C.Idle(); }, 60.0, Answers, 0.5, true);
			};
			auto Loot = [this, Rich, LevelUps](int32 Room)
			{
				Add(*FString::Printf(TEXT("the loot of SCR_%03d"), Room),
					// a drop by a thorn bush is left there (21 Nov 2026, A25's stream: the slayer's gold200 fell by SCR_156's thorn, touch 15,
					// and Dink stood on it until he was dead)
					[Rich, Room](FCtx& C) { if (!Rich(C) || C.OnScreen(Room)) { if (const int32 Drop = SafeDrops(C)) { C.StandBy(Drop, 0, true); } } },
					// Skipped once rich, as the visit is: Dink then never entered the room, and a script left busy elsewhere (the Windemere
					// healer's talk loops on wait) must not hold the step (seen 16 Nov 2026 after A45 moved the gold earned before chapter 19).
					[Rich, Room](FCtx& C) { return (Rich(C) && C.Idle()) || ((!C.OnScreen(Room) || SafeDrops(C) == 0) && C.Idle() && !C.Busy()); }, 40.0, LevelUps, 0.5);
			};
			Heal(156);
			Add(*FString::Printf(TEXT("visit %d: SCR_156 (s7-bong, s7-slay, s7-drag; screenlock): DuelFight with the sword, the dragon first"), Visit),
				[Rich](FCtx& C)
				{
					if (!C.OnScreen(156)) { if (!Rich(C)) { C.Goto(156, 60, 250); } return; }
					if (C.DrinkAndKeepSword(30)) { return; }
					int32 Target = 0;
					for (const TCHAR* Script : { TEXT("s7-drag"), TEXT("s7-slay"), TEXT("s7-bong") })
					{
						const int32 H = C.SpriteWithScript(Script);
						const FDinkSprite* T = H ? C.D->FindSprite(H) : nullptr;
						if (T && T->GetProp(TEXT("hitpoints")) > 0) { Target = H; break; }
					}
					// One that is at him first (21 Nov 2026, A40's stream: the dragon walked off east and the bong touched Dink, pinned on
					// the west edge, every 400 ms while he waited for the dragon).
					for (const TCHAR* Script : { TEXT("s7-slay"), TEXT("s7-bong") })
					{
						const int32 H = C.SpriteWithScript(Script);
						const FDinkSprite* T = H ? C.D->FindSprite(H) : nullptr;
						const FDinkSprite& Dk = C.D->GetDink();
						if (T && T->GetProp(TEXT("hitpoints")) > 0 && FMath::Max(FMath::Abs(T->X - Dk.X), FMath::Abs(T->Y - Dk.Y)) < 70.0) { Target = H; break; }
					}
					if (!Target) { return; }
					FDuelOpts O;
					O.bCaster = C.D->FindSprite(Target)->GetProp(TEXT("brain")) == 10;
					O.bPull = false;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					O.StageCheb = 60.0;
					C.DuelFight(Target, O);
				},
				[Rich](FCtx& C)
				{
					if (!C.OnScreen(156)) { return Rich(C) && C.Idle(); }
					return C.SpriteWithScript(TEXT("s7-slay")) == 0 && C.SpriteWithScript(TEXT("s7-bong")) == 0 && C.SpriteWithScript(TEXT("s7-drag")) == 0 && !C.D->bScreenLocked && C.Fact(TEXT("life")) > 0 && C.Idle();
				}, 150.0, LevelUps, 0.001, true);
			Loot(156);
			Heal(157);
			Add(*FString::Printf(TEXT("visit %d: SCR_157, the four slayers (screenlock): SquadFight with the sword"), Visit),
				[Rich](FCtx& C)
				{
					if (!C.OnScreen(157)) { if (!Rich(C)) { C.Goto(157, 60, 250); } return; }
					if (C.DrinkAndKeepSword(27) || C.StallBreak(C.D->GetDink().Screen)) { return; }
					FSquadOpts O;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					C.SquadFight(O);
				},
				[Rich](FCtx& C)
				{
					if (!C.OnScreen(157)) { return Rich(C) && C.Idle(); }
					return C.SpriteWithScript(TEXT("s7-slay")) == 0 && !C.D->bScreenLocked && C.Fact(TEXT("life")) > 0 && C.Idle();
				}, 200.0, LevelUps, 0.001, true);
			Loot(157);
			Heal(190);
			Add(*FString::Printf(TEXT("visit %d: SCR_190, the three duck-bugs (screenlock): SquadFight with the sword"), Visit),
				[Rich](FCtx& C)
				{
					if (!C.OnScreen(190)) { if (!Rich(C)) { C.Goto(190, 60, 250); } return; }
					if (C.DrinkAndKeepSword(27) || C.StallBreak(C.D->GetDink().Screen)) { return; }
					FSquadOpts O;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					C.SquadFight(O);
				},
				[Rich](FCtx& C)
				{
					if (!C.OnScreen(190)) { return Rich(C) && C.Idle(); }
					return C.Hostiles(190) == 0 && !C.D->bScreenLocked && C.Fact(TEXT("life")) > 0 && C.Idle();
				}, 200.0, LevelUps, 0.001, true);
			Loot(190);
		}

		// ---- Chapter 19 (test `ChJBowLore`): the kit for Seth (probe_route.md 2.6, kit A: b1 + bow lore at strength about 25), Act E step 38 ----
		void BuildChapter19()
		{
			// Chapter 18 ends with Seth on SCR_086 (s7-mil.c talk made him); Dink walks out: Milder's `main` sets &fighting 0 on every load of the screen and his
			// talk makes Seth again (chapter 20). The kit: item-b1 has no bonus and the longsword's +4 goes with it (item-sw1.c `disarm`), so the 22 of chapter 18 are
			// 18 at the bow: (500 / 100) * (18 / 5) = 15, tripled 45: 8.6 a power shot against defense 25, 300 hp in about 104 arrows. At 25, (25 / 5) * 5 = 25 and 75:
			// 31 a power shot, about 29 arrows. +7: six potions on the Edge plateau and the pit rooms below it (probe_route.md 2.3, last row: "not used" there; no
			// golem fight is needed for these), and the level-up of 2500 exp (level 6, Attack) the Darklands rooms bring.
			// Gold: 847 now; bow lore 1500 (s3-bowl.c:38), and about ten elixirs for Seth (his harm is 30 - defense 7 = 23, every 2-6 s half the time).
			const int32 Elixirs = 11; // every free item slot (16 less the fists, the pig's feed, the nut, the bow and the longsword)
			const int32 GoldTarget = 1500 + 25 * Elixirs + 40;
			const TArray<FString> LevelUps = { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") };
			AddWindemereHealer(LevelUps);
			AddElixirs(TEXT("three elixirs for the fights of this chapter (SCR_033 s2-healp, $25 each)"), 3, 0, LevelUps);
			// The Edge plateau (walk group of SCR_144: the pit of SCR_243 leads there, chapter 14).
			AddPickup(TEXT("the strength potion of SCR_214 (S214_P02 rpotion: strength +1)"), 214, 123, 322, TEXT("rpotion"), TEXT("strength"), 0);
			AddPickup(TEXT("the chest of SCR_184 (S184_P02 ch1-sp: a blow, then make.rpotion: strength +1)"), 184, 200, 120, TEXT("rpotion"), TEXT("strength"), 2);
			// SCR_209: two en-stg golems (brain 9, target Dink from `main`, 30 px/s, strength 35, defense 18) walk towards him; the hole first, while they are far.
			AddPit(TEXT("the hole of SCR_209 (S209_P04 s1-hole3: touch, a 2 s fall, &player_map 198)"), 209, 4, 283, 297, 198, LevelUps);
			AddPickup(TEXT("the two strength potions of the room below (SCR_198 S198_P20/P21 rpotion: strength +2)"), 198, 300, 300, TEXT("rpotion"), TEXT("strength"), 0);
			// The chest of SCR_209's east side, in and out.
			Add(TEXT("the chest of SCR_209's east side (S209_P05 ch1-sp: a blow, then make.rpotion: strength +1)"),
				[](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("strength")); }
					if (!C.OnScreen(209)) { C.Goto(209, 540, 340); return; }
					for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
					{
						if (Pair.Value.bActive && Pair.Value.Script == FName(TEXT("rpotion")) && !Pair.Value.Origin.IsValid()) { C.StandBy(Pair.Key, 0, true); return; }
					}
					const int32 Chest = C.Placement(209, 5);
					const FDinkSprite* Ch = Chest ? C.D->FindSprite(Chest) : nullptr;
					if (Ch && Ch->Script == FName(TEXT("ch1-sp"))) { C.StandBy(Chest, 12); C.G->PlayerAttack(); }
				},
				[](FCtx& C)
				{
					bool bMade = false;
					for (const TPair<int32, FDinkSprite>& Pair : C.D->GetSprites())
					{
						bMade |= Pair.Value.bActive && Pair.Value.Script == FName(TEXT("rpotion")) && !Pair.Value.Origin.IsValid();
					}
					const bool bOk = C.P->Mark >= 0 && C.Fact(TEXT("strength")) >= C.P->Mark + 1 && !bMade && C.Idle();
					if (bOk) { C.P->Mark = -1; }
					return bOk;
				}, 30.0, LevelUps, 0.5, true);
			// The potion S209_P10 lies behind the food barrel S209_P13, in a pocket of low hardness: the barrel's `hit` makes it flat and soft (bar-f1.c: editor_type 3,
			// sp_hard 1, draw_hard_sprite), and the greybox's collision follows since pitfall 77 was fixed (UDinkGameplay::DrawHardSprite).
			// The golem S209_P16 starts beside the barrel in the same walkable pocket (x 399-446 below y 225, then the strip at y 175-200 to the east
			// edge): Dink waits at the strip's west end until it has followed him out (30 px/s), then hits the barrel and takes the potion.
			// "Out" is 80 px from the barrel: at 100 the golem on the strip (y 188, 92 px above the barrel) counted as near until it was
			// within about 56 px of Dink, its touch reach, and a chain whose golem walked a little faster touched him to death there.
			AddHitAndPickup(TEXT("the food barrel of SCR_209 (S209_P13 bar-f1: a blow from the north makes it flat and soft) and the potion behind it (S209_P10 rpotion: strength +1)"),
				209, 13, 416, 280, 2, TEXT("rpotion"), TEXT("strength"), LevelUps, TEXT("en-stg"), 260, 188, 80.0);
			AddWindemereHealer(LevelUps);
			AddPit(TEXT("the hole of SCR_180 (S180_P01 s6-hole2: touch, a 2 s fall, &player_map 166)"), 180, 1, 265, 72, 166, LevelUps);
			Add(TEXT("SCR_166, the room below: two slayers (en-slay: 100 hp, defense 5, strength 20, range 45): SquadFight with the sword"),
				[](FCtx& C)
				{
					if (!C.OnScreen(166)) { return; }
					if (C.DrinkAndKeepSword(27) || C.StallBreak(C.D->GetDink().Screen)) { return; }
					FSquadOpts O;
					O.Range = C.D->GetInventory()->GetArmedItem() == TEXT("item-sw1") ? 40 : 0;
					C.SquadFight(O);
				},
				[](FCtx& C) { return C.OnScreen(166) && C.SpriteWithScript(TEXT("en-slay")) == 0 && C.Fact(TEXT("life")) > 0 && C.Idle(); }, 200.0, LevelUps, 0.001, true);
			AddCollect(TEXT("SCR_166's potions (rpotion, apotion, ppotion, bpotion: strength +2, defense +2, magic +2), the gold heart (lifemax +10) and the slayers' loot"), 166,
				{ TEXT("rpotion"), TEXT("apotion"), TEXT("ppotion"), TEXT("bpotion"), TEXT("gheart") }, LevelUps);
			// Margin for Seth (chapter 20 won with the last of eleven elixirs; eleven is every free item slot, so more elixirs cannot be carried). Pickups no monster
			// guards (probe_route.md 2.3 lists none of them as taken): strength 26 -> 30 at the bow makes item-b1's arrow (power / 100) * (strength / 5) 30 and a
			// power shot 90 instead of 25 and 75 (item-b1.c:70-89), lifemax +30, defense +2, magic +1; then SCR_159's four magic potions under four Darklands
			// dragons (s7-drag: greater harm 30, resisted when random(40, 1) <= &magic, s7-drag.c:67-90; the same resist Seth's harm has, s7-boss.c:76-87).
			AddHitAndPickup(TEXT("the barrel of SCR_177 (S177_P03 bar-sp: a blow from the south, make.spotion) and its potion (rpotion: strength +1)"),
				177, 3, 272, 82, 8, TEXT("rpotion"), TEXT("strength"), LevelUps);
			AddPickup(TEXT("the gold heart of SCR_165 (S165_P01 gheart: lifemax +10)"), 165, 309, 230, TEXT("gheart"), TEXT("lifemax"), 0);
			AddPickup(TEXT("the chest of SCR_284 (S284_P04 ch2-gh: a blow, then make.gheart: lifemax +10)"), 284, 330, 268, TEXT("gheart"), TEXT("lifemax"), 4);
			AddTake(TEXT("SCR_352's potions and gold heart (S352_P18-21: bpotion, rpotion, gheart, apotion: strength +2, defense +2, magic +1, lifemax +10; its ppotion P17 is chapter 1's; the gold is left)"),
				352, 205, 388, { TEXT("rpotion"), TEXT("apotion"), TEXT("bpotion"), TEXT("ppotion"), TEXT("gheart") }, LevelUps);
			AddWindemereHealer(LevelUps);
			AddTake(TEXT("SCR_159's four magic potions (S159_P10-13 ppotion: magic +4) among four Darklands dragons (s7-drag, not fought)"),
				159, 380, 210, { TEXT("ppotion") }, LevelUps);
			AddWindemereHealer(LevelUps);
			// Gold and the level-up: the Darklands rooms, back 5 minutes after Dink last left them (chapters 15-17 played them first).
			AddRespawnWait(TEXT("visit 1: wait at the Windemere healer (8x) until the Darklands rooms are back (editor_type 6, 5 minutes)"), GoldTarget, LevelUps);
			AddDarklandsVisit(1, GoldTarget, LevelUps);
			AddRespawnWait(TEXT("visit 2 (if gold is short): wait at the Windemere healer (8x) for the rooms"), GoldTarget, LevelUps);
			AddDarklandsVisit(2, GoldTarget, LevelUps);
			// Route step 38: bow lore. The secret tree of SCR_710 (S710_P14 s3-sec1) burns from a fireball (dam-fire.c:23-41: pseq 32 frame 1, run_script_by_number "DIE"),
			// its stump's touch warps to the hut (SCR_227, s3-sec1.c:31-45), where the old man teaches bow lore for 1500 gold (s3-bowl.c:30-48).
			Add(TEXT("the secret tree (SCR_710 S710_P14 s3-sec1): a charged fireball from its row; dam-fire runs its `die`: it burns to a stump (touch -1)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(710)) { C.Goto(710, 230, 311); return; }
					if (C.D->GetInventory()->GetArmedMagic() != TEXT("item-fb")) { C.G->ArmMagicSlot(C.MagicSlot(TEXT("item-fb"))); return; }
					const int32 Tree = C.Placement(710, 14);
					const FDinkSprite* T = Tree ? C.D->FindSprite(Tree) : nullptr;
					if (!T || T->GetProp(TEXT("pseq")) != 32) { return; }
					C.GB->GotoScreen(710, 230.0 - 20.0, 311.0);
					C.G->SyncDinkFromActor();
					C.Face(710, 230, 311, 6);
					C.G->PlayerCastMagic();
				},
				[](FCtx& C)
				{
					const int32 Tree = C.OnScreen(710) ? C.Placement(710, 14) : 0;
					const FDinkSprite* T = Tree ? C.D->FindSprite(Tree) : nullptr;
					return T && T->GetProp(TEXT("touch_damage")) == -1 && C.Idle() && !C.Busy();
				}, 40.0, LevelUps, 1.0, true);
			Add(TEXT("the stump's touch (s3-sec1 touch: &player_map 227, the bow-lore hut)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("player_map")) == 227) { return; }
					// The stump's touch box is its picture's (89/10: -33..13, -23..3) + 2 + the capsule; the tree's hardbox is still stamped below it (the remaster
					// records draw_hard_sprite), so he stands on its north edge, exact pixels as at the pit (pitfall 70).
					const int32 Attempt = FMath::Max(C.P->Mark, 0);
					C.P->Mark = Attempt + 1;
					C.GB->GotoScreen(710, 338.0 - 20.0, 284.0 + (Attempt % 8));
					C.G->SyncDinkFromActor();
				},
				[](FCtx& C) { const bool bOk = C.OnScreen(227) && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 30.0, LevelUps, 0.3, true);
			Add(TEXT("bow lore (SCR_227 S227_P02 s3-bowl talk: \"Learn bow lore\": &bowlore 1, gold - 1500)"),
				[](FCtx& C)
				{
					if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("gold")); }
					if (!C.OnScreen(227)) { return; }
					if (const int32 Man = C.SpriteWithScript(TEXT("s3-bowl"))) { C.StandBy(Man, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { const bool bOk = C.Fact(TEXT("bowlore")) == 1 && C.P->Mark >= 1500 && C.Fact(TEXT("gold")) == C.P->Mark - 1500 && C.Idle() && !C.Busy(); if (bOk) { C.P->Mark = -1; } return bOk; }, 60.0, { TEXT("Learn bow lore") }, 4.0);
			AddElixirs(TEXT("elixirs for Seth (SCR_033 s2-healp: up to eleven, every free item slot; gold kept for the healer)"), Elixirs, 40, LevelUps);
			AddWindemereHealer(LevelUps);
			Add(TEXT("arm the bow (item-b1 arm: the bow's pictures; the longsword's disarm takes its +4 strength back)"),
				[](FCtx& C) { C.G->ArmItemSlot(C.Slot(TEXT("item-b1"))); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedItem() == TEXT("item-b1") && C.Idle(); }, 10.0, {}, 1.0);
		}

		// ---- Chapter 20 (test `ChKSeth`): Seth with the bow (Act F steps 52-54) and the ending (Act G steps 55-56, &story 15 -> 16) ----
		void BuildChapter20()
		{
			// Seth's `die` gives 10000 exp (s7-boss.c:247): the level-ups after it go to Attack too.
			const TArray<FString> LevelUps = { TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") };
			AddWindemereHealer();
			Add(TEXT("Milder (SCR_086 s7-mil talk at &story 14: \"Take his advice\", the dialogue, the explosion, Seth appears and gets s7-boss)"),
				[](FCtx& C)
				{
					if (C.SpriteWithScript(TEXT("s7-boss"))) { return; }
					if (!C.OnScreen(86)) { C.Goto(86, 250, 300); return; }
					if (const int32 Milder = C.SpriteWithScript(TEXT("s7-mil"))) { C.StandBy(Milder, 25); C.S->TryTalk(C.Pawn); }
				},
				// Done as soon as Seth is there and Dink is free: s7-boss's first `attack` (its attack_wait is 0) starts in the same frame, a bomb half the
				// time, and its wind-up must be seen from its start (BowDuel stands for its spot and walks off it).
				[](FCtx& C) { return C.OnScreen(86) && C.SpriteWithScript(TEXT("s7-boss")) != 0 && C.Idle(); }, 120.0, { TEXT("Take his advice") }, 4.0);
			Add(TEXT("Seth (s7-boss: 300 hp, defense 25, touch 30, bombs and greater harm): BowDuel with item-b1 and bow lore, elixirs at life 25; his `die`: &story 15"),
				[](FCtx& C)
				{
					const int32 DrinkAt = 30 - C.Fact(TEXT("defense")) + 2;
					if (C.DrinkAndKeepBow(DrinkAt)) { return; }
					FBowOpts O;
					O.DrinkAt = DrinkAt;
					C.BowDuel(C.SpriteWithScript(TEXT("s7-boss")), O);
				},
				[](FCtx& C)
				{
					const bool bOk = C.Fact(TEXT("story")) == 15 && C.Fact(TEXT("life")) > 0 && C.Idle() && !C.Busy();
					if (bOk) { C.G->PlayerAttackRelease(); }
					return bOk;
				}, 300.0, LevelUps, 0.001, true);
			// Route step 55: the machine of SCR_154 (S154_P23 s7-warp, "Press the red button": &player_map 253). The walk back through SCR_190/157/156 would meet the rooms
			// again (they are back by now); the probe teleports, as the route does.
			Add(TEXT("the machine (SCR_154 S154_P23 s7-warp talk: \"Press the red button\": the spinner, fade, &player_map 253)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("player_map")) == 253) { return; }
					if (!C.OnScreen(154)) { C.Goto(154, 225, 330); return; }
					if (const int32 Machine = C.Placement(154, 23)) { C.StandBy(Machine, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.OnScreen(253) && C.D->GetDink().Screen == 253 && C.Idle() && !C.Busy() && C.Fact(TEXT("story")) == 15; }, 90.0,
				{ TEXT("Press the red button"), TEXT("Increase Attack"), TEXT("Increase Attack"), TEXT("Increase Attack") }, 4.0);
			// Route step 56: the King (SCR_070 S070_P03 king.c talk at &story 15: the report, the credits, six potions, &story 16).
			Add(TEXT("the King (SCR_070 king.c talk at &story 15: \"SMALLWOOD HAS RETURNED!\", the credits, &story 16)"),
				[](FCtx& C)
				{
					if (C.Fact(TEXT("story")) == 16) { return; }
					if (!C.OnScreen(70)) { C.Goto(70, 300, 260); return; }
					if (const int32 King = C.Placement(70, 3)) { C.StandBy(King, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("story")) == 16 && C.Idle() && !C.Busy(); }, 180.0, LevelUps, 4.0);
		}

		// ---- Chapter 3: preparation (Act B/C of Docs/probe_route.md): gold, strength and hearts on the roads, then the Mayor's errand ----
		void BuildChapter3()
		{
			// A fact the step must raise by Amount from where it began (the step notes it in Act, which runs first).
			auto Raise = [](FCtx& C, const TCHAR* Fact, int32 Amount) { if (C.P->Mark < 0) { C.P->Mark = C.Fact(Fact); return false; } return C.Fact(Fact) >= C.P->Mark + Amount; };
			auto Reached = [](FCtx& C, bool bOk) { if (bOk) { C.P->Mark = -1; } return bOk; };
			auto Pickup = [](FCtx& C, int32 Screen, double X, double Y, const TCHAR* Script)
			{
				const int32 Item = C.OnScreen(Screen) ? C.SpriteWithScript(Script) : 0;
				if (Item) { C.StandBy(Item, 0, true); } else if (!C.OnScreen(Screen)) { C.Goto(Screen, X, Y); }
			};
			Add(TEXT("the road to KernSin: a gold heart (SCR_524, S524_P04 gheart touch: &lifemax + 10)"),
				[Pickup](FCtx& C) { Pickup(C, 524, 250, 250, TEXT("gheart")); },
				[Raise, Reached](FCtx& C) { return Reached(C, Raise(C, TEXT("lifemax"), 10) && C.Idle()); }, 30.0, {}, 3.0);
			auto Chest = [Pickup, Raise, Reached](int32 Screen, int32 Index, double X, double Y, FProbeCommand* Self)
			{
				// Hit the chest (the fists' hit makes the coins: ch1-pap.hit, make.papgold), then stand on them (papgold.touch: &gold + 200).
				Self->Add(*FString::Printf(TEXT("open the chest S%03d_P%02d with a punch (ch1-pap hit: the coins appear)"), Screen, Index),
					[Screen, Index, X, Y](FCtx& C)
					{
						if (C.P->Mark < 0) { C.P->Mark = C.Fact(TEXT("gold")); } // the coins fall at Dink's feet: he may have them before the next step
						if (!C.OnScreen(Screen)) { C.Goto(Screen, X, Y); return; }
						if (!C.SpriteWithScript(TEXT("papgold"))) { C.StandBy(C.Placement(Screen, Index), 12); C.G->PlayerAttack(); }
					},
					[Screen](FCtx& C) { return C.OnScreen(Screen) && C.P->Mark >= 0 && (C.SpriteWithScript(TEXT("papgold")) != 0 || C.Fact(TEXT("gold")) >= C.P->Mark + 200) && C.Idle(); }, 30.0, {}, 1.0);
				Self->Add(*FString::Printf(TEXT("take the coins (papgold touch: &gold + 200)")),
					[Pickup, Screen](FCtx& C) { Pickup(C, Screen, 300, 250, TEXT("papgold")); },
					[Raise, Reached](FCtx& C) { return Reached(C, Raise(C, TEXT("gold"), 200) && C.Idle()); }, 20.0, {}, 2.0);
			};
			Chest(5, 28, 400, 230, this);
			Chest(557, 5, 300, 230, this);
			Chest(747, 1, 300, 230, this);
			Add(TEXT("four strength potions beside the goblin camp (SCR_681, S681_P14-17 rpotion touch: &strength + 4)"),
				[Pickup](FCtx& C) { Pickup(C, 681, 380, 300, TEXT("rpotion")); },
				[Raise, Reached](FCtx& C) { return Reached(C, Raise(C, TEXT("strength"), 4) && C.Idle()); }, 60.0, {}, 3.0);
				// The Mayor's errand (Act B steps 17-19): Christina in the fountain square, the girl who leads him to the bookstore, the Mayor.
				Add(TEXT("Christina at the fountain (SCR_586, s3-chick talk: tell her about the planned assault, &mayor 1)"),
					[](FCtx& C)
					{
						if (!C.OnScreen(586)) { C.Goto(586, 300, 250); return; }
						if (const int32 Christina = C.SpriteWithScript(TEXT("s3-chick"))) { C.StandBy(Christina, 25); C.S->TryTalk(C.Pawn); }
					},
					[](FCtx& C) { return C.Fact(TEXT("mayor")) == 1 && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Tell her about the planned assault") }, 3.0);
				Add(TEXT("into the bookstore street: the girl leads him on (SCR_587, s3-st1o main: &mayor 2)"),
					[](FCtx& C) { if (!C.OnScreen(587)) { C.Goto(587, 80, 300); } },
					[](FCtx& C) { return C.Fact(TEXT("mayor")) == 2 && C.Idle() && !C.Busy(); }, 90.0, {}, 4.0);
				Add(TEXT("the Mayor in Hiram's Bookstore (SCR_067, s3-mayor talk: tell him about the planned assault, &mayor 3)"),
					[](FCtx& C)
					{
						if (!C.OnScreen(67)) { C.Goto(67, 360, 250); return; } // inside, clear of the exit door's warp S067_P15 (a spot by the door sent him straight back out)
						if (const int32 Mayor = C.SpriteWithScript(TEXT("s3-mayor"))) { C.StandBy(Mayor, 25); C.S->TryTalk(C.Pawn); }
					},
					[](FCtx& C) { return C.Fact(TEXT("mayor")) == 3 && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Tell him about the planned assault") }, 3.0);
				// Not in the bookstore: its Mayor is made by a script, and once &mayor is 3 a load there (which restarts the screen,
				// load_game, dink.cpp:1308) would not make him again. Chapter 4 starts from Arturous's shop, where its gold ends up anyway.
				Add(TEXT("to Arturous's shop (SCR_097), where chapter 4 begins"),
					[](FCtx& C) { if (!C.OnScreen(97)) { C.Goto(97, 300, 230); } },
					[](FCtx& C) { return C.OnScreen(97) && C.Quiet(); }, 20.0, {}, 1.0);
				}

		// ---- Chapter 2: Terris, Nadine, the cult, Mary (&story 7 -> 8) ----
		void BuildChapter2()
		{
			// Act A of Docs/probe_route.md, steps 9-12. Chapter 1 left Dink on SCR_625 with &story 7, fists armed, magic 5.
			Add(TEXT("talk to Nadine: ask why her house is such a mess (SCR_066, s2-nadp talk: &s2-nad 1)"),
				[](FCtx& C)
				{
					if (!C.OnScreen(66)) { C.Goto(66, 340, 330); return; }
					if (const int32 Nadine = C.SpriteWithScript(TEXT("s2-nadp"))) { C.StandBy(Nadine, 25); C.S->TryTalk(C.Pawn); }
				},
				[](FCtx& C) { return C.Fact(TEXT("s2-nad")) == 1 && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Ask Nadine why her house is such a mess") }, 3.0);
			Add(TEXT("talk to Nadine again: offer to find her girl (&s2-nad 2)"),
				[](FCtx& C) { if (const int32 Nadine = C.SpriteWithScript(TEXT("s2-nadp"))) { C.StandBy(Nadine, 25); C.S->TryTalk(C.Pawn); } },
				[](FCtx& C) { return C.Fact(TEXT("s2-nad")) == 2 && C.Idle() && !C.Busy(); }, 60.0, { TEXT("Offer to find Nadine's girl") }, 3.0);
			Add(TEXT("arm the fireball (inventory: magic slot 1, cost 100: 2 s of charge at magic 5)"),
				[](FCtx& C) { C.G->ArmMagicSlot(1); },
				[](FCtx& C) { return C.D->GetInventory()->GetArmedMagic() == TEXT("item-fb"); }, 10.0);
			Add(TEXT("the cult's backyard (SCR_238, s2-cult main: four girls, Bishop Nelson, Mary; screenlock)"),
				// Never "Use brains and stay hidden": it loops forever (s2-cult.c:133-143).
				[](FCtx& C) { if (!C.OnScreen(238)) { C.Goto(238, 600, 300); } },
				[](FCtx& C) { return C.D->bScreenLocked && C.Idle(); }, 120.0, { TEXT("Say something to the effect that you are going to save her") }, 3.0);
			Add(TEXT("kill the four girls and Bishop Nelson, keeping clear of all of them (s2-cbon, s2-cslay die: screenlock(0))"),
				[](FCtx& C)
				{
					// Never cornered: with nothing safe by the clock he runs to the open ground (the first version stood in a corner and was touched to death
					// once the shipped game's stray sprites stopped vanishing, see AGENTS.md pitfall 42).
					FFightOpts O;
					O.bFlee = true;
					O.OpenWeight = 60.0;
					O.PaceMarginSec = 0.3;
					// 14 Dec 2026, layer on: a refused step tried for 500 s (FFightOpts::UnstickAfterSec). The layer-off probe's longest KiteFight
					// stand with a far goal is 7.9 s (chapter 11), so 15 s never fires there.
					O.UnstickAfterSec = 15.0;
					C.KiteFight(TEXT("s2-cman"), 79, O);
				},
				[](FCtx& C) { return !C.D->bScreenLocked && C.Idle() && !C.Busy(); }, 300.0, {}, 0.001, true);
			Add(TEXT("talk to Mary: rescue complete (s2-culg talk: scripted walk home to SCR_066, &s2-nad 3, &story 8)"),
				[](FCtx& C)
				{
					// The scene walks Dink 700 px south while the screen fades (s2-culg.c: move(1, 2, 700, 1), fade_down, load_screen(66)): started low on
					// SCR_238 he crossed the south edge into SCR_270 before the load (21 Nov 2026, A41's stream: the fight ended with Dink at y 267).
					// He talks to her from the north half of the screen.
					if (const int32 Mary = C.SpriteWithScript(TEXT("s2-culg")))
					{
						const FDinkSprite* M = C.D->FindSprite(Mary);
						const FDinkSprite& Dk = C.D->GetDink();
						if (M && C.OnScreen(238) && C.Fact(TEXT("story")) < 8 && !C.S->GetActiveMenu() && (Dk.Y > M->Y - 20.0 || FMath::Abs(Dk.X - M->X) > 8.0))
						{
							C.S->AddEvent(TEXT("game"), FString::Printf(TEXT("probe: Mary at %.0f,%.0f, Dink to her north"), M->X, M->Y));
							C.Goto(238, M->X, FMath::Max(40.0, M->Y - 30.0));
							return;
						}
						C.Face(238, Dk.X, Dk.Y, 2);
						C.S->TryTalk(C.Pawn);
					}
				},
				// Dink walked up through the exit door's warp during the scene (S066_P16 at y 439) and was sent outside to SCR_497: the scene must
								// end in Nadine's house (a script that holds Dink never triggers a warp, D:15337).
								[](FCtx& C) { return C.Fact(TEXT("story")) >= 8 && C.OnScreen(66) && C.Idle() && !C.Busy(); }, 120.0, { TEXT("A friend of the land.") }, 4.0);
		}

		FAutomationTestBase* Test;
		FChapterSpec Spec;
		bool bLoaded = false;
		bool bLoadChecked = false;
		int32 LoadedScreen = 0;
		double LoadWall = 0.0;
		int32 ExpectedSteps;
		int32 StopAfterSteps = INDEX_NONE;
		FString* TraceOut = nullptr;
		double Began;
		bool bWallBegun = false;
		double StartedWall = 0.0;
		bool bStarted = false;
		FProbeState Probe;

		TArray<FStep> Steps;
		int32 Current = 0;
		bool bActed = false;
		double StepStart = 0.0;
		double LastAct = 0.0;
		/** Game seconds when the last step was done and the chapter began waiting for a quiet moment to end on (-1: not yet). */
		double SettleStart = -1.0;
		/** After a load: whether the previous chapter's census has been compared, and frames waited for the screen's restart. */
		bool bBoundaryChecked = false;
		int32 LoadWaitFrames = 0;
		/** The last chapter: the only one no other chapter loads. */
		static constexpr int32 LastChapter = 20;
		int32 Searches = 0;
		TArray<FString> Log;
	};
}

namespace DinkProbeTest
{
	/** One chapter in the game this process runs (a packaged game, or the editor binary started with -game). */
	inline bool RunChapterInThisGame(FAutomationTestBase& T, const FChapterSpec& Spec, int32 WorldFloor)
	{
		// Packaged game (Development): the engine has already loaded GameDefaultMap (L_Greybox_World) and its game has been
		// running since process start; there is no PIE to start and no editor world to load a map into. Only the world
		// map is cooked, and a package that lacks it is an error, never a skip (a skipped probe passes, which would be a
		// false pass). A cooked map is not a loose .umap on disk (IoStore), so ask the package store, not the file system.
		if (!FPackageName::DoesPackageExist(WorldMap))
		{
			T.AddError(FString::Printf(TEXT("%s is not in this build (the cook did not include the generated greybox)"), WorldMap));
			return true;
		}
		const UWorld* Running = ProbeWorld();
		if (Running && Running->GetOutermost()->GetName() != WorldMap)
		{
			T.AddError(FString::Printf(TEXT("the game started on %s, not on %s"), *Running->GetOutermost()->GetName(), WorldMap));
			return true;
		}
		T.AddInfo(FString::Printf(TEXT("chapter %d (%s) on %s, this game process"), Spec.Number, *Spec.Title, WorldMap));
		UseFixedTimeStep();
		ADD_LATENT_AUTOMATION_COMMAND(FProbeCommand(&T, Spec, WorldFloor));
		ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand([]() { RestoreTimeStep(); }, 0.0f));
		return true;
	}

	/**
	 * Runs one chapter of the play-through in PIE on the generated world. The tests are named Ch1..ChN so the automation
	 * runner (alphabetical by path) plays them in order; each starts from the slot the previous one saved. Floor = steps the
	 * chapter completed in the last recorded run (raise it when the game gets further). Every run is deterministic (fixed
	 * 60 Hz step, seed 1997 in chapter 1, the generator's state travels in the save), so the floor is exact.
	 */
	inline bool RunChapterTest(FAutomationTestBase& T, const FChapterSpec& Spec, int32 WorldFloor, int32 StonebrookFloor)
	{
		if (!UsesPIE())
		{
			return RunChapterInThisGame(T, Spec, WorldFloor);
		}
#if WITH_EDITOR
		const TCHAR* ProbeMap = WorldMap;
		FString File = FPackageName::LongPackageNameToFilename(ProbeMap, FPackageName::GetMapPackageExtension());
		if (!IFileManager::Get().FileExists(*File))
		{
			ProbeMap = StonebrookMap;
			File = FPackageName::LongPackageNameToFilename(ProbeMap, FPackageName::GetMapPackageExtension());
			T.AddInfo(TEXT("L_Greybox_World not generated: probing L_Greybox_Stonebrook (the toll bridge is outside it)"));
		}
		if (!IFileManager::Get().FileExists(*File))
		{
			T.AddWarning(TEXT("skipped: no greybox is generated (run Scripts/import_greybox.sh --region stonebrook or all)"));
			return true;
		}
		if (Spec.Number > 1 && ProbeMap != WorldMap)
		{
			T.AddWarning(TEXT("skipped: this chapter needs L_Greybox_World (Scripts/import_greybox.sh --region all)"));
			return true;
		}
		T.AddInfo(FString::Printf(TEXT("chapter %d (%s) on %s"), Spec.Number, *Spec.Title, ProbeMap));
		// The engine's internet check during PIE start-up times out on this offline machine; not ours.
		T.AddExpectedMessage(TEXT("HTTP request timed out"), EAutomationExpectedMessageFlags::Contains, -1, false);
		UWorld* Current = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
		if (!Current || Current->GetOutermost()->GetName() != ProbeMap)
		{
			T.TestNotNull(TEXT("map loads"), UEditorLoadingAndSavingUtils::LoadMap(File));
			FAssetCompilingManager::Get().FinishAllCompilation();
		}
		// Fixed 60 Hz game frames from before PIE starts (the new-game scene included) until the chapter ends.
		UseFixedTimeStep();
		ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
		ADD_LATENT_AUTOMATION_COMMAND(FProbeCommand(&T, Spec, ProbeMap == WorldMap ? WorldFloor : StonebrookFloor));
		ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
		ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand([]() { RestoreTimeStep(); }, 0.0f));
		return true;
#else
		return true;
#endif
	}
}

// 6 Nov 2026: on L_Greybox_World chapter 1 plays all 47 steps, through the cult's ambush in the prisoner's cave
// (&caveguy 6); the scripted warp that ends it puts Dink on SCR_625. Stonebrook alone ends before the toll bridge (22).
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh1Test, "Dink.Gameplay.Probe.Ch1Stonebrook", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh1Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(1, TEXT("Stonebrook, Martridge, the toll, Jack, the prisoner's cave")), 47, 22);
}

// Chapter 2 (Terris: Nadine, the cult, Mary) starts from chapter 1's slot, chapter 3 from chapter 2's.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh2Test, "Dink.Gameplay.Probe.Ch2Terris", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh2Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(2, TEXT("Terris: Nadine, the cult of the Dead Dragon Carcass, Mary")), 6, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh3Test, "Dink.Gameplay.Probe.Ch3Roads", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh3Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(3, TEXT("The roads: gold heart, three chests, strength potions, the Mayor")), 12, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh5Test, "Dink.Gameplay.Probe.Ch5Bow", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh5Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(5, TEXT("The bow: Arturous, arm it, the goblin gate guard")), 3, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh6Test, "Dink.Gameplay.Probe.Ch6Goblins", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh6Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(6, TEXT("The goblin sanctuary: healer and first goblin (the other three are chapter 7)")), 3, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh7Test, "Dink.Gameplay.Probe.Ch7Sanctuary", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh7Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(7, TEXT("The goblin sanctuary: two more goblins, the healer between")), 4, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh8Test, "Dink.Gameplay.Probe.Ch8Knights", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh8Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(8, TEXT("The last goblin, Mog, the Cast camp, the ambush: the three Cast knights, the Mayor and the parade")), 8, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh9Test, "Dink.Gameplay.Probe.Ch9Windemere", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh9Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(9, TEXT("Windemere: Pete's bomb, the two all-potion chests, the cracked rock, the 27 ducks")), 7, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh10Test, "Dink.Gameplay.Probe.ChAJoppa", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh10Test::RunTest(const FString& Parameters)
{
	// Named ChA..: the runner sorts by path, so a chapter 10 called Ch10 would run before Ch2 (AGENTS.md pitfall 33). Chapters 11-18 are ChBKit, ChCDragons, ChDCastle, ChEEdge, ChFDarklands, ChGSlayers, ChHDucks, ChISeth
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(10, TEXT("Windemere's errands and Joppa: the healer, three pickups, Joppa, the basement scene")), 6, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh11Test, "Dink.Gameplay.Probe.ChBKit", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh11Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(11, TEXT("The kit for the dragons: gold from the Bongs, two all-potions, Pete's longsword")), 16, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh12Test, "Dink.Gameplay.Probe.ChCDragons", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh12Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(12, TEXT("The two dragons of Joppa, the epilogue (&story 12) and their loot")), 5, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh13Test, "Dink.Gameplay.Probe.ChDCastle", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh13Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(13, TEXT("The castle, the King (&story 14), the back rooms' potions")), 6, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh14Test, "Dink.Gameplay.Probe.ChEEdge", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh14Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(14, TEXT("The Edge of the World: the pit, the machine to the Darklands")), 4, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh15Test, "Dink.Gameplay.Probe.ChFDarklands", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh15Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(15, TEXT("The Darklands: the first room, SCR_156, and its loot")), 3, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh16Test, "Dink.Gameplay.Probe.ChGSlayers", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh16Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(16, TEXT("The Darklands: the four slayers of SCR_157")), 3, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh17Test, "Dink.Gameplay.Probe.ChHDucks", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh17Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(17, TEXT("The Darklands: the slayers' gold heart and the three duck-bugs of SCR_190")), 4, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh18Test, "Dink.Gameplay.Probe.ChISeth", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh18Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(18, TEXT("The Darklands: Milder and the beginning of the Seth fight")), 3, 0);
}

// Chapter 19 sorts after ChISeth as `ChJ...`, chapter 20 as `ChK...` (pitfall 60).
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh19Test, "Dink.Gameplay.Probe.ChJBowLore", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh19Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(19, TEXT("The kit for Seth: strength potions of the Edge, the Darklands rooms again, bow lore, elixirs, the bow")), 37, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh20Test, "Dink.Gameplay.Probe.ChKSeth", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh20Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(20, TEXT("Seth with the bow, the machine, the King: the ending")), 5, 0);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeCh4Test, "Dink.Gameplay.Probe.Ch4Gold", DINK_TEST_FLAGS)
bool FDinkGameplayProbeCh4Test::RunTest(const FString& Parameters)
{
	using namespace DinkProbeTest;
	return RunChapterTest(*this, MakeChapter(4, TEXT("Gold for the bow: monsters that kill each other, waits for their return")), 10, 0);
}

#if WITH_EDITOR
// The two repeat tests run two PIE sessions (two fresh GameInstances) in one process, which a packaged game cannot:
// there the same check is two process runs of a chapter and a comparison of their trace md5s (Scripts/run_packaged_tests.sh).
namespace DinkProbeTest
{
	/** Compares the two traces the repeat test collected: same seed, same fixed step, same game. */
	class FCompareTracesCommand : public IAutomationLatentCommand
	{
	public:
		FCompareTracesCommand(FAutomationTestBase* InTest, TSharedRef<FString> InA, TSharedRef<FString> InB) : Test(InTest), A(InA), B(InB) {}
		virtual bool Update() override
		{
			TArray<FString> LinesA, LinesB;
			A->ParseIntoArrayLines(LinesA, false);
			B->ParseIntoArrayLines(LinesB, false);
			int32 First = INDEX_NONE;
			for (int32 i = 1; i < FMath::Min(LinesA.Num(), LinesB.Num()); ++i) // line 0 is the header (counts)
			{
				if (LinesA[i] != LinesB[i])
				{
					First = i;
					break;
				}
			}
			if (First != INDEX_NONE)
			{
				Test->AddError(FString::Printf(TEXT("the runs part at event %d: \"%s\" / \"%s\""), First, *LinesA[First], *LinesB[First]));
			}
			Test->TestEqual(TEXT("both runs have the same number of events"), LinesA.Num(), LinesB.Num());
			Test->TestTrue(TEXT("the trace is not empty"), LinesA.Num() > 1000);
			Test->AddInfo(FString::Printf(TEXT("two runs, %d events each, %s"), LinesA.Num(), First == INDEX_NONE ? TEXT("identical") : TEXT("different")));
			return true;
		}
	private:
		FAutomationTestBase* Test;
		TSharedRef<FString> A, B;
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeRepeatTest, "Dink.Gameplay.Probe.Repeatable", DINK_TEST_FLAGS)
bool FDinkGameplayProbeRepeatTest::RunTest(const FString& Parameters)
{
	// The project rule: gameplay is deterministic under a fixed seed. The probe plays the first stretch of the story
	// (through the cave Bonca, the first real fight: where real-time runs used to part) twice in two PIE sessions of
	// this editor, from a new game each, and the two event traces must be identical, line by line, in game time.
	// Fails if anything in gameplay reads the wall clock or the frame time, keeps state across sessions (a static, a
	// leftover in a subsystem) or depends on container order. It plays the same code as the full probe.
	using namespace DinkProbeTest;
	FString File = FPackageName::LongPackageNameToFilename(WorldMap, FPackageName::GetMapPackageExtension());
	const TCHAR* ProbeMap = WorldMap;
	if (!IFileManager::Get().FileExists(*File))
	{
		ProbeMap = StonebrookMap;
		File = FPackageName::LongPackageNameToFilename(ProbeMap, FPackageName::GetMapPackageExtension());
	}
	if (!IFileManager::Get().FileExists(*File))
	{
		AddWarning(TEXT("skipped: no greybox is generated (run Scripts/import_greybox.sh --region stonebrook or all)"));
		return true;
	}
	AddExpectedMessage(TEXT("HTTP request timed out"), EAutomationExpectedMessageFlags::Contains, -1, false);
	UWorld* Current = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!Current || Current->GetOutermost()->GetName() != ProbeMap)
	{
		TestNotNull(TEXT("map loads"), UEditorLoadingAndSavingUtils::LoadMap(File));
		FAssetCompilingManager::Get().FinishAllCompilation();
	}
	// Step 28 is the cave Bonca (SCR_100) on the world map; the Stonebrook-only map has the same story up to step 22.
	const int32 Steps = ProbeMap == WorldMap ? 28 : 22;
	TSharedRef<FString> A = MakeShared<FString>(), B = MakeShared<FString>();
	UseFixedTimeStep();
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FProbeCommand(this, MakeChapter(1, TEXT("repeat")), Steps, Steps, &A.Get()));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand([]() { UseFixedTimeStep(); }, 0.0f));
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FProbeCommand(this, MakeChapter(1, TEXT("repeat")), Steps, Steps, &B.Get()));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand([]() { RestoreTimeStep(); }, 0.0f));
	ADD_LATENT_AUTOMATION_COMMAND(FCompareTracesCommand(this, A, B));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGameplayProbeRepeatChapterTest, "Dink.Gameplay.Probe.RepeatableChapter", DINK_TEST_FLAGS)
bool FDinkGameplayProbeRepeatChapterTest::RunTest(const FString& Parameters)
{
	// Chapter 2 (the cult fight: four chasers, a boss, one shared rand() stream, the save slot's generator state) played twice from
	// chapter 1's slot in two PIE sessions: the event traces must be identical line by line. Cheap (about 25 s a run) and it covers
	// what chapter 1's repeat does not: loading a save, and a fight with several brains. Needs the slot Ch1Stonebrook writes.
	using namespace DinkProbeTest;
	FString File = FPackageName::LongPackageNameToFilename(WorldMap, FPackageName::GetMapPackageExtension());
	if (!IFileManager::Get().FileExists(*File))
	{
		AddWarning(TEXT("skipped: needs L_Greybox_World (Scripts/import_greybox.sh --region all)"));
		return true;
	}
	AddExpectedMessage(TEXT("HTTP request timed out"), EAutomationExpectedMessageFlags::Contains, -1, false);
	UWorld* Current = GEditor ? GEditor->GetEditorWorldContext().World() : nullptr;
	if (!Current || Current->GetOutermost()->GetName() != WorldMap)
	{
		TestNotNull(TEXT("map loads"), UEditorLoadingAndSavingUtils::LoadMap(File));
		FAssetCompilingManager::Get().FinishAllCompilation();
	}
	const FChapterSpec Spec = MakeChapter(2, TEXT("repeat"));
	const int32 Steps = FProbeCommand(this, Spec, 0).NumSteps(); // only to count the chapter's steps
	TSharedRef<FString> A = MakeShared<FString>(), B = MakeShared<FString>();
	UseFixedTimeStep();
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FProbeCommand(this, Spec, Steps, Steps, &A.Get()));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand([]() { UseFixedTimeStep(); }, 0.0f));
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FProbeCommand(this, Spec, Steps, Steps, &B.Get()));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FDelayedFunctionLatentCommand([]() { RestoreTimeStep(); }, 0.0f));
	ADD_LATENT_AUTOMATION_COMMAND(FCompareTracesCommand(this, A, B));
	return true;
}
#endif // WITH_EDITOR
