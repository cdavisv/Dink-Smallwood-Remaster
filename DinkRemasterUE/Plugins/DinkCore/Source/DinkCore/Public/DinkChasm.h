#pragma once

#include "CoreMinimal.h"

class UMaterialInterface;
class UProceduralMeshComponent;
struct FDinkLandformsData;

/** Visual relief only, on the Darklands' common 5 px lattice. */
namespace DinkChasm
{
	constexpr int32 Width = 121, Height = 81;
	constexpr double FloorCm = -3200.;
	DINKCORE_API bool Load(FDinkLandformsData& Data);
	DINKCORE_API bool Touches(TConstArrayView<uint8> Profile, FVector2D Pixel, double RadiusPx);
	DINKCORE_API void Split(const FVector& Pivot, TConstArrayView<uint8> Profile, TArray<FVector>& Vertices, TArray<int32>& Ground,
		TArray<int32>& Rock, TArray<FLinearColor>& Colours);
	void AddFaces(UProceduralMeshComponent& Mesh, TConstArrayView<uint8> Profile, const TArray<FVector>& Vertices, TConstArrayView<int32> Rock,
		TConstArrayView<FLinearColor> Colours, UMaterialInterface* Material);
	UProceduralMeshComponent* AddRanges(AActor& Holder, const FVector2D& Centre, UMaterialInterface* Material);
}
