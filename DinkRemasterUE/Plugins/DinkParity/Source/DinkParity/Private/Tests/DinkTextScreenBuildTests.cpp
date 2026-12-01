// Dink.Narrative.Text.ScreenBuildKillsTexts (alpha bug A60): a full screen build kills every text that is not live.
// 1997: BuildScreenBackground's full rebuild (source/dink/dink.cpp:6743-6750) runs `while (kill_last_sprite());` (6158-6186), which
// deactivates every active sprite but sprite 1 and the `live` ones; only say_stop_xy makes its text live (7977). s3-st2.c (SCR_097's base
// script) puts "The best in bows" on the wall with say_xy and sp_kill(&text, 0), so the text has no kill timer: before the fix it stayed on
// screen after Dink left the shop and was still drawn at the goblin gate (rendered probe chapter 5).

#include "DinkTestHelpers.h"
#include "DinkDirector.h"
#include "DinkFactSubsystem.h"
#include "DinkGameplay.h"
#include "DinkNarrativeTypes.h"
#include "DinkStorySubsystem.h"
#include "DinkWorldStateSubsystem.h"

namespace DinkTextScreenBuildTest
{
	const FDinkActiveText* FindByText(const UDinkStorySubsystem* S, const TCHAR* Text)
	{
		return S->GetActiveTexts().FindByPredicate([Text](const FDinkActiveText& T) { return T.Text == Text; });
	}

	FDinkStoryLine Line(const TCHAR* SayCall, const TCHAR* Text, bool bXY)
	{
		FDinkStoryLine L;
		L.Kind = EDinkLineKind::Spoken;
		L.SayCall = FName(SayCall);
		L.Text = Text;
		L.bHasXY = bXY;
		L.X = 20;
		L.Y = 380;
		return L;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkTextScreenBuildTest, "Dink.Narrative.Text.ScreenBuildKillsTexts", DINK_TEST_FLAGS)
bool FDinkTextScreenBuildTest::RunTest(const FString& Parameters)
{
	using namespace DinkTextScreenBuildTest;
	UGameInstance* GI = DinkTest::MakeOuterGameInstance();
	UDinkFactSubsystem* Facts = NewObject<UDinkFactSubsystem>(GI);
	FString Error;
	TestTrue(TEXT("facts table loads"), Facts->LoadInitialFactsFromFile(UDinkFactSubsystem::GetDefaultInitialFactsPath(), &Error));
	UDinkWorldStateSubsystem* World = NewObject<UDinkWorldStateSubsystem>(GI);
	UDinkStorySubsystem* S = NewObject<UDinkStorySubsystem>(GI);
	TestTrue(FString::Printf(TEXT("story loads (%s)"), *Error), S->SetupStandalone(Facts, World, &Error));
	S->StorySeed = 1997;
	S->ResetRuntime();
	UDinkGameplay* G = S->GetGameplay();
	if (!TestTrue(TEXT("gameplay data loaded (Scripts/sync_gameplay_data.py)"), G && G->HasData()))
	{
		return false;
	}
	G->Adaptation.bEnabled = false;
	G->SetRandomSeed(1997);

	// Arturous's bow shop: its base script's main writes the sign with say_xy and takes its kill timer away.
	S->OnScreenEntered(97);
	S->RunUntilIdle();
	const FDinkActiveText* Sign = FindByText(S, TEXT("The best in bows"));
	if (!TestNotNull(TEXT("SCR_097's s3-st2 main shows the say_xy sign"), Sign))
	{
		return false;
	}
	TestEqual(TEXT("the sign is a 1000-owned _xy text"), Sign->Owner, int32(UDinkDirector::HandleNoSprite));
	const int32 SignHandle = Sign->Handle;
	S->Advance(10.0);
	TestNotNull(TEXT("sp_kill(&text, 0): the sign is still up after 10 s on its own screen"), FindByText(S, TEXT("The best in bows")));

	// Three more texts on the same screen: Dink's say, a say_xy, and a say_stop_xy (the only live text).
	S->ShowText(Line(TEXT("say"), TEXT("Dink says something"), false), 1, 0);
	S->ShowText(Line(TEXT("say_xy"), TEXT("A plain xy text"), true), UDinkDirector::HandleNoSprite, 0);
	const int32 LiveHandle = S->ShowText(Line(TEXT("say_stop_xy"), TEXT("A live xy text"), true), UDinkDirector::HandleNoSprite, 0);
	TestEqual(TEXT("four texts on SCR_097"), S->GetActiveTexts().Num(), 4);

	// Leaving the shop: a full screen build.
	S->OnScreenEntered(96);
	S->RunUntilIdle();
	TestNull(TEXT("the say_xy sign is killed by the screen build (A60)"), FindByText(S, TEXT("The best in bows")));
	TestNull(TEXT("Dink's say text is killed by the screen build"), FindByText(S, TEXT("Dink says something")));
	TestNull(TEXT("a plain say_xy text is killed by the screen build"), FindByText(S, TEXT("A plain xy text")));
	const FDinkActiveText* Live = FindByText(S, TEXT("A live xy text"));
	TestNotNull(TEXT("the say_stop_xy text is live and survives (D:7977)"), Live);
	TestTrue(TEXT("the live text keeps its handle"), Live && Live->Handle == LiveHandle);
	const FDinkSprite* Old = S->GetDirector()->FindSprite(SignHandle);
	TestTrue(TEXT("the sign's sprite slot is no text any more"), !Old || !Old->bText);
	return true;
}
