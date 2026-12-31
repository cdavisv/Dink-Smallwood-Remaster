// 31 Dec 2026: "script_only" rows of families.json dress the sprites scripts create (arrow, axe, ice star, bomb, dropped food,
// scrolls, blood) that were still 1997 cards, and never a placed sprite.
#include "DinkTestHelpers.h"
#include "DinkArtFamilySubsystem.h"
#include "DinkScriptFlightComponent.h"
#include "Misc/FileHelper.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkScriptOnlyRowsTest, "Dink.Art.Family.ScriptOnlyRows", DINK_TEST_FLAGS)
bool FDinkScriptOnlyRowsTest::RunTest(const FString&)
{
	auto Parse = [](const TCHAR* Body, TArray<FDinkFamilyBinding>& Rows)
	{
		TArray<FString> Errors;
		DinkArtFamily::ParseFamilies(FString::Printf(TEXT("{\"schema\": \"dink-art-families/1\", \"families\": [%s]}"), Body), Rows, Errors);
		return Errors.Num();
	};
	TArray<FDinkFamilyBinding> Rows;
	TestEqual(TEXT("a picture may have a placed and a script row"), Parse(
		TEXT("{\"family\": \"420 items/bomb\", \"frame\": 1, \"mesh\": \"/Game/X/A.A\", \"placements_only\": true},")
		TEXT("{\"family\": \"420 items/bomb (script)\", \"script_only\": true, \"mesh\": \"/Game/X/B.B\", \"script_heat\": [0, 0.5, 1]},")
		TEXT("{\"family\": \"421 items/food\", \"frame\": 2, \"mesh\": \"/Game/X/C.C\"},")
		TEXT("{\"family\": \"94 spray (script)\", \"script_only\": true, \"script_draws_nothing\": true}"), Rows), 0);
	const FDinkFamilyBinding* Placed = DinkArtFamily::Resolve(Rows, 420, NAME_None, 1);
	TestTrue(TEXT("the placed bomb keeps the shelf row"), Placed && Placed->Mesh.EndsWith(TEXT("A.A")));
	TestNull(TEXT("a placed sprite never sees a script row"), DinkArtFamily::Resolve(Rows, 420, NAME_None, 3));
	TestNull(TEXT("the placed fountain keeps its spray"), DinkArtFamily::Resolve(Rows, 94, NAME_None, 1));
	const FDinkFamilyBinding* Dropped = DinkArtFamily::ResolveScriptSprite(Rows, 420, NAME_None, 3);
	TestTrue(TEXT("the dropped bomb takes the script row"), Dropped && Dropped->bScriptOnly && Dropped->ScriptHeat.Num() == 3);
	const FDinkFamilyBinding* Spray = DinkArtFamily::ResolveScriptSprite(Rows, 94, NAME_None, 0);
	TestTrue(TEXT("the burst star draws nothing itself"), Spray && Spray->bScriptDrawsNothing);
	TestTrue(TEXT("other pictures resolve as before"), DinkArtFamily::ResolveScriptSprite(Rows, 421, NAME_None, 2) != nullptr);
	Rows.Reset();
	TestTrue(TEXT("script fields without script_only are refused"), Parse(TEXT("{\"family\": \"25 a\", \"mesh\": \"/Game/X/A.A\", \"script_face_travel\": true}"), Rows) > 0);
	Rows.Reset();
	TestTrue(TEXT("a class cannot be script_only"), Parse(TEXT("{\"family\": \"bomb_item\", \"mesh\": \"/Game/X/A.A\", \"script_only\": true}"), Rows) > 0);

	// the flight: from the hand down to the mark, then level
	const FVector Lift(128, 88, 350);
	TestTrue(TEXT("leaves at the hand"), FMath::IsNearlyEqual(UDinkScriptFlightComponent::LiftAt(Lift, 0.0), 128.0));
	TestTrue(TEXT("sinks on the way"), UDinkScriptFlightComponent::LiftAt(Lift, 175.0) < 128.0 && UDinkScriptFlightComponent::LiftAt(Lift, 175.0) > 88.0);
	TestTrue(TEXT("levels out"), FMath::IsNearlyEqual(UDinkScriptFlightComponent::LiftAt(Lift, 900.0), 88.0));
	TestTrue(TEXT("no distance: one height"), FMath::IsNearlyEqual(UDinkScriptFlightComponent::LiftAt(FVector(60, 0, 0), 900.0), 60.0));
	const FBox Haft(FVector(-42, -15, 0), FVector(42, 15, 3));
	const FVector Centre(1000, 500, 130);
	for (const double Pitch : {0.0, 77.0, -160.0})
	{
		const FTransform At = UDinkScriptFlightComponent::Placed(Haft, Centre, FRotator(0, 0, 90), FRotator(Pitch, 0, 0), 45.0, 1.35);
		TestTrue(TEXT("a tumbling thing turns about its middle"), At.TransformPosition(Haft.GetCenter()).Equals(Centre, 0.01));
		// end over end: the haft stays in the upright plane of the flight
		const FVector Side = FRotator(0, 45, 0).Quaternion().GetRightVector();
		TestTrue(TEXT("and stays in the plane of its flight"), FMath::Abs(FVector::DotProduct(At.GetRotation().GetForwardVector(), Side)) < 0.001);
	}

	// the shipped rows
	FString Real;
	TArray<FDinkFamilyBinding> All;
	TArray<FString> Errors;
	if (!TestTrue(TEXT("families.json loads"), FFileHelper::LoadFileToString(Real, *DinkArtFamily::DefaultFamiliesPath()) && DinkArtFamily::ParseFamilies(Real, All, Errors))) return false;
	for (const int32 Frame : {1, 2, 3, 4, 5, 6, 7, 8})
	{
		const FDinkFamilyBinding* Arrow = DinkArtFamily::ResolveScriptSprite(All, 25, NAME_None, Frame);
		TestTrue(TEXT("every direction of the bow has its arrow"), Arrow && Arrow->bScriptFlies && Arrow->Mesh.Contains(TEXT("SM_Hero_Arrow_PR")));
	}
	struct FWant { int32 Seq, Frame; const TCHAR* Art; };
	for (const FWant& W : {FWant{85, 0, TEXT("SM_Axe_Throwing_PR")}, FWant{163, 0, TEXT("SM_Ice_Star_PR")}, FWant{420, 3, TEXT("SM_Bomb_PR")}, FWant{421, 1, TEXT("SM_Ham_Leg_PR")},
		FWant{421, 5, TEXT("SM_Duck_Roast_PR")}, FWant{421, 8, TEXT("SM_Bread_Braided_PR")}, FWant{422, 5, TEXT("SM_Scroll_Red_PR")}, FWant{422, 7, TEXT("SM_Scroll_Purple_PR")},
		FWant{169, 0, TEXT("MI_FX_Sparkle")}, FWant{188, 0, TEXT("MI_FX_Blood_Burst")}, FWant{189, 0, TEXT("MI_FX_Blood_Burst")}, FWant{168, 0, TEXT("MI_FX_Fire_Wall")}})
	{
		const FDinkFamilyBinding* B = DinkArtFamily::ResolveScriptSprite(All, W.Seq, NAME_None, W.Frame);
		TestTrue(FString::Printf(TEXT("%d/%d is %s"), W.Seq, W.Frame, W.Art), B && B->bScriptOnly && (B->Mesh.Contains(W.Art) || B->Effect.Contains(W.Art)));
	}
	return true;
}
