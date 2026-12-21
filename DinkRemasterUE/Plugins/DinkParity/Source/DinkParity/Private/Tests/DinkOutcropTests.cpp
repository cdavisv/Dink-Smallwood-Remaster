#include "DinkTestHelpers.h"
#include "DinkPlayerBlockers.h"
#include "Engine/StaticMesh.h"
#include "PhysicsEngine/BodySetup.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkOutcropHullTest, "Dink.Art.Outcrops.CameraHull", DINK_TEST_FLAGS)
bool FDinkOutcropHullTest::RunTest(const FString&)
{
	for (const TCHAR* Kind : {TEXT("Tor"), TEXT("Spur"), TEXT("Crown"), TEXT("Shelf"), TEXT("Heel"), TEXT("Rubble")})
	{
		const FString Name = FString::Printf(TEXT("SM_Outcrop_%s_PR"), Kind);
		const FString Path = TEXT("/Game/Dink/Photoreal/Structures/") + Name + TEXT(".") + Name;
		const UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Path);
		if (!TestNotNull(Name, Mesh)) continue;
		TestNull(Name + TEXT(" uses the existing hardness boundary"), DinkPlayerBlockers::Find(Mesh));
		const UBodySetup* Setup = Mesh->GetBodySetup();
		if (!TestNotNull(Name + TEXT(" camera geometry"), Setup)) continue;
		TestEqual(Name + TEXT(" has one simple hull"), Setup->AggGeom.ConvexElems.Num(), 1);
		TestTrue(Name + TEXT(" uses the simple hull for camera sweeps"),
			Setup->CollisionTraceFlag != CTF_UseComplexAsSimple);
	}
	return true;
}
