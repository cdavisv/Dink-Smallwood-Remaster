// Stream world-alive (15 Nov 2026): the pure parts of the world life layer (shared wind, walk-through pushers, ground
// dust, sprite roles) and its data file. The layer itself draws nothing in a process that cannot render (these tests,
// the probe): Dink.World.Headless checks that, so the probe traces cannot move.
#include "DinkTestHelpers.h"
#include "DinkArtFamilySubsystem.h"
#include "DinkWorldLifeSubsystem.h"
#include "DinkWeather.h"
#include "DinkWorldLifePresenter.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Misc/App.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/ScopeExit.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include <limits>

static const float DinkWorldLifeTestNaN = std::numeric_limits<float>::quiet_NaN();

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldWindStrengthTest, "Dink.World.Wind.EffectiveStrength", DINK_TEST_FLAGS)
bool FDinkWorldWindStrengthTest::RunTest(const FString&)
{
	TestEqual(TEXT("indoors is still"), DinkWorldLife::EffectiveStrength(1.2f, 1.f, true, 3), 0.f);
	TestEqual(TEXT("Low foliage scalability is still"), DinkWorldLife::EffectiveStrength(1.2f, 1.f, false, 0), 0.f);
	TestEqual(TEXT("dink.World.Wind 0 is still"), DinkWorldLife::EffectiveStrength(1.2f, 0.f, false, 3), 0.f);
	TestEqual(TEXT("profile times the console multiplier"), DinkWorldLife::EffectiveStrength(0.8f, 1.5f, false, 2), 1.2f, 1e-5f);
	TestEqual(TEXT("clamped to a gale"), DinkWorldLife::EffectiveStrength(1.6f, 4.f, false, 3), 2.f);
	TestEqual(TEXT("negative inputs are still air"), DinkWorldLife::EffectiveStrength(-1.f, 1.f, false, 3), 0.f);
	TestEqual(TEXT("NaN is still air"), DinkWorldLife::EffectiveStrength(DinkWorldLifeTestNaN, 1.f, false, 3), 0.f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldGustTest, "Dink.World.Wind.GlobalGust", DINK_TEST_FLAGS)
bool FDinkWorldGustTest::RunTest(const FString&)
{
	double Sum = 0.0, Min = 10.0, Max = 0.0, MaxStep = 0.0;
	float Prev = DinkWorldLife::GlobalGust(0.0, 1.f);
	const int32 N = 60 * 600;   // ten minutes at 60 fps
	for (int32 I = 1; I <= N; ++I)
	{
		const float G = DinkWorldLife::GlobalGust(I / 60.0, 1.f);
		if (!FMath::IsFinite(G)) { AddError(FString::Printf(TEXT("gust not finite at frame %d"), I)); return false; }
		Sum += G; Min = FMath::Min<double>(Min, G); Max = FMath::Max<double>(Max, G);
		MaxStep = FMath::Max<double>(MaxStep, FMath::Abs(G - Prev));
		Prev = G;
	}
	TestTrue(FString::Printf(TEXT("gust stays in 0.3..1.8 (%.3f..%.3f)"), Min, Max), Min >= 0.3 && Max <= 1.8);
	TestTrue(FString::Printf(TEXT("gust averages about 1 (%.3f)"), Sum / N), FMath::Abs(Sum / N - 1.0) < 0.08);
	TestTrue(FString::Printf(TEXT("gust swings (range %.3f)"), Max - Min), Max - Min > 0.6);
	TestTrue(FString::Printf(TEXT("gust is smooth frame to frame (max step %.4f)"), MaxStep), MaxStep < 0.02);
	TestEqual(TEXT("no gustiness, no gust"), DinkWorldLife::GlobalGust(123.4, 0.f), 1.f, 1e-6f);
	TestTrue(TEXT("a NaN time is safe"), FMath::IsFinite(DinkWorldLife::GlobalGust(DinkWorldLifeTestNaN, 1.f)));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldEaseTest, "Dink.World.Wind.EaseShortestTurn", DINK_TEST_FLAGS)
bool FDinkWorldEaseTest::RunTest(const FString&)
{
	FDinkWindProfile A, B;
	A.DirectionDeg = 350.f; A.Strength = 1.f; A.Gustiness = 0.f;
	B.DirectionDeg = 10.f; B.Strength = 2.f; B.Gustiness = 1.f;
	const FDinkWindProfile H = DinkWorldLife::EaseProfile(A, B, 0.5f);
	TestEqual(TEXT("halfway from 350 to 10 degrees is 0, not 180"), FMath::Abs(FMath::FindDeltaAngleDegrees(H.DirectionDeg, 0.f)), 0.f, 1e-3f);
	TestEqual(TEXT("strength blends"), H.Strength, 1.5f, 1e-5f);
	TestEqual(TEXT("alpha clamps"), DinkWorldLife::EaseProfile(A, B, 7.f).Strength, 2.f, 1e-5f);
	const FVector2D D = DinkWorldLife::DirectionOf(90.f);
	TestTrue(TEXT("90 degrees blows to +Y"), FMath::IsNearlyEqual(D.Y, 1.0, 1e-5) && FMath::IsNearlyZero(D.X, 1e-5));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldPushersTest, "Dink.World.Pushers.Nearest", DINK_TEST_FLAGS)
bool FDinkWorldPushersTest::RunTest(const FString&)
{
	TArray<FVector4f> C = {
		FVector4f(900.f, 0.f, 70.f, 1.f),     // far
		FVector4f(100.f, 0.f, 95.f, 0.45f),   // Dink standing
		FVector4f(300.f, 0.f, 70.f, 0.f),     // a creature standing still: no push
		FVector4f(200.f, 0.f, 70.f, 1.f),
		FVector4f(5000.f, 0.f, 70.f, 1.f),    // out of reach
		FVector4f(250.f, 0.f, 70.f, 0.7f),
		FVector4f(DinkWorldLifeTestNaN, 0.f, 70.f, 1.f),       // broken: ignored
	};
	TArray<FVector4f> Out;
	DinkWorldLife::PickPushers(FVector2D(0, 0), C, 2500.f, 4, Out);
	TestEqual(TEXT("four slots"), Out.Num(), 4);
	if (Out.Num() == 4)
	{
		TestEqual(TEXT("nearest first"), Out[0].X, 100.f);
		TestEqual(TEXT("then 200"), Out[1].X, 200.f);
		TestEqual(TEXT("then 250"), Out[2].X, 250.f);
		TestEqual(TEXT("then the far one within reach"), Out[3].X, 900.f);
	}
	DinkWorldLife::PickPushers(FVector2D(0, 0), C, 2500.f, 2, Out);
	TestEqual(TEXT("max slots respected"), Out.Num(), 2);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldDustTest, "Dink.World.Ground.Dustiness", DINK_TEST_FLAGS)
bool FDinkWorldDustTest::RunTest(const FString&)
{
	// colours like ground_colour.json's linear means
	TestTrue(TEXT("meadow turf makes no dust"), DinkWorldLife::DustinessOfGround(FLinearColor(0.09f, 0.13f, 0.04f)) < 0.1f);
	TestTrue(TEXT("forest floor moss makes little"), DinkWorldLife::DustinessOfGround(FLinearColor(0.07f, 0.09f, 0.04f)) < 0.35f);
	TestTrue(TEXT("an earth path does"), DinkWorldLife::DustinessOfGround(FLinearColor(0.20f, 0.15f, 0.10f)) > 0.9f);
	TestTrue(TEXT("dry sand does"), DinkWorldLife::DustinessOfGround(FLinearColor(0.45f, 0.38f, 0.26f)) > 0.9f);
	TestTrue(TEXT("snow does"), DinkWorldLife::DustinessOfGround(FLinearColor(0.8f, 0.82f, 0.85f)) > 0.9f);
	TestEqual(TEXT("black (no data) does not"), DinkWorldLife::DustinessOfGround(FLinearColor::Black), 0.f);
	// A360: the puff is lighter than dark earth (darker, it read as smoke) and a touch darker than sand and snow (the same tone vanished on 408).
	TestTrue(TEXT("dust on dark earth is lighter than the earth"), DinkWorldLife::DustTint(FLinearColor(0.09f, 0.065f, 0.045f)).G > 0.065f * 1.5f);
	TestTrue(TEXT("dust on an earth path is lighter than the path"), DinkWorldLife::DustTint(FLinearColor(0.20f, 0.15f, 0.10f)).G > 0.15f);
	TestTrue(TEXT("dust on dry sand is a touch darker than the sand"), DinkWorldLife::DustTint(FLinearColor(0.45f, 0.38f, 0.26f)).G < 0.38f);
	TestTrue(TEXT("dust on snow stays in range"), DinkWorldLife::DustTint(FLinearColor(0.8f, 0.82f, 0.85f)).GetMax() <= 1.f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldRolesTest, "Dink.World.SpriteRoles", DINK_TEST_FLAGS)
bool FDinkWorldRolesTest::RunTest(const FString&)
{
	using namespace DinkWorldLifeRoles;
	const FTables T = Defaults();
	TestTrue(TEXT("item-fb.c fireball (brain 11, seq 504)"), RoleOf(T, 504, 504, 11) == EDinkLifeSpriteRole::Fireball);
	TestTrue(TEXT("item-sfb.c hellfire ball (brain 11, seq 514)"), RoleOf(T, 514, 0, 11) == EDinkLifeSpriteRole::Fireball);
	TestTrue(TEXT("arrow (brain 11, seq 25) is a plain missile"), RoleOf(T, 25, 25, 11) == EDinkLifeSpriteRole::Missile);
	TestTrue(TEXT("axe (brain 17, seq 85) is a plain missile"), RoleOf(T, 85, 85, 17) == EDinkLifeSpriteRole::Missile);
	TestTrue(TEXT("dam-fire.c explosion (seq 70, brain 7)"), RoleOf(T, 70, 0, 7) == EDinkLifeSpriteRole::Burst);
	TestTrue(TEXT("barrel break (seq 173, brain 5)"), RoleOf(T, 173, 173, 5) == EDinkLifeSpriteRole::Barrel);
	TestTrue(TEXT("a broken barrel at rest (pseq 173 only) is not a new break"), RoleOf(T, 0, 173, 0) == EDinkLifeSpriteRole::None);
	TestTrue(TEXT("a burning tree (seq 20)"), RoleOf(T, 20, 32, 0) == EDinkLifeSpriteRole::Fire);
	TestTrue(TEXT("a walking pillbug is nothing here"), RoleOf(T, 131, 0, 9) == EDinkLifeSpriteRole::None);
	TestFalse(TEXT("154 (burn mark) is not fire"), T.Fire.Contains(154));
	TestTrue(TEXT("164 (a kill's blood burst in the creature layer) is never drawn as fire"), RoleOf(T, 164, 0, 7) == EDinkLifeSpriteRole::None);
	TestTrue(TEXT("a handful of pig feed (item-pig.c: seq 430/431, brain 5)"), RoleOf(T, 430, 430, 5) == EDinkLifeSpriteRole::Grain && RoleOf(T, 431, 431, 5) == EDinkLifeSpriteRole::Grain);
	TestTrue(TEXT("the ice star bursts (dam-ice.c: seq 94 on the missile), a fountain does not"), RoleOf(T, 94, 163, 11) == EDinkLifeSpriteRole::Frost && RoleOf(T, 94, 94, 6) == EDinkLifeSpriteRole::None);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldConfigTest, "Dink.World.Config", DINK_TEST_FLAGS)
bool FDinkWorldConfigTest::RunTest(const FString&)
{
	const FString Path = FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/world_life.json");
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!TestTrue(TEXT("world_life.json reads"), FFileHelper::LoadFileToString(Text, *Path)) ||
		!TestTrue(TEXT("world_life.json parses"), FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) && Root.IsValid())) return false;
	const TSharedPtr<FJsonObject>* Wind = nullptr;
	const TSharedPtr<FJsonObject>* Regions = nullptr;
	if (!TestTrue(TEXT("wind.regions"), Root->TryGetObjectField(TEXT("wind"), Wind) && Wind && (*Wind)->TryGetObjectField(TEXT("regions"), Regions) && Regions)) return false;
	TestTrue(TEXT("every outdoor region of the world has a wind (20)"), (*Regions)->Values.Num() >= 20);
	for (const auto& Pair : (*Regions)->Values)
	{
		const TSharedPtr<FJsonObject>* O = nullptr;
		if (!TestTrue(*Pair.Key, Pair.Value->TryGetObject(O) && O)) continue;
		const double S = (*O)->GetNumberField(TEXT("strength")), G = (*O)->GetNumberField(TEXT("gustiness"));
		TestTrue(FString::Printf(TEXT("%s strength %.2f in 0..2"), *Pair.Key, S), S >= 0.0 && S <= 2.0);
		TestTrue(FString::Printf(TEXT("%s gustiness %.2f in 0..1"), *Pair.Key, G), G >= 0.0 && G <= 1.0);
	}
	const TSharedPtr<FJsonObject>* Fire = nullptr;
	TestTrue(TEXT("fire table"), Root->TryGetObjectField(TEXT("fire"), Fire) && Fire);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldHeadlessTest, "Dink.World.Headless", DINK_TEST_FLAGS)
bool FDinkWorldHeadlessTest::RunTest(const FString&)
{
	// A game world in this process: the layer must stay off when nothing can be drawn (tests, the probe).
	if (FApp::CanEverRender())
	{
		AddInfo(TEXT("process renders: the headless guarantee is checked in the headless runs"));
		return true;
	}
	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
	GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
	ON_SCOPE_EXIT { GEngine->DestroyWorldContext(World); World->DestroyWorld(false); };
	if (UDinkWorldLifeSubsystem* L = World->GetSubsystem<UDinkWorldLifeSubsystem>()) L->OnWorldBeginPlay(*World);
	if (UDinkWorldLifePresenter* P = World->GetSubsystem<UDinkWorldLifePresenter>()) P->OnWorldBeginPlay(*World);
	const UDinkWorldLifeSubsystem* Life = World->GetSubsystem<UDinkWorldLifeSubsystem>();
	if (!TestNotNull(TEXT("subsystem exists in a game world"), Life)) return false;
	TestFalse(TEXT("inactive without rendering"), Life->IsActive());
	TestEqual(TEXT("no particles"), Life->GetLiveParticles(), 0);
	const UDinkWorldLifePresenter* Presenter = World->GetSubsystem<UDinkWorldLifePresenter>();
	TestTrue(TEXT("presenter step not registered"), !Presenter || !Presenter->IsPresenting());
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWorldLifeFamilyEffectTest, "Dink.World.Life.FamilyEffectOwnedOffScreen", DINK_TEST_FLAGS)
bool FDinkWorldLifeFamilyEffectTest::RunTest(const FString&)
{
	// Review R12 of #193/#166: this layer adds its own fire, smoke and light to a placed fire only where the art layer does not
	// dress one. A dressed fire whose card is merely not rendered (dink.LegacyCardsCurrentScreen: not Dink's screen) stays the art
	// layer's; before, seen from 438, 439's roof fires got a second fire and a 160 cd light at their 1997 ground point.
	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
	if (!TestNotNull(TEXT("scratch world"), World)) return false;
	GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
	ON_SCOPE_EXIT { GEngine->DestroyWorldContext(World); World->DestroyWorld(false); };
	ADinkPlaceholderActor* Fire = World->SpawnActor<ADinkPlaceholderActor>();
	if (!TestNotNull(TEXT("a fire placement"), Fire) || !TestNotNull(TEXT("with its card"), Fire->Card.Get())) return false;
	TestFalse(TEXT("no actor"), DinkWorldLife::IsFamilyEffect(nullptr));
	TestFalse(TEXT("a fire placement the art layer does not dress is this layer's fire"), DinkWorldLife::IsFamilyEffect(Fire));
	Fire->Card->ComponentTags.AddUnique(UDinkArtFamilySubsystem::FamilyTag);  // what UDinkArtFamilySubsystem::DressPlacedEffect does
	TestTrue(TEXT("a dressed fire is the art layer's"), DinkWorldLife::IsFamilyEffect(Fire));
	Fire->Card->SetVisibility(false);  // what UDinkGreyboxSubsystem does to a card off the current screen
	TestTrue(TEXT("a dressed fire off the current screen stays the art layer's"), DinkWorldLife::IsFamilyEffect(Fire));
	Fire->Card->SetVisibility(true);
	Fire->Card->SetHiddenInGame(true);  // another layer took the card's drawing away
	TestFalse(TEXT("a dressed fire whose card another layer hid in game no longer counts as drawn by the art layer"), DinkWorldLife::IsFamilyEffect(Fire));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWeatherFrontTest, "Dink.World.Weather.PassingFront", DINK_TEST_FLAGS)
bool FDinkWeatherFrontTest::RunTest(const FString&)
{
	using DinkWeather::Precipitation;
	TestEqual(TEXT("clear start"), Precipitation(60., -1.f, true), 0.f);
	TestTrue(TEXT("front arrives"), Precipitation(180., -1.f, true) > .35f);
	TestEqual(TEXT("front leaves"), Precipitation(280., -1.f, true), 0.f);
	TestEqual(TEXT("shelter wins over override"), Precipitation(180., 1.f, false), 0.f);
	TestEqual(TEXT("dry override"), Precipitation(180., 0.f, true), 0.f);
	TestEqual(TEXT("rain cap"), Precipitation(0., 7.f, true), 1.f);
	TestEqual(TEXT("invalid weather"), Precipitation(0., DinkWorldLifeTestNaN, true), 0.f);
	float Previous = 0.f;
	for (int32 Second = 0; Second < 1080; ++Second)
	{
		const float Rain = Precipitation(Second, -1.f, true);
		if (Rain < 0.f || Rain > 1.f || FMath::Abs(Previous - Rain) > .07f)
			AddError(FString::Printf(TEXT("discontinuous front at %d"), Second));
		Previous = Rain;
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWeatherCaptureTest, "Dink.World.Weather.MirrorPasses", DINK_TEST_FLAGS)
bool FDinkWeatherCaptureTest::RunTest(const FString&)
{
	USceneCaptureComponent2D* Capture = NewObject<USceneCaptureComponent2D>();
	DinkWeather::ConfigureMirror(*Capture);
	// Reapply from the archetype exactly as registration does.
	const auto Settings = Capture->GetShowFlagSettings();
	Capture->SetShowFlagSettings(Settings);
	const FEngineShowFlags& Flags = Capture->ShowFlags;
	TestFalse(TEXT("no duplicate shadow or fog passes"), Flags.DynamicShadows || Flags.ContactShadows || Flags.VolumetricFog);
	TestFalse(TEXT("no nested reflections"), Flags.ScreenSpaceReflections || Flags.LumenReflections);
	TestFalse(TEXT("no duplicate sky march, translucency or post"), Flags.Cloud || Flags.Translucency || Flags.PostProcessing);
	TestFalse(TEXT("no sky light burning out mirrored foliage"), Flags.SkyLighting);
	TestTrue(TEXT("retain lit opaque geometry and sky"), Flags.Lighting && Flags.StaticMeshes && Flags.Atmosphere);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkWeatherMirrorTest, "Dink.World.Weather.MirrorPlane", DINK_TEST_FLAGS)
bool FDinkWeatherMirrorTest::RunTest(const FString&)
{
	FTransform Pose;
	FMatrix P;
	const FVector Camera(152100., -82100., 213.);
	TestFalse(TEXT("below shore"), DinkWeather::MirrorView(FVector::ZeroVector, FRotator::ZeroRotator, Pose, P));
	TestFalse(TEXT("skyward"), DinkWeather::MirrorView(Camera, FRotator(70., 0., 0.), Pose, P));
	const FTransform Still(FRotator::ZeroRotator, Camera);
	const FTransform Step(FRotator::ZeroRotator, Camera + FVector(5., 0., 0.));
	const FTransform Pan(FRotator(0., 2., 0.), Camera);
	const FTransform Turn(FRotator(0., 90., 0.), Camera);
	const FTransform Warp(FRotator::ZeroRotator, Camera + FVector(2000., 0., 0.));
	const FTransform ShoreView(FRotator::ZeroRotator, FVector(0., 0., -100.));
	const FBox Water(FVector(800., -100., -30.), FVector(1400., 100., 40.));
	TestTrue(TEXT("visible shore"), DinkWeather::ShoreInView(ShoreView, Water));
	TestFalse(TEXT("behind camera"), DinkWeather::ShoreInView(
		FTransform(FRotator(0., 180., 0.), ShoreView.GetLocation()), Water));
	TestFalse(TEXT("outside mirror"), DinkWeather::ShoreInView(ShoreView, Water.ShiftBy(FVector(0., 2500., 0.))));
	TestTrue(TEXT("corner still visible"), DinkWeather::ShoreInView(ShoreView, Water.ShiftBy(FVector(0., 1800., 0.))));
	using DinkWeather::MirrorInterval;
	TestEqual(TEXT("stationary shore"), MirrorInterval(Still, Still, true), .125f);
	TestEqual(TEXT("follow walking"), MirrorInterval(Still, Step, true), .05f);
	TestEqual(TEXT("follow pan"), MirrorInterval(Still, Pan, true), .05f);
	TestEqual(TEXT("refresh on cut"), MirrorInterval(Still, Turn, true), 0.f);
	TestEqual(TEXT("warp from dry land"), MirrorInterval(Still, Warp, false), 0.f);
	TestEqual(TEXT("poll dry land slowly"), MirrorInterval(Still, Still, false), .2f);
	for (double Pitch : {-90., -35., -5., 0., 20.})
	{
		const FRotator Rotation(Pitch, -37., 0.);
		if (!TestTrue(TEXT("shore in view"), DinkWeather::MirrorView(Camera, Rotation, Pose, P))) return false;
		TestEqual(TEXT("reflected eye"), Pose.GetLocation().Z, 2. * DinkWeather::ShoreZ - Camera.Z);
		// Intersect both heights along the same visible ray. A fixed horizontal distance
		// can put the upper sample outside the reflected frustum when looking up.
		const double Angle = FMath::DegreesToRadians(FMath::Clamp(-Pitch, 12., 80.));
		auto Depth = [&](double Height)
		{
			const double Distance = (Height - Pose.GetLocation().Z) / FMath::Tan(Angle);
			const FVector Point = Camera + FRotator(0., -37., 0.).Vector() * Distance;
			const FVector Local = Pose.InverseTransformPosition(FVector(Point.X, Point.Y, Height));
			const FVector4 Clip = P.TransformFVector4(FVector4(Local.Y, Local.Z, Local.X, 1.));
			TestTrue(TEXT("ray inside capture"), Clip.W > FMath::Max(FMath::Abs(Clip.X), FMath::Abs(Clip.Y)));
			return Clip.Z / Clip.W;
		};
		TestTrue(TEXT("oblique clip rejects water"), Depth(DinkWeather::ShoreZ) > 1.);
		const double ShoreDepth = Depth(150.);
		TestTrue(TEXT("shore remains in front of clip"), ShoreDepth > 0. && ShoreDepth < 1.);
	}
	return true;
}
