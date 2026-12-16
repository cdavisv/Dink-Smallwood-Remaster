#pragma once

#include "CoreMinimal.h"
#include <array>

struct FBodyInstance;

namespace DinkFoundationLiveGeometry
{
    // Three exact float32 positions in winding order. Canonicalize the
    // starting vertex and signed zero, retaining even repeated faces.
    using FTriangleKey = std::array<uint32, 9>;
    DINKCORE_API FTriangleKey TriangleSignature(const FVector3f& A, const FVector3f& B, const FVector3f& C);

    // Reads the registered body's single query/simulation triangle shape under
    // the physics lock. The optional pose is the runtime verifier's body check.
    DINKCORE_API bool ReadTriangleSignatures(const FBodyInstance& Body, const FTransform* ExpectedBodyPose,
        TArray<FTriangleKey>& Out, FString& Error);
}
