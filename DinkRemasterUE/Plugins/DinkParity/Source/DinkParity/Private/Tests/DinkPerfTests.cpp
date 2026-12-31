// Dink.Perf.*: performance contracts (stream perf-stutter, 15 Nov 2026).
//   Dink.Perf.Scope.CountsGameThreadCalls     DINK_PERF_SCOPE counts calls and time (the benchmark's per-subsystem costs)
//   Dink.Perf.ScreenEntry.NoSyncLoads         entering the benchmark's screens loads no package synchronously on the
//                                             game thread (A15: every mesh/material a screen needs is loaded before)
//   Dink.Perf.Tick.Bounded                    the real world in PIE ticks a bounded number of actors/components, and no
//                                             placeholder, screen or family-art piece ticks
//   Dink.Perf.Route.WritesSummary             dink.Perf.Route runs a two-line route and writes its csv and json
//   Dink.Perf.FamilySplit.SameAsWhole         a screen's family art dressed one placement per call (ApplyScreenUntil, the
//                                             budgeted neighbour dressing of A180) ends exactly as ApplyScreen dresses it in
//                                             one call, is not reported applied before the end, and ApplyScreen finishes a
//                                             screen begun piecewise at once (perf-2, 30 Nov 2026)
//   Dink.Perf.CookedReadCache.SameAsFresh     the barrel's cooked-geometry read kept by identity (dink.Perf.Fixes 1, the
//                                             per-entry hitch of A57/A15) hands back exactly the fresh read, at least
//                                             ten times faster (perf-3, 12 Dec 2026)
#include "DinkTestHelpers.h"
#include "Hardness/DinkFamilyCollisionFit.h"
#include "PhysicsEngine/BodySetup.h"
#include "HAL/IConsoleManager.h"
#include "Misc/ScopeExit.h"
#include "DinkArtFamilySubsystem.h"
#include "DinkPerfScope.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Greybox/DinkScreenVolume.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "AssetCompilingManager.h"
#include "Editor.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "FileHelpers.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Tests/AutomationEditorCommon.h"
#include "Async/Async.h"

namespace
{
	int32 GPerfProbeCalls = 0;
	void PerfProbeFunction()
	{
		DINK_PERF_SCOPE(Dink_Test_PerfProbe);
		++GPerfProbeCalls;
		const double Until = FPlatformTime::Seconds() + 0.0005;   // a known half millisecond inside the scope
		while (FPlatformTime::Seconds() < Until) {}
	}

	const DinkPerf::FScopeStat* FindStat(const TCHAR* Name)
	{
		for (const DinkPerf::FScopeStat* S = DinkPerf::FirstStat(); S; S = S->Next)
			if (FCString::Strcmp(S->Name, Name) == 0) return S;
		return nullptr;
	}

	bool LoadGreyboxWorld(FAutomationTestBase& Test)
	{
		const FString File = FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_World"), FPackageName::GetMapPackageExtension());
		if (!IFileManager::Get().FileExists(*File))
		{
			Test.AddWarning(TEXT("skipped: greybox world not imported (Scripts/import_greybox.sh --region all)"));
			return false;
		}
		if (!Test.TestNotNull(TEXT("real world map loads"), UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
		FAssetCompilingManager::Get().FinishAllCompilation();
		return true;
	}

	UWorld* ReadyPlayWorld()
	{
		UWorld* World = GEditor ? GEditor->PlayWorld.Get() : nullptr;
		UDinkStorySubsystem* Story = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
		return Story && !Story->bNewGamePending ? World : nullptr;
	}

	/** The benchmark route's screens (Scripts/perf/make_route.py STOPS) and one walked neighbour of each kind. */
	const int32 GEntryScreens[] = { 438, 439, 440, 408, 312, 650, 530, 98, 579, 527 };

	class FDinkPerfScreenEntryCheck : public IAutomationLatentCommand
	{
	public:
		explicit FDinkPerfScreenEntryCheck(FAutomationTestBase* InTest) : Test(InTest) {}
		bool Update() override
		{
			if (Began == 0) Began = FPlatformTime::Seconds();
			if (FPlatformTime::Seconds() - Began > 240)
			{
				Test->AddError(FString::Printf(TEXT("screen entry check timed out at stop %d"), Stop));
				DinkPerf::SetSyncLoadCounting(false);
				return true;
			}
			UWorld* World = ReadyPlayWorld();
			UDinkGreyboxSubsystem* Grey = World ? World->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
			if (!Grey) return false;
			if (Stop < 0)
			{
				// let the start screen settle (its own dressing is begin-play work, not screen entry)
				if (++Frames < 60) return false;
				DinkPerf::SetSyncLoadCounting(true);
				Stop = 0;
				Frames = 0;
			}
			if (Stop >= int32(UE_ARRAY_COUNT(GEntryScreens)))
			{
				DinkPerf::SetSyncLoadCounting(false);
				Test->AddInfo(FString::Printf(TEXT("%d synchronous package loads while entering %d screens"), DinkPerf::GSyncLoadsCounted, int32(UE_ARRAY_COUNT(GEntryScreens))));
				for (const FString& P : DinkPerf::GSyncLoadPackages) Test->AddError(FString::Printf(TEXT("synchronous load on screen entry: %s"), *P));
				Test->TestEqual(TEXT("no synchronous package load on screen entry"), DinkPerf::GSyncLoadsCounted, 0);
				return true;
			}
			const int32 Target = GEntryScreens[Stop];
			if (!bIssued)
			{
				// Use the benchmark's dink.Goto placement. On raised floors (530 and 579)
				// the flat-floor target overlaps geometry and silently skips the stop.
				if (!Grey->GotoScreen(Target, 300.f, 200.f, false, /*bOntoDrawnGround*/ true))
				{
					Test->AddError(FString::Printf(TEXT("could not enter benchmark screen %d"), Target));
					++Stop;
					return false;
				}
				bIssued = true;
				Frames = Waited = 0;
				return false;
			}
			const ADinkScreenVolume* Current = Grey->GetCurrentScreen();
			if (Current && Current->ScreenNumber == Target) ++Frames;
			// stay 40 frames after the screen is entered: dressing, grass cells, corpses and swaps all run by then
			if (Frames > 40 || ++Waited > 600)
			{
				if (Frames <= 40) Test->AddError(FString::Printf(TEXT("screen %d did not stay current for 40 frames"), Target));
				++Stop;
				bIssued = false;
			}
			return false;
		}
	private:
		FAutomationTestBase* Test;
		double Began = 0;
		int32 Stop = -1, Frames = 0, Waited = 0;
		bool bIssued = false;
	};

	class FDinkPerfTickCheck : public IAutomationLatentCommand
	{
	public:
		explicit FDinkPerfTickCheck(FAutomationTestBase* InTest) : Test(InTest) {}
		bool Update() override
		{
			if (Began == 0) Began = FPlatformTime::Seconds();
			if (FPlatformTime::Seconds() - Began > 120) { Test->AddError(TEXT("tick check timed out")); return true; }
			UWorld* World = ReadyPlayWorld();
			if (!World || ++Frames < 90) return false;
			// What ticks on the generated world's static actors (placements, screen volumes, greybox screens) is the live
			// presentation of sprites, by design: creature bodies, humanoids, and the player blockers at 5 Hz. Anything else
			// ticking there is an error by name; the actors themselves must not tick; the per-frame set must stay bounded.
			// DinkFlickerLightComponent: the firelight of placed effect rows (PR #166: the burning house, hearths); a flicker is per frame
			// by nature and there are a dozen of them in the whole world
			static const TCHAR* const Allowed[] = { TEXT("DinkCreatureComponent"), TEXT("DinkCreatureClassComponent"), TEXT("DinkHumanoidComponent"), TEXT("DinkFlickerLightComponent") };
			int32 Actors = 0, TickingActors = 0, EveryFrame = 0, Slow = 0, StaticActorTicks = 0;
			TMap<FString, int32> ByClass, Unexpected;
			for (TActorIterator<AActor> It(World); It; ++It)
			{
				++Actors;
				const bool bStatic = It->IsA<ADinkPlaceholderActor>() || It->IsA<ADinkScreenVolume>() || It->IsA<ADinkGreyboxScreen>();
				if (It->IsActorTickEnabled())
				{
					++TickingActors;
					ByClass.FindOrAdd(It->GetClass()->GetName())++;
					if (bStatic && It->PrimaryActorTick.TickInterval < 0.1f) ++StaticActorTicks;
				}
				TInlineComponentArray<UActorComponent*> Components(*It);
				for (UActorComponent* C : Components)
				{
					if (!C->IsComponentTickEnabled()) continue;
					const FString Name = C->GetClass()->GetName();
					const bool bSlow = C->PrimaryComponentTick.TickInterval >= 0.1f;
					(bSlow ? Slow : EveryFrame)++;
					ByClass.FindOrAdd(Name)++;
					bool bAllowed = bSlow;   // a 5 Hz component (the player blockers) is not a per-frame cost
					for (const TCHAR* A : Allowed) bAllowed |= Name == A;
					if (bStatic && !bAllowed) Unexpected.FindOrAdd(Name)++;
				}
			}
			ByClass.ValueSort([](int32 A, int32 B) { return A > B; });
			FString Top;
			int32 Shown = 0;
			for (const TPair<FString, int32>& P : ByClass) { if (Shown++ < 12) Top += FString::Printf(TEXT("%s %d, "), *P.Key, P.Value); }
			Test->AddInfo(FString::Printf(TEXT("%d actors, %d ticking actors, %d components ticking every frame, %d at 10 Hz or less; most: %s"),
				Actors, TickingActors, EveryFrame, Slow, *Top));
			Test->TestEqual(TEXT("no placement, screen volume or greybox screen actor ticks every frame"), StaticActorTicks, 0);
			for (const TPair<FString, int32>& P : Unexpected)
				Test->AddError(FString::Printf(TEXT("%d %s components tick on placement/screen actors (not live sprite presentation)"), P.Value, *P.Key));
			// 644 screens with ~5,800 placements: the per-frame set stays with the live sprites, not with the map
			// (15 Nov 2026 benchmark: about 160 creature bodies, 11 authored creatures, a few humanoids)
			Test->TestTrue(FString::Printf(TEXT("components ticking every frame bounded (%d <= 800)"), EveryFrame), EveryFrame <= 800);
			Test->TestTrue(FString::Printf(TEXT("ticking actors bounded (%d <= 300)"), TickingActors), TickingActors <= 300);
			return true;
		}
	private:
		FAutomationTestBase* Test;
		double Began = 0;
		int32 Frames = 0;
	};

	class FDinkPerfRouteCheck : public IAutomationLatentCommand
	{
	public:
		FDinkPerfRouteCheck(FAutomationTestBase* InTest, FString InPrefix) : Test(InTest), Prefix(MoveTemp(InPrefix)) {}
		bool Update() override
		{
			if (Began == 0) Began = FPlatformTime::Seconds();
			if (FPlatformTime::Seconds() - Began > 120) { Test->AddError(TEXT("route check timed out")); return true; }
			UWorld* World = ReadyPlayWorld();
			if (!World) return false;
			if (!bStarted)
			{
				const FString Route = Prefix + TEXT("_route.txt");
				FFileHelper::SaveStringToFile(FString(TEXT("segment test:steady:start\nwait 0.5\nend\n")), *Route);
				GEngine->Exec(World, *FString::Printf(TEXT("dink.Perf.Route %s %s"), *Route, *Prefix));
				bStarted = true;
				return false;
			}
			const FString Summary = Prefix + TEXT("_summary.json");
			if (!IFileManager::Get().FileExists(*Summary)) return false;
			FString Json, Csv;
			Test->TestTrue(TEXT("summary readable"), FFileHelper::LoadFileToString(Json, *Summary));
			Test->TestTrue(TEXT("frames csv written"), FFileHelper::LoadFileToString(Csv, *(Prefix + TEXT("_frames.csv"))));
			TArray<FString> Lines;
			Csv.ParseIntoArrayLines(Lines);
			Test->TestTrue(FString::Printf(TEXT("frames recorded (%d)"), Lines.Num() - 1), Lines.Num() > 2);
			Test->TestTrue(TEXT("summary names the segment"), Json.Contains(TEXT("test:steady:start")));
			Test->TestTrue(TEXT("summary has percentiles"), Json.Contains(TEXT("p99_ms")));
			Test->TestTrue(TEXT("summary counts frames waiting for grass"), Json.Contains(TEXT("frames_grass_pending")));
			Test->TestTrue(TEXT("CSV reports per-frame ground cover backlog and distant details"),
				Lines.Num() && Lines[0].EndsWith(TEXT(",grass_pending,outer_detail_instances,ahead_detail_instances,far_detail_instances,grass_built_in_range,horizon_detail_instances,resident_grass_batches,trail_detail_instances,long_detail_instances,distant_detail_instances,path_detail_instances,pso_creates,pso_hitches,extended_path_instances")));
			if (Lines.Num() > 1)
			{
				TArray<FString> Header, Frame;
				Lines[0].ParseIntoArray(Header, TEXT(","), false);
				for (int32 Index = 1; Index < Lines.Num(); ++Index)
				{
					Lines[Index].ParseIntoArray(Frame, TEXT(","), false);
					Test->TestEqual(TEXT("frame and header have matching columns"), Frame.Num(), Header.Num());
				}
			}
			return true;
		}
	private:
		FAutomationTestBase* Test;
		FString Prefix;
		double Began = 0;
		bool bStarted = false;
	};

	/** What the family layer did on one screen: per placement its tags, card and every component it carries (name, class,
	 *  mesh, relative transform), per decor screen every instanced component (mesh, instance count, summed positions). */
	TArray<FString> FamilySignature(UWorld& World, int32 ScreenNumber)
	{
		TArray<FString> Out;
		auto Mesh = [](const UStaticMeshComponent* C) { return C && C->GetStaticMesh() ? C->GetStaticMesh()->GetPathName() : FString(TEXT("-")); };
		for (TActorIterator<ADinkPlaceholderActor> It(&World); It; ++It)
		{
			if (It->ScreenNumber != ScreenNumber) continue;
			FString Line = FString::Printf(TEXT("%s family=%d card=%d"), *It->GetName(), It->ActorHasTag(UDinkArtFamilySubsystem::FamilyTag),
				It->Card ? int32(It->Card->bHiddenInGame) : -1);
			TArray<FString> Parts;
			TInlineComponentArray<USceneComponent*> Components(*It);
			for (const USceneComponent* C : Components)
			{
				const FTransform T = C->GetRelativeTransform();
				Parts.Add(FString::Printf(TEXT("%s:%s:%s:%s:%s:%d"), *C->GetName(), *C->GetClass()->GetName(), *Mesh(Cast<UStaticMeshComponent>(C)),
					*T.GetLocation().ToCompactString(), *T.GetScale3D().ToCompactString(), C->bHiddenInGame));
			}
			Parts.Sort();
			Out.Add(Line + TEXT(" ") + FString::Join(Parts, TEXT(" ")));
		}
		for (TActorIterator<ADinkGreyboxScreen> It(&World); It; ++It)
		{
			if (It->ScreenNumber != ScreenNumber) continue;
			TInlineComponentArray<USceneComponent*> Components(*It);
			for (const USceneComponent* C : Components)
			{
				FString Line = FString::Printf(TEXT("%s/%s:%s:%s"), *It->GetName(), *C->GetName(), *C->GetClass()->GetName(), *Mesh(Cast<UStaticMeshComponent>(C)));
				if (const UInstancedStaticMeshComponent* I = Cast<UInstancedStaticMeshComponent>(C))
				{
					FVector Sum = FVector::ZeroVector;
					for (int32 N = 0; N < I->GetInstanceCount(); ++N) { FTransform T; I->GetInstanceTransform(N, T); Sum += T.GetLocation(); }
					Line += FString::Printf(TEXT(" n=%d sum=%s"), I->GetInstanceCount(), *Sum.ToCompactString());
				}
				Out.Add(Line);
			}
		}
		Out.Sort();
		return Out;
	}

	/** Two heavy screens of the benchmark (Terris and Stonebrook): A is dressed whole or piecewise, B begun piecewise and finished by ApplyScreen. */
	constexpr int32 GSplitScreenA = 530, GSplitScreenB = 438;
	struct FSplitResult { TArray<FString> A, B; int32 CountA = 0, CountB = 0, Calls = 0; bool bDone = false; };

	class FDinkPerfFamilySplitCheck : public IAutomationLatentCommand
	{
	public:
		FDinkPerfFamilySplitCheck(FAutomationTestBase* InTest, bool bInSplit, TSharedRef<FSplitResult> InOut) : Test(InTest), bSplit(bInSplit), Out(InOut) {}
		bool Update() override
		{
			if (Began == 0) Began = FPlatformTime::Seconds();
			if (FPlatformTime::Seconds() - Began > 120) { Test->AddError(TEXT("family split check timed out")); return true; }
			UWorld* World = ReadyPlayWorld();
			UDinkArtFamilySubsystem* Family = World ? World->GetSubsystem<UDinkArtFamilySubsystem>() : nullptr;
			const UDinkGreyboxSubsystem* Grey = World ? World->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
			if (!Family || !Grey || ++Frames < 30) return false;
			if (!Test->TestTrue(TEXT("family subsystem ready"), Family->IsReady())) return true;
			const int32 Current = Grey->GetCurrentScreen() ? Grey->GetCurrentScreen()->ScreenNumber : -1;
			if (Current == GSplitScreenA || Current == GSplitScreenB || Family->IsScreenStarted(GSplitScreenA) || Family->IsScreenStarted(GSplitScreenB))
			{
				Test->AddWarning(FString::Printf(TEXT("skipped: screen %d or %d already dressed at the start (current %d)"), GSplitScreenA, GSplitScreenB, Current));
				return true;
			}
			if (!bSplit)
			{
				Out->CountA = Family->ApplyScreen(GSplitScreenA);
				Out->CountB = Family->ApplyScreen(GSplitScreenB);
			}
			else
			{
				// a deadline already passed: every call dresses exactly one placement or decor screen
				int32 Calls = 0;
				for (;;)
				{
					++Calls;
					if (Family->ApplyScreenUntil(GSplitScreenA, 1e-9)) break;
					if (Calls == 1) Test->TestTrue(TEXT("begun piecewise: started, not applied"), Family->IsScreenStarted(GSplitScreenA) && !Family->IsScreenApplied(GSplitScreenA));
					if (Calls > 100000) { Test->AddError(TEXT("ApplyScreenUntil never finished")); return true; }
				}
				Out->Calls = Calls;
				Test->TestTrue(TEXT("applied once finished"), Family->IsScreenApplied(GSplitScreenA));
				Test->TestEqual(TEXT("a finished screen dresses nothing more"), Family->ApplyScreen(GSplitScreenA), 0);
				Test->TestFalse(TEXT("one step of B does not finish it"), Family->ApplyScreenUntil(GSplitScreenB, 1e-9));
				Out->CountB = Family->ApplyScreen(GSplitScreenB);
				Test->TestTrue(TEXT("ApplyScreen finished B at once"), Family->IsScreenApplied(GSplitScreenB));
			}
			Out->A = FamilySignature(*World, GSplitScreenA);
			Out->B = FamilySignature(*World, GSplitScreenB);
			Out->bDone = true;
			return true;
		}
	private:
		FAutomationTestBase* Test;
		bool bSplit;
		TSharedRef<FSplitResult> Out;
		double Began = 0;
		int32 Frames = 0;
	};

	class FDinkPerfFamilySplitCompare : public IAutomationLatentCommand
	{
	public:
		FDinkPerfFamilySplitCompare(FAutomationTestBase* InTest, TSharedRef<FSplitResult> InWhole, TSharedRef<FSplitResult> InSplit) : Test(InTest), Whole(InWhole), Split(InSplit) {}
		bool Update() override
		{
			if (!Whole->bDone || !Split->bDone) return true;   // skipped or failed above
			Test->AddInfo(FString::Printf(TEXT("screen %d: %d placements dressed whole, %d calls piecewise; screen %d: %d whole, %d (one step + ApplyScreen)"),
				GSplitScreenA, Whole->CountA, Split->Calls, GSplitScreenB, Whole->CountB, Split->CountB));
			Test->TestTrue(TEXT("screen A has family art to dress"), Whole->CountA > 1);
			Test->TestTrue(TEXT("piecewise took more than one call"), Split->Calls > 1);
			Test->TestTrue(TEXT("B: the one step plus ApplyScreen's rest = the whole count"), Whole->CountB - Split->CountB >= 0 && Whole->CountB - Split->CountB <= 1);
			for (const TPair<const TArray<FString>*, const TArray<FString>*>& P : {TPair<const TArray<FString>*, const TArray<FString>*>(&Whole->A, &Split->A), TPair<const TArray<FString>*, const TArray<FString>*>(&Whole->B, &Split->B)})
			{
				Test->TestEqual(TEXT("same number of signature lines"), P.Value->Num(), P.Key->Num());
				int32 Diffs = 0;
				for (int32 I = 0; I < FMath::Min(P.Key->Num(), P.Value->Num()); ++I)
					if ((*P.Key)[I] != (*P.Value)[I] && ++Diffs <= 5) Test->AddError(FString::Printf(TEXT("whole: %s\n piecewise: %s"), *(*P.Key)[I], *(*P.Value)[I]));
				Test->TestEqual(TEXT("dressed piecewise = dressed whole"), Diffs, 0);
			}
			return true;
		}
	private:
		FAutomationTestBase* Test;
		TSharedRef<FSplitResult> Whole, Split;
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkPerfScopeTest, "Dink.Perf.Scope.CountsGameThreadCalls", DINK_TEST_FLAGS)
bool FDinkPerfScopeTest::RunTest(const FString&)
{
	PerfProbeFunction();
	const DinkPerf::FScopeStat* Stat = FindStat(TEXT("Dink_Test_PerfProbe"));
	if (!TestNotNull(TEXT("the scope registers itself on first use"), Stat)) return false;
	const uint64 Calls = Stat->Calls;
	const uint64 Cycles = Stat->Cycles;
	for (int32 I = 0; I < 3; ++I) PerfProbeFunction();
	TestEqual(TEXT("three more calls counted"), int64(Stat->Calls), int64(Calls + 3));
	const double Ms = FPlatformTime::ToMilliseconds64(Stat->Cycles - Cycles);
	TestTrue(FString::Printf(TEXT("time accumulates (%.3f ms for three 0.5 ms calls)"), Ms), Ms >= 1.4);
	TestTrue(TEXT("longest call recorded"), FPlatformTime::ToMilliseconds64(Stat->MaxCycles) >= 0.45);
	// a scope entered on another thread is traced but not counted (the totals are game-thread only)
	const uint64 Before = Stat->Calls;
	Async(EAsyncExecution::Thread, [] { PerfProbeFunction(); }).Wait();   // its own thread: a task could be retracted onto this one
	TestEqual(TEXT("a call on a worker thread is not counted"), int64(Stat->Calls), int64(Before));
	int32 Registered = 0;
	for (const DinkPerf::FScopeStat* S = DinkPerf::FirstStat(); S; S = S->Next) Registered += FCString::Strcmp(S->Name, TEXT("Dink_Test_PerfProbe")) == 0;
	TestEqual(TEXT("one registration per call site"), Registered, 1);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkPerfScreenEntryTest, "Dink.Perf.ScreenEntry.NoSyncLoads", DINK_TEST_FLAGS)
bool FDinkPerfScreenEntryTest::RunTest(const FString&)
{
	if (!LoadGreyboxWorld(*this)) return true;
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkPerfScreenEntryCheck(this));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkPerfTickTest, "Dink.Perf.Tick.Bounded", DINK_TEST_FLAGS)
bool FDinkPerfTickTest::RunTest(const FString&)
{
	if (!LoadGreyboxWorld(*this)) return true;
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkPerfTickCheck(this));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkPerfRouteTest, "Dink.Perf.Route.WritesSummary", DINK_TEST_FLAGS)
bool FDinkPerfRouteTest::RunTest(const FString&)
{
	if (!LoadGreyboxWorld(*this)) return true;
	const FString Prefix = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Automation/DinkPerfRouteTest"));
	IFileManager::Get().Delete(*(Prefix + TEXT("_summary.json")));
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkPerfRouteCheck(this, Prefix));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkPerfFamilySplitTest, "Dink.Perf.FamilySplit.SameAsWhole", DINK_TEST_FLAGS)
bool FDinkPerfFamilySplitTest::RunTest(const FString&)
{
	if (!LoadGreyboxWorld(*this)) return true;
	TSharedRef<FSplitResult> Whole = MakeShared<FSplitResult>(), Split = MakeShared<FSplitResult>();
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkPerfFamilySplitCheck(this, false, Whole));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkPerfFamilySplitCheck(this, true, Split));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FDinkPerfFamilySplitCompare(this, Whole, Split));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkPerfCookedReadCacheTest, "Dink.Perf.CookedReadCache.SameAsFresh", DINK_TEST_FLAGS)
bool FDinkPerfCookedReadCacheTest::RunTest(const FString&)
{
	UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Dink/Props/Stonebrook/PhotorealBarrelV1/SM_Barrel_Oak_01.SM_Barrel_Oak_01"));
	if (!TestNotNull(TEXT("actual family kit barrel"), Mesh)) return false;
	FAssetCompilingManager::Get().FinishAllCompilation();
	if (!TestNotNull(TEXT("actual barrel body setup"), Mesh->GetBodySetup())) return false;
	Mesh->GetBodySetup()->CreatePhysicsMeshes();
	IConsoleVariable* Fixes = IConsoleManager::Get().FindConsoleVariable(TEXT("dink.Perf.Fixes"));
	if (!TestNotNull(TEXT("dink.Perf.Fixes registered"), Fixes)) return false;
	const int32 Was = Fixes->GetInt();
	ON_SCOPE_EXIT { Fixes->Set(Was, ECVF_SetByCode); };
	auto Read = [&](int32 FixesValue, FDinkFamilyFittedGeometry& Out, double& Ms)
	{
		Fixes->Set(FixesValue, ECVF_SetByCode);
		FString Error;
		const double T0 = FPlatformTime::Seconds();
		const bool bOk = DinkFamilyCollisionFit::ReadCookedGeometry(*Mesh, Out, Error);
		Ms = (FPlatformTime::Seconds() - T0) * 1000.0;
		if (!bOk) AddError(Error);
		return bOk;
	};
	auto Same = [&](const TCHAR* What, const FDinkFamilyFittedGeometry& A, const FDinkFamilyFittedGeometry& B)
	{
		TestEqual(FString::Printf(TEXT("%s: cooked identity"), What), B.CookedGeometrySha1, A.CookedGeometrySha1);
		TestEqual(FString::Printf(TEXT("%s: canonical surface"), What), B.CanonicalSurfaceSha1, A.CanonicalSurfaceSha1);
		TestTrue(FString::Printf(TEXT("%s: same mesh and body"), What), B.Mesh == A.Mesh && B.BodySetup == A.BodySetup && B.BodySetupGuid == A.BodySetupGuid);
		TestTrue(FString::Printf(TEXT("%s: same vertices, triangles, materials, UCX"), What), B.Vertices == A.Vertices && B.Triangles == A.Triangles
			&& B.MaterialIndices == A.MaterialIndices && B.AuthoredUCXVertices == A.AuthoredUCXVertices);
		TestTrue(FString::Printf(TEXT("%s: same flags and bounds"), What), B.bDoubleSided == A.bDoubleSided && B.bCullsBackFaceRaycast == A.bCullsBackFaceRaycast
			&& B.bSourceCullsBackFaceRaycast == A.bSourceCullsBackFaceRaycast && B.RenderBounds.Equals(A.RenderBounds, 0.0));
	};
	FDinkFamilyFittedGeometry Fresh, First, Kept;
	double FreshMs = 0, FirstMs = 0, KeptMs = 0;
	if (!Read(0, Fresh, FreshMs) || !Read(1, First, FirstMs) || !Read(1, Kept, KeptMs)) return false;
	TestEqual(TEXT("the photoreal barrel's full cooked surface"), Fresh.Triangles.Num(), 16648);
	Same(TEXT("first read with the cache on"), Fresh, First);
	Same(TEXT("read kept by identity"), Fresh, Kept);
	AddInfo(FString::Printf(TEXT("cooked read: fresh %.2f ms, first %.2f ms, kept %.3f ms"), FreshMs, FirstMs, KeptMs));
	TestTrue(FString::Printf(TEXT("the kept read is at least 10x faster than a fresh one (%.3f vs %.2f ms)"), KeptMs, FreshMs), KeptMs * 10.0 < FreshMs);
	return true;
}
