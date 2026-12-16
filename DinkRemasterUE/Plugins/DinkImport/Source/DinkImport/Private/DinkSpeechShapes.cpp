#include "DinkCharacterArtLibrary.h"
#include "Animation/MorphTarget.h"
#include "AssetCompilingManager.h"
#include "Engine/SkeletalMesh.h"
#include "MeshDescription.h"
#include "SkeletalMeshAttributes.h"

bool UDinkCharacterArtLibrary::BuildSpeechShapes(USkeletalMesh* Mesh)
{
	if (!Mesh || !Mesh->GetName().EndsWith(TEXT("_Photoreal"))) return false;
	FAssetCompilingManager::Get().FinishAllCompilation();
	const FString Name = Mesh->GetName();
	const FName Open(TEXT("Speech_Open")), Round(TEXT("Speech_Round")), Wide(TEXT("Speech_Wide"));
	const int32 Levels = Mesh->GetLODNum();
	if (!Levels) return false;
	// The assembled characters face +Y. Their noses and lip seams differ
	// even on the shared skeleton. Measure once on the most detailed head.
	const bool Seated = Name.Contains(TEXT("King"));
	FVector3f Nose(0.f, -100.f, 0.f);
	Mesh->Modify();
	for (int32 I = 0; I < Levels; ++I)
	{
		FMeshDescription* Desc = Mesh->GetMeshDescription(I);
		if (!Desc) return false;
		FSkeletalMeshAttributes Attr(*Desc);
		const auto Positions = Attr.GetVertexPositions();
		const auto Names = Attr.GetPolygonGroupMaterialSlotNames();
		TSet<FPolygonGroupID> SkinSlots;
		for (const FPolygonGroupID Group : Desc->PolygonGroups().GetElementIDs())
			if (Names[Group].ToString().Contains(TEXT("Skin"))) SkinSlots.Add(Group);
		TSet<FVertexID> Skin;
		for (const FTriangleID T : Desc->Triangles().GetElementIDs())
		{
			if (!SkinSlots.Contains(Desc->GetTrianglePolygonGroup(T))) continue;
			for (const FVertexID V : Desc->GetTriangleVertices(T)) Skin.Add(V);
		}
		if (I == 0)
		{
			for (const FVertexID V : Skin)
			{
				const FVector3f P = Positions[V];
				if (FMath::Abs(P.X) < .55f && P.Z > (Seated ? 116.f : 155.f) && P.Z < (Seated ? 132.f : 185.f) && P.Y > Nose.Y) Nose = P;
			}
			UE_LOG(LogTemp, Display, TEXT("Speech face %s nose %.2f %.2f %.2f skin %d"), *Name, Nose.X, Nose.Y, Nose.Z, Skin.Num());
			if (Nose.Y < (Seated ? -15.f : 8.f)) return false;
		}
		Mesh->ModifyMeshDescription(I);
		for (const FName Key : {Open, Round, Wide})
		{
			if (Attr.GetMorphTargetNames().Contains(Key)) Attr.UnregisterMorphTargetAttribute(Key);
			if (!Attr.RegisterMorphTargetAttribute(Key, false)) return false;
		}
		const auto Normals = Attr.GetVertexInstanceNormals();
		auto Jaw = Attr.GetVertexMorphPositionDelta(Open);
		auto Pucker = Attr.GetVertexMorphPositionDelta(Round);
		auto Spread = Attr.GetVertexMorphPositionDelta(Wide);
		const float Scale = Name.Contains(TEXT("Gnome")) ? 1.6f : Name.Contains(TEXT("Seth")) ? 1.9f :
			Name.Contains(TEXT("Girl")) ? 1.17f : 1.f;
		const float Gap = Seated ? 3.1f : Name.Contains(TEXT("Milder")) || Name.Contains(TEXT("Soldier")) ? 3.81f :
			Name.Contains(TEXT("Mother")) || Name.Contains(TEXT("Matron")) || Name.Contains(TEXT("Maiden")) ? 3.39f : 3.23f;
		int32 Count = 0;
		for (const FVertexID V : Skin)
		{
			const FVector3f P = Positions[V];
			const float X = P.X / Scale, Side = FMath::Abs(X), Depth = (Nose.Y - P.Y) / Scale;
			const float Z = (P.Z - Nose.Z) / Scale + Gap;
			if (Z > 1.65f || Z < -6.5f || Side > 5.9f || Depth > 9.f) continue;
			const float Front = 1.f - FMath::SmoothStep(2.6f, 8.8f, Depth);
			const float Chin = Front * (1.f - FMath::SmoothStep(2.5f, 5.9f, Side)) * FMath::SmoothStep(-6.5f, -3.4f, Z);
			const float Lip = (1.f - FMath::SmoothStep(.65f, 3.25f, Side)) * (1.f - FMath::SmoothStep(1.9f, 4.1f, Depth));
			const float Seam = Z - .11f * FMath::Square(Side / 2.6f);
			// The upper and lower lips overlap in height. At the fold, their
			// opposing normals identify which side moves with the jaw.
			float Up = 0.f;
			const auto Instances = Desc->GetVertexVertexInstanceIDs(V);
			for (const FVertexInstanceID CornerId : Instances) Up += Normals[CornerId].Z;
			Up /= FMath::Max(1, Instances.Num());
			const float Fold = (1.f - FMath::SmoothStep(1.35f, 2.5f, Side)) * (1.f - FMath::SmoothStep(.18f, .44f, FMath::Abs(Seam)));
			const float Lower = 1.f - FMath::SmoothStep(-.10f, .10f, Seam - .30f * Up * Fold);
			const float Rim = 1.f - FMath::SmoothStep(.15f, 1.5f, FMath::Abs(Seam));
			const float Corner = Lip * Rim;
			const float Hinge = 1.f - FMath::SmoothStep(1.1f, 3.35f, Side);
			const float Drop = Chin * Lower * (.60f + .62f * Lip) * FMath::Lerp(1.f, Hinge, Rim);
			Jaw[V] = FVector3f(-.055f * X * Corner, -.125f * Drop - .14f * Corner * (1.f - FMath::SmoothStep(.0f, .34f, FMath::Abs(Seam))),
				-Drop + .12f * (1.f - Lower) * Corner) * Scale;
			Pucker[V] = FVector3f(-.29f * X * Corner, .43f * Corner, -.11f * Seam * Corner) * Scale;
			Spread[V] = FVector3f(.18f * X * Corner, -.09f * Corner, .16f * Side * Corner) * Scale;
			if (Jaw[V].SizeSquared() > .001f) ++Count;
		}
		// Some distant LODs collapse the whole mouth to a single triangle.
		UE_LOG(LogTemp, Display, TEXT("Speech vertices %s LOD%d %d of %d"), *Name, I, Count, Skin.Num());
		if ((I < 2 && Count < 3) || !Mesh->CommitMeshDescription(I)) return false;
	}
	Mesh->PostEditChange();
	FAssetCompilingManager::Get().FinishAllCompilation();
	for (const FName Key : {Open, Round, Wide})
	{
		const UMorphTarget* Morph = Mesh->FindMorphTarget(Key);
		for (int32 I = 0; I < FMath::Min(Levels, 2); ++I)
			if (!Morph || !Morph->HasDataForLOD(I)) return false;
	}
	return true;
}
