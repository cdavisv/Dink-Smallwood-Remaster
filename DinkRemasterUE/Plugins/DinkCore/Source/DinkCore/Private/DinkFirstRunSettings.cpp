// First launch picks the quality level for this machine (stream perf-stutter, 15-16 Nov 2026).
//
// A fresh install used to start on the engine's defaults (every group Epic at the project's screen percentage), whatever
// the graphics card: 65 fps on an RX 6800 at 2560x1440, about half that on a mid-range card. Now the first launch that
// renders starts at High and, once play has settled, measures the real GPU busy time per frame for five seconds of
// play on an outdoor gameplay screen (frames indoors, paused, between screens or without a pawn do not count; GPU busy
// time, not frame time, so a CPU-bound or vsync-capped machine is not misread). While its median is above
// dink.Perf.AutoDetectTargetMs (13.5 ms: headroom for 60 fps) it steps one level down (High, Medium, Low) and measures
// again. A level change rebuilds every mesh draw command (about 100 ms), so a step down waits for the next screen
// change, where the game redresses the scene anyway, instead of hitching in the middle of a screen. A card that is far too slow
// (over 30 ms a frame) is not left waiting: it steps down at once, straight to Low when Medium cannot be enough. The result is saved with the game's settings ([DinkPerf] FirstRunDone in
// GameUserSettings.ini), so later launches keep it and a player's own choice is never touched again; a session that ends
// before it is done goes on measuring at the next launch. Epic stays a
// player's choice.
//
// The engine's own synthetic hardware benchmark (UGameUserSettings::RunHardwareBenchmark) is NOT used: on this
// project's Linux Vulkan path (RADV, RX 6800) its GPU test hung the GPU twice in a row (kernel: amdgpu ring gfx timeout
// in the RHI thread, 16 Nov 2026 04:44 and 04:46). Measuring the game itself needs no extra GPU work.
//
// Skipped in the editor, commandlets, automation, -nullrhi runs, with -NoDinkAutoDetect (the benchmark routes pass it),
// or with dink.Perf.AutoDetect 0 in the ini. Presentation only: the 1997 simulation never reads a quality level.
#include "DinkFirstRunSettings.h"
#include "DinkCoreModule.h"
#include "Containers/Ticker.h"
#include "DynamicRHI.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "GameFramework/GameUserSettings.h"
#include "HAL/IConsoleManager.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/CoreMisc.h"
#include "Misc/DelayedAutoRegister.h"
#include "Misc/Parse.h"

// On in the players' package only (Shipping, 30 Dec 2026): QA captures, benchmarks and tests need fixed settings. Elsewhere turn
// it on with -ini:Engine:[ConsoleVariables]:dink.Perf.AutoDetect=1 or DINK_AUTODETECT=1 in Scripts/perf/run_bench.sh to test it.
static TAutoConsoleVariable<int32> CVarDinkAutoDetect(TEXT("dink.Perf.AutoDetect"), UE_BUILD_SHIPPING,
	TEXT("1 = the first launch that renders starts at High and steps down while the measured GPU frame time is above dink.Perf.AutoDetectTargetMs (once; saved). 0 = keep the defaults."));
static TAutoConsoleVariable<float> CVarDinkAutoDetectTargetMs(TEXT("dink.Perf.AutoDetectTargetMs"), 13.5f,
	TEXT("GPU milliseconds per frame the first-run quality detection aims below (13.5 = headroom for 60 fps)."));

int32 DinkFirstRun::NextLevel(int32 Level, float MedianMs, float TargetMs)
{
	if (MedianMs <= TargetMs) return Level;
	// Medium costs about two thirds of High and Low a third (RX 6800, 1080p, 31 Dec 2026): beyond twice the target Medium still misses it
	return FMath::Max(0, Level - (MedianMs > 2.f * TargetMs ? 2 : 1));
}

bool DinkFirstRun::StepsDownAtOnce(float MedianMs)
{
	return MedianMs > 30.f;
}

bool DinkFirstRun::EnoughFrames(int32 Frames, double Seconds)
{
	return Frames >= 150 || (Frames >= 20 && Seconds >= 5.0);
}

namespace
{
	const TCHAR* const Section = TEXT("DinkPerf");
	const TCHAR* const DoneKey = TEXT("FirstRunDone");
	/** Set while the measuring is unfinished: applying a level saves it, which must not look like a player's own choice at the next launch. */
	const TCHAR* const BegunKey = TEXT("FirstRunBegun");

	struct FFirstRunDetect
	{
		int32 Level = 2;                 // overall scalability level being measured (High first)
		int32 PendingLevel = -1;         // decided, applied at the next screen change
		int32 DecisionScreen = -1;
		double SettleUntil = 0.0;        // no samples before this (world load, warm-up, a level change)
		TArray<float> GpuMs;
		double MeasuredS = 0.0;          // seconds of play the samples stand for
		double LastSample = 0.0;
		double Began = 0.0;
		uint64 LastFrame = 0;
	};

	const TCHAR* LevelName(int32 Level)
	{
		static const TCHAR* const Names[] = { TEXT("Low"), TEXT("Medium"), TEXT("High"), TEXT("Epic"), TEXT("Cinematic") };
		return Names[FMath::Clamp(Level, 0, 4)];
	}

	/** The current gameplay screen, or nullptr when the frame must not count (no game world, no pawn, paused, between screens). */
	const ADinkScreenVolume* GameplayScreen()
	{
		UWorld* World = GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
		if (!World || !World->IsGameWorld() || World->IsPaused()) return nullptr;
		const APlayerController* PC = World->GetFirstPlayerController();
		if (!PC || !PC->GetPawn()) return nullptr;
		const UDinkGreyboxSubsystem* Grey = World->GetSubsystem<UDinkGreyboxSubsystem>();
		return Grey ? Grey->GetCurrentScreen() : nullptr;
	}

	void Finish(FFirstRunDetect& D, UGameUserSettings& Settings, const TCHAR* Why, float MedianMs)
	{
		Settings.SetOverallScalabilityLevel(D.Level);
		Settings.SaveSettings();
		GConfig->SetBool(Section, DoneKey, true, GGameUserSettingsIni);
		GConfig->Flush(false, GGameUserSettingsIni);
		UE_LOG(LogDink, Display, TEXT("DINK FIRST RUN: auto-detect done: %s (%s; GPU median %.1f ms, target %.1f ms, %.0f s)"), LevelName(D.Level), Why, MedianMs,
			CVarDinkAutoDetectTargetMs.GetValueOnGameThread(), FPlatformTime::Seconds() - D.Began);
	}

	void ApplyPending(FFirstRunDetect& D, UGameUserSettings& Settings, double Now)
	{
		D.Level = D.PendingLevel;
		D.PendingLevel = -1;
		Settings.SetOverallScalabilityLevel(D.Level);
		Settings.ApplySettings(false);
		D.SettleUntil = Now + 3.0;
		D.GpuMs.Reset();
		D.MeasuredS = 0.0;
	}

	bool Step(TSharedRef<FFirstRunDetect> D)
	{
		UGameUserSettings* Settings = GEngine ? GEngine->GetGameUserSettings() : nullptr;
		if (!Settings) return false;
		// the player chose a quality in the options meanwhile (the options page sets the key): theirs stands
		bool bDone = false;
		GConfig->GetBool(Section, DoneKey, bDone, GGameUserSettingsIni);
		if (bDone) return false;
		const double Now = FPlatformTime::Seconds();
		if (D->LastFrame == GFrameCounter) return true;
		D->LastFrame = GFrameCounter;
		const ADinkScreenVolume* Screen = GameplayScreen();
		if (D->PendingLevel >= 0)
		{
			// apply the step down where the scene changes anyway
			if (!Screen || Screen->ScreenNumber == D->DecisionScreen) return true;
			ApplyPending(*D, *Settings, Now);
			return true;
		}
		if (!Screen || Screen->bIndoor || Now < D->SettleUntil) return true;
		const float Gpu = float(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0)));
		if (Gpu > 0.f)
		{
			D->GpuMs.Add(Gpu);
			D->MeasuredS += FMath::Min(Now - D->LastSample, 1.0);   // a pause or a room between two samples is not play
		}
		D->LastSample = Now;
		if (!DinkFirstRun::EnoughFrames(D->GpuMs.Num(), D->MeasuredS)) return true;
		TArray<float> Sorted = D->GpuMs;
		Sorted.Sort();
		const float Median = Sorted[Sorted.Num() / 2];
		if (Median <= CVarDinkAutoDetectTargetMs.GetValueOnGameThread() || D->Level == 0)
		{
			Finish(*D, *Settings, D->Level == 0 ? TEXT("lowest level") : TEXT("within the target"), Median);
			return false;
		}
		D->PendingLevel = DinkFirstRun::NextLevel(D->Level, Median, CVarDinkAutoDetectTargetMs.GetValueOnGameThread());
		D->DecisionScreen = Screen->ScreenNumber;
		const bool bNow = DinkFirstRun::StepsDownAtOnce(Median);
		UE_LOG(LogDink, Display, TEXT("DINK FIRST RUN: auto-detect: GPU median %.1f ms at %s -> %s (applied %s)"), Median,
			LevelName(D->Level), LevelName(D->PendingLevel), bNow ? TEXT("at once") : TEXT("at the next screen change"));
		if (bNow) ApplyPending(*D, *Settings, Now);
		return true;
	}
}

static FDelayedAutoRegisterHelper GDinkFirstRunSettings(EDelayedRegisterRunPhase::EndOfEngineInit, []
{
	if (GIsEditor || IsRunningCommandlet() || GIsAutomationTesting || !FApp::CanEverRender() || CVarDinkAutoDetect.GetValueOnGameThread() == 0
		|| FParse::Param(FCommandLine::Get(), TEXT("NoDinkAutoDetect")))
	{
		return;
	}
	UGameUserSettings* Settings = GEngine ? GEngine->GetGameUserSettings() : nullptr;
	bool bDone = false;
	GConfig->GetBool(Section, DoneKey, bDone, GGameUserSettingsIni);
	if (!Settings || bDone) return;
	bool bBegun = false;
	GConfig->GetBool(Section, BegunKey, bBegun, GGameUserSettingsIni);
	// settings saved by an earlier version (a player who already chose): keep them, and never detect on this machine
	TArray<FString> Saved;
	if (!bBegun && GConfig->GetSection(TEXT("ScalabilityGroups"), Saved, GGameUserSettingsIni) && !Saved.IsEmpty())
	{
		GConfig->SetBool(Section, DoneKey, true, GGameUserSettingsIni);
		return;
	}
	TSharedRef<FFirstRunDetect> D = MakeShared<FFirstRunDetect>();
	D->Began = FPlatformTime::Seconds();
	D->SettleUntil = D->Began + 10.0;
	if (bBegun)   // left before the measuring was done: go on from the level it had reached
	{
		D->Level = FMath::Clamp(Settings->GetViewDistanceQuality(), 0, D->Level);
	}
	GConfig->SetBool(Section, BegunKey, true, GGameUserSettingsIni);
	Settings->SetOverallScalabilityLevel(D->Level);
	Settings->ApplySettings(false);
	UE_LOG(LogDink, Display, TEXT("DINK FIRST RUN: starting at quality level %d, measuring the GPU frame time in play"), D->Level);
	FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([D](float) { return Step(D); }));
});
