#pragma once

#include "CoreMinimal.h"

class AActor;

/** Distant terrain in backdrop-local centimetres. Each ring closes on its first column. */
namespace DinkHorizon
{
	DINKCORE_API void BuildRange(bool bDistant, TArray<FVector>& Vertices, TArray<FVector>& Normals, TArray<int32>& Triangles);
	void AddRanges(AActor& Backdrop);
}
