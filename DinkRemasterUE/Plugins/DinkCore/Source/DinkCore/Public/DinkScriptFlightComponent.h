#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DinkScriptFlightComponent.generated.h"

/**
 * A thing a script throws (arrow, axe, ice star), 31 December 2026. The 1997 missile is a flat picture sliding over the
 * ground; its mesh is carried here at the height it was thrown from, sinks to the height of what it hits, turns into its
 * path and tumbles while it moves. Presentation only: the sprite, its hardness, its hits and its shadow rules are unchanged.
 * It stops turning when the sprite stops, so an arrow that struck a tree stays as it struck.
 */
UCLASS(ClassGroup = (Dink), HideCategories = (Activation, Cooking, Collision))
class DINKCORE_API UDinkScriptFlightComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UDinkScriptFlightComponent();

	/** families.json row fields of a flying row (see FDinkFamilyBinding). */
	struct FFlight
	{
		FVector LiftCm = FVector::ZeroVector;      // height at the start, height at the end, distance between the two
		FRotator SpinPerSecond = FRotator::ZeroRotator;
		FRotator Pose = FRotator::ZeroRotator;     // how the mesh is held before it tumbles
		double Yaw = 0.0;                          // until it has moved
		bool bFaceTravel = false;
		double Scale = 1.0;
	};

	/** Starts (or restates) the flight of Mesh, whose sprite stands GroundOffset below the owner's location. */
	void Fly(UStaticMeshComponent* InMesh, const FFlight& InFlight, const FVector& InGroundOffset);

	/** Height after a distance: from X to Y over Z cm, then Y. */
	static double LiftAt(const FVector& LiftCm, double DistanceCm);
	/** Mesh transform with the middle of its bounds at Centre, posed, tumbled and turned to Yaw. */
	static FTransform Placed(const FBox& Bounds, const FVector& Centre, const FRotator& Pose, const FRotator& Spin, double Yaw, double Scale);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

private:
	void Place();

	TWeakObjectPtr<UStaticMeshComponent> Mesh;
	FFlight Flight;
	FVector GroundOffset = FVector::ZeroVector;
	FVector Last = FVector::ZeroVector;
	FRotator Spin = FRotator::ZeroRotator;
	double Yaw = 0.0;
	double Distance = 0.0;
	float Still = 0.f;
};
