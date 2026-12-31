// Dink.Save.SlotInfoAsOriginal: the save machine's and the load menus' slot lines (&savegameinfo). The original writes
// "Slot N - H:MM - Level L" for a used slot (dink.cpp:4093-4106: the save's play minutes, g_playerInfo.minutes, and its save info,
// "Level &level" in the base game, dink.cpp:17729 and 1066-1069) and "Slot N - Empty" for a free one. The remaster said
// "Slot N - Saved game" for every used slot, so a player could not tell ten saves apart (playthrough QA, 15 Nov 2026).

#include "DinkTestHelpers.h"
#include "DinkDirector.h"
#include "DinkFactSubsystem.h"
#include "DinkSaveGame.h"
#include "DinkStorySubsystem.h"
#include "DinkWorldStateSubsystem.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/ScopeExit.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkSaveSlotInfoTest, "Dink.Save.SlotInfoAsOriginal", DINK_TEST_FLAGS)
bool FDinkSaveSlotInfoTest::RunTest(const FString& Parameters)
{
	TestEqual(TEXT("a free slot"), UDinkDirector::SaveGameInfo(4, nullptr), FString(TEXT("Slot 4 - Empty")));

	UGameInstance* GI = DinkTest::MakeOuterGameInstance();
	UDinkFactSubsystem* Facts = NewObject<UDinkFactSubsystem>(GI);
	FString Error;
	TestTrue(TEXT("facts load"), Facts->LoadInitialFactsFromFile(UDinkFactSubsystem::GetDefaultInitialFactsPath(), &Error));
	UDinkStorySubsystem* Story = NewObject<UDinkStorySubsystem>(GI);
	if (!TestTrue(TEXT("story loads"), Story->SetupStandalone(Facts, NewObject<UDinkWorldStateSubsystem>(GI), &Error))) return false;

	// The story's own save state (the key the slot line reads): 90 s of story clock, level 4.
	Story->Advance(90.0);
	UDinkSaveGame* Save = NewObject<UDinkSaveGame>(GI);
	Story->CaptureToSave(Save);
	Save->Facts.Add(TEXT("level"), 4);
	TestEqual(TEXT("a used slot: play time and level"), UDinkDirector::SaveGameInfo(3, Save), FString(TEXT("Slot 3 - 0:01 - Level 4")));

	// 1 h 12 min 30 s; the Ink state is a string inside the JSON, so an escaped "nowMs" in it is not the clock.
	UDinkSaveGame* Long = NewObject<UDinkSaveGame>(GI);
	Long->SubsystemState.Add(TEXT("narrative"), TEXT("{\"version\":1,\"ink\":\"{\\\"nowMs\\\":5}\",\"nowMs\": 4350000.5}"));
	Long->Facts.Add(TEXT("level"), 7);
	TestEqual(TEXT("hours and minutes"), UDinkDirector::SaveGameInfo(1, Long), FString(TEXT("Slot 1 - 1:12 - Level 7")));

	// A save with no story state (an old or foreign file) still reads as used, at 0:00.
	UDinkSaveGame* Bare = NewObject<UDinkSaveGame>(GI);
	Bare->Facts.Add(TEXT("level"), 2);
	TestEqual(TEXT("no clock"), UDinkDirector::SaveGameInfo(10, Bare), FString(TEXT("Slot 10 - 0:00 - Level 2")));
	return true;
}

// Dink.Save.Autosave: the remaster's own file is offered on the Continue page and on top of the 1997 load menus, never by a save machine,
// and nothing is saved while something is going on.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkAutosaveTest, "Dink.Save.Autosave", DINK_TEST_FLAGS)
bool FDinkAutosaveTest::RunTest(const FString& Parameters)
{
	UGameInstance* GI = DinkTest::MakeOuterGameInstance();
	UDinkFactSubsystem* Facts = NewObject<UDinkFactSubsystem>(GI);
	FString Error;
	TestTrue(TEXT("facts load"), Facts->LoadInitialFactsFromFile(UDinkFactSubsystem::GetDefaultInitialFactsPath(), &Error));
	UDinkStorySubsystem* Story = NewObject<UDinkStorySubsystem>(GI);
	if (!TestTrue(TEXT("story loads"), Story->SetupStandalone(Facts, NewObject<UDinkWorldStateSubsystem>(GI), &Error))) return false;
	Story->ResetRuntime();
	Story->bNewGamePending = false;

	// A player's own autosave in this project stays as it is.
	const FString Slot = UDinkStorySubsystem::AutosaveSlotName();
	TArray<uint8> Before;
	const bool bHad = UGameplayStatics::LoadDataFromSlot(Before, Slot, 0);
	ON_SCOPE_EXIT
	{
		if (bHad) UGameplayStatics::SaveDataToSlot(Before, Slot, 0);
		else UGameplayStatics::DeleteGameInSlot(Slot, 0);
	};
	TestFalse(TEXT("automation sees no autosave unless it asks"), Story->HasAutosave());

	Facts->SetFact(TEXT("lifemax"), 10);
	Facts->SetFact(TEXT("life"), 10);
	Facts->SetFact(TEXT("level"), 3);
	Facts->SetFact(TEXT("update_status"), 1);
	Story->Advance(61.0);
	TestTrue(TEXT("calm: Dink stands on the road"), Story->IsCalmForAutosave());
	Facts->SetFact(TEXT("life"), 3);
	TestFalse(TEXT("not with a sliver of life"), Story->IsCalmForAutosave());
	Facts->SetFact(TEXT("life"), 10);
	Facts->SetFact(TEXT("update_status"), 0);
	TestFalse(TEXT("not in a cutscene that hid the status bar"), Story->IsCalmForAutosave());
	Facts->SetFact(TEXT("update_status"), 1);

	UDinkSaveGame* Save = NewObject<UDinkSaveGame>(GI);
	Story->CaptureToSave(Save);
	Save->Facts.Add(TEXT("level"), 3);
	TArray<uint8> Bytes;
	TestTrue(TEXT("written"), UDinkSaveGame::SaveToBytes(Save, Bytes) && UGameplayStatics::SaveDataToSlot(Bytes, Slot, 0));
	Story->bAutosaveForTests = true;
	TestTrue(TEXT("there is an autosave"), Story->HasAutosave());

	// escape.c: "Load a previously saved game" lists the ten slots and "Nevermind".
	TestTrue(TEXT("escape.c runs"), Story->StartProcedure(TEXT("escape"), TEXT("main"), 1000) > 0);
	Story->Advance(0.1);
	TestFalse(TEXT("not with a menu up"), Story->IsCalmForAutosave());
	if (TestNotNull(TEXT("the main menu"), Story->GetActiveMenu()))
	{
		TestEqual(TEXT("which has nothing added"), Story->GetActiveMenu()->Choices.Num(), 6);
		TestTrue(TEXT("Load"), Story->Choose(0));
		Story->Advance(0.1);
		const FDinkMenu* Menu = Story->GetActiveMenu();
		if (TestNotNull(TEXT("the load menu"), Menu) && TestEqual(TEXT("autosave, ten slots, Nevermind"), Menu->Choices.Num(), 12))
		{
			TestEqual(TEXT("the autosave comes first"), Menu->Choices[0].Text, FString(TEXT("Autosave - 0:01 - Level 3")));
			TestTrue(TEXT("then slot 1"), Menu->Choices[1].Text.StartsWith(TEXT("Slot 1 - ")));
			TestTrue(TEXT("Nevermind is still the script's own last choice"), Story->Choose(11));
			Story->Advance(0.1);
			TestTrue(TEXT("and goes back to the main menu"), Story->GetActiveMenu() && Story->GetActiveMenu()->Choices.Num() == 6);
		}
	}
	Story->ResetRuntime();

	// savebot.c writes into the slot the player picks.
	TestTrue(TEXT("the save machine runs"), Story->StartProcedure(TEXT("savebot"), TEXT("talk"), 1000) > 0);
	for (int32 I = 0; I < 200 && !Story->GetActiveMenu(); ++I) { Story->Advance(0.1); Story->SkipDialogue(); }
	if (TestNotNull(TEXT("its menu"), Story->GetActiveMenu()))
	{
		if (!Story->GetActiveMenu()->Choices[0].Text.StartsWith(TEXT("Slot 1 - ")))
		{
			Story->Choose(0);
			for (int32 I = 0; I < 200 && !Story->GetActiveMenu(); ++I) { Story->Advance(0.1); Story->SkipDialogue(); }
		}
		TestTrue(TEXT("a save machine offers the ten slots only"), Story->GetActiveMenu() && Story->GetActiveMenu()->Choices[0].Text.StartsWith(TEXT("Slot 1 - ")));
	}
	Story->ResetRuntime();

	// The Continue page.
	TestTrue(TEXT("title"), Story->OpenTitle());
	TestTrue(TEXT("Continue"), Story->ChooseTitleRow(1));
	const TArray<FString> Rows = Story->GetTitleRows();
	TestEqual(TEXT("autosave, ten slots and Back"), Rows.Num(), 12);
	TestTrue(TEXT("the autosave comes first"), Rows[0].StartsWith(TEXT("Autosave - ")) && Rows[1].StartsWith(TEXT("Slot 1 - ")));
	TestTrue(TEXT("and can be picked"), Story->IsTitleRowEnabled(0));
	return true;
}
