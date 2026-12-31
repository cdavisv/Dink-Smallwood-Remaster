#pragma once

#include "CoreMinimal.h"

class USceneCaptureComponent2D;

namespace DinkWeather
{
	/** -1 follows the passing front, 0 clears the sky, 1 forces a downpour. */
	DINKCORE_API float Precipitation(double Seconds, float Override, bool bExposed);
	/** Apply persistent overrides to the secondary view only. */
	DINKCORE_API void ConfigureMirror(USceneCaptureComponent2D& Capture);
	/** All ordinary shores are at the same elevation above the map floor. */
	constexpr double ShoreZ = 3.;
	/** Conservative water-plane intersection with the mirrored camera. */
	DINKCORE_API bool ShoreInView(const FTransform& Pose, const FBox& Bounds);
	/** Seconds between shore captures. A camera cut needs the new view immediately. */
	DINKCORE_API float MirrorInterval(const FTransform& Previous, const FTransform& Current, bool bReflecting);
	/** Reflected camera and reversed-Z oblique near plane. Reject views looking away from water. */
	DINKCORE_API bool MirrorView(const FVector& Eye, FRotator View, FTransform& Capture, FMatrix& Projection);
}
