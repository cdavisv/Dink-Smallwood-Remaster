#include "DinkHumanoidComponent.h"
#include "DinkPerfScope.h"
#include "DinkLandforms.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/BlendSpace.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"

namespace
{
TAutoConsoleVariable<float> CVarNpcSmoothTime(TEXT("dink.Npc.SmoothTime"), .18f,
	TEXT("Averaging time of an NPC body's position, s: turns the script's pixel steps into continuous motion (0: the body is glued to the scripted position)."));
TAutoConsoleVariable<float> CVarNpcTurnRate(TEXT("dink.Npc.TurnRateDeg"), 300.f,
	TEXT("How fast an NPC body turns to a new facing, degrees per second."));
TAutoConsoleVariable<int32> CVarNpcLatePresent(TEXT("dink.Npc.LatePresent"), 1,
	TEXT("1: an NPC body is put on its smoothed position and facing again at the end of the frame, after the scripts have moved its actor. 0: only in the component's own tick, before the scripts run (the stutter of the 13 Nov 2026 build: the body steps forward with each scripted pixel and back on the next frame). For comparison only."));
}

FVector FDinkBodySmoother::Update(const FVector& Target, float TargetYawDeg, float DeltaTime)
{
	if (!bReady || SmoothTime <= 0.f || FVector::DistSquared2D(Target, Position) > FMath::Square(WarpDistance))
	{
		// First frame, a warp, or smoothing switched off: the body is where the script is.
		Reset(Target, TargetYawDeg);
		return Position;
	}
	if (DeltaTime <= SMALL_NUMBER || !FMath::IsFinite(DeltaTime)) return Position; // paused
	Position.Z = Target.Z;
	// Critically damped spring towards the scripted position, in fixed substeps so that the
	// result does not depend on the frame rate.
	const float Omega = 2.f / SmoothTime;
	float Remaining = FMath::Min(DeltaTime, .25f);
	while (Remaining > SMALL_NUMBER)
	{
		const float Step = FMath::Min(Remaining, 1.f / 240.f);
		FVector To = Target - Position;
		To.Z = 0.;
		Velocity += (To * double(Omega * Omega) - Velocity * double(2.f * Omega)) * double(Step);
		Velocity.Z = 0.;
		Position += Velocity * double(Step);
		Remaining -= Step;
	}
	if (FVector::DistSquared2D(Target, Position) < .0004 && Velocity.SizeSquared2D() < .01) { Position.X = Target.X; Position.Y = Target.Y; Velocity = FVector::ZeroVector; }
	// Face along the motion while moving, the scripted facing once there.
	const float WantYaw = Velocity.SizeSquared2D() > FMath::Square(25.) ? float(FMath::RadiansToDegrees(FMath::Atan2(Velocity.Y, Velocity.X))) : TargetYawDeg;
	const float Turn = TurnRateDeg * DeltaTime;
	Yaw = FRotator::NormalizeAxis(Yaw + FMath::Clamp(FMath::FindDeltaAngleDegrees(Yaw, WantYaw), -Turn, Turn));
	return Position;
}

UDinkHumanoidComponent::UDinkHumanoidComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	SetMobility(EComponentMobility::Movable);
	SetCollisionProfileName(TEXT("NoCollision"));
	SetGenerateOverlapEvents(false);
	SetCanEverAffectNavigation(false);
	VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	// No NPC body carries cloth. With cloth allowed, every tick of USkeletalMeshComponent asks the mesh whether it has active clothing,
	// which in an editor build walks the mesh's render data (USkeletalMesh::ComputeActiveClothingAssets) for every NPC, on and off screen;
	// that walk is where the 14 Nov 2026 crash on entering SCR_064 read freed memory (the Mother's SK_Mother_Photoreal, alpha bug A9).
	bAllowClothActors = false;
	// After the tickable objects (the story moves script actors there) and before the frame is drawn.
	PresentTick.TickGroup = TG_PostUpdateWork;
	PresentTick.bCanEverTick = true;
	PresentTick.bStartWithTickEnabled = true;
}

void FDinkHumanoidPresentTickFunction::ExecuteTick(float DeltaTime, ELevelTick TickType, ENamedThreads::Type CurrentThread, const FGraphEventRef& MyCompletionGraphEvent)
{
	if (IsValid(Target) && Target->IsRegistered() && TickType != LEVELTICK_ViewportsOnly && CVarNpcLatePresent.GetValueOnGameThread() != 0) Target->PresentBody();
}

void UDinkHumanoidComponent::RegisterComponentTickFunctions(bool bRegister)
{
	Super::RegisterComponentTickFunctions(bRegister);
	if (bRegister)
	{
		if (!PresentTick.IsTickFunctionRegistered() && SetupActorComponentTickFunction(&PresentTick))
		{
			PresentTick.Target = this;
			PresentTick.AddPrerequisite(this, PrimaryComponentTick);
		}
	}
	else if (PresentTick.IsTickFunctionRegistered())
	{
		PresentTick.UnRegisterTickFunction();
	}
}

FVector UDinkHumanoidComponent::GetShownLocation() const
{
	const AActor* Owner = GetOwner();
	return bBodyAnimation && Smoother.IsReady() ? Smoother.GetLocation() : Owner ? Owner->GetActorLocation() : GetComponentLocation();
}

float UDinkHumanoidComponent::GetShownYaw() const
{
	const AActor* Owner = GetOwner();
	return bBodyAnimation && Smoother.IsReady() ? Smoother.GetYaw() : Owner ? float(Owner->GetActorRotation().Yaw) : 0.f;
}

void UDinkHumanoidComponent::PresentBody()
{
	AActor* Owner = GetOwner();
	if (!Owner || !bBodyAnimation || !Smoother.IsReady()) return;
	const FVector Location = Owner->GetActorLocation();
	const float ActorYaw = float(Owner->GetActorRotation().Yaw);
	// A warp since the component ticked (a screen change, sp_x): the body goes with the actor at once.
	if (FVector::DistSquared2D(Location, Smoother.GetLocation()) > FMath::Square(Smoother.WarpDistance)) Smoother.Reset(Location, ActorYaw);
	FVector Visual = Smoother.GetLocation();
	Visual.Z = Location.Z + DinkLandforms::BodyGroundDeltaCm(Owner, Visual);
	// The lag and the eased facing are applied on top of whatever transform art authored;
	// if someone replaced that transform since it was last applied, start from theirs.
	const FTransform Parent = GetAttachParent() ? GetAttachParent()->GetComponentTransform() : FTransform::Identity;
	const FVector BaseLocation = bLagApplied && GetRelativeLocation().Equals(LastLocation, .001) ? GetRelativeLocation() - AppliedLag : GetRelativeLocation();
	const FQuat Current = GetRelativeRotation().Quaternion();
	const FQuat BaseRotation = bBodyRotationApplied && Current.Equals(LastBodyRotation, .00001f) ? AppliedBodyRotation.Inverse() * Current : Current;
	AppliedLag = Parent.InverseTransformVector(Visual - Location);
	LastLocation = BaseLocation + AppliedLag;
	AppliedBodyRotation = FQuat(FVector::UpVector, FMath::DegreesToRadians(FMath::FindDeltaAngleDegrees(ActorYaw, Smoother.GetYaw())));
	LastBodyRotation = AppliedBodyRotation * BaseRotation;
	SetRelativeLocationAndRotation(LastLocation, LastBodyRotation);
	bLagApplied = bBodyRotationApplied = true;
}

void UDinkHumanoidComponent::Configure(USkeletalMesh* Mesh, UBlendSpace* Locomotion, const TMap<FName, FDinkBodyClip>* Library, FName Set)
{
	// A script size/profile reapply may already have supplied a fresh authored transform.
	// Strip our last lean/lag only if that exact pose is still ours; never remove it from a new base.
	const FQuat Current = GetRelativeRotation().Quaternion();
	if (bBodyRotationApplied && Current.Equals(LastBodyRotation, .00001f))
		SetRelativeRotation(AppliedBodyRotation.Inverse() * Current);
	if (bLagApplied && GetRelativeLocation().Equals(LastLocation, .001))
		SetRelativeLocation(GetRelativeLocation() - AppliedLag);
	AppliedBodyRotation = FQuat::Identity;
	AppliedLag = FVector::ZeroVector;
	bBodyRotationApplied = bLagApplied = false;
	SetSkeletalMesh(Mesh);
	LocomotionAsset = Locomotion;
	bBodyAnimation = false;
	if (Mesh && Library && !Set.IsNone() && !Library->IsEmpty())
	{
		SetAnimationMode(EAnimationMode::AnimationBlueprint);
		SetAnimInstanceClass(UDinkBodyAnimInstance::StaticClass());
		UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetAnimInstance());
		bBodyAnimation = Body && Body->Configure(*Library, Set);
	}
	if (!bBodyAnimation && Locomotion)
	{
		SetAnimationMode(EAnimationMode::AnimationSingleNode);
		PlayAnimation(Locomotion, true);
		if (UAnimSingleNodeInstance* Animation=GetSingleNodeInstance()) Animation->SetPlayRate(1.f);
	}
	Motion.Reset();
	BodyDynamics.Reset();
	Smoother = FDinkBodySmoother();
	LocomotionSpeed = ScriptedSpeed = 0.f;
}

void UDinkHumanoidComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	DINK_PERF_SCOPE(Dink_Humanoid_Tick);
	AActor* Owner = GetOwner();
	if (Owner && bBodyAnimation)
	{
		const FVector Location = Owner->GetActorLocation();
		ScriptedSpeed = Motion.Update(Location, DeltaTime);
		Smoother.SmoothTime = CVarNpcSmoothTime.GetValueOnGameThread();
		Smoother.TurnRateDeg = CVarNpcTurnRate.GetValueOnGameThread();
		const float ActorYaw = float(Owner->GetActorRotation().Yaw);
		Smoother.Update(Location, TalkYaw.Get(ActorYaw), DeltaTime);
		LocomotionSpeed = Smoother.GetSpeed();
		// Shown now for anything that reads the body during this frame, and again at the end of the
		// frame (PresentTick), once the scripts have moved and turned the actor.
		PresentBody();
		if (UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetAnimInstance()))
		{
			// The clips are the mannequin's size: a smaller body covers less ground per step.
			Body->SetMotion(LocomotionSpeed / FMath::Max(.1f, float(GetComponentScale().Z)), false, 1.f);
			Body->SetPosture(Posture);
			Body->SetArmFade(ArmFade);
			UpdateLook(*Body, DeltaTime);
		}
	}
	else if (Owner)
	{
		const FVector Location = Owner->GetActorLocation();
		const FQuat Current = GetRelativeRotation().Quaternion();
		const FQuat Base = bBodyRotationApplied && Current.Equals(LastBodyRotation, .00001f)
			? AppliedBodyRotation.Inverse() * Current : Current;
		AppliedBodyRotation = BodyDynamics.Update(Location, Owner->GetActorQuat(), DeltaTime).Quaternion();
		LastBodyRotation = AppliedBodyRotation * Base;
		SetRelativeRotation(LastBodyRotation);
		bBodyRotationApplied = true;
		LocomotionSpeed = ScriptedSpeed = Motion.Update(Location, DeltaTime);
		if (UAnimSingleNodeInstance* Animation = GetSingleNodeInstance(); Animation && LocomotionAsset)
		{
			FVector Position = FVector::ZeroVector;
			float MaxSpeed=0.f;
			for (int32 Axis = 0; Axis < 3; ++Axis)
			{
				const FBlendParameter& Parameter = LocomotionAsset->GetBlendParameter(Axis);
				if (Parameter.DisplayName.Contains(TEXT("Speed")))
				{
					Position[Axis] = FMath::Clamp(LocomotionSpeed, Parameter.Min, Parameter.Max);
					MaxSpeed=Parameter.Max;
				}
			}
			Animation->SetBlendSpacePosition(Position);
			Animation->SetPlayRate(MaxSpeed>0.f ? FMath::Clamp(LocomotionSpeed/MaxSpeed,1.f,3.f) : 1.f);
		}
	}
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
}

void UDinkHumanoidComponent::SetArmFade(FVector2f Fade)
{
	ArmFade = Fade;
	if (UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetAnimInstance())) Body->SetArmFade(Fade);
}

void UDinkHumanoidComponent::SetSlowCadencePower(float Power)
{
	if (UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetAnimInstance())) Body->SetSlowCadencePower(Power);
}

void UDinkHumanoidComponent::UpdateLook(UDinkBodyAnimInstance& Body, float DeltaTime)
{
	// A townsperson turns the head to Dink when he comes near in front of them, and lets go when he walks behind or away.
	const UWorld* World = GetWorld();
	const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	const APawn* Hero = PC ? PC->GetPawn() : nullptr;
	float Want = 0.f;
	FVector Target = LookTarget;
	if (Hero && !Hero->IsHidden())
	{
		Target = Hero->GetActorLocation() + FVector(0, 0, 62.f);
		const FVector To = Target - GetComponentLocation();
		// The body faces its component's +Y.
		const FVector Forward = GetComponentTransform().TransformVectorNoScale(FVector::YAxisVector).GetSafeNormal2D();
		const float Angle = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(FVector::DotProduct(Forward, To.GetSafeNormal2D())), -1.f, 1.f)));
		const float Dist = float(To.Size2D());
		const bool bNear = bLooking ? (Dist < 560.f && Angle < 118.f) : (Dist < 430.f && Angle < 92.f);
		bLooking = bNear && Dist > 30.f;
		// Hurrying, the eyes stay on the way ahead.
		Want = bLooking ? FMath::Clamp(1.2f - LocomotionSpeed / 250.f, 0.f, 1.f) : 0.f;
	}
	else bLooking = false;
	LookTarget = FMath::VInterpTo(LookTarget.IsNearlyZero() ? Target : LookTarget, Target, DeltaTime, 6.f);
	LookWeight = FMath::FInterpConstantTo(LookWeight, Want, DeltaTime, Want > LookWeight ? 1.6f : 1.1f);
	Body.SetLookAt(LookTarget, FMath::SmoothStep(0.f, 1.f, LookWeight));
}
