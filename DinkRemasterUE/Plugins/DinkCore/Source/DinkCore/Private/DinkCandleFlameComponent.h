#pragma once

#include "Components/StaticMeshComponent.h"
#include "DinkCandleFlameComponent.generated.h"

/** One upright flame. Crossing two lamp cards splits the tip in close-ups. */
UCLASS(NotBlueprintable, Transient)
class UDinkCandleFlameComponent final : public UStaticMeshComponent
{
	GENERATED_BODY()

public:
	UDinkCandleFlameComponent();
	static void AttachToWick(UStaticMeshComponent& Holder, const FVector& Wick);

private:
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTick) override;
};
