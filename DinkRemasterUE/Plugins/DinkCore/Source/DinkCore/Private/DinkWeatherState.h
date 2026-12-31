#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"

/** Render-only state owned by one world's life layer. Components belong to its transient holder. */
struct FDinkWeatherState
{
	void Initialize(AActor& Holder, class UMaterialParameterCollection* Collection);
	void Update(float Dt, bool bExposed, bool bSnow, double Time);
	void Draw(const FVector& Camera, const FVector& Forward, FVector Wind, float Budget, float Dt);
	void PrepareMirror();
	void Reflect(const FVector& Camera, FRotator View, float Dt);
	void Clear();
	bool IsReflecting() const { return bReflecting; }

	float Storm = 0.f, Wetness = 0.f;
	bool bFrozen = false, bOutside = false, bParked = true;
	TWeakObjectPtr<class UInstancedStaticMeshComponent> Pool;
	TArray<FTransform> Transforms;
	TArray<float> Data;

	struct FShore
	{
		TWeakObjectPtr<class UMeshComponent> Mesh;
		int32 Slot;
		TWeakObjectPtr<class UMaterialInstanceDynamic> Bound;
	};
	TArray<FShore> Shores;
	TWeakObjectPtr<class USceneCaptureComponent2D> Mirror;

private:
	TWeakObjectPtr<class UMaterialParameterCollectionInstance> Parameters;
	TWeakObjectPtr<class UPostProcessComponent> Grade;
	TWeakObjectPtr<class UDirectionalLightComponent> Sun;
	TWeakObjectPtr<class UExponentialHeightFogComponent> Fog;
	TWeakObjectPtr<class UMaterialInstanceDynamic> Cloud;
	float Coverage = 0.f;
	float SunLux = 0.f, Scatter = 0.f, Density = 0.f, Extinction = 0.f;
	float LastLight = 0.f, MirrorAge = 1.f;
	FTransform LastMirrorPose = FTransform::Identity;
	bool bReflecting = false;
	FVector2D Travel = FVector2D::ZeroVector;
	double Clock = 0.;
	void Light(float Amount);
	void StopMirror();
};
