#pragma once

#include "CoreMinimal.h"
#include "DinkLayout.h"

class UMaterialInterface;
class UProceduralMeshComponent;

class AActor;

/** Distant terrain in backdrop-local centimetres. Each ring closes on its first column. */
namespace DinkHorizon
{
	DINKCORE_API void BuildRange(bool bDistant, TArray<FVector>& Vertices, TArray<FVector>& Normals, TArray<int32>& Triangles);
	void AddRanges(AActor& Backdrop);
	/** Fill only outside the screen polygons, at water height or level with the ice. */
	DINKCORE_API void BuildSea(const TArray<FDinkScreenCorners>& Screens, double MarginM, TArray<FVector>& Vertices, TArray<int32>& Indices, double SurfaceCm);
	UProceduralMeshComponent* AddSea(AActor& Owner, const TArray<FDinkScreenCorners>& Screens, UMaterialInterface* Water, double SurfaceCm);
}
