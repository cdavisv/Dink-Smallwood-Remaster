// 23 Dec 2026: outdoors the play camera stays out of boulders, houses, town and castle walls.
#include "DinkTestHelpers.h"
#include "DinkInteriorCameraComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Editor.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "FileHelpers.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "Misc/App.h"
#include "Misc/PackageName.h"
#include "Tests/AutomationEditorCommon.h"
#include "UnrealClient.h"

namespace
{
struct FCameraBodyCase { const TCHAR* Name; FVector At; double Yaw; bool bPivotInside; double WallBearing=-1.; };
// Places a walk reaches, measured in the game (dink.CameraProbe): the arm stopped at its start inside a wall's or a rock's hull, or ran on into a building.
const FCameraBodyCase CameraBodyCases[]={
    {TEXT("505 beside the town wall"),FVector(139186.335,56298.137,98.15),-90.,true},
    {TEXT("505 beside the town wall, from the other side"),FVector(139186.335,56298.137,98.15),90.,true},
    {TEXT("219 with his back to the town wall"),FVector(148827.884,20212.106,98.15),-90.,true},
    {TEXT("696 beside the outcrop"),FVector(131237.329,79569.457,98.15),-90.,true},
    {TEXT("440 before the two-storey house"),FVector(132396.,48970.,98.15),90.,false},
    {TEXT("465 where a walk stops at the house"),FVector(86640.136,52376.528,98.15),-60.,false},
    {TEXT("451 before the castle wall"),FVector(-169264.97,98693.74,98.15),-90.,false}};

// a wall of the test's own, high over screen 696: WallBearing is the way from Dink to it
const FCameraBodyCase WallCases[]={
    {TEXT("a wall at his side"),FVector(131237.329,79569.457,5098.15),-90.,true,0.},
    {TEXT("his back flat to a wall"),FVector(131237.329,79569.457,5098.15),-90.,true,90.},
    {TEXT("his back to a wall, the view a little along it"),FVector(131237.329,79569.457,5098.15),-60.,true,90.}};

class FOutdoorCameraBodyCheck : public IAutomationLatentCommand
{
public:
    explicit FOutdoorCameraBodyCheck(FAutomationTestBase* In):Test(In)
    {
        for (const FCameraBodyCase& Case : WallCases) Cases.Add(Case);
        // the buildings and rocks are a visual layer: only a world that is drawn has them (in the game: dink.CameraProbe)
        if (FApp::CanEverRender()) for (const FCameraBodyCase& Case : CameraBodyCases) Cases.Add(Case);
        else Test->AddInfo(TEXT("no renderer: the placed buildings are not there, only the free-standing walls are checked"));
    }
    bool Update() override
    {
        const double Now=FPlatformTime::Seconds();
        if (!Started) Started=Now;
        UWorld* W=GEditor ? GEditor->PlayWorld.Get() : nullptr;
        auto* PC=W ? W->GetFirstPlayerController() : nullptr;
        auto* H=PC ? Cast<ADinkGreyboxCharacter>(PC->GetPawn()) : nullptr;
        auto* Story=W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
        auto* G=W ? W->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
        if (Now-Started>240) { Test->AddError(TEXT("camera body fixture timed out")); if (bGuard && G && H) G->EndWarp(H); return true; }
        if (!H || !Story || Story->bNewGamePending || !G) return false;
        auto* C=H->FindComponentByClass<UDinkInteriorCameraComponent>();
        if (!bGuard)
        {
            Story->SkipDialogue(); if (PC->IsMoveInputIgnored()) return false;
            auto* Local=PC->GetLocalPlayer(); auto* V=Local && Local->ViewportClient ? Local->ViewportClient->Viewport : nullptr;
            if (!Test->TestNotNull(TEXT("local viewport"),V) || !Test->TestNotNull(TEXT("camera component"),C)) return true;
            if (V->GetSizeXY()==FIntPoint::ZeroValue) V->SetInitialSize(FIntPoint(1280,720));
            bGuard=G->BeginWarp(H); if (!Test->TestTrue(TEXT("no warp fires during the inspection"),bGuard)) return true;
            H->GetCharacterMovement()->StopMovementImmediately(); H->GetCharacterMovement()->SetMovementMode(MOVE_Flying);
            Place(H,G,PC); return false;
        }
        USpringArmComponent* Arm=H->CameraBoom; UCameraComponent* Cam=H->FollowCamera;
        const FCollisionShape Sphere=FCollisionShape::MakeSphere(Arm->ProbeSize);
        FCollisionQueryParams Params(SCENE_QUERY_STAT(OutdoorCameraBodyTest),false,H);
        if (Index<Cases.Num())
        {
            const FCameraBodyCase& Case=Cases[Index];
            const FVector Base=Arm->GetComponentLocation();
            FHitResult Hit; const FVector Far=Base-FRotator(-12.,Case.Yaw,0.).Vector()*400.;
            const bool bBlocked=W->SweepSingleByChannel(Hit,Base,Far,FQuat::Identity,Arm->ProbeChannel,Sphere,Params);
            // the structures of a screen are placed over some frames after the arrival
            if (!bBlocked && Now-At<20.) return false;
            if (!bSettling) { bSettling=true; At=Now; return false; }
            if (Now-At<1.) return false;
            const FString Name=Case.Name;
            Test->TestTrue(Name+TEXT(": the fixture has its blocker"),bBlocked);
            if (Case.bPivotInside) Test->TestTrue(Name+TEXT(": Dink's own axis lies in the hull"),bool(Hit.bStartPenetrating));
            Test->TestFalse(Name+TEXT(": outdoors"),C->bInteriorMode);
            const double Push=C->OutdoorPivotPush.Size();
            Test->TestTrue(Name+TEXT(": the pivot is pushed out only when it must be"),(Push>0.)==bool(Hit.bStartPenetrating) && Push<=C->OutdoorMaximumPivotPush+.1);
            const FVector Eye=Cam->GetComponentLocation();
            Test->TestFalse(Name+TEXT(": the eye stands in no camera body"),W->OverlapBlockingTestByChannel(Eye,FQuat::Identity,Arm->ProbeChannel,FCollisionShape::MakeSphere(Arm->ProbeSize*.8f),Params));
            const FVector Head=H->GetMesh()->GetSocketLocation(TEXT("head"));
            Test->TestTrue(FString::Printf(TEXT("%s: the eye is out of Dink's head (%.0f cm)"),*Name,FVector::Dist(Eye,Head)),FVector::Dist(Eye,Head)>=C->InteriorHeadClearance);
            Test->TestTrue(Name+TEXT(": the slide off the wall is bounded"),C->OutdoorPivotSlide.Size()<=C->OutdoorMaximumPivotSlide+.1);
            Test->TestFalse(Name+TEXT(": Dink is drawn"),C->bInteriorHeroHidden);
            ++Index; bSettling=false;
            if (Index<Cases.Num()) Place(H,G,PC);
            else { if (Wall) { Wall->Destroy(); Wall=nullptr; } H->SetActorLocation(H->GetActorLocation()+FVector(0,0,10000),false,nullptr,ETeleportType::TeleportPhysics); G->RefreshCurrentScreen(); At=Now; }
            return false;
        }
        if (Now-At<1.5) return false;
        Test->TestTrue(TEXT("in the open the pivot is Dink's own again"),C->OutdoorPivotPush.IsZero() && C->OutdoorPivotSlide.IsZero() && Arm->TargetOffset.IsNearlyZero());
        G->EndWarp(H); return true;
    }
private:
    void Place(ADinkGreyboxCharacter* H,UDinkGreyboxSubsystem* G,APlayerController* PC)
    {
        const FCameraBodyCase& Case=Cases[Index];
        H->SetActorLocation(Case.At,false,nullptr,ETeleportType::TeleportPhysics);
        G->RefreshCurrentScreen(); PC->SetControlRotation(FRotator(-12.,Case.Yaw,0.)); At=FPlatformTime::Seconds();
        if (Wall) { Wall->Destroy(); Wall=nullptr; }
        if (Case.WallBearing<0.) return;
        // a wall of 6 x 4 m, 40 cm thick, its face 3 cm from Dink's own axis (nearer than the probe's radius): what a town wall's sill does
        const FVector Out=FRotator(0.,Case.WallBearing,0.).Vector();
        Wall=H->GetWorld()->SpawnActor<AActor>();
        auto* M=NewObject<UStaticMeshComponent>(Wall); Wall->SetRootComponent(M); Wall->AddInstanceComponent(M);
        M->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cube.Cube"))); M->SetWorldScale3D(FVector(.4,6.,4.));
        M->SetCollisionEnabled(ECollisionEnabled::QueryOnly); M->SetCollisionResponseToAllChannels(ECR_Ignore); M->SetCollisionResponseToChannel(ECC_Camera,ECR_Block);
        M->RegisterComponent(); Wall->SetActorLocationAndRotation(Case.At+Out*23.,FRotator(0.,Case.WallBearing,0.));
    }
    TArray<FCameraBodyCase> Cases; AActor* Wall=nullptr;
    FAutomationTestBase* Test; double Started=0,At=0; int32 Index=0; bool bGuard=false,bSettling=false;
};
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkOutdoorCameraBody,"Dink.Art.Camera.OutdoorBodies",DINK_TEST_FLAGS)
bool FDinkOutdoorCameraBody::RunTest(const FString&)
{
    const auto File=FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_World"),FPackageName::GetMapPackageExtension());
    if (!TestNotNull(TEXT("actual world loads"),UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
    AddCommand(new FStartPIECommand(false)); AddCommand(new FOutdoorCameraBodyCheck(this)); AddCommand(new FEndPlayMapCommand()); return true;
}
