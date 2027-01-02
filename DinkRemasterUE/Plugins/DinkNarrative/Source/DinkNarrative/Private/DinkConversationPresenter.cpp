#include "DinkConversationPresenter.h"
#include "DinkCreatureClassComponent.h"
#include "DinkCreatureSubsystem.h"
#include "DinkDirector.h"
#include "DinkHumanoidComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/App.h"

static TAutoConsoleVariable<int32> CVarDinkTalkFacing(TEXT("dink.TalkFacing"), 1,
	TEXT("1 (default): in a talk the player starts, Dink and the other one turn to each other. 0: both keep the direction of their 1997 picture."));
static TAutoConsoleVariable<int32> CVarDinkTalkCamera(TEXT("dink.TalkCamera"), 1,
	TEXT("1 (default): in a talk the player starts, the view turns gently until the other one is seen beside Dink, unless the player looks around. 0: it stays."));

bool UDinkConversationPresenter::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UDinkConversationPresenter::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDinkConversationPresenter, STATGROUP_Tickables);
}

void UDinkConversationPresenter::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	if (FApp::CanEverRender()) Present(DeltaTime);
}

float UDinkConversationPresenter::StepYaw(float Yaw, float Wanted, float DeadBand, float Rate, float DeltaTime)
{
	const float Delta = FMath::FindDeltaAngleDegrees(Yaw, Wanted);
	const float Step = Rate * FMath::Max(DeltaTime, 0.f);
	return FMath::Abs(Delta) <= DeadBand ? Yaw : FRotator::NormalizeAxis(Yaw + FMath::Clamp(Delta, -Step, Step));
}

float UDinkConversationPresenter::ViewError(float OtherAngle, float DinkAngle, float Clear)
{
	// Seen to the right or to the left of Dink, clear of his back and of the picture's edges: whichever takes the smaller turn.
	constexpr float Left = -33.f, Right = 30.f;
	const auto Outside = [OtherAngle](float Low, float High) { return OtherAngle < Low ? OtherAngle - Low : OtherAngle > High ? OtherAngle - High : 0.f; };
	const float LeftEnd = DinkAngle - Clear, RightStart = DinkAngle + Clear;
	const float ToRight = Outside(FMath::Min(RightStart, Right), Right);
	if (LeftEnd <= Left) return ToRight;
	const float ToLeft = Outside(Left, LeftEnd);
	return FMath::Abs(ToLeft) < FMath::Abs(ToRight) ? ToLeft : ToRight;
}

float UDinkConversationPresenter::ClearAngle(float TalkCm, float ViewCm)
{
	const float Widest = TalkCm >= ViewCm ? 90.f : FMath::RadiansToDegrees(FMath::Asin(TalkCm / FMath::Max(ViewCm, 1.f)));
	return FMath::Min(15.f, .7f * Widest);
}

float UDinkConversationPresenter::PlanTurn(const FVector2D& Talk, float ViewYaw, float ViewCm, float DinkAngle)
{
	const float Clear = ClearAngle(float(Talk.Size()), ViewCm);
	// What a turn costs: its degrees, much more for what stays out of place, and something for the back of the other one's head.
	const auto Cost = [&](float Turn)
	{
		const double Towards = FMath::DegreesToRadians(double(ViewYaw + Turn + DinkAngle)); // from the eye to Dink
		const FVector2D FromEye = Talk + FVector2D(FMath::Cos(Towards), FMath::Sin(Towards)) * ViewCm;
		const float Error = ViewError(FMath::FindDeltaAngleDegrees(ViewYaw + Turn, float(FMath::RadiansToDegrees(FMath::Atan2(FromEye.Y, FromEye.X)))), DinkAngle, Clear);
		return FMath::Abs(Turn) + 1000.f * FMath::Abs(Error) + (FromEye.Size() < ViewCm ? BackCost : 0.f);
	};
	float Best = 0.f, BestCost = Cost(0.f);
	for (float Turn = 2.f; Turn <= 180.f; Turn += 2.f)
		for (const float Side : { Turn, -Turn })
			if (const float Here = Cost(Side); Here < BestCost) { Best = Side; BestCost = Here; }
	return Best;
}

void UDinkConversationPresenter::TurnView(AActor& Hero, const AActor& Actor, float DeltaTime)
{
	const APawn* Pawn = Cast<APawn>(&Hero);
	APlayerController* PC = Pawn ? Cast<APlayerController>(Pawn->GetController()) : nullptr;
	if (!bViewFree || !PC || !PC->PlayerCameraManager || PC->GetViewTarget() != &Hero || CVarDinkTalkCamera.GetValueOnGameThread() == 0) return;
	const FRotator Now = PC->GetControlRotation();
	const ADinkGreyboxCharacter* Person = Cast<ADinkGreyboxCharacter>(&Hero); // a gentle stick turns less than .05 degrees a frame
	if (ViewAge > 0.f && (!Now.Equals(ViewSet, .05f) || (Person && Person->HasPlayerLookThisFrame())))
	{
		bViewFree = false; // the player looks around: the view is his
		return;
	}
	if (ViewAge == 0.f)
	{
		FVector Eye;
		FRotator View;
		PC->GetPlayerViewPoint(Eye, View);
		const FVector ToDink = Hero.GetActorLocation() - Eye;
		ViewTurn = PlanTurn(FVector2D(Actor.GetActorLocation() - Hero.GetActorLocation()), float(View.Yaw), float(ToDink.Size2D()),
			FMath::FindDeltaAngleDegrees(float(View.Yaw), float(ToDink.Rotation().Yaw)));
	}
	ViewAge += DeltaTime;
	const float Rate = FMath::Min(FMath::Abs(ViewTurn) * 2.5f + 4.f, ViewTurnRate) * FMath::SmoothStep(0.f, ViewEaseSeconds, ViewAge);
	const float Step = FMath::Clamp(ViewTurn, -Rate * DeltaTime, Rate * DeltaTime);
	ViewTurn -= Step;
	PC->SetControlRotation(FRotator(Now.Pitch, FRotator::ClampAxis(Now.Yaw + Step), Now.Roll));
	ViewSet = PC->GetControlRotation();
	if (FMath::IsNearlyZero(ViewTurn)) bViewFree = false; // both are seen: one turn a talk
}

void UDinkConversationPresenter::SetBodyYaw(AActor& Actor, bool bFace, const FVector& Towards)
{
	const float Wanted = float((Towards - Actor.GetActorLocation()).Rotation().Yaw);
	if (UDinkCreatureClassComponent* Body = UDinkCreatureSubsystem::FindClassBody(&Actor))
	{
		// The King is one piece with his throne.
		static const FName King(TEXT("king_on_throne"));
		if (Body->GetClassId() != King) Body->SetTalkYaw(bFace ? TOptional<float>(Wanted) : TOptional<float>());
	}
	TInlineComponentArray<UDinkHumanoidComponent*> Bodies(&Actor);
	for (UDinkHumanoidComponent* Body : Bodies)
	{
		if (!bFace) { Body->SetTalkYaw(TOptional<float>()); continue; }
		// The body looks along its own +Y, which need not be the actor's forward axis.
		const float Looks = float(Body->GetComponentTransform().TransformVectorNoScale(FVector::YAxisVector).Rotation().Yaw);
		Body->SetTalkYaw(FRotator::NormalizeAxis(Body->GetShownYaw() + FMath::FindDeltaAngleDegrees(Looks, Wanted)));
	}
}

void UDinkConversationPresenter::End()
{
	if (AActor* Actor = Other.Get()) SetBodyYaw(*Actor, false, FVector::ZeroVector);
	Other.Reset();
	Instance = Handle = 0;
}

void UDinkConversationPresenter::Begin(int32 InstanceId)
{
	End();
	UDinkStorySubsystem* Story = GetWorld()->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>();
	const FDinkScriptInstance* Talk = Story->FindInstance(InstanceId);
	const FDinkSprite* Sprite = Talk ? Story->GetDirector()->FindSprite(Talk->Sprite) : nullptr;
	AActor* Actor = Sprite && Talk->Sprite != 1 ? Sprite->Actor.Get() : nullptr;
	// A sign, a chest or a fireplace has no face to look into.
	if (!Actor || (!UDinkCreatureSubsystem::FindClassBody(Actor) && !Actor->FindComponentByClass<UDinkHumanoidComponent>())) return;
	const FDinkSprite& Dink = Story->GetDirector()->GetDink();
	if (!Dink.Actor.IsValid()) return;
	Instance = InstanceId;
	Handle = Talk->Sprite;
	Other = Actor;
	OtherAt = Actor->GetActorLocation();
	DinkAt = Dink.Actor->GetActorLocation();
	OtherDir = Sprite->Dir;
	DinkDir = Dink.Dir;
	bOtherFree = bDinkFree = bViewFree = true;
	ViewAge = ViewTurn = 0.f;
	Quiet = 0.f;
}

void UDinkConversationPresenter::Present(float DeltaTime)
{
	const UWorld* World = GetWorld();
	const UGameInstance* Game = World ? World->GetGameInstance() : nullptr;
	UDinkStorySubsystem* Story = Game ? Game->GetSubsystem<UDinkStorySubsystem>() : nullptr;
	UDinkDirector* Director = Story ? Story->GetDirector() : nullptr;
	if (!Director) return;
	if (const int32 Serial = Story->GetTalkSerial(); Serial != SeenSerial)
	{
		const bool bNew = SeenSerial >= 0 || Serial > 0;
		SeenSerial = Serial;
		if (bNew && CVarDinkTalkFacing.GetValueOnGameThread() != 0) Begin(Story->GetTalkInstance());
	}
	if (Handle == 0) return;
	const FDinkSprite* Sprite = Director->FindSprite(Handle);
	const FDinkSprite& Dink = Director->GetDink();
	AActor* Actor = Other.Get();
	AActor* Hero = Dink.Actor.Get();
	if (!Sprite || !Sprite->bActive || !Actor || Sprite->Actor.Get() != Actor || !Hero || CVarDinkTalkFacing.GetValueOnGameThread() == 0 ||
		FVector::Dist2D(Actor->GetActorLocation(), Hero->GetActorLocation()) > FarCm)
	{
		End();
		return;
	}
	// The talk lasts while its script runs, and as long as either's last words are read.
	const FDinkScriptInstance* Talk = Story->FindInstance(Instance);
	const bool bRuns = Talk && Talk->Sprite == Handle && Talk->State != EDinkInstanceState::Idle && Talk->State != EDinkInstanceState::Finished;
	const bool bWords = Story->GetActiveTexts().ContainsByPredicate([this](const FDinkActiveText& T) { return T.Owner == Handle || T.Owner == 1; });
	Quiet = bRuns || bWords ? 0.f : Quiet + DeltaTime;
	if (Quiet > LingerSeconds)
	{
		End();
		return;
	}
	const FVector OtherNow = Actor->GetActorLocation(), DinkNow = Hero->GetActorLocation();
	constexpr double StepCm = .5; // one pixel of a walk is several centimetres
	if (bOtherFree && (Sprite->Dir != OtherDir || Sprite->bMoving || FVector::Dist2D(OtherNow, OtherAt) > StepCm))
	{
		bOtherFree = false;
		SetBodyYaw(*Actor, false, DinkNow);
	}
	ADinkGreyboxCharacter* Person = Cast<ADinkGreyboxCharacter>(Hero);
	if (bDinkFree && (!bRuns || !Person || Dink.Dir != DinkDir || Dink.bMoving || Person->HasPlayerKeysThisFrame() || FVector::Dist2D(DinkNow, DinkAt) > StepCm)) bDinkFree = false;
	OtherAt = OtherNow;
	DinkAt = DinkNow;
	if ((OtherNow - DinkNow).Size2D() < 10.0) return; // no direction to speak of
	if (bRuns) TurnView(*Hero, *Actor, DeltaTime);
	if (bOtherFree) SetBodyYaw(*Actor, true, DinkNow);
	if (bDinkFree)
	{
		const float Yaw = float(Hero->GetActorRotation().Yaw);
		const float Next = StepYaw(Yaw, float((OtherNow - DinkNow).Rotation().Yaw), DinkDeadBand, DinkTurnRate, DeltaTime);
		if (Next != Yaw)
		{
			Person->ClearPlayerFacing();
			Person->FaceDirectionNow(FRotator(0.f, Next, 0.f).Vector());
		}
	}
}
