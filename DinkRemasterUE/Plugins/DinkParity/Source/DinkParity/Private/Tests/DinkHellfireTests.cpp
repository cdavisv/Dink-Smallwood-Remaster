#include "DinkTestHelpers.h"
#include "AssetCompilingManager.h"
#include "DinkPlayerBlockers.h"
#include "Engine/StaticMesh.h"
#include "PhysicsEngine/BodySetup.h"
#include "Materials/MaterialInterface.h"
#include "StaticMeshResources.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkHellfireTest, "Dink.Art.Hellfire.RenderedKitAndCrossing", DINK_TEST_FLAGS)
bool FDinkHellfireTest::RunTest(const FString& Parameters)
{
	// The two flows can use different detail levels. Check their actual rendered
	// edge samples, in centimetres, after FBX import and mesh compilation.
	TMap<int32, float> Reference;
	for (const TCHAR* Name : {TEXT("SM_Lava_Flow_85"), TEXT("SM_Lava_Flow_86"), TEXT("SM_Basalt_Wall_A"),
		TEXT("SM_Basalt_Wall_B"), TEXT("SM_Basalt_Wall_C"), TEXT("SM_Basalt_Stack"), TEXT("SM_Basalt_Talus"), TEXT("SM_Basalt_Vault")})
	{
		const FString Path = FString::Printf(TEXT("/Game/Dink/Photoreal/Structures/%s.%s"), Name, Name);
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Path);
		if (!TestNotNull(Path, Mesh)) continue;
		FAssetCompilingManager::Get().FinishAllCompilation();
		const FStaticMeshRenderData* Data = Mesh->GetRenderData();
		if (!TestNotNull(Path + TEXT(" render data"), Data)) continue;
		const bool bFlow = FString(Name).StartsWith(TEXT("SM_Lava_"));
		TestNull(Path + TEXT(" no gameplay blocker"), DinkPlayerBlockers::Find(Mesh));
		if (FString(Name).StartsWith(TEXT("SM_Basalt_Wall_")) || FString(Name) == TEXT("SM_Basalt_Stack"))
		{
			const UBodySetup* Setup = Mesh->GetBodySetup();
			if (!TestNotNull(Path + TEXT(" camera geometry"), Setup)) continue;
			TestEqual(Path + TEXT(" camera hull"), Setup->AggGeom.ConvexElems.Num(), 1);
			TestTrue(Path + TEXT(" simple camera sweep"), Setup->CollisionTraceFlag != CTF_UseComplexAsSimple);
		}
		TestEqual(Path + TEXT(" detail levels"), Data->LODResources.Num(), 3);
		int32 Previous = bFlow ? 20001 : 8001;
		for (int32 Level = 0; Level < Data->LODResources.Num(); ++Level)
		{
			const FStaticMeshLODResources& LOD = Data->LODResources[Level];
			const FString Label = FString::Printf(TEXT("%s LOD%d "), Name, Level);
			const int32 Count = LOD.GetNumTriangles();
			TestTrue(Label + TEXT("triangle budget"), Count > 100 && Count < Previous);
			Previous = Count;
			if (!TestEqual(Label + TEXT("sections"), LOD.Sections.Num(), 1)) continue;
			const UMaterialInterface* Mat = Mesh->GetMaterial(LOD.Sections[0].MaterialIndex);
			if (!TestNotNull(Label + TEXT("material"), Mat)) continue;
			TestEqual(Label + TEXT("surface"), Mat->GetName(), FString(bFlow ? TEXT("M_Hellfire_Flow") : TEXT("MI_Hellfire_Basalt")));
			const FStaticMeshVertexBuffers& Buffers = LOD.VertexBuffers;
			const uint32 N = Buffers.PositionVertexBuffer.GetNumVertices();
			TestEqual(Label + TEXT("colour count"), Buffers.ColorVertexBuffer.GetNumVertices(), N);
			if (!bFlow) continue;
			const float X = FString(Name).EndsWith(TEXT("85")) ? 2025.f : -2025.f;
			TMap<int32, float> Edge;
			for (uint32 V = 0; V < N; ++V)
			{
				const FVector3f P = Buffers.PositionVertexBuffer.VertexPosition(V);
				if (FMath::Abs(P.X-X) > .02f || P.Z < -10.f) continue; // exclude the closed underside
				const int32 Row = FMath::RoundToInt((P.Y+1350.f)*64.f/2700.f);
				TestTrue(Label + TEXT("sample row"), FMath::Abs(P.Y+1350.f-Row*2700.f/64.f)<.02f);
				Edge.Add(Row, P.Z);
			}
			TestEqual(Label + TEXT("edge samples"), Edge.Num(), 65);
			if (Reference.IsEmpty()) Reference = Edge;
			for (const auto& Pair : Reference)
			{
				const float* Height = Edge.Find(Pair.Key);
				TestTrue(Label + TEXT("joint height"), Height && FMath::Abs(*Height-Pair.Value) < .02f);
			}
			// The centre of the original corridor is at map y=334.
			TestTrue(Label + TEXT("buried under turf"), Edge.Contains(53) && Edge[53] < 0.f);
		}
	}
	return true;
}
