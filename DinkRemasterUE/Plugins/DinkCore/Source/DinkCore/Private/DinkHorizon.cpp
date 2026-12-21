#include "DinkHorizon.h"
#include "DinkLandforms.h"
#include "GameFramework/Actor.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"

static TAutoConsoleVariable<int32> CVarDinkRidges(TEXT("dink.HorizonRidges"), 1,
	TEXT("Add foothills and distant rock ridges to the moving outdoor backdrop (read at world start)."));

void DinkHorizon::BuildRange(bool bDistant, TArray<FVector>& Vertices, TArray<FVector>& Normals, TArray<int32>& Triangles)
{
	// Sample in the unit circle so that even the fine ridges and their normals wrap at north.
	const int32 Columns = bDistant ? 768 : 512;
	constexpr int32 Rows = 11;
	Vertices.Reset(Columns * Rows);
	Normals.SetNumUninitialized(Columns * Rows);
	Triangles.Reset(6 * Columns * (Rows - 1));
	for (int32 I = 0; I < Columns; ++I)
	{
		const double Angle = UE_DOUBLE_TWO_PI * I / Columns;
		const FVector2D Dir(FMath::Cos(Angle), FMath::Sin(Angle));
		const FVector2D Offset = bDistant ? FVector2D(19.4, 31.8) : FVector2D(2.1, 7.2);
		auto Noise = [&](double Freq, double Drift = 0.)
		{
			return double(FMath::PerlinNoise2D(Dir * Freq + Offset + FVector2D(Drift, Drift * .45)));
		};
		const double Front = bDistant ? 1160. : 480.;
		const double Span = bDistant ? 790. + 260. * Noise(3.) : 410. + 140. * Noise(4.);
		// Broad passes interrupt the skyline. Keep the two ranges out of phase.
		const double Mass = .49 + .76 * Noise(1.25) + .60 * Noise(2.3) + .26 * Noise(5.1) + .09 * Noise(12.);
		for (int32 J = 0; J < Rows; ++J)
		{
			// Long spurs run down from the crest, with a shorter, steeper back face.
			const double T = J / 8.;
			const double Profile = T <= 1. ? FMath::Pow(T, 1.32) : 1. - (T - 1.) / .25;
			const double Folds = .125 * Noise(14., 1.35 * T) + .057 * Noise(33., 2.4 * T) + .031 * Noise(77., 3.2 * T)
				+ .015 * Noise(143., 3.7 * T);
			const double Height = (bDistant ? 265. : 76.) * Profile *
				FMath::Clamp(Mass + (bDistant ? 1. : .55) * Folds, .08, 1.15);
			const double Radius = Front + Span * T;
			Vertices.Emplace(Dir * (100. * Radius), 100. * Height);
		}
	}
	for (int32 I = 0; I < Columns; ++I)
		for (int32 J = 0; J < Rows; ++J)
		{
			const int32 A = I * Rows + J, B = ((I + 1) % Columns) * Rows + J;
			const int32 Prev = ((I + Columns - 1) % Columns) * Rows + J;
			const FVector Radial = Vertices[A + int32(J + 1 < Rows)] - Vertices[A - int32(J > 0)];
			Normals[A] = FVector::CrossProduct(Radial, Vertices[B] - Vertices[Prev]).GetSafeNormal();
			if (J + 1 < Rows) Triangles.Append({A, B, B + 1, A, B + 1, A + 1});
		}
}

void DinkHorizon::AddRanges(AActor& Backdrop)
{
	if (!CVarDinkRidges.GetValueOnGameThread() || !Backdrop.GetRootComponent()) return;
	auto* Mesh = NewObject<UProceduralMeshComponent>(&Backdrop, TEXT("DinkHorizon"));
	Mesh->SetupAttachment(Backdrop.GetRootComponent());
	DinkLandforms::ConfigureGround(*Mesh);
	Mesh->SetCanEverAffectNavigation(false);
	Mesh->SetCastShadow(false);
	Mesh->bAffectDistanceFieldLighting = false;
	Mesh->bAffectDynamicIndirectLighting = false;
	Mesh->bReceivesDecals = false;
	for (int32 K = 0; K < 2; ++K)
	{
		const TCHAR* Path = K == 0
			? TEXT("/Game/Dink/Materials/Environment/MI_Env_Terrain_Backdrop.MI_Env_Terrain_Backdrop")
			: TEXT("/Game/Dink/Materials/Environment/MI_Env_Terrain_CliffRock.MI_Env_Terrain_CliffRock");
		UMaterialInterface* Source = LoadObject<UMaterialInterface>(nullptr, Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!Source) continue;
		UMaterialInstanceDynamic* Material = UMaterialInstanceDynamic::Create(Source, Mesh);
		Material->SetVectorParameterValue(TEXT("TintA"), K == 0 ? FLinearColor(.26f, .38f, .30f) : FLinearColor(.34f, .44f, .58f));
		TArray<FVector> Vertices, Normals;
		TArray<int32> Triangles;
		BuildRange(K == 1, Vertices, Normals, Triangles);
		TArray<FProcMeshTangent> Tangents;
		Tangents.Reserve(Normals.Num());
		for (const FVector& N : Normals)
			Tangents.Emplace(FVector::VectorPlaneProject(FVector::ForwardVector, N).GetSafeNormal(), false);
		Mesh->CreateMeshSection_LinearColor(K, Vertices, Triangles, Normals, {}, {}, Tangents, false);
		Mesh->SetMaterial(K, Material);
	}
	Mesh->RegisterComponent();
	Backdrop.AddInstanceComponent(Mesh);
}

// Each map sheet is a union of convex, often sheared quads. Slice at every corner
// so each covered span has straight sides, then emit only the gaps between spans.
// Shared corners in the layout may differ by millimetres from rounding.
void DinkHorizon::BuildSea(const TArray<FDinkScreenCorners>& Screens, double MarginM,
	TArray<FVector>& Vertices, TArray<int32>& Indices, double SurfaceCm)
{
	Vertices.Reset();
	Indices.Reset();
	if (Screens.IsEmpty() || MarginM <= 0.) return;
	FBox2D Bounds(ForceInit);
	TArray<double> Rows;
	for (const auto& S : Screens)
		for (const FVector2D& C : {S.NW, S.NE, S.SW, S.SE})
		{
			Bounds += C;
			Rows.Add(C.Y);
		}
	Bounds = Bounds.ExpandBy(MarginM);
	Rows.Add(Bounds.Min.Y);
	Rows.Add(Bounds.Max.Y);
	Rows.Sort();
	struct FSpan
	{
		// X at the top and bottom of this strip, in metres.
		FVector2D Left, Right;
	};
	TArray<FSpan> Land;
	for (int32 I = 1; I < Rows.Num(); ++I)
	{
		const double Top = Rows[I - 1], Bottom = Rows[I];
		if (Bottom <= Top) continue;
		const double Mid = .5 * (Top + Bottom);
		Land.Reset();
		for (const auto& S : Screens)
		{
			const FVector2D P[] = {S.NW, S.NE, S.SE, S.SW};
			FVector2D Ends[2];
			int32 Count = 0;
			for (int32 J = 0; J < 4 && Count < 2; ++J)
			{
				const FVector2D& A = P[J];
				const FVector2D& B = P[(J + 1) % 4];
				if ((A.Y < Mid) == (B.Y < Mid)) continue;
				const double Slope = (B.X - A.X) / (B.Y - A.Y);
				Ends[Count++] = FVector2D(A.X + Slope * (Top - A.Y), A.X + Slope * (Bottom - A.Y));
			}
			if (Count != 2) continue;
			if (Ends[0].X + Ends[0].Y > Ends[1].X + Ends[1].Y) Swap(Ends[0], Ends[1]);
			Land.Add({Ends[0], Ends[1]});
		}
		Land.Sort([](const FSpan& A, const FSpan& B) { return A.Left.X + A.Left.Y < B.Left.X + B.Left.Y; });
		FVector2D West(Bounds.Min.X, Bounds.Min.X);
		auto Water = [&](FVector2D East)
		{
			if (FMath::Max(East.X - West.X, East.Y - West.Y) < .02) return;
			const int32 N = Vertices.Num();
			Vertices.Emplace(West.X * 100., Top * 100., SurfaceCm);
			Vertices.Emplace(FMath::Max(East.X, West.X) * 100., Top * 100., SurfaceCm);
			Vertices.Emplace(FMath::Max(East.Y, West.Y) * 100., Bottom * 100., SurfaceCm);
			Vertices.Emplace(West.Y * 100., Bottom * 100., SurfaceCm);
			if (East.X - West.X > 1.e-7) Indices.Append({N, N+2, N+1});
			if (East.Y - West.Y > 1.e-7) Indices.Append({N, N+3, N+2});
		};
		for (const FSpan& Span : Land)
		{
			Water(Span.Left);
			West = West.ComponentMax(Span.Right);
		}
		Water(FVector2D(Bounds.Max.X, Bounds.Max.X));
	}
}

UProceduralMeshComponent* DinkHorizon::AddSea(AActor& Owner, const TArray<FDinkScreenCorners>& Screens, UMaterialInterface* Water, double SurfaceCm)
{
	if (!Water || !Owner.GetRootComponent()) return nullptr;
	TArray<FVector> Vertices;
	TArray<int32> Indices;
	BuildSea(Screens, 300., Vertices, Indices, SurfaceCm);
	if (Indices.IsEmpty()) return nullptr;
	TArray<FVector> Normals;
	TArray<FVector2D> UV;
	Normals.Init(FVector::UpVector, Vertices.Num());
	// Open water and the ice sheet both have uniform masks and world-projected textures.
	UV.Init(FVector2D(.5, .5), Vertices.Num());
	auto* Mesh = NewObject<UProceduralMeshComponent>(&Owner);
	Mesh->SetupAttachment(Owner.GetRootComponent());
	DinkLandforms::ConfigureGround(*Mesh);
	Mesh->SetCanEverAffectNavigation(false);
	Mesh->SetCastShadow(false);
	Mesh->bAffectDistanceFieldLighting = false;
	Mesh->bAffectDynamicIndirectLighting = false;
	Mesh->bReceivesDecals = false;
	Mesh->CreateMeshSection_LinearColor(0, Vertices, Indices, Normals, UV, {}, {}, false);
	Mesh->SetMaterial(0, Water);
	Mesh->RegisterComponent();
	Owner.AddInstanceComponent(Mesh);
	return Mesh;
}
