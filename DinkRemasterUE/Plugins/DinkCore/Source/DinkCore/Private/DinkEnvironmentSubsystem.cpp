#include "DinkEnvironmentSubsystem.h"
#include "DinkWorldLifeSubsystem.h"
#include "DinkWeather.h"
#include "Components/SceneCaptureComponent2D.h"
#include "DinkGrassWindow.h"
#include "DinkFamilyAnchor.h"
#include "Tasks/Pipe.h"
#include "DinkLandforms.h"
#include "DinkHorizon.h"
#include "DinkChasm.h"
#include "DinkTerrainFit.h"
#include "DinkPerfScope.h"
#include "DinkScreenIndex.h"
#include "DinkEnvMeshSwap.h"
#if WITH_EDITOR
#include "AssetCompilingManager.h"
#endif
#include "Misc/App.h"
#include "RenderTimer.h"
#include "DynamicRHI.h"
#include "DinkCoreModule.h"
#include "DinkCollision.h"
#include "DinkPlayerBlockers.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Greybox/DinkScreenVolume.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "DinkArtFamilySubsystem.h"
#include "Components/PostProcessComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/LocalFogVolumeComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/ExponentialHeightFog.h"
#include "Components/VolumetricCloudComponent.h"
#include "UObject/UObjectIterator.h"
#include "Engine/SkyLight.h"
#include "Components/SkyLightComponent.h"
#include "DinkInstanceOriginsComponent.h"
#include "DinkOriginComponent.h"
#include "UObject/UnrealType.h"
#include "Components/StaticMeshComponent.h"
#include "Components/MaterialBillboardComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/DecalComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "PhysicsEngine/BodySetup.h"
#include "Engine/World.h"
#include "ContentStreaming.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialParameterCollection.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/Base64.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Greybox/DinkWarpComponent.h"
#include "ProceduralMeshComponent.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/Texture2D.h"
#if WITH_EDITOR
#include "TextureCompiler.h"
#endif
#include "Engine/Texture.h"

// Set per effects-quality level by Config/DefaultScalability.ini, so it must be a scalability variable: without the flag the engine
// ignored the ini line and raised an ensure at every start of the packaged game (playthrough QA, 15 Nov 2026).
static TAutoConsoleVariable<float> CVarDinkGrassDensity(TEXT("dink.GrassDensity"), 1.f,
	TEXT("Multiplier on the configured meadow grass scatter density (0 = no scatter)."), ECVF_Scalability);
static TAutoConsoleVariable<int32> CVarDinkInteriorExposure(TEXT("dink.InteriorExposure"), 1,
	TEXT("1 = open the exposure and lift shadows on indoor screens (presentation only)."));
static TAutoConsoleVariable<float> CVarDinkInteriorExposureBias(TEXT("dink.InteriorExposureBias"), -0.5f,
	TEXT("Exposure compensation (EV) on indoor screens while dink.InteriorExposure is on."));
static TAutoConsoleVariable<int32> CVarDinkPreloadScenery(TEXT("dink.PreloadScenery"), 1,
	TEXT("Prepare static scenery and ground before play. Set to 0 at launch for lower-memory streaming."));
static TAutoConsoleVariable<float> CVarDinkGrassBudgetMs(TEXT("dink.Perf.GrassBudgetMs"), 3.f,
	TEXT("Target game-thread milliseconds for ground cover each frame. Always finish the foreground and at least one missing cell."));
static TAutoConsoleVariable<float> CVarDinkGrassIdleBoostMs(TEXT("dink.Perf.GrassIdleBoostMs"), 1.f,
	TEXT("Extra ground-cover milliseconds when stationary. Cold arrivals can use up to 3 ms, or 6 ms for finished batches on render-bound frames. Zero keeps the moving budget."));
static TAutoConsoleVariable<float> CVarDinkWind(TEXT("dink.Wind"), 1.f,
	TEXT("Foliage wind strength (0 = still). Drives the Wind scalar of MPC_Dink_Environment."));
static TAutoConsoleVariable<int32> CVarDinkIndoorEnv(TEXT("dink.IndoorEnv"), 1,
	TEXT("1 = indoor screens get the enclosing shell, black backdrop, interior lights and fixed exposure (presentation only)."));
static TAutoConsoleVariable<float> CVarDinkIndoorLight(TEXT("dink.IndoorLight"), 1.f,
	TEXT("Multiplier on every light of the indoor set (review). Applied when the set is built."));
static TAutoConsoleVariable<float> CVarDinkIndoorEV(TEXT("dink.IndoorEV"), 0.f,
	TEXT("Added to the configured fixed indoor exposure (EV, review)."));
static TAutoConsoleVariable<int32> CVarDinkTownHouses(TEXT("dink.TownHouses"), 1,
	TEXT("1 = town screens show the assembled house kit of town_houses.json instead of their sprite cards (visual only; read when a screen comes into range)."));
static TAutoConsoleVariable<float> CVarDinkOutdoorMinEV(TEXT("dink.OutdoorMinEV"), -.3f,
	TEXT("Darkest scene brightness (EV) the outdoor exposure adapts to: deep forest shade stays shade instead of being lifted to white. -8 = no floor."));
// Under a closed canopy the shade is filled instead of the whole picture being pushed up: that burnt the sunlit leaves white.
static TAutoConsoleVariable<float> CVarDinkCanopyBias(TEXT("dink.CanopyBias"), -.4f, TEXT("Exposure compensation (EV) under a closed canopy."));
static TAutoConsoleVariable<float> CVarDinkCanopyFloorEV(TEXT("dink.CanopyFloorEV"), -1.6f, TEXT("dink.OutdoorMinEV under a closed canopy."));
static TAutoConsoleVariable<float> CVarDinkCanopyShadows(TEXT("dink.CanopyShadows"), .58f, TEXT("Local exposure shadow contrast under a closed canopy (1 = as rendered, lower lifts the shade)."));
static TAutoConsoleVariable<float> CVarDinkOutdoorShadows(TEXT("dink.OutdoorShadows"), .55f, TEXT("Local exposure shadow contrast in the open: shade under a single tree or behind a wall stays readable in full sun."));
static TAutoConsoleVariable<float> CVarDinkOutdoorSky(TEXT("dink.OutdoorSky"), .12f, TEXT("Lumen skylight leaking in the open: grass in the shade of a house is dim, not black."));
static TAutoConsoleVariable<float> CVarDinkCanopySky(TEXT("dink.CanopySky"), .08f, TEXT("Share of the sky light that reaches the ground under a closed canopy past the trees (Lumen skylight leaking)."));
static TAutoConsoleVariable<float> CVarDinkSnowExposure(TEXT("dink.SnowExposure"), 1.f,
	TEXT("Multiplier of the exposure compensation on screens of snow and ice (environment.json `snow_exposure`; 0 = off). The automatic exposure meters a white screen down to middle grey; the compensation keeps snow white."));
static TAutoConsoleVariable<int32> CVarDinkWoodland(TEXT("dink.Woodland"), 1,
	TEXT("Forest floor, pine shading and metering under the canopy. Set before world load."));
static TAutoConsoleVariable<int32> CVarDinkForest(TEXT("dink.Forest"), 1,
	TEXT("1 = trees stand on the unwalkable forest-canopy tiles (ground_classes.json `trees`; visual only; read when a screen comes into range)."));
static TAutoConsoleVariable<int32> CVarDinkRelief(TEXT("dink.Relief"), 1,
	TEXT("Rock standing on cliff, rock-mass and cave-wall tiles (ground_classes.json `relief`; visual only, no collision): 0 = off, 1 = only where the 1997 hardness blocks the ground (default), 2 = also in enclosed pockets no walking player can enter. Read when a screen comes into range."));
static TAutoConsoleVariable<int32> CVarDinkWaterTiles(TEXT("dink.WaterTiles"), 1,
	TEXT("1 = a water surface lies over the water tiles of screens whose collision has no water fill (ground_classes.json `water_tiles`; visual only; read when a screen comes into range)."));
static TAutoConsoleVariable<int32> CVarDinkIndoorLitCards(TEXT("dink.IndoorLitCards"), 1,
	TEXT("1 = sprite cards on indoor screens are lit by the scene lights instead of glowing unlit (read when the indoor set is built)."));
static TAutoConsoleVariable<int32> CVarDinkStateSwaps(TEXT("dink.StateSwaps"), 1,
	TEXT("1 = swapped-in meshes follow their screen's &vision (the burnt cottage). Read-only on the game state."));
static TAutoConsoleVariable<int32> CVarDinkGroundTint(TEXT("dink.GroundTint"), 1,
	TEXT("1 = the meadow terrain layer is tinted toward the grass carpet's colour (environment.json grass.ground_tint; read once at startup)."));
static TAutoConsoleVariable<int32> CVarDinkShoreDressing(TEXT("dink.ShoreDressing"), 1,
	TEXT("Small stone and vegetation groups along the drawn waterline. Read at world start."));
static TAutoConsoleVariable<int32> CVarDinkBackdrop(TEXT("dink.Backdrop"), 1,
	TEXT("1 = the far terrain skirt and hill ring follow the camera."));

namespace
{
	uint32 Hash3(uint32 A, uint32 B, uint32 C)
	{
		uint32 H = A * 0x9E3779B1u ^ (B + 0x7F4A7C15u) * 0x85EBCA6Bu ^ (C + 0x165667B1u) * 0xC2B2AE35u;
		H ^= H >> 15; H *= 0x2C1B3C6Du; H ^= H >> 12; H *= 0x297A2D39u; H ^= H >> 15;
		return H;
	}
	float Unit(uint32 H) { return float(H & 0xFFFFFF) / float(0x1000000); }
}

bool UDinkEnvironmentSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UDinkEnvironmentSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDinkEnvironmentSubsystem, STATGROUP_Tickables);
}

int32 UDinkEnvironmentSubsystem::GetGrassInstanceCount() const
{
	int32 Count = 0;
	for (const auto& Pair : GrassCells) for (const UInstancedStaticMeshComponent* C : Pair.Value.Components) if (C) Count += C->GetInstanceCount();
	return Count;
}

void UDinkEnvironmentSubsystem::LoadConfig()
{
	const FString Dir = FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/");
	FString Text;
	TSharedPtr<FJsonObject> Root;
	auto LoadMeshes = [](const TSharedPtr<FJsonObject>& Object, const TCHAR* Key, TArray<TObjectPtr<UStaticMesh>>& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Rows = nullptr;
		if (!Object->TryGetArrayField(Key, Rows) || !Rows) return;
		for (const TSharedPtr<FJsonValue>& V : *Rows)
		{
			const FString Path = V->AsString();
			if (!FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) continue; // wired by name: used when it exists
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) Out.Add(M);
		}
	};
	if (FFileHelper::LoadFileToString(Text, *(Dir + TEXT("environment.json")))
		&& FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) && Root.IsValid())
	{
		const TSharedPtr<FJsonObject>* Grass = nullptr;
		if (Root->TryGetObjectField(TEXT("grass"), Grass) && Grass)
		{
			double Number = 0.0;
			if ((*Grass)->TryGetNumberField(TEXT("density_per_m2"), Number)) GrassDensityPerM2 = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("accent_density_per_m2"), Number)) AccentDensityPerM2 = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("min_cover"), Number)) GrassMinCover = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("scale_min"), Number)) GrassScaleMin = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("scale_max"), Number)) GrassScaleMax = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("far_cm"), Number)) GrassFarCm = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("shadow_cm"), Number)) GrassShadowCm = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("lean_deg"), Number)) GrassLeanDeg = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("height_min"), Number)) GrassHeightMin = float(Number);
			if ((*Grass)->TryGetNumberField(TEXT("height_max"), Number)) GrassHeightMax = float(Number);
			// the dense patch meshes win when they are imported; the clump meshes are the fallback
			LoadMeshes(*Grass, TEXT("preferred_meshes"), GrassMeshes);
			if (GrassMeshes.IsEmpty()) LoadMeshes(*Grass, TEXT("meshes"), GrassMeshes);
			// the taller upright patches replace the stretched low ones as soon as they are imported (wired by name)
			if (GrassMeshes.ContainsByPredicate([](const UStaticMesh* M) { return M->GetName().Contains(TEXT("GrassPatch_Tall")); }))
			{
				GrassMeshes.RemoveAll([](const UStaticMesh* M) { return !M->GetName().Contains(TEXT("GrassPatch_Tall")); });
				if ((*Grass)->TryGetNumberField(TEXT("tall_height_min"), Number)) GrassHeightMin = float(Number); else GrassHeightMin = 0.9f;
				if ((*Grass)->TryGetNumberField(TEXT("tall_height_max"), Number)) GrassHeightMax = float(Number); else GrassHeightMax = 1.2f;
			}
			if ((*Grass)->TryGetNumberField(TEXT("field_variation"), Number)) GrassFieldVariation = float(Number);
				// roles, wired by name: short turf where the field is worn or grazed, dry drifts, rank tufts along things
				LoadMeshes(*Grass, TEXT("short_meshes"), GrassShortMeshes);
				LoadMeshes(*Grass, TEXT("dry_meshes"), GrassDryMeshes);
				LoadMeshes(*Grass, TEXT("rank_meshes"), GrassRankMeshes);
				if ((*Grass)->TryGetNumberField(TEXT("rank_density_per_m2"), Number)) RankDensityPerM2 = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("rank_reach_cm"), Number)) RankReachCm = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("wear_reach_cm"), Number)) WearReachCm = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("dry_share"), Number)) DryShare = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("accent_cluster"), Number)) AccentCluster = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("field_scale"), Number)) GrassFieldScale = float(Number);
				GrassFieldFootprint = GrassFieldScale;
				if ((*Grass)->TryGetNumberField(TEXT("field_footprint"), Number)) GrassFieldFootprint = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("rank_edge_share"), Number)) RankEdgeShare = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("short_reach_cm"), Number)) ShortReachCm = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("clear_max_height_cm"), Number)) ClearMaxHeightCm = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("clear_max_span_cm"), Number)) ClearMaxSpanCm = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("clear_reach_cm"), Number)) ClearReachCm = float(Number);
				if ((*Grass)->TryGetNumberField(TEXT("edge_feather"), Number)) EdgeFeather = FMath::Clamp(float(Number), 0.f, 1.f);
				(*Grass)->TryGetStringField(TEXT("layer"), GrassLayer);
				const TArray<TSharedPtr<FJsonValue>>* TintValues = nullptr;
				if ((*Grass)->TryGetArrayField(TEXT("ground_tint"), TintValues) && TintValues && TintValues->Num() == 3)
				{
					GroundTint = FLinearColor(float((*TintValues)[0]->AsNumber()), float((*TintValues)[1]->AsNumber()), float((*TintValues)[2]->AsNumber()));
					bGroundTint = !GroundTint.Equals(FLinearColor::White);
				}
			LoadMeshes(*Grass, TEXT("accent_meshes"), AccentMeshes);
			for (int32 Kind = 0; Kind < AccentMeshes.Num(); ++Kind)
				if (AccentMeshes[Kind]->GetName().Contains(TEXT("Flowers"))) FlowerKinds.Add(Kind);
		}
	}
	if (Root.IsValid())
	{
		auto Colour = [](const TSharedPtr<FJsonObject>& Object, const TCHAR* Key, FLinearColor& Out)
		{
			const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
			if (Object->TryGetArrayField(Key, Values) && Values && Values->Num() == 3)
				Out = FLinearColor(float((*Values)[0]->AsNumber()), float((*Values)[1]->AsNumber()), float((*Values)[2]->AsNumber()));
		};
		auto Number = [](const TSharedPtr<FJsonObject>& Object, const TCHAR* Key, float& Out)
		{
			double V = 0.0;
			if (Object->TryGetNumberField(Key, V)) Out = float(V);
		};
		const TSharedPtr<FJsonObject>* Indoor = nullptr;
		if (Root->TryGetObjectField(TEXT("indoor"), Indoor) && Indoor)
		{
			const TSharedPtr<FJsonObject>* Edges = nullptr;
			const TSharedPtr<FJsonObject>* Rooms = nullptr;
			if ((*Indoor)->TryGetObjectField(TEXT("room_edges"), Edges) && (*Edges)->TryGetObjectField(TEXT("rooms"), Rooms))
			{
				for (const auto& Pair : (*Rooms)->Values)
				{
					const TSharedPtr<FJsonObject>* Row = nullptr;
					if (!Pair.Value->TryGetObject(Row)) continue;
					auto Four = [&](const TCHAR* Key)
					{
						const TArray<TSharedPtr<FJsonValue>>* V = nullptr;
						if (!(*Row)->TryGetArrayField(Key, V) || V->Num() != 4) return FLinearColor(-900.f,-900.f,-900.f,-900.f);
						return FLinearColor((*V)[0]->AsNumber(), (*V)[1]->AsNumber(), (*V)[2]->AsNumber(), (*V)[3]->AsNumber());
					};
					FRoomEdge Edge{Four(TEXT("room")), Four(TEXT("wing")), Four(TEXT("door")), Four(TEXT("portal"))};
					(*Row)->TryGetBoolField(TEXT("stone"), Edge.bStone);
					(*Row)->TryGetBoolField(TEXT("empty"), Edge.bEmpty);
					(*Row)->TryGetBoolField(TEXT("carved"), Edge.bCarved);
					if (Edge.bEmpty || (Edge.Room.B > Edge.Room.R && Edge.Room.A > Edge.Room.G))
						RoomEdges.Add(FCString::Atoi(*Pair.Key), Edge);
				}
			}
			Number(*Indoor, TEXT("ceiling_cm"), IndoorCeilingCm);
			Number(*Indoor, TEXT("margin_cm"), IndoorMarginCm);
			Number(*Indoor, TEXT("backdrop_height_cm"), IndoorBackdropCm);
			Number(*Indoor, TEXT("ceiling_tile_cm"), IndoorCeilingTileCm);
			const TArray<TSharedPtr<FJsonValue>>* Skip = nullptr;
			if ((*Indoor)->TryGetArrayField(TEXT("skip_screens"), Skip) && Skip) for (const auto& V : *Skip) IndoorSkipScreens.Add(int32(V->AsNumber()));
			if ((*Indoor)->TryGetArrayField(TEXT("open_air_rooms"), Skip) && Skip) for (const auto& V : *Skip) OpenAirRooms.Add(int32(V->AsNumber()));
			FString BlackPath;
			if ((*Indoor)->TryGetStringField(TEXT("black_material"), BlackPath) && FPackageName::DoesPackageExist(BlackPath.Left(BlackPath.Find(TEXT(".")))))
				IndoorBlack = LoadObject<UMaterialInterface>(nullptr, *BlackPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
			auto Look = [&](const TCHAR* Key, FDinkIndoorLook& L)
			{
				const TSharedPtr<FJsonObject>* O = nullptr;
				if (!(*Indoor)->TryGetObjectField(Key, O) || !O) return;
				Number(*O, TEXT("exposure_ev"), L.ExposureEV);
				Number(*O, TEXT("ambient_intensity"), L.AmbientIntensity);
				Colour(*O, TEXT("ambient_colour"), L.AmbientColour);
				double Count = 0.0;
				if ((*O)->TryGetNumberField(TEXT("lamps_per_screen"), Count)) L.LampsPerScreen = int32(Count);
				Number(*O, TEXT("lamp_intensity"), L.LampIntensity);
				Number(*O, TEXT("lamp_radius_cm"), L.LampRadiusCm);
				Number(*O, TEXT("lamp_height_cm"), L.LampHeightCm);
				Colour(*O, TEXT("lamp_colour"), L.LampColour);
				(*O)->TryGetBoolField(TEXT("lamps_at_walls"), L.bLampsAtWalls);
				Number(*O, TEXT("fog_density"), L.FogDensity);
				Number(*O, TEXT("fill_intensity"), L.FillIntensity);
				Colour(*O, TEXT("fill_colour"), L.FillColour);
				Number(*O, TEXT("ceiling_cm"), L.CeilingCm);
				(*O)->TryGetStringField(TEXT("ceiling_material"), L.CeilingMaterial);
				(*O)->TryGetStringField(TEXT("ceiling_wall_class"), L.CeilingWallClass);
				const TArray<TSharedPtr<FJsonValue>>* Rooms = nullptr;
				if ((*O)->TryGetArrayField(TEXT("ceiling_screens"), Rooms))
					for (const auto& Room : *Rooms) L.CeilingScreens.Add(int32(Room->AsNumber()));
				auto ReadPoints = [&](const TCHAR* Field, TMap<int32, TArray<FVector2D>>& Dest, bool bNeedsCeiling)
				{
					const TSharedPtr<FJsonObject>* Groups = nullptr;
					if (!(*O)->TryGetObjectField(Field, Groups) || !Groups) return;
					for (const auto& Pair : (*Groups)->Values)
					{
						const int32 RoomNumber = FCString::Atoi(*Pair.Key);
						const TArray<TSharedPtr<FJsonValue>>* Points = nullptr;
						if (RoomNumber <= 0 || (bNeedsCeiling && !L.CeilingScreens.Contains(RoomNumber)) || !Pair.Value->TryGetArray(Points)) continue;
						for (const auto& Point : *Points)
						{
							const TArray<TSharedPtr<FJsonValue>>* XY = nullptr;
							double X, Y;
							if (Point->TryGetArray(XY) && XY->Num() == 2 && (*XY)[0]->TryGetNumber(X) && (*XY)[1]->TryGetNumber(Y)
								&& X >= 0.0 && X < 600.0 && Y >= 0.0 && Y < 400.0)
								Dest.FindOrAdd(RoomNumber).Emplace(X, Y);
						}
					}
				};
				ReadPoints(TEXT("lanterns_px"), L.LanternPositions, true);
				ReadPoints(TEXT("lava_px"), L.LavaPositions, false);
				Number(*O, TEXT("lava_intensity"), L.LavaIntensity);
				Number(*O, TEXT("lava_radius_cm"), L.LavaRadiusCm);
				Number(*O, TEXT("lava_roof_cm"), L.LavaRoofCm);
				Colour(*O, TEXT("lava_colour"), L.LavaColour);
				(*O)->TryGetBoolField(TEXT("ceiling_lamp_light"), L.bCeilingLampLight);
				Number(*O, TEXT("lamp_source_cm"), L.LampSourceCm);
				const TSharedPtr<FJsonObject>* Dress = nullptr;
				if ((*O)->TryGetObjectField(TEXT("dress"), Dress) && Dress)
				{
					auto Paths = [](const TSharedPtr<FJsonObject>& Object, const TCHAR* Field, TArray<FString>& Out)
					{
						const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
						FString Path;
						if (Object->TryGetArrayField(Field, List) && List)
							for (const auto& V : *List) if (V->TryGetString(Path) && Path.StartsWith(TEXT("/Game/")) && FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) Out.Add(Path);
					};
					const TSharedPtr<FJsonObject>* Heads = nullptr;
					if ((*Dress)->TryGetObjectField(TEXT("wall_heads"), Heads) && Heads)
						for (const auto& Pair : (*Heads)->Values) Paths(*Heads, *Pair.Key, L.WallHeads.FindOrAdd(FName(*Pair.Key)));
					Paths(*Dress, TEXT("outer_walls"), L.OuterWalls);
					Paths(*Dress, TEXT("beams"), L.Beams);
					Paths(*Dress, TEXT("joists"), L.Joists);
					Paths(*Dress, TEXT("rubble"), L.Rubble);
					Number(*Dress, TEXT("outer_out_cm"), L.OuterOutCm);
					Number(*Dress, TEXT("ceiling_cm"), L.DressCeilingCm);
					Number(*Dress, TEXT("beam_spacing_cm"), L.BeamSpacingCm);
					Number(*Dress, TEXT("joist_spacing_cm"), L.JoistSpacingCm);
					Number(*Dress, TEXT("beam_scale"), L.BeamScale);
					Number(*Dress, TEXT("joist_scale"), L.JoistScale);
					Number(*Dress, TEXT("beam_drop_cm"), L.BeamDropCm);
					Number(*Dress, TEXT("fog_density"), L.DressFogDensity);
					(*Dress)->TryGetBoolField(TEXT("beam_lamp_light"), L.bBeamLampLight);
					(*Dress)->TryGetStringField(TEXT("floor_material"), L.FloorMaterial);
					double Share = 0.0;
					if ((*Dress)->TryGetNumberField(TEXT("rubble_share"), Share)) L.RubbleShare = int32(Share);
					const TArray<TSharedPtr<FJsonValue>>* SkipDress = nullptr;
					if ((*Dress)->TryGetArrayField(TEXT("skip_screens"), SkipDress) && SkipDress) for (const auto& V : *SkipDress) L.DressSkipScreens.Add(int32(V->AsNumber()));
					const TSharedPtr<FJsonObject>* Furnish = nullptr;
					if ((*Dress)->TryGetObjectField(TEXT("furnish"), Furnish) && Furnish)
					{
						auto Pieces = [&](const TCHAR* Field, TArray<FDinkIndoorLook::FWallPiece>& Out)
						{
							const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
							if (!(*Furnish)->TryGetArrayField(Field, List) || !List) return;
							for (const TSharedPtr<FJsonValue>& V : *List)
							{
								const TSharedPtr<FJsonObject> Row = V->AsObject();
								FDinkIndoorLook::FWallPiece Piece;
								if (!Row || !Row->TryGetStringField(TEXT("mesh"), Piece.Mesh)) continue;
								Number(Row, TEXT("width_cm"), Piece.Width);
								Number(Row, TEXT("bottom_cm"), Piece.Bottom);
								Number(Row, TEXT("top_cm"), Piece.Top);
								Number(Row, TEXT("depth_cm"), Piece.Depth);
								double Limit = 0.0;
								if (Row->TryGetNumberField(TEXT("limit"), Limit)) Piece.Limit = int32(Limit);
								Out.Add(MoveTemp(Piece));
							}
						};
						Pieces(TEXT("windows"), L.Windows);
						Pieces(TEXT("wall_pieces"), L.WallPieces);
						const TArray<TSharedPtr<FJsonValue>>* RugRows = nullptr;
						if ((*Furnish)->TryGetArrayField(TEXT("rugs"), RugRows) && RugRows)
							for (const TSharedPtr<FJsonValue>& V : *RugRows)
							{
								const TSharedPtr<FJsonObject> Row = V->AsObject();
								const TArray<TSharedPtr<FJsonValue>>* Extent = nullptr;
								FDinkIndoorLook::FRug Rug;
								if (!Row || !Row->TryGetStringField(TEXT("mesh"), Rug.Mesh)) continue;
								if (Row->TryGetArrayField(TEXT("size_cm"), Extent) && Extent && Extent->Num() == 2) Rug.Size = FVector2D((*Extent)[0]->AsNumber(), (*Extent)[1]->AsNumber());
								L.Rugs.Add(MoveTemp(Rug));
							}
						double Wanted = 0.0;
						if ((*Furnish)->TryGetNumberField(TEXT("windows_per_room"), Wanted)) L.WindowsPerRoom = int32(Wanted);
						if ((*Furnish)->TryGetNumberField(TEXT("pieces_per_room"), Wanted)) L.PiecesPerRoom = int32(Wanted);
						Number(*Furnish, TEXT("window_light"), L.WindowLight);
						Colour(*Furnish, TEXT("window_colour"), L.WindowColour);
						auto Numbers = [&](const TCHAR* Field, TSet<int32>& Out)
						{
							const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
							if ((*Furnish)->TryGetArrayField(Field, List) && List) for (const TSharedPtr<FJsonValue>& V : *List) Out.Add(int32(V->AsNumber()));
						};
						Numbers(TEXT("bare_screens"), L.BareScreens);
						Numbers(TEXT("windowless_screens"), L.WindowlessScreens);
					}
				}
			};
			Look(TEXT("interior"), InteriorLook);
			Look(TEXT("dungeon"), DungeonLook);
			auto IndoorMaterial = [&](const TCHAR* Key) -> UMaterialInterface*
			{
				FString Path;
				if (!(*Indoor)->TryGetStringField(Key, Path) || !FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) return nullptr;
				return LoadObject<UMaterialInterface>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
			};
			LitCardMaterial = IndoorMaterial(TEXT("lit_card_material"));
			FlameMaterial = IndoorMaterial(TEXT("flame_material"));
			TorchFlameMaterial = IndoorMaterial(TEXT("torch_flame_material"));
			const TSharedPtr<FJsonObject>* Props = nullptr;
			if ((*Indoor)->TryGetObjectField(TEXT("props"), Props) && Props)
			{
				for (const auto& Pair : (*Props)->Values)
				{
					const TSharedPtr<FJsonObject>* Row = nullptr;
					if (!Pair.Value->TryGetObject(Row) || !Row) continue;
					FDinkLightProp Prop;
					FString Path;
					// wired by name: the prop stands there once its mesh is imported, the flame burns either way
					if ((*Row)->TryGetStringField(TEXT("mesh"), Path) && FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT(".")))))
					{
						Prop.Mesh = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
						if (Prop.Mesh) LightPropMeshes.Add(Prop.Mesh);
					}
					const TArray<TSharedPtr<FJsonValue>>* V = nullptr;
					if ((*Row)->TryGetArrayField(TEXT("socket_cm"), V) && V && V->Num() == 3) Prop.SocketCm = FVector((*V)[0]->AsNumber(), (*V)[1]->AsNumber(), (*V)[2]->AsNumber());
					if ((*Row)->TryGetArrayField(TEXT("flame_cm"), V) && V && V->Num() == 2) Prop.FlameCm = FVector2D((*V)[0]->AsNumber(), (*V)[1]->AsNumber());
					Number(*Row, TEXT("mount_cm"), Prop.MountCm);
					const TSharedPtr<FJsonObject>* Seats = nullptr;
					if ((*Row)->TryGetObjectField(TEXT("wall_seats"), Seats) && Seats)
					{
						for (const auto& Entry : (*Seats)->Values)
						{
							const TArray<TSharedPtr<FJsonValue>>* Faces = nullptr;
							if (!Entry.Value->TryGetArray(Faces) || !Faces) continue;
							for (const auto& Face : *Faces)
							{
								if (Face->TryGetArray(V) && V && V->Num() == 3)
									Prop.WallSeats.FindOrAdd(FName(*Entry.Key)).Emplace((*V)[0]->AsNumber(), (*V)[1]->AsNumber(), (*V)[2]->AsNumber());
							}
						}
					}
					if ((*Row)->TryGetObjectField(TEXT("wall_offsets_cm"), Seats) && Seats)
					{
						for (const auto& Entry : (*Seats)->Values)
							if (Entry.Value->TryGetArray(V) && V && V->Num() == 2)
								Prop.WallOffsets.Emplace(FString(Entry.Key.ToView()), FVector2D((*V)[0]->AsNumber(), (*V)[1]->AsNumber()));
					}
					LightProps.Add(FName(*FString(Pair.Key.ToView())), Prop);
				}
			}
			const TSharedPtr<FJsonObject>* Fire = nullptr;
			if ((*Indoor)->TryGetObjectField(TEXT("fire"), Fire) && Fire)
			{
				Number(*Fire, TEXT("intensity"), FireIntensity);
				Number(*Fire, TEXT("radius_cm"), FireRadiusCm);
				Colour(*Fire, TEXT("colour"), FireColour);
				const TArray<TSharedPtr<FJsonValue>>* Classes = nullptr;
				if ((*Fire)->TryGetArrayField(TEXT("classes"), Classes) && Classes) for (const auto& V : *Classes) FireClasses.Add(FName(*V->AsString()));
			}
		}
		const TSharedPtr<FJsonObject>* DecalsObject = nullptr;
		if (Root->TryGetObjectField(TEXT("decals"), DecalsObject) && DecalsObject)
		{
			for (const auto& Pair : (*DecalsObject)->Values)
			{
				const TSharedPtr<FJsonObject>* Row = nullptr;
				if (!Pair.Value->TryGetObject(Row) || !Row) continue;
				FDinkDecalClass Decal;
				double Size = 0.0;
				// A zero, negative or non-finite size would hand the renderer's decal pass a degenerate box for good (the screens'
				// ground decals are never removed): such a row keeps the default size.
				if ((*Row)->TryGetNumberField(TEXT("size_cm"), Size) && FMath::IsFinite(Size) && Size >= 1.0) Decal.SizeCm = float(Size);
				const TArray<TSharedPtr<FJsonValue>>* Paths = nullptr;
				if ((*Row)->TryGetArrayField(TEXT("materials"), Paths) && Paths)
				{
					for (const auto& V : *Paths)
					{
						const FString Path = V->AsString();
						if (!FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) continue;
						if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) { Decal.Materials.Add(M); DecalMaterials.Add(M); }
					}
				}
				const TSharedPtr<FJsonObject>* Pictures = nullptr;
				if ((*Row)->TryGetObjectField(TEXT("pictures"), Pictures) && Pictures)
				{
					for (const auto& Pic : (*Pictures)->Values)
					{
						// key "<sequence>_<frame>"
						FString Seq, Frame;
						const FString Key(Pic.Key.ToView());
						const FString Path = Pic.Value->AsString();
						if (!Key.Split(TEXT("_"), &Seq, &Frame) || !FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) continue;
						if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) { Decal.Pictures.Add(FCString::Atoi(*Seq) * 100 + FCString::Atoi(*Frame), M); DecalMaterials.Add(M); }
					}
				}
				if (!Decal.Materials.IsEmpty() || !Decal.Pictures.IsEmpty()) DecalClasses.Add(FName(*FString(Pair.Key.ToView())), MoveTemp(Decal));
			}
		}
		const TSharedPtr<FJsonObject>* SkyObject = nullptr;
		if (Root->TryGetObjectField(TEXT("sky"), SkyObject) && SkyObject)
		{
			const FLinearColor Before = SkyTint;
			Colour(*SkyObject, TEXT("tint"), SkyTint);
			bSkyTint = !SkyTint.Equals(Before);
		}
		const TSharedPtr<FJsonObject>* Burn = nullptr;
		if (Root->TryGetObjectField(TEXT("burnable"), Burn) && Burn)
		{
			FString Text2;
			if ((*Burn)->TryGetStringField(TEXT("class"), Text2)) BurnClass = FName(*Text2);
			double Seq = 0.0;
			if ((*Burn)->TryGetNumberField(TEXT("burn_sequence"), Seq)) BurnSequence = int32(Seq);
			const TArray<TSharedPtr<FJsonValue>>* Scripts = nullptr;
			if ((*Burn)->TryGetArrayField(TEXT("scripts"), Scripts) && Scripts) for (const auto& V : *Scripts) BurnScripts.Add(FName(*V->AsString()));
			auto Mesh = [&](const TCHAR* Key) -> UStaticMesh*
			{
				FString Path;
				if (!(*Burn)->TryGetStringField(Key, Path) || !FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) return nullptr;
				return LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
			};
			(*Burn)->TryGetBoolField(TEXT("show_card"), bBurnShowCard);
			BurnBeforeMesh = Mesh(TEXT("before_mesh"));
			BurnAfterMesh = Mesh(TEXT("burnt_mesh"));
			BurnEntranceMesh = Mesh(TEXT("entrance_mesh"));
			if ((*Burn)->TryGetStringField(TEXT("fire_material"), Text2))
				BurnFire = LoadObject<UMaterialInterface>(nullptr, *Text2, nullptr, LOAD_NoWarn | LOAD_Quiet);
		}
		auto SwapMesh = [](const FJsonObject& Object, const TCHAR* Key) -> UStaticMesh*
		{
			FString Path;
			if (!Object.TryGetStringField(Key, Path) || !FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) return nullptr;
			return LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		};
		auto ReadDetails = [&](const FJsonObject& Row, int32 Screen, int32 Vision, TArray<FDinkStateDetail>& Out)
		{
			const TArray<TSharedPtr<FJsonValue>>* Details = nullptr;
			if (Row.TryGetArrayField(TEXT("details"), Details))
			{
				for (const TSharedPtr<FJsonValue>& Value : *Details)
				{
					const TSharedPtr<FJsonObject>* Item = nullptr;
					if (!Value->TryGetObject(Item)) continue;
					UStaticMesh* Mesh = SwapMesh(**Item, TEXT("mesh"));
					const TArray<TSharedPtr<FJsonValue>>* Offset = nullptr;
					double X, Y, Z, Yaw = 0., Scale = 1.;
					(*Item)->TryGetNumberField(TEXT("yaw_deg"), Yaw);
					(*Item)->TryGetNumberField(TEXT("scale"), Scale);
					if (!Mesh || Scale <= 0. || !(*Item)->TryGetArrayField(TEXT("offset_cm"), Offset)
						|| Offset->Num() != 3 || !(*Offset)[0]->TryGetNumber(X)
						|| !(*Offset)[1]->TryGetNumber(Y) || !(*Offset)[2]->TryGetNumber(Z))
					{
						UE_LOG(LogDink, Warning, TEXT("DINK ENV: invalid detail for screen %d vision %d"), Screen, Vision);
						continue;
					}
					Out.Add(FDinkStateDetail{Mesh, FTransform(FRotator(0., Yaw, 0.), FVector(X, Y, Z), FVector(Scale))});
					StateSwapMeshes.Add(Mesh);
				}
			}
		};
		const TSharedPtr<FJsonObject>* Room = nullptr;
		if (Root->TryGetObjectField(TEXT("cottage_fire"), Room) && Room)
			ReadDetails(**Room, 1, 2, CottageDebris);

		const TArray<TSharedPtr<FJsonValue>>* Swaps = nullptr;
		if (Root->TryGetArrayField(TEXT("state_swaps"), Swaps) && Swaps)
		{
			for (const TSharedPtr<FJsonValue>& V : *Swaps)
			{
				const TSharedPtr<FJsonObject>* Row = nullptr;
				if (!V->TryGetObject(Row) || !Row) continue;
				FDinkStateSwap Swap;
				Swap.Screen = (*Row)->GetIntegerField(TEXT("screen"));
				Swap.Vision = (*Row)->GetIntegerField(TEXT("vision"));
				Swap.From = SwapMesh(**Row, TEXT("from"));
				Swap.To = SwapMesh(**Row, TEXT("to"));
				const TArray<TSharedPtr<FJsonValue>>* Classes = nullptr;
				if ((*Row)->TryGetArrayField(TEXT("hide_classes"), Classes) && Classes) for (const auto& C : *Classes) Swap.HideClasses.Add(FName(*C->AsString()));
				if (!Swap.From || !Swap.To) continue;
				ReadDetails(**Row, Swap.Screen, Swap.Vision, Swap.Details);
				StateSwapMeshes.Add(Swap.From); StateSwapMeshes.Add(Swap.To);
				StateSwaps.Add(MoveTemp(Swap));
			}
		}
	}
	Root.Reset();
	if (!GrassMeshes.IsEmpty() && FFileHelper::LoadFileToString(Text, *(Dir + TEXT("layer_cover.json")))
		&& FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) && Root.IsValid())
	{
		CoverW = Root->GetIntegerField(TEXT("w"));
		CoverH = Root->GetIntegerField(TEXT("h"));
		auto Decode = [&](const TCHAR* Key, TMap<int32, TArray<uint8>>& Out)
		{
			const TSharedPtr<FJsonObject>* Rows = nullptr;
			if (CoverW <= 0 || CoverH <= 0 || !Root->TryGetObjectField(Key, Rows) || !Rows) return;
			for (const auto& Pair : (*Rows)->Values)
			{
				TArray<uint8> Bytes;
				if (FBase64::Decode(Pair.Value->AsString(), Bytes) && Bytes.Num() == CoverW * CoverH)
				{
					Out.Add(FCString::Atoi(*FString(Pair.Key.ToView())), MoveTemp(Bytes));
				}
			}
		};
		Decode(TEXT("screens"), Cover);
		if (CVarDinkWoodland.GetValueOnGameThread() && CVarDinkForest.GetValueOnGameThread())
		{
			Decode(TEXT("woodland"), WoodlandCover);
			// A cell can straddle a screen edge. Include both sides even if its centre is in a meadow.
			for (int32 I = 0; I < Screens.Num(); ++I)
			{
				if (!WoodlandCover.Contains(Screens[I].Number) || Screens[I].bIndoor) continue;
				const FBox2D& Bounds = ScreenBounds[I];
				for (int32 Y = FMath::FloorToInt32(Bounds.Min.Y / GrassCellCm); Y <= FMath::FloorToInt32(Bounds.Max.Y / GrassCellCm); ++Y)
					for (int32 X = FMath::FloorToInt32(Bounds.Min.X / GrassCellCm); X <= FMath::FloorToInt32(Bounds.Max.X / GrassCellCm); ++X)
						WoodlandCells.Add(FIntPoint(X, Y));
			}
		}
	}
	// Maps imported before the new shared kit still run with the original ground cover.
	auto Plant = [](const TCHAR* Name)
	{
		const FString Package = FString(TEXT("/Game/Dink/_Generated/Shared/")) + Name;
		return FPackageName::DoesPackageExist(Package) ? LoadObject<UStaticMesh>(nullptr, *(Package + TEXT(".") + Name)) : nullptr;
	};
	Cattails = Plant(TEXT("SM_DinkCattails"));
	Lupines = Plant(TEXT("SM_DinkLupines"));
	Bracken = Plant(TEXT("SM_DinkBracken"));
	LoadTownHouses();
	LoadForest();
	UE_LOG(LogDink, Display, TEXT("DINK ENV: grass roles: %d short, %d dry, %d rank meshes; indoor: lit cards %s, flame %s, %d light props (%d meshes); %d state swaps; town houses on %d screens"),
		GrassShortMeshes.Num(), GrassDryMeshes.Num(), GrassRankMeshes.Num(), LitCardMaterial ? TEXT("yes") : TEXT("no"), FlameMaterial ? TEXT("yes") : TEXT("no"),
		LightProps.Num(), LightPropMeshes.Num(), StateSwaps.Num(), TownScreens.Num());
	UE_LOG(LogDink, Display, TEXT("DINK ENV: grass carpet %d meshes (%s first) at %.2f per m2, %d accent meshes at %.2f per m2, cover for %d screens"),
		GrassMeshes.Num(), GrassMeshes.IsEmpty() ? TEXT("none") : *GrassMeshes[0]->GetName(), GrassDensityPerM2, AccentMeshes.Num(), AccentDensityPerM2, Cover.Num());
}

void UDinkEnvironmentSubsystem::OnWorldBeginPlay(UWorld& World)
{
	Super::OnWorldBeginPlay(World);
	// Headless runs (automation, the gameplay probe) get nothing at all from this subsystem.
	if (!FApp::CanEverRender()) return;
	GatherScreens(World);
	if (Screens.IsEmpty()) return;
	for (TActorIterator<AActor> It(&World); It; ++It)
	{
		// the importer owns its actors' tags and identifies them by key
		if (It->ActorHasTag(TEXT("DinkKey=Env:Backdrop")) || It->ActorHasTag(TEXT("DinkEnvBackdrop"))) Backdrops.Add(*It);
	}
	LoadConfig();
	if (CVarDinkShoreDressing.GetValueOnGameThread()) LoadShoreDressing();
	for (const auto& Backdrop : Backdrops)
		if (Backdrop.IsValid()) DinkHorizon::AddRanges(*Backdrop.Get());
	if (bSkyTint) SetSkyTint(SkyTint);
	WindCollection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Dink/Photoreal/Vegetation/MPC_Dink_Environment.MPC_Dink_Environment"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	Holder = World.SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
	if (!Holder) return;
	USceneComponent* Root = NewObject<USceneComponent>(Holder, TEXT("EnvRoot"));
	Holder->SetRootComponent(Root);
	Root->RegisterComponent();
	// The distant backdrop is below the deepest bed. Match the near sea to
	// the coastal sheets so the ground cannot cast a straight shadow across it.
	if (!Backdrops.IsEmpty())
	{
		TMap<FName, TArray<FDinkScreenCorners>> Sheets;
		for (TActorIterator<ADinkScreenVolume> It(&World); It; ++It)
			if (!It->bIndoor && (It->Sheet == TEXT("mainland") || It->Sheet == TEXT("joppa") || It->Sheet == TEXT("snow_isle")))
				Sheets.FindOrAdd(It->Sheet).Add(It->Corners);
		for (const auto& Sheet : Sheets)
		{
			// 013 is all lake ice at floor level. The ocean is drawn 3 cm above the shore.
			const bool bIce = Sheet.Key == TEXT("snow_isle");
			const TCHAR* Path = bIce ? TEXT("/Game/Dink/_Generated/Screens/SCR_013/MI_Ground_SCR_013.MI_Ground_SCR_013")
				: TEXT("/Game/Dink/_Generated/Screens/SCR_353/MI_Water_SCR_353.MI_Water_SCR_353");
			if (auto* Material = LoadObject<UMaterialInterface>(nullptr, Path, nullptr, LOAD_NoWarn | LOAD_Quiet))
				if (auto* Surface = DinkHorizon::AddSea(*Holder, Sheet.Value, Material, bIce ? 0. : 3.)) OpenSea.Add(Surface);
		}
	}
	if (const auto* Land = World.GetSubsystem<UDinkLandformsSubsystem>(); Land && Land->GetChasmMaterial())
	{
		for (const auto& Pair : Land->GetData().Screens)
			if (!Pair.Value.Chasm.IsEmpty()) DarklandsBounds += Pair.Value.BoundsCm;
		if (DarklandsBounds.bIsValid)
			DarklandsRange = DinkChasm::AddRanges(*Holder, DarklandsBounds.GetCenter(), Land->GetChasmMaterial());
	}
	InteriorExposure = NewObject<UPostProcessComponent>(Holder, TEXT("EnvInteriorExposure"));
	InteriorExposure->SetupAttachment(Root);
	InteriorExposure->bUnbound = true;
	InteriorExposure->bEnabled = false;
	InteriorExposure->Priority = 20.f; // below the active room’s ArtExposure volume (30)
	InteriorExposure->BlendWeight = 1.f;
	FPostProcessSettings& S = InteriorExposure->Settings;
	S.bOverride_AutoExposureBias = true;
	S.AutoExposureBias = CVarDinkInteriorExposureBias.GetValueOnGameThread();
	S.bOverride_AutoExposureMinBrightness = true;
	S.AutoExposureMinBrightness = -8.f;
	S.bOverride_LocalExposureShadowContrastScale = true;
	S.LocalExposureShadowContrastScale = 0.65f;
	S.bOverride_LocalExposureHighlightContrastScale = true;
	S.LocalExposureHighlightContrastScale = 0.8f;
	S.bOverride_LumenSkylightLeaking = true;
	S.LumenSkylightLeaking = 0.03f;
	InteriorExposure->RegisterComponent();
	// snow and ice: a screen of white ground is metered down to grey; this adds the compensation a photographer dials in
	OutdoorExposure = NewObject<UPostProcessComponent>(Holder, TEXT("EnvOutdoorExposure"));
	OutdoorExposure->SetupAttachment(Root);
	OutdoorExposure->bUnbound = true;
	OutdoorExposure->bEnabled = false;
	OutdoorExposure->Priority = 15.f; // below the indoor set (20) and authored room (30)
	OutdoorExposure->BlendWeight = 1.f;
	OutdoorExposure->Settings.bOverride_AutoExposureBias = true;
	OutdoorExposure->Settings.AutoExposureBias = 0.f;
	OutdoorExposure->RegisterComponent();
	bActive = true;
}

void UDinkEnvironmentSubsystem::SetSkyTint(const FLinearColor& Colour)
{
	// the sky light's colour multiplies the captured sky: a touch less blue warms everything the sun does not reach
	for (TActorIterator<ASkyLight> It(GetWorld()); It; ++It)
	{
		if (USkyLightComponent* C = It->GetLightComponent())
		{
			C->SetMobility(EComponentMobility::Movable);
			C->SetLightColor(Colour);
		}
	}
}

static FAutoConsoleCommandWithWorldAndArgs GDinkSkyTintCommand(
	TEXT("dink.SkyTint"), TEXT("dink.SkyTint <r> <g> <b>: colour of the sky light (review; the shipped value is environment.json sky.tint)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		UDinkEnvironmentSubsystem* Env = World ? World->GetSubsystem<UDinkEnvironmentSubsystem>() : nullptr;
		if (Env && Args.Num() == 3) Env->SetSkyTint(FLinearColor(FCString::Atof(*Args[0]), FCString::Atof(*Args[1]), FCString::Atof(*Args[2])));
	}));

void UDinkEnvironmentSubsystem::GatherScreens(UWorld& World)
{
	if (!Screens.IsEmpty()) return;
	for (TActorIterator<ADinkScreenVolume> It(&World); It; ++It)
	{
		FScreenInfo Info;
		Info.Number = It->ScreenNumber;
		Info.Corners = It->Corners;
		Info.GrassProjection.Init(Info.Corners);
		Info.Centre = DinkLayout::MapPixelToUnreal(It->Corners, 300.0, 200.0);
		Info.bIndoor = It->bIndoor;
		Info.InteriorId = It->InteriorId;
		Info.bDungeon = It->Kind == TEXT("dungeon");
		Screens.Add(Info);
		FBox2D Bounds(ForceInit);
		for (const double X : {0.0, 600.0}) for (const double Y : {0.0, 400.0}) Bounds += FVector2D(DinkLayout::MapPixelToUnreal(It->Corners, X, Y));
		ScreenBounds.Add(Bounds);
	}
}

void UDinkEnvironmentSubsystem::LoadGroundColour()
{
	bGroundLoaded = true;
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/ground_colour.json")))
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return;
	GroundW = Root->GetIntegerField(TEXT("w"));
	GroundH = Root->GetIntegerField(TEXT("h"));
	const TSharedPtr<FJsonObject>* Rows = nullptr;
	if (GroundW <= 0 || GroundH <= 0 || !Root->TryGetObjectField(TEXT("screens"), Rows) || !Rows) return;
	for (const auto& Pair : (*Rows)->Values)
	{
		TArray<uint8> Bytes;
		if (FBase64::Decode(Pair.Value->AsString(), Bytes) && Bytes.Num() == GroundW * GroundH * 3) GroundColour.Add(FCString::Atoi(*FString(Pair.Key.ToView())), MoveTemp(Bytes));
	}
}

bool UDinkEnvironmentSubsystem::GroundColourAt(const FVector2D& WorldXY, FLinearColor& Out)
{
	if (!FApp::CanEverRender() || !GetWorld()) return false;
	if (!bGroundLoaded) LoadGroundColour();
	if (GroundColour.IsEmpty()) return false;
	GatherScreens(*GetWorld());
	const TArray<int32>* NearScreens = DinkPerf::FixesEnabled() ? &ScreensNear(WorldXY) : nullptr;
	for (int32 K = 0, N = NearScreens ? NearScreens->Num() : Screens.Num(); K < N; ++K)
	{
		const int32 Index = NearScreens ? (*NearScreens)[K] : K;
		if (!ScreenBounds[Index].IsInside(WorldXY)) continue;
		const FScreenInfo& Screen = Screens[Index];
		double MapX = 0.0, MapY = 0.0;
		if (!DinkLayout::MetresToMapPixel(Screen.Corners, DinkLayout::UnrealToMetres(FVector(WorldXY, 0.0)), MapX, MapY)) continue;
		if (MapX < 0.0 || MapX >= 600.0 || MapY < 0.0 || MapY >= 400.0) continue;
		const TArray<uint8>* Grid = GroundColour.Find(Screen.Number);
		if (!Grid || Screen.bIndoor) return false;
		const int32 CX = FMath::Clamp(int32(MapX / 600.0 * GroundW), 0, GroundW - 1);
		const int32 CY = FMath::Clamp(int32(MapY / 400.0 * GroundH), 0, GroundH - 1);
		const uint8* P = Grid->GetData() + (CY * GroundW + CX) * 3;
		Out = FLinearColor::FromSRGBColor(FColor(P[0], P[1], P[2]));
		return true;
	}
	return false;
}

// ---------------------------------------------------------------------------------------------------------------------
// Indoor set

void UDinkEnvironmentSubsystem::ClearIndoor()
{
	if (IndoorSet)
	{
		IndoorSet->Destroy();
		// the outdoor height fog comes back with the sky
		for (TActorIterator<AExponentialHeightFog> It(GetWorld()); It; ++It) if (It->GetComponent()) It->GetComponent()->SetVisibility(true);
		// and the clouds (perf-stutter: hidden indoors, where no sky is seen; 2.5-3 ms of cloud and cloud-shadow GPU time)
		for (TObjectIterator<UVolumetricCloudComponent> It; It; ++It) if (It->GetWorld() == GetWorld() && It->ComponentHasTag(TEXT("DinkHiddenIndoors")))
		{
			It->SetVisibility(true);
			It->ComponentTags.Remove(TEXT("DinkHiddenIndoors"));
		}
	}
	for (const auto& Pair : IndoorCardRestore)
	{
		// only a card that still shows our lit copy: a script may have given it another picture meanwhile
		if (Pair.Key.IsValid() && Pair.Value.IsValid() && Cast<UMaterialInstanceDynamic>(Pair.Key->GetMaterial(0)) && Pair.Key->GetMaterial(0)->GetMaterial() == LitCardMaterial->GetMaterial())
			Pair.Key->SetMaterial(0, Pair.Value.Get());
	}
	IndoorCardRestore.Reset();
	for (const auto& Volume : RoomWallRestore)
		if (Volume.IsValid()) Volume->SetInteriorWallVisualsHidden(false);
	RoomWallRestore.Reset();
	for (const auto& Pair : RoomFloorRestore)
		if (Pair.Key.IsValid() && Pair.Value.IsValid()) Pair.Key->SetMaterial(0, Pair.Value.Get());
	RoomFloorRestore.Reset();
	for (const TWeakObjectPtr<UMeshComponent>& Card : IndoorFollowed)
	{
		UMeshComponent* C = Card.Get();
		const TObjectPtr<UMaterialInterface>* Source = C ? IndoorLitSource.Find(C->GetMaterial(0)) : nullptr;
		if (Source && *Source) C->SetMaterial(0, *Source);
	}
	IndoorFollowed.Reset();
	IndoorLitBySource.Reset();
	IndoorLitSource.Reset();
	IndoorSet = nullptr;
	IndoorFireLights.Reset();
	IndoorFireBase.Reset();
	IndoorSameScreens.Reset();
	IndoorDressedScreens = 0;
	IndoorScreen = -1;
}

const TCHAR* UDinkEnvironmentSubsystem::FRoomEdge::FloorPath() const
{
	return bStone ? TEXT("/Game/Dink/Materials/Environment/M_Env_RoomStone.M_Env_RoomStone")
		: TEXT("/Game/Dink/Materials/Environment/M_Env_RoomOak.M_Env_RoomOak");
}

const TCHAR* UDinkEnvironmentSubsystem::FRoomEdge::ThresholdPath() const
{
	return bStone ? TEXT("/Game/Dink/Photoreal/Structures/SM_Threshold_Abbey.SM_Threshold_Abbey")
		: bCarved ? TEXT("/Game/Dink/Photoreal/Structures/SM_Threshold_Carved.SM_Threshold_Carved")
		: TEXT("/Game/Dink/Photoreal/Structures/SM_Threshold_Oak.SM_Threshold_Oak");
}

void UDinkEnvironmentSubsystem::PreloadRoomAssets()
{
	// The set itself depends on the active room. Only warm the shared assets, using
	// the same paths as the on-demand path when scenery preloading is disabled.
	TSet<FString> Paths;
	for (const auto& Pair : RoomEdges)
	{
		const FRoomEdge& Edge = Pair.Value;
		if (!Edge.bEmpty) Paths.Add(Edge.FloorPath());
		if (Edge.Portal.A > 0.f) Paths.Add(Edge.ThresholdPath());
	}
	for (const FDinkIndoorLook* Look : {&InteriorLook, &DungeonLook})
	{
		Paths.Add(Look->FloorMaterial);
		Paths.Add(Look->CeilingMaterial);
		Paths.Append(Look->Beams);
		Paths.Append(Look->Joists);
		Paths.Append(Look->OuterWalls);
		Paths.Append(Look->Rubble);
		for (const auto& Pair : Look->WallHeads) Paths.Append(Pair.Value);
		for (const FDinkIndoorLook::FWallPiece& Piece : Look->Windows) Paths.Add(Piece.Mesh);
		for (const FDinkIndoorLook::FWallPiece& Piece : Look->WallPieces) Paths.Add(Piece.Mesh);
		for (const FDinkIndoorLook::FRug& Rug : Look->Rugs) Paths.Add(Rug.Mesh);
	}
	for (const FString& Path : Paths)
	{
		if (Path.IsEmpty()) continue;
		if (UObject* Asset = LoadObject<UObject>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet))
			RoomAssets.Add(Asset);
	}
}

void UDinkEnvironmentSubsystem::DressRoomEdge(const FScreenInfo& Screen, const FRoomEdge& Edge)
{
	const ADinkGreyboxScreen* Grey = FindGreyboxScreen(Screen.Number);
	UStaticMeshComponent* Floor = Grey ? Grey->Visual.Get() : nullptr;
	if (!Floor || !Floor->GetMaterial(0) || !IndoorBlack) return;
	const FVector Origin = DinkLayout::MapPixelToUnreal(Screen.Corners, 0., 0.);
	const double Scale = FVector::Distance(Origin, DinkLayout::MapPixelToUnreal(Screen.Corners, 600., 0.)) / 600.;
	UMaterialInterface* Mat = IndoorBlack;
	if (!Edge.bEmpty)
	{
		UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, Edge.FloorPath());
		if (!Base) return;
		UMaterialInstanceDynamic* Finish = UMaterialInstanceDynamic::Create(Base, IndoorSet);
		Finish->SetVectorParameterValue(TEXT("MapOrigin"), FLinearColor(Origin.X, Origin.Y, Scale, 1.));
		Finish->SetVectorParameterValue(TEXT("Room"), Edge.Room);
		Finish->SetVectorParameterValue(TEXT("Wing"), Edge.Wing);
		Finish->SetVectorParameterValue(TEXT("Door"), Edge.Door);
		Mat = Finish;
	}
	RoomFloorRestore.Emplace(Floor, Floor->GetMaterial(0));
	Floor->SetMaterial(0, Mat);
	// The greybox closes the screen with checkerboard cubes. Keep the edge
	// collision but let the indoor set's black enclosure show through instead.
	if (auto* Registry = GetWorld()->GetSubsystem<UDinkGreyboxSubsystem>())
		if (ADinkScreenVolume* Volume = Registry->FindScreen(Screen.Number))
		{
			Volume->SetInteriorWallVisualsHidden(true);
			RoomWallRestore.Add(Volume);
		}
	if (Edge.Portal.A <= 0.f) return;
	UStaticMesh* Arch = LoadObject<UStaticMesh>(nullptr, Edge.ThresholdPath());
	if (!Arch) return;
	auto* Trim = NewObject<UStaticMeshComponent>(IndoorSet);
	Trim->SetupAttachment(IndoorSet->GetRootComponent());
	Trim->SetMobility(EComponentMobility::Movable);
	Trim->SetStaticMesh(Arch);
	// A lit backing looks like a sealed stone wall beside the lamps.
	Trim->SetMaterial(1, IndoorBlack);
	DinkLandforms::ConfigureGround(*Trim);
	Trim->SetCanEverAffectNavigation(false);
	const FVector At = DinkLayout::MapPixelToUnreal(Screen.Corners, Edge.Portal.R, Edge.Portal.G);
	Trim->SetRelativeTransform(FTransform(FRotator(0., Edge.Portal.B, 0.), At,
		FVector(Edge.Portal.A * Scale / 320., 1., 1.)));
	Trim->RegisterComponent();
}

void UDinkEnvironmentSubsystem::FurnishRoom(const FScreenInfo& Screen, const FRoomEdge& Edge, const FDinkIndoorLook& Look,
	TFunctionRef<void(const FString&, const FTransform&, bool, bool)> Place, TArray<TPair<FVector, FVector>>& OutDaylight) const
{
	const FVector A = DinkLayout::MapPixelToUnreal(Screen.Corners, Edge.Room.R, Edge.Room.G), C = DinkLayout::MapPixelToUnreal(Screen.Corners, Edge.Room.B, Edge.Room.A);
	const FBox2D Room(FVector2D(FMath::Min(A.X, C.X), FMath::Min(A.Y, C.Y)), FVector2D(FMath::Max(A.X, C.X), FMath::Max(A.Y, C.Y)));
	if (Room.GetSize().GetMin() < 300.0) return;
	const double Scale = FVector::Distance(DinkLayout::MapPixelToUnreal(Screen.Corners, 0., 0.), DinkLayout::MapPixelToUnreal(Screen.Corners, 600., 0.)) / 600.;
	struct FBay { FVector Foot, Normal; double Width; bool bOuter, bShutter; uint32 Order; };
	TArray<FBay> Bays;
	TArray<FBox> Taken;
	auto Part = [&](const UStaticMeshComponent& P)
	{
		const UStaticMesh* Asset = P.GetStaticMesh();
		if (!Asset || !P.IsVisible() || P.bHiddenInGame) return;
		const FString Name = Asset->GetName();
		const bool bFamily = P.ComponentHasTag(UDinkArtFamilySubsystem::FamilyTag);
		const bool bWall = Name.StartsWith(TEXT("SM_Wall_"));
		auto One = [&](const FTransform& T)
		{
			if (!bWall)
			{
				const FBox Box = Asset->GetBoundingBox().TransformBy(T);
				if (Box.GetSize().Z > 6.0 && Room.ExpandBy(60.0).Intersect(FBox2D(FVector2D(Box.Min), FVector2D(Box.Max)))) Taken.Add(Box);
				return;
			}
			if (!bFamily || !Name.StartsWith(TEXT("SM_Wall_Plaster_")) || Name.Contains(TEXT("Door"))) return;
			const double Along = FMath::Abs(T.GetScale3D().X);
			for (const double X : {69.5, 194.5})
			{
				const FVector Axis = T.GetRotation().GetAxisY().GetSafeNormal2D();
				const FVector Mid = T.TransformPosition(FVector(X, 0.0, 0.0));
				const double Side = FVector::DotProduct(FVector(Room.GetCenter(), 0.0) - Mid, Axis) >= 0.0 ? 1.0 : -1.0;
				FBay Bay;
				Bay.Normal = Axis * Side;
				Bay.Foot = FVector(Mid.X, Mid.Y, T.GetLocation().Z) + Bay.Normal * 9.5;
				Bay.Width = 111.0 * Along;
				// along an east-west wall the run is X, along the others Y: keep clear of the corners and of the runs outside the room
				const bool bRunX = FMath::Abs(Axis.Y) > FMath::Abs(Axis.X);
				const double Run = bRunX ? Mid.X : Mid.Y, Low = bRunX ? Room.Min.X : Room.Min.Y, High = bRunX ? Room.Max.X : Room.Max.Y;
				const double Off = bRunX ? FMath::Min(FMath::Abs(Mid.Y - Room.Min.Y), FMath::Abs(Mid.Y - Room.Max.Y)) : FMath::Min(FMath::Abs(Mid.X - Room.Min.X), FMath::Abs(Mid.X - Room.Max.X));
				if (Run < Low + 62.0 || Run > High - 62.0) continue;
				if (!Room.ExpandBy(45.0).IsInside(FVector2D(Mid))) continue;
				Bay.bOuter = Off < 45.0;
				Bay.bShutter = X > 125.0 && Name.EndsWith(TEXT("Straight_D"));
				Bay.Order = Hash3(uint32(FMath::RoundToInt32(Mid.X / 20.0)), uint32(FMath::RoundToInt32(Mid.Y / 20.0)), 71u);
				Bays.Add(Bay);
			}
		};
		if (const UInstancedStaticMeshComponent* Many = Cast<UInstancedStaticMeshComponent>(&P))
		{
			FTransform T;
			for (int32 I = 0; I < Many->GetInstanceCount(); ++I) if (Many->GetInstanceTransform(I, T, /*bWorldSpace*/ true)) One(T);
		}
		else One(P.GetComponentTransform());
	};
	auto Parts = [&](const AActor& Owner)
	{
		TInlineComponentArray<UStaticMeshComponent*> Components(&Owner);
		for (const UStaticMeshComponent* P : Components) Part(*P);
	};
	for (TActorIterator<ADinkPlaceholderActor> It(GetWorld()); It; ++It) if (It->ScreenNumber == Screen.Number) Parts(**It);
	for (TActorIterator<ADinkGreyboxScreen> It(GetWorld()); It; ++It)
	{
		if (It->ScreenNumber != Screen.Number) continue;
		// the floor and the hidden originals are not furniture: only the art that stands in for a sprite counts
		TInlineComponentArray<UStaticMeshComponent*> Components(*It);
		for (const UStaticMeshComponent* P : Components) if (P->ComponentHasTag(UDinkArtFamilySubsystem::FamilyTag)) Part(*P);
	}
	if (Edge.Portal.A > 0.f)
	{
		const FVector Door = DinkLayout::MapPixelToUnreal(Screen.Corners, Edge.Portal.R, Edge.Portal.G);
		const double Half = 0.5 * Edge.Portal.A * Scale + 30.0;
		Taken.Add(FBox(Door - FVector(Half, Half, 10.0), Door + FVector(Half, Half, 320.0)));
	}
	Bays.Sort([](const FBay& L, const FBay& R) { return L.Order != R.Order ? L.Order < R.Order : L.Foot.X != R.Foot.X ? L.Foot.X < R.Foot.X : L.Foot.Y < R.Foot.Y; });
	TArray<FVector> Hung, Lights;
	TArray<TPair<FString, FVector>> Pairs;
	auto Try = [&](const FBay& Bay, const FDinkIndoorLook::FWallPiece& Piece)
	{
		if (Bay.Width < Piece.Width - 8.0) return false;
		for (const FVector& Other : Hung) if (FVector::DistSquared2D(Other, Bay.Foot) < FMath::Square(118.0)) return false;
		// a second one of a kind belongs in another part of the room
		for (const TPair<FString, FVector>& Other : Pairs) if (Other.Key == Piece.Mesh && FVector::DistSquared2D(Other.Value, Bay.Foot) < FMath::Square(600.0)) return false;
		const FVector Side = FVector(-Bay.Normal.Y, Bay.Normal.X, 0.0);
		FBox Space(ForceInit);
		for (const double S : {-0.5, 0.5})
			for (const double D : {-4.0, double(Piece.Depth) + 6.0}) Space += Bay.Foot + Side * (S * Piece.Width) + Bay.Normal * D;
		Space.Min.Z = Bay.Foot.Z + Piece.Bottom;
		Space.Max.Z = Bay.Foot.Z + Piece.Top;
		// nothing in the way, and nothing tall standing close in front that would hide it
		FBox View = Space;
		View.Max.Z += 25.0;
		for (const double S : {-0.3, 0.3}) View += FVector(FVector2D(Bay.Foot + Side * (S * Piece.Width) + Bay.Normal * 150.0), Space.Min.Z);
		for (const FBox& Box : Taken) if (Box.Intersect(Space) || (Box.Intersect(View) && Box.Max.Z > 0.5 * (Space.Min.Z + Space.Max.Z))) return false;
		// the meshes look along -Y in Blender, +Y in Unreal
		Place(Piece.Mesh, FTransform(FRotator(0.0, Bay.Normal.Rotation().Yaw - 90.0, 0.0), Bay.Foot), true, true);
		Hung.Add(Bay.Foot);
		Pairs.Emplace(Piece.Mesh, Bay.Foot);
		return true;
	};
	if (!Look.Windows.IsEmpty() && !Look.WindowlessScreens.Contains(Screen.Number))
	{
		// the shuttered bays of the kit first, then others, well apart
		for (const bool bShutter : {true, false})
			for (const FBay& Bay : Bays)
			{
				if (Lights.Num() >= Look.WindowsPerRoom) break;
				if (!Bay.bOuter || Bay.bShutter != bShutter) continue;
				bool bApart = true;
				for (const FVector& Other : Lights) bApart &= FVector::DistSquared2D(Other, Bay.Foot) > FMath::Square(320.0);
				if (!bApart || !Try(Bay, Look.Windows[int32((Bay.Order >> 5) % uint32(Look.Windows.Num()))])) continue;
				Lights.Add(Bay.Foot);
				OutDaylight.Emplace(Bay.Foot, Bay.Normal);
			}
	}
	int32 Pieces = 0;
	if (!Look.WallPieces.IsEmpty() && !Look.BareScreens.Contains(Screen.Number))
	{
		TArray<int32> Used;
		Used.SetNumZeroed(Look.WallPieces.Num());
		int32 Next = int32(Hash3(uint32(Screen.Number), 5u, 73u) % uint32(Look.WallPieces.Num()));
		for (const FBay& Bay : Bays)
		{
			if (Pieces >= Look.PiecesPerRoom) break;
			if (Bay.bShutter) continue;
			for (int32 I = 0; I < Look.WallPieces.Num(); ++I)
			{
				const int32 Row = (Next + I) % Look.WallPieces.Num();
				if (Used[Row] >= Look.WallPieces[Row].Limit || !Try(Bay, Look.WallPieces[Row])) continue;
				++Used[Row];
				++Pieces;
				Next = Row + 1;
				break;
			}
		}
	}
	bool bRug = false;
	if (!Look.Rugs.IsEmpty() && !Look.BareScreens.Contains(Screen.Number))
	{
		const uint32 Hash = Hash3(uint32(Screen.Number), 11u, 79u);
		const FDinkIndoorLook::FRug& Rug = Look.Rugs[int32(Hash % uint32(Look.Rugs.Num()))];
		const FVector2D Centre = Room.GetCenter(), Half = Room.GetSize() * 0.5;
		// nearest free place to the middle of the floor
		TArray<FVector2D> Spots;
		for (int32 Y = -4; Y <= 4; ++Y) for (int32 X = -4; X <= 4; ++X) Spots.Add(FVector2D(X, Y) * FVector2D(Half.X, Half.Y) / 5.0);
		Spots.Sort([](const FVector2D& L, const FVector2D& R) { return L.SizeSquared() < R.SizeSquared(); });
		for (const FVector2D& Spot : Spots)
		{
			const FVector2D At = Centre + Spot, Reach = Rug.Size * 0.5 + FVector2D(12.0);
			const FBox2D Footprint(At - Reach, At + Reach);
			if (!Room.ExpandBy(-40.0).IsInside(Footprint)) continue;
			bool bFree = true;
			for (const FBox& Box : Taken) if (Box.Min.Z < 40.0 && FBox2D(FVector2D(Box.Min), FVector2D(Box.Max)).Intersect(Footprint)) { bFree = false; break; }
			if (!bFree) continue;
			Place(Rug.Mesh, FTransform(FRotator(0.0, double(int32(Hash >> 8) % 7) - 3.0, 0.0), FVector(At, A.Z + 0.4)), false, true);
			bRug = true;
			break;
		}
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: room %d furnished: %d bays, %d windows, %d wall pieces, %d rug, clear of %d things"), Screen.Number, Bays.Num(), Lights.Num(), Pieces, bRug ? 1 : 0, Taken.Num());
}

void UDinkEnvironmentSubsystem::BuildIndoor(const ADinkScreenVolume& Current)
{
	UWorld* World = GetWorld();
	ClearIndoor();
	IndoorScreen = Current.ScreenNumber;
	// Some isolated maps are laid out as rooms but depict a forest.
	// Keep the volume, camera and collision. Only hide the room shell.
	if (OpenAirRooms.Contains(IndoorScreen))
	{
		if (auto* Registry = World->GetSubsystem<UDinkGreyboxSubsystem>())
			if (ADinkScreenVolume* Volume = Registry->FindScreen(IndoorScreen))
			{
				Volume->SetInteriorWallVisualsHidden(true);
				RoomWallRestore.Add(Volume);
			}
		return;
	}
	bIndoorDungeon = Current.Kind == TEXT("dungeon");
	const FDinkIndoorLook& Look = bIndoorDungeon ? DungeonLook : InteriorLook;
	const FVector Here = DinkLayout::MapPixelToUnreal(Current.Corners, 300.0, 200.0);
	// the whole interior (every screen of the same set) is one enclosure; lights only near the player
	FBox2D Bounds(ForceInit);
	TArray<int32> Lit, Same;
	for (int32 Index = 0; Index < Screens.Num(); ++Index)
	{
		const FScreenInfo& S = Screens[Index];
		const bool bSame = S.Number == Current.ScreenNumber || (S.bIndoor && !Current.InteriorId.IsNone() && S.InteriorId == Current.InteriorId);
		if (!bSame) continue;
		Same.Add(Index);
		Bounds += ScreenBounds[Index];
		if (FVector::DistSquared2D(S.Centre, Here) < FMath::Square(4500.0)) Lit.Add(Index);
	}
	if (!Bounds.bIsValid) return;
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	IndoorSet = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
	if (!IndoorSet) return;
	USceneComponent* Root = NewObject<USceneComponent>(IndoorSet, TEXT("IndoorRoot"));
	IndoorSet->SetRootComponent(Root);
	Root->RegisterComponent();
	for (int32 Index : Lit)
		if (const FRoomEdge* Edge = RoomEdges.Find(Screens[Index].Number)) DressRoomEdge(Screens[Index], *Edge);
	// The greybox closes a room's edges with plain grey cubes. They stood in front of the closing walls of the masonry rooms and in the
	// openings of the caves: the collision stays, the picture goes (the black enclosure or the closing wall is behind it).
	if (auto* Registry = World->GetSubsystem<UDinkGreyboxSubsystem>())
		for (const int32 Index : Same)
			if (ADinkScreenVolume* Volume = Registry->FindScreen(Screens[Index].Number); Volume && !Volume->AreInteriorWallVisualsHidden())
			{
				Volume->SetInteriorWallVisualsHidden(true);
				RoomWallRestore.Add(Volume);
			}
	// the outdoor height fog would paint its sky-blue inscatter over the black backdrop: off while inside
	for (TActorIterator<AExponentialHeightFog> It(World); It; ++It) if (It->GetComponent()) It->GetComponent()->SetVisibility(false);
	// the volumetric clouds and their shadow map cost 2.5-3 ms of GPU time with no sky in view (15 Nov GPU breakdown)
	if (DinkPerf::FixesEnabled())
		for (TObjectIterator<UVolumetricCloudComponent> It; It; ++It)
			if (It->GetWorld() == World && It->IsVisible())
			{
				It->SetVisibility(false);
				It->ComponentTags.AddUnique(TEXT("DinkHiddenIndoors"));
			}
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	const FVector2D Min = Bounds.Min - FVector2D(IndoorMarginCm), Max = Bounds.Max + FVector2D(IndoorMarginCm);
	const FVector2D Mid = (Min + Max) * 0.5, Size = Max - Min;
	auto Mesh = [&](UStaticMesh* Asset, const FTransform& At, bool bOccluder)
	{
		if (!Asset) return;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(IndoorSet);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Root);
		C->SetStaticMesh(Asset);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetWorldTransform(At);
		if (IndoorBlack) C->SetMaterial(0, IndoorBlack);
		if (bOccluder)
		{
			// never drawn, but in the shadow maps and in the Lumen scene: the sun and the sky stay outside
			C->SetHiddenInGame(true);
			C->SetCastShadow(true);
			C->bCastHiddenShadow = true;
			C->bAffectIndirectLightingWhileHidden = true;
			C->bCastShadowAsTwoSided = true;
		}
		else
		{
			C->SetCastShadow(false);
			C->bAffectDistanceFieldLighting = false;
			C->bAffectDynamicIndirectLighting = false;
		}
		C->RegisterComponent();
	};
	// Use one shadow enclosure for the whole lava cavern. A house-height
	// lid leaves the upper columns in direct sun beyond the entrance.
	const bool bVault = Lit.ContainsByPredicate([&](int32 Index) { return Look.LavaPositions.Contains(Screens[Index].Number); });
	// The look whose wall kit stands here: the ceiling and the dressing go by the walls, not by the screen's kind
	// (a house interior built of dungeon blocks gets the stone ceiling).
	TSet<int32> LitNumbers;
	for (const int32 Index : Lit) LitNumbers.Add(Screens[Index].Number);
	const FDinkIndoorLook* const KitCandidates[] = {&Look, bIndoorDungeon ? &InteriorLook : &DungeonLook};
	const FDinkIndoorLook* KitLook = nullptr;
	bool bKitClass = false;
	for (const FDinkIndoorLook* Candidate : KitCandidates)
	{
		if (Candidate->CeilingCm <= 0.f || Candidate->CeilingMaterial.IsEmpty() || !Plane) continue;
		bool bClass = false;
		if (!Candidate->CeilingWallClass.IsEmpty())
		{
			for (TActorIterator<ADinkPlaceholderActor> It(World); It && !bClass; ++It)
				bClass = LitNumbers.Contains(It->ScreenNumber) && It->Origin && It->Origin->ClassId.ToString().StartsWith(Candidate->CeilingWallClass);
			for (TActorIterator<ADinkGreyboxScreen> It(World); It && !bClass; ++It)
			{
				if (!LitNumbers.Contains(It->ScreenNumber) || !It->InstanceOrigins) continue;
				for (const FDinkInstanceOrigin& O : It->InstanceOrigins->Origins) if (O.ClassId.ToString().StartsWith(Candidate->CeilingWallClass)) { bClass = true; break; }
			}
		}
		if (!bClass && !Candidate->CeilingWallClass.IsEmpty() && !Candidate->CeilingScreens.Contains(Current.ScreenNumber)) continue;
		if (!FPackageName::DoesPackageExist(Candidate->CeilingMaterial.Left(Candidate->CeilingMaterial.Find(TEXT("."))))) continue;
		KitLook = Candidate;
		bKitClass = bClass;
		break;
	}
	// 23 Dec 2026, the dressing ("dress" of the look): wall heads up to a raised ceiling, a closing wall along the
	// interior's open edges, ceiling timbers, wall-foot rubble. Instanced, no collision, never in the walk or the camera traces.
	const bool bDress = KitLook && bKitClass && !KitLook->DressSkipScreens.Contains(Current.ScreenNumber);
	const double RoomTop = !KitLook ? 0.0 : bDress && KitLook->DressCeilingCm > 0.f && !KitLook->WallHeads.IsEmpty() ? KitLook->DressCeilingCm : KitLook->CeilingCm;
	const bool bDressLamps = bDress && KitLook->bBeamLampLight;
	TMap<UStaticMesh*, UInstancedStaticMeshComponent*> DressParts;
	TMap<FString, UStaticMesh*> DressAssets;
	// Only needed while placing the hanging lights. These timbers have no collision.
	TArray<FBox> LanternExclusions;
	const FDinkLightProp* Torch = Look.bLampsAtWalls ? LightProps.Find(TEXT("wall_torch")) : nullptr;
	struct FWallSeat { FName Mesh; FVector Point; FVector Normal; };
	TArray<FWallSeat> AdjacentSeats;
	auto Seat = [](FName Mesh, const FTransform& Wall, const FVector& Face)
	{
		// Spans stretch along the run. Transform normals by the inverse transpose.
		const FVector LocalNormal = FRotator(0.0, Face.Z, 0.0).Vector() * FTransform::GetSafeScaleReciprocal(Wall.GetScale3D());
		return FWallSeat{Mesh, Wall.TransformPosition(FVector(Face.X, Face.Y, 0.0)), Wall.TransformVectorNoScale(LocalNormal).GetSafeNormal2D()};
	};
	auto RecordWall = [&](FName Mesh, const FTransform& Wall)
	{
		if (!Torch || Torch->WallOffsets.IsEmpty()) return;
		if (const TArray<FVector>* Faces = Torch->WallSeats.Find(Mesh))
			for (const FVector& Face : *Faces) AdjacentSeats.Add(Seat(Mesh, Wall, Face));
	};
	auto DressMesh = [&](const FString& Path, const FTransform& At, bool bShadow, bool bLamps)
	{
		UStaticMesh** Known = DressAssets.Find(Path);
		UStaticMesh* Asset = Known ? *Known : DressAssets.Add(Path, LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet));
		if (!Asset) return;
		UInstancedStaticMeshComponent*& C = DressParts.FindOrAdd(Asset);
		if (!C)
		{
			C = NewObject<UInstancedStaticMeshComponent>(IndoorSet);
			C->SetMobility(EComponentMobility::Movable);
			C->SetupAttachment(Root);
			C->SetStaticMesh(Asset);
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetGenerateOverlapEvents(false);
			C->SetCanEverAffectNavigation(false);
			C->SetCastShadow(bShadow);
			if (!bLamps) C->SetLightingChannels(false, true, false);
			C->RegisterComponent();
		}
		C->AddInstance(At, /*bWorldSpace*/ true);
	};
	auto Pick = [](const TArray<FString>& Paths, uint32 Hash) -> const FString& { return Paths[int32(Hash % uint32(Paths.Num()))]; };
	auto PointHash = [](const FVector& At, uint32 Salt) { return Hash3(uint32(FMath::RoundToInt32(At.X / 10.0)), uint32(FMath::RoundToInt32(At.Y / 10.0)), Salt); };
	if (bDress)
	{
		TSet<int32> SameNumbers;
		TMap<int32, FVector> SameCentres;
		for (const int32 Index : Same) { SameNumbers.Add(Screens[Index].Number); SameCentres.Add(Screens[Index].Number, Screens[Index].Centre); }
		// a heap against the wall foot, on the side that looks at the middle of its screen
		auto Heap = [&](const FTransform& Wall, const FVector& Centre, uint32 Hash)
		{
			if (KitLook->RubbleShare <= 0 || KitLook->Rubble.IsEmpty() || Hash % uint32(KitLook->RubbleShare) != 0u) return;
			const double Along = 250.0 * (0.2 + 0.6 * double((Hash >> 8) & 255u) / 255.0);
			const FVector A = Wall.TransformPosition(FVector(Along, -46.0, 0.0)), B = Wall.TransformPosition(FVector(Along, 46.0, 0.0));
			const bool bFront = FVector::DistSquared2D(A, Centre) < FVector::DistSquared2D(B, Centre);
			const double Size = 0.85 + 0.4 * double((Hash >> 16) & 255u) / 255.0;
			DressMesh(Pick(KitLook->Rubble, Hash >> 4), FTransform(Wall.GetRotation() * FRotator(0.0, bFront ? 0.0 : 180.0, 0.0).Quaternion(), bFront ? A : B, FVector(Size)), false, true);
		};
		if (!KitLook->WallHeads.IsEmpty())
		{
			auto Stand = [&](const UStaticMeshComponent& Part, int32 Screen)
			{
				const UStaticMesh* Asset = Part.GetStaticMesh();
				const TArray<FString>* Heads = Asset && Part.ComponentHasTag(UDinkArtFamilySubsystem::FamilyTag) ? KitLook->WallHeads.Find(Asset->GetFName()) : nullptr;
				if (!Heads || Heads->IsEmpty()) return;
				const bool bStraight = Asset->GetName().Contains(TEXT("Straight"));
				auto One = [&](const FTransform& At)
				{
					const uint32 Hash = PointHash(At.GetLocation(), 11u);
					RecordWall(Asset->GetFName(), At);
					DressMesh(Pick(*Heads, Hash), At, true, true);
					if (bStraight) Heap(At, SameCentres.FindRef(Screen), PointHash(At.GetLocation(), 23u));
				};
				if (const UInstancedStaticMeshComponent* Many = Cast<UInstancedStaticMeshComponent>(&Part))
				{
					FTransform At;
					for (int32 I = 0; I < Many->GetInstanceCount(); ++I) if (Many->GetInstanceTransform(I, At, /*bWorldSpace*/ true)) One(At);
				}
				else One(Part.GetComponentTransform());
			};
			for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
			{
				if (!SameNumbers.Contains(It->ScreenNumber)) continue;
				TInlineComponentArray<UStaticMeshComponent*> Parts(*It);
				for (const UStaticMeshComponent* Part : Parts) Stand(*Part, It->ScreenNumber);
			}
			for (TActorIterator<ADinkGreyboxScreen> It(World); It; ++It)
			{
				if (!SameNumbers.Contains(It->ScreenNumber)) continue;
				TInlineComponentArray<UStaticMeshComponent*> Parts(*It);
				for (const UStaticMeshComponent* Part : Parts) Stand(*Part, It->ScreenNumber);
			}
			// family art is dressed screen by screen: UpdateIndoor builds the set again when more of the interior has its walls
			const UDinkArtFamilySubsystem* Families = World->GetSubsystem<UDinkArtFamilySubsystem>();
			for (const int32 Index : Same)
			{
				IndoorSameScreens.Add(Screens[Index].Number);
				if (Families && Families->IsScreenApplied(Screens[Index].Number)) ++IndoorDressedScreens;
			}
		}
		// the closing wall: every edge of the interior with no screen of the same interior beyond it
		if (!KitLook->OuterWalls.IsEmpty())
		{
			for (const int32 Index : Same)
			{
				const FScreenInfo& S = Screens[Index];
				// a room with an edge of its own closes itself, unless that edge lies outside the screen (579): then only the floor is its
				if (const FRoomEdge* Edge = RoomEdges.Find(S.Number); Edge && !(Edge->Room.R <= 0.f && Edge->Room.G <= 0.f && Edge->Room.B >= 600.f && Edge->Room.A >= 400.f)) continue;
				const FBox2D& B = ScreenBounds[Index];
				const FVector2D Extent = B.GetSize();
				auto Beyond = [&](double DX, double DY)
				{
					const FVector2D Want = B.GetCenter() + FVector2D(DX * Extent.X, DY * Extent.Y);
					for (const int32 Other : Same) if (Other != Index && FVector2D::DistSquared(ScreenBounds[Other].GetCenter(), Want) < FMath::Square(0.25 * Extent.GetMin())) return true;
					return false;
				};
				const double Out = KitLook->OuterOutCm, Over = Out + 40.0;
				auto Run = [&](const FVector& From, double Yaw, double Length)
				{
					const int32 Count = FMath::Max(1, FMath::RoundToInt32(Length / 250.0));
					const FQuat Turn = FRotator(0.0, Yaw, 0.0).Quaternion();
					for (int32 I = 0; I < Count; ++I)
					{
						const FTransform At(Turn, From + Turn.RotateVector(FVector(I * Length / Count, 0.0, 0.0)), FVector(Length / (Count * 250.0), 1.0, 1.0));
						const uint32 Hash = PointHash(At.GetLocation(), 37u);
						const FString& Wall = Pick(KitLook->OuterWalls, Hash);
						DressMesh(Wall, At, true, true);
						FString Name = Wall;
						int32 Dot = INDEX_NONE;
						if (Name.FindLastChar(TEXT('.'), Dot)) Name.RightChopInline(Dot + 1);
						RecordWall(FName(*Name), At);
						if (const TArray<FString>* Heads = KitLook->WallHeads.Find(FName(*Name)); Heads && !Heads->IsEmpty()) DressMesh(Pick(*Heads, Hash >> 3), At, true, true);
						Heap(At, S.Centre, PointHash(At.GetLocation(), 41u));
					}
				};
				if (!Beyond(0.0, -1.0)) Run(FVector(B.Min.X - Over, B.Min.Y - Out, 0.0), 0.0, Extent.X + 2.0 * Over);
				if (!Beyond(0.0, 1.0)) Run(FVector(B.Min.X - Over, B.Max.Y + Out, 0.0), 0.0, Extent.X + 2.0 * Over);
				if (!Beyond(-1.0, 0.0)) Run(FVector(B.Min.X - Out, B.Min.Y - Over, 0.0), 90.0, Extent.Y + 2.0 * Over);
				if (!Beyond(1.0, 0.0)) Run(FVector(B.Max.X + Out, B.Min.Y - Over, 0.0), 90.0, Extent.Y + 2.0 * Over);
			}
		}
		// ceiling timbers over the lit screens: tie beams north to south, joists across them, hung under the ceiling plane
		if (RoomTop > 0.0 && (!KitLook->Beams.IsEmpty() || !KitLook->Joists.IsEmpty()))
		{
			for (const int32 Index : Lit)
			{
				const FScreenInfo& S = Screens[Index];
				FBox2D Rect = ScreenBounds[Index];
				if (const FRoomEdge* Edge = RoomEdges.Find(S.Number))
				{
					if (Edge->bEmpty) continue;
					const FVector A = DinkLayout::MapPixelToUnreal(S.Corners, Edge->Room.R, Edge->Room.G), C = DinkLayout::MapPixelToUnreal(S.Corners, Edge->Room.B, Edge->Room.A);
					Rect = FBox2D(FVector2D(FMath::Min(A.X, C.X), FMath::Min(A.Y, C.Y)), FVector2D(FMath::Max(A.X, C.X), FMath::Max(A.Y, C.Y)));
				}
				Rect = Rect.ExpandBy(12.0);
				const FVector2D Extent = Rect.GetSize();
				auto Timbers = [&](const TArray<FString>& Paths, float Spacing, float Section, double Z, bool bAlongY, bool bEnds, uint32 Salt)
				{
					if (Paths.IsEmpty() || Spacing < 20.f) return;
					const double Across = bAlongY ? Extent.X : Extent.Y, Length = bAlongY ? Extent.Y : Extent.X;
					const int32 Rows = FMath::Max(2, FMath::RoundToInt32(Across / Spacing)), Pieces = FMath::Max(1, FMath::CeilToInt32(Length / 500.0));
					const FQuat Turn = FRotator(0.0, bAlongY ? 90.0 : 0.0, 0.0).Quaternion();
					for (int32 Row = bEnds ? 0 : 1; Row < Rows; ++Row)
					{
						const double Offset = bEnds ? (Row + 0.5) * Across / Rows : Row * Across / Rows;
						for (int32 Piece = 0; Piece < Pieces; ++Piece)
						{
							const double Step = Piece * Length / Pieces;
							const FVector At = bAlongY ? FVector(Rect.Min.X + Offset, Rect.Min.Y + Step, Z) : FVector(Rect.Min.X + Step, Rect.Min.Y + Offset, Z);
							const FString& Path = Pick(Paths, PointHash(At, Salt));
							const FTransform Placement(Turn, At, FVector(Length / (Pieces * 500.0), Section, Section));
							DressMesh(Path, Placement, false, bDressLamps);
							if (!Look.bLampsAtWalls)
							{
								// Clear the 7.1 cm radius of the ceiling flange, including its rolled edge.
								if (UStaticMesh* Timber = DressAssets.FindRef(Path))
									LanternExclusions.Add(Timber->GetBoundingBox().TransformBy(Placement).ExpandBy(8.0));
							}
						}
					}
				};
				Timbers(KitLook->Joists, KitLook->JoistSpacingCm, KitLook->JoistScale, RoomTop, false, true, 53u);
				Timbers(KitLook->Beams, KitLook->BeamSpacingCm, KitLook->BeamScale, RoomTop - KitLook->BeamDropCm, true, false, 59u);
			}
		}
	}
	// daylight through the windows below: position and inward direction
	TArray<TPair<FVector, FVector>> Daylight;
	if (bDress && (!KitLook->Windows.IsEmpty() || !KitLook->WallPieces.IsEmpty() || !KitLook->Rugs.IsEmpty()))
	{
		if (IndoorSameScreens.IsEmpty())
		{
			// the pieces hang on the family art: build again when more of the interior has its walls
			const UDinkArtFamilySubsystem* Families = World->GetSubsystem<UDinkArtFamilySubsystem>();
			for (const int32 Index : Same)
			{
				IndoorSameScreens.Add(Screens[Index].Number);
				if (Families && Families->IsScreenApplied(Screens[Index].Number)) ++IndoorDressedScreens;
			}
		}
		for (const int32 Index : Lit)
		{
			const FScreenInfo& S = Screens[Index];
			const FRoomEdge* Edge = RoomEdges.Find(S.Number);
			if (Edge && !Edge->bEmpty) FurnishRoom(S, *Edge, *KitLook, DressMesh, Daylight);
		}
	}
	const double Top = FMath::Max(bVault ? FMath::Max(Look.LavaRoofCm, IndoorCeilingCm) : IndoorCeilingCm, float(RoomTop) + 20.f), Thick = 80.0, Out = 300.0;
	Mesh(Cube, FTransform(FQuat::Identity, FVector(Mid, Top + Thick * 0.5), FVector((Size.X + 2 * Out) / 100.0, (Size.Y + 2 * Out) / 100.0, Thick / 100.0)), true);
	const double WallH = Top + Thick + 100.0, WallZ = (Top + Thick - 100.0) * 0.5;
	Mesh(Cube, FTransform(FQuat::Identity, FVector(Min.X - Thick * 0.5, Mid.Y, WallZ), FVector(Thick / 100.0, (Size.Y + 2 * Thick) / 100.0, WallH / 100.0)), true);
	Mesh(Cube, FTransform(FQuat::Identity, FVector(Max.X + Thick * 0.5, Mid.Y, WallZ), FVector(Thick / 100.0, (Size.Y + 2 * Thick) / 100.0, WallH / 100.0)), true);
	Mesh(Cube, FTransform(FQuat::Identity, FVector(Mid.X, Min.Y - Thick * 0.5, WallZ), FVector((Size.X + 2 * Thick) / 100.0, Thick / 100.0, WallH / 100.0)), true);
	Mesh(Cube, FTransform(FQuat::Identity, FVector(Mid.X, Max.Y + Thick * 0.5, WallZ), FVector((Size.X + 2 * Thick) / 100.0, Thick / 100.0, WallH / 100.0)), true);
	if (IndoorBlack)
	{
		// black planes facing inward: seen from inside they hide everything beyond the room, from outside they are culled
		const double Big = (FMath::Max3(Size.X, Size.Y, double(IndoorBackdropCm)) + 600.0) / 100.0;
		const double ZMid = IndoorBackdropCm * 0.5 - 100.0;
		auto Facing = [&](const FVector& At, const FVector& Normal)
		{
			Mesh(Plane, FTransform(FRotationMatrix::MakeFromZ(Normal).ToQuat(), At, FVector(Big, Big, 1.0)), false);
		};
		Facing(FVector(Min.X, Mid.Y, ZMid), FVector(1, 0, 0));
		Facing(FVector(Max.X, Mid.Y, ZMid), FVector(-1, 0, 0));
		Facing(FVector(Mid.X, Min.Y, ZMid), FVector(0, 1, 0));
		Facing(FVector(Mid.X, Max.Y, ZMid), FVector(0, -1, 0));
		Facing(FVector(Mid, IndoorBackdropCm), FVector(0, 0, -1));
	}
	const float Gain = FMath::Max(CVarDinkIndoorLight.GetValueOnGameThread(), 0.f);
	auto Light = [&](const FVector& At, float Intensity, const FLinearColor& Colour, float Radius, bool bShadow, bool bFire, bool bLava = false)
	{
		if (Intensity <= 0.f) return;
		UPointLightComponent* L = NewObject<UPointLightComponent>(IndoorSet);
		L->SetMobility(EComponentMobility::Movable);
		L->SetupAttachment(Root);
		L->SetWorldLocation(At);
		if (bLava)
		{
			// A bed is an extended emitter. A point singularity burns out
			// faces when the camera swings around at the edge of the turf.
			L->bUseInverseSquaredFalloff = false;
			L->SetLightFalloffExponent(6.f);
		}
		else L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetIntensity(Intensity * Gain);
		L->SetLightColor(Colour);
		L->SetAttenuationRadius(Radius);
		L->SetSourceRadius(bShadow ? FMath::Max(Look.LampSourceCm, 1.f) : 60.f);
		if (bShadow) L->SetSoftSourceRadius(FMath::Max(Look.LampSourceCm, 1.f));
		L->SetCastShadows(bShadow);
		if (!bShadow) L->SetSpecularScale(0.f);
		L->RegisterComponent();
		if (bFire) { IndoorFireLights.Add(L); IndoorFireBase.Add(Intensity * Gain); }
	};
	auto Prop = [&](UStaticMesh* Asset, const FTransform& At)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(IndoorSet);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Root);
		C->SetStaticMesh(Asset);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(false);   // its own flame sits inside or on it: no shadow cage around the light
		// Lanterns and wall torches enclose or nearly touch their own light.
		// Keep the broad room fill and the short reflection on the ironwork.
		C->SetLightingChannels(false, true, true);
		C->SetWorldTransform(At);
		C->RegisterComponent();
	};
	auto Fill = [&](const FVector& At, float Intensity, const FLinearColor& Colour, bool bFixture = false)
	{
		if (Intensity <= 0.f) return;
		// an even fill: no inverse-square falloff, so it has no hot spot on the floor under it or the ceiling over it
		UPointLightComponent* L = NewObject<UPointLightComponent>(IndoorSet);
		L->SetMobility(EComponentMobility::Movable);
		L->SetupAttachment(Root);
		L->SetWorldLocation(At);
		L->bUseInverseSquaredFalloff = false;
		L->SetLightFalloffExponent(1.2f);
		L->SetIntensity(Intensity * Gain);
		L->SetLightColor(Colour);
		L->SetAttenuationRadius(bFixture ? 148.f : 4500.f);
		L->SetSourceRadius(bFixture ? 6.f : 80.f);
		L->SetCastShadows(false);
		L->SetSpecularScale(bFixture ? .18f : 0.f);
		// the even fill is the only direct light of a ceiling that the lamps leave alone (lighting channel 1)
		// Channel 2 gives the iron a short, warm reflection from the wick.
		// It does not illuminate the ceiling, floor or any other room surface.
		L->SetLightingChannels(!bFixture, !bFixture, bFixture);
		L->RegisterComponent();
	};
	for (const TPair<FVector, FVector>& Window : Daylight)
	{
		if (KitLook->WindowLight <= 0.f) break;
		// a soft shaft of daylight on the floor before the window; the lamps stay the key light of the room
		USpotLightComponent* L = NewObject<USpotLightComponent>(IndoorSet);
		L->SetMobility(EComponentMobility::Movable);
		L->SetupAttachment(Root);
		L->SetWorldLocationAndRotation(Window.Key + Window.Value * 16.0 + FVector(0.0, 0.0, 175.0), (Window.Value - FVector(0.0, 0.0, 0.75)).Rotation());
		L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetIntensity(KitLook->WindowLight * Gain);
		L->SetLightColor(KitLook->WindowColour);
		L->SetAttenuationRadius(900.f);
		L->SetInnerConeAngle(18.f);
		L->SetOuterConeAngle(58.f);
		L->SetSourceRadius(45.f);
		L->SetCastShadows(false);
		L->SetSpecularScale(0.25f);
		L->RegisterComponent();
	}
	TMap<int32, FVector> Centres;
	// a visible ceiling over rooms whose walls are the kit that stops at that height (one-sided planes facing down)
	if (UMaterialInterface* CeilingMaterial = KitLook ? LoadObject<UMaterialInterface>(nullptr, *KitLook->CeilingMaterial, nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr)
	{
		UInstancedStaticMeshComponent* Ceiling = NewObject<UInstancedStaticMeshComponent>(IndoorSet);
		Ceiling->SetMobility(EComponentMobility::Movable);
		Ceiling->SetupAttachment(Root);
		Ceiling->SetStaticMesh(Plane);
		Ceiling->SetMaterial(0, CeilingMaterial);
		Ceiling->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ceiling->SetGenerateOverlapEvents(false);
		Ceiling->SetCanEverAffectNavigation(false);
		Ceiling->SetCastShadow(false);
		// a lantern's cap and a torch's own body keep their light off the boards right above them: the inverse-square
		// lamp 0.85 m under the ceiling burnt a white disc into it (a dressed, raised ceiling may take it: beam_lamp_light)
		if (!Look.bCeilingLampLight && !bDressLamps) Ceiling->SetLightingChannels(false, true, false);
		Ceiling->RegisterComponent();
		const double Tile = FMath::Max(double(IndoorCeilingTileCm), 50.0);
		const int32 NX = FMath::CeilToInt32(Size.X / Tile), NY = FMath::CeilToInt32(Size.Y / Tile);
		TArray<FTransform> Tiles;
		for (int32 Y = 0; Y < NY; ++Y)
			for (int32 X = 0; X < NX; ++X)
				Tiles.Emplace(FRotator(0.0, (Hash3(uint32(X), uint32(Y), 7u) & 1u) ? 180.0 : 0.0, 180.0), FVector(Min.X + (X + 0.5) * Tile, Min.Y + (Y + 0.5) * Tile, RoomTop), FVector(Tile / 100.0, Tile / 100.0, 1.0));
		Ceiling->AddInstances(Tiles, false, true);
	}
	for (const int32 Index : Lit)
	{
		const FScreenInfo& S = Screens[Index];
		if (const FRoomEdge* Edge = RoomEdges.Find(S.Number); Edge && Edge->bEmpty) continue;
		Centres.Add(S.Number, S.Centre);
		const double LightTop = Look.CeilingCm > 0.f ? FMath::Min(double(IndoorCeilingCm) - 40.0, double(Look.CeilingCm) - 60.0) : IndoorCeilingCm - 40.0;
		Light(S.Centre + FVector(0, 0, LightTop), Look.AmbientIntensity, Look.AmbientColour, 3000.f, false, false);
		Fill(S.Centre + FVector(0, 0, 165.0), Look.FillIntensity, Look.FillColour);
		// Shallow, unshadowed pools approximate emission from the fissures between
		// the plates of crust. They share the fire fade and the interior lifetime.
		if (const TArray<FVector2D>* Lava = Look.LavaPositions.Find(S.Number))
			for (const FVector2D& Point : *Lava)
				Light(DinkLayout::MapPixelToUnreal(S.Corners, Point.X, Point.Y, .86),
					Look.LavaIntensity, Look.LavaColour, Look.LavaRadiusCm, false, true, true);
		const FDinkLightProp* Lantern = LightProps.Find(TEXT("hanging_lantern"));
		auto HangLantern = [&](const FVector& Flame, double Yaw)
		{
			Light(Flame, Look.LampIntensity, Look.LampColour, Look.LampRadiusCm, true, true);
			if (Lantern && Lantern->Mesh)
			{
				const FVector Hook = Flame - Lantern->SocketCm;
				const FRotator Facing(0.0, Yaw, 0.0);
				Prop(Lantern->Mesh, FTransform(Facing, Hook));
				Fill(Flame, Look.LampIntensity * .66f, Look.LampColour, true);
				// Keep the light, wick and hanging chain together at their authored height.
				// Floor plans with a raised masonry ceiling need a longer forged support.
				// Cave lanterns already mount flush to their ceiling.
				const double Gap = RoomTop - Hook.Z;
				if (Gap > 1.0)
				{
					static const FName Stems[] = {TEXT("lantern_short"), TEXT("lantern_hall"), TEXT("lantern_vault")};
					for (const FName Key : Stems)
					{
						const FDinkLightProp* Stem = LightProps.Find(Key);
						if (Stem && Stem->Mesh && FMath::Abs(Gap - Stem->MountCm) < 0.5)
						{
							Prop(Stem->Mesh, FTransform(Facing, Hook));
							break;
						}
					}
				}
			}
			SpawnFlame(Flame - FVector(0.0, 0.0, 3.0), Lantern ? Lantern->FlameCm : FVector2D(5.0, 9.0));
		};
		if (const TArray<FVector2D>* Points = Look.LanternPositions.Find(S.Number))
		{
			// Rock faces have no individual wall sprites to host the dungeon torches.
			// Anchor the suspension plate to the ceiling rather than the flame height.
			if (Lantern && Lantern->Mesh)
				for (const FVector2D& Point : *Points)
				{
					const FVector Mount = DinkLayout::MapPixelToUnreal(S.Corners, Point.X, Point.Y, Look.CeilingCm / 100.);
					HangLantern(Mount + Lantern->SocketCm, 37.0 * S.Number + Point.X);
				}
		}
		else if (!Look.bLampsAtWalls)
		{
			for (int32 I = 0; I < Look.LampsPerScreen; ++I)
			{
				FVector At = DinkLayout::MapPixelToUnreal(S.Corners, 600.0 * (I + 0.5) / Look.LampsPerScreen, 215.0);
				// The two courses are orthogonal. Slide across a timber to its closer
				// edge, never along its length to a seam between adjoining pieces.
				for (const FBox& BoundsCm : LanternExclusions)
				{
					if (!BoundsCm.IsInsideXY(At)) continue;
					const FVector Span = BoundsCm.GetSize();
					const int32 Axis = Span.X < Span.Y ? 0 : 1;
					At[Axis] = At[Axis] < BoundsCm.GetCenter()[Axis] ? BoundsCm.Min[Axis] : BoundsCm.Max[Axis];
				}
				HangLantern(FVector(At.X, At.Y, Look.LampHeightCm), 37.0 * I);
			}
		}
	}
	// fire sprites (hearths, flames) light their surroundings; dungeon lamps stand off the wall placements
	auto FromPlacement = [&](FName ClassId, const FString& Origin, const FVector& At, const FVector& Centre)
	{
		const FVector Inward = (FVector(Centre.X, Centre.Y, 0.0) - FVector(At.X, At.Y, 0.0)).GetSafeNormal();
		if (FireClasses.Contains(ClassId))
		{
			Light(FVector(At.X, At.Y, 90.0) + Inward * 45.0, FireIntensity, FireColour, FireRadiusCm, true, true);
		}
		else if (Look.bLampsAtWalls && Look.LampsPerScreen > 0 && ClassId.ToString().StartsWith(TEXT("dungeon_wall_stone")))
		{
			// a stable share of the wall segments carries a torch pool
			if (FCrc::StrCrc32(*Origin) % uint32(FMath::Max(Look.LampsPerScreen, 1)) == 0u)
			{
				const auto* WallFamilies = World->GetSubsystem<UDinkArtFamilySubsystem>();
				FTransform WallToWorld;
				const UStaticMesh* Wall = WallFamilies ? WallFamilies->FindWallPiece(Origin, WallToWorld) : nullptr;
				// Undressed sprite fallback until the family pass has built this screen.
				FVector Axis = FMath::Abs(Inward.X) > FMath::Abs(Inward.Y) ? FVector(FMath::Sign(Inward.X), 0.0, 0.0) : FVector(0.0, FMath::Sign(Inward.Y), 0.0);
				FVector Pivot = At + Axis * 125.0;
				// The coping and corner stones project beyond the masonry. Seat the plate on
				// the actual course, choosing the room side of a two-sided straight run.
				FName SeatMesh;
				const TArray<FVector>* Faces = Wall && Torch ? Torch->WallSeats.Find(Wall->GetFName()) : nullptr;
				if (Faces && !Faces->IsEmpty())
				{
					double Best = -UE_DOUBLE_BIG_NUMBER;
					for (const FVector& Face : *Faces)
					{
						const FWallSeat Candidate = Seat(Wall->GetFName(), WallToWorld, Face);
						const double Score = FVector::DotProduct(Candidate.Normal, Centre - Candidate.Point);
						if (Score > Best)
						{
							Best = Score;
							SeatMesh = Candidate.Mesh;
							Pivot = Candidate.Point;
							Axis = Candidate.Normal;
						}
					}
					// At a junction, snap only to a real wall face near the authored target.
					if (const FVector2D* Offset = Torch->WallOffsets.Find(Origin))
					{
						const FVector Target = Pivot + FVector(*Offset, 0.0);
						double Limit = FMath::Square(20.0);
						for (const FWallSeat& Other : AdjacentSeats)
						{
							const double Distance = FVector::DistSquared2D(Other.Point, Target);
							if (Distance < Limit)
							{
								Limit = Distance;
								SeatMesh = Other.Mesh;
								Pivot = Other.Point;
								Axis = Other.Normal;
							}
						}
					}
				}
				Pivot.Z = Torch ? Torch->MountCm : Look.LampHeightCm - 77.0;
				const FRotator Facing(0.0, Axis.Rotation().Yaw - 90.0, 0.0);
				UE_LOG(LogDink, Verbose, TEXT("Wall torch %s %s at %s axis %s"), *Origin, SeatMesh.IsNone() ? TEXT("fallback") : *SeatMesh.ToString(), *Pivot.ToString(), *Axis.ToString());
				const FVector Flame = Pivot + Facing.RotateVector(Torch ? Torch->SocketCm : FVector(0.0, 33.0, 77.0));
				if (Torch && Torch->Mesh)
				{
					Prop(Torch->Mesh, FTransform(Facing, Pivot));
					Fill(Flame + FVector(0.0, 0.0, 6.0), Look.LampIntensity * .45f, Look.LampColour, /*bFixture*/ true);
				}
				Light(Flame + Axis * 18.0 + FVector(0.0, 0.0, 12.0), Look.LampIntensity, Look.LampColour, Look.LampRadiusCm, true, true);
				SpawnFlame(Flame, Torch ? Torch->FlameCm : FVector2D(14.0, 30.0), /*bWallTorch*/ true);
			}
		}
	};
	for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
	{
		if (!LitNumbers.Contains(It->ScreenNumber) || !It->Origin || !It->Card || It->PlacementKind == TEXT("hardness_only")) continue;
		FromPlacement(It->Origin->ClassId, It->Origin->OriginId.ToString(), It->Card->GetComponentLocation(), Centres[It->ScreenNumber]);
	}
	for (TActorIterator<ADinkGreyboxScreen> It(World); It; ++It)
	{
		if (!LitNumbers.Contains(It->ScreenNumber) || !It->InstanceOrigins) continue;
		TInlineComponentArray<UInstancedStaticMeshComponent*> Components(*It);
		for (const FDinkInstanceOrigin& O : It->InstanceOrigins->Origins)
		{
			for (UInstancedStaticMeshComponent* C : Components)
			{
				FTransform T;
				if (C->GetFName() == O.ComponentName && C->GetInstanceTransform(O.InstanceIndex, T, /*bWorldSpace*/ true))
					FromPlacement(O.ClassId, O.OriginId.ToString(), T.GetLocation(), Centres[It->ScreenNumber]);
			}
		}
	}
	RelightIndoorCards(LitNumbers);
	const float FogDensity = bDress && KitLook->DressFogDensity >= 0.f && !KitLook->WallHeads.IsEmpty() ? KitLook->DressFogDensity : Look.FogDensity;
	if (FogDensity > 0.f)
	{
		ULocalFogVolumeComponent* Fog = NewObject<ULocalFogVolumeComponent>(IndoorSet);
		Fog->SetMobility(EComponentMobility::Movable);
		Fog->SetupAttachment(Root);
		// the volume is a unit sphere of 5 m radius: scale it over the interior
		const double Radius = FMath::Max(Size.X, Size.Y) * 0.75;
		Fog->SetWorldTransform(FTransform(FQuat::Identity, FVector(Mid, 100.0), FVector(Radius / 500.0)));
		Fog->SetRadialFogExtinction(FogDensity);
		Fog->SetHeightFogExtinction(FogDensity);
		Fog->SetHeightFogFalloff(200.f);
		Fog->SetFogAlbedo(FLinearColor(0.75f, 0.8f, 0.9f));
		Fog->RegisterComponent();
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: indoor set for screen %d (%s, interior %s): %.0f x %.0f m, %d fire and lamp lights, %d screens lit"),
		Current.ScreenNumber, bIndoorDungeon ? TEXT("dungeon") : TEXT("interior"), *Current.InteriorId.ToString(), Size.X / 100.0, Size.Y / 100.0, IndoorFireLights.Num(), Lit.Num());
}

void UDinkEnvironmentSubsystem::UpdateIndoor(const ADinkScreenVolume* Current, float DeltaTime)
{
	DINK_PERF_SCOPE(Dink_Env_UpdateIndoor);
	bool bWanted = Current && Current->bIndoor && CVarDinkIndoorEnv.GetValueOnGameThread() != 0 && !IndoorSkipScreens.Contains(Current->ScreenNumber);
	if (bWanted)
	{
		// a screen an art manifest dresses keeps its own authored lighting
		const UDinkArtFamilySubsystem* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
		if (Families && Families->GetPrecedence().Screens.Contains(Current->ScreenNumber)) bWanted = false;
	}
	if (!bWanted)
	{
		if (IndoorSet || IndoorScreen != -1) ClearIndoor();
	}
	else if (IndoorScreen != Current->ScreenNumber)
	{
		BuildIndoor(*Current);
	}
	else if (!IndoorSameScreens.IsEmpty() && (IndoorDressCheck -= DeltaTime) <= 0.f)
	{
		// wall heads stand on the family art, which is dressed screen by screen: once more of the interior has its walls, build again
		IndoorDressCheck = 0.5f;
		const UDinkArtFamilySubsystem* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
		int32 Dressed = 0;
		for (const int32 Number : IndoorSameScreens) if (Families && Families->IsScreenApplied(Number)) ++Dressed;
		if (Dressed != IndoorDressedScreens) BuildIndoor(*Current);
	}
	if (InteriorExposure)
	{
		FPostProcessSettings& S = InteriorExposure->Settings;
		const bool bSet = IndoorSet != nullptr;
		const float EV = (bIndoorDungeon ? DungeonLook.ExposureEV : InteriorLook.ExposureEV) + CVarDinkIndoorEV.GetValueOnGameThread();
		// inside the set the exposure is fixed: an eye adapted to the room, so dark corners stay dark
		S.bOverride_AutoExposureMaxBrightness = bSet;
		S.AutoExposureMinBrightness = bSet ? EV : -8.f;
		S.AutoExposureMaxBrightness = EV;
		S.AutoExposureBias = bSet ? 0.f : CVarDinkInteriorExposureBias.GetValueOnGameThread();
	}
	// animated sprite cards (creatures, people, scripted things): whenever one shows an unlit sprite frame, give it the lit copy of that frame
	if (IndoorSet && LitCardMaterial)
	{
		for (const TWeakObjectPtr<UMeshComponent>& Card : IndoorFollowed)
		{
			UMeshComponent* C = Card.Get();
			UMaterialInterface* M = C && C->GetNumMaterials() > 0 ? C->GetMaterial(0) : nullptr;
			if (!M || IndoorLitSource.Contains(M) || Cast<UMaterialInstanceDynamic>(M) || !MayRelightCard(*C)) continue;
			const UMaterial* Base = M->GetMaterial();
			if (!Base || Base->GetName() != TEXT("M_DinkSprite")) continue;
			TObjectPtr<UMaterialInterface>& Lit = IndoorLitBySource.FindOrAdd(M);
			if (!Lit)
			{
				UTexture* Tex = nullptr;
				if (!M->GetTextureParameterValue(FHashedMaterialParameterInfo(TEXT("Tex")), Tex) || !Tex) continue;
				UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(LitCardMaterial, IndoorSet);
				D->SetTextureParameterValue(TEXT("Tex"), Tex);
				Lit = D;
				IndoorLitSource.Add(D, M);
			}
			C->SetMaterial(0, Lit);
		}
	}
	// fire light: slow breathing plus a quick shimmer, per light
	const double Now = GetWorld()->GetTimeSeconds();
	for (int32 Index = 0; Index < IndoorFireLights.Num(); ++Index)
	{
		if (UPointLightComponent* L = IndoorFireLights[Index])
		{
			const double Ph = Index * 1.7;
			L->SetIntensity(IndoorFireBase[Index] * float(0.9 + 0.06 * FMath::Sin(Now * 2.3 + Ph) + 0.04 * FMath::Sin(Now * 11.0 + Ph * 3.0)));
		}
	}
}

// ---------------------------------------------------------------------------------------------------------------------
// Burnable pines (read-only on the DinkC sprite state)

namespace
{
	/** A value of the script layer's sprite property map (UDinkScriptSpriteComponent::Props, another module), by reflection. */
	bool ReadScriptProp(const AActor& Actor, FName Key, int32& Out)
	{
		for (const UActorComponent* C : Actor.GetComponents())
		{
			if (!C || C->GetClass()->GetFName() != TEXT("DinkScriptSpriteComponent")) continue;
			const FMapProperty* Map = CastField<FMapProperty>(C->GetClass()->FindPropertyByName(TEXT("Props")));
			if (!Map || !CastField<FNameProperty>(Map->KeyProp) || !CastField<FIntProperty>(Map->ValueProp)) return false;
			FScriptMapHelper Helper(Map, Map->ContainerPtrToValuePtr<void>(C));
			if (const uint8* Value = Helper.FindValueFromHash(&Key))
			{
				Out = *reinterpret_cast<const int32*>(Value);
				return true;
			}
			return false;
		}
		return false;
	}
}

void UDinkEnvironmentSubsystem::FindBurnables()
{
	DINK_PERF_SCOPE(Dink_Env_FindBurnables);
	if (BurnClass.IsNone() || !BurnBeforeMesh || !BurnAfterMesh) return;
	// The placements are all loaded at play start and only ever lose eligibility (family/authored tags), so a second
	// world walk finds nothing the first did not: once one burnable is known, the screen change skips the walk.
	if (DinkPerf::FixesEnabled() && !Burnables.IsEmpty()) return;
	for (TActorIterator<ADinkPlaceholderActor> It(GetWorld()); It; ++It)
	{
		ADinkPlaceholderActor* Actor = *It;
		if (!Actor->Origin || !Actor->Card || !Actor->GetRootComponent() || Actor->Origin->ClassId != BurnClass || !BurnScripts.Contains(Actor->Origin->ScriptName)) continue;
		if (Burnables.ContainsByPredicate([Actor](const FDinkBurnable& B) { return B.Actor == Actor; })) continue;
		if (Actor->ActorHasTag(UDinkArtFamilySubsystem::FamilyTag) || Actor->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;
		FDinkBurnable B;
		B.Actor = Actor;
		const FVector Root = Actor->GetActorLocation();
		const double Yaw = DinkArtFamily::StableYaw(Actor->Origin->OriginId.ToString());
		const auto* Screen = Screens.FindByPredicate([Actor](const FScreenInfo& S) { return S.Number == Actor->ScreenNumber; });
		// The actor origin is the sprite point. Its billboard centre is almost two metres west.
		// Project the new picture's hardbox using the screen's local scale on each axis.
		double X = 0, Y = 0;
		FIntRect Box;
		int32 Width = 0, OriginX = 0;
		if (Screen && BurnEntranceMesh && DinkFamilyAnchor::FrameHardbox(89, 10, Box, Width, OriginX) &&
			DinkLayout::MetresToMapPixel(Screen->Corners, DinkLayout::UnrealToMetres(Root), X, Y))
		{
			const auto At = [&](double U, double V) { return DinkLayout::MapPixelToUnreal(Screen->Corners, X + U, Y + V); };
			const double U = (Box.Min.X + Box.Max.X) * .5, V = (Box.Min.Y + Box.Max.Y) * .5;
			const FVector Local = Actor->GetActorTransform().InverseTransformPosition(At(U, V));
			const FVector Scale(FVector::Dist2D(At(Box.Min.X, V), At(Box.Max.X, V)) / 460.,
				FVector::Dist2D(At(U, Box.Min.Y), At(U, Box.Max.Y)) / 260., 1.);
			B.Entrance = NewObject<UStaticMeshComponent>(Actor, TEXT("BurnableEntrance"));
			B.Entrance->SetStaticMesh(BurnEntranceMesh);
			B.Entrance->SetRelativeTransform(FTransform(FRotator::ZeroRotator, FVector(Local.X, Local.Y, 0), Scale));
		}

		auto Attach = [Actor](UStaticMeshComponent* C)
		{
			C->SetMobility(EComponentMobility::Movable);
			C->SetupAttachment(Actor->GetRootComponent());
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetGenerateOverlapEvents(false);
			C->SetCanEverAffectNavigation(false);
			C->SetHiddenInGame(true);
			C->RegisterComponent();
		};
		if (B.Entrance) Attach(B.Entrance);
		auto Tree = [&](UStaticMesh* Mesh, const TCHAR* Name)
		{
			UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(Actor, Name);
			C->SetStaticMesh(Mesh);
			C->SetRelativeTransform(DinkArtFamily::MeshTransform(DinkArtFamily::SeatBounds(Mesh->GetBoundingBox(), true), FVector::ZeroVector, Yaw, 1.f));
			Attach(C);
			return C;
		};
		B.Before = Tree(BurnBeforeMesh, TEXT("BurnableBefore"));
		B.After = Tree(BurnAfterMesh, TEXT("BurnableAfter"));
		// The projectile already supplies the impact light. Keep a column of fire on the
		// trunk during the two half-second waits before the script creates its shock burst.
		if (BurnFire && !bBurnShowCard)
		{
			B.Flames = NewObject<UMaterialBillboardComponent>(Actor, TEXT("BurnableFire"));
			B.Flames->SetMobility(EComponentMobility::Movable);
			B.Flames->SetupAttachment(Actor->GetRootComponent());
			B.Flames->SetRelativeLocation(FVector(0, 0, 164));
			B.Flames->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			B.Flames->SetGenerateOverlapEvents(false);
			B.Flames->SetCanEverAffectNavigation(false);
			B.Flames->SetCastShadow(false);
			B.Flames->SetHiddenInGame(true);
			B.Flames->AddElement(BurnFire, nullptr, false, 151, 248, nullptr);
			B.Flames->RegisterComponent();
		}
		Burnables.Add(B);
	}
}

void UDinkEnvironmentSubsystem::UpdateBurnables()
{
	DINK_PERF_SCOPE(Dink_Env_UpdateBurnables);
	for (FDinkBurnable& B : Burnables)
	{
		ADinkPlaceholderActor* Actor = B.Actor.Get();
		if (!Actor || !Actor->Origin || !Actor->Card || !B.Before || !B.After || B.State == 3) continue;
		int32 Seq = 0, PSeq = 0, Frame = 0;
		ReadScriptProp(*Actor, TEXT("seq"), Seq);
		ReadScriptProp(*Actor, TEXT("pseq"), PSeq);
		ReadScriptProp(*Actor, TEXT("pframe"), Frame);
		// The secret scripts return from dam-fire before it persists an editor override.
		// Derive this anew, including 89/10 -> 32/1 when a placement is loaded again.
		const int32 State = PSeq == 89 && Frame == 10 ? 2 : (Seq == BurnSequence || PSeq == BurnSequence ? 1 : 0);
		if (State == B.State) continue;
		if (B.State < 0 && Actor->Card->bHiddenInGame) { B.State = 3; continue; }
		const bool bOpen = State == 2 && B.Entrance && !bBurnShowCard;
		B.Before->SetHiddenInGame(State != 0);
		B.After->SetHiddenInGame(State == 0 || (State == 2 && (bOpen || bBurnShowCard)));
		if (B.Flames) B.Flames->SetHiddenInGame(State != 1);
		if (B.Entrance)
		{
			B.Entrance->SetHiddenInGame(!bOpen);
			if (bOpen || B.State == 2) bClearsDirty = true;
		}
		Actor->Card->SetHiddenInGame(State == 0 || !bBurnShowCard);
		B.State = State;
		UE_LOG(LogDink, Display, TEXT("DINK ENV: burnable %s state %d (seq %d, pseq %d)"), *Actor->Origin->OriginId.ToString(), State, Seq, PSeq);
	}
}


// ---------------------------------------------------------------------------------------------------------------------
// Indoor: flames, light props, lit sprite cards

void UDinkEnvironmentSubsystem::SpawnFlame(const FVector& At, const FVector2D& SizeCm, bool bWallTorch)
{
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	const bool bUpright = bWallTorch && TorchFlameMaterial;
	UMaterialInterface* Material = bUpright ? TorchFlameMaterial.Get() : FlameMaterial.Get();
	if (!IndoorSet || !Material || !Plane) return;
	// The torch vertex shader turns one upright sheet around the wick. Lanterns
	// and the fallback still use the original pair of crossed additive cards.
	for (int32 Index = 0; Index < (bUpright ? 1 : 2); ++Index)
	{
		const double Yaw = bUpright ? 0.0 : 20.0 + 90.0 * Index;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(IndoorSet);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(IndoorSet->GetRootComponent());
		C->SetStaticMesh(Plane);
		C->SetMaterial(0, Material);
		if (bUpright) C->SetBoundsScale(1.2f);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
		C->SetCastShadow(false);
		C->bAffectDistanceFieldLighting = false;
		C->bAffectDynamicIndirectLighting = false;
		C->SetWorldTransform(FTransform(FRotator(90.0, Yaw, 0.0), At + FVector(0.0, 0.0, SizeCm.Y * 0.42), FVector(SizeCm.Y / 100.0, SizeCm.X / 100.0, 1.0)));
		C->RegisterComponent();
	}
}

bool UDinkEnvironmentSubsystem::MayRelightCard(const UMeshComponent& Card)
{
	// A smashed fitted barrel: its card is covered by the smashed mesh, and the release checks that the card still shows the material it
	// published (PublishedReleaseMatches). With a lit copy on it the break was refused and the room stayed in its loading gate.
	const ADinkPlaceholderActor* Actor = Cast<ADinkPlaceholderActor>(Card.GetOwner());
	return !Actor || !Actor->bHasPublishedLegacyPicture || Actor->Card != &Card;
}

void UDinkEnvironmentSubsystem::RelightIndoorCards(const TSet<int32>& ScreenNumbers)
{
	if (!LitCardMaterial || !IndoorSet || CVarDinkIndoorLitCards.GetValueOnGameThread() == 0) return;
	TMap<FName, int32> Kept, Skipped;
	int32 Count = 0;
	auto Relight = [&](UMeshComponent* C, FName ClassId)
	{
		if (!C || C->bHiddenInGame || C->GetNumMaterials() < 1 || !MayRelightCard(*C)) return;
		UMaterialInterface* M = C->GetMaterial(0);
		const UMaterial* Base = M ? M->GetMaterial() : nullptr;
		// only the importer's unlit sprite material; fire sprites stay what they are: light sources
		if (!Base || Base->GetName() != TEXT("M_DinkSprite") || FireClasses.Contains(ClassId)) return;
		UTexture* Tex = nullptr;
		if (!M->GetTextureParameterValue(FHashedMaterialParameterInfo(TEXT("Tex")), Tex) || !Tex || Tex->GetName() == TEXT("DefaultTexture")) return;
		// a card whose material is already dynamic is being animated by someone else (creatures, effects): leave it
		if (Cast<UMaterialInstanceDynamic>(M)) return;
		UMaterialInstanceDynamic* Lit = UMaterialInstanceDynamic::Create(LitCardMaterial, IndoorSet);
		Lit->SetTextureParameterValue(TEXT("Tex"), Tex);
		IndoorCardRestore.Emplace(C, M);
		C->SetMaterial(0, Lit);
		Kept.FindOrAdd(ClassId)++;
		++Count;
	};
	TArray<ADinkPlaceholderActor*> Placements;
	TArray<ADinkGreyboxScreen*> Grounds;
	if (DinkPerf::FixesEnabled())
	{
		// the interior's own screens from the index (sorted, so the result does not depend on the set's order)
		TArray<int32> Numbers = ScreenNumbers.Array();
		Numbers.Sort();
		for (const int32 Number : Numbers) { Placements.Append(DinkScreenIndex::Placeholders(GetWorld(), Number)); Grounds.Append(DinkScreenIndex::Greybox(GetWorld(), Number)); }
	}
	else
	{
		for (TActorIterator<ADinkPlaceholderActor> It(GetWorld()); It; ++It) Placements.Add(*It);
		for (TActorIterator<ADinkGreyboxScreen> It(GetWorld()); It; ++It) Grounds.Add(*It);
	}
	for (ADinkPlaceholderActor* It : Placements)
	{
		if (!ScreenNumbers.Contains(It->ScreenNumber) || !It->Origin || !It->Card || It->IsHidden()) continue;
		// things that move, animate or get replaced by a script keep the importer's material (their frames are swapped under us otherwise)
		if (It->Brain != 0 || !It->Origin->ScriptName.IsNone() || It->ActorHasTag(TEXT("DinkCreature")) || It->ActorHasTag(TEXT("DinkHumanoid")))
		{
			// something animates or replaces this card's picture: it is followed frame by frame (FollowIndoorCards) instead
			Skipped.FindOrAdd(It->Origin->ClassId)++;
			if (!FireClasses.Contains(It->Origin->ClassId)) IndoorFollowed.Add(It->Card);
			continue;
		}
		Relight(It->Card, It->Origin->ClassId);
	}
	for (ADinkGreyboxScreen* It : Grounds)
	{
		if (!ScreenNumbers.Contains(It->ScreenNumber) || !It->InstanceOrigins) continue;
		TInlineComponentArray<UInstancedStaticMeshComponent*> Components(It);
		for (UInstancedStaticMeshComponent* C : Components)
		{
			FName ClassId;
			for (const FDinkInstanceOrigin& O : It->InstanceOrigins->Origins) if (O.ComponentName == C->GetFName()) { ClassId = O.ClassId; break; }
			Relight(C, ClassId);
		}
	}
	// which sprite cards are still cards on this interior (no family mesh yet): the art backlog, by class
	FString List;
	Kept.ValueSort([](int32 A, int32 B) { return A > B; });
	for (const auto& Pair : Kept) List += FString::Printf(TEXT("%s x%d, "), *Pair.Key.ToString(), Pair.Value);
	FString Left;
	for (const auto& Pair : Skipped) Left += FString::Printf(TEXT("%s x%d, "), *Pair.Key.ToString(), Pair.Value);
	UE_LOG(LogDink, Display, TEXT("DINK ENV: indoor screen %d: %d sprite cards lit by the scene (still cards: %s); left unlit because animated or scripted: %s"), IndoorScreen, Count, *List, *Left);
}

// ---------------------------------------------------------------------------------------------------------------------
// State swaps (the burnt cottage): read-only on the screen's &vision as the placements show it

UStaticMeshComponent* UDinkEnvironmentSubsystem::FDinkStateDetail::Place(USceneComponent* Parent) const
{
	UStaticMeshComponent* Part = NewObject<UStaticMeshComponent>(Parent->GetOwner());
	Part->SetMobility(EComponentMobility::Movable);
	Part->SetupAttachment(Parent);
	Part->SetRelativeTransform(Relative);
	Part->SetStaticMesh(Mesh);
	Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Part->SetGenerateOverlapEvents(false);
	Part->SetCanEverAffectNavigation(false);
	Part->SetReceivesDecals(false);
	Parent->GetOwner()->AddInstanceComponent(Part);
	Part->RegisterComponent();
	return Part;
}

void UDinkEnvironmentSubsystem::UpdateStateSwaps()
{
	DINK_PERF_SCOPE(Dink_Env_StateSwaps);
	if (StateSwaps.IsEmpty() || CVarDinkStateSwaps.GetValueOnGameThread() == 0) return;
	UWorld* World = GetWorld();
	for (FDinkStateSwap& S : StateSwaps)
	{
		// the state is on when a placement gated by that vision value is shown (SetScreenVision un-hides its actor)
		bool bOn = false;
		for (ADinkPlaceholderActor* It : DinkScreenIndex::Placeholders(World, S.Screen)) { bOn = It->ScreenNumber == S.Screen && It->Vision == S.Vision && !It->IsHidden(); if (bOn) break; }
		if (int32(bOn) == S.State) continue;
		const FName ScreenTag(*FString::Printf(TEXT("DinkArtScreen_%d"), S.Screen));
		int32 Changed = 0;
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (!It->ActorHasTag(ScreenTag)) continue;
			TInlineComponentArray<UStaticMeshComponent*> Meshes(*It);
			for (UStaticMeshComponent* M : Meshes)
			{
				if (!DinkEnvMeshSwap::IsSwapVisual(M) || M->GetStaticMesh() != (bOn ? S.From : S.To)) continue;
				// the swap visual took the authored component's Static mobility: a static component refuses a new mesh
				M->SetMobility(EComponentMobility::Movable);
				if (!M->SetStaticMesh(bOn ? S.To : S.From)) continue;
				// Local coordinates follow the actual house, including any landform lift.
				// Register once per transition. The intact body still handles movement and the camera.
				if (bOn)
				{
					for (const FDinkStateDetail& Detail : S.Details)
					{
						S.ActiveDetails.Add(Detail.Place(M));
					}
				}
				++Changed;
			}
		}
		// the swap visual may not exist yet (art is applied after begin play): try again until it does
		if (Changed == 0 && S.State < 0 && !bOn) { S.State = 0; continue; }
		if (Changed == 0 && bOn) continue;
		if (!bOn)
		{
			for (const auto& Part : S.ActiveDetails) if (Part.IsValid()) Part->DestroyComponent();
			S.ActiveDetails.Reset();
		}
		S.State = int32(bOn);
		int32 Hidden = 0;
		if (bOn)
		{
			// the burn holes and floor holes the original paints over the intact house are modelled in the burnt mesh
			for (ADinkPlaceholderActor* It : DinkScreenIndex::Placeholders(World, S.Screen))
			{
				if (It->ScreenNumber != S.Screen || It->Vision != S.Vision || !It->Origin || !It->Card || !S.HideClasses.Contains(It->Origin->ClassId)) continue;
				It->Card->SetHiddenInGame(true);
				++Hidden;
			}
		}
		UE_LOG(LogDink, Display, TEXT("DINK ENV: state swap screen %d vision %d %s: %d visuals now %s, %d decal cards hidden"), S.Screen, S.Vision, bOn ? TEXT("on") : TEXT("off"),
			Changed, *(bOn ? S.To : S.From)->GetName(), Hidden);
	}
}

// ---------------------------------------------------------------------------------------------------------------------
// Town houses (Content/Dink/Data/Art/town_houses.json, written by Scripts/assemble_town_houses.py)

void UDinkEnvironmentSubsystem::LoadTownHouses()
{
	// Two files, one schema: the town houses (Scripts/assemble_town_houses.py) and the structures drawn in several sprites
	// (Scripts/assemble_structures.py: fence runs, bridges, wells). A screen may be in both.
	for (const TCHAR* File : { TEXT("Dink/Data/Art/town_houses.json"), TEXT("Dink/Data/Art/structure_sets.json") }) LoadTownHouseFile(File);
}

void UDinkEnvironmentSubsystem::LoadTownHouseFile(const TCHAR* ContentRelativePath)
{
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / ContentRelativePath))
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return;
	const TSharedPtr<FJsonObject>* ScreensObject = nullptr;
	if (!Root->TryGetObjectField(TEXT("screens"), ScreensObject) || !ScreensObject) return;
	for (const auto& Pair : (*ScreensObject)->Values)
	{
		const TSharedPtr<FJsonObject>* Row = nullptr;
		if (!Pair.Value->TryGetObject(Row) || !Row) continue;
		FDinkTownScreen& Screen = TownScreens.FindOrAdd(FCString::Atoi(*FString(Pair.Key.ToView())));
		const TArray<TSharedPtr<FJsonValue>>* Prints = nullptr;
		if ((*Row)->TryGetArrayField(TEXT("footprints"), Prints) && Prints)
		{
			for (const TSharedPtr<FJsonValue>& FV : *Prints)
			{
				const TSharedPtr<FJsonObject>* F = nullptr;
				if (!FV->TryGetObject(F) || !F) continue;
				FDinkTownScreen::FFootprint Print;
				const TArray<TSharedPtr<FJsonValue>>* V = nullptr;
				if ((*F)->TryGetArrayField(TEXT("px"), V) && V && V->Num() == 2) Print.Px = FVector2D((*V)[0]->AsNumber(), (*V)[1]->AsNumber());
				if ((*F)->TryGetArrayField(TEXT("rect_cm"), V) && V && V->Num() == 4)
					Print.RectCm = FBox2D(FVector2D((*V)[0]->AsNumber(), (*V)[1]->AsNumber()), FVector2D((*V)[2]->AsNumber(), (*V)[3]->AsNumber()));
				double PrintYaw = 0.0;
				if ((*F)->TryGetNumberField(TEXT("yaw"), PrintYaw)) Print.Yaw = float(PrintYaw);
				if (Print.RectCm.bIsValid) Screen.Footprints.Add(Print);
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* Houses = nullptr;
		if (!(*Row)->TryGetArrayField(TEXT("houses"), Houses) || !Houses) continue;
		for (const TSharedPtr<FJsonValue>& HV : *Houses)
		{
			const TSharedPtr<FJsonObject>* House = nullptr;
			if (!HV->TryGetObject(House) || !House) continue;
			const TArray<TSharedPtr<FJsonValue>>* Hide = nullptr;
			(*House)->TryGetArrayField(TEXT("hide"), Hide);
			FString Kind;
			(*House)->TryGetStringField(TEXT("kind"), Kind);
			const bool bFitted = Kind == TEXT("rock-beds") || Kind == TEXT("headlands") ||
				Kind == TEXT("low-cliffs") || Kind == TEXT("scarps");
			TArray<FDinkTownModule>* Destination = &Screen.Modules;
			if ((*House)->HasField(TEXT("vision")))
			{
				int32 Vision = 0;
				if (!(*House)->TryGetNumberField(TEXT("vision"), Vision) || Vision <= 0 || !Hide || Hide->Num() != 1) continue;
				const FString Origin = (*Hide)[0]->AsString();
				if (Origin.IsEmpty() || Screen.Variants.Contains(Origin)) continue;
				FDinkTownVariant& Variant = Screen.Variants.Add(Origin);
				Variant.Vision = Vision;
				const TArray<TSharedPtr<FJsonValue>>* Deck = nullptr;
				if ((*House)->TryGetArrayField(TEXT("deck_cm"), Deck) && Deck && Deck->Num() == 5)
				{
					Variant.Deck = {(*Deck)[0]->AsNumber(), (*Deck)[1]->AsNumber(), (*Deck)[2]->AsNumber(),
						(*Deck)[3]->AsNumber(), (*Deck)[4]->AsNumber()};
				}
				Destination = &Variant.Modules;
			}
			else if (Hide)
			{
				for (const auto& V : *Hide) Screen.Hide.Add(V->AsString());
			}
			const TArray<TSharedPtr<FJsonValue>>* Modules = nullptr;
			if (!(*House)->TryGetArrayField(TEXT("modules"), Modules) || !Modules) continue;
			for (const TSharedPtr<FJsonValue>& MV : *Modules)
			{
				const TSharedPtr<FJsonObject>* M = nullptr;
				if (!MV->TryGetObject(M) || !M) continue;
				FDinkTownModule Module;
				Module.bFittedToTerrain = bFitted;
				(*M)->TryGetBoolField(TEXT("clear_grass"), Module.bClearGrass);
				Module.Mesh = (*M)->GetStringField(TEXT("mesh"));
				const TArray<TSharedPtr<FJsonValue>>* V = nullptr;
				if ((*M)->TryGetArrayField(TEXT("px"), V) && V && V->Num() == 2) Module.Px = FVector2D((*V)[0]->AsNumber(), (*V)[1]->AsNumber());
				if ((*M)->TryGetArrayField(TEXT("offset_cm"), V) && V && V->Num() == 3) Module.OffsetCm = FVector((*V)[0]->AsNumber(), (*V)[1]->AsNumber(), (*V)[2]->AsNumber());
				if ((*M)->TryGetArrayField(TEXT("scale"), V) && V && V->Num() == 3) Module.Scale = FVector((*V)[0]->AsNumber(), (*V)[1]->AsNumber(), (*V)[2]->AsNumber());
				if ((*M)->TryGetArrayField(TEXT("player_hulls_cm"), V) && V)
				{
					for (const auto& Piece : *V)
					{
						const TArray<TSharedPtr<FJsonValue>>* Points = nullptr;
						if (!Piece->TryGetArray(Points) || Points->Num() < 3) continue;
						TArray<FVector2D> Hull;
						for (const auto& Point : *Points)
						{
							const TArray<TSharedPtr<FJsonValue>>* XY = nullptr;
							if (!Point->TryGetArray(XY) || XY->Num() != 2) break;
							Hull.Emplace((*XY)[0]->AsNumber(), (*XY)[1]->AsNumber());
						}
						if (Hull.Num() == Points->Num()) Module.PlayerHullsCm.Add(MoveTemp(Hull));
					}
				}
				double Yaw = 0.0;
				if ((*M)->TryGetNumberField(TEXT("yaw"), Yaw)) Module.Yaw = float(Yaw);
				Destination->Add(MoveTemp(Module));
			}
		}
	}
}

bool UDinkEnvironmentSubsystem::DeckHeight(const FVector2D& WorldXY, float& OutZ) const
{
	for (const FVisibleDeck& Deck : Decks)
	{
		if (!Deck.Bounds.IsInside(WorldXY)) continue;
		const AActor* Owner = Deck.Owner.Get();
		if (!Owner || Owner->IsHidden()) continue;
		const FVector Local = Deck.WorldToLocal.TransformPosition(FVector(WorldXY, 0.));
		if (Deck.Profile.Sample(FVector2D(Local), OutZ))
		{
			OutZ += Deck.Z;
			return true;
		}
	}
	return false;
}

namespace
{
	/** A building or castle wall of the structure sets whose mesh has a body the camera boom can stop at. */
	bool HasCameraBody(const FString& Package, const UStaticMesh& Mesh)
	{
		static const TCHAR* const Buildings[] = {
			TEXT("/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_Straight_"), TEXT("/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_Half"),
			TEXT("/Game/Dink/Photoreal/Structures/SM_Castle_Wall_"), TEXT("/Game/Dink/Photoreal/Structures/SM_Castle_Tower_"),
			TEXT("/Game/Dink/Photoreal/Structures/SM_Castle_Gatehouse"), TEXT("/Game/Dink/Photoreal/Structures/SM_Cottage_Thatched_"),
			TEXT("/Game/Dink/Photoreal/Structures/SM_Cottage_Stonebrook_"), TEXT("/Game/Dink/Photoreal/Structures/SM_Island_Hut_"),
			TEXT("/Game/Dink/Photoreal/Unclaimed/SM_Church_"), TEXT("/Game/Dink/Photoreal/Unclaimed/SM_Log_Cabin_"),
			TEXT("/Game/Dink/Photoreal/SnowLedge/SM_Snow_House_"), TEXT("/Game/Dink/Kits/Stonebrook440/SM_House_")};
		bool bBuilding = false;
		for (const TCHAR* Prefix : Buildings) bBuilding |= Package.StartsWith(Prefix);
		const UBodySetup* Body = bBuilding ? Mesh.GetBodySetup() : nullptr;
		return Body && (Body->AggGeom.GetElementCount() > 0 || Body->GetCollisionTraceFlag() == CTF_UseComplexAsSimple);
	}
}

void UDinkEnvironmentSubsystem::ApplyTownHouses(int32 ScreenNumber, const FDinkScreenCorners& Corners)
{
	DINK_PERF_SCOPE(Dink_Env_ApplyTownHouses);
	const FDinkTownScreen* Town = TownScreens.Find(ScreenNumber);
	if (!Town || TownApplied.Contains(ScreenNumber) || CVarDinkTownHouses.GetValueOnGameThread() == 0) return;
	TownApplied.Add(ScreenNumber);
	UWorld* World = GetWorld();
	int32 Missing = 0;
	const FScreenInfo* const ScreenInfo = Screens.FindByPredicate([ScreenNumber](const FScreenInfo& S) { return S.Number == ScreenNumber; });
	const bool bOutdoorScreen = ScreenInfo && !ScreenInfo->bIndoor;
	auto PlaceModules = [&](AActor& Owner, const TArray<FDinkTownModule>& Modules, bool bVariant)
	{
		// A mirrored wall needs the opposite winding. Culling is shared by all
		// instances in a draw, so keep reflected modules in their own batch.
		TMap<FString, UInstancedStaticMeshComponent*> Standard, Mirrored;
		int32 Count = 0;
		for (const FDinkTownModule& M : Modules)
		{
			const bool bReflected = M.Scale.X * M.Scale.Y * M.Scale.Z < 0.0;
			auto& ByMesh = bReflected ? Mirrored : Standard;
			UInstancedStaticMeshComponent*& Component = ByMesh.FindOrAdd(M.Mesh);
			if (!Component)
			{
				const FString Package = M.Mesh.StartsWith(TEXT("/")) ? M.Mesh : TEXT("/Game/Dink/Photoreal/TownExteriors/") + M.Mesh;
				UStaticMesh* Mesh = FPackageName::DoesPackageExist(Package) ? LoadObject<UStaticMesh>(nullptr, *(Package + TEXT(".") + FPackageName::GetShortName(Package)), nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
				if (!Mesh) { ++Missing; ByMesh.Remove(M.Mesh); continue; }
				Component = NewObject<UInstancedStaticMeshComponent>(&Owner);
				Component->SetMobility(EComponentMobility::Movable);
				Component->SetupAttachment(Owner.GetRootComponent());
				// The origin can rise with the landform. Every module already samples its own ground.
				if (bVariant) Component->SetAbsolute(true, true, true);
				Component->SetStaticMesh(Mesh);
				Component->SetReverseCulling(bReflected);
				// At grazing angles the short screen-space rays hit the same
				// thatch slope, leaving dark spots. Retain the full shadow map.
				if (Package == TEXT("/Game/Dink/Kits/Stonebrook440/SM_House_Stonebrook_TwoStorey_01"))
				{
					Component->bCastContactShadow = false;
				}
				if (Package.StartsWith(TEXT("/Game/Dink/Photoreal/Structures/SM_Lava_Flow_")))
				{
					// Let the raised bed own the glow. The coarse ground mask
					// bleeds white seams onto the turf beside the cooled edge.
					const ADinkGreyboxScreen* Screen = FindGreyboxScreen(ScreenNumber);
					UStaticMeshComponent* Floor = Screen ? Screen->Visual.Get() : nullptr;
					UMaterialInterface* Base = Floor ? Floor->GetMaterial(0) : nullptr;
					if (Base && Base->GetMaterial() && Base->GetMaterial()->GetName() == TEXT("M_Env_Terrain"))
					{
						for (const TCHAR* Layer : {TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D")})
						{
							UTexture* Texture = nullptr;
							const FName Colour(*(FString(TEXT("BC")) + Layer));
							if (!Base->GetTextureParameterValue(FHashedMaterialParameterInfo(Colour), Texture) ||
								!Texture || Texture->GetName() != TEXT("T_Env_LavaCrust_BC")) continue;
							if (UMaterialInstanceDynamic* Ground = Floor->CreateDynamicMaterialInstance(0, Base))
							{
								Ground->SetScalarParameterValue(FName(*(FString(TEXT("EmissiveStrength")) + Layer)), 0.f);
							}
							break;
						}
					}
				}
				// Solid wall bays and outcrops have a separate hull for the
				// camera boom. Keep doorways open and movement on the walk mask.
				const bool bSolidBay = M.Mesh == TEXT("SM_Town_Wall_Plain") || M.Mesh == TEXT("SM_Town_Wall_GableEnd")
					|| M.Mesh == TEXT("SM_Town_Wall_Window_L") || M.Mesh == TEXT("SM_Town_Wall_Window_R");
				// 23 Dec 2026: outdoors the houses and castle walls block the boom too (it ended inside the smithy on 440 and
				// inside the castle wall on 451). Only a mesh that carries a collision body counts; indoors the room limit rules.
				if (bSolidBay || (bOutdoorScreen && HasCameraBody(Package, *Mesh)) || Package.StartsWith(TEXT("/Game/Dink/Photoreal/Structures/SM_Outcrop_")) ||
					Package.StartsWith(TEXT("/Game/Dink/Photoreal/Structures/SM_Basalt_Wall_")) ||
					Package == TEXT("/Game/Dink/Photoreal/Structures/SM_Basalt_Stack") ||
					Package.StartsWith(TEXT("/Game/Dink/Photoreal/Structures/SM_Cave_Shale_")))   // the inner rock walls of the shale caves (257: the eye stood in one)
				{
					Component->SetCollisionResponseToAllChannels(ECR_Ignore);
					Component->SetCollisionResponseToChannel(ECC_Camera, ECR_Block);
					Component->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
				}
				else
				{
					Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
				}
				Component->SetGenerateOverlapEvents(false);
				Component->SetCanEverAffectNavigation(false);
				Component->RegisterComponent();
			}
			const FVector At = DinkLayout::MapPixelToUnreal(Corners, M.Px.X, M.Px.Y) + M.OffsetCm;
			const FTransform ModuleTransform(FRotator(0.0, M.Yaw, 0.0), At, M.Scale);
			// landforms (a visual layer): the module is drawn on the ground under its pivot (never below 0); its player-only
			// blocker stays on the flat floor the player's capsule walks on
			FVector Ground(0.0, 0.0, DinkLandforms::HeightCm(World, FVector2D(At), /*bBelowZero*/ false));
			if (M.bFittedToTerrain)
			{
				// Keep the fitted pivot even if the flat debugging view is active at load.
				const auto* Land = World->GetSubsystem<UDinkLandformsSubsystem>();
				if (Land) Ground.Z = FMath::Max(0.f, Land->GetData().HeightMAtPixel(ScreenNumber, M.Px.X, M.Px.Y) * 100.f);
				FittedSurfaces.AddUnique(Component);
				Component->SetVisibility(Land && Land->IsActive());
			}
			const FTransform Visual(ModuleTransform.GetRotation(), At + Ground, M.Scale);
			Component->AddInstance(Visual, /*bWorldSpace*/ true);
			if (M.bClearGrass && !bVariant)
			{
				// A tuft rooted outside the bounds can still bend over a tool.
				// Leave half a clump on each side, then taper the grass as usual.
				const FBox Tool = Component->GetStaticMesh()->GetBoundingBox();
				const FVector Scale = M.Scale.GetAbs().ComponentMax(FVector(0.001));
				TownGrassProps.Emplace(Visual, Tool.ExpandBy(FVector(20., 20., 0.) / Scale));
				bClearsDirty = true;
			}
			// a wall module drawn thicker than the 1997 house hardness stops the player at the drawn wall (player only; the
			// component sits at the actor's identity, so the world transform is its relative one)
			if (!bVariant)
			{
				if (M.PlayerHullsCm.IsEmpty()) DinkPlayerBlockers::Add(Owner, *Component, ModuleTransform, Component->GetStaticMesh());
				else DinkPlayerBlockers::AddWallSections(Owner, *Component, ModuleTransform, Component->GetStaticMesh(), M.PlayerHullsCm);
			}
			++Count;
		}
		if (bVariant && Count != Modules.Num())
		{
			// Keep the entire original picture if even one supporting piece failed.
			for (auto& Pair : Standard) Pair.Value->DestroyComponent();
			for (auto& Pair : Mirrored) Pair.Value->DestroyComponent();
			return 0;
		}
		return Count;
	};

	// Let ApplyScreenVision hide the whole assembly on the same frame as
	// its source actor. Original hardness alone controls these transitions.
	if (!Town->Variants.IsEmpty())
	{
		for (ADinkPlaceholderActor* It : DinkScreenIndex::Placeholders(World, ScreenNumber))
		{
			if (It->ScreenNumber != ScreenNumber || !It->Origin || !It->Card || It->Vision <= 0) continue;
			const FString Origin = It->Origin->OriginId.ToString();
			const FDinkTownVariant* Group = Town->Variants.Find(Origin);
			if (!Group || Group->Vision != It->Vision || Group->Modules.IsEmpty()) continue;
			if (PlaceModules(*It, Group->Modules, true) == 0)
			{
				UE_LOG(LogDink, Warning, TEXT("DINK ENV: keeping original card for incomplete structure %s"), *Origin);
				continue;
			}
			It->Card->SetHiddenInGame(true);
			if (Group->Deck.Length > 0.)
			{
				// Deck profiles use the first module's shore pivot and heading.
				const FDinkTownModule& M = Group->Modules[0];
				const FVector At = DinkLayout::MapPixelToUnreal(Corners, M.Px.X, M.Px.Y) + M.OffsetCm;
				FVisibleDeck& Deck = Decks.AddDefaulted_GetRef();
				Deck.Owner = It;
				Deck.Profile = Group->Deck;
				Deck.Z = float(At.Z) + DinkLandforms::HeightCm(World, FVector2D(At), false);
				const FTransform Basis(FRotator(0., M.Yaw, 0.), At);
				Deck.WorldToLocal = Basis.Inverse();
				for (double X : {-1., Group->Deck.Length + 1.})
					for (double Y : {-Group->Deck.HalfWidth, Group->Deck.HalfWidth})
						Deck.Bounds += FVector2D(Basis.TransformPosition(FVector(X, Y, 0.)));
			}
		}
		if (Town->Modules.IsEmpty() && Town->Hide.IsEmpty() && Town->Footprints.IsEmpty()) return;
	}
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	AActor* Actor = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
	if (!Actor) return;
	USceneComponent* Root = NewObject<USceneComponent>(Actor, TEXT("TownRoot"));
	Actor->SetRootComponent(Root);
	Root->RegisterComponent();
	TownActors.Add(Actor);
	const int32 Placed = PlaceModules(*Actor, Town->Modules, false);
	if (Placed == 0 && !Town->Modules.IsEmpty()) return; // kit not imported: the sprite cards stay
	// the carpet stays out of the houses and wears short in front of them
	for (const FDinkTownScreen::FFootprint& Print : Town->Footprints)
	{
		const FTransform LocalToWorld(FRotator(0.0, Print.Yaw, 0.0), DinkLayout::MapPixelToUnreal(Corners, Print.Px.X, Print.Px.Y));
		FGrassBlock Block;
		Block.WorldToLocal = LocalToWorld.Inverse();
		Block.LocalRect = Print.RectCm;
		for (const double X : {Print.RectCm.Min.X, Print.RectCm.Max.X}) for (const double Y : {Print.RectCm.Min.Y, Print.RectCm.Max.Y})
			Block.WorldBounds += FVector2D(LocalToWorld.TransformPosition(FVector(X, Y, 0.0)));
		FDinkGrassWindow::IndexBounds(BlocksByCell, GrassCellCm, Block.WorldBounds, GrassBlocks.Add(Block));
	}
	if (!Town->Footprints.IsEmpty()) bGrassSourcesStale = true;
	// the sprite cards the modules stand for (cards only: hardness, warps and scripts are other components and stay)
	int32 Hidden = 0;
	for (ADinkPlaceholderActor* It : DinkScreenIndex::Placeholders(World, ScreenNumber))
	{
		if (It->ScreenNumber != ScreenNumber || !It->Origin || !It->Card || !Town->Hide.Contains(It->Origin->OriginId.ToString())) continue;
		It->Card->SetHiddenInGame(true);
		++Hidden;
	}
	for (ADinkGreyboxScreen* It : DinkScreenIndex::Greybox(World, ScreenNumber))
	{
		if (It->ScreenNumber != ScreenNumber || !It->InstanceOrigins) continue;
		TInlineComponentArray<UInstancedStaticMeshComponent*> Components(It);
		for (const FDinkInstanceOrigin& O : It->InstanceOrigins->Origins)
		{
			if (!Town->Hide.Contains(O.OriginId.ToString())) continue;
			for (UInstancedStaticMeshComponent* C : Components)
			{
				FTransform T;
				if (C->GetFName() != O.ComponentName || !C->GetInstanceTransform(O.InstanceIndex, T, /*bWorldSpace*/ false)) continue;
				// a decor component draws many placements: this one instance shrinks to nothing below the ground (visual only)
				T.SetScale3D(FVector(0.0001));
				T.AddToTranslation(FVector(0.0, 0.0, -2000.0));
				C->UpdateInstanceTransform(O.InstanceIndex, T, /*bWorldSpace*/ false, /*bMarkRenderStateDirty*/ true);
				++Hidden;
			}
		}
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: town houses on screen %d: %d modules placed (%d of unknown mesh), %d sprite cards hidden"), ScreenNumber, Placed, Missing, Hidden);
}

// ---------------------------------------------------------------------------------------------------------------------
// Forest (environment.json `forest`, ground_classes.json `trees`)

void UDinkEnvironmentSubsystem::LoadForest()
{
	const FString Dir = FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/");
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *(Dir + TEXT("environment.json")))
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return;
	const TSharedPtr<FJsonObject>* Forest = nullptr;
	if (!Root->TryGetObjectField(TEXT("forest"), Forest) || !Forest) return;
	auto LoadMeshes = [&](const TCHAR* Key, TArray<TObjectPtr<UStaticMesh>>& Out)
	{
		const TArray<TSharedPtr<FJsonValue>>* Rows = nullptr;
		if (!(*Forest)->TryGetArrayField(Key, Rows) || !Rows) return;
		for (const TSharedPtr<FJsonValue>& V : *Rows)
		{
			const FString Path = V->AsString();
			if (!FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) continue; // wired by name: used when it exists
			if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) Out.Add(M);
		}
	};
	LoadMeshes(TEXT("meshes"), ForestMeshes);
	LoadMeshes(TEXT("understory_meshes"), ForestUnderMeshes);
	double Number = 0.0;
	if (!WoodlandCover.IsEmpty())
	{
		LoadMeshes(TEXT("ferns"), FernMeshes);
		LoadMeshes(TEXT("herbs"), HerbMeshes);
		LoadMeshes(TEXT("mushrooms"), MushroomMeshes);
		LoadMeshes(TEXT("litter"), LitterMeshes);
		if ((*Forest)->TryGetNumberField(TEXT("floor_density_per_m2"), Number)) ForestFloorDensity = float(Number);
		UE_LOG(LogDink, Display, TEXT("DINK ENV: woodland cover on %d screens, %d ferns, %d herbs, %d fungi, %d litter meshes"),
			WoodlandCover.Num(), FernMeshes.Num(), HerbMeshes.Num(), MushroomMeshes.Num(), LitterMeshes.Num());
	}
	if ((*Forest)->TryGetNumberField(TEXT("interior_fill"), Number)) ForestInteriorFill = float(Number);
	if ((*Forest)->TryGetNumberField(TEXT("scale_min"), Number)) ForestScaleMin = float(Number);
	if ((*Forest)->TryGetNumberField(TEXT("scale_max"), Number)) ForestScaleMax = float(Number);
	if ((*Forest)->TryGetNumberField(TEXT("understory_share"), Number)) ForestUnderShare = float(Number);
	if ((*Forest)->TryGetNumberField(TEXT("cull_cm"), Number)) ForestCullCm = float(Number);
	// relief and water tiles (same data file, same life cycle as the forest)
	const TSharedPtr<FJsonObject>* Relief = nullptr;
	if (Root->TryGetObjectField(TEXT("relief"), Relief) && Relief)
	{
		auto LoadStones = [&](const TCHAR* Field, TArray<TObjectPtr<UStaticMesh>>& Stones)
		{
			const TArray<TSharedPtr<FJsonValue>>* Paths = nullptr;
			if (!(*Relief)->TryGetArrayField(Field, Paths) || !Paths) return;
			for (const auto& V : *Paths)
			{
				const FString Path = V->AsString();
				if (!FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT("."))))) continue;
				if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet)) Stones.Add(M);
			}
		};
		LoadStones(TEXT("meshes"), ReliefMeshes);
		LoadStones(TEXT("granite_meshes"), GraniteMeshes);
		if ((*Relief)->TryGetNumberField(TEXT("fill"), Number)) ReliefFill = float(Number);
		if ((*Relief)->TryGetNumberField(TEXT("sink"), Number)) ReliefSink = float(Number);
		if ((*Relief)->TryGetNumberField(TEXT("cull_cm"), Number)) ReliefCullCm = float(Number);
	}
	const TSharedPtr<FJsonObject>* WaterTiles = nullptr;
	if (Root->TryGetObjectField(TEXT("water_tiles"), WaterTiles) && WaterTiles)
	{
		FString Path;
		if ((*WaterTiles)->TryGetStringField(TEXT("material"), Path) && FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT(".")))))
			WaterTileMaterial = LoadObject<UMaterialInterface>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if ((*WaterTiles)->TryGetNumberField(TEXT("height_cm"), Number)) WaterTileHeightCm = float(Number);
		if ((*WaterTiles)->TryGetStringField(TEXT("fallback_material"), Path) && FPackageName::DoesPackageExist(Path.Left(Path.Find(TEXT(".")))))
			WaterTileFallbackMaterial = LoadObject<UMaterialInterface>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if ((*WaterTiles)->TryGetNumberField(TEXT("fallback_height_cm"), Number)) WaterTileFallbackHeightCm = float(Number);
	}
	const TSharedPtr<FJsonObject>* Snow = nullptr;
	TArray<FString> SnowClasses;
	if (Root->TryGetObjectField(TEXT("snow_exposure"), Snow) && Snow)
	{
		if ((*Snow)->TryGetNumberField(TEXT("bias_ev"), Number)) SnowBiasEV = float(Number);
		if ((*Snow)->TryGetNumberField(TEXT("full_share"), Number)) SnowFullShare = FMath::Max(float(Number), 0.01f);
		if ((*Snow)->TryGetNumberField(TEXT("min_share"), Number)) SnowMinShare = float(Number);
		(*Snow)->TryGetStringArrayField(TEXT("classes"), SnowClasses);
	}
	if (ForestMeshes.IsEmpty() && ReliefMeshes.IsEmpty() && !WaterTileMaterial && SnowClasses.IsEmpty()) return;
	Root.Reset();
	if (!FFileHelper::LoadFileToString(Text, *(Dir + TEXT("ground_classes.json")))
		|| !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return;
	const TSharedPtr<FJsonObject>* Rows = nullptr;
	if (!Root->TryGetObjectField(TEXT("screens"), Rows) || !Rows) return;
	int32 Count = 0, ReliefCount = 0;
	for (const auto& Pair : (*Rows)->Values)
	{
		const TSharedPtr<FJsonObject>* Row = nullptr;
		const TArray<TSharedPtr<FJsonValue>>* Trees = nullptr;
		if (!Pair.Value->TryGetObject(Row) || !Row) continue;
		const int32 ScreenNumber = FCString::Atoi(*FString(Pair.Key.ToView()));
		const TSharedPtr<FJsonObject>* Classes = nullptr;
		bool bRowIndoor = false;
		(*Row)->TryGetBoolField(TEXT("indoor"), bRowIndoor);
		if (!SnowClasses.IsEmpty() && !bRowIndoor && (*Row)->TryGetObjectField(TEXT("classes"), Classes) && Classes)
		{
			double White = 0.0, All = 0.0;
			for (const auto& Class : (*Classes)->Values)
			{
				const double Tiles = Class.Value->AsNumber();
				All += Tiles;
				if (SnowClasses.Contains(FString(Class.Key.ToView()))) White += Tiles;
			}
			const float Share = All > 0.0 ? float(White / All) : 0.f;
			if (Share >= SnowMinShare) SnowShare.Add(ScreenNumber, Share);
		}
		const TArray<TSharedPtr<FJsonValue>>* Rocks = nullptr;
		if (!ReliefMeshes.IsEmpty() && (*Row)->TryGetArrayField(TEXT("relief"), Rocks) && Rocks)
		{
			TArray<FDinkReliefRock>& OutRocks = ReliefRocks.Add(ScreenNumber);
			for (const TSharedPtr<FJsonValue>& V : *Rocks)
			{
				const TArray<TSharedPtr<FJsonValue>>* P = nullptr;
				if (!V->TryGetArray(P) || !P || P->Num() < 4) continue;
				FDinkReliefRock Rock;
				Rock.Px = FVector2D((*P)[0]->AsNumber(), (*P)[1]->AsNumber());
				Rock.ClearPx = float((*P)[2]->AsNumber());
				Rock.Tier = int32((*P)[3]->AsNumber());
				// The fifth field in a relief point is its tile class (1 = rock_mass).
				Rock.bGranite = P->Num() > 4 && (*P)[4]->AsNumber() == 1.;
				OutRocks.Add(Rock);
				++ReliefCount;
			}
		}
		const TArray<TSharedPtr<FJsonValue>>* Rects = nullptr;
		const TArray<TSharedPtr<FJsonValue>>* Block = nullptr;
		if ((*Row)->TryGetArrayField(TEXT("water_block"), Block) && Block)
		{
			TArray<FBox2D>& OutBlock = WaterBlockRects.Add(ScreenNumber);
			for (const TSharedPtr<FJsonValue>& V : *Block)
			{
				const TArray<TSharedPtr<FJsonValue>>& R = V->AsArray();
				if (R.Num() == 4) OutBlock.Add(FBox2D(FVector2D(R[0]->AsNumber(), R[1]->AsNumber()), FVector2D(R[2]->AsNumber(), R[3]->AsNumber())));
			}
		}
		if (WaterTileMaterial && (*Row)->TryGetArrayField(TEXT("water_tiles"), Rects) && Rects)
		{
			// the sea weight at the sheet's corners, edge middles and centre (`water_sea_patch`, water_sea_patches), or
			// one weight for the whole sheet (`water_sea`: a number, or true = 1, from an older export)
			bool bSea = false;
			double Sea = 0.0;
			const TArray<TSharedPtr<FJsonValue>>* Patch = nullptr;
			if ((*Row)->TryGetArrayField(TEXT("water_sea_patch"), Patch) && Patch && Patch->Num() == 9)
			{
				TArray<float>& Out = WaterTileSea.Add(ScreenNumber);
				for (const TSharedPtr<FJsonValue>& V : *Patch) Out.Add(FMath::Clamp(float(V->AsNumber()), 0.f, 1.f));
			}
			else if ((*Row)->TryGetNumberField(TEXT("water_sea"), Sea) && Sea > 0.0) WaterTileSea.Add(ScreenNumber).Init(float(FMath::Min(Sea, 1.0)), 9);
			else if ((*Row)->TryGetBoolField(TEXT("water_sea"), bSea) && bSea) WaterTileSea.Add(ScreenNumber).Init(1.f, 9);
			TArray<FBox2D>& OutRects = WaterTileRects.Add(ScreenNumber);
			for (const TSharedPtr<FJsonValue>& V : *Rects)
			{
				const TArray<TSharedPtr<FJsonValue>>* P = nullptr;
				if (!V->TryGetArray(P) || !P || P->Num() < 4) continue;
				OutRects.Add(FBox2D(FVector2D((*P)[0]->AsNumber(), (*P)[1]->AsNumber()), FVector2D((*P)[2]->AsNumber(), (*P)[3]->AsNumber())));
			}
		}
		if (ForestMeshes.IsEmpty() || !(*Row)->TryGetArrayField(TEXT("trees"), Trees) || !Trees) continue;
		TArray<FDinkForestTree>& Out = ForestTrees.Add(ScreenNumber);
		for (const TSharedPtr<FJsonValue>& V : *Trees)
		{
			const TArray<TSharedPtr<FJsonValue>>* P = nullptr;
			if (!V->TryGetArray(P) || !P || P->Num() < 2) continue;
			FDinkForestTree Tree;
			Tree.Px = FVector2D((*P)[0]->AsNumber(), (*P)[1]->AsNumber());
			Tree.bEdge = P->Num() > 2 && (*P)[2]->AsNumber() > 0.5;
			Out.Add(Tree);
			++Count;
		}
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: forest: %d tree points on %d screens, %d tree meshes, %d understory meshes"), Count, ForestTrees.Num(), ForestMeshes.Num(), ForestUnderMeshes.Num());
	UE_LOG(LogDink, Display, TEXT("DINK ENV: relief: %d rock points on %d screens, %d rock meshes; water tiles on %d screens"), ReliefCount, ReliefRocks.Num(), ReliefMeshes.Num(), WaterTileRects.Num());
}

const ADinkGreyboxScreen* UDinkEnvironmentSubsystem::FindGreyboxScreen(int32 ScreenNumber)
{
	const TWeakObjectPtr<ADinkGreyboxScreen>* Found = GreyboxScreens.Find(ScreenNumber);
	if (Found && Found->IsValid()) return Found->Get();
	// streaming levels add screens later: look again at most once a second
	const double Now = FPlatformTime::Seconds();
	if (Now - GreyboxScreensScan < 1.0) return nullptr;
	GreyboxScreensScan = Now;
	GreyboxScreens.Reset();
	for (TActorIterator<ADinkGreyboxScreen> It(GetWorld()); It; ++It) GreyboxScreens.Add(It->ScreenNumber, *It);
	Found = GreyboxScreens.Find(ScreenNumber);
	return Found ? Found->Get() : nullptr;
}

bool UDinkEnvironmentSubsystem::ReliefDiscBlocked(const FVector& Centre, double RadiusCm) const
{
	// Blocked = the walker collision (DinkHardSolid / DinkHardLow prisms, 3 m tall) stands at the centre and on a ring at the
	// rock's radius. A downward trace meets a prism's top; the open ground (the same trimesh's floor) is hit near Z 0.
	FCollisionObjectQueryParams Hard;
	Hard.AddObjectTypesToQuery(DinkCollision::HardSolid);
	Hard.AddObjectTypesToQuery(DinkCollision::HardLow);
	auto Blocked = [&](const FVector2D& XY)
	{
		FHitResult Hit;
		return GetWorld()->LineTraceSingleByObjectType(Hit, FVector(XY.X, XY.Y, 450.0), FVector(XY.X, XY.Y, -50.0), Hard) && Hit.ImpactPoint.Z > 150.0;
	};
	if (!Blocked(FVector2D(Centre))) return false;
	for (int32 K = 0; K < 12; ++K)
	{
		const double A = K * PI / 6.0;
		if (!Blocked(FVector2D(Centre) + FVector2D(FMath::Cos(A), FMath::Sin(A)) * RadiusCm)) return false;
	}
	return true;
}

UMaterialInterface* UDinkEnvironmentSubsystem::CreateTileWater(int32 ScreenNumber)
{
	if (!WaterTileMaterial || !WaterTileRects.Contains(ScreenNumber)) return nullptr;
	const FString MaskPath = FString::Printf(TEXT("/Game/Dink/_Generated/Screens/SCR_%03d/T_GroundMask_SCR_%03d.T_GroundMask_SCR_%03d"), ScreenNumber, ScreenNumber, ScreenNumber);
	UTexture2D* Mask = FPackageName::DoesPackageExist(MaskPath.Left(MaskPath.Find(TEXT(".")))) ? LoadObject<UTexture2D>(nullptr, *MaskPath, nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
	// The shoreline lives in the mask's alpha. A world generated before the water banks (or without a mask) has none:
	// its mask alpha is opaque everywhere, which the texture build stores without an alpha channel (BC1), and the
	// shore material would draw no water at all. Say so once per screen and lay the old rectangle sheets instead.
	bool bShoreline = false;
	if (Mask)
	{
#if WITH_EDITOR
		UTexture* const Pending[] = {Mask};
		FTextureCompilingManager::Get().FinishCompilation(Pending);    // PIE: the platform data may still be building
#endif
		bShoreline = Mask->HasAlphaChannel();
	}
	if (!bShoreline) return nullptr;
	UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(WaterTileMaterial, this);
	MID->SetTextureParameterValue(TEXT("ShoreMask"), Mask);
	if (const TArray<float>* Sea = WaterTileSea.Find(ScreenNumber))
	{
		// toward the sea, as the importer sets a water fill (DinkGreyboxAssets.cpp): M_Env_WaterShore blends from
		// silty pond water to the sea's blue-green body by these nine weights over the screen
		static const TCHAR* const PatchNames[9] = {TEXT("SeaNW"), TEXT("SeaN"), TEXT("SeaNE"), TEXT("SeaW"), TEXT("SeaC"),
			TEXT("SeaE"), TEXT("SeaSW"), TEXT("SeaS"), TEXT("SeaSE")};
		for (int32 I = 0; I < 9 && I < Sea->Num(); ++I) MID->SetScalarParameterValue(PatchNames[I], (*Sea)[I]);
	}
	return MID;
}

void UDinkEnvironmentSubsystem::ApplyRelief(int32 ScreenNumber, const FDinkScreenCorners& Corners)
{
	DINK_PERF_SCOPE(Dink_Env_ApplyRelief);
	const TArray<FDinkReliefRock>* Rocks = ReliefRocks.Find(ScreenNumber);
	const TArray<FBox2D>* Water = WaterTileRects.Find(ScreenNumber);
	if ((!Rocks && !Water) || ReliefApplied.Contains(ScreenNumber)) return;
	// Rocks are fitted to the screen's walker collision (below): wait until that collision is in the world.
	const ADinkGreyboxScreen* CollisionHost = FindGreyboxScreen(ScreenNumber);
	if (Rocks && (!CollisionHost || !CollisionHost->CollisionSolid || !CollisionHost->CollisionSolid->IsRegistered())) return;
	ReliefApplied.Add(ScreenNumber);
	const int32 MaxTier = CVarDinkRelief.GetValueOnGameThread();
	const bool bWater = Water && WaterTileMaterial && CVarDinkWaterTiles.GetValueOnGameThread() != 0;
	const bool bRocks = Rocks && !ReliefMeshes.IsEmpty() && MaxTier > 0;
	if (!bWater && !bRocks) return;
	// a screen an art manifest dresses keeps its own ground
	const UDinkArtFamilySubsystem* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
	if (Families && Families->GetPrecedence().Screens.Contains(ScreenNumber)) return;
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	AActor* Actor = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
	if (!Actor) return;
	USceneComponent* Root = NewObject<USceneComponent>(Actor, TEXT("ReliefRoot"));
	Actor->SetRootComponent(Root);
	Root->RegisterComponent();
	ForestActors.Add(Actor);
	auto Quiet = [&](UStaticMeshComponent* C)
	{
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Root);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		C->SetCanEverAffectNavigation(false);
	};
	int32 Placed = 0, Sheets = 0, Dropped = 0;
	if (bRocks)
	{
		// centimetres per map pixel on this screen (the settlement layout stretches screens: measure, do not assume)
		const double CmPerPx = FVector::Dist2D(DinkLayout::MapPixelToUnreal(Corners, 250.0, 200.0), DinkLayout::MapPixelToUnreal(Corners, 350.0, 200.0)) / 100.0;
		TMap<UStaticMesh*, UInstancedStaticMeshComponent*> ByMesh;
		const auto* Land = GetWorld()->GetSubsystem<UDinkLandformsSubsystem>();
		const auto* Patch = Land && Land->IsActive() && Land->GetChasmMaterial() ? Land->GetData().Screens.Find(ScreenNumber) : nullptr;
		auto PlaceRock = [&](UStaticMesh* Mesh, const FVector2D& XY, double Radius, uint32 Seed, double HeightScale, float Sink)
		{
			float Z = 0.f;
			FVector Normal = FVector::UpVector;
			DinkLandforms::GroundAt(GetWorld(), XY, Z, Normal);
			UInstancedStaticMeshComponent*& Component = ByMesh.FindOrAdd(Mesh);
			if (!Component)
			{
				const bool bOutcrop = GraniteMeshes.Contains(Mesh);
				const FName Name = bOutcrop ? FName(*(FString(TEXT("Relief_")) + Mesh->GetName())) : NAME_None;
				Component = NewObject<UInstancedStaticMeshComponent>(Actor, Name);
				Quiet(Component);
				Component->SetStaticMesh(Mesh);
				if (bOutcrop)
				{
					// As on the assembled outcrops, keep the eye outside the
					// convex hull. Movement remains on the original walk mask.
					Component->SetCollisionResponseToAllChannels(ECR_Ignore);
					Component->SetCollisionResponseToChannel(ECC_Camera, ECR_Block);
					Component->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
				}
				if (!bSceneryPreloaded) Component->SetCullDistances(0, int32(ReliefCullCm));
				Component->RegisterComponent();
			}
			const FTransform Fit = DinkTerrainFit::Rock(Mesh->GetBoundingBox(), FVector(XY, Z), Radius, Normal,
				UE_TWO_PI * Unit(Hash3(Seed, 3u, 4u)), Sink, HeightScale);
			Component->AddInstance(Fit, /*bWorldSpace*/ true);
		};

		for (int32 I = 0; I < Rocks->Num(); ++I)
		{
			const FDinkReliefRock& Rock = (*Rocks)[I];
			if (Rock.Tier > MaxTier) continue;
			const uint32 H = Hash3(uint32(ScreenNumber), uint32(I), 0x20C4u);
			// The granite kit has long buried roots. Fit the ledge and its
			// smaller fragments within the same checked disc as the old stone.
			const bool bGranite = Rock.bGranite && !GraniteMeshes.IsEmpty();
			const auto& Palette = bGranite ? GraniteMeshes : ReliefMeshes;
			const float Sink = bGranite ? .435f : ReliefSink;
			UStaticMesh* Mesh = Palette[int32(H % uint32(Palette.Num()))];
			const FBox Box = Mesh->GetBoundingBox();
			const double Half = FMath::Max(FVector2D(Box.GetExtent()).Size(), 1.0);       // the footprint's corner: no yaw can push it past the disc
			float Scale = float(ReliefFill * Rock.ClearPx * CmPerPx / Half);
			// The disc was measured on the exported hardness; the player walks on the screen's collision, which can be
			// open where the export counted a void as closed (14 Nov 2026, alpha QA: Dink walked into these rocks on
			// SCR_177/184/188). Shrink the rock until its whole disc stands on blocked collision; drop it if it cannot.
			const FVector Centre = DinkLayout::MapPixelToUnreal(Corners, Rock.Px.X, Rock.Px.Y);
			while (Scale > 0.f && !ReliefDiscBlocked(Centre, Half * Scale)) Scale = Half * Scale > 60.0 ? Scale * 0.8f : 0.f;
			if (Scale <= 0.f) { ++Dropped; continue; }
			const double Radius = Half * Scale;
			// Relief is optional scenery. Keep the whole cluster clear of the open edge.
			if (Patch && DinkChasm::Touches(Patch->Chasm, FVector2D(Rock.Px), Radius / CmPerPx)) { ++Dropped; continue; }
			PlaceRock(Mesh, FVector2D(Centre), Radius, H, 1., Sink);
			// Weathered fragments gather on one side. Each fragment samples its own
			// ground height and fits wholly inside the same verified blocked disc.
			if (Radius >= 86. && Unit(Hash3(H, 42u, 6u)) < .78f)
			{
				const double Bearing = UE_TWO_PI * Unit(Hash3(H, 48u, 2u));
				const int32 Count = 2 + int32(Hash3(H, 29u, 8u) % 3u);
				for (int32 J = 0; J < Count; ++J)
				{
					const uint32 Seed = Hash3(H, uint32(J), 221u);
					const double Angle = Bearing + .39 * J + .15 * Unit(Seed);
					const double Size = Radius * (.13 + .14 * Unit(Hash3(Seed, 10u, 2u))) / (1. + .16 * J);
					const FVector2D Offset = FVector2D(FMath::Cos(Angle), FMath::Sin(Angle)) * (Radius - Size);
					PlaceRock(Palette[Seed % uint32(Palette.Num())], FVector2D(Centre) + Offset, Size, Seed,
						.54 + .34 * Unit(Hash3(Seed, 16u, 12u)), Sink);
				}
			}
			++Placed;
		}
	}
	if (bWater)
	{
		// One sheet over the whole screen. The shore material reads the screen's terrain mask (alpha = signed distance to
		// the drawn waterline, written by the world export from natural_shore): clear at the waterline, deeper and
		// darker away from it, nothing on land. So the water ends on a shoreline, not on the tile rectangles.
		UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
		UMaterialInterface* Shore = CreateTileWater(ScreenNumber);
		if (!Shore && Plane)
		{
			UE_LOG(LogDink, Warning, TEXT("DINK ENV: water tiles on screen %d: %s, so the shore water cannot be drawn; %s. Regenerate the world (Scripts/import_greybox.sh --region all)."),
				ScreenNumber, TEXT("missing terrain mask or shoreline alpha"),
				WaterTileFallbackMaterial ? TEXT("drawing the old rectangle sheets") : TEXT("no fallback material, drawing nothing"));
			for (const FBox2D& R : *Water)
			{
				if (!WaterTileFallbackMaterial) break;
				const FVector A = DinkLayout::MapPixelToUnreal(Corners, R.Min.X, R.Min.Y), B = DinkLayout::MapPixelToUnreal(Corners, R.Max.X, R.Min.Y);
				const FVector C = DinkLayout::MapPixelToUnreal(Corners, R.Min.X, R.Max.Y), D = DinkLayout::MapPixelToUnreal(Corners, R.Max.X, R.Max.Y);
				UStaticMeshComponent* Sheet = NewObject<UStaticMeshComponent>(Actor);
				Quiet(Sheet);
				Sheet->SetStaticMesh(Plane);
				Sheet->SetMaterial(0, WaterTileFallbackMaterial);
				Sheet->SetCastShadow(false);
				const FVector Mid = (A + B + C + D) * 0.25 + FVector(0.0, 0.0, WaterTileFallbackHeightCm);
				const FVector AxisX = (B - A), AxisY = (C - A);
				Sheet->SetWorldTransform(FTransform(FRotationMatrix::MakeFromXY(AxisX, AxisY).Rotator(), Mid, FVector(AxisX.Size() / 100.0, AxisY.Size() / 100.0, 1.0)));
				Sheet->RegisterComponent();
				++Sheets;
			}
		}
		if (Shore)
		{
			// A rectangular plane cannot follow the sheared and tapered screens of the world layout.
			UProceduralMeshComponent* Sheet = NewObject<UProceduralMeshComponent>(Actor);
			Sheet->SetupAttachment(Root);
			DinkLandforms::ConfigureGround(*Sheet);
			Sheet->SetCanEverAffectNavigation(false);
			Sheet->SetCastShadow(false);
			const FVector Pivot = DinkLayout::MapPixelToUnreal(Corners, 300, 200);
			Sheet->SetWorldLocation(Pivot);
			DinkLandforms::CreateWaterSection(*Sheet, 0, Corners, Pivot, WaterTileHeightCm);
			Sheet->SetMaterial(0, Shore);
			if (FMath::IsNearlyEqual(double(WaterTileHeightCm), DinkWeather::ShoreZ))
				if (auto* Life = GetWorld()->GetSubsystem<UDinkWorldLifeSubsystem>()) Life->RegisterShore(Sheet, 0);
			Sheet->RegisterComponent();
			++Sheets;
		}
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: relief on screen %d: %d rocks of %d points (tier <= %d; %d dropped: open collision), %d water sheets"), ScreenNumber, Placed, Rocks ? Rocks->Num() : 0, MaxTier, Dropped, Sheets);
}

static TAutoConsoleVariable<int32> CVarDinkWaterBlockers(TEXT("dink.WaterBlockers"), 1,
	TEXT("1 = the player stops at the drawn waterline (ground_classes.json water_block: player-only blockers over the drawn water past the 1997 outline); 0 = off. Read when a screen is dressed."));

void UDinkEnvironmentSubsystem::ApplyWaterBlockers(int32 ScreenNumber, const FDinkScreenCorners& Corners)
{
	DINK_PERF_SCOPE(Dink_Env_ApplyWaterBlockers);
	const TArray<FBox2D>* Rects = WaterBlockRects.Find(ScreenNumber);
	if (!Rects || Rects->IsEmpty() || WaterBlockApplied.Contains(ScreenNumber) || CVarDinkWaterBlockers.GetValueOnGameThread() == 0) return;
	WaterBlockApplied.Add(ScreenNumber);
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	AActor* Actor = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
	if (!Actor) return;
	// one collision-only procedural mesh per screen at the actor's identity: a convex box per rect, from 50 cm under the
	// ground to 1.5 m over it, profile DinkPlayerBlock (the player capsule blocks; nothing else responds)
	UProceduralMeshComponent* Block = NewObject<UProceduralMeshComponent>(Actor, TEXT("WaterBlockers"), RF_Transient);
	Actor->SetRootComponent(Block);
	Block->bUseAsyncCooking = false;
	Block->bUseComplexAsSimpleCollision = false;
	Block->SetVisibility(false);
	Block->SetHiddenInGame(true);
	Block->SetCastShadow(false);
	Block->SetCanEverAffectNavigation(false);
	Block->SetGenerateOverlapEvents(false);
	Block->ComponentTags.Add(TEXT("DinkWaterBlocker"));
	for (const FBox2D& R : *Rects)
	{
		TArray<FVector> Points;
		for (const FVector2D& P : {R.Min, FVector2D(R.Max.X, R.Min.Y), R.Max, FVector2D(R.Min.X, R.Max.Y)})
		{
			const FVector At = DinkLayout::MapPixelToUnreal(Corners, P.X, P.Y);
			Points.Add(At - FVector(0.0, 0.0, 50.0));
			Points.Add(At + FVector(0.0, 0.0, 150.0));
		}
		Block->AddCollisionConvexMesh(Points);
	}
	Block->SetCollisionProfileName(DinkCollision::ProfilePlayerBlock);
	Block->RegisterComponent();
	ForestActors.Add(Actor);
	UE_LOG(LogDink, Display, TEXT("DINK ENV: water blockers on screen %d: %d boxes along the drawn waterline (player only)"), ScreenNumber, Rects->Num());
}

void UDinkEnvironmentSubsystem::ApplyForest(int32 ScreenNumber, const FDinkScreenCorners& Corners)
{
	DINK_PERF_SCOPE(Dink_Env_ApplyForest);
	const TArray<FDinkForestTree>* Trees = ForestTrees.Find(ScreenNumber);
	if (!Trees || ForestMeshes.IsEmpty() || ForestApplied.Contains(ScreenNumber) || CVarDinkForest.GetValueOnGameThread() == 0) return;
	// Trunks stand only where the walker collision blocks (see ReliefDiscBlocked): wait until it is in the world.
	const ADinkGreyboxScreen* CollisionHost = FindGreyboxScreen(ScreenNumber);
	if (!CollisionHost || !CollisionHost->CollisionSolid || !CollisionHost->CollisionSolid->IsRegistered()) return;
	ForestApplied.Add(ScreenNumber);
	// a screen an art manifest dresses keeps its own vegetation
	const UDinkArtFamilySubsystem* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
	if (Families && Families->GetPrecedence().Screens.Contains(ScreenNumber)) return;
	FActorSpawnParameters SP;
	SP.ObjectFlags |= RF_Transient;
	AActor* Actor = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, SP);
	if (!Actor) return;
	USceneComponent* Root = NewObject<USceneComponent>(Actor, TEXT("ForestRoot"));
	Actor->SetRootComponent(Root);
	Root->RegisterComponent();
	ForestActors.Add(Actor);
	TMap<UStaticMesh*, UInstancedStaticMeshComponent*> ByMesh;
	auto Place = [&](UStaticMesh* Mesh, const FVector& At, float Yaw, float Scale)
	{
		UInstancedStaticMeshComponent*& Component = ByMesh.FindOrAdd(Mesh);
		if (!Component)
		{
			Component = NewObject<UInstancedStaticMeshComponent>(Actor);
			Component->SetMobility(EComponentMobility::Movable);
			Component->SetupAttachment(Root);
			Component->SetStaticMesh(Mesh);
			Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Component->SetGenerateOverlapEvents(false);
			Component->SetCanEverAffectNavigation(false);
			if (!bSceneryPreloaded) Component->SetCullDistances(0, int32(ForestCullCm));
			// Shade the lower whorls more than the tips. One shared instance keeps the
			// imported kit unchanged, including the dry needles of burnt trees.
			if (CVarDinkWoodland.GetValueOnGameThread())
			{
				for (int32 Slot = 0; Slot < Component->GetNumMaterials(); ++Slot)
				{
					UMaterialInterface* Source = Component->GetMaterial(Slot);
					if (!Source || Source->GetFName() != TEXT("MI_Veg_PineNeedles")) continue;
					if (!PineNeedles)
					{
						PineNeedles = UMaterialInstanceDynamic::Create(Source, this);
						PineNeedles->SetVectorParameterValue(TEXT("Tint"), FLinearColor(.41f, .56f, .43f));
						PineNeedles->SetScalarParameterValue(TEXT("Specular"), .045f);
						PineNeedles->SetScalarParameterValue(TEXT("Translucency"), .19f);
						PineNeedles->SetScalarParameterValue(TEXT("RootShade"), .7f);
						PineNeedles->SetScalarParameterValue(TEXT("DepthShade"), .78f);
						PineNeedles->SetScalarParameterValue(TEXT("BackShade"), .86f);
					}
					Component->SetMaterial(Slot, PineNeedles);
				}
			}
			// wind-swayed trees: cached rest-pose shadow pages (dink.Perf.StaticForestShadows; the trees still sway)
			DinkPerf::CacheVegetationShadows(*Component, Mesh);
			Component->RegisterComponent();
		}
		Component->AddInstance(FTransform(FRotator(0.0, Yaw, 0.0), At, FVector(Scale)), /*bWorldSpace*/ true);
	};
	int32 Placed = 0, Under = 0, Dropped = 0;
	for (int32 I = 0; I < Trees->Num(); ++I)
	{
		const FDinkForestTree& Tree = (*Trees)[I];
		const uint32 H = Hash3(uint32(ScreenNumber), uint32(I), 0x7F0E57u);
		// the rows a player can see carry every tree; deeper in, where only a camera above the crowns would look, fewer
		if (!Tree.bEdge && Unit(Hash3(H, 1u, 2u)) > ForestInteriorFill) continue;
		FVector At = DinkLayout::MapPixelToUnreal(Corners, Tree.Px.X, Tree.Px.Y);
		At.Z += DinkLandforms::HeightCm(GetWorld(), FVector2D(At));
		const float TreeScale = FMath::Lerp(ForestScaleMin, ForestScaleMax, Unit(Hash3(H, 5u, 6u)));
		// a trunk the player could walk into is not drawn (alpha QA, 14 Nov 2026: the exported points can lie on
		// ground the collision leaves open); the trunk is about 45 cm round at scale 1
		if (!ReliefDiscBlocked(At, 45.0 * TreeScale)) { ++Dropped; continue; }
		Place(ForestMeshes[int32(H % uint32(ForestMeshes.Num()))], At, Unit(Hash3(H, 3u, 4u)) * 360.f, TreeScale);
		++Placed;
		if (Tree.bEdge && !ForestUnderMeshes.IsEmpty() && Unit(Hash3(H, 7u, 8u)) < ForestUnderShare)
		{
			// ferns and bushes at the feet of the edge trees, within the tree's own unwalkable 8 px
			const float Angle = Unit(Hash3(H, 9u, 10u)) * 2.f * PI;
			const float Reach = 25.f + 35.f * Unit(Hash3(H, 11u, 12u));
			// Each offset plant needs its own root height. Even half a metre from the
			// trunk, reusing the trunk height left whole ferns suspended on downhill sides.
			FVector RootAt = At + FVector(FMath::Cos(Angle), FMath::Sin(Angle), 0.f) * Reach;
			RootAt.Z = DinkLandforms::HeightCm(GetWorld(), FVector2D(RootAt)) - 2.;
			Place(ForestUnderMeshes[int32(Hash3(H, 13u, 14u) % uint32(ForestUnderMeshes.Num()))], RootAt,
				Unit(Hash3(H, 15u, 16u)) * 360.f, FMath::Lerp(0.8f, 1.25f, Unit(Hash3(H, 17u, 18u))));
			++Under;
		}
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: forest on screen %d: %d trees of %d points (%d dropped: open collision), %d understory plants"), ScreenNumber, Placed, Trees->Num(), Dropped, Under);
}

static TAutoConsoleVariable<int32> CVarDinkDecalFromCard(TEXT("dink.DecalFromCard"), 1,
	TEXT("1 (default): a sprite-class ground decal is at least as large as the 1997 card it replaces. 0: the class's fixed size (the old look, for before/after captures). Read when a screen's decals are made."));

void UDinkEnvironmentSubsystem::CardDecalSquare(const FTransform& CardWorld, double GroundZ, double MinSideCm, double Margin, FVector& OutCentre, double& OutHalfCm, double& OutYaw)
{
	const FVector Scale = CardWorld.GetScale3D(), At = CardWorld.GetLocation();
	const double WidthCm = FMath::Abs(Scale.X) * 100.0, HeightCm = FMath::Abs(Scale.Z) * 100.0;
	OutYaw = CardWorld.Rotator().Yaw;
	const FVector North = FRotator(0.0, OutYaw, 0.0).RotateVector(FVector(0.0, -1.0, 0.0));
	OutCentre = FVector(At.X, At.Y, GroundZ) + North * ((At.Z - GroundZ) + 0.5 * HeightCm);
	OutHalfCm = 0.5 * FMath::Max(MinSideCm, FMath::Max(WidthCm, HeightCm) * FMath::Max(1.0, Margin));
}

void UDinkEnvironmentSubsystem::DecalGroundFit(TFunctionRef<double(const FVector2D&)> GroundCm, const FVector& Centre, double HalfNorthCm, double HalfEastCm, double YawDeg, double MinHalfDepthCm, double& OutLiftCm, double& OutHalfDepthCm, FVector* OutNormal, double MaxTiltDeg)
{
	// the ground under the middle, the corners and the edge middles of the footprint
	const FRotator Turn(0.0, YawDeg, 0.0);
	OutLiftCm = GroundCm(FVector2D(Centre));
	auto At = [&](int32 I, int32 J) { return GroundCm(FVector2D(Centre + Turn.RotateVector(FVector(J * HalfEastCm, I * HalfNorthCm, 0.0)))); };
	// the slope of the footprint (cm per cm along the footprint's own two axes), 0 when the decal is laid level
	double SlopeJ = 0.0, SlopeI = 0.0;
	if (OutNormal)
	{
		SlopeJ = HalfEastCm > 1.0 ? (At(0, 1) - At(0, -1)) / (2.0 * HalfEastCm) : 0.0;
		SlopeI = HalfNorthCm > 1.0 ? (At(1, 0) - At(-1, 0)) / (2.0 * HalfNorthCm) : 0.0;
		const double Steep = FMath::Sqrt(SlopeJ * SlopeJ + SlopeI * SlopeI), MaxSteep = FMath::Tan(FMath::DegreesToRadians(FMath::Clamp(MaxTiltDeg, 0.0, 80.0)));
		if (Steep > MaxSteep) { SlopeJ *= MaxSteep / Steep; SlopeI *= MaxSteep / Steep; }
		*OutNormal = Turn.RotateVector(FVector(-SlopeJ, -SlopeI, 1.0).GetSafeNormal());
	}
	double Off = 0.0;
	for (int32 I = -1; I <= 1; ++I) for (int32 J = -1; J <= 1; ++J)
	{
		if (I == 0 && J == 0) continue;
		Off = FMath::Max(Off, FMath::Abs(At(I, J) - (OutLiftCm + SlopeJ * J * HalfEastCm + SlopeI * I * HalfNorthCm)));
	}
	if (OutNormal) Off *= OutNormal->Z;      // measured along the tilted box's own depth
	// deep enough to reach the highest and the lowest ground under it; capped, so a decal at the foot of a cliff does not paint the face
	OutHalfDepthCm = FMath::Clamp(Off + MinHalfDepthCm, MinHalfDepthCm, FMath::Max(MinHalfDepthCm, 90.0));
}

// The two original visions already gate the fires and the remains. Keep
// the soot with one static placement in each vision so a reset, revisit
// or save restore also restores the intact room without polling the story.
void UDinkEnvironmentSubsystem::DressCottageFire(UWorld* World, const FVector& Centre)
{
	UMaterialInterface* Finish = LoadObject<UMaterialInterface>(nullptr,
		TEXT("/Game/Dink/Materials/Environment/M_Env_HouseSoot.M_Env_HouseSoot"));
	if (!Finish) return;
	for (ADinkPlaceholderActor* P : DinkScreenIndex::Placeholders(World, 1))
	{
		if (!P->Origin || P->ScreenNumber != 1) continue;
		// The six burn holes already carry their own blackened rims and
		// cavities. Project the ash onto the boards and plaster behind them.
		if (P->Vision == 2 && P->Card && P->Origin->ClassId == TEXT("burn_hole_decal"))
			P->Card->SetReceivesDecals(false);
		const FString Origin = P->Origin->OriginId.ToString();
		const bool bFire = P->Vision == 1 && Origin == TEXT("S001_P27");
		const bool bRuins = P->Vision == 2 && Origin == TEXT("S001_P44");
		if (!bFire && !bRuins) continue;
		static const FName Name(TEXT("CottageSoot"));
		if (FindObjectFast<UDecalComponent>(P, Name)) continue;
		UDecalComponent* Stain = NewObject<UDecalComponent>(P, Name);
		Stain->SetAbsolute(true, true, true);
		Stain->SetWorldLocationAndRotation(Centre + FVector(0., 0., 355.), FRotator(-90., 0., 0.));
		// Unreal fades projections over the outer quarter of their depth.
		// Keep both the boards and the ridge inside the full-strength zone.
		Stain->DecalSize = FVector(510., 785., 890.);
		Stain->SetFadeScreenSize(0.f);
		Stain->SetSortOrder(-5);
		UMaterialInstanceDynamic* Surface = UMaterialInstanceDynamic::Create(Finish, Stain);
		Surface->SetVectorParameterValue(TEXT("RoomCentre"), FLinearColor(Centre.X, Centre.Y, Centre.Z, 1.f));
		Surface->SetScalarParameterValue(TEXT("Deposit"), bFire ? .72f : 1.f);
		Stain->SetDecalMaterial(Surface);
		P->AddInstanceComponent(Stain);
		Stain->RegisterComponent();
		if (bRuins && !CottageDebris.IsEmpty())
		{
			// Use the room coordinates, independent of P44's card scale and rotation.
			// Hidden-in-game on the original vision actor gates the entire assembly.
			USceneComponent* Floor = NewObject<USceneComponent>(P, TEXT("CottageDebris"));
			Floor->SetAbsolute(true, true, true);
			Floor->SetWorldLocation(Centre);
			P->AddInstanceComponent(Floor);
			Floor->RegisterComponent();
			for (const FDinkStateDetail& Detail : CottageDebris) Detail.Place(Floor);
		}
	}
}

void UDinkEnvironmentSubsystem::ApplyDecals(int32 ScreenNumber)
{
	DINK_PERF_SCOPE(Dink_Env_ApplyDecals);
	// Half the depth of a decal's box on flat ground: 40 cm drew the blood up the root flare of a tree that stood beside a
	// splat (screen 91), in long stretched streaks. On the landforms the box lies on the ground under its middle and deepens by
	// the largest height difference under its footprint (DecalGroundFit).
	static constexpr double DecalDepthCm = 18.0;
	if (DecalClasses.IsEmpty() || DecalScreens.Contains(ScreenNumber)) return;
	DecalScreens.Add(ScreenNumber);
	if (ScreenNumber == 1)
	{
		for (const FScreenInfo& Screen : Screens)
		{
			if (Screen.Number != 1) continue;
			DressCottageFire(GetWorld(), DinkLayout::MapPixelToUnreal(Screen.Corners, 300., 250.));
			break;
		}
	}
	// screens and origins the authored-art manifests handle keep their own treatment
	const UDinkArtFamilySubsystem* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
	if (Families && Families->GetPrecedence().Screens.Contains(ScreenNumber)) return;
	int32 Count = 0;
	const bool bFromCard = CVarDinkDecalFromCard.GetValueOnGameThread() != 0;
	// One rule for the size (CardDecalSquare): a decal is never smaller than the 1997 card it replaces.
	//  - a picture decal (the decal drawn from this very picture frame): the card's square, not turned, so every drop lies
	//    where the picture had it (the screen's own turn: pitched down, the sheet's left-right runs east-west and its top is north; seen in game 16 Nov);
	//  - else one cell of the class atlas at the card's square (or the class size if that is larger), turned by a stable hash.
	// Returns false when the class has nothing to show for this picture (pictures only, and this frame is not among them).
	// CardFlat and FlatGroundZ are the card and its ground on the importer's flat floor (the landforms' lift taken off);
	// HolderLiftCm is what the landforms add (or will add) to the component the decal hangs on, at that component's own point.
	const UWorld* World = GetWorld();
	auto Place = [bFromCard, World](UDecalComponent* C, const FDinkDecalClass& Decal, int32 Sequence, int32 Frame, const FTransform& CardFlat, double FlatGroundZ, double HolderLiftCm, double HolderLiftNowCm, const FString& Origin) -> bool
	{
		FVector Centre;
		double Half = 0.0, CardYaw = 0.0;
		// the decal on the raised ground (#153): the height under its middle, the box deep enough for the slope.
		// The holder rises by its own height (now or when the layer snaps it), so the decal is set that much lower here.
		auto Lay = [&](double HalfNorth, double HalfEast, double Yaw)
		{
			double Lift = 0.0, Depth = DecalDepthCm;
			FVector Normal = FVector::UpVector;
			// clamped at 0 as every drawn thing but the wading player (SnapPlacedActors)
			DecalGroundFit([World](const FVector2D& P) { return double(DinkLandforms::HeightCm(World, P, /*bBelowZero*/ false)); }, Centre, HalfNorth, HalfEast, CardYaw, DecalDepthCm, Lift, Depth, &Normal);
			C->DecalSize = FVector(Depth, HalfNorth, HalfEast);
			// laid on the slope: the level decal turned by the smallest turn that brings up onto the ground's normal, so a drop keeps its shape on a bank
			C->SetWorldLocationAndRotation(Centre + FVector(0.0, 0.0, Lift - HolderLiftCm + HolderLiftNowCm), FQuat::FindBetweenNormals(FVector::UpVector, Normal) * FRotator(-90.0, Yaw, 0.0).Quaternion());
		};
		if (const TObjectPtr<UMaterialInterface>* Picture = Decal.Pictures.Find(Sequence * 100 + Frame))
		{
			CardDecalSquare(CardFlat, FlatGroundZ, 0.0, 1.15, Centre, Half, CardYaw);
			C->SetDecalMaterial(*Picture);
			Lay(Half, Half, CardYaw);
			return true;
		}
		if (Decal.Materials.IsEmpty()) return false;
		C->SetDecalMaterial(Decal.Materials[int32(FCrc::StrCrc32(*Origin) % uint32(Decal.Materials.Num()))]);
		CardDecalSquare(CardFlat, FlatGroundZ, Decal.SizeCm, 1.15, Centre, Half, CardYaw);
		if (!bFromCard)
		{
			// the old look, for before/after captures: the class's fixed size at the card's foot
			Centre = FVector(CardFlat.GetLocation().X, CardFlat.GetLocation().Y, FlatGroundZ);
			Half = Decal.SizeCm * 0.5;
		}
		Lay(Half, Half, DinkArtFamily::StableYaw(Origin));
		return true;
	};
	for (ADinkPlaceholderActor* It : DinkScreenIndex::Placeholders(GetWorld(), ScreenNumber))
	{
		if (It->ScreenNumber != ScreenNumber || !It->Origin || !It->Card || !It->GetRootComponent()) continue;
		const FDinkDecalClass* Decal = DecalClasses.Find(It->Origin->ClassId);
		// scripted, animated or already dressed placements keep what they have
		// a class a state swap models in its mesh (the burn holes of the burnt cottage) is that swap's business
		if (Decal && StateSwaps.ContainsByPredicate([&](const FDinkStateSwap& S) { return S.Screen == ScreenNumber && S.HideClasses.Contains(It->Origin->ClassId); })) continue;
		if (!Decal || !It->Origin->ScriptName.IsNone() || It->Brain != 0 || It->Card->bHiddenInGame
			|| It->ActorHasTag(UDinkArtFamilySubsystem::FamilyTag) || It->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;
		const FString Origin = It->Origin->OriginId.ToString();
		if (Families && Families->GetPrecedence().Origins.Contains(Origin)) continue;
		UDecalComponent* C = NewObject<UDecalComponent>(It, TEXT("EnvDecal"));
		C->SetupAttachment(It->GetRootComponent());
		// the screen's turn from the actor (a card may be billboarded towards the camera; its actor is not). The landforms
		// lift a placement by the height at its own point (SnapPlacedActors): taken off here, the decal's own ground put on.
		const double LiftNow = DinkLandforms::ActorLiftCm(It);
		const double LiftDue = DinkLandforms::HeightCm(World, FVector2D(It->GetActorLocation()), /*bBelowZero*/ false);
		const FTransform CardFlat(It->GetActorRotation(), It->Card->GetComponentLocation() - FVector(0.0, 0.0, LiftNow), It->Card->GetComponentScale());
		if (!Place(C, *Decal, It->Origin->Sequence, It->Origin->Frame, CardFlat, It->GetActorLocation().Z - LiftNow, LiftDue, LiftNow, Origin)) { C->DestroyComponent(); continue; }
		It->AddInstanceComponent(C);
		C->RegisterComponent();
		It->Card->SetHiddenInGame(true);
		++Count;
	}
	// Background placements (the original's type 0, baked into the screen as instances; all 46 placed blood splats are such):
	// one decor component draws one sprite frame. It is replaced only when every instance in it may be (hiding single
	// instances would mean editing the greybox's instance data), the same rule the family layer follows.
	const UDinkLandformsSubsystem* Landforms = World->GetSubsystem<UDinkLandformsSubsystem>();
	for (ADinkGreyboxScreen* It : DinkScreenIndex::Greybox(GetWorld(), ScreenNumber))
	{
		if (It->ScreenNumber != ScreenNumber || !It->InstanceOrigins || !It->GetRootComponent() || It->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;
		TMap<FName, TArray<const FDinkInstanceOrigin*>> ByComponent;
		for (const FDinkInstanceOrigin& O : It->InstanceOrigins->Origins) ByComponent.FindOrAdd(O.ComponentName).Add(&O);
		TInlineComponentArray<UInstancedStaticMeshComponent*> Components(It);
		for (const auto& Pair : ByComponent)
		{
			UInstancedStaticMeshComponent* Decor = nullptr;
			for (UInstancedStaticMeshComponent* IC : Components) if (IC->GetFName() == Pair.Key) Decor = IC;
			if (!Decor || Decor->bHiddenInGame) continue;
			const FDinkDecalClass* Decal = nullptr;
			bool bAll = true;
			for (const FDinkInstanceOrigin* O : Pair.Value)
			{
				const FDinkDecalClass* D = DecalClasses.Find(O->ClassId);
				if (!D || (Decal && D != Decal) || !O->ScriptName.IsNone() || (Families && Families->GetPrecedence().Origins.Contains(O->OriginId.ToString()))
					|| (D->Materials.IsEmpty() && !D->Pictures.Contains(O->Sequence * 100 + O->Frame))
					|| StateSwaps.ContainsByPredicate([&](const FDinkStateSwap& S) { return S.Screen == ScreenNumber && S.HideClasses.Contains(O->ClassId); }))
				{
					bAll = false;
					break;
				}
				Decal = D;
			}
			if (!bAll || !Decal) continue;
			int32 Made = 0;
			for (const FDinkInstanceOrigin* O : Pair.Value)
			{
				FTransform Card;
				if (!Decor->GetInstanceTransform(O->InstanceIndex, Card, /*bWorldSpace*/ true)) continue;
				const FString Origin = O->OriginId.ToString();
				UDecalComponent* C = NewObject<UDecalComponent>(It, FName(*FString::Printf(TEXT("EnvDecal_%s"), *Origin)));
				C->SetupAttachment(It->GetRootComponent());
				// the greybox ground is world Z 0 (the family layer stands its instances on the same plane) and its actor is
				// never lifted; the landforms lift the instance itself (LiftScreenDecor): taken off. The screen's turn from its actor.
				const double Lifted = Landforms ? Landforms->DecorLiftCm(Decor, O->InstanceIndex) : 0.0;
				const FTransform CardFlat(It->GetActorRotation(), Card.GetLocation() - FVector(0.0, 0.0, Lifted), Card.GetScale3D());
				if (!Place(C, *Decal, O->Sequence, O->Frame, CardFlat, 0.0, 0.0, 0.0, Origin)) { C->DestroyComponent(); continue; }
				It->AddInstanceComponent(C);
				C->RegisterComponent();
				// a hidden instance leaves no card for the carpet to open round: the decal asks for its clearing itself
				OpenGrassUnder(C);
				++Made;
			}
			if (Made > 0) Decor->SetHiddenInGame(true);
			Count += Made;
		}
	}
	if (Count > 0) UE_LOG(LogDink, Display, TEXT("DINK ENV: %d ground decals on screen %d"), Count, ScreenNumber);
}

bool UDinkEnvironmentSubsystem::IsScreenDressed(int32 ScreenNumber) const
{
	return DressedScreens.Contains(ScreenNumber);
}

bool UDinkEnvironmentSubsystem::UsesAuthoredGrass(int32 ScreenNumber) const
{
	if (!IsScreenDressed(ScreenNumber)) return false;
	const auto* Land = GetWorld()->GetSubsystem<UDinkLandformsSubsystem>();
	return !Land || !Land->UsesFieldSurface(ScreenNumber);
}

static float SampleDinkCover(const TArray<uint8>& Mask, double MapX, double MapY, int32 CoverW, int32 CoverH)
{
	// bilinear between the cell centres of the cover grid (clamped at the screen's rim): the carpet's edge follows the
	// terrain mask's soft edge instead of stepping along grid cells (round 7: the steps read as a hard card line)
	const double X = FMath::Clamp(MapX / 600.0 * CoverW - 0.5, 0.0, double(CoverW - 1));
	const double Y = FMath::Clamp(MapY / 400.0 * CoverH - 0.5, 0.0, double(CoverH - 1));
	const int32 X0 = FMath::FloorToInt32(X), Y0 = FMath::FloorToInt32(Y);
	const int32 X1 = FMath::Min(X0 + 1, CoverW - 1), Y1 = FMath::Min(Y0 + 1, CoverH - 1);
	const float FX = float(X - X0), FY = float(Y - Y0);
	auto At = [&](int32 CX, int32 CY) { return Mask[CY * CoverW + CX] / 255.f; };
	return FMath::Lerp(FMath::Lerp(At(X0, Y0), At(X1, Y0), FX), FMath::Lerp(At(X0, Y1), At(X1, Y1), FX), FY);
}

// Background tasks read only immutable numbers and arrays. Mesh IDs are
// palette indices. All UObject lookups, scene queries and registrations
// stay on the game thread, including hand-built surfaces without masks.
struct FDinkGrassSampler
{
	using FGrassSource = UDinkEnvironmentSubsystem::FGrassSource;
	using FGrassBlock = UDinkEnvironmentSubsystem::FGrassBlock;
	using FGrassClear = UDinkEnvironmentSubsystem::FGrassClear;
	using FScreenInfo = UDinkEnvironmentSubsystem::FScreenInfo;
	using FShorePoint = UDinkEnvironmentSubsystem::FShorePoint;
	float GrassDensityPerM2, AccentDensityPerM2, GrassMinCover, GrassScaleMin;
	float GrassScaleMax, GrassCellCm, ForestFloorDensity, GrassLeanDeg;
	float GrassHeightMin, GrassHeightMax, GrassFieldVariation, GrassFieldScale;
	float GrassFieldFootprint, EdgeFeather, RankEdgeShare, RankDensityPerM2;
	float DryShare, AccentCluster;
	int32 CoverW, CoverH;
	TMap<int32, TArray<uint8>> Cover, WoodlandCover;
	TSet<FIntPoint> WoodlandCells;
	FDinkGrassCoverIndex GrassCover;
	TSet<int32> FlowerKinds;
	TArray<FGrassBlock> GrassBlocks;
	TArray<FGrassSource> GrassSources;
	TArray<FScreenInfo> Screens;
	TArray<FBox2D> ScreenBounds;
	TMap<FIntPoint, TArray<int32>> BlocksByCell, SourcesByCell, ScreenGrid;
	TMap<FIntPoint, TArray<FShorePoint>> ShorePoints;
	bool bSceneryPreloaded;
	FDinkLandformsData Terrain;
	FDinkLandformsIndex TerrainIndex;
	TSet<int32> Authored;
	TSet<FIntPoint> TraceBatches;
	TArray<int32> GrassMeshes, GrassShortMeshes, GrassDryMeshes, GrassRankMeshes, AccentMeshes;
	TArray<int32> MushroomMeshes, LitterMeshes, FernMeshes, HerbMeshes, ShoreMeshes;
	TArray<double> RankHeights;
	int32 Lupines, Bracken, Cattails;
	bool bActiveLand, bProbe;

	FDinkGrassSampler(const UDinkEnvironmentSubsystem& Env, TArray<UStaticMesh*>& Palette)
		: GrassDensityPerM2(Env.GrassDensityPerM2), AccentDensityPerM2(Env.AccentDensityPerM2),
		  GrassMinCover(Env.GrassMinCover), GrassScaleMin(Env.GrassScaleMin),
		  GrassScaleMax(Env.GrassScaleMax), GrassCellCm(Env.GrassCellCm),
		  ForestFloorDensity(Env.ForestFloorDensity), GrassLeanDeg(Env.GrassLeanDeg),
		  GrassHeightMin(Env.GrassHeightMin), GrassHeightMax(Env.GrassHeightMax),
		  GrassFieldVariation(Env.GrassFieldVariation), GrassFieldScale(Env.GrassFieldScale),
		  GrassFieldFootprint(Env.GrassFieldFootprint), EdgeFeather(Env.EdgeFeather),
		  RankEdgeShare(Env.RankEdgeShare), RankDensityPerM2(Env.RankDensityPerM2),
		  DryShare(Env.DryShare), AccentCluster(Env.AccentCluster),
		  CoverW(Env.CoverW), CoverH(Env.CoverH),
		  Cover(Env.Cover), WoodlandCover(Env.WoodlandCover),
		  WoodlandCells(Env.WoodlandCells), GrassCover(Env.GrassCover),
		  FlowerKinds(Env.FlowerKinds), GrassBlocks(Env.GrassBlocks),
		  GrassSources(Env.GrassSources), Screens(Env.Screens),
		  ScreenBounds(Env.ScreenBounds), BlocksByCell(Env.BlocksByCell),
		  SourcesByCell(Env.SourcesByCell), ScreenGrid(Env.ScreenGrid),
		  ShorePoints(Env.ShorePoints), bSceneryPreloaded(Env.bSceneryPreloaded)
	{
		Palette.Reset();
		Palette.Add(nullptr);
		auto IDs = [&](const TArray<TObjectPtr<UStaticMesh>>& Source, TArray<int32>& Out)
		{
			for (UStaticMesh* Mesh : Source) Out.Add(Palette.AddUnique(Mesh));
		};
		IDs(Env.GrassMeshes, GrassMeshes);
		IDs(Env.GrassShortMeshes, GrassShortMeshes);
		IDs(Env.GrassDryMeshes, GrassDryMeshes);
		IDs(Env.GrassRankMeshes, GrassRankMeshes);
		IDs(Env.AccentMeshes, AccentMeshes);
		IDs(Env.MushroomMeshes, MushroomMeshes);
		IDs(Env.LitterMeshes, LitterMeshes);
		IDs(Env.FernMeshes, FernMeshes);
		IDs(Env.HerbMeshes, HerbMeshes);
		IDs(Env.ShoreMeshes, ShoreMeshes);
		Lupines = Palette.AddUnique(Env.Lupines.Get());
		Bracken = Palette.AddUnique(Env.Bracken.Get());
		Cattails = Palette.AddUnique(Env.Cattails.Get());
		for (UStaticMesh* M : Env.GrassRankMeshes) RankHeights.Add(FMath::Max(1., M->GetBoundingBox().GetSize().Z));
		bProbe = !Env.IsScreenDressed(-1);
		const auto* Land = Env.GetWorld()->GetSubsystem<UDinkLandformsSubsystem>();
		bActiveLand = Land && Land->IsActive();
		if (bActiveLand)
		{
			Terrain = Land->GetData();
			TerrainIndex.Build(Terrain);
		}
		for (int32 I = 0; I < Screens.Num(); ++I)
		{
			const FScreenInfo& Screen = Screens[I];
			if (Screen.bIndoor || !Env.UsesAuthoredGrass(Screen.Number)) continue;
			Authored.Add(Screen.Number);
			TSet<FIntPoint> Cells;
			FDinkGrassCoverIndex::Include(Cells, GrassCellCm, ScreenBounds[I].ExpandBy(1.));
			for (FIntPoint Cell : Cells) TraceBatches.Add(FDinkGrassBatch::Origin(Cell));
		}
	}

	bool HasSource(FIntPoint Cell) const
	{
		return !bSceneryPreloaded || GrassCover.Meadow.Contains(Cell) || WoodlandCells.Contains(Cell) || ShorePoints.Contains(Cell);
	}

	float Height(const FVector2D& At, bool* bFound = nullptr) const
	{
		double X = 0., Y = 0.;
		const int32 Number = TerrainIndex.ScreenAt(Terrain, At, X, Y);
		if (bFound) *bFound = Number != 0;
		return Number ? Terrain.HeightMAtPixel(Number, X, Y) * 100.f : 0.f;
	}

	void Surface(const FVector2D& At, float& Z, FVector& Normal) const
	{
		bool bFound;
		const float H = Height(At, &bFound);
		if (!bFound) return;
		Z = H;
		const FVector2D X(10., 0.), Y(0., 10.);
		Normal = FVector(Height(At - X) - Height(At + X), Height(At - Y) - Height(At + Y), 20.).GetSafeNormal();
	}

	const TArray<int32>& ScreensNear(const FVector2D& At) const
	{
		static const TArray<int32> Empty;
		constexpr double Step = UDinkEnvironmentSubsystem::ScreenGridCm;
		const auto* Found = ScreenGrid.Find(FIntPoint(FMath::FloorToInt32(At.X / Step), FMath::FloorToInt32(At.Y / Step)));
		return Found ? *Found : Empty;
	}

	bool GroundAt(const FVector2D& WorldXY, uint32 Hash, float& OutZ, float& LastCover, bool bWoodland,
		TConstArrayView<int32> Blocks, const UDinkEnvironmentSubsystem* TraceOwner) const;
	float MaskCoverAt(const FVector2D& At) const;
	float GrassClearAt(const FVector2D& At, const TArray<FGrassClear>& Candidates) const;
	void GrassInfluence(const FVector2D& At, const TArray<int32>& Candidates, float& Rank, float& Wear, float& Short) const;
	void GatherGrassCell(FIntPoint Cell, float Density, TArray<int32>& Table, TArray<TArray<FTransform>>& Instances,
		const TArray<FGrassClear>& NearClears, const UDinkEnvironmentSubsystem* TraceOwner) const;
};

struct FDinkGrassWork
{
	TArray<int32> Meshes;
	TArray<TArray<FTransform>> Instances;
	TArray<int32, TInlineAllocator<32>> Ends[4];
	TArray<FDinkGrassSampler::FGrassClear> Clears[4];
	int32 FirstAccent = 0;
	TAtomic<bool> Cancelled{false};

	void Sample(const FDinkGrassSampler& Source, FIntPoint Origin, float Density, const UDinkEnvironmentSubsystem* TraceOwner)
	{
		Meshes.Append(Source.GrassMeshes);
		Meshes.Append(Source.GrassShortMeshes);
		Meshes.Append(Source.GrassDryMeshes);
		Meshes.Append(Source.GrassRankMeshes);
		FirstAccent = Meshes.Num();
		Meshes.Append(Source.AccentMeshes);
		Instances.SetNum(Meshes.Num());
		for (int32 N = 0; N < (Source.bSceneryPreloaded ? 4 : 1); ++N)
		{
			const FIntPoint Cell = FDinkGrassBatch::Child(Origin, N);
			if (Cancelled.Load()) return;
			if (Source.HasSource(Cell))
				Source.GatherGrassCell(Cell, Density, Meshes, Instances, Clears[N], TraceOwner);
			for (const auto& Group : Instances) Ends[N].Add(Group.Num());
		}
	}
};

// Jobs own their inputs and output. Neither a warp nor a clearing waits for a
// worker. A removed job has no route back to registration, even at the same key.
struct FDinkGrassStream
{
	struct FJob
	{
		TSharedPtr<FDinkGrassWork> Output;
		UE::Tasks::FTask Task;
	};
	UE::Tasks::FPipe Lanes[3]{
		UE::Tasks::FPipe(TEXT("Grass 1")), UE::Tasks::FPipe(TEXT("Grass 2")), UE::Tasks::FPipe(TEXT("Grass 3"))};
	uint32 NextLane = 0;
	static constexpr int32 Capacity = 24;
	TMap<FIntPoint, FJob> Jobs;
	TSet<FIntPoint> Pinned;
	TArray<UStaticMesh*> Palette;
	TSharedPtr<const FDinkGrassSampler> Source;

	~FDinkGrassStream()
	{
		// Only world teardown drains the pipes before module unload.
		Reset();
		for (auto& Lane : Lanes) Lane.WaitUntilEmpty();
	}

	void Reset()
	{
		for (auto& Pair : Jobs) Pair.Value.Output->Cancelled.Store(true);
		Jobs.Reset();
		Pinned.Reset();
		Source.Reset();
	}

	void Invalidate(const TArray<FBox2D>& Changed, double Size)
	{
		auto Dirty = [&](FIntPoint Origin)
		{
			const auto Area = FDinkGrassBatch::Bounds(Origin, Size, true);
			return Changed.ContainsByPredicate([&](const FBox2D& Box) { return Box.Intersect(Area); });
		};
		for (auto It = Jobs.CreateIterator(); It; ++It)
			if (Dirty(It.Key()))
			{
				It.Value().Output->Cancelled.Store(true);
				It.RemoveCurrent();
			}
	}

	TSharedRef<FDinkGrassWork> Capture(const UDinkEnvironmentSubsystem& Env, FIntPoint Origin) const
	{
		auto Work = MakeShared<FDinkGrassWork>();
		for (int32 N = 0; N < (Source->bSceneryPreloaded ? 4 : 1); ++N)
			if (const auto* Clears = Env.ClearsByCell.Find(FDinkGrassBatch::Child(Origin, N)))
				for (int32 I : *Clears) Work->Clears[N].Add(Env.GrassClears[I]);
		return Work;
	}

	FJob Launch(const UDinkEnvironmentSubsystem& Env, FIntPoint Origin, float Density, bool bVisible)
	{
		const auto Work = Capture(Env, Origin);
		FJob Job;
		Job.Output = Work;
		Job.Task = Lanes[NextLane++ % UE_ARRAY_COUNT(Lanes)].Launch(TEXT("DinkGrassPlacement"),
			[Input = Source, Work, Origin, Density]()
			{
				Work->Sample(*Input, Origin, Density, nullptr);
			}, bVisible ? UE::Tasks::ETaskPriority::Normal : UE::Tasks::ETaskPriority::BackgroundNormal);
		return Job;
	}

	void Initialize(UDinkEnvironmentSubsystem& Env, float Density, bool bStartup, const FVector2D& Eye)
	{
		Env.ScreensNear(FVector2D::ZeroVector); // finish the lazy screen index before copying
		Source = MakeShared<FDinkGrassSampler>(Env, Palette);
		if (!bStartup || Density > Env.GrassDensityPerM2 * 1.5f) return;
		const double Start = FPlatformTime::Seconds();
		// Overlap worker sampling with the unavoidable traces. Rank only
		// this map's outdoor planting groups, independent of the route.
		FDinkGrassWarmup Warmup;
		if (const auto* Art = Env.GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>())
		{
			TMap<int32, int32> Counts;
			for (const auto& Rule : Art->GetCollisionFitRules()) ++Counts.FindOrAdd(Rule.Origin.Screen);
			for (const auto& Screen : Env.Screens)
				if (!Screen.bIndoor)
					Warmup.AddScreen(FVector2D(Screen.Centre), Counts.FindRef(Screen.Number), Env.GrassCellCm, Env.DetailRangeCm());
		}
		const auto Busy = Warmup.Select(40, [&](FIntPoint Key)
		{
			if (Source->TraceBatches.Contains(Key)) return false;
			for (int32 N = 0; N < 4; ++N)
				if (Source->HasSource(FDinkGrassBatch::Child(Key, N))) return true;
			return false;
		});
		TArray<FJob> StartupJobs;
		for (FIntPoint Key : Busy) StartupJobs.Add(Launch(Env, Key, Density, false));

		// Hand-built ground needs live traces. Register this small subset
		// once, under normal distance culling, before the first outdoor cut.
		for (FIntPoint Origin : Source->TraceBatches)
		{
			if (Pinned.Num() >= 48) break;
			auto Work = Capture(Env, Origin);
			Work->Sample(*Source, Origin, Density, &Env);
			Env.RegisterGrass(Origin, *Work, Eye);
			Pinned.Add(Origin);
		}
		const int32 Authored = Pinned.Num();
		for (int32 I = 0; I < Busy.Num(); ++I)
		{
			auto& Job = StartupJobs[I];
			if (!Job.Task.IsCompleted())
			{
				// Never wait for speculative work, even on the first frame.
				Job.Output->Cancelled.Store(true);
				continue;
			}
			Env.RegisterGrass(Busy[I], *Job.Output, Eye);
			Pinned.Add(Busy[I]);
		}
		UE_LOG(LogDink, Display, TEXT("DINK ENV: registered %d authored and %d dense grass batches in %.1f ms"),
			Authored, Pinned.Num() - Authored, (FPlatformTime::Seconds() - Start) * 1000.);
	}

	void Prepare(const UDinkEnvironmentSubsystem& Env, TConstArrayView<FIntPoint> Ordered, float Density, const FDinkGrassWindow& Window)
	{
		if (!Source->bSceneryPreloaded) return;
		// The retention margin is for registered components only. An old
		// heading must never occupy the last slot needed for a new request.
		TArray<FIntPoint, TInlineAllocator<Capacity>> Wanted;
		for (FIntPoint Origin : Ordered)
		{
			if (Source->TraceBatches.Contains(Origin)) continue;
			Wanted.Add(Origin);
			if (Wanted.Num() == Capacity) break;
		}
		for (auto It = Jobs.CreateIterator(); It; ++It)
			if (!Wanted.Contains(It.Key()))
			{
				It.Value().Output->Cancelled.Store(true);
				It.RemoveCurrent();
			}
		for (FIntPoint Origin : Wanted)
		{
			if (Jobs.Contains(Origin)) continue;
			const bool bVisible = Window.InDrawRange(Origin) || Window.InDrawRange(FDinkGrassBatch::Child(Origin, 1))
				|| Window.InDrawRange(FDinkGrassBatch::Child(Origin, 2)) || Window.InDrawRange(FDinkGrassBatch::Child(Origin, 3));
			Jobs.Add(Origin, Launch(Env, Origin, Density, bVisible));
		}
	}

	// On a long renderer-bound frame the normal 16 ms limit can strand
	// completed groups for the entire arrival. Use measured spare time,
	// leaving 4 ms before the renderer and never planning past 22 ms.
	float ReadyAllowance(float Base, float Boost, float GameMs, float RenderMs) const
	{
		if (GameMs <= 0.f || RenderMs < 25.f || GameMs >= 22.f) return 0.f;
		for (const auto& Pair : Jobs)
			if (Pair.Value.Task.IsCompleted())
			{
				const float Cap = FMath::Min3(6.f, Base * 2.f, 6.f * FMath::Max(0.f, Boost));
				return FMath::Clamp(FMath::Min(22.f, RenderMs - 4.f) - GameMs, 0.f, Cap);
			}
		return 0.f;
	}

	bool Available(FIntPoint Origin) const
	{
		if (!Source->bSceneryPreloaded || Source->TraceBatches.Contains(Origin)) return true;
		const FJob* Job = Jobs.Find(Origin);
		return Job && Job->Task.IsCompleted();
	}

	void Publish(UDinkEnvironmentSubsystem& Env, FIntPoint Origin, float Density, const FVector2D& Eye)
	{
		FJob Job;
		if (Jobs.RemoveAndCopyValue(Origin, Job))
		{
			if (Job.Task.IsCompleted())
			{
				DINK_PERF_SCOPE(Dink_Env_PublishWorkerGrass);
				Env.RegisterGrass(Origin, *Job.Output, Eye);
				return;
			}
			Job.Output->Cancelled.Store(true);
		}
		// The foreground is mandatory on the first frame. If still busy,
		// compute a private copy. Never block on a queued task.
		DINK_PERF_SCOPE(Dink_Env_InlineGrass);
		auto Work = Capture(Env, Origin);
		Work->Sample(*Source, Origin, Density, &Env);
		Env.RegisterGrass(Origin, *Work, Eye);
	}
};

void UDinkEnvironmentSubsystem::Deinitialize()
{
	if (!TravelGpuTag.IsNone())
		IConsoleManager::Get().UnsetAllConsoleVariablesWithTag(TravelGpuTag, ECVF_SetByScalability);
	GrassStream.Reset();
	Super::Deinitialize();
}

void UDinkEnvironmentSubsystem::ClearGrass()
{
	for (auto& Pair : GrassCells) for (UInstancedStaticMeshComponent* C : Pair.Value.Components) if (C) C->DestroyComponent();
	GrassCells.Reset();
	GrassReturn = {};
	if (GrassStream) GrassStream->Reset();
}

bool UDinkEnvironmentSubsystem::TraceAuthoredGrass(const FVector2D& WorldXY, float& OutZ) const
{
	check(IsInGameThread());
	// Authored screen: the tile mask knows nothing of its paths, ponds and buildings. Grass grows only
	// where a downward trace lands on a mesh that carries the meadow terrain material.
	// authored paths, pens and pond rims lie on top of the meadow, often without collision: stay off their footprints
	for (const TWeakObjectPtr<UStaticMeshComponent>& Bare : BareGround)
	{
		const UStaticMeshComponent* Component = Bare.Get();
		if (!Component || !Component->GetStaticMesh()) continue;
		const FVector Local = Component->GetComponentTransform().InverseTransformPosition(FVector(WorldXY, Component->GetComponentLocation().Z));
		const FBox Box = Component->GetStaticMesh()->GetBoundingBox();
		if (Local.X >= Box.Min.X && Local.X <= Box.Max.X && Local.Y >= Box.Min.Y && Local.Y <= Box.Max.Y) return false;
	}
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(DinkGrass), /*bTraceComplex*/ true);
	if (!GetWorld()->LineTraceSingleByChannel(Hit, FVector(WorldXY, 400.0), FVector(WorldXY, -200.0), ECC_Visibility, Params)) return false;
	const UPrimitiveComponent* Component = Hit.GetComponent();
	const UMaterialInterface* Material = Component ? Component->GetMaterial(0) : nullptr;
	if (!Material || !Material->GetName().Contains(TEXT("MeadowTurf"))) return false;
	OutZ = Hit.ImpactPoint.Z;
	return true;
}

bool FDinkGrassSampler::GroundAt(const FVector2D& WorldXY, uint32 Hash, float& OutZ, float& LastCover, bool bWoodland,
	TConstArrayView<int32> Blocks, const UDinkEnvironmentSubsystem* TraceOwner) const
{
	for (int32 Index : ScreensNear(WorldXY))
	{
		if (!ScreenBounds[Index].IsInside(WorldXY)) continue;
		const FScreenInfo& Screen = Screens[Index];
		double MapX = 0.0, MapY = 0.0;
		if (!(bSceneryPreloaded && Screen.GrassProjection.Sample(WorldXY, MapX, MapY)) &&
			!DinkLayout::MetresToMapPixel(Screen.Corners, DinkLayout::UnrealToMetres(FVector(WorldXY, 0.0)), MapX, MapY)) continue;
		if (MapX < 0.0 || MapX >= 600.0 || MapY < 0.0 || MapY >= 400.0) continue;
		if (Screen.bIndoor) return false;
		for (int32 BlockIndex : Blocks)
		{
			const FGrassBlock& Block = GrassBlocks[BlockIndex];
			if (!Block.WorldBounds.IsInside(WorldXY)) continue;
			const FVector L = Block.WorldToLocal.TransformPosition(FVector(WorldXY, 0.0));
			if (Block.LocalRect.IsInside(FVector2D(L))) return false;
		}
		if (Authored.Contains(Screen.Number))
		{
			LastCover = 1.f;
			return !bWoodland && TraceOwner && TraceOwner->TraceAuthoredGrass(WorldXY, OutZ);
		}
		const TArray<uint8>* Mask = (bWoodland ? WoodlandCover : Cover).Find(Screen.Number);
		if (!Mask) return false;
		// noisy edge: the threshold wanders per point, so the carpet ends in a ragged line, not on the mask grid
		LastCover = SampleDinkCover(*Mask, MapX, MapY, CoverW, CoverH);
		const float Jitter = Unit(Hash3(Hash, 77u, 5u)) - .5f;
		if (LastCover <= (bWoodland ? .6f + Jitter * .4f : GrassMinCover + Jitter * .5f)) return false;
		// The landform uses the same map. Reuse the pixel instead of doing
		// another world lookup and inverse projection for each tuft. Leave
		// screen boundaries and mismatched imports to the terrain resolver.
		const auto* Surface = bSceneryPreloaded ? Terrain.Screens.Find(Screen.Number) : nullptr;
		if (Surface && Surface->Corners == Screen.Corners && MapX > .01 && MapX < 599.99 && MapY > .01 && MapY < 399.99)
			OutZ = Terrain.HeightMAtPixel(Screen.Number, MapX, MapY) * 100.f;
		else OutZ = Height(WorldXY);
		return true;
	}
	return false;
}

float FDinkGrassSampler::MaskCoverAt(const FVector2D& WorldXY) const
{
	for (int32 Index : ScreensNear(WorldXY))
	{
		if (!ScreenBounds[Index].IsInside(WorldXY)) continue;
		const FScreenInfo& Screen = Screens[Index];
		double MapX = 0.0, MapY = 0.0;
		if (!(bSceneryPreloaded && Screen.GrassProjection.Sample(WorldXY, MapX, MapY)) &&
			!DinkLayout::MetresToMapPixel(Screen.Corners, DinkLayout::UnrealToMetres(FVector(WorldXY, 0.0)), MapX, MapY)) continue;
		if (MapX < 0.0 || MapX >= 600.0 || MapY < 0.0 || MapY >= 400.0) continue;
		if (Screen.bIndoor || Authored.Contains(Screen.Number)) return -1.f;
		const auto* Mask = Cover.Find(Screen.Number);
		return Mask ? SampleDinkCover(*Mask, MapX, MapY, CoverW, CoverH) : -1.f;
	}
	return -1.f;
}

float UDinkEnvironmentSubsystem::MaskCoverAt(const FVector2D& WorldXY, bool bWoodland) const
{
	// meadow or forest cover of the tile mask under a point, 0..1; -1 where there is no mask (authored or indoor screens, off the grid)
	const TArray<int32>* NearScreens = DinkPerf::FixesEnabled() ? &ScreensNear(WorldXY) : nullptr;
	for (int32 K = 0, N = NearScreens ? NearScreens->Num() : Screens.Num(); K < N; ++K)
	{
		const int32 Index = NearScreens ? (*NearScreens)[K] : K;
		if (!ScreenBounds[Index].IsInside(WorldXY)) continue;
		const FScreenInfo& Screen = Screens[Index];
		double MapX = 0.0, MapY = 0.0;
		if (!(bSceneryPreloaded && Screen.GrassProjection.Sample(WorldXY, MapX, MapY)) &&
			!DinkLayout::MetresToMapPixel(Screen.Corners, DinkLayout::UnrealToMetres(FVector(WorldXY, 0.0)), MapX, MapY)) continue;
		if (MapX < 0.0 || MapX >= 600.0 || MapY < 0.0 || MapY >= 400.0) continue;
		if (Screen.bIndoor || UsesAuthoredGrass(Screen.Number)) return -1.f;
		const TArray<uint8>* Mask = (bWoodland ? WoodlandCover : Cover).Find(Screen.Number);
		if (!Mask) return -1.f;
		return SampleDinkCover(*Mask, MapX, MapY, CoverW, CoverH);
	}
	return -1.f;
}

void UDinkEnvironmentSubsystem::TintMeadowGround()
{
	// The meadow scan is paler and yellower than the grass that stands on it; seen from above, the ground between the
	// patches and in the clearings round props read as pale flagstones. Every slot of a terrain instance that carries the
	// grass layer is multiplied by grass.ground_tint. Indoor screens are left alone. Visual only, once per world.
	if (bGroundTinted || !bGroundTint || !Holder || CVarDinkGroundTint.GetValueOnGameThread() == 0) return;
	bGroundTinted = true;
	TSet<int32> IndoorNumbers;
	for (const FScreenInfo& S : Screens) if (S.bIndoor) IndoorNumbers.Add(S.Number);
	int32 Count = 0;
	auto Tint = [&](UStaticMeshComponent* Component)
	{
		for (int32 Slot = 0; Component && Slot < Component->GetNumMaterials(); ++Slot)
		{
			UMaterialInterface* Source = Component->GetMaterial(Slot);
			const UMaterial* Base = Source ? Source->GetMaterial() : nullptr;
			if (!Base || Base->GetName() != TEXT("M_Env_Terrain") || Cast<UMaterialInstanceDynamic>(Source)) continue;
			UMaterialInstanceDynamic* Tinted = nullptr;
			for (const TCHAR* Layer : {TEXT("A"), TEXT("B"), TEXT("C"), TEXT("D")})
			{
				UTexture* Texture = nullptr;
				if (!Source->GetTextureParameterValue(FHashedMaterialParameterInfo(FName(*(FString(TEXT("BC")) + Layer))), Texture) || !Texture || !Texture->GetName().Contains(GrassLayer)) continue;
				if (!Tinted) Tinted = UMaterialInstanceDynamic::Create(Source, Holder);
				if (Tinted) Tinted->SetVectorParameterValue(FName(*(FString(TEXT("Tint")) + Layer)), GroundTint);
			}
			if (Tinted) { Component->SetMaterial(Slot, Tinted); ++Count; }
		}
	};
	for (TActorIterator<ADinkGreyboxScreen> It(GetWorld()); It; ++It)
	{
		if (!IndoorNumbers.Contains(It->ScreenNumber)) Tint(It->Visual);
	}
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (!It->ActorHasTag(TEXT("DinkAuthoredArt")) && !It->ActorHasTag(TEXT("DinkKey=Env:Backdrop")) && !It->ActorHasTag(TEXT("DinkEnvBackdrop"))) continue;
		TInlineComponentArray<UStaticMeshComponent*> Meshes(*It);
		for (UStaticMeshComponent* M : Meshes) Tint(M);
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: meadow ground tinted on %d terrain instances"), Count);
}

const FName UDinkEnvironmentSubsystem::GrassClearTag(TEXT("DinkGrassClear"));

void UDinkEnvironmentSubsystem::OpenGrassUnder(UDecalComponent* Decal)
{
	if (!Decal) return;
	Decal->ComponentTags.AddUnique(GrassClearTag);
	if (UWorld* World = Decal->GetWorld())
	{
		if (UDinkEnvironmentSubsystem* Env = World->GetSubsystem<UDinkEnvironmentSubsystem>()) Env->NoteGroundDecalsChanged();
	}
}

void UDinkEnvironmentSubsystem::GatherGrassClears()
{
	DINK_PERF_SCOPE(Dink_Env_GatherGrassClears);
	// Low things the carpet would bury: family props (tools, pebbles, mushrooms, bones, corpses), small authored props and
	// ground decals. Each gets a clearing over its footprint with a soft rim; the lower the thing, the wider the rim.
	// Tall or long things (trees, barrels above the grass, fence runs, walls) stand in the grass as before.
	UWorld* World = GetWorld();
	if (!World) return;
	TArray<FGrassClear> Found;
	TMap<uint64, FBox2D> Bounds;
	TArray<FBox2D> Changed;
	auto Add = [&](const FTransform& LocalToWorld, const FBox& LocalBox, float ReachCm)
	{
		FGrassClear C;
		C.WorldToLocal = LocalToWorld.Inverse();
		C.LocalBox = LocalBox;
		C.ReachCm = ReachCm;
		for (const double X : {LocalBox.Min.X, LocalBox.Max.X}) for (const double Y : {LocalBox.Min.Y, LocalBox.Max.Y})
			C.WorldBounds += FVector2D(LocalToWorld.TransformPosition(FVector(X, Y, 0.0)));
		C.WorldBounds = C.WorldBounds.ExpandBy(ReachCm);
		const FVector2D Mid = C.WorldBounds.GetCenter(), Size = C.WorldBounds.GetSize();
		const uint64 Key = (uint64(Hash3(uint32(FMath::RoundToInt32(Mid.X)), uint32(FMath::RoundToInt32(Mid.Y)), 11u)) << 32)
			| uint64(Hash3(uint32(FMath::RoundToInt32(Size.X)), uint32(FMath::RoundToInt32(Size.Y)), 13u));
		Bounds.Add(Key, C.WorldBounds);
		if (!GrassClearBounds.Contains(Key)) Changed.Add(C.WorldBounds);
		Found.Add(MoveTemp(C));
	};
	auto FromMesh = [&](const FTransform& LocalToWorld, const FBox& LocalBox)
	{
		const FVector Scale = LocalToWorld.GetScale3D().GetAbs();
		const FVector Size = LocalBox.GetSize() * Scale;
		if (Size.Z > ClearMaxHeightCm || FMath::Max(Size.X, Size.Y) > ClearMaxSpanCm || FMath::Max(Size.X, Size.Y) < 1.0) return;
		// 25 cm and lower: the full rim; toward the height limit the rim closes to a third (grass stands against a crate)
		const float Low = 1.f - FMath::Clamp((float(Size.Z) - 25.f) / FMath::Max(ClearMaxHeightCm - 25.f, 1.f), 0.f, 1.f);
		Add(LocalToWorld, LocalBox, ClearReachCm * FMath::Lerp(0.35f, 1.f, Low));
	};
	if (ClearMaxHeightCm > 0.f)
	{
		for (const auto& Prop : TownGrassProps) FromMesh(Prop.Key, Prop.Value);
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			const bool bFamily = It->ActorHasTag(UDinkArtFamilySubsystem::FamilyTag);
			const bool bAuthored = !bFamily && It->ActorHasTag(TEXT("DinkAuthoredArt"));
			if ((!bFamily && !bAuthored) || It->IsHidden()) continue;
			TInlineComponentArray<UStaticMeshComponent*> Meshes(*It);
			for (UStaticMeshComponent* M : Meshes)
			{
				if (!M->GetStaticMesh() || !M->IsVisible()) continue;
				if (bFamily && !M->ComponentHasTag(UDinkArtFamilySubsystem::FamilyTag)) continue;
				const FBox Box = M->GetStaticMesh()->GetBoundingBox();
				{
					// props only: never the ground, the water or vegetation (weeds, ferns, flowers and bushes are family meshes too
					// and grow in the grass)
					const UMaterialInterface* Material = M->GetNumMaterials() > 0 ? M->GetMaterial(0) : nullptr;
					// the same name tests, decided once per material and mesh asset (a gather sees thousands of components)
					auto MaterialExcluded = [](const UMaterialInterface* Mat)
					{
						const FString MaterialName = Mat ? Mat->GetName() : FString();
						return MaterialName.Contains(TEXT("Terrain")) || MaterialName.Contains(TEXT("Meadow")) || MaterialName.Contains(TEXT("Earth"))
							|| MaterialName.Contains(TEXT("Water")) || MaterialName.Contains(TEXT("Veg"));
					};
					auto MeshExcluded = [](const UStaticMesh* Mesh)
					{
						const FString Name = Mesh->GetName();
						return Name.Contains(TEXT("Grass")) || Name.Contains(TEXT("Veg_"))
							|| Name.Contains(TEXT("Weed")) || Name.Contains(TEXT("Fern")) || Name.Contains(TEXT("Flower")) || Name.Contains(TEXT("Reed")) || Name.Contains(TEXT("Bush"))
							|| Name.Contains(TEXT("Thorn")) || Name.Contains(TEXT("Vine")) || Name.Contains(TEXT("Stump")) || Name.Contains(TEXT("Tree"));
					};
					bool bExcluded = DinkEnvMeshSwap::IsSwapVisual(M);
					if (!bExcluded && DinkPerf::FixesEnabled())
					{
						static TMap<TWeakObjectPtr<const UObject>, bool> Decided;   // names never change; weak keys survive GC
						const bool* MatDecision = Decided.Find(Material);
						const bool bMat = MatDecision ? *MatDecision : Decided.Add(Material, MaterialExcluded(Material));
						const bool* MeshDecision = bMat ? nullptr : Decided.Find(M->GetStaticMesh());
						bExcluded = bMat || (MeshDecision ? *MeshDecision : Decided.Add(M->GetStaticMesh(), MeshExcluded(M->GetStaticMesh())));
					}
					else if (!bExcluded) bExcluded = MaterialExcluded(Material) || MeshExcluded(M->GetStaticMesh());
					if (bExcluded) continue;
				}
				if (const UInstancedStaticMeshComponent* Instanced = Cast<UInstancedStaticMeshComponent>(M))
				{
					for (int32 Index = 0; Index < Instanced->GetInstanceCount(); ++Index)
					{
						FTransform T;
						if (Instanced->GetInstanceTransform(Index, T, /*bWorldSpace*/ true)) FromMesh(T, Box);
					}
				}
				else FromMesh(M->GetComponentTransform(), Box);
			}
			// a ground decal (blood splat, burn hole) lies flat: the carpet opens over the middle of its sheet
			TInlineComponentArray<UDecalComponent*> Decals(*It);
			for (const UDecalComponent* D : Decals)
			{
				if (D->GetFName() != TEXT("EnvDecal")) continue;
				const double Half = FMath::Max(D->DecalSize.Y, D->DecalSize.Z) * 0.7;
				Add(FTransform(D->GetComponentLocation()), FBox(FVector(-Half, -Half, -1.0), FVector(Half, Half, 1.0)), ClearReachCm);
			}
		}
		// gore decals (a killed creature's pool, hit blood, Dink's death pool) on whatever actor holds them: the blood shows on the bare
		// ground as the 1997 death and spurt pictures draw it, instead of only tinting the grass tips
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			TInlineComponentArray<UDecalComponent*> Decals(*It);
			for (const UDecalComponent* D : Decals)
			{
				if (!D->ComponentHasTag(GrassClearTag) || !D->IsRegistered()) continue;
				// the blood runs out before the sheet's edge, so the grass opens over a ragged pool, turned with it: a square of bare
				// turf round a corpse reads as a mat laid in the meadow
				const FVector2D Semi(D->DecalSize.Z * 0.8, D->DecalSize.Y * 0.8);
				const FVector Grown(Semi.X * (1.0 + PoolRag), Semi.Y * (1.0 + PoolRag), 1.0);
				const FVector Up = D->GetUpVector();                                  // laid flat, the sheet's Z runs along the ground
				const double Yaw = FMath::RadiansToDegrees(FMath::Atan2(Up.Y, Up.X));
				Add(FTransform(FRotator(0.0, Yaw, 0.0), D->GetComponentLocation()), FBox(-Grown, Grown), ClearReachCm * 0.75f);
				Found.Last().bPool = true;
				Found.Last().PoolPhase = float(FMath::Fmod(FMath::Abs(D->GetComponentLocation().X * 0.37 + D->GetComponentLocation().Y * 0.61), 2.0 * UE_DOUBLE_PI));
			}
		}
		for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
		{
			if (It->ActorHasTag(UDinkArtFamilySubsystem::FamilyTag) || It->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;   // seen above
			TInlineComponentArray<UDecalComponent*> Decals(*It);
			for (const UDecalComponent* D : Decals)
			{
				if (D->GetFName() != TEXT("EnvDecal")) continue;
				const double Half = FMath::Max(D->DecalSize.Y, D->DecalSize.Z) * 0.7;
				Add(FTransform(D->GetComponentLocation()), FBox(FVector(-Half, -Half, -1.0), FVector(Half, Half, 1.0)), ClearReachCm);
			}
		}
	}
	// The passage replaces a tree, outside both the family and decal loops above.
	for (const FDinkBurnable& B : Burnables)
	{
		if (B.Actor.IsValid() && B.Entrance && !B.Entrance->bHiddenInGame)
			Add(B.Entrance->GetComponentTransform(), FBox(FVector(-225, -130, 0), FVector(225, 130, 1)), ClearReachCm);
	}
	// Both new and removed footprints matter when a player doubles back into a retained cell.
	for (const auto& Old : GrassClearBounds)
		if (!Bounds.Contains(Old.Key)) Changed.Add(Old.Value);
	if (!Changed.IsEmpty())
	{
		if (GrassStream) GrassStream->Invalidate(Changed, GrassCellCm);
		for (auto It = GrassCells.CreateIterator(); It; ++It)
		{
			const FBox2D CellBox = FDinkGrassBatch::Bounds(It.Key(), GrassCellCm, bSceneryPreloaded);
			if (!Changed.ContainsByPredicate([&](const FBox2D& B) { return B.Intersect(CellBox); })) continue;
			for (UInstancedStaticMeshComponent* C : It.Value().Components) if (C) C->DestroyComponent();
			It.RemoveCurrent();
		}
	}
	const int32 Before = GrassClears.Num();
	GrassClears = MoveTemp(Found);
	GrassClearBounds = MoveTemp(Bounds);
	ClearsByCell.Reset();
	for (int32 I = 0; I < GrassClears.Num(); ++I)
		FDinkGrassWindow::IndexBounds(ClearsByCell, GrassCellCm, GrassClears[I].WorldBounds, I);
	if (GrassClears.Num() != Before) UE_LOG(LogDink, Display, TEXT("DINK ENV: %d grass clearings (low props and decals), %d changed"), GrassClears.Num(), Changed.Num());
}

float UDinkEnvironmentSubsystem::PoolOutline(float Angle, float Phase)
{
	return 1.f + PoolRag * (0.45f * FMath::Sin(2.f * Angle + Phase) + 0.3f * FMath::Sin(5.f * Angle + 2.3f * Phase) + 0.25f * FMath::Sin(9.f * Angle + 4.1f * Phase));
}

float FDinkGrassSampler::GrassClearAt(const FVector2D& At, const TArray<FGrassClear>& Candidates) const
{
	// 1 over the footprint, falling to 0 across the rim
	float Clear = 0.f;
	for (const FGrassClear& C : Candidates)
	{
		if (!C.WorldBounds.IsInside(At)) continue;
		const FVector L = C.WorldToLocal.TransformPosition(FVector(At, 0.0));
		if (C.bPool)
		{
			const FVector2D Semi = FVector2D(C.LocalBox.Max) / (1.0 + UDinkEnvironmentSubsystem::PoolRag);
			const FVector2D N(L.X / FMath::Max(Semi.X, 1.0), L.Y / FMath::Max(Semi.Y, 1.0));
			const double Past = (N.Size() - UDinkEnvironmentSubsystem::PoolOutline(float(FMath::Atan2(N.Y, N.X)), C.PoolPhase)) * FMath::Min(Semi.X, Semi.Y);
			Clear = FMath::Max(Clear, FMath::Clamp(1.f - float(Past) / FMath::Max(C.ReachCm, 1.f), 0.f, 1.f));
			continue;
		}
		const FVector Scale = C.WorldToLocal.GetScale3D().GetAbs();
		const double DX = FMath::Max3(C.LocalBox.Min.X - L.X, 0.0, L.X - C.LocalBox.Max.X) / FMath::Max(Scale.X, 1e-4);
		const double DY = FMath::Max3(C.LocalBox.Min.Y - L.Y, 0.0, L.Y - C.LocalBox.Max.Y) / FMath::Max(Scale.Y, 1e-4);
		Clear = FMath::Max(Clear, FMath::Clamp(1.f - float(FMath::Sqrt(DX * DX + DY * DY)) / FMath::Max(C.ReachCm, 1.f), 0.f, 1.f));
	}
	return Clear;
}

void UDinkEnvironmentSubsystem::GatherGrassSources()
{
	DINK_PERF_SCOPE(Dink_Env_GatherGrassSources);
	GrassSources.Reset();
	SourcesByCell.Reset();
	UWorld* World = GetWorld();
	if (!World) return;
	auto Add = [&](const FTransform& LocalToWorld, const FBox& LocalBox, bool bWear, float Reach, bool bShort = false)
	{
		FGrassSource S;
		S.WorldToLocal = LocalToWorld.Inverse();
		S.LocalBox = LocalBox;
		S.bWear = bWear;
		S.bShort = bShort;
		S.ReachCm = Reach;
		for (const double X : {LocalBox.Min.X, LocalBox.Max.X}) for (const double Y : {LocalBox.Min.Y, LocalBox.Max.Y})
			S.WorldBounds += FVector2D(LocalToWorld.TransformPosition(FVector(X, Y, 0.0)));
		S.WorldBounds = S.WorldBounds.ExpandBy(Reach);
		FDinkGrassWindow::IndexBounds(SourcesByCell, GrassCellCm, S.WorldBounds, GrassSources.Add(S));
	};
	auto AroundPoint = [&](const FVector& At, double HalfX, double HalfY, bool bWear, float Reach, bool bShort = false)
	{
		Add(FTransform(FVector(At.X, At.Y, 0.0)), FBox(FVector(-HalfX, -HalfY, -1.0), FVector(HalfX, HalfY, 1.0)), bWear, Reach, bShort);
	};
	// town house fronts: short turf along the wall (the footprint itself carries no grass)
	for (const FGrassBlock& Block : GrassBlocks)
	{
		Add(Block.WorldToLocal.Inverse(), FBox(FVector(Block.LocalRect.Min, -1.0), FVector(Block.LocalRect.Max, 1.0)), false, ShortReachCm, true);
	}
	// what a placement's class says about the ground around it (greybox screens; authored screens speak through their meshes)
	auto FromClass = [&](const FString& Class, const FVector& At, double WidthCm, double HeightCm)
	{
		if (Class.StartsWith(TEXT("door_")) || Class.EndsWith(TEXT("_door"))) { AroundPoint(At, FMath::Max(60.0, WidthCm * 0.3), 60.0, true, WearReachCm); return; }
		if (Class.StartsWith(TEXT("fence_")))
		{
			// a rail drawn north-south runs up the picture; east-west along it
			if (Class.Contains(TEXT("_ns"))) AroundPoint(At - FVector(0.0, HeightCm * 0.25, 0.0), 25.0, HeightCm * 0.3, false, ShortReachCm, true);
			else if (Class.Contains(TEXT("_ew"))) AroundPoint(At, WidthCm * 0.5, 25.0, false, ShortReachCm, true);
			else AroundPoint(At, WidthCm * 0.35, WidthCm * 0.35, false, ShortReachCm * 0.7f, true);
			return;
		}
		if (Class.StartsWith(TEXT("tree_")) || Class.StartsWith(TEXT("stump")) || Class.StartsWith(TEXT("sign")) || Class.StartsWith(TEXT("well"))) { AroundPoint(At, 45.0, 45.0, false, RankReachCm * 1.3f); return; }
		if (Class.StartsWith(TEXT("rock")) || Class.StartsWith(TEXT("boulder")) || Class.Contains(TEXT("gravestone"))) { AroundPoint(At, WidthCm * 0.4, 40.0, false, RankReachCm); return; }
		if (Class.StartsWith(TEXT("town_wall")) || Class.StartsWith(TEXT("cottage")) || Class.StartsWith(TEXT("wall_"))) { AroundPoint(At, WidthCm * 0.5, 40.0, false, ShortReachCm, true); return; }
	};
	for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
	{
		if (!It->Origin || !It->Card || It->IsHidden() || IsScreenDressed(It->ScreenNumber)) continue;
		const FVector Scale = It->Card->GetComponentScale();
		FromClass(It->Origin->ClassId.ToString(), It->Card->GetComponentLocation(), Scale.X * 100.0, Scale.Z * 100.0);
	}
	for (TActorIterator<ADinkGreyboxScreen> It(World); It; ++It)
	{
		if (!It->InstanceOrigins || IsScreenDressed(It->ScreenNumber)) continue;
		TInlineComponentArray<UInstancedStaticMeshComponent*> Components(*It);
		for (const FDinkInstanceOrigin& O : It->InstanceOrigins->Origins)
		{
			for (UInstancedStaticMeshComponent* C : Components)
			{
				FTransform T;
				if (C->GetFName() == O.ComponentName && C->GetInstanceTransform(O.InstanceIndex, T, /*bWorldSpace*/ true))
					FromClass(O.ClassId.ToString(), T.GetLocation(), T.GetScale3D().X * 100.0, T.GetScale3D().Z * 100.0);
			}
		}
	}
	// While indoors the same cache can prepare the meadow outside the door. Look up the
	// destination in this map so a partial import never prepares an absent screen.
	OutdoorExits.Reset();
	const auto* Grey = World->GetSubsystem<UDinkGreyboxSubsystem>();
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (UDinkWarpComponent* Warp = It->FindComponentByClass<UDinkWarpComponent>())
		{
			if (bSceneryPreloaded && Grey && Warp->bTriggerEnabled)
			{
				const auto* From = Grey->FindScreen(Warp->SourceScreen);
				const auto* To = Grey->FindScreen(Warp->DestScreen);
				if (From && From->bIndoor && To && !To->bIndoor)
					OutdoorExits.FindOrAdd(Warp->SourceScreen).Add(Warp);
			}
			const FVector Extent = Warp->GetScaledBoxExtent();
			AroundPoint(Warp->GetComponentLocation(), FMath::Max(Extent.X, 50.0), FMath::Max(Extent.Y, 50.0), true, WearReachCm);
			AroundPoint(Warp->GetComponentLocation(), FMath::Max(Extent.X, 50.0), FMath::Max(Extent.Y, 50.0), false, WearReachCm + ShortReachCm, true);
		}
		if (!It->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;
		TInlineComponentArray<UStaticMeshComponent*> Meshes(*It);
		for (UStaticMeshComponent* M : Meshes)
		{
			if (!M->GetStaticMesh() || DinkEnvMeshSwap::IsSwapVisual(M) || Cast<UInstancedStaticMeshComponent>(M)) continue;
			const UMaterialInterface* Material = M->GetNumMaterials() > 0 ? M->GetMaterial(0) : nullptr;
			const FString MaterialName = Material ? Material->GetName() : FString();
			const FString Name = M->GetStaticMesh()->GetName();
			if (!M->IsVisible() && Name.StartsWith(TEXT("SM_Fields_"))) continue;
			const FBox Box = M->GetStaticMesh()->GetBoundingBox();
			if (MaterialName.Contains(TEXT("Terrain_Earth")))
			{
				Add(M->GetComponentTransform(), Box, true, WearReachCm * 0.3f);              // paths and yards: thin at the very rim
				Add(M->GetComponentTransform(), Box, false, ShortReachCm, true);             // and short turf beside them
			}
			else if (MaterialName.Contains(TEXT("M_Env_Water"))) Add(M->GetComponentTransform(), Box, false, RankReachCm * 1.4f);          // pond and stream rims
			else if (Name.Contains(TEXT("Oak")) || Name.Contains(TEXT("Pine")) || Name.Contains(TEXT("Willow")) || Name.Contains(TEXT("Stump")))
				AroundPoint(M->GetComponentLocation(), 45.0, 45.0, false, RankReachCm * 1.3f);
			else if (Name.Contains(TEXT("Boulder")) || Name.Contains(TEXT("Well")) || Name.Contains(TEXT("Trough")))
				Add(M->GetComponentTransform(), Box, false, RankReachCm);
			else if (Name.Contains(TEXT("Fence")) || Name.Contains(TEXT("Wall")) || Name.Contains(TEXT("Cottage")) || Name.Contains(TEXT("Gate")) || Name.Contains(TEXT("Barn")) || Name.Contains(TEXT("Chimney")))
				Add(M->GetComponentTransform(), Box, false, ShortReachCm, true);                // walls and fence lines: short turf
		}
	}
	UE_LOG(LogDink, Display, TEXT("DINK ENV: %d grass sources (rank growth and wear)"), GrassSources.Num());
}

void FDinkGrassSampler::GrassInfluence(const FVector2D& At, const TArray<int32>& Candidates, float& OutRank, float& OutWear, float& OutShort) const
{
	OutRank = 0.f; OutWear = 0.f; OutShort = 0.f;
	for (const int32 Index : Candidates)
	{
		const FGrassSource& S = GrassSources[Index];
		if (!S.WorldBounds.IsInside(At)) continue;
		const FVector L = S.WorldToLocal.TransformPosition(FVector(At, 0.0));
		const double DX = FMath::Max3(S.LocalBox.Min.X - L.X, 0.0, L.X - S.LocalBox.Max.X);
		const double DY = FMath::Max3(S.LocalBox.Min.Y - L.Y, 0.0, L.Y - S.LocalBox.Max.Y);
		const double Distance = FMath::Sqrt(DX * DX + DY * DY) / FMath::Max(double(S.WorldToLocal.GetScale3D().X), 1e-4);
		const float F = FMath::Clamp(1.f - float(Distance) / FMath::Max(S.ReachCm, 1.f), 0.f, 1.f);
		if (S.bWear) OutWear = FMath::Max(OutWear, F); else if (S.bShort) OutShort = FMath::Max(OutShort, F); else OutRank = FMath::Max(OutRank, F);
	}
}

void UDinkEnvironmentSubsystem::LoadShoreDressing()
{
	// The exported points are in source pixels. Bin them once against this world's actual
	// corners so a cell on a border sees points from both sides without drawing them twice.
	const FString Path = FPaths::ProjectContentDir() / TEXT("Dink/Data/Environment/shore_dressing.json");
	FString Text;
	TSharedPtr<FJsonObject> Root;
	const TSharedPtr<FJsonObject>* Rows = nullptr;
	const TArray<TSharedPtr<FJsonValue>>* Meshes = nullptr;
	FString Schema;
	if (!FFileHelper::LoadFileToString(Text, *Path) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root)
		|| !Root || !Root->TryGetStringField(TEXT("schema"), Schema) || Schema != TEXT("dink-shores/1")
		|| !Root->TryGetArrayField(TEXT("meshes"), Meshes) || !Root->TryGetObjectField(TEXT("screens"), Rows)) return;
	for (const auto& Asset : *Meshes)
	{
		// A partial content build may lack one mesh. Never shift the indices of the rest.
		ShoreMeshes.Add(LoadObject<UStaticMesh>(nullptr, *Asset->AsString(), nullptr, LOAD_NoWarn | LOAD_Quiet));
	}
	for (const FScreenInfo& Screen : Screens)
	{
		const TArray<TSharedPtr<FJsonValue>>* Points = nullptr;
		if (Screen.bIndoor || !(*Rows)->TryGetArrayField(FString::FromInt(Screen.Number), Points)) continue;
		for (const auto& Value : *Points)
		{
			const TArray<TSharedPtr<FJsonValue>>* Row = nullptr;
			if (!Value->TryGetArray(Row) || Row->Num() != 3) continue;
			const int32 X = int32((*Row)[0]->AsNumber()), Y = int32((*Row)[1]->AsNumber()), Kind = int32((*Row)[2]->AsNumber());
			if (X < 0 || X >= 600 || Y < 0 || Y >= 400 || !ShoreMeshes.IsValidIndex(Kind) || !ShoreMeshes[Kind]) continue;
			const FVector2D At(DinkLayout::MapPixelToUnreal(Screen.Corners, X, Y));
			const FIntPoint Cell(FMath::FloorToInt32(At.X / GrassCellCm), FMath::FloorToInt32(At.Y / GrassCellCm));
			ShorePoints.FindOrAdd(Cell).Add(FShorePoint{At, Screen.Number, Kind, Hash3(Screen.Number, X, Y)});
		}
	}
}

void UDinkEnvironmentSubsystem::IndexGrassCover()
{
	GrassCover = {};
	for (int32 I = 0; I < Screens.Num(); ++I)
	{
		const FScreenInfo& Screen = Screens[I];
		if (Screen.bIndoor) continue;
		if (UsesAuthoredGrass(Screen.Number))
		{
			// Authored ground is trace-driven. It may have no tile mask.
			FDinkGrassCoverIndex::Include(GrassCover.Meadow, GrassCellCm, ScreenBounds[I].ExpandBy(1.));
		}
		else if (const auto* Mask = Cover.Find(Screen.Number))
		{
			GrassCover.AddMask(GrassCellCm, *Mask, CoverW, CoverH, GrassMinCover, [&](double X, double Y)
			{
				return FVector2D(DinkLayout::MapPixelToUnreal(Screen.Corners, X, Y));
			});
		}
	}
}

// Sample every habitat in the original 8 m grid. Each planting cell keeps
// its own jitter, footprint indices, clearance rules and slope samples.
void FDinkGrassSampler::GatherGrassCell(FIntPoint Cell, float Density, TArray<int32>& Table, TArray<TArray<FTransform>>& Instances,
	const TArray<FGrassClear>& NearClears, const UDinkEnvironmentSubsystem* TraceOwner) const
{
	float LastCover = 1.f;
	const FVector2D Origin(Cell.X * GrassCellCm, Cell.Y * GrassCellCm);
	const int32 FirstShort = GrassMeshes.Num();
	const int32 FirstDry = FirstShort + GrassShortMeshes.Num();
	const int32 FirstRank = FirstDry + GrassDryMeshes.Num();
	const int32 FirstAccent = FirstRank + GrassRankMeshes.Num();
	// Only consult overlapping footprints. A loaded world has thousands of these.
	static const TArray<int32> Empty;
	auto Candidates = [&](const TMap<FIntPoint, TArray<int32>>& Index) -> const TArray<int32>&
	{
		const TArray<int32>* Found = Index.Find(Cell);
		return Found ? *Found : Empty;
	};
	const TArray<int32>& NearBlocks = Candidates(BlocksByCell);
	const TArray<int32>& Near = Candidates(SourcesByCell);
	const bool bMeadow = !bSceneryPreloaded || GrassCover.Meadow.Contains(Cell);
	const uint64 ProbeBits = bSceneryPreloaded ? GrassCover.Edge.FindRef(Cell) : MAX_uint64;
	const bool bAnyRank = Near.ContainsByPredicate([this](int32 I) { return !GrassSources[I].bWear; });
	auto Value = [](const FVector2D& P, double Cm, uint32 Seed)
	{
		const double X = P.X / Cm, Y = P.Y / Cm;
		const int32 IX = FMath::FloorToInt32(X), IY = FMath::FloorToInt32(Y);
		const float FX = FMath::SmoothStep(0.f, 1.f, float(X - IX)), FY = FMath::SmoothStep(0.f, 1.f, float(Y - IY));
		auto Corner = [Seed](int32 A, int32 B) { return Unit(Hash3(uint32(A), uint32(B), Seed)); };
		return FMath::Lerp(FMath::Lerp(Corner(IX, IY), Corner(IX + 1, IY), FX), FMath::Lerp(Corner(IX, IY + 1), Corner(IX + 1, IY + 1), FX), FY);
	};
	// Cache the tilt per square metre. Rotating a broad patch by a random
	// lean alone left its uphill edge buried and the downhill roots in the air.
	constexpr int32 SlopeGrid = 8;
	FQuat Slopes[SlopeGrid * SlopeGrid];
	bool Sampled[SlopeGrid * SlopeGrid] = {};
	auto PatchSlope = [&](const FVector2D& At)
	{
		const double Step = GrassCellCm / SlopeGrid;
		const FVector2D UV = (At - Origin) / Step;
		const int32 X = FMath::Clamp(int32(UV.X), 0, SlopeGrid - 1);
		const int32 Y = FMath::Clamp(int32(UV.Y), 0, SlopeGrid - 1);
		const int32 Index = Y * SlopeGrid + X;
		if (!Sampled[Index])
		{
			float Z = 0.f;
			FVector Normal = FVector::UpVector;
			Surface(Origin + FVector2D(X + .5, Y + .5) * Step, Z, Normal);
			Slopes[Index] = Normal.Z > .84 ? FQuat::FindBetweenNormals(FVector::UpVector, Normal) : FQuat::Identity;
			Sampled[Index] = true;
		}
		return Slopes[Index];
	};
	const double Lean = GrassLeanDeg;
	auto Place = [&](int32 MeshIndex, uint32 H, const FVector2D& At, float Z, float Footprint, float Height, double LeanDeg)
	{
		const bool bCarpet = MeshIndex < FirstRank;
		if (bCarpet) LeanDeg *= .22;
		const FRotator Turn((Unit(Hash3(H, 29u, 17u)) - .5) * 2. * LeanDeg, Unit(Hash3(H, 23u, 7u)) * 360.,
			(Unit(Hash3(H, 31u, 19u)) - .5) * 2. * LeanDeg);
		Instances[MeshIndex].Emplace(bCarpet ? PatchSlope(At) * Turn.Quaternion() : Turn.Quaternion(),
			FVector(At, Z - (bCarpet ? 1.3f * Footprint : 0.f)), FVector(Footprint, Footprint, Height));
	};
	auto Grid = [&](float PerM2, uint32 Salt, TFunctionRef<void(uint32, const FVector2D&, float)> Each, bool bWoodland = false)
	{
		if (PerM2 <= 0.f || (!bWoodland && !bMeadow)) return;
		const float StepCm = 100.f / FMath::Sqrt(PerM2);
		// Bounded: a large density (environment.json or dink.GrassDensity) is N x N blades per cell and would stall the frame.
		const int32 N = FMath::Clamp(FMath::RoundToInt(GrassCellCm / StepCm), 1, 256);
		const float Step = GrassCellCm / N;
		for (int32 Y = 0; Y < N; ++Y)
			for (int32 X = 0; X < N; ++X)
			{
				const uint32 H = Hash3(uint32(Cell.X) * 73856093u ^ Salt, uint32(Cell.Y) * 19349663u, uint32(Y * N + X));
				const FVector2D At = Origin + FVector2D((X + Unit(H)) * Step, (Y + Unit(Hash3(H, 3u, 9u))) * Step);
				float Z = 0.f;
				if (GroundAt(At, H, Z, LastCover, bWoodland, NearBlocks, TraceOwner)) Each(H, At, Z);
			}
	};
	const float V = FMath::Clamp(GrassFieldVariation, 0.f, 1.f);
	const float Share = Density / FMath::Max(GrassDensityPerM2, 0.001f);
	// --- the field: tall where it is left alone, short where it is walked, grazed or thin, dry in drifts
	Grid(Density, 0u, [&](uint32 H, const FVector2D& At, float Z)
	{
		float Rank = 0.f, Wear = 0.f, Short = 0.f;
		GrassInfluence(At, Near, Rank, Wear, Short);
		// a clearing over a low prop or a decal: nothing on the footprint, a ragged thinning rim, shorter blades toward it
		const float Clear = NearClears.IsEmpty() ? 0.f : GrassClearAt(At, NearClears);
		if (Clear > 0.f && Clear + (Unit(Hash3(H, 67u, 41u)) - 0.5f) * 0.4f > 0.5f) return;
		// the end of the meadow (path, bare earth, shore): over the mask's soft edge the carpet thins out and steps down in
		// height with noise, so it does not end as a wall of full-height cards
		const float EdgeT = FMath::SmoothStep(GrassMinCover - 0.1f, GrassMinCover + 0.4f, LastCover);
		if (Unit(Hash3(H, 71u, 43u)) < (1.f - EdgeT) * 0.55f * EdgeFeather) return;
		const float Taper = FMath::Lerp(1.f, FMath::Lerp(0.4f, 1.f, EdgeT * (0.75f + 0.25f * Unit(Hash3(H, 73u, 47u)))), EdgeFeather)
			* (1.f - 0.55f * FMath::SmoothStep(0.f, 0.5f, Clear)) * FMath::Lerp(1.f, 1.f - 0.45f * Wear, EdgeFeather);
		const float Noise = 0.65f * Value(At, 1100.0, 91u) + 0.35f * Value(At, 300.0, 57u);
		const float EdgeWear = 1.f - FMath::SmoothStep(GrassMinCover, 0.98f, LastCover);     // the tile mask's path rims
		// the carpet's own edge: where the meadow mask ends within 0.8 m, the grass steps down to short, thin turf before bare ground
		float Brink = 0.f;
		if (bProbe && ProbeBits && FDinkGrassCoverIndex::NeedsProbe(ProbeBits, At - Origin, GrassCellCm))
		{
			constexpr double Far = FDinkGrassCoverIndex::ProbeCm;
			for (const FVector2D& Off : {FVector2D(80.0, 0.0), FVector2D(-80.0, 0.0), FVector2D(0.0, 80.0), FVector2D(0.0, -80.0), FVector2D(Far, 0.), FVector2D(-Far, 0.), FVector2D(0., Far), FVector2D(0., -Far)})
			{
				const float C = MaskCoverAt(At + Off);
				if (C >= 0.f && C < GrassMinCover) Brink += Off.SizeSquared() < 10000.0 ? 0.25f : 0.125f;
			}
		}
		Brink = FMath::Min(Brink * 1.4f, 1.f);
		const float Worn = FMath::Max3(Wear, EdgeWear * 0.8f, Brink) * V;
		const float Grazed = (1.f - FMath::SmoothStep(0.22f, 0.42f, Noise)) * V * (1.f - Rank);
		// a door step and a path rim are thin as well as short; the apron right at a door is trodden bare
		if (Unit(Hash3(H, 43u, 23u)) < FMath::Max(Worn * Worn * 0.7f, FMath::SmoothStep(0.55f, 0.8f, Wear))) return;
		// short turf along walls, fence lines, paths and round doors: closed within about two thirds of the reach, ragged beyond
		const float Along = FMath::SmoothStep(0.f, 0.35f, Short) * V;
		const bool bShort = Unit(Hash3(H, 47u, 3u)) < FMath::Max3(Worn, Grazed * 0.5f, Along);   // grazed stretches keep half their tall grass: mixed, not mown
		const float Pick = Unit(Hash3(H, 37u, 21u));
		float Footprint = FMath::Lerp(GrassScaleMin, GrassScaleMax, Unit(Hash3(H, 5u, 11u)));
		// At a broken edge use individual tufts. Thin strips of the wide turf
		// mesh otherwise form conspicuous straight rows on the exposed earth.
		const float Fringe = FMath::Max(Worn, Clear * EdgeFeather);
		if (Fringe > .08f && (bShort || Fringe > .46f || Unit(Hash3(H, 8u, 75u)) < Fringe))
		{
			// Mix single stems with compact clumps towards the field. Scale their
			// width with their height, so no full-width strip projects over the rim.
			if (!GrassRankMeshes.IsEmpty() && Unit(Hash3(H, 7u, 62u)) < Fringe)
			{
				const int32 Tuft = int32(Hash3(H, 32u, 99u) % uint32(GrassRankMeshes.Num()));
				const double Ht = RankHeights[Tuft];
				const float Scale = FMath::Min(.8f, float((15. + 18. * Pick) / Ht)) * Taper;
				Place(FirstRank + Tuft, H, At, Z - 1.f, Scale, Scale, Lean * .4);
			}
			else
			{
				const float Scale = FMath::Lerp(.31f, .54f, Pick) * Taper;
				Place(int32(Hash3(H, 41u, 13u) % uint32(GrassMeshes.Num())), H, At, Z, Scale, Scale, Lean);
			}
			return;
		}
		if (bShort)
		{
			if (!GrassShortMeshes.IsEmpty())
			{
				Place(FirstShort + int32(Hash3(H, 41u, 13u) % uint32(GrassShortMeshes.Num())), H, At, Z, Footprint * 1.3f, Footprint * FMath::Lerp(1.0f, 1.3f, Pick) * FMath::Max(Taper, 0.6f), Lean * 0.6);   // wider than the tall patch: turf closes
			}
			else
			{
				// no short mesh yet: the field patch shrunk as a whole (never squashed flat), so the turf shows between
				Footprint *= FMath::Lerp(0.5f, 0.68f, Pick);
				Place(int32(Hash3(H, 41u, 13u) % uint32(GrassMeshes.Num())), H, At, Z, Footprint, Footprint * FMath::Lerp(GrassHeightMin, GrassHeightMax, Pick), Lean * 0.6);
			}
			return;
		}
		const float DryNoise = 0.7f * Value(At, 900.0, 133u) + 0.3f * Value(At, 240.0, 71u);
		// the general field is a uniformly scaled patch (field_scale caps its height); it stands taller only where rank growth is left
		Footprint *= GrassFieldFootprint;
		const float Tall = Taper * GrassFieldScale * FMath::Lerp(GrassHeightMin, GrassHeightMax, Pick) * FMath::Lerp(1.f, FMath::Lerp(0.85f, 1.15f, FMath::SmoothStep(0.3f, 0.8f, Noise)), V) * (1.f + 0.6f * Rank);
		if (!GrassDryMeshes.IsEmpty() && DryNoise > 0.78f - DryShare && Unit(Hash3(H, 53u, 29u)) < 0.8f)
		{
			Place(FirstDry + int32(Hash3(H, 41u, 13u) % uint32(GrassDryMeshes.Num())), H, At, Z, Footprint, Tall, Lean);
			return;
		}
		Place(int32(Hash3(H, 41u, 13u) % uint32(GrassMeshes.Num())), H, At, Z, Footprint, Tall, Lean);
	});
	// --- rank tufts: nobody mows along a fence, against a wall, round a trunk or on a pond's rim
	if (bAnyRank && !GrassRankMeshes.IsEmpty())
	{
		Grid(RankDensityPerM2 * Share, 0x51EDu, [&](uint32 H, const FVector2D& At, float Z)
		{
			float Rank = 0.f, Wear = 0.f, Short = 0.f;
			GrassInfluence(At, Near, Rank, Wear, Short);
			// right against a wall or under a fence rail a few tufts escape the scythe: a thin fringe, not a hedge
			if (Short > 0.8f && Unit(Hash3(H, 61u, 37u)) < RankEdgeShare) Rank = FMath::Max(Rank, Short);
			if (Rank <= 0.f || Wear > 0.35f || Unit(Hash3(H, 59u, 31u)) > Rank * Rank * 1.2f) return;
			if (!NearClears.IsEmpty() && GrassClearAt(At, NearClears) > 0.1f) return;
			const float Footprint = FMath::Lerp(0.85f, 1.25f, Unit(Hash3(H, 5u, 11u)));
			Place(FirstRank + int32(Hash3(H, 41u, 13u) % uint32(GrassRankMeshes.Num())), H, At, Z, Footprint, Footprint * FMath::Lerp(1.05f, 1.5f, Unit(Hash3(H, 37u, 21u))), Lean * 1.3);
		});
	}
	// Share the existing instances (short grass, herbs) when habitats meet in one cell.
	auto AddDetail = [&](int32 Mesh, const FTransform& Transform)
	{
		int32 Index = Table.IndexOfByKey(Mesh);
		if (Index == INDEX_NONE)
		{
			Index = Table.Add(Mesh);
			Instances.AddDefaulted();
		}
		Instances[Index].Add(Transform);
	};
	// --- accents in drifts: each kind grows where its own slow noise is high, so clover, weeds and flowers stand in clusters
	if (!AccentMeshes.IsEmpty())
	{
		const float Boost = 1.f / FMath::Max(1.f - AccentCluster, 0.15f);
		Grid(AccentDensityPerM2 * Share * Boost, 0x9E37u, [&](uint32 H, const FVector2D& At, float Z)
		{
			const int32 Kind = int32(Hash3(H, 41u, 13u) % uint32(AccentMeshes.Num()));
			const float Drift = 0.75f * Value(At, 620.0, 200u + uint32(Kind)) + 0.25f * Value(At, 170.0, 300u + uint32(Kind));
			const bool bFlower = FlowerKinds.Contains(Kind);
			if (Drift < AccentCluster - (bFlower ? .09f : 0.f)) return;
			float Rank = 0.f, Wear = 0.f, Short = 0.f;
			GrassInfluence(At, Near, Rank, Wear, Short);
			if (Wear > 0.5f || Short > 0.5f) return;
			if (!NearClears.IsEmpty() && GrassClearAt(At, NearClears) > 0.1f) return;
			const float Scale = FMath::Lerp(0.8f, 1.2f, Unit(Hash3(H, 5u, 11u)));
			if (bFlower && Lupines && LastCover > .72f && Wear < .15f && Short < .2f && Unit(Hash3(H, 11u, 68u)) < .58f)
			{
				const FRotator Turn(0., 360. * Unit(Hash3(H, 23u, 7u)), 0.);
				AddDetail(Lupines, FTransform(Turn, FVector(At, Z - 1.), FVector(.92f * Scale)));
				return;
			}
			const float Height = bFlower ? 1.22f : 1.f;
			Place(FirstAccent + Kind, H, At, Z - 1.f, Scale, Height * Scale * FMath::Lerp(0.9f, 1.15f, Unit(Hash3(H, 37u, 21u))), Lean);
		});
	}
	if (WoodlandCells.Contains(Cell))
	{
		// Wet hollows carry broad groups of ferns. Leave pockets of the needle bed
		// exposed, with short herbs and fallen wood between the larger plants.
		Grid(ForestFloorDensity * FMath::Min(Share, 1.f), 0xC011u, [&](uint32 H, const FVector2D& At, float Z)
		{
			const float Moisture = .65f * Value(At, 450., 717u) + .35f * Value(At, 125., 311u);
			const float Lush = FMath::SmoothStep(.3f, .69f, Moisture);
			if (Unit(Hash3(H, 18u, 12u)) > (.26f + .73f * Lush) * LastCover) return;
			float Rank, Wear, Short;
			GrassInfluence(At, Near, Rank, Wear, Short);
			if (Wear > .12f || Short > .15f || GrassClearAt(At, NearClears) > .05f) return;
			FVector Normal = FVector::UpVector;
			Surface(At, Z, Normal);
			if (Normal.Z < .88) return;

			const float Pick = Unit(Hash3(H, 13u, 7u));
			const float Size = Unit(Hash3(H, 61u, 21u));
			const FQuat Rotation = FQuat::FindBetweenNormals(FVector::UpVector, Normal)
				* FQuat(FVector::UpVector, UE_TWO_PI * Unit(Hash3(H, 23u, 7u)));
			auto Plant = [&](const TArray<int32>& Group, float Scale, float Sink)
			{
				if (Group.IsEmpty()) return;
				const int32 Mesh = Group[Hash3(H, 41u, 13u) % uint32(Group.Num())];
				AddDetail(Mesh, FTransform(Rotation, FVector(At, Z - Sink * Scale), FVector(Scale)));
			};
			if (Pick < .026f)
				Plant(MushroomMeshes, .6f + .47f * Size, .9f);
			else if (Pick < .12f)
				Plant(LitterMeshes, .45f + .39f * Size, 1.9f);
			else if (Bracken && Pick < .22f + .18f * Lush)
			{
				const float Span = .61f + .44f * Size + .24f * Lush;
				const float Height = Span * (.65f + .46f * Unit(Hash3(H, 82u, 17u)));
				AddDetail(Bracken, FTransform(Rotation, FVector(At, Z - 1.), FVector(Span, Span, Height)));
			}
			else if (Pick < .35f + .21f * Lush)
				Plant(FernMeshes, .74f + .34f * Size + .28f * Lush, 1.3f);
			else if (Pick < .7f)
				Plant(HerbMeshes, .55f + .57f * Size, 1.4f);
			else
			{
				// On broken ground a broad short-turf patch exposes its straight card edge.
				// Use a single clump and limit its height even for a metre-high seed head.
				if (GrassRankMeshes.IsEmpty()) return;
				const int32 Index = int32(Hash3(H, 41u, 13u) % uint32(GrassRankMeshes.Num()));
				const double Height = RankHeights[Index];
				const double Scale = FMath::Min(.94, (17. + 18. * Size) / Height);
				AddDetail(GrassRankMeshes[Index], FTransform(Rotation, FVector(At, Z - 1.), FVector(Scale)));
			}
		}, /*bWoodland*/ true);
	}
	// Instanced with the meadow, reusing its culling, shadow budget and clearings. The
	// stones sit flush with the bank. Stems stay upright on all but the steepest slopes.
	if (const TArray<FShorePoint>* Points = ShorePoints.Find(Cell))
	{
		for (const FShorePoint& P : *Points)
		{
			if (Authored.Contains(P.Screen) || GrassClearAt(P.At, NearClears) > .05f) continue;
			float Rank, Wear, Short;
			GrassInfluence(P.At, Near, Rank, Wear, Short);
			if (Wear > .15f || Short > .15f) continue;
			FVector Normal = FVector::UpVector;
			float Z = 0.f;
			Surface(P.At, Z, Normal);
			if (Z < -1.f || Normal.Z < .88) continue;
			const bool bPlant = P.Kind >= 3;
			// Form stands in the green part of the bank, keeping bare sand for pebbles.
			const bool bReeds = Cattails && (P.Kind == 3 || (P.Kind == 4 && Value(P.At, 580., 818u) > .46f));
			const double Scale = bReeds ? .58 + .4 * Unit(P.Hash) : bPlant ? .68 + .5 * Unit(P.Hash) : 1.1 + 1.5 * Unit(P.Hash);
			const FQuat Yaw(FVector::UpVector, UE_TWO_PI * Unit(Hash3(P.Hash, 57u, 3u)));
			const FQuat Slope = bPlant ? FQuat::Identity : FQuat::FindBetweenNormals(FVector::UpVector, Normal);
			const FVector Location(P.At, Z - (bPlant ? 2.5 : .65) * Scale);
			AddDetail(bReeds ? Cattails : ShoreMeshes[P.Kind], FTransform(Slope * Yaw, Location, FVector(Scale)));
		}
	}
}

void UDinkEnvironmentSubsystem::RegisterGrass(FIntPoint Origin, const FDinkGrassWork& Work, const FVector2D& Eye)
{
	const auto& Table = Work.Meshes;
	const auto& Instances = Work.Instances;
	const auto& Ends = Work.Ends;
	const int32 FirstAccent = Work.FirstAccent;
	const int32 Count = bSceneryPreloaded ? 4 : 1;
	FDinkGrassCell& Entry = GrassCells.Add(Origin);
	// Avoid recreating the foreground proxies right after registration.
	Entry.bCastsShadow = FDinkGrassBatch::CastsShadow(Origin, GrassCellCm, bSceneryPreloaded, Eye, GrassShadowCm);
	DINK_PERF_SCOPE(Dink_Env_RegisterGrass);
	for (int32 Index = 0; Index < Instances.Num(); ++Index)
	{
		if (Instances[Index].IsEmpty()) continue;
		UInstancedStaticMeshComponent* Component = NewObject<UInstancedStaticMeshComponent>(Holder);
		Component->SetupAttachment(Holder->GetRootComponent());
		Component->SetStaticMesh(GrassStream->Palette[Table[Index]]);
		const bool bDetail = Index >= FirstAccent;
		// Ground tufts are subpixel in the water capture. Keep tall accents.
		if (!bDetail) Component->SetHiddenInSceneCapture(true);
		const bool bFade = bDetail && bSceneryPreloaded;
		// A cell rebuilt after a reversal must pick the same per-instance
		// thinning order. Unreal replaces a zero seed with a random one.
		int32 Start = 0;
		for (int32 N = 0; N < Count; ++N)
		{
			if (!Ends[N].IsValidIndex(Index) || Ends[N][Index] == Start) continue;
			const FIntPoint Cell = FDinkGrassBatch::Child(Origin, N);
			if (bSceneryPreloaded)
			{
				const int32 Seed = int32(Hash3(uint32(Cell.X), uint32(Cell.Y), uint32(Index)) & 0x7fffffffu) | 1;
				if (Start == 0) Component->InstancingRandomSeed = Seed;
				else
				{
					auto& Range = Component->AdditionalRandomSeeds.AddDefaulted_GetRef();
					Range.StartInstanceIndex = Start;
					Range.RandomSeed = Seed;
				}
			}
			if (bDetail) Entry.DetailInstances[N] += Ends[N][Index] - Start;
			Start = Ends[N][Index];
		}
		bool bShaderFade = bFade && Component->GetNumMaterials() > 0;
		for (int32 Slot = 0; Slot < Component->GetNumMaterials(); ++Slot)
		{
			auto* Authored = Component->GetMaterial(Slot);
			auto* Twin = ScatterTwin(Authored);
			auto* Material = Twin ? Twin : Authored;
			if (Material != Authored) Component->SetMaterial(Slot, Material);
			bShaderFade = bShaderFade && DetailMaterials.Contains(Material);
		}
		if (bShaderFade)
		{
			for (int32 Slot = 0; Slot < Component->GetNumMaterials(); ++Slot)
				Component->SetMaterial(Slot, DetailMaterials.FindChecked(Component->GetMaterial(Slot)));
		}
		else if (bFade)
		{
			auto& Detail = Entry.RigidDetails.AddDefaulted_GetRef();
			Detail.ComponentIndex = Entry.Components.Num();
			Detail.Original = Instances[Index];
			Detail.AppliedScale.Init(1.f, Detail.Original.Num());
		}
		Component->SetMobility(EComponentMobility::Movable);
		Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Component->SetGenerateOverlapEvents(false);
		Component->SetCanEverAffectNavigation(false);
		Component->SetCastShadow(Entry.bCastsShadow);
		// As with the forest, wind alone need not redraw virtual shadow
		// pages every frame. Rigid accents change transform during fading.
		if (bSceneryPreloaded && (!bDetail || bShaderFade))
			DinkPerf::CacheVegetationShadows(*Component, Component->GetStaticMesh());
		Component->bCastContactShadow = false;
		Component->bAffectDistanceFieldLighting = false;
		Component->bAffectDynamicIndirectLighting = false;
		// Cull individual accents past the fade. A single component-wide
		// cutoff could discard an entire clump while its near edge is visible.
		if (bFade)
		{
			FBox Pivots(ForceInit);
			for (const auto& Pose : Instances[Index]) Pivots += Pose.GetTranslation();
			// Skip whole distant batches on the CPU as well. Give a wide
			// group room for its nearest plant to finish fading first.
			Component->SetCullDistance(DetailRangeCm() + float(Pivots.GetExtent().Size()));
			Component->SetCullDistances(0, FMath::RoundToInt(DetailRangeCm()));
		}
		else if (bSceneryPreloaded)
		{
			// Keep the component margin. Inside a batch skip only instances
			// that every material has already shrunk to zero area.
			Component->SetCullDistance(GrassFarCm + 1.5f * GrassCellCm);
			const int32* Limit = TurfCullDistances.Find(Component->GetStaticMesh());
			Component->SetCullDistances(0, Limit ? *Limit : FMath::RoundToInt(GrassFarCm + GrassCellCm));
		}
		else Component->SetCullDistance(GrassFarCm + GrassCellCm);
		Component->NumCustomDataFloats = 0;
		// The scatter holder is at the world origin. Skip a relative
		// transform per tuft while the component transform is identity.
		Component->AddInstances(Instances[Index], false, !Component->GetComponentTransform().Equals(FTransform::Identity, 0.), false);
		Component->RegisterComponent();
		Entry.Components.Add(Component);
	}
}

void UDinkEnvironmentSubsystem::UpdateGrass(const FVector& Camera, FVector2D Forward, FVector2D Travel, float Density, bool bPreparingExit, bool bCrossing, bool bSuspend)
{
	DINK_PERF_SCOPE(Dink_Env_UpdateGrass);
	if (!Holder) return;
	const auto* Land = GetWorld()->GetSubsystem<UDinkLandformsSubsystem>();
	if (GrassStream && GrassStream->Source && GrassStream->Source->bActiveLand != bool(Land && Land->IsActive()))
	{
		if (bSceneryPreloaded) IndexGrassCover();
		ClearGrass();
	}
	const int32 PreviousPending = GrassPending;
	GrassPending = OuterDetails = AheadDetails = FarDetails = BuiltInRange = HorizonDetails = TrailDetails = LongDetails = DistantDetails = PathDetails = ExtendedPath = 0;
	if (!FMath::IsNearlyEqual(Density, LastGrassDensity))
	{
		ClearGrass();
		LastGrassDensity = Density;
	}
	// An interior without an outdoor exit has no field to build. Leave the
	// already culled exterior intact, but honour density and invalidation.
	if (Density <= 0.f || GrassMeshes.IsEmpty()) return;
	const bool bStartup = !GrassStream && bSceneryPreloaded;
	if (!GrassStream) GrassStream = MakeShared<FDinkGrassStream>();
	if (!GrassStream->Source) GrassStream->Initialize(*this, Density, bStartup, FVector2D(Camera));
	const double Now = FPlatformTime::Seconds();
	const FVector2D Eye(Camera);
	if (bSceneryPreloaded)
	{
		if (!bSuspend) GrassReturn.Follow(Camera, GrassCellCm, Now);
		if (const FVector* Recent = GrassReturn.WarmView(Now, bSuspend))
			IStreamingManager::Get().AddViewLocation(*Recent);
	}
	if (bSuspend) return;

	// Include shoreline and woodland meshes right up to the component cull distance.
	const FDinkGrassWindow Window(FVector2D(Camera), GrassCellCm, DetailRangeCm(), Travel, bSceneryPreloaded && !bPreparingExit);
	float Budget = FMath::Max(0.f, CVarDinkGrassBudgetMs.GetValueOnGameThread());
	bool bVisibleOnly = bCrossing;
	int32 VisibleLimit = 8;
	int32 AdvanceCount = 1;
	if (bSceneryPreloaded && !bPreparingExit && !bCrossing && !Travel.IsNearlyZero())
	{
		const double Frame = FApp::GetDeltaTime();
		// This is the last completed GPU timing. Never wait on a query.
		const float GpuMs = Frame >= .025 ? FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0)) : 0.f;
		AdvanceCount = FDinkGrassWindow::AdvanceLimit(Frame, FPlatformTime::ToMilliseconds(GGameThreadTime),
			FPlatformTime::ToMilliseconds(GRenderThreadTime), GpuMs);
	}
	if (bSceneryPreloaded && !bPreparingExit && !bCrossing && Travel.IsNearlyZero())
	{
		const float Boost = CVarDinkGrassIdleBoostMs.GetValueOnGameThread();
		const double Frame = FApp::GetDeltaTime();
		const float GameMs = FPlatformTime::ToMilliseconds(GGameThreadTime);
		const float RenderMs = FPlatformTime::ToMilliseconds(GRenderThreadTime);
		float Extra = FDinkGrassWindow::IdleAllowance(Budget, Boost, PreviousPending, Frame, GameMs, RenderMs);
		if (PreviousPending > 0 && Frame >= .025)
		{
			// When the GPU is behind, the render thread can finish early even
			// on the first outdoor frames. Only boost completed, visible jobs.
			const float BusyMs = FMath::Max(RenderMs, float(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0))));
			const float Ready = GrassStream->ReadyAllowance(Budget, Boost, GameMs, BusyMs);
			if (Ready > Extra)
			{
				DINK_PERF_SCOPE(Dink_Env_ReadyAllowance);
				bVisibleOnly = true;
				VisibleLimit = FDinkGrassWindow::ArrivalLimit(GrassCells.Num(), Frame, GameMs, BusyMs);
				Extra = Ready;
			}
		}
		Budget += Extra;
	}
	const double End = FPlatformTime::Seconds() + Budget * .001;
	// Keep the last outdoor area as well as the current one. A rapid
	// sequence of cuts still retires at least as many distant batches as
	// can be added in a frame, without destroying the whole field at once.
	int32 Retire = bSceneryPreloaded
		? FDinkGrassWindow::RetireLimit(GrassCells.Num(), bCrossing || PreviousPending > 0) : 16;
	int32 LocalRetire = bCrossing ? 0 : (bSceneryPreloaded ? 1 : 2);
	for (auto It = GrassCells.CreateIterator(); It && Retire > 0; ++It)
	{
		if (GrassStream->Pinned.Contains(It.Key()) || Window.Keep(It.Key(), bSceneryPreloaded)) continue;
		const FBox2D Box = FDinkGrassBatch::Bounds(It.Key(), GrassCellCm, bSceneryPreloaded);
		if (GrassReturn.Contains(Box, DetailRangeCm() + 2. * GrassCellCm)) continue;
		if (Box.ComputeSquaredDistanceToPoint(FVector2D(Camera)) < FMath::Square(DetailRangeCm() + 9.f * GrassCellCm))
		{
			if (It.Value().RetainUntil > Now || !LocalRetire) continue;
			--LocalRetire;
		}
		for (UInstancedStaticMeshComponent* C : It.Value().Components) if (C) C->DestroyComponent();
		It.RemoveCurrent();
		--Retire;
	}

	const bool bTimed = DinkPerf::FixesEnabled();
	if (bTimed) PreloadScatterMaterials();
	auto Key = [&](FIntPoint Cell) { return bSceneryPreloaded ? FDinkGrassBatch::Origin(Cell) : Cell; };
	const int32 Count = bSceneryPreloaded ? 4 : 1;
	const int32 Pending = Window.Fill(Forward, bSceneryPreloaded && !bPreparingExit,
		[&](FIntPoint Cell) { return GrassCells.Contains(Key(Cell)) || !GrassStream->Source->HasSource(Cell); },
		[&](FIntPoint Cell)
		{
			const FIntPoint Origin = Key(Cell);
			const bool bAdvance = bSceneryPreloaded && !bPreparingExit && !Travel.IsNearlyZero() && !Window.InDrawRange(Cell);
			if (!bPreparingExit && !bAdvance)
				for (int32 N = 0; N < Count; ++N)
				{
					const FIntPoint Child = FDinkGrassBatch::Child(Origin, N);
					if (Window.InDrawRange(Child) && GrassStream->Source->HasSource(Child)) ++BuiltInRange;
				}
			GrassStream->Publish(*this, Origin, Density, Eye);
		},
		[&] { return bTimed && FPlatformTime::Seconds() >= End; }, bVisibleOnly, bSceneryPreloaded,
		[&](TConstArrayView<FIntPoint> Ordered) { GrassStream->Prepare(*this, Ordered, Density, Window); },
		[&](FIntPoint Origin) { return GrassStream->Available(Origin); }, AdvanceCount, VisibleLimit);
	if (!bPreparingExit) GrassPending = Pending;
	const FDinkDetailFade Fade(DetailRangeCm());
	// only the cells around the camera cast shadows; no contact shadows anywhere (ambient occlusion grounds the rest)
	for (auto& Pair : GrassCells)
	{
		const FBox2D Bounds = FDinkGrassBatch::Bounds(Pair.Key, GrassCellCm, bSceneryPreloaded);
		const double DistanceSq = Bounds.ComputeSquaredDistanceToPoint(FVector2D(Camera));
		const bool bShadow = FDinkGrassBatch::CastsShadow(Pair.Key, GrassCellCm, bSceneryPreloaded, Eye, GrassShadowCm);
		for (int32 N = 0; N < Count; ++N)
		{
			const FIntPoint Cell = FDinkGrassBatch::Child(Pair.Key, N);
			const FVector2D Mid((Cell.X + .5) * GrassCellCm, (Cell.Y + .5) * GrassCellCm);
			const double D = FVector2D::DistSquared(Mid, FVector2D(Camera));
			const int32 Details = Pair.Value.DetailInstances[N];
			if (D > FMath::Square(GrassFarCm + GrassCellCm) && D <= FMath::Square(DetailRangeCm()))
				OuterDetails += Details;
			if (Window.BeyondOldLead(Cell))
			{
				Pair.Value.RetainUntil = Now + .6;
				AheadDetails += Details;
				if (Window.BeyondFirstPatch(Cell))
				{
					FarDetails += Details;
					if (Window.BeyondSecondPatch(Cell))
					{
						HorizonDetails += Details;
						if (Window.BeyondThirdPatch(Cell))
						{
							TrailDetails += Details;
							if (Window.BeyondFourthPatch(Cell))
							{
								LongDetails += Details;
								if (Window.BeyondFifthPatch(Cell))
								{
									DistantDetails += Details;
									if (Window.BeyondTwentyTwoSeconds(Cell))
									{
										PathDetails += Details;
										if (Window.BeyondTwentyEightSeconds(Cell)) ExtendedPath += Details;
									}
								}
							}
						}
					}
				}
			}
		}
		// Leave the culled departure field untouched. Toggling shadow
		// flags rebuilds render proxies twice on a quick return. Recheck
		// one cell before a returning batch could become visible.
		if (bSceneryPreloaded && DistanceSq > FMath::Square(DetailRangeCm() + GrassCellCm) &&
			GrassReturn.Contains(Bounds, DetailRangeCm() + 2. * GrassCellCm)) continue;
		if (bShadow != Pair.Value.bCastsShadow)
		{
			Pair.Value.bCastsShadow = bShadow;
			for (UInstancedStaticMeshComponent* C : Pair.Value.Components) if (C) C->SetCastShadow(bShadow);
		}
		// A parked field needs no instance uploads. The one-cell margin
		// restores the fade before an approaching group can start drawing.
		if (DistanceSq > FMath::Square(DetailRangeCm() + GrassCellCm)) continue;
		// Rigid accents have no wind shader. Only update changed transforms
		// around the fringe. UE tracks dirty instances without rebuilding the
		// whole render proxy. Always scale the original, including on reversal.
		for (auto& Detail : Pair.Value.RigidDetails)
		{
			auto* Component = Pair.Value.Components[Detail.ComponentIndex].Get();
			if (!Component) continue;
			for (int32 I = 0; I < Detail.Original.Num(); ++I)
			{
				const auto& Original = Detail.Original[I];
				const float Scale = Fade.Scale(FVector::DistSquared(Original.GetTranslation(), Camera));
				// Skip imperceptible changes at the fringe, but always restore
				// full size and finish the final step before culling.
				if (Scale == Detail.AppliedScale[I] || (Scale > .001f && Scale < 1.f &&
					FMath::Abs(Scale - Detail.AppliedScale[I]) < .01f)) continue;
				FTransform At = Original;
				At.SetScale3D(Original.GetScale3D() * Scale);
				if (Component->UpdateInstanceTransform(I, At, true, false, true)) Detail.AppliedScale[I] = Scale;
			}
		}
	}
}

void UDinkEnvironmentSubsystem::PreloadScenery()
{
	// First rendered tick, after every subsystem has had OnWorldBeginPlay. The imported map is
	// already resident. Use the same work as entering each screen, without triggering a visit.
	const double Start = FPlatformTime::Seconds();
	bSceneryPreloaded = true;
	TintMeadowGround();
	auto* Land = GetWorld()->GetSubsystem<UDinkLandformsSubsystem>();
	auto* Grey = GetWorld()->GetSubsystem<UDinkGreyboxSubsystem>();
	if (Land) Land->PreloadSurfaces();
	for (const FScreenInfo& Screen : Screens)
	{
		// Authored fields retain flat collision below the landscape. Reading their low
		// masks for the first time at a shoreline would trace 240,000 pixels mid-stride.
		if (Grey && Land && Land->UsesFieldSurface(Screen.Number)) Grey->PreloadLowMask(Screen.Number);
		FPendingNeighbour Here; // distance zero includes every layer, deadline zero finishes every placement
		ApplyNeighbourScreen(Screen, Here, 0.0);
	}
	if (const auto* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>()) Families->PreloadFitFootprints();
	FindBurnables();
	PreloadRoomAssets();
	PreloadScatterMaterials();
	ApplyTravelGpuSettings();
	DinkPerf::GPendingInView = DinkPerf::GLateInViewDressed = 0;
	UE_LOG(LogDink, Display, TEXT("DINK ENV: preloaded %d screens in %.0f ms (%d town, %d forest, %d relief)"),
		Screens.Num(), (FPlatformTime::Seconds() - Start) * 1000., TownApplied.Num(), ForestApplied.Num(), ReliefApplied.Num());
}

void UDinkEnvironmentSubsystem::ApplyNeighbourFamilies(const FVector& Around)
{
	DINK_PERF_SCOPE(Dink_Env_ApplyNeighbours);
	// The family layer dresses a screen when the player enters it; the screens in view would still show their
	// sprite cards. Dress everything within sight of the current screen as well (idempotent per screen).
	for (const FScreenInfo& Screen : Screens)
	{
		if (!TownScreens.IsEmpty() && FVector::DistSquared2D(Screen.Centre, Around) < FMath::Square(16000.0)) ApplyTownHouses(Screen.Number, Screen.Corners);
		if (!ForestTrees.IsEmpty() && FVector::DistSquared2D(Screen.Centre, Around) < FMath::Square(22000.0)) ApplyForest(Screen.Number, Screen.Corners);
		if ((!ReliefRocks.IsEmpty() || !WaterTileRects.IsEmpty()) && FVector::DistSquared2D(Screen.Centre, Around) < FMath::Square(22000.0)) ApplyRelief(Screen.Number, Screen.Corners);
		if (!WaterBlockRects.IsEmpty() && FVector::DistSquared2D(Screen.Centre, Around) < FMath::Square(16000.0)) ApplyWaterBlockers(Screen.Number, Screen.Corners);
		if (!DecalClasses.IsEmpty() && FVector::DistSquared2D(Screen.Centre, Around) < FMath::Square(16000.0)) ApplyDecals(Screen.Number);
	}
	UDinkArtFamilySubsystem* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
	if (!Families || !Families->IsReady()) return;
	for (const FScreenInfo& Screen : Screens)
	{
		if (FVector::DistSquared2D(Screen.Centre, Around) < FMath::Square(16000.0) && !Families->IsScreenApplied(Screen.Number))
		{
			Families->ApplyScreen(Screen.Number);
		}
	}
}

void UDinkEnvironmentSubsystem::Tick(float DeltaTime)
{
	DINK_PERF_SCOPE(Dink_Env_Tick);
	Super::Tick(DeltaTime);
	UWorld* World = GetWorld();
	if (!bActive || !World) return;
	const bool bTerrain = DinkLandforms::IsActive(World);
	if (bTerrain != bShowFittedSurfaces)
	{
		bShowFittedSurfaces = bTerrain;
		for (const auto& Bed : FittedSurfaces)
			if (Bed.IsValid()) Bed->SetVisibility(bTerrain);
	}
	if (auto* View = StartupView.Get())
	{
		View->DestroyComponent();
		StartupView.Reset();
	}
	const bool bPreloading = !bSceneryPreloaded && LastFamilyScreen == -1 && DinkPerf::FixesEnabled() &&
		CVarDinkPreloadScenery.GetValueOnGameThread() != 0;
	if (bPreloading) PreloadScenery();
#if WITH_EDITOR
	// Editor game (A15): meshes and textures loaded at play start compile in the background, and the first frame that
	// draws one waits for it ("Waiting on static mesh ... being ready", 104-200 ms at screen entry). Wait for all of
	// them once, here, on the first tick after every begin-play load, instead of in the middle of play.
	if (!bCompileFlushed && DinkPerf::FixesEnabled() && FApp::CanEverRender())
	{
		bCompileFlushed = true;
		DINK_PERF_SCOPE(Dink_Env_FinishCompilation);
		FAssetCompilingManager::Get().FinishAllCompilation();
	}
#endif
	if (bSceneryPreloaded && FApp::GetCurrentTime() >= NextTextureCheck) UpdateVegetationTextures();
	const APlayerController* PC = World->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager) return;
	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();

	const float Wind = FMath::Max(CVarDinkWind.GetValueOnGameThread(), 0.f);
	if (WindCollection && !FMath::IsNearlyEqual(Wind, LastWind))
	{
		LastWind = Wind;
		UKismetMaterialLibrary::SetScalarParameterValue(World, WindCollection, TEXT("Wind"), Wind);
	}

	const bool bBackdrop = CVarDinkBackdrop.GetValueOnGameThread() != 0;
	const bool bRift = bBackdrop && DarklandsRange.IsValid() && DarklandsBounds.ExpandBy(2500.).IsInside(FVector2D(Camera))
		&& DinkLandforms::IsActive(World);
	if (DarklandsRange.IsValid() && DarklandsRange->IsVisible() != bRift) DarklandsRange->SetVisibility(bRift);
	const bool bFollow = bBackdrop && !bRift;
	for (auto& Sea : OpenSea)
		if (Sea.IsValid() && Sea->IsVisible() != bFollow) Sea->SetVisibility(bFollow);
	for (const TWeakObjectPtr<AActor>& Backdrop : Backdrops)
	{
		AActor* Actor = Backdrop.Get();
		if (!Actor) continue;
		Actor->SetActorHiddenInGame(!bFollow);
		if (bFollow) Actor->SetActorLocation(FVector(Camera.X, Camera.Y, Actor->GetActorLocation().Z), false, nullptr, ETeleportType::TeleportPhysics);
	}

	const UDinkGreyboxSubsystem* Grey = World->GetSubsystem<UDinkGreyboxSubsystem>();
	const ADinkScreenVolume* Current = Grey ? Grey->GetCurrentScreen() : nullptr;
	// The logical screen can lag a warp by a quarter second and the camera by a frame.
	// Never evict a prepared exit to build the room we just left. Respect fixed review cameras.
	const APawn* Pawn = PC->GetPawn();
	const ADinkScreenVolume* Physical = Current;
	FVector Focus = Camera;
	if (bSceneryPreloaded && Pawn && PC->GetViewTarget() == Pawn && Grey)
	{
		const FVector Player = Pawn->GetActorLocation();
		if (!Current || !Current->ContainsWorldLocation(Player)) Physical = Grey->FindScreenAt(Player);
		if (FVector::DistSquared2D(Player, Camera) > FMath::Square(double(GrassCellCm))) Focus = Player;
	}
	// Release the indoor enclosure, fixed exposure and hidden sky before
	// rendering the first exterior view. Entering rooms still waits for
	// their normal screen activation, which supplies the lit sprite cards.
	const ADinkScreenVolume* LightingScreen = Physical && !Physical->bIndoor ? Physical : Current;
	if (InteriorExposure)
	{
		InteriorExposure->bEnabled = LightingScreen && LightingScreen->bIndoor
			&& !OpenAirRooms.Contains(LightingScreen->ScreenNumber) && CVarDinkInteriorExposure.GetValueOnGameThread() != 0;
	}
	UpdateIndoor(LightingScreen, DeltaTime);
	if (OutdoorExposure)
	{
		// eased, so walking from a meadow screen onto the snow does not pop
		const float* Share = LightingScreen && !LightingScreen->bIndoor ? SnowShare.Find(LightingScreen->ScreenNumber) : nullptr;
		float Target = Share ? SnowBiasEV * FMath::Clamp(*Share / SnowFullShare, 0.f, 1.f) * CVarDinkSnowExposure.GetValueOnGameThread() : 0.f;
		float Canopy = 0.f;
		// A frame filled with dark tree trunks otherwise meters the sunlit foliage almost white.
		if (!Share && LightingScreen && !LightingScreen->bIndoor && !WoodlandCover.IsEmpty())
		{
			Canopy = FMath::SmoothStep(.2f, .95f, MaskCoverAt(FVector2D(Focus), true));
			Target = CVarDinkCanopyBias.GetValueOnGameThread() * Canopy;
		}
		// Open-air rooms have no outdoor canopy raster. The pine belt
		// fills the frame, with small direct-sun patches on the meadow.
		const bool bGlade = LightingScreen && OpenAirRooms.Contains(LightingScreen->ScreenNumber);
		if (bGlade) Target = -.96f;
		float& Bias = OutdoorExposure->Settings.AutoExposureBias;
		// An instantaneous jump between biomes should start with the
		// destination bias. Keep the ordinary slow blend on foot.
		const bool bOutdoorCut = bSceneryPreloaded && LightingScreen && !LightingScreen->bIndoor &&
			Pawn && PC->GetViewTarget() == Pawn && PC->PlayerCameraManager->bGameCameraCutThisFrame;
		Bias = (bOutdoorCut || bGlade) ? Target : FMath::FInterpConstantTo(Bias, Target, DeltaTime, 0.8f);
		// Ease off the harsh contrast of shafts of sunlight along with the metering.
		// Leave the snow and the interior overrides alone.
		OutdoorExposure->Settings.bOverride_LocalExposureHighlightContrastScale = Bias < 0.f;
		OutdoorExposure->Settings.LocalExposureHighlightContrastScale = FMath::Lerp(.9f, .56f, FMath::Clamp(-Bias / .9f, 0.f, 1.f));
		CanopyShade = bOutdoorCut || bGlade ? Canopy : FMath::FInterpConstantTo(CanopyShade, Canopy, DeltaTime, 0.9f);
		OutdoorExposure->Settings.bOverride_LocalExposureShadowContrastScale = LightingScreen && !LightingScreen->bIndoor;
		OutdoorExposure->Settings.LocalExposureShadowContrastScale = FMath::Lerp(CVarDinkOutdoorShadows.GetValueOnGameThread(), CVarDinkCanopyShadows.GetValueOnGameThread(), CanopyShade);
		OutdoorExposure->Settings.bOverride_LumenSkylightLeaking = true;
		OutdoorExposure->Settings.LumenSkylightLeaking = FMath::Lerp(CVarDinkOutdoorSky.GetValueOnGameThread(), CVarDinkCanopySky.GetValueOnGameThread(), CanopyShade);
		// the floor holds in the open only: rooms, and the open-air ones, meter for themselves
		const bool bFloor = LightingScreen && !LightingScreen->bIndoor && !bGlade;
		OutdoorExposure->Settings.bOverride_AutoExposureMinBrightness = bFloor;
		OutdoorExposure->Settings.AutoExposureMinBrightness = FMath::Lerp(CVarDinkOutdoorMinEV.GetValueOnGameThread(), CVarDinkCanopyFloorEV.GetValueOnGameThread(), CanopyShade);
		OutdoorExposure->bEnabled = bFloor || !FMath::IsNearlyZero(Bias, 0.005f);
	}

	// Authored screens hide their greybox ground: the carpet asks the meadow meshes there instead of the tile mask.
	const double Now = World->GetTimeSeconds();
	if (Now >= NextDressedCheck)
	{
		DINK_PERF_SCOPE(Dink_Env_DressedCheck);
		NextDressedCheck = Now + 2.0;
		TSet<int32> Dressed;
		for (TActorIterator<ADinkGreyboxScreen> It(World); It; ++It)
		{
			if (It->Visual && It->Visual->bHiddenInGame) Dressed.Add(It->ScreenNumber);
		}
		if (Dressed.Num() != DressedScreens.Num() || !Dressed.Includes(DressedScreens))
		{
			DressedScreens = MoveTemp(Dressed);
			bGrassSourcesStale = true;
			BareGround.Reset();
			for (TActorIterator<AActor> It(World); It; ++It)
			{
				if (!It->ActorHasTag(TEXT("DinkAuthoredArt"))) continue;
				TInlineComponentArray<UStaticMeshComponent*> Meshes(*It);
				for (UStaticMeshComponent* M : Meshes)
				{
					const UMaterialInterface* Material = M->GetNumMaterials() > 0 ? M->GetMaterial(0) : nullptr;
					const FString Name = Material ? Material->GetName() : FString();
					if (M->IsVisible() && (Name.Contains(TEXT("Terrain_Earth")) || Name.Contains(TEXT("M_Env_Water")))) BareGround.Add(M);
				}
			}
			ClearGrass();
		}
	}
	const int32 ScreenNumber = Current ? Current->ScreenNumber : -1;
	if (!bSceneryPreloaded && ScreenNumber != LastFamilyScreen && Current)
	{
		LastFamilyScreen = ScreenNumber;
		if (DinkPerf::FixesEnabled()) QueueNeighbourScreens(DinkLayout::MapPixelToUnreal(Current->Corners, 300.0, 200.0), ScreenNumber);
		else
		{
			ApplyNeighbourFamilies(DinkLayout::MapPixelToUnreal(Current->Corners, 300.0, 200.0));
			FindBurnables();
			if (!bGrassSourcesStale) GatherGrassClears();   // the screens dressed just now bring their low props
		}
	}
	if (!bSceneryPreloaded) DrainNeighbourScreens();
	if (Now >= NextBurnCheck)
	{
		NextBurnCheck = Now + 0.1;
		if (!Burnables.IsEmpty()) UpdateBurnables();
	}
	if (Now >= NextStateCheck)
	{
		NextStateCheck = Now + 0.5;
		UpdateStateSwaps();
	}
	if (bGrassSourcesStale && (bSceneryPreloaded || Now > 3.0))
	{
		// after the art layers have run (authored meshes, swaps): what the carpet grows along and wears around
		bGrassSourcesStale = false;
		TintMeadowGround();
		if (bSceneryPreloaded) IndexGrassCover();
		GatherGrassSources();
		GatherGrassClears();
		ClearGrass();
	}
	if (bClearsDirty && !bGrassSourcesStale)
	{
		// a gore decal came or went (corpse pool, hit blood): new clearings rebuild the cells they touch
		bClearsDirty = false;
		GatherGrassClears();
	}
	const bool bIndoor = Physical && Physical->bIndoor;
	// Rooms may have several doors. Warm the nearest usable exit, including
	// changes to a sprite warp's prop or destination since the map loaded.
	const FVector* Exit = nullptr;
	if (bIndoor && Grey)
		if (const auto* Doors = OutdoorExits.Find(Physical->ScreenNumber))
		{
			const FVector From = Pawn ? Pawn->GetActorLocation() : Camera;
			double Best = MAX_dbl;
			for (const auto& Door : *Doors)
			{
				const auto* Warp = Door.Get();
				if (!Warp || !Warp->bTriggerEnabled || !Grey->IsSpriteWarpOn(Warp->WarpId)) continue;
				const double D = FVector::DistSquared2D(From, Warp->GetComponentLocation());
				if (D >= Best) continue;
				const auto* Destination = Grey->FindScreen(Warp->DestScreen);
				if (!Destination || Destination->bIndoor) continue;
				Best = D;
				Exit = &Warp->DestLocation;
			}
		}
	if (Exit) IStreamingManager::Get().AddViewLocation(*Exit);
	else if (Focus != Camera) IStreamingManager::Get().AddViewLocation(Focus);
	const float Density = !bSceneryPreloaded && bIndoor && !Exit ? 0.f : GrassDensityPerM2 * FMath::Max(CVarDinkGrassDensity.GetValueOnGameThread(), 0.f);
	// Use actual world velocity, including backwards motion. Camera cuts and door
	// destinations have no useful velocity and should warm in every direction.
	const bool bFollowing = !Exit && Pawn && PC->GetViewTarget() == Pawn && Focus == Camera;
	const FVector2D Travel = bFollowing ? FVector2D(Pawn->GetVelocity()) : FVector2D::ZeroVector;
	// Request textures on the path before those cells reach the camera.
	// Secondary views expire each frame. Turns and stops leave no stale requests.
	if (bSceneryPreloaded && !bIndoor && Travel.SizeSquared() > 100.)
		IStreamingManager::Get().AddViewLocation(Camera + FVector(FDinkGrassWindow::Lead(Travel, GrassCellCm), 0.));
	const FVector2D Forward = Exit ? FVector2D::ZeroVector : FVector2D(PC->PlayerCameraManager->GetCameraRotation().Vector());
	// Physical and scripted screen changes can land on different frames.
	// Reserve both for gameplay, but never postpone a missing visible cell.
	const int32 PhysicalScreen = Physical ? Physical->ScreenNumber : INDEX_NONE;
	const bool bCrossing = bSceneryPreloaded && !bIndoor && Pawn && PC->GetViewTarget() == Pawn &&
		(ScreenNumber != LastGrassScreen || PhysicalScreen != LastGrassPhysical);
	LastGrassScreen = ScreenNumber;
	LastGrassPhysical = PhysicalScreen;
	UpdateGrass(Exit ? *Exit : Focus, Forward, Travel, Density, Exit != nullptr, bCrossing, bIndoor && !Exit);
	if (bPreloading && Exit) WarmOutdoorView(*Exit);
}
