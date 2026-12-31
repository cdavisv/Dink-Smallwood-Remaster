// Landforms: the world heightfield of Scripts/export_landforms.py laid under the greybox (see DinkLandforms.h).

#include "DinkLandforms.h"
#include "DinkCollision.h"
#include "DinkChasm.h"
#include "DinkEnvironmentSubsystem.h"
#include "DinkWorldLifeSubsystem.h"
#include "DinkWeather.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Misc/App.h"
#include "DinkCoreModule.h"
#include "DinkPlayerBlockers.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Greybox/DinkWarpComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/ShapeComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformTime.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Materials/Material.h"
#include "LocalVertexFactory.h"
#include "PSOPrecache.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/Texture.h"
#include "CoreGlobals.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "ProceduralMeshComponent.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

static TAutoConsoleVariable<int32> CVarDinkLandforms(TEXT("dink.Landforms"), 1,
	TEXT("Landforms (world heightfield, Content/Dink/Data/Environment/landforms.json): 1 on, 0 off (flat 1997 ground sheets). ")
	TEXT("Read at play start (or -DinkLandforms=0 on the command line); switching it during play is a review tool."));
static TAutoConsoleVariable<int32> CVarDinkFieldSurface(TEXT("dink.FieldSurface"), 1,
	TEXT("Use the shared terrain and shoreline on the Stonebrook stream and pond instead of the fitted tiles. Read on build."));
static TAutoConsoleVariable<float> CVarDinkLandformsRadius(TEXT("dink.LandformsRadius"), 16000.f,
	TEXT("Ground draw radius in cm when dink.PreloadScenery=0."));

const FName DinkLandforms::Tag(TEXT("DinkLandforms"));
const FName DinkLandforms::LiftedTag(TEXT("DinkLandformsLifted"));
const FName DinkLandforms::FlatTag(TEXT("DinkLandformsFlat"));

namespace
{
	/** The importer's water surface over a water fill (DinkGreyboxAssets.h WaterSurfaceHeightM). */
	constexpr double WaterSurfaceCm = DinkWeather::ShoreZ;
	constexpr double CellCm = 5000.0;
	/** Mesh step in map pixels: near screens (around the player) and far ones. */
	constexpr int32 NearStepPx = 5;
	constexpr int32 FarStepPx = 10;

	float CatmullRom(float P0, float P1, float P2, float P3, float T)
	{
		const float T2 = T * T, T3 = T2 * T;
		return 0.5f * ((2.f * P1) + (-P0 + P2) * T + (2.f * P0 - 5.f * P1 + 4.f * P2 - P3) * T2 + (-P0 + 3.f * P1 - 3.f * P2 + P3) * T3);
	}

	bool IsShoreWater(const UMaterialInterface* Material)
	{
		const UMaterial* Base = Material ? Material->GetMaterial() : nullptr;
		return Base && Base->GetName() == TEXT("M_Env_WaterShore");
	}

	void MakeMovable(AActor* Actor)
	{
		TArray<USceneComponent*> Components;
		Actor->GetComponents<USceneComponent>(Components);
		for (USceneComponent* C : Components)
		{
			if (C->Mobility != EComponentMobility::Movable) C->SetMobility(EComponentMobility::Movable);
		}
	}
}

FString DinkLandforms::HolesPath()
{
	return FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/landform_holes.json");
}

bool FDinkLandformsHole::Contains(double MapX, double MapY) const
{
	if (PolygonPx.Num() < 3 || !BoundsPx.IsInside(FVector2D(MapX, MapY))) return false;
	// even-odd rule
	bool bIn = false;
	for (int32 I = 0, J = PolygonPx.Num() - 1; I < PolygonPx.Num(); J = I++)
	{
		const FVector2D& A = PolygonPx[I];
		const FVector2D& B = PolygonPx[J];
		if ((A.Y > MapY) != (B.Y > MapY) && MapX < (B.X - A.X) * (MapY - A.Y) / (B.Y - A.Y) + A.X) bIn = !bIn;
	}
	return bIn;
}

void DinkLandforms::GridTriangles(const TArray<FVector>& Vertices, int32 NX, int32 NY, int32 Step, const FDinkLandformsScreen* Screen,
	TArray<int32>& OutTriangles, int32* OutCut)
{
	OutTriangles.Reset((NX - 1) * (NY - 1) * 6);
	const bool bHoles = Screen && Screen->Holes.Num() > 0;
	int32 Cut = 0;
	auto InHole = [&](int32 P, int32 Q, int32 R)
	{
		if (!bHoles) return false;
		// a vertex's map pixel from its grid index; the triangle's middle
		const double X = ((P % NX) + (Q % NX) + (R % NX)) * Step / 3.0, Y = ((P / NX) + (Q / NX) + (R / NX)) * Step / 3.0;
		for (const FDinkLandformsHole& H : Screen->Holes)
			if (H.Contains(X, Y)) return true;
		return false;
	};
	auto Add = [&](int32 P, int32 Q, int32 R)
	{
		if (InHole(P, Q, R)) { ++Cut; return; }
		OutTriangles.Append({P, Q, R});
	};
	for (int32 J = 0; J + 1 < NY; ++J)
		for (int32 I = 0; I + 1 < NX; ++I)
		{
			const int32 A = J * NX + I, B = A + 1, C = A + NX + 1, D = A + NX;
			// FMeshWriter::Quad of the importer: P0..P3 with cross(P1 - P0, P3 - P0) up -> (0, 2, 1), (0, 3, 2)
			if (FVector::CrossProduct(Vertices[B] - Vertices[A], Vertices[D] - Vertices[A]).Z >= 0.0) { Add(A, C, B); Add(A, D, C); }
			else { Add(A, B, C); Add(A, C, D); }
		}
	if (OutCut) *OutCut = Cut;
}

FString DinkLandforms::DefaultPath()
{
	return FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/landforms.json");
}

float DinkLandforms::SampleGrid(const TArray<float>& Grid, int32 W, int32 H, double GX, double GY)
{
	if (W < 2 || H < 2 || Grid.Num() < W * H) return 0.f;
	GX = FMath::Clamp(GX, 0.0, double(W - 1));
	GY = FMath::Clamp(GY, 0.0, double(H - 1));
	const int32 X1 = FMath::Min(int32(GX), W - 2), Y1 = FMath::Min(int32(GY), H - 2);
	const float TX = float(GX - X1), TY = float(GY - Y1);
	auto At = [&](int32 I, int32 J) { return Grid[FMath::Clamp(J, 0, H - 1) * W + FMath::Clamp(I, 0, W - 1)]; };
	float Rows[4];
	for (int32 K = 0; K < 4; ++K)
	{
		const int32 J = Y1 - 1 + K;
		Rows[K] = CatmullRom(At(X1 - 1, J), At(X1, J), At(X1 + 1, J), At(X1 + 2, J), TX);
	}
	return CatmullRom(Rows[0], Rows[1], Rows[2], Rows[3], TY);
}

void DinkLandforms::ConfigureGround(UPrimitiveComponent& Component)
{
	Component.SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Component.SetCollisionResponseToAllChannels(ECR_Ignore);
	Component.SetGenerateOverlapEvents(false);
}

bool DinkLandforms::IsActive(const UWorld* World)
{
	const UDinkLandformsSubsystem* Landforms = World ? World->GetSubsystem<UDinkLandformsSubsystem>() : nullptr;
	return Landforms && Landforms->IsActive();
}

bool DinkLandforms::IsPlayerPawn(const AActor* Actor)
{
	const APawn* Pawn = Cast<APawn>(Actor);
	return Pawn && Cast<APlayerController>(Pawn->GetController()) != nullptr;
}

float DinkLandforms::ActorLiftCm(const AActor* Actor)
{
	if (!Actor || !Actor->ActorHasTag(LiftedTag) || IsPlayerPawn(Actor)) return 0.f;
	return HeightCm(Actor->GetWorld(), FVector2D(Actor->GetActorLocation()), /*bBelowZero*/ false);
}

float DinkLandforms::BodyGroundDeltaCm(const AActor* Actor, const FVector& Body)
{
	if (!Actor || !Actor->ActorHasTag(LiftedTag) || IsPlayerPawn(Actor)) return 0.f;
	const FVector2D Root(Actor->GetActorLocation()), Drawn(Body);
	if (Root.Equals(Drawn, .01)) return 0.f;
	return HeightCm(Actor->GetWorld(), Drawn, false) - HeightCm(Actor->GetWorld(), Root, false);
}

float DinkLandforms::GeometryLiftCm(const UPrimitiveComponent* Component)
{
	if (!Component || Component->ComponentHasTag(FlatTag)) return 0.f;
	return ActorLiftCm(Component->GetOwner());
}

namespace
{
	/** Invisible collision of a lifted actor: what the simulation and the player's capsule meet, never what is drawn. */
	bool StaysFlat(const UPrimitiveComponent& P)
	{
		if (P.ComponentHasTag(DinkLandforms::FlatTag)) return true;
		if (P.GetCollisionEnabled() == ECollisionEnabled::NoCollision) return false;
		return P.IsA<UShapeComponent>() || P.ComponentHasTag(DinkPlayerBlockers::Tag) || P.bHiddenInGame || !P.IsVisible();
	}
}

void DinkLandforms::KeepCollisionFlat(AActor& Actor, float BeforeCm, float AfterCm)
{
	TInlineComponentArray<UPrimitiveComponent*> Prims(&Actor);
	const USceneComponent* Root = Actor.GetRootComponent();
	TArray<UPrimitiveComponent*, TInlineAllocator<8>> Held;
	for (UPrimitiveComponent* P : Prims)
	{
		if (P && P != Root && StaysFlat(*P)) Held.Add(P);
	}
	for (UPrimitiveComponent* P : Held)
	{
		// a primitive under another held one moves with it
		bool bUnderHeld = false;
		for (const USceneComponent* Up = P->GetAttachParent(); Up && Up != Root && !bUnderHeld; Up = Up->GetAttachParent())
			bUnderHeld = Held.Contains(Up);
		if (bUnderHeld) continue;
		const bool bNew = !P->ComponentHasTag(FlatTag);
		const float Offset = bNew ? -AfterCm : BeforeCm - AfterCm;
		if (bNew) P->ComponentTags.Add(FlatTag);
		if (FMath::Abs(Offset) < 1e-4f) continue;
		if (P->Mobility != EComponentMobility::Movable) P->SetMobility(EComponentMobility::Movable);
		P->AddWorldOffset(FVector(0.0, 0.0, Offset), false, nullptr, ETeleportType::TeleportPhysics);
	}
}

bool DinkLandforms::GroundAt(const UWorld* World, const FVector2D& WorldXY, float& OutCm, FVector& OutNormal, bool bBelowZero)
{
	const UDinkLandformsSubsystem* Landforms = World ? World->GetSubsystem<UDinkLandformsSubsystem>() : nullptr;
	if (!Landforms || !Landforms->IsActive() || !Landforms->HasDataAt(WorldXY)) return false;
	const UDinkEnvironmentSubsystem* Env = bBelowZero ? World->GetSubsystem<UDinkEnvironmentSubsystem>() : nullptr;
	auto H = [&](const FVector2D& P)
	{
		float DeckZ;
		if (Env && Env->DeckHeight(P, DeckZ)) return DeckZ;
		const float Z = Landforms->HeightCmAt(P);
		return bBelowZero ? Z : FMath::Max(Z, 0.f);
	};
	OutCm = H(WorldXY);
	constexpr double D = 10.0;
	const float DX = H(WorldXY + FVector2D(D, 0.0)) - H(WorldXY - FVector2D(D, 0.0));
	const float DY = H(WorldXY + FVector2D(0.0, D)) - H(WorldXY - FVector2D(0.0, D));
	OutNormal = FVector(-DX, -DY, 2.0 * D).GetSafeNormal();
	return true;
}

float DinkLandforms::HeightCm(const UWorld* World, const FVector2D& WorldXY, bool bBelowZero)
{
	const UDinkLandformsSubsystem* Landforms = World ? World->GetSubsystem<UDinkLandformsSubsystem>() : nullptr;
	if (World && bBelowZero)
	{
		const UDinkEnvironmentSubsystem* Env = World->GetSubsystem<UDinkEnvironmentSubsystem>();
		float DeckZ;
		if (Env && Env->DeckHeight(WorldXY, DeckZ)) return DeckZ;
	}
	const float H = Landforms ? Landforms->HeightCmAt(WorldXY) : 0.f;
	return bBelowZero ? H : FMath::Max(H, 0.f);
}

bool FDinkLandformsData::Load(const FString& Json, const TArray<uint8>& AtlasPng, FString& OutError)
{
	Screens.Reset();
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Root) || !Root.IsValid())
	{
		OutError = TEXT("landforms.json is not JSON");
		return false;
	}
	if (Root->GetStringField(TEXT("schema")) != TEXT("dink-landforms/1"))
	{
		OutError = TEXT("landforms.json: unknown schema");
		return false;
	}
	GridPx = int32(Root->GetNumberField(TEXT("grid_px")));
	const TArray<TSharedPtr<FJsonValue>>& Grid = Root->GetArrayField(TEXT("grid"));
	if (Grid.Num() != 2 || GridPx <= 0)
	{
		OutError = TEXT("landforms.json: bad grid");
		return false;
	}
	GridW = int32(Grid[0]->AsNumber());
	GridH = int32(Grid[1]->AsNumber());
	IImageWrapperModule& Module = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
	TSharedPtr<IImageWrapper> Png = Module.CreateImageWrapper(EImageFormat::PNG);
	TArray64<uint8> Raw;
	if (!Png.IsValid() || !Png->SetCompressed(AtlasPng.GetData(), AtlasPng.Num()) || !Png->GetRaw(ERGBFormat::Gray, 16, Raw))
	{
		OutError = TEXT("landforms.png cannot be decoded as 16-bit greyscale");
		return false;
	}
	const int32 AW = int32(Png->GetWidth()), AH = int32(Png->GetHeight());
	if (Raw.Num() < int64(AW) * AH * 2)
	{
		OutError = TEXT("landforms.png is short");
		return false;
	}
	const uint16* Pixels = reinterpret_cast<const uint16*>(Raw.GetData());
	for (const TSharedPtr<FJsonValue>& Value : Root->GetArrayField(TEXT("screens")))
	{
		const TSharedPtr<FJsonObject> Row = Value->AsObject();
		FDinkLandformsScreen S;
		S.Screen = int32(Row->GetNumberField(TEXT("screen")));
		Row->TryGetStringField(TEXT("flat"), S.Flat);
		Row->TryGetBoolField(TEXT("wade"), S.bWade);
		const TArray<TSharedPtr<FJsonValue>>& Atlas = Row->GetArrayField(TEXT("atlas"));
		const TArray<TSharedPtr<FJsonValue>>& Corners = Row->GetArrayField(TEXT("corners"));
		if (Atlas.Num() != 2 || Corners.Num() != 4)
		{
			OutError = FString::Printf(TEXT("landforms.json: screen %d has no atlas cell or corners"), S.Screen);
			return false;
		}
		auto Corner = [&](int32 I)
		{
			const TArray<TSharedPtr<FJsonValue>>& P = Corners[I]->AsArray();
			return FVector2D(P[0]->AsNumber(), P[1]->AsNumber());
		};
		S.Corners.NW = Corner(0); S.Corners.NE = Corner(1); S.Corners.SW = Corner(2); S.Corners.SE = Corner(3);
		const int32 AX = int32(Atlas[0]->AsNumber()), AY = int32(Atlas[1]->AsNumber());
		if (AX < 0 || AY < 0 || AX + GridW > AW || AY + GridH > AH)
		{
			OutError = FString::Printf(TEXT("landforms.json: screen %d lies outside the atlas"), S.Screen);
			return false;
		}
		S.HeightsM.SetNumUninitialized(GridW * GridH);
		for (int32 J = 0; J < GridH; ++J)
			for (int32 I = 0; I < GridW; ++I)
				S.HeightsM[J * GridW + I] = float(int32(Pixels[(AY + J) * AW + AX + I]) - 32768) / 1000.f;
		for (const FVector2D& P : {S.Corners.NW, S.Corners.NE, S.Corners.SW, S.Corners.SE})
		{
			S.BoundsCm += P * DinkLayout::CentimetresPerMetre;
		}
		Screens.Add(S.Screen, MoveTemp(S));
	}
	return true;
}

float FDinkLandformsData::SurfaceMAtPixel(int32 Screen, double MapX, double MapY) const
{
	const FDinkLandformsScreen* S = Screens.Find(Screen);
	return S ? DinkLandforms::SampleGrid(S->HeightsM, GridW, GridH, MapX / GridPx, MapY / GridPx) : 0.f;
}

const FDinkLandformsHole* FDinkLandformsData::HoleAtPixel(int32 Screen, double MapX, double MapY) const
{
	const FDinkLandformsScreen* S = Screens.Find(Screen);
	if (!S) return nullptr;
	for (const FDinkLandformsHole& H : S->Holes)
		if (H.Contains(MapX, MapY)) return &H;
	return nullptr;
}

float FDinkLandformsData::HeightMAtPixel(int32 Screen, double MapX, double MapY) const
{
	const FDinkLandformsScreen* S = Screens.Find(Screen);
	if (S && S->Holes.Num() > 0)
		if (const FDinkLandformsHole* H = HoleAtPixel(Screen, MapX, MapY); H && H->bHasFloor) return H->FloorM;
	return SurfaceMAtPixel(Screen, MapX, MapY);
}

int32 FDinkLandformsData::NumHoles() const
{
	int32 N = 0;
	for (const TPair<int32, FDinkLandformsScreen>& Pair : Screens) N += Pair.Value.Holes.Num();
	return N;
}

bool FDinkLandformsData::LoadHoles(const FString& Json, FString& OutError, int32& OutSkipped)
{
	OutSkipped = 0;
	for (TPair<int32, FDinkLandformsScreen>& Pair : Screens) Pair.Value.Holes.Reset();
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Root) || !Root.IsValid())
	{
		OutError = TEXT("landform_holes.json is not JSON");
		return false;
	}
	if (Root->GetStringField(TEXT("schema")) != TEXT("dink-landform-holes/1"))
	{
		OutError = TEXT("landform_holes.json: unknown schema");
		return false;
	}
	const TArray<TSharedPtr<FJsonValue>>* Rows = nullptr;
	if (!Root->TryGetArrayField(TEXT("holes"), Rows))
	{
		OutError = TEXT("landform_holes.json: no holes array");
		return false;
	}
	for (const TSharedPtr<FJsonValue>& Value : *Rows)
	{
		const TSharedPtr<FJsonObject> Row = Value.IsValid() ? Value->AsObject() : nullptr;
		double ScreenNumber = 0.0;
		const TArray<TSharedPtr<FJsonValue>>* Points = nullptr;
		if (!Row.IsValid() || !Row->TryGetNumberField(TEXT("screen"), ScreenNumber) || !Row->TryGetArrayField(TEXT("polygon_px"), Points) || Points->Num() < 3)
		{
			OutError = TEXT("landform_holes.json: a row needs screen and polygon_px (three points or more)");
			return false;
		}
		FDinkLandformsHole H;
		Row->TryGetStringField(TEXT("id"), H.Id);
		for (const TSharedPtr<FJsonValue>& P : *Points)
		{
			const TArray<TSharedPtr<FJsonValue>>& XY = P->AsArray();
			if (XY.Num() != 2)
			{
				OutError = FString::Printf(TEXT("landform_holes.json: %s: a point is not [x, y]"), *H.Id);
				return false;
			}
			H.PolygonPx.Add(FVector2D(XY[0]->AsNumber(), XY[1]->AsNumber()));
			H.BoundsPx += H.PolygonPx.Last();
		}
		double FloorCm = 0.0;
		H.bHasFloor = Row->TryGetNumberField(TEXT("floor_cm"), FloorCm);
		H.FloorM = float(FloorCm / 100.0);
		FDinkLandformsScreen* S = Screens.Find(int32(ScreenNumber));
		if (!S) { ++OutSkipped; continue; }
		S->Holes.Add(MoveTemp(H));
	}
	return true;
}

// ------------------------------------------------------------------------------------------------------- subsystem
bool UDinkLandformsSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

void UDinkLandformsSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	LoadData();
}

void UDinkLandformsSubsystem::Deinitialize()
{
	Built.Reset();
	Super::Deinitialize();
}

TStatId UDinkLandformsSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDinkLandformsSubsystem, STATGROUP_Tickables);
}

void UDinkLandformsSubsystem::LoadData()
{
	int32 Switch = CVarDinkLandforms.GetValueOnGameThread();
	const bool bExplicit = FParse::Value(FCommandLine::Get(), TEXT("DinkLandforms="), Switch);
	// Parity runs (automation tests, the packaged probe) keep the flat 1997 ground unless the command line asks for it:
	// the simulation must not depend on the presentation's ground.
	if (!bExplicit && (GIsAutomationTesting || FParse::Param(FCommandLine::Get(), TEXT("DinkProbeHold"))))
	{
		UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: off for an automation/parity run (-DinkLandforms=1 turns it on): flat ground sheets"));
		return;
	}
	if (Switch == 0)
	{
		UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: off (dink.Landforms 0 / -DinkLandforms=0): flat ground sheets"));
		return;
	}
	const FString Path = DinkLandforms::DefaultPath();
	FString Json, Error;
	TArray<uint8> Png;
	if (!FFileHelper::LoadFileToString(Json, *Path) || !FFileHelper::LoadFileToArray(Png, *(FPaths::GetPath(Path) / TEXT("landforms.png"))))
	{
		UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: no data at %s: flat ground sheets"), *Path);
		return;
	}
	if (!Data.Load(Json, Png, Error))
	{
		UE_LOG(LogDink, Warning, TEXT("DINK LANDFORMS: %s: flat ground sheets"), *Error);
		Data.Screens.Reset();
		return;
	}
	// openings in the drawn ground (A10): optional, hand-authored, empty until art adds rows
	FString HolesJson;
	if (FFileHelper::LoadFileToString(HolesJson, *DinkLandforms::HolesPath()))
	{
		int32 SkippedRows = 0;
		if (!Data.LoadHoles(HolesJson, Error, SkippedRows))
		{
			UE_LOG(LogDink, Warning, TEXT("DINK LANDFORMS: %s: no openings cut"), *Error);
			for (TPair<int32, FDinkLandformsScreen>& Pair : Data.Screens) Pair.Value.Holes.Reset();
		}
		else if (Data.NumHoles() || SkippedRows)
		{
			UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: %d openings in the ground (%d rows on screens without landforms skipped)"), Data.NumHoles(), SkippedRows);
		}
	}
	if (FApp::CanEverRender() && DinkChasm::Load(Data))
	{
		ChasmMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Dink/Materials/Environment/M_Env_Chasm.M_Env_Chasm"));
		// The procedural cliff section has no static mesh asset to request its base pass.
		// Start it with the atlas, before a change of view first exposes a cliff.
		if (ChasmMaterial && RHISupportsManualVertexFetch(GMaxRHIShaderPlatform))
		{
			FPSOPrecacheParams Params;
			Params.bStaticLighting = false;
			Params.Mobility = uint8(EComponentMobility::Movable);
			ChasmMaterial->PrecachePSOs(&FLocalVertexFactory::StaticType, Params);
		}
	}
	SurfaceIndex.Build(Data);
	bLoaded = true;
	bActive = true;
	UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: %d screens with height (%d x %d grid at %d px)"), Data.Screens.Num(), Data.GridW, Data.GridH, Data.GridPx);
}

int32 UDinkLandformsSubsystem::ScreenAt(const FVector2D& WorldXY, double& OutMapX, double& OutMapY) const
{
	return SurfaceIndex.ScreenAt(Data, WorldXY, OutMapX, OutMapY);
}

void FDinkLandformsIndex::Build(const FDinkLandformsData& Data)
{
	Cells.Reset();
	for (const TPair<int32, FDinkLandformsScreen>& Pair : Data.Screens)
	{
		const FBox2D& B = Pair.Value.BoundsCm;
		for (int32 X = FMath::FloorToInt32(B.Min.X / CellCm); X <= FMath::FloorToInt32(B.Max.X / CellCm); ++X)
			for (int32 Y = FMath::FloorToInt32(B.Min.Y / CellCm); Y <= FMath::FloorToInt32(B.Max.Y / CellCm); ++Y)
				Cells.FindOrAdd(FIntPoint(X, Y)).Add(Pair.Key);
	}
}

int32 FDinkLandformsIndex::ScreenAt(const FDinkLandformsData& Data, const FVector2D& WorldXY, double& OutMapX, double& OutMapY) const
{
	const TArray<int32>* Candidates = Cells.Find(FIntPoint(FMath::FloorToInt32(WorldXY.X / CellCm), FMath::FloorToInt32(WorldXY.Y / CellCm)));
	if (!Candidates) return 0;
	const FVector2D Metres = WorldXY / DinkLayout::CentimetresPerMetre;
	for (const int32 Screen : *Candidates)
	{
		const FDinkLandformsScreen& S = Data.Screens.FindChecked(Screen);
		if (!S.BoundsCm.ExpandBy(1.0).IsInside(WorldXY)) continue;
		double X = 0.0, Y = 0.0;
		if (!DinkLayout::MetresToMapPixel(S.Corners, Metres, X, Y)) continue;
		if (X < -0.01 || X > 600.01 || Y < -0.01 || Y > 400.01) continue;
		OutMapX = X;
		OutMapY = Y;
		return Screen;
	}
	return 0;
}

float UDinkLandformsSubsystem::HeightCmAt(const FVector2D& WorldXY) const
{
	if (!bActive) return 0.f;
	double X = 0.0, Y = 0.0;
	const int32 Screen = ScreenAt(WorldXY, X, Y);
	return Screen ? Data.HeightMAtPixel(Screen, X, Y) * 100.f : 0.f;
}

bool UDinkLandformsSubsystem::HasDataAt(const FVector2D& WorldXY) const
{
	double X = 0.0, Y = 0.0;
	return bActive && ScreenAt(WorldXY, X, Y) != 0;
}

void UDinkLandformsSubsystem::SetDataForTest(FDinkLandformsData&& InData, bool bActivate)
{
	if (bActive) SetActive(false);
	Data = MoveTemp(InData);
	SurfaceIndex.Build(Data);
	bLoaded = Data.Screens.Num() > 0;
	if (bActivate && bLoaded) SetActive(true);
}

float UDinkLandformsSubsystem::HeightCmAtPixel(int32 Screen, double MapX, double MapY) const
{
	return bActive ? Data.HeightMAtPixel(Screen, MapX, MapY) * 100.f : 0.f;
}

ADinkGreyboxScreen* UDinkLandformsSubsystem::FindGreybox(int32 Screen) const
{
	if (const TWeakObjectPtr<ADinkGreyboxScreen>* Found = GreyboxByScreen.Find(Screen))
	{
		return Found->Get();
	}
	return nullptr;
}

void UDinkLandformsSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	GreyboxByScreen.Reset();
	for (TActorIterator<ADinkGreyboxScreen> It(&InWorld); It; ++It)
	{
		GreyboxByScreen.Add(It->ScreenNumber, *It);
	}
	if (bActive)
	{
		SnapPlacedActors(true);
	}
}

// A hardbox anchor can be metres from the placement origin. A hedge
// can also have several visual pieces on opposite sides of a rise.
// The root actor already follows the terrain at the placement origin.
float UDinkLandformsSubsystem::SeatShrub(UStaticMeshComponent& Piece) const
{
	const FVector2D At(Piece.Bounds.Origin);
	if (!HasDataAt(At)) return 0.f;
	const float Extra = FMath::Max(0.f, HeightCmAt(At)) - ActorLift.FindRef(Piece.GetOwner());
	if (FMath::Abs(Extra) < .05f) return 0.f;
	Piece.AddWorldOffset(FVector(0., 0., Extra), false, nullptr, ETeleportType::TeleportPhysics);
	return Extra;
}

void UDinkLandformsSubsystem::RegisterShrub(UStaticMeshComponent& Piece)
{
	if (ShrubOffsets.Contains(&Piece) || Piece.GetCollisionEnabled() != ECollisionEnabled::NoCollision) return;
	ShrubOffsets.Add(&Piece, bSnapped && bActive ? SeatShrub(Piece) : 0.f);
}

// Sequence 178 meshes have a bottom-centre pivot. Only the visible
// component tilts. The parent and the invisible pickup trigger stay flat.
void UDinkLandformsSubsystem::SeatCoins(UStaticMeshComponent& Piece) const
{
	float Height;
	FVector Normal;
	if (DinkLandforms::GroundAt(GetWorld(), FVector2D(Piece.GetComponentLocation()), Height, Normal, false))
	{
		const FQuat Tilt = FQuat::FindBetweenNormals(Piece.GetUpVector(), Normal);
		Piece.SetWorldRotation(Tilt * Piece.GetComponentQuat());
	}
}

void UDinkLandformsSubsystem::RegisterCoins(UStaticMeshComponent& Piece)
{
	if (CoinRestRotations.Contains(&Piece) || Piece.GetCollisionEnabled() != ECollisionEnabled::NoCollision) return;
	CoinRestRotations.Add(&Piece, Piece.GetRelativeRotation().Quaternion());
	if (bSnapped && bActive) SeatCoins(Piece);
}

void UDinkLandformsSubsystem::SnapPlacedActors(bool bOn)
{
	UWorld* World = GetWorld();
	if (!World) return;
	if (!bOn)
	{
		for (auto It = CoinRestRotations.CreateIterator(); It; ++It)
		{
			if (UStaticMeshComponent* Piece = It.Key().Get()) Piece->SetRelativeRotation(It.Value());
			else It.RemoveCurrent();
		}
		for (auto It = ShrubOffsets.CreateIterator(); It; ++It)
		{
			if (UStaticMeshComponent* Piece = It.Key().Get())
			{
				Piece->AddWorldOffset(FVector(0., 0., -It.Value()), false, nullptr, ETeleportType::TeleportPhysics);
				It.Value() = 0.f;
			}
			else It.RemoveCurrent();
		}
		for (const TPair<TWeakObjectPtr<AActor>, float>& Pair : ActorLift)
		{
			AActor* A = Pair.Key.Get();
			if (!A) continue;
			A->AddActorWorldOffset(FVector(0.0, 0.0, -Pair.Value), false, nullptr, ETeleportType::TeleportPhysics);
			DinkLandforms::KeepCollisionFlat(*A, Pair.Value, 0.f);
			A->Tags.Remove(DinkLandforms::LiftedTag);
		}
		for (const auto& Pair : DecorLift)
		{
			UInstancedStaticMeshComponent* ISM = Pair.Key.Get();
			if (!ISM) continue;
			for (int32 I = 0; I < Pair.Value.Num() && I < ISM->GetInstanceCount(); ++I)
			{
				FTransform T;
				ISM->GetInstanceTransform(I, T, true);
				T.AddToTranslation(FVector(0.0, 0.0, -Pair.Value[I]));
				ISM->UpdateInstanceTransform(I, T, true, false, true);
			}
			ISM->MarkRenderStateDirty();
		}
		ActorLift.Reset();
		DecorLift.Reset();
		bSnapped = false;
		return;
	}
	if (bSnapped) return;
	bSnapped = true;
	const double T0 = FPlatformTime::Seconds();
	int32 Actors = 0, Instances = 0;
	auto Lift = [&](AActor* A)
	{
		if (!A || ActorLift.Contains(A)) return;
		const FVector L = A->GetActorLocation();
		// as the director's sprites (DinkLandforms::ActorLiftCm): never below 0, only the player's drawn body wades
		const float H = FMath::Max(HeightCmAt(FVector2D(L)), 0.f);
		if (FMath::Abs(H) < 0.05f) return;
		MakeMovable(A);
		A->AddActorWorldOffset(FVector(0.0, 0.0, H), false, nullptr, ETeleportType::TeleportPhysics);
		// what the simulation and the player's capsule meet stays where it was: warp boxes, blockers, body shapes
		DinkLandforms::KeepCollisionFlat(*A, 0.f, H);
		A->Tags.AddUnique(DinkLandforms::LiftedTag);
		ActorLift.Add(A, H);
		++Actors;
	};
	// placements (props, NPCs, creatures, pickups, sprite warps) are drawn on the ground; script warp triggers are invisible
	// collision and stay where the 1997 sweeps meet them
	for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
	{
		if (Data.Screens.Contains(It->ScreenNumber)) Lift(*It);
	}
	for (auto It = CoinRestRotations.CreateIterator(); It; ++It)
	{
		if (UStaticMeshComponent* Piece = It.Key().Get()) SeatCoins(*Piece);
		else It.RemoveCurrent();
	}
	for (auto It = ShrubOffsets.CreateIterator(); It; ++It)
	{
		if (UStaticMeshComponent* Piece = It.Key().Get()) It.Value() = SeatShrub(*Piece);
		else It.RemoveCurrent();
	}
	// background decoration drawn as instances of the screen's greybox actor
	for (TActorIterator<ADinkGreyboxScreen> It(World); It; ++It)
	{
		if (!Data.Screens.Contains(It->ScreenNumber)) continue;
		Instances += LiftScreenDecor(**It);
	}
	UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: %d placement actors and %d decor instances set on the ground (%.0f ms)"), Actors, Instances,
		(FPlatformTime::Seconds() - T0) * 1000.0);
}

int32 UDinkLandformsSubsystem::LiftScreenDecor(ADinkGreyboxScreen& Screen)
{
	int32 Instances = 0;
	TInlineComponentArray<UInstancedStaticMeshComponent*> ISMs(&Screen);
	for (UInstancedStaticMeshComponent* ISM : ISMs)
	{
		if (!ISM || ISM->GetInstanceCount() == 0) continue;
		if (DecorLift.ContainsByPredicate([ISM](const auto& Pair) { return Pair.Key.Get() == ISM; })) continue;   // lifted before
		// The stream fans share the placement actors' lower limit. Their roots sit
		// just below the water sheet even when the riverbed is metres deeper.
		const UStaticMesh* Mesh = ISM->GetStaticMesh();
		const bool bStreamPlant = Mesh && Mesh->GetName().StartsWith(TEXT("SM_StreamPlant_"));
		TArray<float> Lifts;
		Lifts.SetNumZeroed(ISM->GetInstanceCount());
		bool bAny = false;
		for (int32 I = 0; I < ISM->GetInstanceCount(); ++I)
		{
			FTransform T;
			ISM->GetInstanceTransform(I, T, true);
			// a card's base is its placement point: the card's own lift (offset_z) rides on the ground under its centre
			const float Ground = HeightCmAt(FVector2D(T.GetLocation()));
			const float H = bStreamPlant ? FMath::Max(Ground, 0.f) : Ground;
			if (FMath::Abs(H) < 0.05f) continue;
			if (!bAny && ISM->Mobility != EComponentMobility::Movable) ISM->SetMobility(EComponentMobility::Movable);
			bAny = true;
			T.AddToTranslation(FVector(0.0, 0.0, H));
			ISM->UpdateInstanceTransform(I, T, true, false, true);
			Lifts[I] = H;
			++Instances;
		}
		if (bAny)
		{
			ISM->MarkRenderStateDirty();
			DecorLift.Emplace(ISM, MoveTemp(Lifts));
		}
	}
	// the player-only blockers standing for decor instances are collision, not drawing: they stay on the flat floor
	return Instances;
}

float UDinkLandformsSubsystem::DecorLiftCm(const UInstancedStaticMeshComponent* Component, int32 InstanceIndex) const
{
	for (const auto& Pair : DecorLift)
	{
		if (Pair.Key.Get() == Component) return Pair.Value.IsValidIndex(InstanceIndex) ? Pair.Value[InstanceIndex] : 0.f;
	}
	return 0.f;
}

int32 UDinkLandformsSubsystem::SnapScreenDecor(ADinkGreyboxScreen& Screen)
{
	// before the first snap SnapPlacedActors takes the whole world (this decor included)
	if (!bActive || !bSnapped || !Data.Screens.Contains(Screen.ScreenNumber)) return 0;
	const int32 Instances = LiftScreenDecor(Screen);
	// placements dressed now (family art parts and their player-only blockers made on a lifted actor): blockers back to flat
	for (const TPair<TWeakObjectPtr<AActor>, float>& Pair : ActorLift)
	{
		const ADinkPlaceholderActor* P = Cast<ADinkPlaceholderActor>(Pair.Key.Get());
		if (P && P->ScreenNumber == Screen.ScreenNumber) DinkLandforms::KeepCollisionFlat(*Pair.Key.Get(), Pair.Value, Pair.Value);
	}
	if (Instances > 0) UE_LOG(LogDink, Verbose, TEXT("DINK LANDFORMS: %d decor instances made later on SCR_%03d set on the ground"), Instances, Screen.ScreenNumber);
	return Instances;
}

void DinkLandforms::BuildSurface(const FDinkLandformsData& Data, const FDinkLandformsScreen& Screen, bool bNear,
	TArray<FVector>& Vertices, TArray<FVector2D>& UVs, TArray<FVector>& Normals, TArray<FProcMeshTangent>& Tangents, TArray<int32>& Triangles)
{
	static_assert(FarStepPx == 2 * NearStepPx);
	const int32 Step = bNear ? NearStepPx : FarStepPx;
	const int32 NX = 600 / Step + 1, NY = 400 / Step + 1;
	const FVector Pivot = DinkLayout::MapPixelToUnreal(Screen.Corners, 300, 200);
	auto Point = [&Data](const FDinkLandformsScreen& S, int32 X, int32 Y)
	{
		return DinkLayout::MapPixelToUnreal(S.Corners, X, Y, Data.SurfaceMAtPixel(S.Screen, X, Y));
	};

	// Sample every incident patch at the same spacing, independent of draw order and the neighbour's current LOD.
	// Consecutive map numbers can be on different islands. Only join corners that actually coincide in the world.
	auto RimNormal = [&](int32 X, int32 Y, const FVector& At, FVector& Tangent)
	{
		FVector Sum = FVector::ZeroVector;
		for (int32 V = Y == 0 ? -1 : 0; V <= (Y == 400 ? 1 : 0); ++V)
			for (int32 U = X == 0 ? -1 : 0; U <= (X == 600 ? 1 : 0); ++U)
			{
				const int32 Column = (Screen.Screen - 1) % 32 + U;
				if (Column < 0 || Column >= 32) continue;
				const FDinkLandformsScreen* Other = Data.Screens.Find(Screen.Screen + U + V * 32);
				const int32 A = X - U * 600, B = Y - V * 400;
				if (!Other || !Point(*Other, A, B).Equals(At, .15)) continue;
				const FVector DX = Point(*Other, FMath::Min(A + NearStepPx, 600), B) - Point(*Other, FMath::Max(A - NearStepPx, 0), B);
				const FVector DY = Point(*Other, A, FMath::Min(B + NearStepPx, 400)) - Point(*Other, A, FMath::Max(B - NearStepPx, 0));
				if (!U && !V) Tangent = DX;
				const FVector N = FVector::CrossProduct(DX, DY).GetSafeNormal();
				Sum += N.Z < 0 ? -N : N;
			}
		return Sum.GetSafeNormal();
	};

	const int32 Capacity = NX * NY + (bNear ? 0 : 2 * (NX + NY - 2));
	Vertices.Reset(Capacity);
	UVs.Reset(Capacity);
	Normals.Reset(Capacity);
	Tangents.Reset(Capacity);
	auto AddVertex = [&](int32 X, int32 Y)
	{
		const FVector At = Point(Screen, X, Y);
		const int32 Index = Vertices.Add(At - Pivot);
		UVs.Emplace(X / 600., Y / 400.);
		if (X == 0 || X == 600 || Y == 0 || Y == 400)
		{
			FVector DX = FVector::ZeroVector;
			const FVector N = RimNormal(X, Y, At, DX);
			Normals.Add(N);
			Tangents.Emplace(FVector::VectorPlaneProject(DX, N).GetSafeNormal(), false);
		}
		else
		{
			Normals.AddUninitialized();
			Tangents.AddDefaulted();
		}
		return Index;
	};
	for (int32 J = 0; J < NY; ++J)
		for (int32 I = 0; I < NX; ++I)
			AddVertex(I * Step, J * Step);
	for (int32 J = 1; J < NY - 1; ++J)
		for (int32 I = 1; I < NX - 1; ++I)
		{
			const int32 K = J * NX + I;
			const FVector DX = Vertices[K + 1] - Vertices[K - 1];
			const FVector DY = Vertices[K + NX] - Vertices[K - NX];
			const FVector N = FVector::CrossProduct(DX, DY).GetSafeNormal();
			Normals[K] = N.Z < 0 ? -N : N;
			Tangents[K] = FProcMeshTangent(DX.GetSafeNormal(), false);
		}
	GridTriangles(Vertices, NX, NY, Step, &Screen, Triangles);
	if (bNear) return;

	// The fine rim follows the spline, not the chord between coarse endpoints. Bisect only the surviving
	// triangles with an outside edge. Both halves keep their winding. A corner can have two such edges.
	for (int32 K = 0; K < Triangles.Num(); K += 3)
	{
		for (int32 E = 0; E < 3; ++E)
		{
			const int32 A = Triangles[K + E], B = Triangles[K + (E + 1) % 3], C = Triangles[K + (E + 2) % 3];
			if (A >= NX * NY || B >= NX * NY) continue;
			const int32 X = A % NX, Y = A / NX;
			if (!(X == B % NX && (X == 0 || X == NX - 1)) && !(Y == B / NX && (Y == 0 || Y == NY - 1))) continue;
			const int32 Mid = AddVertex((X + B % NX) * NearStepPx, (Y + B / NX) * NearStepPx);
			Triangles[K + (E + 1) % 3] = Mid;
			Triangles.Append({Mid, B, C});
			E = -1; // check the retained half as well as the appended half
		}
	}
}

void DinkLandforms::CreateWaterSection(UProceduralMeshComponent& Mesh, int32 Section, const FDinkScreenCorners& Corners,
	const FVector& Pivot, double HeightCm)
{
	// Two affine triangles interpolate the mask along the diagonal instead of following the bilinear
	// map. Split the surface at half-tile intervals to keep shore and bed together on skewed screens.
	constexpr int32 Step = 25, NX = 600 / Step + 1, NY = 400 / Step + 1;
	TArray<FVector> Vertices, Normals;
	TArray<FVector2D> UVs;
	Vertices.Reserve(NX * NY);
	UVs.Reserve(NX * NY);
	Normals.Init(FVector::UpVector, NX * NY);
	for (int32 Y = 0; Y <= 400; Y += Step)
		for (int32 X = 0; X <= 600; X += Step)
		{
			Vertices.Add(DinkLayout::MapPixelToUnreal(Corners, X, Y, HeightCm / 100.) - Pivot);
			UVs.Emplace(X / 600., Y / 400.);
		}
	TArray<int32> Indices;
	GridTriangles(Vertices, NX, NY, Step, nullptr, Indices);
	Mesh.CreateMeshSection_LinearColor(Section, Vertices, Indices, Normals, UVs, TArray<FLinearColor>(), TArray<FProcMeshTangent>(), false);
}

bool UDinkLandformsSubsystem::UsesFieldSurface(int32 Screen) const
{
	const FBuilt* Record = Built.Find(Screen);
	return Record && Record->Mesh.IsValid() && !Record->FieldTiles.IsEmpty();
}

namespace
{
	// The field kit was split into rigid six-metre pieces before the map was stretched. The
	// visual replacement covers the same four corners as the neighbours. Retain the kit for
	// floor traces, including when the ground streams out or the review switch turns off.
	bool FindFieldTiles(UWorld& World, int32 Screen, TArray<TWeakObjectPtr<UStaticMeshComponent>>& Out,
		TArray<TPair<TWeakObjectPtr<UStaticMeshComponent>, double>>& WaterPlants)
	{
		const FName Tag(*FString::Printf(TEXT("DinkArtScreen_%d"), Screen));
		const FString Prefix = FString::Printf(TEXT("SM_Fields_%d_"), Screen);
		bool bLand = false, bBank = false, bWater = false;
		for (TActorIterator<AStaticMeshActor> It(&World); It; ++It)
		{
			if (!It->ActorHasTag(Tag) || !It->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;
			UStaticMeshComponent* Tile = It->GetStaticMeshComponent();
			if (!Tile || !Tile->IsVisible() || !Tile->GetStaticMesh()) continue;
			FString Name = Tile->GetStaticMesh()->GetName();
			// S471_P05-P07 were rooted at the old water level. Move only their visible
			// foliage, leaving any proxies in the same place as their authored components.
			if (Screen == 471 && Tile->GetComponentLocation().Z < -70. &&
				(Name.StartsWith(TEXT("SM_StreamPlant_")) || Name == TEXT("SM_Grass_Meadow_01")))
			{
				TInlineComponentArray<UStaticMeshComponent*> Parts(*It);
				for (UStaticMeshComponent* Part : Parts)
					if (Part->IsVisible() && !Part->bHiddenInGame && Part->GetCollisionEnabled() == ECollisionEnabled::NoCollision)
						WaterPlants.Emplace(Part, Part->GetComponentLocation().Z);
			}
			if (!Name.RemoveFromStart(Prefix)) continue;
			if (Name.StartsWith(TEXT("Land_"))) bLand = true;
			else if (Name.StartsWith(TEXT("Bank_"))) bBank = true;
			else if (Name.StartsWith(TEXT("Water_"))) bWater = true;
			else continue;
			Out.Add(Tile);
		}
		return bLand && bBank && bWater;
	}
}

static bool HasRegionalSurface(int32 Screen)
{
	// The shared edge texels on 277 continue the northern bank of 276.
	return Screen == 184 || Screen == 252 || Screen == 275 || Screen == 276 || Screen == 277;
}

// The four-layer terrain masks on these screens share one channel
// between two separate patches. On 184 the path ends before rocky
// grass starts. Elsewhere sandstone and granite are separate. Split the
// triangles in the empty part of that channel, between the two patches.
void DinkLandforms::SplitBank(int32 Screen, const TArray<FVector2D>& UVs, TArray<int32>& Ground, TArray<int32>& Bank)
{
	Bank.Reset();
	if (!HasRegionalSurface(Screen)) return;
	int32 Write = 0;
	for (int32 I = 0; I < Ground.Num(); I += 3)
	{
		const FVector2D Centre = (UVs[Ground[I]] + UVs[Ground[I+1]] + UVs[Ground[I+2]]) / 3.;
		const bool bBank = Screen == 252 ? Centre.X < 160./600. :
			Centre.Y < (Screen == 275 ? .2 : Screen == 184 ? .4 : .6);
		if (bBank) Bank.Append(&Ground[I], 3);
		else for (int32 J = 0; J < 3; ++J) Ground[Write++] = Ground[I+J];
	}
	Ground.SetNum(Write, EAllowShrinking::No);
}

namespace
{
	UMaterialInterface* BankMaterial(int32 Screen, UMaterialInterface* Ground, UProceduralMeshComponent* Mesh)
	{
		if (!Ground || !Ground->GetMaterial() || Ground->GetMaterial()->GetName() != TEXT("M_Env_Terrain")) return nullptr;
		const bool bPath = Screen == 184;
		const TCHAR* SharedTexture = bPath ? TEXT("T_Env_RockyGrass_BC") : TEXT("T_Env_GraniteScree_BC");
		// Look up the channel by its texture, since layers can be reordered by the exporter.
		FString Slot;
		for (const TCHAR* Label : {TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D")})
		{
			UTexture* Colour = nullptr;
			if (Ground->GetTextureParameterValue(FHashedMaterialParameterInfo(FName(*(FString(TEXT("BC")) + Label))), Colour)
				&& Colour && Colour->GetName() == SharedTexture)
			{
				Slot = Label;
				break;
			}
		}
		if (Slot.IsEmpty()) return nullptr;
		auto* Layer = LoadObject<UMaterialInterface>(nullptr, bPath
			? TEXT("/Game/Dink/Materials/Environment/MI_Env_Terrain_EarthPath.MI_Env_Terrain_EarthPath")
			: TEXT("/Game/Dink/Materials/Environment/MI_Env_Terrain_CliffRock.MI_Env_Terrain_CliffRock"));
		if (!Layer) return nullptr;
		UMaterialInstanceDynamic* Bank = UMaterialInstanceDynamic::Create(Ground->GetMaterial(), Mesh);
		Bank->CopyMaterialUniformParameters(Ground);
		for (const TCHAR* Base : {TEXT("BC"), TEXT("N"), TEXT("ORM"), TEXT("H"), TEXT("Macro")})
		{
			UTexture* Texture = nullptr;
			if (!Layer->GetTextureParameterValue(FHashedMaterialParameterInfo(FName(*(FString(Base) + TEXT("A")))), Texture) || !Texture) return nullptr;
			Bank->SetTextureParameterValue(FName(*(FString(Base) + Slot)), Texture);
		}
		float Size = 0.f;
		if (!Layer->GetScalarParameterValue(FHashedMaterialParameterInfo(FName(TEXT("TileACm"))), Size) || Size <= 0.f) return nullptr;
		Bank->SetScalarParameterValue(FName(*(FString(TEXT("Tile")) + Slot + TEXT("Cm"))), Size);
		// Both replacement materials are opaque and have no grass backlight.
		Bank->SetScalarParameterValue(FName(*(FString(TEXT("Backlight")) + Slot)), 0.f);
		return Bank;
	}
}

bool UDinkLandformsSubsystem::BuildScreen(int32 Screen, bool bNear)
{
	const FDinkLandformsScreen* S = Data.Screens.Find(Screen);
	ADinkGreyboxScreen* Greybox = FindGreybox(Screen);
	UWorld* World = GetWorld();
	if (!S || !Greybox || !World || !Greybox->Visual || Skipped.Contains(Screen)) return false;
	// The cliff edge uses all fine samples at either viewing distance.
	const bool bChasm = ChasmMaterial && !S->Chasm.IsEmpty();
	bNear |= bChasm;
	FBuilt* Existing = Built.Find(Screen);
	const int32 Step = bNear ? NearStepPx : FarStepPx;
	if (Existing && Existing->Mesh.IsValid() && Existing->Step <= Step) return true;
	const bool bField = Greybox->Visual->bHiddenInGame;
	if (bField && ((Screen != 438 && Screen != 471) || !FApp::CanEverRender() || !CVarDinkFieldSurface.GetValueOnGameThread()))
	{
		Skipped.Add(Screen);
		return false;
	}
	UStaticMeshComponent* Visual = Greybox->Visual;
	const int32 GroundSlot = FMath::Max(0, Visual->GetMaterialIndex(TEXT("Ground")));
	const int32 WaterSlot = Visual->GetMaterialIndex(TEXT("Water"));
	UMaterialInterface* Ground = Visual->GetMaterial(GroundSlot);
	UMaterialInterface* Water = WaterSlot != INDEX_NONE ? Visual->GetMaterial(WaterSlot) : nullptr;
	if (WaterSlot != INDEX_NONE && !IsShoreWater(Water))
	{
		// the flat sheet's water quads use a material that does not end on the shoreline by itself: keep the flat sheet
		UE_LOG(LogDink, Warning, TEXT("DINK LANDFORMS: screen %d keeps its flat ground: its water (%s) is not the shore water material"),
			Screen, *GetNameSafe(Water));
		Skipped.Add(Screen);
		return false;
	}

	TArray<TWeakObjectPtr<UStaticMeshComponent>> FieldTiles;
	TArray<TPair<TWeakObjectPtr<UStaticMeshComponent>, double>> WaterPlants;
	if (bField)
	{
		// SCR_438 has a ring of low collision and no water fill. It uses the tile-water mask.
		if (!Water)
		{
			if (Existing && Existing->Mesh.IsValid()) Water = Existing->Mesh->GetMaterial(1);
			else if (auto* Env = World->GetSubsystem<UDinkEnvironmentSubsystem>()) Water = Env->CreateTileWater(Screen);
		}
		if (!IsShoreWater(Water) || !Ground || !Ground->GetMaterial() || Ground->GetMaterial()->GetName() != TEXT("M_Env_Terrain")
			|| (!Existing && !FindFieldTiles(*World, Screen, FieldTiles, WaterPlants)))
		{
			UE_LOG(LogDink, Warning, TEXT("DINK LANDFORMS: keeping authored field %d (incomplete tiles or environment materials)"), Screen);
			Skipped.Add(Screen);
			return false;
		}
	}
	const double T0 = FPlatformTime::Seconds();

	AActor* Actor = Existing ? Existing->Actor.Get() : nullptr;
	const FVector Pivot = DinkLayout::MapPixelToUnreal(S->Corners, 300.0, 200.0);
	if (!Actor)
	{
		FActorSpawnParameters SP;
		SP.ObjectFlags |= RF_Transient;
		Actor = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform(Pivot), SP);
		if (!Actor) return false;
		Actor->Tags.Add(DinkLandforms::Tag);
		USceneComponent* Root = NewObject<USceneComponent>(Actor, TEXT("LandformsRoot"));
		Actor->SetRootComponent(Root);
		Root->RegisterComponent();
		Actor->SetActorLocation(Pivot);
	}
	UProceduralMeshComponent* Mesh = Existing ? Existing->Mesh.Get() : nullptr;
	if (!Mesh)
	{
		Mesh = NewObject<UProceduralMeshComponent>(Actor, TEXT("LandformsGround"));
		Mesh->SetupAttachment(Actor->GetRootComponent());
		Mesh->bUseAsyncCooking = false;
		Mesh->SetCanEverAffectNavigation(false);
		Mesh->SetGenerateOverlapEvents(false);
		Mesh->SetCastShadow(true);
		// drawn only: nothing collides with it, the player's capsule included (a visual height layer)
		DinkLandforms::ConfigureGround(*Mesh);
		Mesh->ComponentTags.Add(DinkLandforms::Tag);
		Mesh->RegisterComponent();
		Actor->AddInstanceComponent(Mesh);
	}

	TArray<FVector> Vertices, Normals;
	TArray<FVector2D> UVs;
	TArray<FProcMeshTangent> Tangents;
	TArray<int32> Triangles;
	DinkLandforms::BuildSurface(Data, *S, bNear, Vertices, UVs, Normals, Tangents, Triangles);
	TArray<int32> Cliff;
	TArray<FLinearColor> Colours;
	if (bChasm && !Water) DinkChasm::Split(Pivot, S->Chasm, Vertices, Triangles, Cliff, Colours);
	TArray<int32> Bank;
	UMaterialInterface* RegionalSurface = nullptr;
	if (!bChasm && HasRegionalSurface(Screen))
	{
		RegionalSurface = BankMaterial(Screen, Ground, Mesh);
		if (RegionalSurface) DinkLandforms::SplitBank(Screen, UVs, Triangles, Bank);
		else UE_LOG(LogDink, Warning, TEXT("DINK LANDFORMS: no separate terrain surface on %d"), Screen);
	}
	Mesh->ClearAllMeshSections();
	Mesh->CreateMeshSection_LinearColor(0, Vertices, Triangles, Normals, UVs, TArray<FLinearColor>(), Tangents, /*bCreateCollision*/ false);
	Mesh->SetMaterial(0, Ground);
	if (!Cliff.IsEmpty()) DinkChasm::AddFaces(*Mesh, S->Chasm, Vertices, Cliff, Colours, ChasmMaterial);
	if (Water)
	{
		DinkLandforms::CreateWaterSection(*Mesh, 1, S->Corners, Pivot, WaterSurfaceCm);
		Mesh->SetMaterial(1, Water);
		if (auto* Life = World->GetSubsystem<UDinkWorldLifeSubsystem>()) Life->RegisterShore(Mesh, 1);
	}
	if (!Bank.IsEmpty())
	{
		const int32 Section = Mesh->GetNumSections();
		Mesh->CreateMeshSection_LinearColor(Section, Vertices, Bank, Normals, UVs, TArray<FLinearColor>(), Tangents, false);
		Mesh->SetMaterial(Section, RegionalSurface);
		UE_LOG(LogDink, Log, TEXT("DINK LANDFORMS: %s %d, %d triangles at %d px"), Screen == 184 ? TEXT("woodland path") : TEXT("sandstone bank"), Screen, Bank.Num()/3, Step);
	}
	Visual->SetVisibility(false);
	FBuilt& Record = Built.FindOrAdd(Screen);
	Record.Actor = Actor;
	Record.Mesh = Mesh;
	Record.Greybox = Greybox;
	Record.Step = Step;
	if (!FieldTiles.IsEmpty())
	{
		Record.WaterPlants = MoveTemp(WaterPlants);
		for (const auto& Plant : Record.WaterPlants)
		{
			if (!Plant.Key.IsValid()) continue;
			Plant.Key->SetMobility(EComponentMobility::Movable);
			Plant.Key->AddWorldOffset(FVector(0., 0., WaterSurfaceCm - 6. - Plant.Value));
		}
		Record.FieldTiles = MoveTemp(FieldTiles);
		for (const auto& Tile : Record.FieldTiles)
			if (Tile.IsValid()) Tile->SetVisibility(false);
		UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: field %d replaces %d visible tiles, collision retained"), Screen, Record.FieldTiles.Num());
	}
	UE_LOG(LogDink, Verbose, TEXT("DINK LANDFORMS: screen %d ground %dx%d%s in %.1f ms"), Screen, 600 / Step + 1, 400 / Step + 1, bNear ? TEXT(" (near)") : TEXT(""),
		(FPlatformTime::Seconds() - T0) * 1000.0);
	return true;
}

void UDinkLandformsSubsystem::FreeScreen(int32 Screen)
{
	FBuilt Record;
	if (!Built.RemoveAndCopyValue(Screen, Record)) return;
	if (AActor* A = Record.Actor.Get()) A->Destroy();
	for (const auto& Plant : Record.WaterPlants)
		if (Plant.Key.IsValid()) Plant.Key->AddWorldOffset(FVector(0., 0., Plant.Value - Plant.Key->GetComponentLocation().Z));
	for (const auto& Tile : Record.FieldTiles)
		if (Tile.IsValid()) Tile->SetVisibility(true);
	if (ADinkGreyboxScreen* G = Record.Greybox.Get())
	{
		if (G->Visual) G->Visual->SetVisibility(true);
	}
}

void UDinkLandformsSubsystem::PreloadSurfaces()
{
	if (!bActive) return;
	// Only the current map's greyboxes. The atlas also covers screens outside a regional import.
	for (const auto& Pair : GreyboxByScreen)
		if (Data.Screens.Contains(Pair.Key)) BuildScreen(Pair.Key, true);
	SyncGroundMaterials();
	bResident = true;
	UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: %d resident ground meshes, %d kept original surfaces"), Built.Num(), Skipped.Num());
}

void UDinkLandformsSubsystem::EnsureAround(const FVector& WorldLocation)
{
	if (!bActive || bResident) return;
	double X = 0.0, Y = 0.0;
	const FVector2D At(WorldLocation);
	// the screen under the point and its eight neighbours (in world space: probe a ring a little wider than a screen)
	TSet<int32> Near;
	if (const int32 S = ScreenAt(At, X, Y)) Near.Add(S);
	for (int32 K = 0; K < 16; ++K)
	{
		const double A = K * UE_PI / 8.0;
		for (const double R : {1500.0, 3200.0})
		{
			if (const int32 S = ScreenAt(At + FVector2D(FMath::Cos(A), FMath::Sin(A)) * R, X, Y)) Near.Add(S);
		}
	}
	for (const int32 S : Near) BuildScreen(S, true);
}

void UDinkLandformsSubsystem::SetActive(bool bOn)
{
	if (!bLoaded || bOn == bActive) return;
	if (!bOn)
	{
		TArray<int32> Screens;
		Built.GetKeys(Screens);
		for (const int32 S : Screens) FreeScreen(S);
		SnapPlacedActors(false);
		bActive = false;
	}
	else
	{
		bActive = true;
		SnapPlacedActors(true);
		if (bResident) PreloadSurfaces();
	}
	UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS: %s"), bActive ? TEXT("on") : TEXT("off"));
}

void UDinkLandformsSubsystem::Tick(float DeltaTime)
{
	UWorld* World = GetWorld();
	if (!World || !bLoaded) return;
	const bool bWant = CVarDinkLandforms.GetValueOnGameThread() != 0;
	if (bWant != bActive) SetActive(bWant);
	if (!bActive || bResident) return;
	APlayerController* PC = World->GetFirstPlayerController();
	APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	FVector Camera = Pawn ? Pawn->GetActorLocation() : FVector::ZeroVector;
	if (PC && PC->PlayerCameraManager)
	{
		Camera = PC->PlayerCameraManager->GetCameraLocation();
	}
	const FVector Player = Pawn ? Pawn->GetActorLocation() : Camera;
	// the player's own screen and its neighbours at once (the capsule never stands on it: ADinkGreyboxCharacter draws him on it)
	EnsureAround(Player);
	// farther screens: drawn only, a few per frame, nearest first
	const double Radius = CVarDinkLandformsRadius.GetValueOnGameThread();
	TArray<TPair<double, int32>> Want;
	for (const TPair<int32, FDinkLandformsScreen>& Pair : Data.Screens)
	{
		const double D = FMath::Sqrt(Pair.Value.BoundsCm.ComputeSquaredDistanceToPoint(FVector2D(Camera)));
		if (D <= Radius && !Built.Contains(Pair.Key) && !Skipped.Contains(Pair.Key)) Want.Emplace(D, Pair.Key);
	}
	Want.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
	for (int32 K = 0; K < Want.Num() && K < 3; ++K) BuildScreen(Want[K].Value, false);
	SyncGroundMaterials();
	// free what is far behind
	TArray<int32> Far;
	for (const TPair<int32, FBuilt>& Pair : Built)
	{
		const FDinkLandformsScreen* S = Data.Screens.Find(Pair.Key);
		if (S && FMath::Sqrt(S->BoundsCm.ComputeSquaredDistanceToPoint(FVector2D(Camera))) > Radius * 1.5 &&
			FMath::Sqrt(S->BoundsCm.ComputeSquaredDistanceToPoint(FVector2D(Player))) > 6000.0)
			Far.Add(Pair.Key);
	}
	for (const int32 S : Far) FreeScreen(S);
}

void UDinkLandformsSubsystem::SyncGroundMaterials()
{
	// A warp can have built the starting screen before the meadow tint was applied.
	for (const TPair<int32, FBuilt>& Pair : Built)
	{
		UProceduralMeshComponent* Mesh = Pair.Value.Mesh.Get();
		const ADinkGreyboxScreen* G = Pair.Value.Greybox.Get();
		if (!Mesh || !G || !G->Visual) continue;
		UMaterialInterface* Ground = G->Visual->GetMaterial(FMath::Max(0, G->Visual->GetMaterialIndex(TEXT("Ground"))));
		if (Ground && Mesh->GetMaterial(0) != Ground)
		{
			Mesh->SetMaterial(0, Ground);
			if (HasRegionalSurface(Pair.Key) && Mesh->GetNumSections() > 1)
			{
				const int32 Slot = Mesh->GetNumSections()-1;
				if (Mesh->GetMaterial(Slot) && Mesh->GetMaterial(Slot)->GetMaterial() == Ground->GetMaterial())
					if (UMaterialInterface* Bank = BankMaterial(Pair.Key, Ground, Mesh)) Mesh->SetMaterial(Slot, Bank);
			}
		}
	}
}

FString UDinkLandformsSubsystem::Audit(int32 MaxRows) const
{
	UWorld* World = GetWorld();
	if (!World || !bActive) return TEXT("DINK LANDFORMS AUDIT: landforms off");
	struct FRow { float Diff; FString Text; };
	TArray<FRow> Rows;
	int32 Checked = 0, Off = 0, Instances = 0, InstOff = 0;
	auto Check = [&](const FString& Name, int32 Screen, const FVector& Base, float ExpectLift)
	{
		const float Ground = FMath::Max(HeightCmAt(FVector2D(Base)), 0.f);   // actors are never drawn below 0
		const float Diff = float(Base.Z - ExpectLift) - Ground;
		return TPair<float, FString>(Diff, FString::Printf(TEXT("%s SCR_%03d base %.1f ground %.1f diff %+.1f cm"), *Name, Screen, Base.Z - ExpectLift, Ground, Diff));
	};
	// actors: their imported base was 0 above the flat sheet, so their base now must equal the ground under them; their
	// invisible collision must not have moved (visual layer: what the simulation meets stays on the 1997 floor)
	int32 Held = 0, Lifted = 0;
	for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
	{
		if (!Data.Screens.Contains(It->ScreenNumber)) continue;
		++Checked;
		TInlineComponentArray<UPrimitiveComponent*> Prims(*It);
		for (const UPrimitiveComponent* P : Prims)
		{
			if (!P || P->GetCollisionEnabled() == ECollisionEnabled::NoCollision) continue;
			if (P->ComponentHasTag(DinkLandforms::FlatTag)) ++Held; else if (StaysFlat(*P) == false && It->ActorHasTag(DinkLandforms::LiftedTag)) ++Lifted;
		}
		const TPair<float, FString> R = Check(It->GetName(), It->ScreenNumber, It->GetActorLocation(), 0.f);
		if (FMath::Abs(R.Key) > 2.f) { ++Off; Rows.Add({R.Key, R.Value}); }
	}
	for (TActorIterator<ADinkGreyboxScreen> It(World); It; ++It)
	{
		if (!Data.Screens.Contains(It->ScreenNumber)) continue;
		TInlineComponentArray<UInstancedStaticMeshComponent*> ISMs(*It);
		for (UInstancedStaticMeshComponent* ISM : ISMs)
		{
			for (int32 I = 0; ISM && I < ISM->GetInstanceCount(); ++I)
			{
				FTransform T;
				ISM->GetInstanceTransform(I, T, true);
				++Instances;
				// a card's centre sits offset_z above its placement point; compare the lift the ground asks for
				const float* Lift = nullptr;
				for (const auto& Pair : DecorLift) if (Pair.Key.Get() == ISM && Pair.Value.IsValidIndex(I)) Lift = &Pair.Value[I];
				const float Ground = HeightCmAt(FVector2D(T.GetLocation()));
				const float Diff = (Lift ? *Lift : 0.f) - Ground;
				if (FMath::Abs(Diff) > 2.f)
				{
					++InstOff;
					Rows.Add({Diff, FString::Printf(TEXT("%s instance %d SCR_%03d lift %.1f ground %.1f diff %+.1f cm"), *ISM->GetName(), I, It->ScreenNumber, Lift ? *Lift : 0.f, Ground, Diff)});
				}
			}
		}
	}
	Rows.Sort([](const FRow& A, const FRow& B) { return FMath::Abs(A.Diff) > FMath::Abs(B.Diff); });
	FString Out = FString::Printf(TEXT("DINK LANDFORMS AUDIT: %d placement actors on %d landforms screens, %d off the ground by more than 2 cm; %d decor instances, %d off; %d screens built; collision held flat %d, visible colliding geometry lifted %d"),
		Checked, Data.Screens.Num(), Off, Instances, InstOff, Built.Num(), Held, Lifted);
	for (int32 I = 0; I < Rows.Num() && I < MaxRows; ++I) Out += TEXT("\nDINK LANDFORMS AUDIT ROW: ") + Rows[I].Text;
	return Out;
}

static FAutoConsoleCommandWithWorldAndArgs GDinkLandformsAuditCommand(
	TEXT("dink.LandformsAudit"),
	TEXT("Landforms review: placement actors and decor instances of every landforms screen against the ground under them; the probe's height at the player."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		const UDinkLandformsSubsystem* L = World ? World->GetSubsystem<UDinkLandformsSubsystem>() : nullptr;
		if (!L) return;
		UE_LOG(LogDink, Display, TEXT("%s"), *L->Audit(Args.Num() > 0 ? FCString::Atoi(*Args[0]) : 40));
		if (const APlayerController* PC = World->GetFirstPlayerController())
		{
			if (const APawn* Pawn = PC->GetPawn())
			{
				const FVector P = Pawn->GetActorLocation();
				UE_LOG(LogDink, Display, TEXT("DINK LANDFORMS AUDIT: player at (%.0f, %.0f, %.1f), ground %.1f cm, player surface %.1f cm"), P.X, P.Y, P.Z, L->HeightCmAt(FVector2D(P)), DinkLandforms::HeightCm(World, FVector2D(P)));
			}
		}
	}));
