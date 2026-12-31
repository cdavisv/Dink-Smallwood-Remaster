#include "DinkScriptFlightComponent.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/Actor.h"

UDinkScriptFlightComponent::UDinkScriptFlightComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostPhysics;   // after the script layer moved its sprite
}

double UDinkScriptFlightComponent::LiftAt(const FVector& LiftCm, double DistanceCm)
{
	if (LiftCm.Z <= 0.0) return LiftCm.X;
	return FMath::Lerp(LiftCm.X, LiftCm.Y, FMath::SmoothStep(0.0, 1.0, FMath::Clamp(DistanceCm / LiftCm.Z, 0.0, 1.0)));
}

FTransform UDinkScriptFlightComponent::Placed(const FBox& Bounds, const FVector& Centre, const FRotator& Pose, const FRotator& Spin, double Yaw, double Scale)
{
	const FQuat Turn = FRotator(0.0, Yaw, 0.0).Quaternion() * Spin.Quaternion() * Pose.Quaternion();
	return FTransform(Turn, Centre - Turn.RotateVector(Bounds.GetCenter() * Scale), FVector(Scale));
}

void UDinkScriptFlightComponent::Fly(UStaticMeshComponent* InMesh, const FFlight& InFlight, const FVector& InGroundOffset)
{
	const bool bNew = Mesh.Get() != InMesh;
	Mesh = InMesh;
	Flight = InFlight;
	GroundOffset = InGroundOffset;
	if (bNew && GetOwner())
	{
		Last = GetOwner()->GetActorLocation();
		Yaw = Flight.Yaw;
		Distance = 0.0;
		Spin = FRotator::ZeroRotator;
		Still = 0.f;
	}
	Place();
}

void UDinkScriptFlightComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const AActor* Owner = GetOwner();
	if (!Owner || !Mesh.IsValid()) return;
	const FVector Now = Owner->GetActorLocation();
	const FVector Step(Now.X - Last.X, Now.Y - Last.Y, 0.0);
	const double Length = Step.Size();
	Last = Now;
	if (Length > 400.0) return;                        // moved by a script, not flying
	Still = Length > 0.2 ? 0.f : Still + DeltaTime;
	if (Length > 0.2)
	{
		Distance += Length;
		if (Flight.bFaceTravel) Yaw = Step.Rotation().Yaw;
	}
	// The simulation moves sprites at 60 Hz: a frame without a step is not yet a stop.
	if (Still > 0.1f) return;
	Spin = (Spin + Flight.SpinPerSecond * DeltaTime).GetNormalized();
	Place();
}

void UDinkScriptFlightComponent::Place()
{
	const AActor* Owner = GetOwner();
	UStaticMeshComponent* Shown = Mesh.Get();
	if (!Owner || !Shown || !Shown->GetStaticMesh()) return;
	const FVector Centre = Owner->GetActorLocation() + GroundOffset + FVector(0.0, 0.0, LiftAt(Flight.LiftCm, Distance));
	Shown->SetWorldTransform(Placed(Shown->GetStaticMesh()->GetBoundingBox(), Centre, Flight.Pose, Spin, Yaw, Flight.Scale));
}
