// A209 (30 Nov 2026): the props of 1997 table tops, a shop shelf and walls stand where the picture shows them: families.json rows
// with offset_cm per placement (z = the top of the drawn table or shelf, y onto the drawn wall face), and "placements_only" so a
// sprite a script makes with the same picture (the bomb Dink drops, dam-bom.c 420/1; food a script spawns) keeps its 1997 card.
#include "DinkTestHelpers.h"
#include "DinkArtFamilySubsystem.h"
#include "Misc/FileHelper.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkArtFamilyPlacementsOnlyTest, "Dink.Art.Family.RaisedPropsPlacementsOnly", DINK_TEST_FLAGS)
bool FDinkArtFamilyPlacementsOnlyTest::RunTest(const FString&)
{
	const FString Json = TEXT("{\"schema\": \"dink-art-families/1\", \"families\": ["
		"{\"family\": \"420 items/bomb\", \"frame\": 1, \"mesh\": \"/Game/X/SM_Bomb.SM_Bomb\", \"placements_only\": true, \"offset_cm\": {\"S228_P40\": [0, 0, 95]}},"
		"{\"family\": \"421 items/food\", \"frame\": 18, \"mesh\": \"/Game/X/SM_Pepper.SM_Pepper\"}]}");
	TArray<FDinkFamilyBinding> Rows;
	TArray<FString> Errors;
	TestTrue(TEXT("parses"), DinkArtFamily::ParseFamilies(Json, Rows, Errors));
	TestEqual(TEXT("no errors"), Errors.Num(), 0);
	const FDinkFamilyBinding* Placed = DinkArtFamily::Resolve(Rows, 420, NAME_None, 1);
	if (TestNotNull(TEXT("the placed bomb takes the row"), Placed))
	{
		TestTrue(TEXT("placements_only parsed"), Placed->bPlacementsOnly);
		const FVector* Lift = Placed->OffsetCm.Find(FName(TEXT("S228_P40")));
		TestTrue(TEXT("the shelf height is the placement's offset"), Lift && FMath::IsNearlyEqual(Lift->Z, 95.0));
	}
	TestNull(TEXT("a script's bomb keeps its card"), DinkArtFamily::ResolveScriptSprite(Rows, 420, NAME_None, 1));
	const FDinkFamilyBinding* Pepper = DinkArtFamily::ResolveScriptSprite(Rows, 421, NAME_None, 18);
	TestTrue(TEXT("an ordinary row still dresses script sprites"), Pepper && !Pepper->bPlacementsOnly);

	// the real rows: every placement the 1997 map shows on a table, the shelf or a wall is lifted or moved onto it
	FString Real;
	if (!TestTrue(TEXT("families.json loads"), FFileHelper::LoadFileToString(Real, *DinkArtFamily::DefaultFamiliesPath()))) return false;
	TArray<FDinkFamilyBinding> All;
	Errors.Reset();
	TestTrue(TEXT("families.json parses"), DinkArtFamily::ParseFamilies(Real, All, Errors));
	struct FWant { int32 Seq, Frame; const TCHAR* Mesh; const TCHAR* Origin; bool bWall; };
	const FWant Wants[] = {
		{421, 19, TEXT("SM_Pepper_Green_PR"), TEXT("S070_P35"), false}, {421, 21, TEXT("SM_Pumpkin_PR"), TEXT("S070_P36"), false},
		{421, 22, TEXT("SM_Tomato_PR"), TEXT("S070_P37"), false}, {421, 25, TEXT("SM_Aubergine_PR"), TEXT("S070_P31"), false},
		{421, 9, TEXT("SM_Cheese_Wheel_PR"), TEXT("S070_P26"), false}, {421, 14, TEXT("SM_Grapes_PR"), TEXT("S070_P30"), false},
		{421, 3, TEXT("SM_Steak_TBone_PR"), TEXT("S070_P32"), false}, {421, 7, TEXT("SM_Bread_Braided_PR"), TEXT("S070_P33"), false},
		{420, 1, TEXT("SM_Bomb_PR"), TEXT("S228_P42"), false}, {462, 3, TEXT("SM_Notice_Hark_PR"), TEXT("S226_P30"), true},
		{462, 2, TEXT("SM_Notice_Wanted_PR"), TEXT("S035_P27"), true}};
	for (const FWant& W : Wants)
	{
		const FDinkFamilyBinding* B = DinkArtFamily::Resolve(All, W.Seq, NAME_None, W.Frame);
		if (!TestNotNull(*FString::Printf(TEXT("%d/%d has a row"), W.Seq, W.Frame), B)) continue;
		TestTrue(*FString::Printf(TEXT("%d/%d shows %s"), W.Seq, W.Frame, W.Mesh), B->Mesh.Contains(W.Mesh));
		TestTrue(*FString::Printf(TEXT("%d/%d is placements only"), W.Seq, W.Frame), B->bPlacementsOnly);
		TestNull(*FString::Printf(TEXT("%d/%d: a script's sprite keeps its card"), W.Seq, W.Frame), DinkArtFamily::ResolveScriptSprite(All, W.Seq, NAME_None, W.Frame));
		const FVector* Off = B->OffsetCm.Find(FName(W.Origin));
		if (!TestNotNull(*FString::Printf(TEXT("%s has an offset"), W.Origin), Off)) continue;
		if (W.bWall) TestTrue(*FString::Printf(TEXT("%s hangs on the wall (south of the 1997 point, raised)"), W.Origin), Off->Y > 50.0 && Off->Z > 100.0);
		else TestTrue(*FString::Printf(TEXT("%s stands on the table or shelf top"), W.Origin), Off->Z > 95.0 && Off->Z < 110.0);
	}
	return true;
}
