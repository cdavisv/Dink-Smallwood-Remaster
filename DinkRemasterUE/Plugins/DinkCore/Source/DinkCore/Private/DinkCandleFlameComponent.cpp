#include "DinkCandleFlameComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"

UDinkCandleFlameComponent::UDinkCandleFlameComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bAllowTickOnDedicatedServer = false;
	PrimaryComponentTick.TickGroup = TG_PostUpdateWork;
	SetMobility(EComponentMobility::Movable);
	SetCollisionEnabled(ECollisionEnabled::NoCollision);
	SetGenerateOverlapEvents(false);
	SetCanEverAffectNavigation(false);
	SetCastShadow(false);
	bAffectDistanceFieldLighting = false;
	bAffectDynamicIndirectLighting = false;
	bReceivesDecals = false;
}

void UDinkCandleFlameComponent::AttachToWick(UStaticMeshComponent& Holder, const FVector& Wick)
{
	// The room already owns the light. Only add the visible flame to the candle.
	auto* Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Dink/Photoreal/WallKits/M_Env_Flame.M_Env_Flame"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Material) return;
	auto* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	if (!Plane) return;
	auto* Flame = NewObject<UDinkCandleFlameComponent>(Holder.GetOwner());
	Flame->SetupAttachment(&Holder);
	Flame->SetStaticMesh(Plane);
	auto* WaxFlame = UMaterialInstanceDynamic::Create(Material, Flame);
	WaxFlame->SetScalarParameterValue(TEXT("Intensity"), 2.f);
	Flame->SetMaterial(0, WaxFlame);
	// The lamp shader tapers along U (the plane's X axis) and fills about 40% of its width.
	constexpr double Height = 5.4, Width = 5.6;
	Flame->SetRelativeTransform(FTransform(FRotator(90., 0., 0.), Wick + FVector(0., 0., Height / 2.),
		FVector(Height / 100., Width / 100., 1.)));
	Flame->RegisterComponent();
}

void UDinkCandleFlameComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTick)
{
	Super::TickComponent(DeltaTime, TickType, ThisTick);
	if (!GetOwner() || !GetOwner()->WasRecentlyRendered(.25f)) return;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager) return;
	// Change yaw only. Tilting with the camera would lift the base off the wick.
	const FVector ToCamera = (PC->PlayerCameraManager->GetCameraLocation() - GetComponentLocation()).GetSafeNormal2D();
	if (!ToCamera.IsNearlyZero() && FMath::Abs(GetUpVector().Dot(ToCamera)) < .9999)
		SetWorldRotation(FRotator(90., ToCamera.Rotation().Yaw, 0.));
}
