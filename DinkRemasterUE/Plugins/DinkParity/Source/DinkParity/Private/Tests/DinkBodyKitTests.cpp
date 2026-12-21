#include "DinkTestHelpers.h"
#include "AssetCompilingManager.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "StaticMeshResources.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkBodyKitTest, "Dink.Art.Bodies.RenderedKit", DINK_TEST_FLAGS)
bool FDinkBodyKitTest::RunTest(const FString& Parameters)
{
	for (const TCHAR* Kind : {TEXT("Dink_Dead"), TEXT("Corpse_Soldier"), TEXT("Corpse_Maiden"),
		TEXT("Corpse_Girl"), TEXT("Corpse_Mother"), TEXT("Corpse_Mother_Joppa"), TEXT("Corpse_Peasant"),
		TEXT("Corpse_Merchant"), TEXT("Corpse_Merchant_Green")})
	{
		const FString Path = FString::Printf(TEXT("/Game/Dink/Photoreal/Corpses/SM_%s_PR.SM_%s_PR"), Kind, Kind);
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Path);
		if (!TestNotNull(Path, Mesh)) continue;
		FAssetCompilingManager::Get().FinishAllCompilation();
		const FStaticMeshRenderData* Data = Mesh->GetRenderData();
		if (!TestNotNull(Path + TEXT(" render data"), Data)) continue;
		TestEqual(Path + TEXT(" LOD count"), Data->LODResources.Num(), 3);
		int32 Previous = 20001;
		for (int32 Index = 0; Index < Data->LODResources.Num(); ++Index)
		{
			const FStaticMeshLODResources& LOD = Data->LODResources[Index];
			const FString Label = FString::Printf(TEXT("%s LOD%d "), Kind, Index);
			const int32 Count = LOD.GetNumTriangles();
			TestTrue(Label + TEXT("triangle budget"), Count > 100 && Count < Previous);
			Previous = Count;
			TestEqual(Label + TEXT("sections"), LOD.Sections.Num(), 2);
			const FStaticMeshVertexBuffer& Vertices = LOD.VertexBuffers.StaticMeshVertexBuffer;
			int32 Invalid = 0;
			for (uint32 V = 0; V < Vertices.GetNumVertices(); ++V)
			{
				const FVector3f X = Vertices.VertexTangentX(V);
				const FVector3f Y = Vertices.VertexTangentY(V);
				const FVector3f Z = Vertices.VertexTangentZ(V);
				if (X.ContainsNaN() || Y.ContainsNaN() || Z.ContainsNaN() ||
					X.SizeSquared() < .8f || Y.SizeSquared() < .8f || Z.SizeSquared() < .8f)
				{
					if (Invalid++ < 4)
					{
						const FVector3f At = LOD.VertexBuffers.PositionVertexBuffer.VertexPosition(V);
						AddInfo(Label + At.ToString() + TEXT(" UV ") + Vertices.GetVertexUV(V, 0).ToString() +
							FString::Printf(TEXT(" basis lengths %.3f %.3f %.3f"), X.Size(), Y.Size(), Z.Size()));
					}
				}
			}
			TestEqual(Label + TEXT("invalid tangent bases"), Invalid, 0);
			// Slot ordering can change on import. Match each section to its actual material.
			bool bBody = false, bPool = false;
			for (const FStaticMeshSection& Section : LOD.Sections)
			{
				const UMaterialInterface* Material = Mesh->GetMaterial(Section.MaterialIndex);
				if (!TestNotNull(Label + TEXT("section material"), Material)) continue;
				bBody |= Material->GetName() == FString::Printf(TEXT("MI_%s_PR"), Kind) && Section.NumTriangles > 100;
				bPool |= Material->GetName() == FString::Printf(TEXT("MI_%s_Pool"), Kind) && Section.NumTriangles == 2;
			}
			TestTrue(Label + TEXT("posed body"), bBody);
			TestTrue(Label + TEXT("intact ground quad"), bPool);
		}
	}
	return true;
}
