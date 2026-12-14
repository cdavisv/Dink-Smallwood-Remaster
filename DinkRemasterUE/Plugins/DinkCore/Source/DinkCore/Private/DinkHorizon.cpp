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
