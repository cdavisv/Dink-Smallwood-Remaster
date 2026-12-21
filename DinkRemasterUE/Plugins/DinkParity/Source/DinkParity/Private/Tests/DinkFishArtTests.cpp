// The original fish is an immobile script actor. It has one visible sequence and no gait.
#include "DinkTestHelpers.h"
#include "DinkCreatureClass.h"
#include "Animation/AnimSequence.h"
#include "AssetCompilingManager.h"
#include "Dom/JsonObject.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "StaticMeshResources.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkFishArtTest, "Dink.Art.CreatureClass.TroutBreachAndBeach", DINK_TEST_FLAGS)
bool FDinkFishArtTest::RunTest(const FString&)
{
	FString Text;
	TSharedPtr<FJsonObject> Manifest;
	if (!TestTrue(TEXT("creature manifest"), FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("Dink/Data/Art/creatures.json"))) &&
		FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Manifest) && Manifest.IsValid())) return false;
	TArray<FDinkCreatureClassBinding> Classes;
	DinkCreatureClass::ParseBindings(*Manifest, Classes);
	const auto* Fish = Classes.FindByPredicate([](const auto& C){ return C.ClassId == TEXT("fish"); });
	if (!TestNotNull(TEXT("fish class"), Fish) || !TestNotNull(TEXT("sequence 434"), Fish->RoleFor(434))) return false;
	TestNull(TEXT("433 belongs to the splash"), Fish->RoleFor(433));
	TestEqual(TEXT("fish1 wait"), Fish->BreachDurationS, .7);
	TestEqual(TEXT("splash moves west and south"), Fish->LandingOffsetPx, FVector2D(-30., 1.));
	const auto* Role = Fish->RoleFor(434);
	TestFalse(TEXT("one-shot"), Role->bLoop || Role->bLocomotion);
	auto* Mesh = LoadObject<USkeletalMesh>(nullptr, *Fish->Mesh);
	auto* Clip = LoadObject<UAnimSequence>(nullptr, *Role->Clip);
	if (!TestNotNull(TEXT("trout rig"), Mesh) || !TestNotNull(TEXT("breach"), Clip)) return false;
	FAssetCompilingManager::Get().FinishAllCompilation();
	TestTrue(TEXT("clip uses the fish skeleton"), Clip->GetSkeleton() == Mesh->GetSkeleton());
	TestTrue(TEXT("clip matches the visible interval"), FMath::IsNearlyEqual(double(Clip->GetPlayLength()), Fish->BreachDurationS, .002));
	TestEqual(TEXT("seven bones"), Mesh->GetRefSkeleton().GetNum(), 7);
	const auto* Data = Mesh->GetResourceForRendering();
	if (!TestNotNull(TEXT("fish render geometry"), Data) || !TestEqual(TEXT("three rigged LODs"), Data->LODRenderData.Num(), 3)) return false;
	const int32 Triangles[] = {1800, 900, 450};
	for (int32 I = 0; I < 3; ++I)
	{
		int32 Count = 0;
		for (const auto& Section : Data->LODRenderData[I].RenderSections) Count += Section.NumTriangles;
		TestEqual(FString::Printf(TEXT("rigged trout LOD%d"), I), Count, Triangles[I]);
	}
	for (const TCHAR* Colour : {TEXT("Silver"), TEXT("Gold")})
	{
		const FString Path = FString::Printf(TEXT("/Game/Dink/Photoreal/Creatures/Fish/SM_Trout_%s_PR.SM_Trout_%s_PR"), Colour, Colour);
		auto* Body = LoadObject<UStaticMesh>(nullptr, *Path);
		if (!TestNotNull(TEXT("beach trout"), Body)) return false;
		FAssetCompilingManager::Get().FinishAllCompilation();
		const auto* Static = Body->GetRenderData();
		if (!TestNotNull(TEXT("beach geometry"), Static) || !TestEqual(TEXT("three static LODs"), Static->LODResources.Num(), 3)) return false;
		for (int32 I = 0; I < 3; ++I)
			TestEqual(FString::Printf(TEXT("%s LOD%d"), Colour, I), int32(Static->LODResources[I].GetNumTriangles()), Triangles[I]);
	}
	return true;
}
