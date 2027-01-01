#include "DinkConversationPresenter.h"
#include "DinkCreatureClassComponent.h"
#include "DinkCreatureSubsystem.h"
#include "DinkDirector.h"
#include "DinkHumanoidComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Misc/App.h"

static TAutoConsoleVariable<int32> CVarDinkTalkFacing(TEXT("dink.TalkFacing"), 1,
	TEXT("1 (default): in a talk the player starts, Dink and the other one turn to each other. 0: both keep the direction of their 1997 picture."));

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
	bOtherFree = bDinkFree = true;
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
