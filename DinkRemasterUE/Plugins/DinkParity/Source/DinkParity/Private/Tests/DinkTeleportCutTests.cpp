// A69 (30 Nov 2026): entering Ethel's house (the door of SCR_409 -> SCR_002) the view stayed black for about a second: eye adaptation
// eased from daylight into the dark room. A warp (or any one-step move of Dink) now cuts the play view for a few frames, so the
// renderer starts at the room's exposure. Checked here on the real door: the warp starts one cut and flags the camera manager on
// the first frame at the new place; walking does not cut.
#include "DinkTestHelpers.h"
#include "DinkInteriorCameraComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "Greybox/DinkWarpComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Editor.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "FileHelpers.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Misc/PackageName.h"
#include "Tests/AutomationEditorCommon.h"

namespace
{
class FTeleportCutCheck : public IAutomationLatentCommand
{
public:
	explicit FTeleportCutCheck(FAutomationTestBase* T) : Test(T) {}
	bool Update() override
	{
		if (!Start) Start = FPlatformTime::Seconds();
		if (FPlatformTime::Seconds() - Start > 120) { Test->AddError(TEXT("teleport cut timed out")); return true; }
		UWorld* W = GEditor ? GEditor->PlayWorld.Get() : nullptr;
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		ADinkGreyboxCharacter* H = PC ? Cast<ADinkGreyboxCharacter>(PC->GetPawn()) : nullptr;
		UDinkStorySubsystem* S = W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
		if (!H || !S || S->bNewGamePending) return false;
		if (Stage == 0) { S->SkipDialogue(); if (PC->IsMoveInputIgnored()) return false; }
		UDinkGreyboxSubsystem* G = W->GetSubsystem<UDinkGreyboxSubsystem>();
		UDinkInteriorCameraComponent* C = H->FindComponentByClass<UDinkInteriorCameraComponent>();
		if (!Test->TestNotNull(TEXT("interior camera"), C) || !Test->TestNotNull(TEXT("camera manager"), PC->PlayerCameraManager.Get())) return true;
		const double Now = W->GetTimeSeconds();
		switch (Stage)
		{
		case 0:
		{
			// stand outside Ethel's door (SCR_409, 368,345), facing it, and let the camera settle
			ADinkScreenVolume* Outside = G->FindScreen(409);
			if (!Test->TestNotNull(TEXT("SCR_409"), Outside)) return true;
			H->GetCharacterMovement()->StopMovementImmediately();
			H->SetActorLocation(Outside->MapPixelToWorld(368, 345) + FVector(0, 0, 98), false, nullptr, ETeleportType::TeleportPhysics);
			G->RefreshCurrentScreen();
			PC->SetControlRotation(FRotator(-15, 270, 0));
			At = Now; Stage = 1; return false;
		}
		case 1:
		{
			if (Now - At < 1.0) return false;
			// a walk of a second is no step
			Cuts = C->TeleportCutCount;
			H->AddMovementInput(FVector(1, 0, 0), 1.f);
			At = Now; Stage = 2; return false;
		}
		case 2:
		{
			if (Now - At < 1.0) { H->AddMovementInput(FVector(1, 0, 0), 1.f); return false; }
			Test->TestEqual(TEXT("walking starts no view cut"), C->TeleportCutCount, Cuts);
			UDinkWarpComponent* Door = nullptr;
			for (TActorIterator<AActor> It(W); It && !Door; ++It)
			{
				TInlineComponentArray<UDinkWarpComponent*> Warps(*It);
				for (UDinkWarpComponent* Warp : Warps) if (Warp->SourceScreen == 409 && Warp->DestScreen == 2) { Door = Warp; break; }
			}
			if (!Test->TestNotNull(TEXT("Ethel's door (SCR_409 -> SCR_002)"), Door)) return true;
			Cuts = C->TeleportCutCount;
			// what the renderer would be told on each frame from here on (sampled after the actors tick; the viewport, which clears the
			// flag after drawing, does not draw headless, so the sampler clears it)
			Samples.Reset();
			Sampler = FWorldDelegates::OnWorldPostActorTick.AddLambda([this, Weak = TWeakObjectPtr<UWorld>(W)](UWorld* World, ELevelTick, float)
			{
				APlayerController* P = World && World == Weak.Get() ? World->GetFirstPlayerController() : nullptr;
				if (!P || !P->PlayerCameraManager) return;
				Samples.Add(P->PlayerCameraManager->bGameCameraCutThisFrame != 0);
				P->PlayerCameraManager->bGameCameraCutThisFrame = false;
			});
			Test->TestTrue(TEXT("the door warps Dink"), Door->TryWarp(H));
			Stage = 3; return false;
		}
		case 3:
		{
			if (Samples.Num() < 10) return false;
			FWorldDelegates::OnWorldPostActorTick.Remove(Sampler);
			FString Seen; int32 Cut = 0, Leading = 0;
			for (const bool B : Samples) { Seen += B ? TEXT("1") : TEXT("0"); Cut += B ? 1 : 0; }
			while (Leading < Samples.Num() && Samples[Leading]) ++Leading;
			Test->AddInfo(FString::Printf(TEXT("after the warp: cuts %d (was %d), frames flagged %s, screen %d"), C->TeleportCutCount, Cuts, *Seen,
				G->GetCurrentScreen() ? G->GetCurrentScreen()->ScreenNumber : -1));
			Test->TestEqual(TEXT("the warp starts one view cut"), C->TeleportCutCount, Cuts + 1);
			Test->TestTrue(TEXT("the first frame at the new place is a camera cut"), Samples[0]);
			Test->TestEqual(TEXT("the cut covers the first TeleportCutFrames frames and then stops"), Leading, FMath::Max(C->TeleportCutFrames, 1));
			Test->TestEqual(TEXT("(no other frame is cut)"), Cut, Leading);
			Test->TestTrue(TEXT("the camera is in its interior mode in Ethel's house"), C->bInteriorMode);
			// the first framing (A69, session F: the room seen from behind a dark partition): the eye is over Ethel's room
			const FVector Eye = H->FollowCamera->GetComponentLocation();
			const FVector Head = H->GetMesh()->GetBoneIndex(TEXT("head")) != INDEX_NONE ? H->GetMesh()->GetSocketLocation(TEXT("head")) : H->GetActorLocation() + FVector(0, 0, 70);
			Test->AddInfo(FString::Printf(TEXT("entry framing: room known %d, arm cap %.1f, clear pitch %.1f lift %.1f, eye %.1f cm from the head, body hidden %d"),
				C->bInteriorRoomKnown ? 1 : 0, C->InteriorRoomArmCap, C->InteriorClearPitch, C->InteriorClearLift, FVector::Dist(Eye, Head), C->bInteriorHeroHidden ? 1 : 0));
			Test->TestTrue(TEXT("Ethel's room is known to the camera"), C->bInteriorRoomKnown);
			Test->TestTrue(TEXT("the eye is over Ethel's room, not behind its south wall"), C->IsOverRoom(Eye));
			Test->TestTrue(TEXT("the eye is not inside Dink's head"), FVector::Dist(Eye, Head) >= C->InteriorHeadClearance - 1.0 || C->bInteriorHeroHidden);
			return true;
		}
		default: return true;
		}
	}
	~FTeleportCutCheck() { FWorldDelegates::OnWorldPostActorTick.Remove(Sampler); }
private:
	FAutomationTestBase* Test;
	TArray<bool> Samples;
	FDelegateHandle Sampler;
	double Start = 0, At = 0;
	int32 Stage = 0, Cuts = 0;
};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkTeleportCutTest, "Dink.Art.InteriorCamera.WarpCutsTheView", DINK_TEST_FLAGS)
bool FDinkTeleportCutTest::RunTest(const FString&)
{
	const FString File = FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_World"), FPackageName::GetMapPackageExtension());
	if (!TestNotNull(TEXT("actual world loads"), UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
	AddCommand(new FStartPIECommand(false)); AddCommand(new FTeleportCutCheck(this)); AddCommand(new FEndPlayMapCommand()); return true;
}
