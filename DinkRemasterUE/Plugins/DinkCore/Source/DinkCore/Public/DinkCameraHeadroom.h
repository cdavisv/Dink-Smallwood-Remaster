#pragma once
#include "CoreMinimal.h"

namespace DinkCameraHeadroom
{
/** The spring arm sweeps collision, but the visible hills have none. Bound the slope of
 * the entire orbit ray, including the two sides of the near plane. A wall may shorten the
 * arm to any point on this ray. Sampling out to the full arm is conservative at an incline.
 */
inline double FloorPitchLimit(const FVector& Pivot, double Yaw, double Length, double Clearance,
    TFunctionRef<double(FVector2D)> Height)
{
    if (Length <= 0. || !FMath::IsFinite(Length)) return 0.;
    const FVector2D Back(-FRotator(0.,Yaw,0.).Vector());
    const FVector2D Side(-Back.Y, Back.X);
    double Slope = FMath::Tan(FMath::DegreesToRadians(15.));
    const int32 Count = FMath::Clamp(FMath::CeilToInt(Length / 25.), 1, 64);
    for (int32 I = 1; I <= Count; ++I)
    {
        const double Distance = Length * I / Count;
        const FVector2D Centre = FVector2D(Pivot) + Back * Distance;
        const FVector2D Edge = Side * FMath::Min(Distance, Clearance * .55);
        const double Floor = FMath::Max3(Height(Centre), Height(Centre + Edge), Height(Centre - Edge));
        Slope = FMath::Min(Slope, (Pivot.Z - Floor - Clearance) / Distance);
    }
    return FMath::Max(-85., FMath::RadiansToDegrees(FMath::Atan(Slope)));
}

/** Retain the original exterior side without mistaking an edge contact's face normal
 * for the swept sphere's contact normal. Baseline face clearance can be below ProbeSize.
 */
inline bool PreservesExteriorFace(const FVector& BaseEye,const FVector& CandidateEye,
    const FVector& ImpactPoint,const FVector& ImpactNormal)
{
    if (BaseEye.ContainsNaN() || CandidateEye.ContainsNaN() || ImpactPoint.ContainsNaN() ||
        ImpactNormal.ContainsNaN() || ImpactNormal.IsNearlyZero()) return false;
    const double Before=FVector::DotProduct(BaseEye-ImpactPoint,ImpactNormal);
    const double After=FVector::DotProduct(CandidateEye-ImpactPoint,ImpactNormal);
    return Before>0 && After>0 && After+.5>=Before;
}

/** Minimum world-Z eye translation that puts the capsule top below the upper NDC margin.
 * ProjectionY and OffsetY are the actual perspective projection M[1][1] and M[2][1].
 * No world/input state; a non-visible point, invalid projection or infeasible bound fails closed.
 */
inline bool MinimumLift(const FVector& Top, const FVector& Eye, const FVector& Forward,
    const FVector& Up, double ProjectionY, double OffsetY, double MarginNDC,
    double MaxLift, double& OutLift)
{
    OutLift=0;
    if (Top.ContainsNaN() || Eye.ContainsNaN() || Forward.ContainsNaN() || Up.ContainsNaN() ||
        !FMath::IsFinite(ProjectionY) || ProjectionY<=0 || !FMath::IsFinite(OffsetY) ||
        !FMath::IsFinite(MarginNDC) || MarginNDC<0 || MarginNDC>=1 ||
        !FMath::IsFinite(MaxLift) || MaxLift<0 ||
        !FMath::IsNearlyEqual(Forward.SizeSquared(),1.,1.e-5) ||
        !FMath::IsNearlyEqual(Up.SizeSquared(),1.,1.e-5) ||
        FMath::Abs(FVector::DotProduct(Forward,Up))>1.e-5) return false;
    const FVector Delta=Top-Eye;
    const double Depth=FVector::DotProduct(Delta,Forward);
    if (Depth<=1.e-4) return false;
    const double Slope=(1.-MarginNDC-OffsetY)/ProjectionY;
    const double Excess=FVector::DotProduct(Delta,Up)-Slope*Depth;
    if (Excess<=1.e-6) return true;
    const double Improvement=Up.Z-Slope*Forward.Z;
    if (Improvement<=1.e-6) return false;
    const double Lift=Excess/Improvement;
    if (!FMath::IsFinite(Lift) || Lift>MaxLift) return false;
    OutLift=Lift;
    return true;
}
}
