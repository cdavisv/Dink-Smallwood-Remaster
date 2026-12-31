#include "DinkTestHelpers.h"
#include "DinkGrassWindow.h"
#include "DinkLandforms.h"
#include "DinkScreenIndex.h"
#include "DinkOriginComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Misc/ScopeExit.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkResidentTerrainTest, "Dink.Art.Landscape.ResidentTerrain", DINK_TEST_FLAGS)
bool FDinkResidentTerrainTest::RunTest(const FString&)
{
	UGameInstance* GI = NewObject<UGameInstance>(GEngine);
	GI->InitializeStandalone();
	UWorld* World = GI->GetWorld();
	if (!TestNotNull(TEXT("standalone world"), World)) return false;
	ON_SCOPE_EXIT
	{
		GI->Shutdown();
		GEngine->DestroyWorldContext(World);
		World->DestroyWorld(false);
	};

	auto* Land = World->GetSubsystem<UDinkLandformsSubsystem>();
	if (!TestNotNull(TEXT("landforms subsystem"), Land)) return false;
	FDinkLandformsData Data;
	// Only two of the three atlas screens are present. Both lie far outside the streaming
	// radius of the camera at the origin, even after several ticks.
	for (int32 N = 1; N <= 3; ++N)
	{
		FDinkLandformsScreen& S = Data.Screens.Add(N);
		S.Screen = N;
		const double X = 1000. * N;
		S.Corners.NW = FVector2D(X, 0.);
		S.Corners.NE = FVector2D(X + 30., 0.);
		S.Corners.SW = FVector2D(X, 20.);
		S.Corners.SE = FVector2D(X + 30., 20.);
		S.BoundsCm += S.Corners.NW * DinkLayout::CentimetresPerMetre;
		S.BoundsCm += S.Corners.SE * DinkLayout::CentimetresPerMetre;
		S.HeightsM.Init(0.f, Data.GridW * Data.GridH);
		if (N == 3) continue;
		auto* Screen = World->SpawnActor<ADinkGreyboxScreen>();
		if (!TestNotNull(TEXT("imported screen"), Screen)) return false;
		Screen->ScreenNumber = N;
	}
	Land->OnWorldBeginPlay(*World);
	Land->SetDataForTest(MoveTemp(Data), true);
	Land->PreloadSurfaces();
	TestEqual(TEXT("all imported surfaces before moving"), Land->NumBuilt(), 2);
	Land->EnsureAround(FVector(100000., 0., 0.));
	Land->Tick(1.f / 60.f);
	TestEqual(TEXT("distant surfaces stay resident"), Land->NumBuilt(), 2);
	Land->SetActive(false);
	TestEqual(TEXT("review switch releases render meshes"), Land->NumBuilt(), 0);
	Land->SetActive(true);
	TestEqual(TEXT("reactivating restores the entire map"), Land->NumBuilt(), 2);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassWindowTest, "Dink.Art.Landscape.GrassWindow", DINK_TEST_FLAGS)
bool FDinkGrassWindowTest::RunTest(const FString&)
{
	constexpr double CellCm = 800.;
	for (const double DrawCm : {4600., 4800., 5400.})
	{
		// Cold start, reversal across a corner and a warp into negative coordinates.
		TSet<FIntPoint> Resident;
		for (const FVector2D Eye : {FVector2D(0., 0.), FVector2D(799., 799.), FVector2D(802., 801.),
			FVector2D(798., 793.), FVector2D(-184500., -407400.)})
		{
			const FDinkGrassWindow Window(Eye, CellCm, DrawCm);
			for (auto It = Resident.CreateIterator(); It; ++It)
				if (!Window.Keep(*It)) It.RemoveCurrent();
			TSet<FIntPoint> Seen;
			Window.Visit([&](FIntPoint Cell, double)
			{
				TestFalse(TEXT("each cell visited once"), Seen.Contains(Cell));
				Seen.Add(Cell);
				TestTrue(TEXT("retain prefetched cells"), Window.Keep(Cell));
			});
			auto Ready = [&](FIntPoint Cell) { return Resident.Contains(Cell); };
			auto Build = [&](FIntPoint Cell) { Resident.Add(Cell); };
			// Simulate an exhausted clock from the first cell. The close foreground is guaranteed.
			const int32 Before = Resident.Num();
			const int32 Pending = Window.Fill(FVector2D(1., 0.), true, Ready, Build, [] { return true; });
			TestTrue(TEXT("bounded urgent work"), Resident.Num() - Before <= 16);

			const FIntPoint Centre(FMath::FloorToInt32(Eye.X / CellCm), FMath::FloorToInt32(Eye.Y / CellCm));
			int32 Remaining = 0;
			for (int32 Y = Centre.Y - 10; Y <= Centre.Y + 10; ++Y)
				for (int32 X = Centre.X - 10; X <= Centre.X + 10; ++X)
				{
					const FVector2D Nearest(FMath::Clamp(Eye.X, X * CellCm, (X + 1) * CellCm),
						FMath::Clamp(Eye.Y, Y * CellCm, (Y + 1) * CellCm));
					const double D = FVector2D::Distance(Nearest, Eye);
					const FIntPoint Cell(X, Y);
					TestEqual(TEXT("one cell of advance coverage"), Seen.Contains(Cell), D <= DrawCm + CellCm);
					if (D <= CellCm) TestTrue(TEXT("foreground on arrival"), Ready(Cell));
					if (D <= DrawCm && !Ready(Cell)) ++Remaining;
				}
			TestEqual(TEXT("reports the exact visible backlog"), Pending, Remaining);
			for (int32 I = 0; I < 32; ++I)
			{
				const int32 Start = Resident.Num();
				Window.Fill(FVector2D(1., 0.), true, Ready, Build, [] { return false; });
				TestTrue(TEXT("at most eight background builds"), Resident.Num() - Start <= 8);
			}
			TestTrue(TEXT("coverage completes"), Resident.Includes(Seen));
			TestTrue(TEXT("cache stays local after travelling"), Resident.Num() < 256);
		}
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassTraversalTest, "Dink.Art.Landscape.GrassTraversal", DINK_TEST_FLAGS)
bool FDinkGrassTraversalTest::RunTest(const FString&)
{
	constexpr double Cell = 800., Draw = 5400.;
	TSet<FIntPoint> Resident;
	auto Ready = [&](FIntPoint Key) { return Resident.Contains(Key); };
	auto Build = [&](FIntPoint Key) { Resident.Add(Key); };
	const FVector2D East(1., 0.);
	const FDinkGrassWindow Door(FVector2D::ZeroVector, Cell, Draw);
	Door.Fill(East, false, Ready, Build, [] { return true; });
	TestEqual(TEXT("door prefetch obeys a spent budget"), Resident.Num(), 1);
	for (int32 Frame = 0; Frame < 32; ++Frame)
		Door.Fill(East, false, Ready, Build, [] { return false; });
	// Even with plenty of CPU time, crossing a cell edge must not push
	// several new speculative batches onto the render thread together.
	const int32 Before = Resident.Num();
	const FDinkGrassWindow Leading(FVector2D::ZeroVector, Cell, Draw, East * Cell);
	Leading.Fill(East, true, Ready, Build, [] { return false; });
	TestEqual(TEXT("one speculative batch while running"), Resident.Num() - Before, 1);
	// Move 12 m/s at 30 Hz, then strafe back while still looking east. One new cell
	// per frame is enough to stay ahead of the draw distance on this traversal.
	for (int32 Frame = 0; Frame < 400; ++Frame)
	{
		const int32 Step = FMath::Min(Frame, 400 - Frame);
		const FVector2D Velocity = East * (Frame < 200 ? 1200. : -1200.);
		const FDinkGrassWindow Window(East * (40. * Step), Cell, Draw, Velocity);
		for (auto It = Resident.CreateIterator(); It; ++It)
			if (!Window.Keep(*It)) It.RemoveCurrent();
		const bool bCrossing = Frame % 60 == 0;
		const int32 Pending = Window.Fill(East, true, Ready, [&](FIntPoint K)
		{
			TestFalse(TEXT("walking never first builds a cell in draw range"), Window.InDrawRange(K));
			TestFalse(TEXT("no advance work on a busy crossing"), bCrossing);
			Build(K);
		}, [] { return true; }, bCrossing);
		TestEqual(TEXT("no holes during travel or reversal"), Pending, 0);
		if (Frame == 180)
		{
			TestTrue(TEXT("extra cell ahead of movement"), Ready(FIntPoint(16, 0)));
			TestFalse(TEXT("old area released"), Ready(FIntPoint(-1, 0)));
		}
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassFootprintTest, "Dink.Art.Landscape.GrassFootprints", DINK_TEST_FLAGS)
bool FDinkGrassFootprintTest::RunTest(const FString&)
{
	const FBox2D Boxes[] = {
		FBox2D(FVector2D(-1600., -800.), FVector2D(0., 800.)),
		FBox2D(FVector2D(-0.01, -799.), FVector2D(450., 1750.)),
		FBox2D(FVector2D(800., 0.), FVector2D(800., 0.)),
	};
	TMap<FIntPoint, TArray<int32>> Bins;
	for (int32 I = 0; I < int32(UE_ARRAY_COUNT(Boxes)); ++I)
		FDinkGrassWindow::IndexBounds(Bins, 800., Boxes[I], I);
	for (int32 Y = -4; Y <= 4; ++Y)
		for (int32 X = -4; X <= 4; ++X)
		{
			const FVector2D Min(800. * X, 800. * Y);
			const FBox2D Cell(Min, Min + FVector2D(800.));
			TArray<int32> Expected;
			for (int32 I = 0; I < int32(UE_ARRAY_COUNT(Boxes)); ++I)
				if (Boxes[I].Intersect(Cell)) Expected.Add(I);
			TestTrue(TEXT("same candidates and order as full scan"), Bins.FindRef(FIntPoint(X, Y)) == Expected);
		}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassCoverageMaskTest, "Dink.Art.Landscape.GrassCoverIndex", DINK_TEST_FLAGS)
bool FDinkGrassCoverageMaskTest::RunTest(const FString&)
{
	// A skewed screen spanning negative and positive cells, with partial edge blocks.
	constexpr int32 W = 23, H = 17;
	constexpr double Size = 800.;
	auto Project = [](double X, double Y)
	{
		return FVector2D(-3500. + 11. * X + .002 * X * Y, 2060. - 11. * Y + .08 * X);
	};
	auto Cell = [](FVector2D P) { return FIntPoint(FMath::FloorToInt32(P.X / Size), FMath::FloorToInt32(P.Y / Size)); };
	TArray<uint8> Mask;
	Mask.Init(255, W * H);
	FDinkGrassCoverIndex Index;
	Index.AddMask(Size, Mask, W, H, .5f, Project);
	TestTrue(TEXT("uniform meadow needs no edge probes"), Index.Edge.IsEmpty());
	Mask.Init(0, W * H);
	Index = {};
	Index.AddMask(Size, Mask, W, H, .5f, Project);
	TestTrue(TEXT("bare screen builds no meadow"), Index.Meadow.IsEmpty());
	for (int32 Y = 0; Y < H; ++Y)
		for (int32 X = 0; X < W; ++X)
			Mask[Y * W + X] = X < 8 || (X == W - 1 && Y == H - 1) ? 255 : X == 12 ? 64 : 0;
	Index = {};
	Index.AddMask(Size, Mask, W, H, .5f, Project);
	for (int32 Y = 0; Y <= 400; Y += 2)
		for (int32 X = 0; X <= 600; X += 2)
		{
			const double U = FMath::Clamp(X * W / 600. - .5, 0., double(W - 1));
			const double V = FMath::Clamp(Y * H / 400. - .5, 0., double(H - 1));
			const int32 I = int32(U), J = int32(V);
			auto Row = [&](int32 K)
			{
				return FMath::Lerp(double(Mask[K * W + I]), double(Mask[K * W + FMath::Min(I + 1, W - 1)]), U - I);
			};
			const double Cover = FMath::Lerp(Row(J), Row(FMath::Min(J + 1, H - 1)), V - J) / 255.;
			const FVector2D P = Project(X, Y);
			if (Cover > .25 && !Index.Meadow.Contains(Cell(P))) return TestTrue(TEXT("all jittered turf is represented"), false);
			if (Cover >= .5) continue;
			for (const double D : {-160., -80., 80., 160.})
				for (const FVector2D Offset : {FVector2D(D, 0.), FVector2D(0., D)})
				{
					const FVector2D Query = P + Offset;
					const FIntPoint Key = Cell(Query);
					const FVector2D Local = Query - FVector2D(Key.X * Size, Key.Y * Size);
					if (!Index.NeedsProbe(Index.Edge.FindRef(Key), Local, Size))
						return TestTrue(TEXT("all eight edge probes are represented"), false);
				}
		}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassProjectionTest, "Dink.Art.Landscape.GrassProjection", DINK_TEST_FLAGS)
bool FDinkGrassProjectionTest::RunTest(const FString&)
{
	FDinkGrassProjection Projection;
	FDinkScreenCorners C;
	double X, Y;
	Projection.Init(C);
	TestFalse(TEXT("degenerate falls back"), Projection.Sample(FVector2D::ZeroVector, X, Y));
	C.NW = FVector2D(-1845., -4074.);
	C.NE = C.NW + FVector2D(65., 3.);
	C.SW = C.NW + FVector2D(-2., 46.);
	for (const FVector2D Twist : {FVector2D::ZeroVector, FVector2D(6., -5.), FVector2D(-4., 8.)})
	{
		C.SE = C.NE + C.SW - C.NW + Twist;
		Projection.Init(C);
		for (int32 J = 1; J < 400; J += 3)
			for (int32 I = 1; I < 600; I += 3)
			{
				const auto At = FVector2D(DinkLayout::MapPixelToUnreal(C, I + .125, J + .375));
				if (!Projection.Sample(At, X, Y) || FMath::Abs(X - I - .125) > 1.e-7 || FMath::Abs(Y - J - .375) > 1.e-7)
					return TestTrue(TEXT("inverse matches original unrounded pixel on skewed screen"), false);
			}
		for (const auto Corner : {C.NW, C.NE, C.SW, C.SE})
			TestFalse(TEXT("exact boundaries use layout solver"), Projection.Sample(Corner * DinkLayout::CentimetresPerMetre, X, Y));
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassLeadTest, "Dink.Art.Landscape.GrassAhead", DINK_TEST_FLAGS)
bool FDinkGrassLeadTest::RunTest(const FString&)
{
	constexpr double Cell = 800., Draw = 5400.;
	const FVector2D Eye(-150., 200.);
	for (const FVector2D Speed : {FVector2D(600., 0.), FVector2D(0., -600.), FVector2D(-1400., 1400.)})
	{
		const FDinkGrassWindow Previous(Eye, Cell, Draw, Speed, false);
		const FDinkGrassWindow Window(Eye, Cell, Draw, Speed);
		TSet<FIntPoint> Old, All;
		Previous.Visit([&](FIntPoint Key, double) { Old.Add(Key); });
		Window.Visit([&](FIntPoint Key, double)
		{
			All.Add(Key);
			TestTrue(TEXT("extended requests retained"), Window.Keep(Key));
			TestEqual(TEXT("only extra requests count"), Window.BeyondOldLead(Key), !Old.Contains(Key));
		});
		TestTrue(TEXT("never subtracts the previous coverage"), All.Includes(Old));
		TestTrue(TEXT("bounded directional patch"), All.Num() > Old.Num() && All.Num() <= Old.Num() + 168);
		const auto Direction = Speed.GetSafeNormal();
		const auto Point = Eye + Direction * 8500.;
		const FIntPoint Target(FMath::FloorToInt32(Point.X / Cell), FMath::FloorToInt32(Point.Y / Cell));
		TestTrue(TEXT("85 metres down the path"), All.Contains(Target));
		const FVector2D Far = Eye + Direction * 10100.;
		const FIntPoint FarKey(FMath::FloorToInt32(Far.X / Cell), FMath::FloorToInt32(Far.Y / Cell));
		TestTrue(TEXT("101 m ahead, beyond both previous regions"), All.Contains(FarKey) &&
			Window.BeyondOldLead(FarKey) && Window.BeyondFirstPatch(FarKey));
		TestFalse(TEXT("the previous leading edge is not counted twice"), Window.BeyondFirstPatch(Target));
		const FVector2D Horizon = Eye + Direction * 11700.;
		const FIntPoint Last(FMath::FloorToInt32(Horizon.X / Cell), FMath::FloorToInt32(Horizon.Y / Cell));
		TestTrue(TEXT("117 m ahead, beyond the seven-second patch"), All.Contains(Last) &&
			Window.BeyondOldLead(Last) && Window.BeyondFirstPatch(Last) && Window.BeyondSecondPatch(Last));
		TestFalse(TEXT("the seven-second patch is excluded"), Window.BeyondSecondPatch(FarKey));
		const FVector2D Tip = Eye + Direction * 13300.;
		const FIntPoint Beyond(FMath::FloorToInt32(Tip.X / Cell), FMath::FloorToInt32(Tip.Y / Cell));
		TestTrue(TEXT("133 m ahead, beyond the ten-second patch"), All.Contains(Beyond) &&
			Window.BeyondOldLead(Beyond) && Window.BeyondFirstPatch(Beyond) &&
			Window.BeyondSecondPatch(Beyond) && Window.BeyondThirdPatch(Beyond));
		TestFalse(TEXT("117 m is inside the previous patch"), Window.BeyondThirdPatch(Last));
		const FVector2D End = Eye + Direction * 14900.;
		const FIntPoint Next(FMath::FloorToInt32(End.X / Cell), FMath::FloorToInt32(End.Y / Cell));
		TestTrue(TEXT("149 m ahead, beyond all four earlier patches"), All.Contains(Next) &&
			Window.BeyondOldLead(Next) && Window.BeyondFirstPatch(Next) && Window.BeyondSecondPatch(Next) &&
			Window.BeyondThirdPatch(Next) && Window.BeyondFourthPatch(Next));
		TestFalse(TEXT("133 m is inside the thirteen-second patch"), Window.BeyondFourthPatch(Beyond));
		TestFalse(TEXT("149 m is inside the sixteen-second patch"), Window.BeyondFifthPatch(Next));
		for (double Distance : {16500., 18100.})
		{
			const auto Probe = Eye + Direction * Distance;
			const FIntPoint Key(FMath::FloorToInt32(Probe.X / Cell), FMath::FloorToInt32(Probe.Y / Cell));
			TestTrue(TEXT("both new discs register beyond the prior lead"), All.Contains(Key) &&
				Window.BeyondOldLead(Key) && Window.BeyondFirstPatch(Key) && Window.BeyondSecondPatch(Key) &&
				Window.BeyondThirdPatch(Key) && Window.BeyondFourthPatch(Key) && Window.BeyondFifthPatch(Key));
			TestFalse(TEXT("exclude both old patches from new count"), Window.BeyondTwentyTwoSeconds(Key));
		}
		for (double Distance : {19700., 21300.})
		{
			const auto Probe = Eye + Direction * Distance;
			const FIntPoint Key(FMath::FloorToInt32(Probe.X / Cell), FMath::FloorToInt32(Probe.Y / Cell));
			TestTrue(TEXT("prepare the path beyond 182 m"), All.Contains(Key) && Window.BeyondTwentyTwoSeconds(Key));
			TestFalse(TEXT("exclude the prior 28 second lead"), Window.BeyondTwentyEightSeconds(Key));
		}
		for (double Distance : {22900., 24500.})
		{
			const auto Probe = Eye + Direction * Distance;
			const FIntPoint Key(FMath::FloorToInt32(Probe.X / Cell), FMath::FloorToInt32(Probe.Y / Cell));
			TestTrue(TEXT("prepare the path beyond 214 m"), All.Contains(Key) && Window.BeyondTwentyEightSeconds(Key));
			const FDinkGrassWindow Reverse(Eye, Cell, Draw, -Speed);
			TestFalse(TEXT("turn cancels long prediction"), Reverse.BeyondOldLead(Key));
		}
		TestTrue(TEXT("texture lead limited to twenty-three cells"), FDinkGrassWindow::Lead(Speed, Cell).Size() <= 18400.001);
		TestTrue(TEXT("slower travel follows actual velocity"),
			FDinkGrassWindow::Lead(Direction * 300., Cell).Equals(Direction * 10200., .001));
		const FDinkGrassWindow Turn(Eye, Cell, Draw, -Speed);
		TestFalse(TEXT("do not predict down the old path after turning"), Turn.BeyondOldLead(FarKey));
		TSet<FIntPoint> Built;
		for (int32 I = 0; I < All.Num(); ++I)
		{
			const int32 Pending = Window.Fill(-Direction, true, [&](FIntPoint K) { return Built.Contains(K); },
				[&](FIntPoint K)
				{
					if (Window.BeyondOldLead(K)) TestTrue(TEXT("nearer buffer complete before extending"), Built.Includes(Old));
					Built.Add(K);
				}, [] { return false; });
			TestTrue(TEXT("visible count stays nonnegative"), Pending >= 0);
		}
		TestTrue(TEXT("all predicted cells fill"), Built.Includes(All));
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkDetailFadeTest, "Dink.Art.Landscape.DetailFade", DINK_TEST_FLAGS)
bool FDinkDetailFadeTest::RunTest(const FString&)
{
	const FDinkDetailFade Fade(5400.f);
	TestEqual(TEXT("fully faded turf keeps a metre of slack"), FDinkDetailFade::TurfCullCm(4600, 1, 3700), 3800.f);
	TestEqual(TEXT("partly faded turf retains the original range"), FDinkDetailFade::TurfCullCm(4600, .99f, 3700), 4600.f);
	TestEqual(TEXT("invalid fade distance retains coverage"), FDinkDetailFade::TurfCullCm(4600, 1, -1), 4600.f);
	TestEqual(TEXT("longer fades never widen a batch"), FDinkDetailFade::TurfCullCm(4600, 1, 5300), 4600.f);
	TestTrue(TEXT("staggered thinning finishes before culling"), Fade.ShaderStartCm() < Fade.EndCm && Fade.EndCm < 5400.f);
	float Previous = 1.f;
	for (int32 I = 4300; I <= 5500; I += 20)
	{
		const float Scale = Fade.Scale(double(I) * I);
		TestTrue(TEXT("continuous decrease without degenerate transforms"),
			Scale > 0.f && Scale <= Previous && Previous - Scale <= .04f);
		Previous = Scale;
	}
	TestTrue(TEXT("distant accent reduced before cutoff"), Previous <= .0011f);
	TestEqual(TEXT("full size restored coming back"), Fade.Scale(4400. * 4400.), 1.f);
	const FDinkGrassWindow Window(FVector2D::ZeroVector, 800., 5400., FVector2D(600., 0.));
	int32 Built = 0;
	Window.Fill(FVector2D(1., 0.), true, [](FIntPoint) { return false; },
		[&](FIntPoint Key)
		{
			++Built;
			TestTrue(TEXT("only visible requests during crossing"), Window.InDrawRange(Key));
		}, [] { return false; }, true);
	TestTrue(TEXT("missing foreground still wins on a crossing"), Built > 0);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassWarmupTest, "Dink.Art.Landscape.GrassWarmup", DINK_TEST_FLAGS)
bool FDinkGrassWarmupTest::RunTest(const FString&)
{
	FDinkGrassWarmup Warmup;
	const auto All = [](FIntPoint) { return true; };
	Warmup.AddScreen(FVector2D(800., 800.), 0, 800., 5400.);
	TestTrue(TEXT("no fitted props need no extra batches"), Warmup.Select(40, All).IsEmpty());
	Warmup.AddScreen(FVector2D(-2400., -800.), 5, 800., 5400.);
	Warmup.AddScreen(FVector2D(800., -800.), 5, 800., 5400.);
	Warmup.AddScreen(FVector2D(20000., -800.), 8, 800., 5400.);
	const auto Picks = Warmup.Select(1, All);
	const FIntPoint Shared(-2, -2);
	TestTrue(TEXT("prefer the shared border over an isolated screen"), Picks.Num() == 1 && Picks[0] == Shared);
	const auto Rest = Warmup.Select(40, [&](FIntPoint Key) { return Key != Shared; });
	TestEqual(TEXT("limited startup work"), Rest.Num(), 40);
	TestFalse(TEXT("exclude traced and unplantable groups"), Rest.Contains(Shared));
	for (FIntPoint Key : Rest) TestEqual(TEXT("group origin"), Key, FDinkGrassBatch::Origin(Key));
	TestTrue(TEXT("consistent selection with ties"), Rest == Warmup.Select(40, [&](FIntPoint Key) { return Key != Shared; }));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkArrivalBudgetTest, "Dink.Art.Landscape.ArrivalBudget", DINK_TEST_FLAGS)
bool FDinkArrivalBudgetTest::RunTest(const FString&)
{
	using Window = FDinkGrassWindow;
	TestEqual(TEXT("small geometry set leaves half the pool free"), FDinkTravelGpuBudget::GeometryPoolMB(64ull << 20), 128);
	TestEqual(TEXT("larger maps retain the engine budget"), FDinkTravelGpuBudget::GeometryPoolMB((64ull << 20) + 1), 512);
	TestEqual(TEXT("ordinary forward publication"), Window::AdvanceLimit(.017, 4, 12), 1);
	TestEqual(TEXT("GPU wait at 35 fps"), Window::AdvanceLimit(.028, 6, 15, 24), 2);
	TestEqual(TEXT("two ready groups at 35 fps"), Window::AdvanceLimit(.028, 6, 22), 2);
	TestEqual(TEXT("keep time for gameplay at 35 fps"), Window::AdvanceLimit(.028, 10, 22), 1);
	TestEqual(TEXT("catch up between slow draws"), Window::AdvanceLimit(.033, 6, 26), 2);
	TestEqual(TEXT("4K bank with an idle render thread"), Window::AdvanceLimit(.044, 4, 15, 42), 3);
	TestEqual(TEXT("paced low frame rate with spare time"), Window::AdvanceLimit(.044, 6, 9, 26), 3);
	TestEqual(TEXT("paced low frame rate with active gameplay"), Window::AdvanceLimit(.044, 10, 9, 26), 2);
	TestEqual(TEXT("moderate GPU wait"), Window::AdvanceLimit(.034, 4, 15, 28), 2);
	TestEqual(TEXT("stale GPU timing on a fast frame"), Window::AdvanceLimit(.017, 4, 15, 42), 1);
	TestEqual(TEXT("gameplay still has priority over GPU backlog"), Window::AdvanceLimit(.044, 12, 15, 42), 1);
	TestEqual(TEXT("no speculative burst after a hitch"), Window::AdvanceLimit(.35, 6, 330), 3);
	TestEqual(TEXT("leave a busy game thread alone"), Window::AdvanceLimit(.05, 13, 26), 1);
	TestEqual(TEXT("busy game with sustained render delay"), Window::AdvanceLimit(.049, 16, 39, 25), 2);
	TestEqual(TEXT("large GPU time alone does not excuse busy gameplay"), Window::AdvanceLimit(.049, 16, 31, 50), 1);
	TestEqual(TEXT("never increase after a gameplay hitch"), Window::AdvanceLimit(.059, 24, 51), 1);
	TestEqual(TEXT("no increase after a game thread hitch"), Window::AdvanceLimit(.05, 4, 12), 1);
	TestEqual(TEXT("retain departures during a cold fill"), Window::RetireLimit(140, true), 0);
	TestEqual(TEXT("spread ordinary retirement"), Window::RetireLimit(140, false), 2);
	TestEqual(TEXT("cap growth during rapid cuts"), Window::RetireLimit(216, true), 8);
	TestEqual(TEXT("ready groups at low render rate"), Window::ArrivalLimit(161, .061, 7, 47), 12);
	TestEqual(TEXT("alternate slow and very slow arrival frames"), Window::ArrivalLimit(198, .039, 13, 37), 10);
	TestEqual(TEXT("medium arrival still respects residency"), Window::ArrivalLimit(214, .044, 10, 37), 9);
	TestEqual(TEXT("ordinary frame count unchanged"), Window::ArrivalLimit(161, .033, 7, 47), 8);
	TestEqual(TEXT("no catch-up after game stall"), Window::ArrivalLimit(161, .061, 14, 47), 8);
	TestEqual(TEXT("require renderer pressure"), Window::ArrivalLimit(161, .061, 7, 14), 8);
	TestEqual(TEXT("leave room for the retirement threshold"), Window::ArrivalLimit(213, .061, 7, 47), 10);
	TestEqual(TEXT("no net growth during retirement"), Window::ArrivalLimit(216, .061, 7, 47), 8);
	TestEqual(TEXT("responsive arrival uses headroom"), Window::IdleAllowance(3, 1, 30, .016, 6, 5), 3.f);
	TestEqual(TEXT("render-bound arrival uses spare time"), Window::IdleAllowance(3, 1, 30, .04, 8, 32), 3.f);
	TestEqual(TEXT("leave one millisecond before renderer"), Window::IdleAllowance(3, 1, 30, .02, 10, 12), 1.f);
	TestEqual(TEXT("cap at sixteen milliseconds"), Window::IdleAllowance(3, 1, 30, .04, 15, 32), 1.f);
	TestEqual(TEXT("no extra work on a busy game thread"), Window::IdleAllowance(3, 1, 30, .04, 18, 32), 0.f);
	TestEqual(TEXT("never pay extra for speculation on a slow frame"), Window::IdleAllowance(3, 1, 0, .04, 8, 32), 0.f);
	TestEqual(TEXT("smooth stationary buffer fill"), Window::IdleAllowance(3, 1, 0, .016, 8, 8), 1.f);
	TestEqual(TEXT("honour disabled boost"), Window::IdleAllowance(3, 0, 30, .04, 8, 32), 0.f);

	// Replay the woodland backlog. Five groups fit before the first
	// deadline, followed by four frames of completed worker results.
	const Window Landing(FVector2D(600., 300.), 800., 5400.);
	TSet<FIntPoint> Missing;
	Landing.Visit([&](FIntPoint Cell, double)
	{
		if (Landing.InDrawRange(Cell) && Missing.Num() < 49) Missing.Add(FDinkGrassBatch::Origin(Cell));
	});
	TestEqual(TEXT("woodland arrival groups"), Missing.Num(), 49);
	int32 Pending = 0;
	for (int32 Frame = 0; Frame < 5; ++Frame)
	{
		int32 Built = 0;
		const int32 Limit = Frame ? Window::ArrivalLimit(205 - Missing.Num(), .067, 7, 55) : 8;
		Pending = Landing.Fill(FVector2D(1., 0.), false,
			[&](FIntPoint Cell) { return !Missing.Contains(FDinkGrassBatch::Origin(Cell)); },
			[&](FIntPoint Cell) { Missing.Remove(FDinkGrassBatch::Origin(Cell)); ++Built; },
			[&] { return !Frame && Built >= 5; }, true, true, nullptr, [](FIntPoint) { return true; }, 1, Limit);
		TestTrue(TEXT("respect the frame count limit"), Built <= Limit);
		if (!Frame) TestEqual(TEXT("time deadline still wins"), Built, 5);
	}
	TestEqual(TEXT("all visible cells ready before the first step"), Pending, 0);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassBatchTest, "Dink.Art.Landscape.GrassBatches", DINK_TEST_FLAGS)
bool FDinkGrassBatchTest::RunTest(const FString&)
{
	using Batch = FDinkGrassBatch;
	constexpr double Size = 800., Draw = 5400.;
	for (int32 Y = -5; Y <= 5; ++Y)
		for (int32 X = -5; X <= 5; ++X)
		{
			const FIntPoint Key(X, Y);
			const FIntPoint Origin = Batch::Origin(Key);
			TestEqual(TEXT("planting coordinate survives batching"), Batch::Child(Origin, (X & 1) + 2 * (Y & 1)), Key);
			TestTrue(TEXT("child centre inside batch"), Batch::Bounds(Origin, Size, true).IsInside(
				FVector2D((X + .5) * Size, (Y + .5) * Size)));
		}

	const FIntPoint Near(0, 0);
	TestTrue(TEXT("shadow includes far child"), Batch::CastsShadow(Near, Size, true, FVector2D(2100., 1200.), Size));
	TestFalse(TEXT("ungrouped shadow uses only one centre"), Batch::CastsShadow(Near, Size, false, FVector2D(2100., 1200.), Size));

	TSet<FIntPoint> Resident;
	auto Ready = [&](FIntPoint Key) { return Resident.Contains(Batch::Origin(Key)); };
	// A batch can cover several requests on opposite sides of the deadline.
	// Count missing planting cells, including those behind the camera.
	for (int32 Frame = 0; Frame < 370; ++Frame)
	{
		const double Step = 40. * FMath::Min(Frame - 80, 360 - Frame);
		const FVector2D Eye(FMath::Max(0., Step), -200.);
		const FVector2D Travel(Frame < 80 ? 0. : Frame < 220 ? 1200. : -1200., 0.);
		const FDinkGrassWindow Window(Eye, Size, Draw, Travel);
		for (auto It = Resident.CreateIterator(); It; ++It)
			if (!Window.Keep(*It, true)) It.RemoveCurrent();
		const int32 Pending = Window.Fill(FVector2D(1.,0.), true, Ready, [&](FIntPoint Key)
		{
			TestFalse(TEXT("no second registration for another child"), Ready(Key));
			if (Frame >= 80) TestFalse(TEXT("ready before entering range"), Window.InDrawRange(Key));
			Resident.Add(Batch::Origin(Key));
		}, [] { return true; }, Frame == 151 || Frame == 249, true);
		int32 Missing = 0;
		Window.Visit([&](FIntPoint Key, double D) { Missing += D <= Draw * Draw && !Ready(Key); });
		TestEqual(TEXT("exact grouped backlog"), Pending, Missing);
		if (Frame >= 80) TestEqual(TEXT("coverage on approach and reversal"), Pending, 0);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassReturnTest, "Dink.Art.Landscape.GrassReturn", DINK_TEST_FLAGS)
bool FDinkGrassReturnTest::RunTest(const FString&)
{
	FDinkGrassReturn History;
	const auto Field = FDinkGrassBatch::Bounds(FIntPoint(-2, -2), 800., true);
	const auto Shore = FDinkGrassBatch::Bounds(FIntPoint(40, 2), 800., true);
	History.Follow(FVector(Field.GetCenter(), 100.), 800., 1.);
	History.Follow(FVector(Field.GetCenter(), 100.) + FVector(50.,0.,0.), 800., 2.);
	TestFalse(TEXT("normal motion does not pin the starting field"), History.Previous.IsSet());
	TestTrue(TEXT("short stay keeps exterior textures warm"), History.WarmView(3., true) != nullptr);
	TestNull(TEXT("indoor request expires"), History.WarmView(5., true));
	History.Follow(FVector(Shore.GetCenter(), 50.), 800., 3.);
	TestTrue(TEXT("departure textures requested on a quick cut"), History.WarmView(3., false) != nullptr);
	TestNull(TEXT("cut does not extend previous visit"), History.WarmView(5., false));
	TestTrue(TEXT("teleport retains departure"), History.Contains(Field, 7000.));
	History.Follow(FVector(Field.GetCenter(), 100.), 800., 6.);
	TestTrue(TEXT("return retains shore"), History.Contains(Shore, 7000.));
	TestFalse(TEXT("only one previous area"), History.Contains(Field, 7000.));
	History.Follow(FVector(-90000., 70000., 0.), 800., 7.);
	TestFalse(TEXT("third location releases older shore"), History.Contains(Shore, 7000.));
	TestTrue(TEXT("most recent field retained"), History.Contains(Field, 7000.));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkGrassQueueTest, "Dink.Art.Landscape.GrassQueue", DINK_TEST_FLAGS)
bool FDinkGrassQueueTest::RunTest(const FString&)
{
	const FIntPoint Near(0, 0), Busy(2, 0), Done(4, 0), Far(16, 0);
	const FDinkGrassWindow Window(FVector2D::ZeroVector, 800., 5400., FVector2D(600., 0.));
	TSet<FIntPoint> Missing{Near, Busy, Busy + FIntPoint(1, 0), Done, Far};
	TArray<FIntPoint> Published, Queue;
	auto Ready = [&](FIntPoint Key) { return !Missing.Contains(Key); };
	auto Collect = [&](TConstArrayView<FIntPoint> Keys)
	{
		Queue.Reset();
		Queue.Append(Keys.GetData(), Keys.Num());
	};
	auto Build = [&](FIntPoint Key)
	{
		const auto Origin = FDinkGrassBatch::Origin(Key);
		Published.Add(Origin);
		for (int32 N = 0; N < 4; ++N) Missing.Remove(FDinkGrassBatch::Child(Origin, N));
	};
	// Never leave the mandatory foreground empty. The closer visible job
	// is still busy, but another one can register on this frame.
	int32 BusyPolls = 0;
	const int32 Pending = Window.Fill(FVector2D(1., 0.), true, Ready, Build, [] { return false; },
		false, true, Collect, [&](FIntPoint Key)
		{
			if (Key == Busy) ++BusyPolls;
			return Key == Done;
		});
	TestEqual(TEXT("unfinished siblings share one readiness check"), BusyPolls, 1);
	TestEqual(TEXT("one request per missing group"), Queue.Num(), 4);
	// A short leg can end before the outer edges fill. The near buffer
	// outranks every distant job, then the central strip outranks the sides.
	const FIntPoint Buffer(8, 0), Side(10, 2), Centre(28, 0), Edge(12, -1);
	const TSet<FIntPoint> Sparse{Buffer, Side, Centre, Edge};
	TArray<FIntPoint> Order;
	Window.Fill(FVector2D(1., 0.), false, [&](FIntPoint Key) { return !Sparse.Contains(Key); },
		[](FIntPoint) {}, [] { return false; }, false, true,
		[&](TConstArrayView<FIntPoint> Keys) { Order.Append(Keys.GetData(), Keys.Num()); });
	TestTrue(TEXT("short walk priority"), Order == TArray<FIntPoint>{Buffer, Centre, Side, FDinkGrassBatch::Origin(Edge)});
	TestTrue(TEXT("foreground gets priority"), !Queue.IsEmpty() && Queue[0] == Near);
	TestTrue(TEXT("foreground and completed group installed"), Published == TArray<FIntPoint>{Near, Done});
	TestEqual(TEXT("unpublished siblings count individually"), Pending, 2);
	Published.Reset();
	const FDinkGrassWindow Turn(FVector2D::ZeroVector, 800., 5400., FVector2D(-600., 0.));
	Turn.Fill(FVector2D(-1., 0.), true, Ready, Build, [] { return false; }, false, true, Collect,
		[&](FIntPoint Key) { return Key == Far; });
	TestFalse(TEXT("stale work leaves queue on reversal"), Queue.Contains(Far));
	TestTrue(TEXT("obsolete completion is ignored"), Published.IsEmpty());
	const int32 Rest = Turn.Fill(FVector2D(-1., 0.), true, Ready, Build, [] { return true; },
		true, true, Collect, [](FIntPoint) { return true; });
	TestEqual(TEXT("completion on a crossing clears backlog"), Rest, 0);
	TestTrue(TEXT("only the previously busy group registered"), Published == TArray<FIntPoint>{Busy});
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkOriginLookupTest, "Dink.Perf.ScreenEntry.OriginLookup", DINK_TEST_FLAGS)
bool FDinkOriginLookupTest::RunTest(const FString&)
{
	UGameInstance* GI = NewObject<UGameInstance>(GEngine);
	GI->InitializeStandalone();
	UWorld* World = GI->GetWorld();
	if (!TestNotNull(TEXT("standalone world"), World)) return false;
	ON_SCOPE_EXIT
	{
		GI->Shutdown();
		GEngine->DestroyWorldContext(World);
		World->DestroyWorld(false);
	};
	auto* Index = UDinkScreenIndexSubsystem::Get(World);
	if (!TestNotNull(TEXT("origin index"), Index)) return false;
	TMap<int32, AActor*> Actors;
	auto Collect = [&](int32 Screen)
	{
		Actors.Reset();
		Index->CollectOrigins(Screen, Actors);
	};
	Collect(437);
	auto* A = World->SpawnActor<ADinkPlaceholderActor>();
	if (!TestNotNull(TEXT("imported placement"), A)) return false;
	A->Origin->OriginId = FDinkOriginId(437, 1);
	Collect(437);
	TestTrue(TEXT("new import after an empty lookup"), Actors.FindRef(1) == A);
	A->Origin->OriginId = FDinkOriginId();
	Collect(437);
	TestTrue(TEXT("carried sprite relinquishes its script key"), Actors.IsEmpty());
	auto* B = World->SpawnActor<AActor>();
	if (!TestNotNull(TEXT("custom placement"), B)) return false;
	auto* Custom = NewObject<UDinkOriginComponent>(B);
	Custom->OriginId = FDinkOriginId(469, 2);
	B->AddInstanceComponent(Custom);
	Custom->RegisterComponent();
	Collect(469);
	TestTrue(TEXT("attached origin on an ordinary actor"), Actors.FindRef(2) == B);
	Custom->OriginId = FDinkOriginId(437, 3);
	Collect(437);
	TestTrue(TEXT("live key after an origin change"), Actors.FindRef(3) == B);
	Custom->DestroyComponent();
	Collect(437);
	TestTrue(TEXT("removed origin dropped"), Actors.IsEmpty());
	return true;
}
