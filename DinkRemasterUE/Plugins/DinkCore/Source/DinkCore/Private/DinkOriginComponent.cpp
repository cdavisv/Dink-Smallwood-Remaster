#include "DinkOriginComponent.h"
#include "DinkScreenIndex.h"
#include "GameFramework/Actor.h"

UDinkOriginComponent::UDinkOriginComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
	bWantsInitializeComponent = false;
}

void UDinkOriginComponent::OnRegister()
{
	Super::OnRegister();
	if (auto* Index = UDinkScreenIndexSubsystem::Get(GetWorld())) Index->InvalidateOrigins();
}

void UDinkOriginComponent::OnUnregister()
{
	if (auto* Index = UDinkScreenIndexSubsystem::Get(GetWorld())) Index->InvalidateOrigins();
	Super::OnUnregister();
}

UDinkOriginComponent* UDinkOriginComponent::FindOnActor(const AActor* Actor)
{
	return Actor ? Actor->FindComponentByClass<UDinkOriginComponent>() : nullptr;
}
