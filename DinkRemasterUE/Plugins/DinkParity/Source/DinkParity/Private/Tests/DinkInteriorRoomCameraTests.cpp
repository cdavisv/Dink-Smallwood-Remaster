// A61 (30 Nov 2026): with the camera behind a wall the interiors showed the wall's outside or the room floating on the interior
// sheet's empty plane (SCR_066 Nadine's, SCR_036, SCR_033 the Terris healer's, SCR_067 Hiram's; Ethel's SCR_002 too). The drawn walls
// have no camera collision; the indoor camera now keeps its eye over the room (DinkCameraRoom.h). Here Dink stands by each of the four
// walls of those rooms with the camera on the wall's side: the eye must be over the room, not inside his head (or his body is not drawn).
#include "DinkTestHelpers.h"
#include "DinkInteriorCameraComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Editor.h"
#include "Engine/World.h"
#include "FileHelpers.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "Misc/PackageName.h"
#include "Tests/AutomationEditorCommon.h"

namespace
{
struct FRoomSpot { int32 Screen; float X, Y, Yaw; };
// by the south / north / west / east wall, the player's view turned away from it (the camera on the wall's side); the rendered
// before-frames of 30 Nov 2026 (camera-2) showed the wall's dark outside at every one of these but the south spots of 002 and 066
const FRoomSpot GRoomSpots[] = {
	{2, 292, 373, 270}, {2, 300, 125, 90}, {2, 150, 230, 0}, {2, 450, 230, 180},
	{66, 300, 335, 270}, {66, 300, 125, 90}, {66, 150, 230, 0}, {66, 450, 230, 180},
	{36, 300, 300, 270}, {36, 300, 140, 90}, {36, 100, 230, 0}, {36, 500, 230, 180},
	{33, 300, 310, 270}, {33, 300, 125, 90}, {33, 150, 230, 0}, {33, 450, 230, 180},
	{67, 300, 150, 90}, {67, 60, 290, 0}, {67, 450, 230, 180},
};

class FRoomCameraCheck : public IAutomationLatentCommand
{
public:
	explicit FRoomCameraCheck(FAutomationTestBase* T) : Test(T) {}
	bool Update() override
	{
		if (!Start) Start = FPlatformTime::Seconds();
		if (FPlatformTime::Seconds() - Start > 240) { Test->AddError(TEXT("room camera timed out")); return true; }
		UWorld* W = GEditor ? GEditor->PlayWorld.Get() : nullptr;
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		ADinkGreyboxCharacter* H = PC ? Cast<ADinkGreyboxCharacter>(PC->GetPawn()) : nullptr;
		UDinkStorySubsystem* S = W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
		if (!H || !S || S->bNewGamePending) return false;
		if (Stage == 0) { S->SkipDialogue(); if (PC->IsMoveInputIgnored()) return false; }
		UDinkGreyboxSubsystem* G = W->GetSubsystem<UDinkGreyboxSubsystem>();
		UDinkInteriorCameraComponent* C = H->FindComponentByClass<UDinkInteriorCameraComponent>();
		if (!Test->TestNotNull(TEXT("interior camera"), C)) return true;
		const double Now = W->GetTimeSeconds();
		const int32 Index = Stage / 2;
		if (Index >= UE_ARRAY_COUNT(GRoomSpots))
		{
			Test->TestTrue(TEXT("most spots needed the room limit (the walls really were behind the camera)"), Limited >= 10);
			return true;
		}
		const FRoomSpot& Spot = GRoomSpots[Index];
		ADinkScreenVolume* Screen = G->FindScreen(Spot.Screen);
		if (!Test->TestNotNull(TEXT("screen"), Screen)) return true;
		if (Stage % 2 == 0)
		{
			H->GetCharacterMovement()->StopMovementImmediately();
			H->SetActorLocation(Screen->MapPixelToWorld(Spot.X, Spot.Y) + FVector(0, 0, 98), false, nullptr, ETeleportType::TeleportPhysics);
			G->RefreshCurrentScreen();
			PC->SetControlRotation(FRotator(-15, Spot.Yaw, 0));
			At = Now; ++Stage; return false;
		}
		if (Now - At < 1.0) { H->GetCharacterMovement()->StopMovementImmediately(); return false; }
		const FVector Eye = H->FollowCamera->GetComponentLocation();
		const FVector Head = H->GetMesh()->GetBoneIndex(TEXT("head")) != INDEX_NONE ? H->GetMesh()->GetSocketLocation(TEXT("head")) : H->GetActorLocation() + FVector(0, 0, 70);
		const FString Name = FString::Printf(TEXT("SCR_%03d %g,%g yaw %g"), Spot.Screen, Spot.X, Spot.Y, Spot.Yaw);
		Test->AddInfo(FString::Printf(TEXT("%s: room known %d, cap %.1f, clear pitch %.1f lift %.1f, arm %.1f, eye %.1f from the head, hidden %d, eye over the room %d"),
			*Name, C->bInteriorRoomKnown ? 1 : 0, C->InteriorRoomArmCap, C->InteriorClearPitch, C->InteriorClearLift, H->CameraBoom->TargetArmLength,
			FVector::Dist(Eye, Head), C->bInteriorHeroHidden ? 1 : 0, C->IsOverRoom(Eye) ? 1 : 0));
		Test->TestTrue(FString::Printf(TEXT("%s: interior mode"), *Name), C->bInteriorMode);
		Test->TestTrue(FString::Printf(TEXT("%s: the room is known"), *Name), C->bInteriorRoomKnown);
		Test->TestTrue(FString::Printf(TEXT("%s: the eye is over the room"), *Name), C->IsOverRoom(Eye));
		Test->TestTrue(FString::Printf(TEXT("%s: the eye is not inside Dink's head"), *Name), FVector::Dist(Eye, Head) >= C->InteriorHeadClearance - 1.0 || C->bInteriorHeroHidden);
		if (C->InteriorRoomArmCap > 0.f || C->InteriorClearPitch < -1.f || C->InteriorClearLift > 1.f) ++Limited;
		++Stage; return false;
	}
private:
	FAutomationTestBase* Test;
	double Start = 0, At = 0;
	int32 Stage = 0, Limited = 0;
};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkInteriorRoomCameraTest, "Dink.Art.InteriorCamera.StaysInTheRoom", DINK_TEST_FLAGS)
bool FDinkInteriorRoomCameraTest::RunTest(const FString&)
{
	const FString File = FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_World"), FPackageName::GetMapPackageExtension());
	if (!TestNotNull(TEXT("actual world loads"), UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
	AddCommand(new FStartPIECommand(false)); AddCommand(new FRoomCameraCheck(this)); AddCommand(new FEndPlayMapCommand()); return true;
}
