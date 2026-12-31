// Landforms (15-16 Nov 2026): the world heightfield's data, and that it is a VISUAL layer: the simulation (Dink's 2D
// position, scripted moves, timing, collision) is the same with it on and off (DinkLandforms.h).
#include "DinkTestHelpers.h"
#include "DinkCollision.h"
#include "DinkChasm.h"
#include "DinkLandforms.h"
#include "Greybox/DinkGreyboxCharacter.h"
#include "Components/CapsuleComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Misc/App.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ProceduralMeshComponent.h"
#include "Components/BoxComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DinkPlayerBlockers.h"
#include "DinkStorySubsystem.h"
#include "DinkDirector.h"
#include "DinkGameplay.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "Editor.h"
#include "FileHelpers.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "Misc/PackageName.h"
#include "Tests/AutomationEditorCommon.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkLandformsSplitBankTest, "Dink.Art.Landscape.SplitBank", DINK_TEST_FLAGS)
bool FDinkLandformsSplitBankTest::RunTest(const FString&)
{
	const TArray<FVector2D> UVs = {{.01,.01},{.02,.01},{.01,.02},
		{.7,.3},{.71,.3},{.7,.31},{.9,.8},{.91,.8},{.9,.81}};
	const TArray<int32> All = {0,2,1,3,5,4,6,8,7};
	for (int32 Screen : {184,252,275,276,277,278})
	{
		TArray<int32> Ground = All, Bank;
		DinkLandforms::SplitBank(Screen, UVs, Ground, Bank);
		const int32 Size = Screen == 278 ? 0 : (Screen == 184 || Screen >= 276) ? 6 : 3;
		TestEqual(TEXT("The secondary material draws only its own side of the channel"), Bank.Num(), Size);
		TestEqual(TEXT("The second draw retains the whole surface"), Ground.Num() + Bank.Num(), All.Num());
		Bank.Append(Ground);
		TestTrue(TEXT("Triangle winding survives the split"), Bank == All);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkLandformsDataTest, "Dink.Movement.Landforms.Data", DINK_TEST_FLAGS)
bool FDinkLandformsDataTest::RunTest(const FString&)
{
	// sampling is exact at the vertices and smooth between them
	const TArray<float> G = {0.f, 1.f, 2.f, 3.f, 0.f, 1.f, 2.f, 3.f, 0.f, 1.f, 2.f, 3.f};
	TestEqual(TEXT("vertex value"), DinkLandforms::SampleGrid(G, 4, 3, 2.0, 1.0), 2.f, 1e-5f);
	TestEqual(TEXT("linear ramp between vertices"), DinkLandforms::SampleGrid(G, 4, 3, 1.5, 0.5), 1.5f, 1e-4f);

	const FString Path = DinkLandforms::DefaultPath();
	FString Json; TArray<uint8> Png;
	if (!FFileHelper::LoadFileToString(Json, *Path) || !FFileHelper::LoadFileToArray(Png, *(FPaths::GetPath(Path) / TEXT("landforms.png"))))
	{
		AddError(TEXT("no landforms data at ") + Path);
		return false;
	}
	FDinkLandformsData Data;
	FString Error;
	if (!TestTrue(TEXT("landforms data loads: ") + Error, Data.Load(Json, Png, Error))) return false;
	TestTrue(TEXT("some screens have height"), Data.Screens.Num() > 0);
	// neighbours that share an edge in the world share its heights (one raster of the whole map)
	int32 Edges = 0;
	float Worst = 0.f;
	for (const TPair<int32, FDinkLandformsScreen>& Pair : Data.Screens)
	{
		const FDinkLandformsScreen& A = Pair.Value;
		TestTrue(FString::Printf(TEXT("SCR_%03d heights in range"), A.Screen), A.HeightsM.Num() == Data.GridW * Data.GridH);
		for (const float H : A.HeightsM)
		{
			if (H < -3.f || H > 9.f) { AddError(FString::Printf(TEXT("SCR_%03d height %.2f m out of range"), A.Screen, H)); break; }
		}
		const bool bLastColumn = (A.Screen - 1) % 32 == 31;
		const FDinkLandformsScreen* E = bLastColumn ? nullptr : Data.Screens.Find(A.Screen + 1);
		if (E && E->Corners.NW.Equals(A.Corners.NE, 1e-3) && E->Corners.SW.Equals(A.Corners.SE, 1e-3))
		{
			++Edges;
			for (int32 J = 0; J < Data.GridH; ++J)
				Worst = FMath::Max(Worst, FMath::Abs(A.HeightsM[J * Data.GridW + Data.GridW - 1] - E->HeightsM[J * Data.GridW]));
		}
		const FDinkLandformsScreen* S = Data.Screens.Find(A.Screen + 32);
		if (S && S->Corners.NW.Equals(A.Corners.SW, 1e-3) && S->Corners.NE.Equals(A.Corners.SE, 1e-3))
		{
			++Edges;
			for (int32 I = 0; I < Data.GridW; ++I)
				Worst = FMath::Max(Worst, FMath::Abs(A.HeightsM[(Data.GridH - 1) * Data.GridW + I] - S->HeightsM[I]));
		}
	}
	AddInfo(FString::Printf(TEXT("%d screens, %d shared edges, worst edge step %.4f m"), Data.Screens.Num(), Edges, Worst));
	TestTrue(TEXT("shared edges have the same heights"), Worst < 0.0015f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkChasmTest, "Dink.Art.Landscape.Chasms", DINK_TEST_FLAGS)
bool FDinkChasmTest::RunTest(const FString&)
{
	FDinkLandformsData Data;
	FString Json, Error;
	TArray<uint8> Png;
	const FString Path = DinkLandforms::DefaultPath();
	if (!FFileHelper::LoadFileToString(Json, *Path) || !FFileHelper::LoadFileToArray(Png, *(FPaths::GetPath(Path) / TEXT("landforms.png"))) ||
		!Data.Load(Json, Png, Error) || !DinkChasm::Load(Data))
	{
		AddError(TEXT("Cannot load installed Darklands relief: ") + Error);
		return false;
	}
	int32 Skipped;
	if (!FFileHelper::LoadFileToString(Json, *DinkLandforms::HolesPath()) || !Data.LoadHoles(Json, Error, Skipped))
	{
		AddError(TEXT("Cannot verify the exit shaft: ") + Error);
		return false;
	}
	TMap<FIntPoint, FVector> Rim;
	int32 Patches = 0, Shared = 0;
	double Gap = 0.;
	for (const auto& Pair : Data.Screens)
	{
		const FDinkLandformsScreen& S = Pair.Value;
		if (S.Chasm.IsEmpty()) continue;
		++Patches;
		if (!TestEqual(TEXT("complete fine lattice"), S.Chasm.Num(), 121 * 81)) return false;
		TArray<FVector> Vertices, Normals;
		TArray<FProcMeshTangent> Tangents;
		TArray<FVector2D> UVs;
		TArray<int32> Ground, Rock;
		TArray<FLinearColor> Colours;
		const FVector Pivot = DinkLayout::MapPixelToUnreal(S.Corners, 300, 200);
		DinkLandforms::BuildSurface(Data, S, true, Vertices, UVs, Normals, Tangents, Ground);
		const TArray<FVector> Original = Vertices;
		const int32 Before = Ground.Num();
		if (S.Screen == 254) TestTrue(TEXT("exit shaft remains cut"), Before < 19200 * 3);
		DinkChasm::Split(Pivot, S.Chasm, Vertices, Ground, Rock, Colours);
		TestEqual(TEXT("rock and ground retain the aperture"), Ground.Num() + Rock.Num(), Before);
		if (Ground.ContainsByPredicate([&](int32 K) { return S.Chasm[K] != 0; }))
		{
			AddError(TEXT("stretched terrain on cliff face"));
			return false;
		}
		bool bDeep = false;
		for (int32 I = 0; I < Vertices.Num(); ++I)
		{
			if (!S.Chasm[I] && !Vertices[I].Equals(Original[I], .001))
			{
				AddError(TEXT("cut extends beyond marked vertices"));
				return false;
			}
			if (S.Chasm[I] == 255 && Vertices[I].Z == DinkChasm::FloorCm && Colours[I].R == 0.f) bDeep = true;
			const int32 X = I % 121, Y = I / 121;
			if (X && Y && X != 120 && Y != 80) continue;
			const FIntPoint Key((S.Screen - 1) % 32 * 120 + X, (S.Screen - 1) / 32 * 80 + Y);
			const FVector World = Pivot + Vertices[I];
			if (const FVector* Other = Rim.Find(Key))
			{
				Gap = FMath::Max(Gap, FVector::Distance(*Other, World));
				++Shared;
			}
			else Rim.Add(Key, World);
		}
		TestTrue(TEXT("has full falloff to black"), bDeep);
	}
	AddInfo(FString::Printf(TEXT("Darklands: %d patches, %d shared rim vertices, largest gap %.6f cm"), Patches, Shared, Gap));
	TestEqual(TEXT("only Darklands chasm screens"), Patches, 34);
	TestTrue(TEXT("no splits along rim"), Shared > 2500 && Gap < .01);
	TestTrue(TEXT("no cuts on other sheets sharing the grid"), Data.Screens.FindChecked(188).Chasm.IsEmpty());
	const auto& Island = Data.Screens.FindChecked(93);
	TestFalse(TEXT("ground remains on the island"), DinkChasm::Touches(Island.Chasm, FVector2D(300, 290), 10.));
	TestTrue(TEXT("no relief rocks in the opening"), DinkChasm::Touches(Island.Chasm, FVector2D(295, 208), 10.));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkLandformsRimTest, "Dink.Movement.Landforms.SharedRims", DINK_TEST_FLAGS)
bool FDinkLandformsRimTest::RunTest(const FString&)
{
	const FString Path = DinkLandforms::DefaultPath();
	FString Json, Error;
	TArray<uint8> Png;
	FDinkLandformsData Data;
	if (!FFileHelper::LoadFileToString(Json, *Path) || !FFileHelper::LoadFileToArray(Png, *(FPaths::GetPath(Path) / TEXT("landforms.png"))) ||
		!Data.Load(Json, Png, Error)) { AddError(TEXT("Cannot read terrain: ") + Error); return false; }

	struct FSample { FVector At, Normal; };
	TMap<FIntPoint, FSample> Borders;
	TArray<FVector> Vertices, Normals;
	TArray<FVector2D> UVs;
	TArray<FProcMeshTangent> Tangents;
	TArray<int32> Indices;
	double Gap = 0, NormalError = 0, OldGap = 0;
	int32 Shared = 0;
	for (const auto& Pair : Data.Screens)
	{
		const FDinkLandformsScreen& S = Pair.Value;
		const FVector Origin = DinkLayout::MapPixelToUnreal(S.Corners, 300, 200);
		for (const bool bNear : {true, false})
		{
			DinkLandforms::BuildSurface(Data, S, bNear, Vertices, UVs, Normals, Tangents, Indices);
			if (!TestEqual(TEXT("only outer triangles subdivided"), Indices.Num(), 3 * (bNear ? 19200 : 5000))) return false;
			for (int32 K = 0; K < Indices.Num(); K += 3)
			{
				const FVector A = Vertices[Indices[K]], B = Vertices[Indices[K+1]], C = Vertices[Indices[K+2]];
				if (FVector::CrossProduct(B-A, C-A).Z >= 0) { AddError(TEXT("inverted or collapsed triangle")); return false; }
			}
			int32 RimCount = 0;
			for (int32 K = 0; K < Vertices.Num(); ++K)
			{
				const int32 X = FMath::RoundToInt(UVs[K].X * 600), Y = FMath::RoundToInt(UVs[K].Y * 400);
				if (X != 0 && X != 600 && Y != 0 && Y != 400) continue;
				++RimCount;
				const FIntPoint Key((Pair.Key - 1) % 32 * 600 + X, (Pair.Key - 1) / 32 * 400 + Y);
				const FVector At = Origin + Vertices[K];
				if (const FSample* Old = Borders.Find(Key); Old && Old->At.Equals(At, 1.))
				{
					Gap = FMath::Max(Gap, FVector::Dist(Old->At, At));
					NormalError = FMath::Max(NormalError, FVector::Dist(Old->Normal, Normals[K]));
					if (bNear) ++Shared;
					if (bNear && (X % 10 || Y % 10))
					{
						const int32 Span = X % 10 ? 1 : 121;
						OldGap = FMath::Max(OldGap, FMath::Abs(At.Z - (Vertices[K-Span].Z + Vertices[K+Span].Z + 2. * Origin.Z) * .5));
					}
				}
				else if (bNear) Borders.Add(Key, FSample{At, Normals[K]});
				else { AddError(TEXT("coarse rim not on fine rim")); return false; }
			}
			if (!TestEqual(TEXT("perimeter samples at both LODs"), RimCount, 400)) return false;
		}
	}
	AddInfo(FString::Printf(TEXT("Rims: %d screens, %d shared samples, old chord error %.3f cm, new gap %.5f cm, normal error %.6f"),
		Data.Screens.Num(), Shared, OldGap, Gap, NormalError));
	TestTrue(TEXT("a meaningful sweep of shared edges"), Shared > 1000 && OldGap > 1.);
	TestTrue(TEXT("matching positions and normals at both LODs"), Gap < .01 && NormalError < .0001);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkLandformsVisualOnlyTest, "Dink.Movement.Landforms.VisualOnly", DINK_TEST_FLAGS)
bool FDinkLandformsVisualOnlyTest::RunTest(const FString&)
{
	// the drawn ground collides with nothing (the player's capsule included); a lifted actor's invisible collision (warp box,
	// player-only blocker, body shape) stays on the flat floor while what is drawn rises
	UGameInstance* GI = NewObject<UGameInstance>(GEngine);
	GI->InitializeStandalone();
	UWorld* World = GI->GetWorld();
	if (!TestNotNull(TEXT("world"), World)) return false;
	AActor* Holder = World->SpawnActor<AActor>();
	UProceduralMeshComponent* Ground = NewObject<UProceduralMeshComponent>(Holder, TEXT("Ground"));
	Holder->SetRootComponent(Ground);
	Ground->bUseAsyncCooking = false;
	DinkLandforms::ConfigureGround(*Ground);
	Ground->RegisterComponent();
	const TArray<FVector> V = {FVector(-500, -500, 50), FVector(500, -500, 50), FVector(500, 500, 50), FVector(-500, 500, 50)};
	Ground->CreateMeshSection_LinearColor(0, V, {0, 2, 1, 0, 3, 2}, TArray<FVector>(), TArray<FVector2D>(), TArray<FLinearColor>(), TArray<FProcMeshTangent>(), false);
	const FCollisionShape Body = FCollisionShape::MakeCapsule(28.f, 96.f);
	FHitResult Hit;
	FCollisionQueryParams NpcParams(TEXT("LandformsNpc"), true);
	TestFalse(TEXT("an NPC/creature move sweep passes through"),
		World->SweepSingleByChannel(Hit, FVector(0, 0, 400), FVector(0, 0, -400), FQuat::Identity, ECC_Pawn, Body, NpcParams, DinkCollision::IgnorePlayerBlockers()));
	TestFalse(TEXT("missiles pass through"), World->LineTraceSingleByChannel(Hit, FVector(0, 0, 400), FVector(0, 0, -400), DinkCollision::Projectile));
	TestFalse(TEXT("sight passes through"), World->LineTraceSingleByChannel(Hit, FVector(0, 0, 400), FVector(0, 0, -400), ECC_Visibility));
	TestFalse(TEXT("the camera passes through"), World->LineTraceSingleByChannel(Hit, FVector(0, 0, 400), FVector(0, 0, -400), ECC_Camera));
	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ADinkGreyboxCharacter* Hero = World->SpawnActor<ADinkGreyboxCharacter>(FVector(0, 0, 400), FRotator::ZeroRotator, Spawn);
	if (TestNotNull(TEXT("hero"), Hero))
	{
		const UCapsuleComponent* Capsule = Hero->GetCapsuleComponent();
		FCollisionQueryParams Params(TEXT("LandformsHero"), false, Hero);
		TestFalse(TEXT("the player capsule does not stand on the drawn ground either (it walks on the 1997 floor)"),
			World->SweepSingleByChannel(Hit, FVector(0, 0, 400), FVector(0, 0, -400), FQuat::Identity, Capsule->GetCollisionObjectType(), Body,
				Params, FCollisionResponseParams(Capsule->GetCollisionResponseToChannels())));
	}

	// a lifted placement: the drawn card rises, its warp box, blocker and body shape stay; moving it again keeps them there
	AActor* Prop = World->SpawnActor<AActor>(FVector(300, 0, 0), FRotator::ZeroRotator, Spawn);
	USceneComponent* Root = NewObject<USceneComponent>(Prop, TEXT("Root"));
	Prop->SetRootComponent(Root);
	Root->SetMobility(EComponentMobility::Movable);
	Root->RegisterComponent();
	UStaticMeshComponent* Card = NewObject<UStaticMeshComponent>(Prop, TEXT("Card"));
	Card->SetupAttachment(Root);
	Card->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Card->RegisterComponent();
	UBoxComponent* Shape = NewObject<UBoxComponent>(Prop, TEXT("Body"));
	Shape->SetupAttachment(Root);
	Shape->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	Shape->SetRelativeLocation(FVector(0, 0, 40));
	Shape->RegisterComponent();
	UStaticMeshComponent* Blocker = NewObject<UStaticMeshComponent>(Prop, TEXT("Blocker"));
	Blocker->SetupAttachment(Card);
	Blocker->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Blocker->ComponentTags.Add(DinkPlayerBlockers::Tag);
	Blocker->RegisterComponent();
	const double ShapeZ = Shape->GetComponentLocation().Z, BlockerZ = Blocker->GetComponentLocation().Z;
	Prop->AddActorWorldOffset(FVector(0, 0, 37.5));
	DinkLandforms::KeepCollisionFlat(*Prop, 0.f, 37.5f);
	TestEqual(TEXT("the drawn card rises"), Card->GetComponentLocation().Z, 37.5, 1e-3);
	TestEqual(TEXT("the body shape stays on the flat floor"), Shape->GetComponentLocation().Z, ShapeZ, 1e-3);
	TestEqual(TEXT("the player-only blocker stays on the flat floor"), Blocker->GetComponentLocation().Z, BlockerZ, 1e-3);
	TestTrue(TEXT("both held ones are tagged"), Shape->ComponentHasTag(DinkLandforms::FlatTag) && Blocker->ComponentHasTag(DinkLandforms::FlatTag));
	TestEqual(TEXT("held collision has no lift"), DinkLandforms::GeometryLiftCm(Shape), 0.f);
	Prop->AddActorWorldOffset(FVector(0, 0, -50.0));
	DinkLandforms::KeepCollisionFlat(*Prop, 37.5f, -12.5f);
	TestEqual(TEXT("after a second move the body shape is still on the flat floor"), Shape->GetComponentLocation().Z, ShapeZ, 1e-3);
	TestEqual(TEXT("and the blocker"), Blocker->GetComponentLocation().Z, BlockerZ, 1e-3);
	// The gold on 352 spans a sloping bank. Turning off the visual
	// heightfield must restore the exact original yaw and not move the root.
	if (UDinkLandformsSubsystem* Land = World->GetSubsystem<UDinkLandformsSubsystem>())
	{
		FDinkLandformsData Data;
		FDinkLandformsScreen& Bank = Data.Screens.Add(352);
		Bank.Screen = 352;
		Bank.Corners.NW = FVector2D(-15,-10);
		Bank.Corners.NE = FVector2D(15,-10);
		Bank.Corners.SW = FVector2D(-15,10);
		Bank.Corners.SE = FVector2D(15,10);
		Bank.BoundsCm = FBox2D(FVector2D(-1500,-1000), FVector2D(1500,1000));
		for (int32 Y = 0; Y < Data.GridH; ++Y)
			for (int32 X = 0; X < Data.GridW; ++X)
				Bank.HeightsM.Add(.05f * Y);
		Land->SetDataForTest(MoveTemp(Data), true);
		const FTransform RootPose = Prop->GetActorTransform();
		Card->SetWorldLocationAndRotation(FVector(0,0,100), FRotator(0,37,0));
		Card->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		const FTransform Rest = Card->GetComponentTransform();
		Land->RegisterCoins(*Card);
		Land->RegisterCoins(*Card);
		const FVector Up = FVector(0,-.1,1).GetSafeNormal();
		TestTrue(TEXT("coin follows the slope once"), Card->GetUpVector().Equals(Up,.001));
		TestTrue(TEXT("coin pivot stays planted"), Card->GetComponentLocation().Equals(Rest.GetLocation(),.001));
		TestTrue(TEXT("root unchanged"), Prop->GetActorTransform().Equals(RootPose));
		Land->SetActive(false);
		TestTrue(TEXT("flat mode restores the pose"), Card->GetComponentTransform().Equals(Rest,.001));
		Land->SetActive(true);
		TestTrue(TEXT("slope returns with terrain"), Card->GetUpVector().Equals(Up,.001));
	}
	else AddError(TEXT("Missing landforms subsystem for coin slope test"));
	GI->Shutdown();
	GEngine->DestroyWorldContext(World);
	World->DestroyWorld(false);
	return true;
}

namespace DinkLandformsTest
{
	/** One run on the yard of SCR_439: the bot's kind of walk (movement input), then Dink's scripted move. */
	struct FRun
	{
		TArray<FVector2D> Walk;        // capsule XY per frame of the walk
		TArray<FIntPoint> Move;        // Dink's sprite pixel per frame of the scripted move
		TArray<double> CapsuleZ;       // capsule Z per frame (walk and move)
		TArray<float> Ground;          // landforms height under the capsule per frame
		FVector End = FVector::ZeroVector;
		double DrawnLift = 0.0;        // mesh Z minus capsule Z at the end, minus the same of the flat run
		float GroundAtEnd = 0.f;
	};

	/** A hill with a ripple across the whole screen: 0 .. 0.6 m, a dip to -0.2 m (a ford's depth), slopes up to ~20 degrees. */
	FDinkLandformsData Relief(const ADinkScreenVolume& Screen)
	{
		FDinkLandformsData D;
		FDinkLandformsScreen S;
		S.Screen = Screen.ScreenNumber;
		S.Corners = Screen.Corners;
		for (const FVector2D& P : {S.Corners.NW, S.Corners.NE, S.Corners.SW, S.Corners.SE}) S.BoundsCm += P * DinkLayout::CentimetresPerMetre;
		S.HeightsM.SetNumZeroed(D.GridW * D.GridH);
		for (int32 J = 0; J < D.GridH; ++J)
			for (int32 I = 0; I < D.GridW; ++I)
				S.HeightsM[J * D.GridW + I] = 0.45f * FMath::Sin(UE_PI * I / (D.GridW - 1)) * FMath::Sin(UE_PI * J / (D.GridH - 1))
					+ 0.2f * FMath::Sin(I * 0.45f + J * 0.3f);
		D.Screens.Add(S.Screen, MoveTemp(S));
		return D;
	}
}

class FDinkLandformsMovePIE : public IAutomationLatentCommand
{
public:
	explicit FDinkLandformsMovePIE(FAutomationTestBase* T) : Test(T) {}
	bool Update() override
	{
		if (!Began) Began = FPlatformTime::Seconds();
		if (FPlatformTime::Seconds() - Began > 120) { Test->AddError(TEXT("landforms move PIE timeout")); Cleanup(); return true; }
		UWorld* W = GEditor ? GEditor->PlayWorld.Get() : nullptr;
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		ADinkGreyboxCharacter* H = PC ? Cast<ADinkGreyboxCharacter>(PC->GetPawn()) : nullptr;
		UDinkStorySubsystem* Story = W && W->GetGameInstance() ? W->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
		if (!H || !Story || Story->bNewGamePending) return false;
		World = W;
		UDinkDirector* D = Story->GetDirector();
		UCharacterMovementComponent* Move = H->GetCharacterMovement();
		UDinkLandformsSubsystem* Landforms = W->GetSubsystem<UDinkLandformsSubsystem>();
		ADinkScreenVolume* Yard = W->GetSubsystem<UDinkGreyboxSubsystem>()->FindScreen(439);
		if (!Test->TestNotNull(TEXT("landforms subsystem"), Landforms) || !Test->TestNotNull(TEXT("yard fixture SCR_439"), Yard)) return true;
		auto Cmd = [&](const FString& Line) { FDinkScriptInstance Caller; D->Execute(Caller, FDinkStoryLine::Parse(Line, {TEXT("cmd")})); };
		DinkLandformsTest::FRun& R = Runs[Run];
		switch (Phase)
		{
		case 0:
			Story->bRunScreenScripts = false;
			Cmd(TEXT(">> unfreeze 1"));
			Story->ResetRuntime();
			Story->GetGameplay()->bBrainsEnabled = false;
			Cmd(TEXT(">> unfreeze 1"));
			// run 0 settles the harness (flat), run 1 is over relief, run 2 flat again: 1 and 2 must be equal
			if (Run == 2) Landforms->SetDataForTest(FDinkLandformsData(), false);
			if (Run == 1)
			{
				Landforms->SetDataForTest(DinkLandformsTest::Relief(*Yard), true);
				if (!Test->TestTrue(TEXT("relief on under the yard"), Landforms->IsActive() && FMath::Abs(Landforms->HeightCmAtPixel(439, 300, 200)) > 20.f)) { Cleanup(); return true; }
			}
			H->SetActorLocation(Yard->MapPixelToWorld(120, 220) + FVector(0, 0, 100), false, nullptr, ETeleportType::TeleportPhysics);
			H->SetActorRotation(FRotator::ZeroRotator);
			Move->StopMovementImmediately();
			Frames = 0; Phase = 1; return false;
		case 1:
			// settle on the floor for a fixed number of frames
			if (++Frames < 30 || !Move->IsMovingOnGround()) return false;
			Frames = 0; Phase = 2; return false;
		case 2:
			// the bot's way of walking: movement input, the capsule's own sweeps against the 1997 collision
			H->AddMovementInput(FVector(1.0, 0.35, 0.0));
			R.Walk.Add(FVector2D(H->GetActorLocation()));
			R.Ground.Add(Landforms->HeightCmAt(FVector2D(H->GetActorLocation())));
			R.CapsuleZ.Add(H->GetActorLocation().Z);
			if (++Frames < 75) return false;
			Move->StopMovementImmediately();
			Frames = 0; Phase = 3; return false;
		case 3:
			if (++Frames < 5) return false;
			{
				// a scripted move of Dink across the hill (the move starts from where his capsule stands)
				Story->GetGameplay()->SyncDinkFromActor();
				FDinkSprite& Dink = D->GetDink();
				Cmd(FString::Printf(TEXT(">> move 1 2 %d 1"), FMath::RoundToInt(Dink.Y) + 120));
			}
			Frames = 0; Phase = 4; return false;
		case 4:
		{
			FDinkSprite& Dink = D->GetDink();
			R.Move.Add(FIntPoint(FMath::RoundToInt(Dink.X * 1000.0), FMath::RoundToInt(Dink.Y * 1000.0)));
			R.Ground.Add(Landforms->HeightCmAt(FVector2D(H->GetActorLocation())));
			R.CapsuleZ.Add(H->GetActorLocation().Z);
			if (Dink.bMoving && ++Frames < 600) return false;
			R.End = H->GetActorLocation();
			R.DrawnLift = H->GetMesh()->GetComponentLocation().Z - H->GetActorLocation().Z;
			R.GroundAtEnd = Landforms->HeightCmAt(FVector2D(R.End));
			if (Run < 2) { ++Run; Phase = 0; return false; }
			Compare();
			Cleanup();
			return true;
		}
		default: return true;
		}
	}

private:
	void Compare()
	{
		const DinkLandformsTest::FRun& Flat = Runs[2];
		const DinkLandformsTest::FRun& Hill = Runs[1];
		int32 Settle = 0;
		for (int32 I = 0; I < FMath::Min(Runs[0].Walk.Num(), Flat.Walk.Num()); ++I) Settle += Runs[0].Walk[I] != Flat.Walk[I];
		Test->AddInfo(FString::Printf(TEXT("first flat run vs second flat run: %d of %d walk frames differ (harness settling); walk starts %s / %s / %s"),
			Settle, Flat.Walk.Num(), *Runs[0].Walk[0].ToString(), *Hill.Walk[0].ToString(), *Flat.Walk[0].ToString()));
		float MaxGround = 0.f;
		for (const float G : Hill.Ground) MaxGround = FMath::Max(MaxGround, FMath::Abs(G));
		// Allow only the settling noise measured by the two flat passes plus 1 mm.
		auto MaxWalk = [](const DinkLandformsTest::FRun& A, const DinkLandformsTest::FRun& B)
		{
			double M = 0.0;
			for (int32 I = 0; I < FMath::Min(A.Walk.Num(), B.Walk.Num()); ++I) M = FMath::Max(M, FVector2D::Distance(A.Walk[I], B.Walk[I]));
			return M;
		};
		const double Noise = MaxWalk(Runs[0], Flat), Diff = MaxWalk(Hill, Flat);
		Test->TestEqual(TEXT("walk frames"), Hill.Walk.Num(), Flat.Walk.Num());
		Test->TestTrue(FString::Printf(TEXT("the walk's capsule XY over relief stays within the flat runs' own noise (%.4f cm, noise %.4f cm)"), Diff, Noise),
			Diff <= Noise + 0.1);
		const int32 MoveNoise = FMath::Abs(Runs[0].Move.Num() - Flat.Move.Num());
		Test->TestTrue(FString::Printf(TEXT("the scripted move takes as many frames (%d flat, %d over relief, flat runs %d apart)"), Flat.Move.Num(), Hill.Move.Num(), MoveNoise),
			FMath::Abs(Flat.Move.Num() - Hill.Move.Num()) <= MoveNoise && Flat.Move.Num() > 5);
		const double EndNoise = FVector::Dist2D(Runs[0].End, Flat.End);
		Test->TestTrue(FString::Printf(TEXT("the move ends at the same place (%.4f cm apart, flat runs %.4f cm)"), FVector::Dist2D(Hill.End, Flat.End), EndNoise),
			FVector::Dist2D(Hill.End, Flat.End) <= EndNoise + 0.1);
		double MaxZ = 0.0;
		for (int32 I = 0; I < FMath::Min(Flat.CapsuleZ.Num(), Hill.CapsuleZ.Num()); ++I) MaxZ = FMath::Max(MaxZ, FMath::Abs(Flat.CapsuleZ[I] - Hill.CapsuleZ[I]));
		Test->TestTrue(FString::Printf(TEXT("the capsule's height is the flat floor's on every frame (max %.4f cm off)"), MaxZ), MaxZ < 0.01);
		Test->TestTrue(FString::Printf(TEXT("the run crossed real relief (up to %.1f cm under the capsule)"), MaxGround), MaxGround > 20.f);
		Test->TestEqual(TEXT("only the drawn body stands on the ground"), Hill.DrawnLift - Flat.DrawnLift, double(Hill.GroundAtEnd), 3.0);
		int32 FirstWalk = -1;
		for (int32 I = 0; I < FMath::Min(Flat.Walk.Num(), Hill.Walk.Num()) && FirstWalk < 0; ++I) if (Flat.Walk[I] != Hill.Walk[I]) FirstWalk = I;
		if (FirstWalk >= 0) Test->AddInfo(FString::Printf(TEXT("first walk difference at frame %d: flat %s hill %s (ground %.1f cm)"), FirstWalk,
			*Flat.Walk[FirstWalk].ToString(), *Hill.Walk[FirstWalk].ToString(), Hill.Ground[FirstWalk]));
		Test->AddInfo(FString::Printf(TEXT("walk %d frames, move %d frames, end (%.2f, %.2f), ground %.1f cm"), Hill.Walk.Num(), Hill.Move.Num(), Hill.End.X, Hill.End.Y, Hill.GroundAtEnd));
	}
	void Cleanup()
	{
		if (UWorld* W = World.Get())
			if (UDinkLandformsSubsystem* L = W->GetSubsystem<UDinkLandformsSubsystem>()) L->SetDataForTest(FDinkLandformsData(), false);
	}
	FAutomationTestBase* Test;
	TWeakObjectPtr<UWorld> World;
	double Began = 0.0;
	int32 Phase = 0, Frames = 0, Run = 0;
	DinkLandformsTest::FRun Runs[3];
};

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkLandformsScriptedMoveTest, "Dink.Movement.Landforms.ScriptedMoveAcrossRelief", DINK_TEST_FLAGS)
bool FDinkLandformsScriptedMoveTest::RunTest(const FString&)
{
	// Coordinator decision 16 Nov 2026: a slope never displaces Dink's map XY, never shortens or lengthens a scripted move.
	// The same walk and scripted move on SCR_439, flat and over a synthetic hill, must give the same capsule path, pixels
	// and frame count; only the drawn body rises.
	const FString File = FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_Stonebrook"), FPackageName::GetMapPackageExtension());
	if (!TestNotNull(TEXT("real map loads"), UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
	// Compare the same duration of input on every pass. At real-time editor speed a single
	// slow frame can add centimetres to one walk even when the collision is identical.
	const bool bWasFixed = FApp::UseFixedTimeStep();
	const double PreviousDelta = FApp::GetFixedDeltaTime();
	FApp::SetFixedDeltaTime(1.0 / 60.0);
	FApp::SetUseFixedTimeStep(true);
	AddCommand(new FStartPIECommand(false));
	AddCommand(new FDinkLandformsMovePIE(this));
	AddCommand(new FEndPlayMapCommand());
	AddCommand(new FDelayedFunctionLatentCommand([bWasFixed, PreviousDelta]()
	{
		FApp::SetFixedDeltaTime(PreviousDelta);
		FApp::SetUseFixedTimeStep(bWasFixed);
	}, 0.f));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkLandformsHolesTest, "Dink.Movement.Landforms.Holes", DINK_TEST_FLAGS)
bool FDinkLandformsHolesTest::RunTest(const FString&)
{
	// A10 (25 Nov 2026): the opening list of landform_holes.json cuts the ground's triangles inside each polygon, and the surface
	// the drawn bodies stand on follows the row (its floor_cm, or the ground's own height without one). Empty on master: no change.
	FDinkLandformsData D;
	FDinkLandformsScreen S;
	S.Screen = 7;
	S.Corners.NW = FVector2D(0, 0); S.Corners.NE = FVector2D(60, 0); S.Corners.SW = FVector2D(0, 40); S.Corners.SE = FVector2D(60, 40);
	S.HeightsM.Init(0.5f, D.GridW * D.GridH);
	D.Screens.Add(7, MoveTemp(S));
	const FString Json = TEXT("{\"schema\": \"dink-landform-holes/1\", \"holes\": [")
		TEXT("{\"id\": \"square\", \"screen\": 7, \"polygon_px\": [[100, 100], [200, 100], [200, 200], [100, 200]], \"floor_cm\": -40},")
		TEXT("{\"id\": \"crack\", \"screen\": 7, \"polygon_px\": [[400, 300], [500, 300], [450, 350]]},")
		TEXT("{\"id\": \"elsewhere\", \"screen\": 9999, \"polygon_px\": [[0, 0], [10, 0], [0, 10]]}]}");
	FString Error;
	int32 Skipped = -1;
	if (!TestTrue(TEXT("holes load: ") + Error, D.LoadHoles(Json, Error, Skipped))) return false;
	TestEqual(TEXT("two openings on the screen with data"), D.NumHoles(), 2);
	TestEqual(TEXT("the row on a screen without landforms is skipped"), Skipped, 1);
	TestNotNull(TEXT("a pixel inside the square is in an opening"), D.HoleAtPixel(7, 150, 150));
	TestNull(TEXT("a pixel outside is not"), D.HoleAtPixel(7, 250, 150));
	TestEqual(TEXT("inside an opening with a floor the surface is the floor"), D.HeightMAtPixel(7, 150, 150), -0.4f, 1e-4f);
	TestEqual(TEXT("the ground's own height is kept for the mesh"), D.SurfaceMAtPixel(7, 150, 150), 0.5f, 1e-4f);
	TestEqual(TEXT("inside an opening without a floor nothing moves"), D.HeightMAtPixel(7, 450, 310), 0.5f, 1e-4f);
	TestEqual(TEXT("outside every opening the surface is the ground"), D.HeightMAtPixel(7, 300, 50), 0.5f, 1e-4f);

	// the mesh: a 10 px grid as BuildScreen's far step
	const int32 Step = 10, NX = 600 / Step + 1, NY = 400 / Step + 1;
	TArray<FVector> V;
	for (int32 J = 0; J < NY; ++J)
		for (int32 I = 0; I < NX; ++I) V.Add(FVector(I * Step, J * Step, 50.0));
	TArray<int32> Full, Cut;
	int32 NumCut = -1;
	DinkLandforms::GridTriangles(V, NX, NY, Step, nullptr, Full, &NumCut);
	TestEqual(TEXT("without openings every cell has its two triangles"), Full.Num(), (NX - 1) * (NY - 1) * 6);
	TestEqual(TEXT("and nothing is cut"), NumCut, 0);
	DinkLandforms::GridTriangles(V, NX, NY, Step, D.Screens.Find(7), Cut, &NumCut);
	int32 Crack = 0;
	for (int32 K = 0; K < Cut.Num(); K += 3)
	{
		const double X = (V[Cut[K]].X + V[Cut[K + 1]].X + V[Cut[K + 2]].X) / 3.0, Y = (V[Cut[K]].Y + V[Cut[K + 1]].Y + V[Cut[K + 2]].Y) / 3.0;
		if (D.HoleAtPixel(7, X, Y)) { AddError(FString::Printf(TEXT("a kept triangle lies in an opening at %.1f,%.1f"), X, Y)); break; }
	}
	for (int32 K = 0; K < Full.Num(); K += 3)
	{
		const double X = (V[Full[K]].X + V[Full[K + 1]].X + V[Full[K + 2]].X) / 3.0, Y = (V[Full[K]].Y + V[Full[K + 1]].Y + V[Full[K + 2]].Y) / 3.0;
		Crack += (X > 400 && Y > 300 && D.HoleAtPixel(7, X, Y)) ? 1 : 0;
	}
	TestEqual(TEXT("the square opening takes its 10 x 10 cells' 200 triangles plus the crack's"), NumCut, 200 + Crack);
	TestTrue(TEXT("the crack takes some triangles"), Crack > 0);
	TestEqual(TEXT("cut + kept = the full grid"), Cut.Num() / 3 + NumCut, Full.Num() / 3);

	TArray<FVector> Normals;
	TArray<FVector2D> UVs;
	TArray<FProcMeshTangent> Tangents;
	TArray<int32> Stitched;
	DinkLandforms::BuildSurface(D, D.Screens.FindChecked(7), false, V, UVs, Normals, Tangents, Stitched);
	TestEqual(TEXT("stitching the outside leaves both openings cut"), Stitched.Num(), Cut.Num() + 200 * 3);

	// malformed rows are refused as a whole (the layer then cuts nothing)
	TestFalse(TEXT("a polygon of two points is refused"), D.LoadHoles(TEXT("{\"schema\": \"dink-landform-holes/1\", \"holes\": [{\"screen\": 7, \"polygon_px\": [[0, 0], [1, 1]]}]}"), Error, Skipped));
	TestFalse(TEXT("another schema is refused"), D.LoadHoles(TEXT("{\"schema\": \"x\", \"holes\": []}"), Error, Skipped));

	// the shipped list: loads, and is empty until art adds rows (so the ground is the same as before)
	FString Shipped;
	if (TestTrue(TEXT("landform_holes.json is shipped"), FFileHelper::LoadFileToString(Shipped, *DinkLandforms::HolesPath())))
	{
		FDinkLandformsData Real;
		FString Json2; TArray<uint8> Png;
		const FString Path = DinkLandforms::DefaultPath();
		if (TestTrue(TEXT("landforms data"), FFileHelper::LoadFileToString(Json2, *Path) && FFileHelper::LoadFileToArray(Png, *(FPaths::GetPath(Path) / TEXT("landforms.png")))
			&& Real.Load(Json2, Png, Error)))
		{
			TestTrue(TEXT("the shipped list loads: ") + Error, Real.LoadHoles(Shipped, Error, Skipped));
			AddInfo(FString::Printf(TEXT("shipped openings: %d (rows on screens without landforms: %d)"), Real.NumHoles(), Skipped));
			TestEqual(TEXT("no row names a screen without landforms"), Skipped, 0);
		}
	}
	return true;
}
