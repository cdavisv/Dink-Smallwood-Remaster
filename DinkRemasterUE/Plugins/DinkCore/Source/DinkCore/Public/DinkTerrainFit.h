#pragma once

#include "CoreMinimal.h"

namespace DinkTerrainFit
{
	// Keep every corner inside the collision-checked XY disc, even with an
	// off-centre pivot, a sloping ground plane and a tall, narrow mesh.
	inline FTransform Rock(const FBox& Bounds, const FVector& Centre, double Radius, const FVector& Normal,
		double Yaw, double Sink, double HeightScale = 1.)
	{
		const FVector Up = (FVector::UpVector + Normal.GetSafeNormal()).GetSafeNormal();
		const FQuat Rotation = FQuat::FindBetweenNormals(FVector::UpVector, Up) * FQuat(FVector::UpVector, Yaw);
		const FVector Stretch(1., 1., HeightScale);
		const FVector Base(Bounds.GetCenter().X, Bounds.GetCenter().Y, Bounds.Min.Z + Bounds.GetSize().Z * Sink);
		double Reach = 1.;
		for (int32 I = 0; I < 8; ++I)
		{
			const FVector Corner(I & 1 ? Bounds.Max.X : Bounds.Min.X, I & 2 ? Bounds.Max.Y : Bounds.Min.Y,
				I & 4 ? Bounds.Max.Z : Bounds.Min.Z);
			Reach = FMath::Max(Reach, Rotation.RotateVector((Corner - Base) * Stretch).Size2D());
		}
		const FVector Scale = Stretch * (Radius / Reach);
		return FTransform(Rotation, Centre - Rotation.RotateVector(Base * Scale), Scale);
	}
}
