// Dink.Probe.HealerStandSpot (alpha bug A68): the probe bot talks to the healers' counters from the room's floor, not from inside the
// house's west wall. Headless, on the real map data of SCR_033 (Terris, s2-healp) and SCR_195 (Windemere, s4-healp).

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "UObject/Package.h"
#include "Engine/GameInstance.h"
#include "DinkDirector.h"
#include "DinkFactSubsystem.h"
#include "DinkGameplay.h"
#include "DinkProbeStandSpot.h"
#include "DinkStorySubsystem.h"
#include "DinkWorldStateSubsystem.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkProbeHealerStandSpotTest, "Dink.Probe.HealerStandSpot",
	EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter)
bool FDinkProbeHealerStandSpotTest::RunTest(const FString& Parameters)
{
	UGameInstance* GI = NewObject<UGameInstance>(GetTransientPackage());
	UDinkFactSubsystem* Facts = NewObject<UDinkFactSubsystem>(GI);
	FString Error;
	TestTrue(TEXT("facts table loads"), Facts->LoadInitialFactsFromFile(UDinkFactSubsystem::GetDefaultInitialFactsPath(), &Error));
	UDinkWorldStateSubsystem* World = NewObject<UDinkWorldStateSubsystem>(GI);
	UDinkStorySubsystem* S = NewObject<UDinkStorySubsystem>(GI);
	TestTrue(FString::Printf(TEXT("story loads (%s)"), *Error), S->SetupStandalone(Facts, World, &Error));
	S->StorySeed = 1997;
	S->ResetRuntime();
	S->bInstantMode = true;
	UDinkDirector* D = S->GetDirector();
	UDinkGameplay* G = S->GetGameplay();
	if (!TestTrue(TEXT("gameplay data loaded"), G && G->HasData()))
	{
		return false;
	}
	G->Adaptation.bEnabled = false;
	struct FCase { int32 Screen; const TCHAR* Script; };
	for (const FCase& C : { FCase{ 33, TEXT("s2-healp") }, FCase{ 195, TEXT("s4-healp") } })
	{
		S->OnScreenEntered(C.Screen);
		S->RunUntilIdle();
		const int32 Counter = D->HandleForPlacement(C.Screen, 19);
		const FDinkSprite* T = D->FindSprite(Counter);
		if (!TestTrue(FString::Printf(TEXT("S%03d_P19 is the healer's counter (%s)"), C.Screen, C.Script), T && T->Script == FName(C.Script)))
		{
			continue;
		}
		int32 L = 0, Tp = 0, R = 0, B = 0;
		TestTrue(TEXT("the counter has a box"), G->GetHardbox(*T, L, Tp, R, B));
		// The house's west wall pieces (seq 31 frame 23 at x 128: P08, P11, P12): the room starts east of their boxes.
		int32 WallRight = 0;
		for (const int32 Piece : { 8, 11, 12 })
		{
			int32 WL = 0, WT = 0, WR = 0, WB = 0;
			if (const FDinkSprite* W = D->FindSprite(D->HandleForPlacement(C.Screen, Piece)); W && G->GetHardbox(*W, WL, WT, WR, WB))
			{
				WallRight = FMath::Max(WallRight, WR);
			}
		}
		TestTrue(TEXT("the west wall's box is known"), WallRight > 0);
		TestTrue(FString::Printf(TEXT("SCR_%03d: the old stand-by spot (25 px west of the counter, x %d) is not in the room (wall to x %d)"), C.Screen, L - 25, WallRight),
			L - 25 < WallRight);
		double X = 0.0, Y = 0.0;
		TestTrue(TEXT("a spot south of the counter"), DinkProbeStandSpot::SouthOf(*G, *T, 6, X, Y));
		AddInfo(FString::Printf(TEXT("SCR_%03d: counter box x %d..%d y %d..%d; stand-by spot %.0f,%.0f"), C.Screen, L, R, Tp, B, X, Y));
		TestTrue(FString::Printf(TEXT("SCR_%03d: the spot is in the room, east of the wall"), C.Screen), X > WallRight);
		TestEqual(FString::Printf(TEXT("SCR_%03d: the spot is walkable 1997 ground"), C.Screen), G->GetHard(C.Screen, FMath::RoundToInt32(X), FMath::RoundToInt32(Y)), 0);
		FDinkSprite& Dink = D->GetDink();
		Dink.Screen = C.Screen;
		Dink.X = X;
		Dink.Y = Y;
		Dink.Dir = 6;
		TestEqual(FString::Printf(TEXT("SCR_%03d: facing east from there, as before, the 1997 talk rule finds the counter"), C.Screen), G->FindTalkTarget(1), Counter);
	}
	return true;
}

#endif
