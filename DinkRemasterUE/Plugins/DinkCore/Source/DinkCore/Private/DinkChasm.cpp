#include "DinkChasm.h"
#include "DinkLandforms.h"
#include "GameFramework/Actor.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "ProceduralMeshComponent.h"

bool DinkChasm::Load(FDinkLandformsData& Data)
{
	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/chasm.png")))) return false;
	const auto Image = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper")).CreateImageWrapper(EImageFormat::PNG);
	constexpr int32 Stride = 8 * (Width - 1) + 1, Rows = 8 * (Height - 1) + 1;
	TArray64<uint8> Raw;
	if (!Image || !Image->SetCompressed(Bytes.GetData(), Bytes.Num()) || Image->GetWidth() != Stride || Image->GetHeight() != Rows ||
		!Image->GetRaw(ERGBFormat::Gray, 8, Raw) || Raw.Num() != Stride * Rows) return false;
	const auto* Origin = Data.Screens.Find(25);
	if (!Origin) return false;
	// Rows 0..7, columns 24..31. Some south-west cells on the original sheet are absent.
	for (int32 J = 0; J < 8; ++J)
		for (int32 I = 0; I < 8; ++I)
		{
			FDinkLandformsScreen* S = Data.Screens.Find(25 + I + 32 * J);
			if (!S || !S->Corners.NW.Equals(Origin->Corners.NW + FVector2D(I * 54., J * 36.), .001)) continue;
			S->Chasm.Reset();
			for (int32 Y = 0; Y < Height; ++Y)
				S->Chasm.Append(Raw.GetData() + (J * (Height - 1) + Y) * Stride + I * (Width - 1), Width);
			if (!S->Chasm.ContainsByPredicate([](uint8 D) { return D != 0; })) S->Chasm.Reset();
		}
	return true;
}

bool DinkChasm::Touches(TConstArrayView<uint8> Profile, FVector2D Pixel, double RadiusPx)
{
	if (Profile.IsEmpty()) return false;
	const int32 X0 = FMath::Max(0, FMath::FloorToInt((Pixel.X - RadiusPx) / 5.));
	const int32 Y0 = FMath::Max(0, FMath::FloorToInt((Pixel.Y - RadiusPx) / 5.));
	const int32 X1 = FMath::Min(Width - 1, FMath::CeilToInt((Pixel.X + RadiusPx) / 5.));
	const int32 Y1 = FMath::Min(Height - 1, FMath::CeilToInt((Pixel.Y + RadiusPx) / 5.));
	for (int32 Y = Y0; Y <= Y1; ++Y)
		for (int32 X = X0; X <= X1; ++X)
			if (Profile[Y * Width + X]) return true;
	return false;
}

void DinkChasm::Split(const FVector& Pivot, TConstArrayView<uint8> Profile, TArray<FVector>& Vertices, TArray<int32>& Ground,
	TArray<int32>& Rock, TArray<FLinearColor>& Colours)
{
	check(Profile.Num() == Width * Height && Vertices.Num() == Profile.Num());
	Colours.Reset(Vertices.Num());
	// The broken top bed rolls into a steep face. Keep the last shelf in
	// shadow so the enclosing floor is invisible even from a high camera.
	for (int32 I = 0; I < Profile.Num(); ++I)
	{
		const double T = Profile[I] / 255.;
		FVector& V = Vertices[I];
		const double Chip = FMath::PerlinNoise2D(FVector2D(V + Pivot) * .013 + FVector2D(1.7, 9.4));
		const double Spur = FMath::PerlinNoise2D(FVector2D(V + Pivot) * .0027);
		const double Shelf = FMath::SmoothStep(0., .10, T) * (1. - FMath::SmoothStep(.12, .34, T));
		const double Drop = 23. * T + 261. * T * T + 3020. * T * T * T - Shelf * (22. + 49. * Spur);
		if (T > 0.) V.Z = FMath::Lerp(V.Z - Drop + 34. * Chip, FloorCm, FMath::SmoothStep(.79, 1., T));
		Colours.Emplace(1. - FMath::SmoothStep(.09, .71, T), .47 + .48 * Chip, .62 + .36 * Chip);
	}
	Rock.Reset();
	int32 Count = 0;
	for (int32 I = 0; I < Ground.Num(); I += 3)
	{
		const int32 A = Ground[I], B = Ground[I + 1], C = Ground[I + 2];
		if (Profile[A] || Profile[B] || Profile[C]) Rock.Append({A, B, C});
		else { Ground[Count++] = A; Ground[Count++] = B; Ground[Count++] = C; }
	}
	Ground.SetNum(Count, EAllowShrinking::No);
}

namespace
{
	struct FCliff
	{
		TArray<FVector> Points, Normals;
		TArray<int32> Faces;
		TArray<FProcMeshTangent> Tangents;
		TArray<FLinearColor> Colours;

		void Triangle(const FVector& A, const FVector& B, const FVector& C,
			FLinearColor CA, FLinearColor CB, FLinearColor CC)
		{
			const int32 K = Points.Num();
			const FVector Tangent = (B - A).GetSafeNormal();
			const FVector Normal = FVector::CrossProduct(C - A, Tangent).GetSafeNormal();
			Points.Append({A, B, C});
			Faces.Append({K, K + 1, K + 2});
			Colours.Append({CA, CB, CC});
			for (int32 I = 0; I < 3; ++I)
			{
				Normals.Add(Normal);
				Tangents.Emplace(Tangent, false);
			}
		}

		// A split block projecting through the cliff skin. All exposed crests
		// fit inside the 45 cm solid neighbourhood of their supporting vertex.
		void Block(const FVector& At, FRandomStream& Stream, bool bBrow)
		{
			const double Radius = bBrow ? Stream.FRandRange(10, 37) : Stream.FRandRange(43, 98);
			const double Relief = bBrow ? Stream.FRandRange(5, 28) : Stream.FRandRange(5, 30);
			const double Length = Radius * Stream.FRandRange(1.5, 4.8);
			const double Bearing = Stream.FRand() * UE_DOUBLE_TWO_PI;
			const FLinearColor Tint(1., Stream.FRandRange(.1f,.9f), Stream.FRandRange(.18f,.79f));
			constexpr int32 Sides = 6;
			FVector Ring[3][Sides];
			const double Tilt = Stream.FRandRange(-.22f,.22f);
			for (int32 J = 0; J < Sides; ++J)
			{
				const double Angle = Bearing + (J + .39 * Stream.FRand()) * UE_DOUBLE_TWO_PI / Sides;
				const FVector Offset = FVector(FMath::Cos(Angle), FMath::Sin(Angle), 0.) * (Radius * Stream.FRandRange(.72f,1.19f));
				Ring[0][J] = At + Offset * Stream.FRandRange(.54f,.87f) + FVector(0.,0.,Relief + Offset.X * Tilt);
				Ring[1][J] = At + Offset + FVector(0.,0.,Relief * .45 - Radius * Stream.FRandRange(.07f,.46f));
				Ring[2][J] = At + Offset * .69 + FVector(.23 * Radius, -.18 * Radius, -Length);
			}
			const FVector Top = At + FVector(0.,0.,Relief + Radius * .078);
			auto Shade = [&](const FVector& P)
			{
				FLinearColor C = Tint;
				C.R = .94 * FMath::SmoothStep(-930., 20., P.Z);
				return C;
			};
			auto Face = [&](const FVector& A, const FVector& B, const FVector& C)
			{
				Triangle(A, B, C, Shade(A), Shade(B), Shade(C));
			};
			for (int32 I = 0; I < Sides; ++I)
			{
				const int32 J = (I + 1) % Sides;
				Face(Top, Ring[0][J], Ring[0][I]);
				for (int32 R = 0; R < 2; ++R)
				{
					Face(Ring[R][I], Ring[R][J], Ring[R+1][J]);
					Face(Ring[R][I], Ring[R+1][J], Ring[R+1][I]);
				}
			}
		}

		void Draw(UProceduralMeshComponent& Mesh, int32 Slot, UMaterialInterface* Material)
		{
			Mesh.CreateMeshSection_LinearColor(Slot, Points, Faces, Normals, {}, Colours, Tangents, false, false);
			Mesh.SetMaterial(Slot, Material);
		}
	};
}

void DinkChasm::AddFaces(UProceduralMeshComponent& Mesh, TConstArrayView<uint8> Profile, const TArray<FVector>& Vertices, TConstArrayView<int32> Rock,
	TConstArrayView<FLinearColor> Colours, UMaterialInterface* Material)
{
	FCliff Wall;
	// Share vertices on the dark cap, split normals at the broken faces.
	TArray<int32> Cap;
	Cap.Init(INDEX_NONE, Vertices.Num());
	auto Bottom = [&](int32 K)
	{
		if (Cap[K] == INDEX_NONE)
		{
			Cap[K] = Wall.Points.Add(Vertices[K]);
			Wall.Colours.Add(FLinearColor::Black);
			Wall.Normals.Add(FVector::UpVector);
			Wall.Tangents.Emplace(FVector::ForwardVector, false);
		}
		return Cap[K];
	};
	for (int32 I = 0; I < Rock.Num(); I += 3)
	{
		const int32 A = Rock[I], B = Rock[I + 1], C = Rock[I + 2];
		if (Profile[A] == 255 && Profile[B] == 255 && Profile[C] == 255)
			Wall.Faces.Append({Bottom(A), Bottom(B), Bottom(C)});
		else Wall.Triangle(Vertices[A], Vertices[B], Vertices[C], Colours[A], Colours[B], Colours[C]);
	}
	for (int32 I = 0; I < Vertices.Num(); ++I)
	{
		const int32 D = Profile[I];
		if (!D || D > 159 || (D > 46 && D < 87)) continue;
		// On a shared rim only the west/north patch owns the block.
		if (I % Width == 0 || I < Width) continue;
		const FVector P = Mesh.GetComponentLocation() + Vertices[I];
		FRandomStream Stream(HashCombineFast(GetTypeHash(FMath::RoundToInt(P.X)), GetTypeHash(FMath::RoundToInt(P.Y))));
		const double Cluster = FMath::PerlinNoise2D(FVector2D(P) * .0024);
		if (Stream.FRand() < .28 + .87 * Cluster) Wall.Block(Vertices[I], Stream, D <= 46);
	}
	Wall.Draw(Mesh, 1, Material);
}

UProceduralMeshComponent* DinkChasm::AddRanges(AActor& Holder, const FVector2D& Centre, UMaterialInterface* Material)
{
	// Fixed to the island. The torn edge of the outer plateau must have parallax
	// as Dink follows the rim. Keep the floor below the ends of the cliff meshes.
	auto* Mesh = NewObject<UProceduralMeshComponent>(&Holder, TEXT("DarklandsRange"));
	Mesh->SetupAttachment(Holder.GetRootComponent());
	Mesh->SetRelativeLocation(FVector(Centre, 0.));
	DinkLandforms::ConfigureGround(*Mesh);
	Mesh->SetCanEverAffectNavigation(false);
	Mesh->SetCastShadow(false);
	Mesh->bAffectDistanceFieldLighting = false;
	Mesh->bAffectDynamicIndirectLighting = false;
	Mesh->bReceivesDecals = false;
	Mesh->SetVisibility(false);
	FCliff Range;
	constexpr double Bottom = FloorCm - 100.;
	const FVector A(-180000., -180000., Bottom), B(180000., -180000., Bottom);
	const FVector C(180000., 180000., Bottom), D(-180000., 180000., Bottom);
	const FLinearColor Black = FLinearColor::Black;
	Range.Triangle(A, C, B, Black, Black, Black);
	Range.Triangle(A, D, C, Black, Black, Black);
	for (int32 K = 0; K < 3; ++K)
	{
		constexpr int32 Rows = 22;
		const int32 Columns = K == 0 ? 1408 : 896;
		TArray<FVector> V;
		TArray<FLinearColor> Tints;
		for (int32 I = 0; I < Columns; ++I)
		{
			const double Angle = UE_DOUBLE_TWO_PI * I / Columns;
			const FVector2D Dir(FMath::Cos(Angle), FMath::Sin(Angle));
			auto Fold = [&](double Frequency, double Drift = 0.)
			{
				return double(FMath::PerlinNoise2D(Dir * Frequency + FVector2D(6.2 + K * 8.7 + Drift, 27.3 - .45 * Drift)));
			};
			// Superellipse around the rectangular 432 x 288 m island. Cut passes
			// all the way down to the dark between separate volcanic spurs.
			const double Outer = 1. / FMath::Pow(FMath::Pow(Dir.X / 226., 8.) + FMath::Pow(Dir.Y / 152., 8.), .125);
			const double Start = Outer + (K == 0 ? 78. : K == 1 ? 264. : 628.) + (K + 1) * (38. * Fold(3.) + 18. * Fold(8.));
			const double Mass = .48 + .62 * Fold(1.7) + .33 * Fold(4.) + .22 * Fold(8.) + .083 * Fold(16.);
			const double Scale = K == 0 ? 82. : K == 1 ? 151. : 321.;
			const double Span = Scale * (1.75 + .48 * Fold(6.));
			const double Crest = .48 + .17 * Fold(4.);
			for (int32 J = 0; J < Rows; ++J)
			{
				const double T = double(J) / (Rows - 1);
				const double Flute = .126 * Fold(16., 4. * T) + .073 * Fold(34., T * 2.) + .032 * Fold(75., T * 4.)
					+ .026 * Fold(171., 7. * T) + .014 * Fold(337., 13. * T);
				const double R = Start + Span * T;
				const double Slope = T <= Crest ? T / Crest : (1. - T) / (1. - Crest);
				const double Hill = FMath::SmoothStep(.01, .99, Slope);
				double H = Scale * FMath::Max(.02, Mass + Flute) * FMath::Lerp(Hill, Slope, .43);
				// Beds of softer shale erode to ledges below a resistant cap.
				const double Bed = H / (K == 0 ? 8. : 23.);
				H += (K == 0 ? 1.28 : 1.95) * FMath::Sin(UE_DOUBLE_TWO_PI * (Bed + .25 * Fold(9.)));
				const double Z = -36. + H;
				V.Emplace(Dir * R * 100., Z * 100.);
				Tints.Emplace(.85 * FMath::SmoothStep(-31., 6., Z), .38 + .32 * Fold(12., .73 * T), .51 + .33 * Fold(37., .6*T), 0.);
			}
		}
		const int32 Base = Range.Points.Num();
		Range.Points.Append(V);
		Range.Colours.Append(Tints);
		for (int32 I = 0; I < Columns; ++I)
			for (int32 J = 0; J < Rows; ++J)
			{
				const int32 L = I * Rows + J;
				const FVector U = V[L + int32(J < Rows - 1)] - V[L - int32(J > 0)];
				const FVector Y = V[((I + 1) % Columns) * Rows + J] - V[((I + Columns - 1) % Columns) * Rows + J];
				Range.Normals.Add(FVector::CrossProduct(U, Y).GetSafeNormal());
				Range.Tangents.Emplace(U.GetSafeNormal(), false);
			}
		auto Face = [&](int32 P, int32 Q, int32 R)
		{
			Range.Faces.Append({Base + P, Base + Q, Base + R});
		};
		for (int32 I = 0; I < Columns; ++I)
			for (int32 J = 0; J + 1 < Rows; ++J)
			{
				const int32 L = I * Rows + J, R = ((I + 1) % Columns) * Rows + J;
				Face(L, R, R + 1);
				Face(L, R + 1, L + 1);
			}
	}
	Range.Draw(*Mesh, 0, Material);
	Mesh->RegisterComponent();
	Holder.AddInstanceComponent(Mesh);
	return Mesh;
}
