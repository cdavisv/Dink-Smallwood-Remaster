// The autosave (REMASTER_PLAN.md: "autosave is added"). The 1997 game saves only at its ten save machines, and those work as they did;
// this writes one more file beside their ten slots, some seconds after Dink has reached another screen and nothing is going on, so that a
// death on the road does not cost the evening. It is offered on the title's Continue page and at the top of the two 1997 load menus
// (dinfo.c after a death, escape.c), never at a save machine, whose slots stay the player's own.
//
// Real games only: never under automation, the probe, or the capture and benchmark launches that show no title (ShouldShowTitle).
#include "DinkStorySubsystem.h"
#include "DinkDirector.h"
#include "DinkFactSubsystem.h"
#include "DinkGameplay.h"
#include "DinkSaveGame.h"
#include "DinkSaveSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"

DEFINE_LOG_CATEGORY_STATIC(LogDinkAutosave, Log, All);

namespace
{
	TAutoConsoleVariable<int32> CVarAutosave(TEXT("dink.Autosave"), 1,
		TEXT("1: a real game saves itself to its own slot as Dink travels. 0: only the save machines save. 2: also in launches without a title (QA)."));
	TAutoConsoleVariable<float> CVarAutosaveSeconds(TEXT("dink.Autosave.Seconds"), 60.f,
		TEXT("Least time of play between two autosaves. On one and the same screen it takes five times as long."));

	/** Nothing may have been going on for this long. */
	constexpr double CalmMs = 1500.0;
	const FName AutosaveOption(TEXT("autosave"));
}

const TCHAR* UDinkStorySubsystem::AutosaveSlotName()
{
	return TEXT("dink_autosave");
}

bool UDinkStorySubsystem::HasAutosave() const
{
	return (!GIsAutomationTesting || bAutosaveForTests) && UGameplayStatics::DoesSaveGameExist(AutosaveSlotName(), 0);
}

bool UDinkStorySubsystem::IsCalmForAutosave() const
{
	// Not in a conversation, a cutscene, the item screen, a spell or a bow shot.
	if (!CanOpenInventory() || InventoryScreen.bOpen || TitleScreen.bOpen || GetShownBitmap() || Director->bStopEntireGame)
	{
		return false;
	}
	const FDinkSprite& Dk = Director->GetDink();
	if (Gameplay->IsScreenLocked() || Dk.bMoving || Dk.Damage > 0 || Director->FadeAlpha > 0.f || Director->FadeTarget > 0.f || Dk.GetProp(TEXT("brain"), 1) != 1 ||
		ActiveTexts.ContainsByPredicate([](const FDinkActiveText& T) { return T.bBlocking; }))
	{
		return false;
	}
	// A save with a sliver of life left in front of a monster is no help: the one before it stays.
	const UDinkFactSubsystem* F = Facts.Get();
	if (F && (F->GetFact(TEXT("life")) * 3 < F->GetFact(TEXT("lifemax")) || F->GetFact(TEXT("update_status")) == 0))
	{
		return false;
	}
	for (const TPair<int32, FDinkSprite>& S : Director->GetSprites())
	{
		if (S.Key != 1 && S.Value.bActive && S.Value.GetProp(TEXT("target")) == 1)
		{
			return false; // something is after him
		}
	}
	return true;
}

void UDinkStorySubsystem::UpdateAutosave(double DeltaMs)
{
	const int32 Mode = CVarAutosave.GetValueOnGameThread();
	if (Mode == 0 || GIsAutomationTesting || (Mode == 1 && !ShouldShowTitle()))
	{
		return;
	}
	const UWorld* World = GetWorld();
	const APlayerController* PC = World && World->IsGameWorld() ? World->GetFirstPlayerController() : nullptr;
	const ACharacter* Dink = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
	const double Wait = FMath::Max(5.0, double(CVarAutosaveSeconds.GetValueOnGameThread())) * 1000.0 * (LastScreen == AutosaveScreen ? 5.0 : 1.0);
	if (!Dink || LastScreen <= 0 || NowMs - AutosaveMs < Wait)
	{
		return;
	}
	const bool bCalm = IsCalmForAutosave() && Dink->GetCharacterMovement() && Dink->GetCharacterMovement()->IsMovingOnGround();
	AutosaveCalmMs = bCalm ? AutosaveCalmMs + DeltaMs : 0.0;
	if (AutosaveCalmMs >= CalmMs)
	{
		Autosave();
	}
}

void UDinkStorySubsystem::NoteSaved()
{
	AutosaveMs = NowMs;
	AutosaveScreen = LastScreen;
	AutosaveCalmMs = 0.0;
}

bool UDinkStorySubsystem::Autosave()
{
	UWorld* World = GetWorld();
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	UDinkSaveSubsystem* Saves = GI ? GI->GetSubsystem<UDinkSaveSubsystem>() : nullptr;
	NoteSaved(); // a failure (a full disk) is not tried again every frame
	if (!Saves || !PC || !PC->GetPawn())
	{
		return false;
	}
	const double Start = FPlatformTime::Seconds();
	const bool bSaved = Saves->SaveToSlot(AutosaveSlotName(), PC->GetPawn(), LastScreen);
	if (bSaved)
	{
		AutosavedAt = FPlatformTime::Seconds();
		UE_LOG(LogDinkAutosave, Display, TEXT("autosaved on screen %d (%.1f ms)"), LastScreen, (AutosavedAt - Start) * 1000.0);
	}
	else
	{
		UE_LOG(LogDinkAutosave, Warning, TEXT("the autosave could not be written"));
	}
	return bSaved;
}

bool UDinkStorySubsystem::LoadAutosave()
{
	UWorld* World = GetWorld();
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	UDinkSaveSubsystem* Saves = GI ? GI->GetSubsystem<UDinkSaveSubsystem>() : nullptr;
	return Saves && PC && PC->GetPawn() && Saves->LoadFromSlot(AutosaveSlotName(), PC->GetPawn()) != nullptr;
}

void UDinkStorySubsystem::OfferAutosave(const FDinkScriptInstance& Instance)
{
	// The 1997 load menus list the ten slots (&savegameinfo). savebot.c's does too, to save into: not that one.
	const FString Script = Instance.Script.ToString();
	if (Menu.Choices.Num() < 10 || !Menu.Choices[0].Text.StartsWith(TEXT("Slot 1 - ")) ||
		(!Script.Equals(TEXT("dinfo"), ESearchCase::IgnoreCase) && !Script.Equals(TEXT("escape"), ESearchCase::IgnoreCase)) || !HasAutosave())
	{
		return;
	}
	const UDinkSaveGame* Save = Cast<UDinkSaveGame>(UGameplayStatics::LoadGameFromSlot(AutosaveSlotName(), 0));
	if (!Save)
	{
		return;
	}
	FDinkStoryChoice Choice;
	Choice.Index = INDEX_NONE; // not one of the script's
	Choice.Text = UDinkDirector::SaveGameInfo(0, Save);
	Choice.OptionId = AutosaveOption.ToString();
	Menu.Choices.Insert(Choice, 0);
}

bool UDinkStorySubsystem::IsAutosaveChoice(const FDinkStoryChoice& Choice)
{
	return Choice.Index == INDEX_NONE && Choice.OptionId == AutosaveOption.ToString();
}
