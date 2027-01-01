// Dink.Animation.TalkFacing: in a talk the player starts, the two turn to each other and the other one turns back afterwards.
// A 1997 sprite keeps the picture it stood with, so Mother answered the wall (seen 31 Dec 2026). Only the drawn bodies turn.
#include "DinkTestHelpers.h"
#include "DinkConversationPresenter.h"
#include "DinkDirector.h"
#include "DinkGameplay.h"
#include "DinkHumanoidComponent.h"
#include "DinkOriginComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "AssetCompilingManager.h"
#include "Editor.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "FileHelpers.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "Misc/App.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Tests/AutomationEditorCommon.h"

namespace
{
class FDinkTalkFacingCheck : public IAutomationLatentCommand
{
public:
	explicit FDinkTalkFacingCheck(FAutomationTestBase* InTest) : Test(InTest) {}

	bool Update() override
	{
		if (!Began) Began = FPlatformTime::Seconds();
		if (FPlatformTime::Seconds() - Began > 300) { Test->AddError(TEXT("talk facing: timed out")); return true; }
		UWorld* World = GEditor ? GEditor->PlayWorld.Get() : nullptr;
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ADinkGreyboxCharacter* Hero = PC ? Cast<ADinkGreyboxCharacter>(PC->GetPawn()) : nullptr;
		UDinkStorySubsystem* Story = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
		if (!Hero || !Story || Story->bNewGamePending || !Story->GetDirector() || !Story->GetGameplay()) return false;
		UDinkDirector* D = Story->GetDirector();
		UDinkConversationPresenter* Talk = World->GetSubsystem<UDinkConversationPresenter>();
		if (!Test->TestNotNull(TEXT("the world has the conversation layer"), Talk)) return true;
		++Frame;
		if (Stage == 0)
		{
			// The opening talk: skip it, then take her out of the scene's hands.
			if (Frame % 10 == 0) Story->SkipDialogue();
			if (Frame < 150) return false;
			Story->GetGameplay()->bBrainsEnabled = false;
			for (const TPair<int32, FDinkSprite>& Pair : D->GetSprites())
				if (Pair.Value.Origin.ToString() == TEXT("S001_P26")) { Handle = Pair.Key; Actor = Pair.Value.Actor; }
			Mother = Actor.IsValid() ? Actor->FindComponentByClass<UDinkHumanoidComponent>() : nullptr;
			if (!Test->TestNotNull(TEXT("Mother has her authored body"), Mother.Get())) return true;
			for (const TUniquePtr<FDinkScriptInstance>& I : Story->GetInstances()) if (I->Sprite == Handle && I->State != EDinkInstanceState::Idle) Story->KillInstance(I->Id, TEXT("test"));
			D->SpriteProperty(nullptr, TEXT("dir"), Handle, 2);
			// Dink a little more than a step beside her.
			const FVector Side = Actor->GetActorRightVector().GetSafeNormal2D();
			const FVector From = Actor->GetActorLocation() + Side * 130.0;
			Hero->SetActorLocation(FVector(From.X, From.Y, Hero->GetActorLocation().Z), false, nullptr, ETeleportType::TeleportPhysics);
			Hero->SetActorRotation(FRotator(0.0, (-Side).Rotation().Yaw, 0.0));
			Next(1); return false;
		}
		if (!FApp::CanEverRender()) Talk->Present(World->GetDeltaSeconds());
		const FVector ToDink = (Hero->GetActorLocation() - Actor->GetActorLocation()).GetSafeNormal2D();
		const auto Angle = [](const FVector& A, const FVector& B) { return FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(FVector::DotProduct(A.GetSafeNormal2D(), B.GetSafeNormal2D()), -1.0, 1.0))); };
		const double HerAngle = Angle(Mother->GetComponentTransform().TransformVectorNoScale(FVector::YAxisVector), ToDink);
		const double HisAngle = Angle(Hero->GetActorForwardVector(), -ToDink);
		if (Stage == 1 && Frame > 90)
		{
			Before = HerAngle;
			Yaw = float(Actor->GetActorRotation().Yaw);
			Dir = D->FindSprite(Handle)->Dir;
			Test->TestTrue(TEXT("before the talk Mother looks past Dink"), HerAngle > 45.0);
			Test->TestTrue(TEXT("...and nobody is in a talk"), !Talk->IsTalking());
			if (!Test->TestTrue(TEXT("the talk key starts her talk"), Story->TryTalk(Hero))) return true;
			Hero->SetActorRotation(FRotator(0.0, (-ToDink).Rotation().Yaw + 40.0, 0.0)); // within the 1997 rule he may look well past her
			Next(2); return false;
		}
		if (Stage == 2 && Frame > 120)
		{
			Test->AddInfo(FString::Printf(TEXT("Mother %.0f degrees off Dink before, %.0f in the talk; Dink %.0f off her"), Before, HerAngle, HisAngle));
			Test->TestTrue(TEXT("in the talk Mother looks at Dink"), HerAngle < 10.0);
			Test->TestTrue(TEXT("...and Dink at her"), HisAngle < 10.0);
			Test->TestEqual(TEXT("her sprite keeps its 1997 direction"), D->FindSprite(Handle)->Dir, Dir);
			Test->TestEqual(TEXT("...and her actor its yaw"), float(Actor->GetActorRotation().Yaw), Yaw, 0.1f);
			Story->KillInstance(Story->GetTalkInstance(), TEXT("test"));
			Next(3); return false;
		}
		if (Stage == 3)
		{
			if (Frame % 10 == 0) Story->SkipDialogue();
			if (Frame < 240) return false;
			Test->TestTrue(TEXT("the talk is over"), !Talk->IsTalking());
			Test->TestEqual(TEXT("...and Mother looks where she looked before"), HerAngle, Before, 6.0);
			return true;
		}
		return false;
	}

private:
	void Next(int32 To) { Stage = To; Frame = 0; }
	FAutomationTestBase* Test;
	double Began = 0.0, Before = 0.0;
	int32 Stage = 0, Frame = 0, Handle = 0, Dir = 0;
	float Yaw = 0.f;
	TWeakObjectPtr<AActor> Actor;
	TWeakObjectPtr<UDinkHumanoidComponent> Mother;
};

class FDinkTalkFixedStep : public IAutomationLatentCommand
{
public:
	explicit FDinkTalkFixedStep(bool bInOn) : bOn(bInOn) {}
	bool Update() override
	{
		static bool bWasFixed = false; static double WasDelta = 0;
		if (bOn) { bWasFixed = FApp::UseFixedTimeStep(); WasDelta = FApp::GetFixedDeltaTime(); FApp::SetFixedDeltaTime(1. / 60.); FApp::SetUseFixedTimeStep(true); }
		else { FApp::SetUseFixedTimeStep(bWasFixed); FApp::SetFixedDeltaTime(WasDelta); }
		return true;
	}
private:
	bool bOn;
};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkTalkFacingTest, "Dink.Animation.TalkFacing", DINK_TEST_FLAGS)
bool FDinkTalkFacingTest::RunTest(const FString&)
{
	using P = UDinkConversationPresenter;
	TestEqual(TEXT("a glance is enough"), P::StepYaw(10.f, 14.f, 6.f, 200.f, .1f), 10.f);
	TestEqual(TEXT("a turn takes the short way"), P::StepYaw(160.f, -170.f, 6.f, 100.f, .1f), 170.f, .01f);
	TestEqual(TEXT("...and stops at its end"), P::StepYaw(0.f, 30.f, 6.f, 1000.f, .1f), 30.f, .01f);
	if (!IFileManager::Get().FileExists(*(FPaths::ProjectContentDir() / TEXT("Dink/Data/Art/animation_pass.json"))))
	{ AddWarning(TEXT("skipped: animation pass manifest absent")); return true; }
	const FString File = FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_Stonebrook"), FPackageName::GetMapPackageExtension());
	if (!TestNotNull(TEXT("real player map loads"), UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
	FAssetCompilingManager::Get().FinishAllCompilation();
	ADD_LATENT_AUTOMATION_COMMAND(FDinkTalkFixedStep(true));
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkTalkFacingCheck(this));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	ADD_LATENT_AUTOMATION_COMMAND(FDinkTalkFixedStep(false));
	return true;
}
