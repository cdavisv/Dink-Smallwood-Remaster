// Dink.Gameplay.Init.ReloadActiveSequence (alpha bug A96): init("load_sequence_now ...") for a sequence dink.ini already defines.
// figure_out (source/dink/dink.cpp:2343-2366) reads the line (ReadFromLoadSequenceString, 2165-2226), frees the sequence and reloads it
// (ReloadSequence, 2229): every picture gets the line's hardbox (LoadSpriteSingleFrame, 1899-1922: x from the line when its right > 0,
// else +-width/4; y from the line when its bottom > 0, else +-height/10). The reload does not run setup_anim again (2025), so frame delays
// and special frames stay. Before, the remaster read only lines for sequences dink.ini lacks, so Seth's walks kept the green gnome's boxes.

#include "DinkTestHelpers.h"
#include "DinkDirector.h"
#include "DinkFactSubsystem.h"
#include "DinkGameplay.h"
#include "DinkStorySubsystem.h"
#include "DinkWorldStateSubsystem.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkInitReloadTest, "Dink.Gameplay.Init.ReloadActiveSequence", DINK_TEST_FLAGS)
bool FDinkInitReloadTest::RunTest(const FString& Parameters)
{
	UGameInstance* GI = DinkTest::MakeOuterGameInstance();
	UDinkFactSubsystem* Facts = NewObject<UDinkFactSubsystem>(GI);
	FString Error;
	TestTrue(TEXT("facts table loads"), Facts->LoadInitialFactsFromFile(UDinkFactSubsystem::GetDefaultInitialFactsPath(), &Error));
	UDinkWorldStateSubsystem* World = NewObject<UDinkWorldStateSubsystem>(GI);
	UDinkStorySubsystem* S = NewObject<UDinkStorySubsystem>(GI);
	TestTrue(FString::Printf(TEXT("story loads (%s)"), *Error), S->SetupStandalone(Facts, World, &Error));
	S->ResetRuntime();
	UDinkDirector* D = S->GetDirector();
	UDinkGameplay* G = S->GetGameplay();
	if (!TestTrue(TEXT("gameplay data loaded"), G && G->HasData()))
	{
		return false;
	}
	const FDinkGameplayData& Data = G->GetData();
	auto Box = [&Data](int32 Seq, int32 Frame) { const FDinkFrameInfo* F = Data.FindFrame(Seq, Frame); return F ? FIntRect(F->Left, F->Top, F->Right, F->Bottom) : FIntRect(-999, -999, -999, -999); };
	auto Run = [D](const TCHAR* Line)
	{
		FDinkScriptInstance Caller;
		Caller.Id = 900201;
		Caller.Sprite = 1000;
		D->Execute(Caller, FDinkStoryLine::Parse(FString::Printf(TEXT(">> init \"%s\""), Line), { TEXT("cmd"), TEXT("src:1") }));
	};

	// Seth's walks (s7-mil.c:9-12) over the green gnome's (dink.ini 590-593).
	TestEqual(TEXT("dink.ini: 581 is the green gnome's walk box"), Box(581, 1), FIntRect(-15, -7, 17, 17));
	Run(TEXT("load_sequence_now graphics\\effects\\magic\\seth1w 581 75 43 133 -19 -16 23 16"));
	Run(TEXT("load_sequence_now graphics\\effects\\magic\\seth3w 583 75 44 126 -21 -21 19 16"));
	for (const int32 Frame : { 1, 5, 10 })
	{
		TestEqual(FString::Printf(TEXT("581 frame %d: Seth's box"), Frame), Box(581, Frame), FIntRect(-19, -16, 23, 16));
	}
	TestEqual(TEXT("583 frame 1: Seth's box"), Box(583, 1), FIntRect(-21, -21, 19, 16));
	TestEqual(TEXT("the delay stays"), Data.FrameDelay(581, 1), 75);

	// The sword's attack line for 102 (item-sw1.c): the box changes, the hit frame stays.
	const int32 Hit0 = Data.HitFrameDelayMs(102);
	Run(TEXT("load_sequence_now graphics\\dink\\sword\\hit\\d-sa2- 102 75 52 92 -23 -12 24 11"));
	TestEqual(TEXT("102: the sword's box"), Box(102, 1), FIntRect(-23, -12, 24, 11));
	TestEqual(TEXT("102: the special (hit) frame and its timing stay"), Data.HitFrameDelayMs(102), Hit0);

	// The boots' lines without a box (item-bt.c): guessed from the picture, -+width/4 and -+height/10.
	const FDinkFrameInfo* W1 = Data.FindFrame(71, 1);
	const int32 Width = W1 ? W1->Width : 0, Height = W1 ? W1->Height : 0;
	Run(TEXT("load_sequence_now graphics\\dink\\walk\\ds-w1- 71 35 38 72"));
	TestEqual(TEXT("71 without a box: guessed from the picture"), Box(71, 1), FIntRect(-(Width / 4), -(Height / 10), Width / 4, Height / 10));
	TestEqual(TEXT("a non-animation line changes nothing"), G->ApplyInitLine(TEXT("load_sequence_now graphics\\foo 581 NOTANIM")), false);

	// Lines are kept in the order of their last use, so a loaded game ends as the session did.
	Run(TEXT("load_sequence_now graphics\\effects\\magic\\seth1w 581 75 43 133 -19 -16 23 16"));
	TestEqual(TEXT("a line used again moves to the end"), D->InitLines.Last(), FString(TEXT("load_sequence_now graphics\\effects\\magic\\seth1w 581 75 43 133 -19 -16 23 16")));
	const TSharedPtr<FJsonObject> Saved = D->SaveState();
	// A save without these lines: dink.ini's boxes come back.
	G->RestoreInitSequences();
	TestEqual(TEXT("restored: 581 is dink.ini's again"), Box(581, 1), FIntRect(-15, -7, 17, 17));
	TestEqual(TEXT("restored: 102 is dink.ini's again"), Box(102, 1) == FIntRect(-23, -12, 24, 11), false);
	// Loading the saved state applies its lines again.
	D->LoadState(Saved);
	TestEqual(TEXT("loaded: 581 is Seth's"), Box(581, 1), FIntRect(-19, -16, 23, 16));
	TestEqual(TEXT("loaded: 102 is the sword's"), Box(102, 1), FIntRect(-23, -12, 24, 11));
	TestEqual(TEXT("loaded: 71 is guessed again"), Box(71, 1), FIntRect(-(Width / 4), -(Height / 10), Width / 4, Height / 10));
	return true;
}
