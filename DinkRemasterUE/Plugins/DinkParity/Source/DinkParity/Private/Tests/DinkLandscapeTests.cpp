#include "DinkTestHelpers.h"
#include "DinkHorizon.h"
#include "DinkLandforms.h"
#include "DinkTerrainFit.h"
#include "ProceduralMeshComponent.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkShoreGridTest, "Dink.Art.Landscape.WaterGrid", DINK_TEST_FLAGS)
bool FDinkShoreGridTest::RunTest(const FString&)
{
	// A pond on a tapered, sheared screen. A single rectangular sheet misses the corners,
	// and even a quad through the corners is off by half a metre on its diagonal.
	FDinkScreenCorners Corners;
	Corners.NW = {100., 200.};
	Corners.NE = {156., 201.};
	Corners.SW = {107., 236.};
	Corners.SE = {161., 237.};
	const FVector Origin = DinkLayout::MapPixelToUnreal(Corners, 300, 200);
	auto* Mesh = NewObject<UProceduralMeshComponent>();
	DinkLandforms::ConfigureGround(*Mesh);
	DinkLandforms::CreateWaterSection(*Mesh, 0, Corners, Origin, 3.);
	const FProcMeshSection* Section = Mesh->GetProcMeshSection(0);
	if (!TestNotNull(TEXT("shore mesh"), Section)) return false;
	TestFalse(TEXT("no section collision"), Section->bEnableCollision);
	TestTrue(TEXT("no component collision"), Mesh->GetCollisionEnabled() == ECollisionEnabled::NoCollision);
	const auto& V = Section->ProcVertexBuffer;
	const auto& Indices = Section->ProcIndexBuffer;
	double MaxErrorCm = 0., Area = 0.;
	for (int32 I = 0; I < Indices.Num(); I += 3)
	{
		const auto& A = V[Indices[I]];
		const auto& B = V[Indices[I + 1]];
		const auto& C = V[Indices[I + 2]];
		const double Cross = FVector::CrossProduct(B.Position - A.Position, C.Position - A.Position).Z;
		if (Cross >= 0.) { AddError(TEXT("inverted water triangle")); return false; }
		Area -= Cross * .5;
		const FVector2D UV = (A.UV0 + B.UV0 + C.UV0) / 3.;
		const FVector Expected = DinkLayout::MapPixelToUnreal(Corners, UV.X * 600., UV.Y * 400., .03);
		const FVector Drawn = Origin + (A.Position + B.Position + C.Position) / 3.;
		MaxErrorCm = FMath::Max(MaxErrorCm, FVector::Distance(Drawn, Expected));
	}
	TestTrue(TEXT("shore follows the mask within two millimetres"), MaxErrorCm < .2);
	const double ExpectedM2 = FVector2D::CrossProduct(Corners.SE - Corners.NW, Corners.SW - Corners.NE) * .5;
	TestEqual(TEXT("entire surface covered"), Area, ExpectedM2 * 10000., .01);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkRidgeTest, "Dink.Art.Landscape.Horizon", DINK_TEST_FLAGS)
bool FDinkRidgeTest::RunTest(const FString&)
{
	for (const bool bDistant : {false, true})
	{
		TArray<FVector> V, Normals;
		TArray<int32> Indices;
		DinkHorizon::BuildRange(bDistant, V, Normals, Indices);
		if (!TestEqual(TEXT("one normal per vertex"), Normals.Num(), V.Num())) return false;
		TestTrue(TEXT("bounded triangle count"), !Indices.IsEmpty() && Indices.Num() <= 16000 * 3);
		double Highest = 0.;
		for (int32 I = 0; I < V.Num(); ++I)
		{
			if (V[I].ContainsNaN() || !Normals[I].IsNormalized() || Normals[I].Z <= 0.)
			{
				AddError(TEXT("invalid ridge or normal")); return false;
			}
			if (V[I].Size2D() < 47000.) { AddError(TEXT("backdrop intersects near terrain")); return false; }
			Highest = FMath::Max(Highest, V[I].Z);
		}
		TestTrue(TEXT("range breaks the horizon"), Highest > (bDistant ? 18000. : 5000.));
		// A vertical crack anywhere in the wrap would leave unpaired edges above the base.
		TMap<FIntPoint, int32> Edges;
		for (int32 I = 0; I < Indices.Num(); I += 3)
		{
			const FVector A = V[Indices[I]], B = V[Indices[I + 1]], C = V[Indices[I + 2]];
			if (FVector::CrossProduct(B - A, C - A).Z >= 0.) { AddError(TEXT("inverted ridge face")); return false; }
			for (int32 J = 0; J < 3; ++J)
			{
				const int32 P = Indices[I + J], Q = Indices[I + (J + 1) % 3];
				++Edges.FindOrAdd(FIntPoint(FMath::Min(P, Q), FMath::Max(P, Q)));
			}
		}
		for (const auto& Edge : Edges)
		{
			if (Edge.Value == 2 || (Edge.Value == 1 && V[Edge.Key.X].Z == 0. && V[Edge.Key.Y].Z == 0.)) continue;
			AddError(TEXT("open seam or non-manifold ridge")); return false;
		}
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkReliefFitTest, "Dink.Art.Landscape.RockFit", DINK_TEST_FLAGS)
bool FDinkReliefFitTest::RunTest(const FString&)
{
	// Off-centre pivot on a steep hillside. Every fragment must stay inside
	// the footprint checked against the original walkable surface.
	const FBox Bounds(FVector(-35., 10., -18.), FVector(104., 161., 244.));
	const FVector Site(310., 240., 185.);
	const double Radius = 96.;
	for (double Sink : {.12, .435})
		for (double Height : {.6, 1.})
			for (int32 J = 0; J < 12; ++J)
			{
				const double Angle = J * UE_TWO_PI / 12.;
				const FVector N = FVector(.7 * FMath::Sin(Angle), .55 * FMath::Cos(Angle), 1.).GetSafeNormal();
				const FTransform Fit = DinkTerrainFit::Rock(Bounds, Site, Radius, N, Angle, Sink, Height);
				for (int32 I = 0; I < 8; ++I)
				{
					const FVector P(I & 1 ? Bounds.Max.X : Bounds.Min.X, I & 2 ? Bounds.Max.Y : Bounds.Min.Y, I & 4 ? Bounds.Max.Z : Bounds.Min.Z);
					if (FVector::Dist2D(Fit.TransformPosition(P), Site) > Radius + .001)
					{
						AddError(TEXT("rock extends into walkable ground"));
						return false;
					}
				}
				const FVector Foot(Bounds.GetCenter().X, Bounds.GetCenter().Y, Bounds.Min.Z);
				TestTrue(TEXT("base enters the hillside"), FVector::DotProduct(Fit.TransformPosition(Foot) - Site, N) < 0.);
				TestTrue(TEXT("top is above the hillside"), FVector::DotProduct(Fit.TransformPosition(Foot + FVector::UpVector * Bounds.GetSize().Z) - Site, N) > 0.);
			}
	return true;
}

// Two skewed coastal quads and an inlet. The deep-water extension has
// to fit the outline exactly and leave the screen surfaces uncovered.
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkOpenSeaTest, "Dink.Art.Landscape.OpenSea", DINK_TEST_FLAGS)
bool FDinkOpenSeaTest::RunTest(const FString&)
{
	TArray<FDinkScreenCorners> Screens;
	auto Add = [&Screens](double X, double Y)
	{
		FDinkScreenCorners& C = Screens.AddDefaulted_GetRef();
		C.NW = {X, Y};
		C.NE = {X + 30., Y + 1.};
		C.SE = {X + 32., Y + 21.};
		C.SW = {X + 2., Y + 20.};
	};
	Add(-10., 10.);
	Add(20., 11.);
	Add(-8., 30.);
	TArray<FVector> V;
	TArray<int32> T;
	DinkHorizon::BuildSea(Screens, 5., V, T, 3.);
	if (!TestTrue(TEXT("extension built"), !T.IsEmpty() && T.Num() % 3 == 0)) return false;
	double Area = 0.;
	bool bCove = false;
	for (int32 I = 0; I < T.Num(); I += 3)
	{
		const FVector A = V[T[I]], B = V[T[I+1]], C = V[T[I+2]];
		const double Cross = FVector::CrossProduct(B-A, C-A).Z;
		if (Cross >= 0. || A.Z != 3. || B.Z != 3. || C.Z != 3.)
		{
			AddError(TEXT("bad sea triangle"));
			return false;
		}
		Area -= .5 * Cross;
		const FVector2D Centre = FVector2D(A+B+C) / 300.;
		for (const FDinkScreenCorners& S : Screens)
		{
			const FVector2D P = Centre - S.NW;
			const double U = (20.*P.X - 2.*P.Y) / 598.;
			const double W = (30.*P.Y - P.X) / 598.;
			if (U > 0. && U < 1. && W > 0. && W < 1.)
			{
				AddError(TEXT("open water overlaps a screen"));
				return false;
			}
		}
		auto Left = [](const FVector& P, const FVector& Q)
		{
			return FVector::CrossProduct(Q-P, FVector(3700., 4100., 3.)-P).Z;
		};
		bCove |= Left(A,B) <= 0. && Left(B,C) <= 0. && Left(C,A) <= 0.;
	}
	TestTrue(TEXT("inner corner flood reaches the inlet"), bCove);
	TestEqual(TEXT("bounding rectangle less three parallelograms"), Area, (72.*51. - 3.*598.) * 10000., .01);
	const TArray<int32> SeaIndices = T;
	DinkHorizon::BuildSea(Screens, 5., V, T, 0.);
	TestTrue(TEXT("ice follows the same margins"), SeaIndices == T);
	TestFalse(TEXT("ice is level with the frozen lake"), V.ContainsByPredicate([](const FVector& P) { return P.Z != 0.; }));
	DinkHorizon::BuildSea({}, 5., V, T, 3.);
	TestTrue(TEXT("no sea over an empty sheet"), V.IsEmpty() && T.IsEmpty());
	return true;
}
