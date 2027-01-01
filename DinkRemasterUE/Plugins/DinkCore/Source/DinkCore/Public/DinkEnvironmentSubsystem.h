#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinkLayout.h"
#include "DinkGrassWindow.h"
#include "DinkEnvironmentSubsystem.generated.h"

class ADinkScreenVolume;
class ADinkPlaceholderActor;
class UPointLightComponent;
class UPostProcessComponent;
class UMeshComponent;
class USceneComponent;
class UStaticMeshComponent;
class UStaticMesh;

/** Visible timber span, in centimetres along local +X from the shore pivot.
 *  This is the drawn floor for feet and camera only. Collision stays on the map. */
struct FDinkDeckProfile
{
	double Length = 0., HalfWidth = 0., Base = 0., Rise = 0., Run = 0.;

	bool Sample(const FVector2D& Local, float& OutZ) const
	{
		if (Length <= 0. || HalfWidth <= 0. || Run <= 0. ||
			Local.X < -0.5 || Local.X > Length + 0.5 || FMath::Abs(Local.Y) > HalfWidth) return false;
		OutZ = float(Base + Rise * FMath::Clamp(Local.X / Run, 0., 1.));
		return true;
	}
};

// Only for rigid accents which have no shader distance controls. The component
// array below owns the instances. Restore from these transforms on every turn.
struct FDinkRigidDetail
{
	int32 ComponentIndex = INDEX_NONE;
	TArray<FTransform> Original;
	TArray<float> AppliedScale;
};

/** One batch of up to four planting cells, with one component per mesh. */
USTRUCT()
struct FDinkGrassCell
{
	GENERATED_BODY()
	UPROPERTY(Transient)
	TArray<TObjectPtr<class UInstancedStaticMeshComponent>> Components;
	TArray<FDinkRigidDetail> RigidDetails;
	int32 DetailInstances[4] = {};
	double RetainUntil = 0.;
	bool bCastsShadow = false;
};

/** Look of one kind of indoor screen (environment.json `indoor.interior` / `indoor.dungeon`). */
struct FDinkIndoorLook
{
	float ExposureEV = 0.f;                 // fixed exposure while inside (the interior post-process component)
	float AmbientIntensity = 0.f;           // unshadowed cool fill, one per screen
	FLinearColor AmbientColour = FLinearColor(0.55f, 0.65f, 1.f);
	int32 LampsPerScreen = 0;               // warm shadowed lights without a sprite source (ceiling lamps / wall torches)
	float LampIntensity = 0.f, LampRadiusCm = 900.f, LampHeightCm = 240.f;
	FLinearColor LampColour = FLinearColor(1.f, 0.62f, 0.32f);
	bool bLampsAtWalls = false;             // dungeon: lamps stand off the wall placements instead of hanging in a row
	float FogDensity = 0.f;                 // local fog volume over the interior, 0 = none
	// round 6: an even, unshadowed fill (no inverse-square falloff) so wall tops and furniture read; a visible ceiling
	float FillIntensity = 0.f;
	FLinearColor FillColour = FLinearColor(1.f, 0.9f, 0.78f);
	float CeilingCm = 0.f;                  // 0 = no visible ceiling
	FString CeilingMaterial;                // tiled on one-sided planes facing down (ceiling_tile_cm each)
	FString CeilingWallClass;               // original wall class prefix
	TSet<int32> CeilingScreens;             // additional rooms assembled from several wall modules
	TMap<int32, TArray<FVector2D>> LanternPositions; // authored map pixels under a cave ceiling
	TMap<int32, TArray<FVector2D>> LavaPositions; // pools of reflected light on the lava side of a path
	float LavaIntensity = 0.f;
	float LavaRadiusCm = 900.f;
	float LavaRoofCm = 0.f;
	FLinearColor LavaColour = FLinearColor(1.f, 0.19f, 0.035f);
	// round 7: a lamp is a capped lantern or a torch below the ceiling. With ceiling_lamp_light false the ceiling planes
	// sit on lighting channel 1, which only the even fill lights, so no inverse-square disc burns in over the flame
	bool bCeilingLampLight = true;
	float LampSourceCm = 6.f;               // source radius of the shadowed lamps and fires (larger = softer shadow edges)
	// 23 Dec 2026, "dress": finishes the rooms whose walls are this look's kit (presentation only, nothing has collision)
	TMap<FName, TArray<FString>> WallHeads; // wall mesh name -> meshes that stand on it with its transform (up to the ceiling)
	TArray<FString> OuterWalls;             // 2.5 m wall modules along interior edges with no neighbouring screen (rooms without room_edges)
	float OuterOutCm = 60.f;                // their centre line beyond the screen edge
	float DressCeilingCm = 0.f;             // ceiling height of a room with wall heads (0 = CeilingCm)
	TArray<FString> Beams, Joists;          // ceiling timbers: 5 m along +X, top face on z = 0
	float BeamSpacingCm = 0.f, JoistSpacingCm = 0.f, BeamScale = 1.f, JoistScale = 1.f, BeamDropCm = 0.f;
	bool bBeamLampLight = false;            // true = the timbers (and a dressed ceiling) take the lamps' light too
	TArray<FString> Rubble;                 // low heaps against the foot of a share of the wall modules
	int32 RubbleShare = 0;                  // one module in this many, 0 = none
	float DressFogDensity = -1.f;           // fog of a room with wall heads (below 0 = FogDensity)
	FString FloorMaterial;                  // drawn on the floor of the dressed screens that have no room_edges row
	TSet<int32> DressSkipScreens;
	// 30 Dec 2026, "furnish": what hangs on the plaster walls of a lived-in room, daylight windows and a rug. Placed on the
	// wall kit's own bays, clear of the room's furniture and doorways; the same room gets the same pieces every time.
	struct FWallPiece { FString Mesh; float Width = 100.f, Bottom = 100.f, Top = 220.f, Depth = 22.f; int32 Limit = 1; };
	TArray<FWallPiece> Windows, WallPieces;
	struct FRug { FString Mesh; FVector2D Size = FVector2D(200.f, 140.f); };
	TArray<FRug> Rugs;
	int32 WindowsPerRoom = 0, PiecesPerRoom = 0;
	TSet<int32> BareScreens;                // barns, cells and empty rooms: windows only
	TSet<int32> WindowlessScreens;
	float WindowLight = 0.f;                // candelas of the daylight that falls in through each window
	FLinearColor WindowColour = FLinearColor(0.72f, 0.85f, 1.f);
};

/** A scripted placement whose look follows its DinkC sprite state (burnable pines). */
USTRUCT()
struct FDinkBurnable
{
	GENERATED_BODY()
	UPROPERTY(Transient)
	TWeakObjectPtr<ADinkPlaceholderActor> Actor;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> Before;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> After;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> Entrance;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialBillboardComponent> Flames;
	int32 State = -1; // 0 standing, 1 burning, 2 passage, 3 hidden by another layer
};

/**
 * Presentation-only environment helpers of the photoreal pass. Nothing here has collision, input or
 * gameplay state, and nothing is created when the process cannot render (headless tests, probe).
 *
 *  - Backdrop: the importer's `Env:Backdrop` actor (far terrain skirt and hill ring)
 *    follow the camera in X/Y so no view ever sees the edge of the playable grid.
 *  - Interior exposure: on indoor screens an unbound post-process component (priority above the
 *    authored `ArtExposure` volumes, which stay untouched) opens the exposure and lifts shadows.
 *  - Grass carpet: instanced patches in 8 m world cells around the camera on ground the terrain mask
 *    marks as meadow (on authored screens: where a downward trace lands on a meadow-material mesh),
 *    thinned out by the material towards the far distance. Meshes and densities come from
 *    Content/Dink/Data/Environment/environment.json; coverage from layer_cover.json.
 *  - Static scenery and family art across the loaded map (nearby screens only with dink.PreloadScenery=0).
 *  - Indoor set: while the player is on an indoor screen that no art manifest dresses, a hidden shadow-casting
 *    ceiling and wall shell over the whole interior (sun and sky stay out), black one-sided backdrop planes facing
 *    inward (no hills or neighbours in view; the camera looks through them from outside), warm shadowed lights at
 *    fire sprites, lamps or wall torches, a dim cool fill, a fixed exposure and, in dungeons, slight local fog.
 *    Built on entering, destroyed on leaving; nothing of it has collision. `dink.IndoorEnv 0` turns it off.
 *  - The three secret pines follow the script sprite. Sequence 20 burns the trunk, then 89/10
 *    reveals a timber passage. On re-entry the original pine can be lit again. No collision changes.
 *  - Ground colour: the mean terrain colour under a point (ground_colour.json), for trunk feet.
 *  - Forest: trees on the unwalkable forest-canopy tiles of the screens in view (ground_classes.json `trees`).
 *
 * Console variables: dink.GrassDensity (multiplier, 0 = off), dink.InteriorExposure (0/1),
 * dink.InteriorExposureBias, dink.Backdrop (0/1), dink.Wind (foliage wind strength).
 */
UCLASS()
class DINKCORE_API UDinkEnvironmentSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	/** Whether the indoor light may swap this sprite card's material for its lit copy; not the card of a smashed fitted barrel. */
	static bool MayRelightCard(const UMeshComponent& Card);
	virtual void OnWorldBeginPlay(UWorld& World) override;
	virtual void Tick(float DeltaTime) override;
	virtual void Deinitialize() override;
	virtual TStatId GetStatId() const override;

	/** Drawn ground for the character over a visible, script-controlled bridge. */
	bool DeckHeight(const FVector2D& WorldXY, float& OutZ) const;

	bool IsOpenAirRoom(int32 Screen) const { return OpenAirRooms.Contains(Screen); }

	/** Shore water for a screen without a water fill. Null for a missing or pre-shoreline mask. */
	UMaterialInterface* CreateTileWater(int32 ScreenNumber);

	/** Number of grass instances currently spawned (review/debug). */
	int32 GetGrassInstanceCount() const;
	/** Draw-distance cells left after this frame's work, excluding indoor prefetch. */
	int32 PendingGrassCells() const { return GrassPending; }
	int32 OuterDetailInstances() const { return OuterDetails; }
	int32 AheadDetailInstances() const { return AheadDetails; }
	int32 FarDetailInstances() const { return FarDetails; }
	int32 GrassBuiltInRange() const { return BuiltInRange; }
	int32 HorizonDetailInstances() const { return HorizonDetails; }
	int32 TrailDetailInstances() const { return TrailDetails; }
	int32 LongDetailInstances() const { return LongDetails; }
	int32 DistantDetailInstances() const { return DistantDetails; }
	int32 PathDetailInstances() const { return PathDetails; }
	int32 ExtendedPathInstances() const { return ExtendedPath; }
	int32 ResidentGrassBatches() const { return GrassCells.Num(); }
	/** Same centre (map pixels), yaw and width used to draw this room's threshold. */
	const FLinearColor* RoomPortal(int32 ScreenNumber) const
	{
		const FRoomEdge* Edge = RoomEdges.Find(ScreenNumber);
		return Edge && !Edge->bEmpty && Edge->Portal.A > 0.f ? &Edge->Portal : nullptr;
	}
	/** The faces of this room's drawn walls in map pixels, its main part and its wing; none without a drawn edge inside the screen. */
	TArray<FIntRect> DrawnRoom(int32 ScreenNumber) const
	{
		TArray<FIntRect> Parts;
		const FRoomEdge* Edge = RoomEdges.Find(ScreenNumber);
		if (!Edge || Edge->bEmpty) return Parts;
		for (const FLinearColor& P : { Edge->Room, Edge->Wing })
		{
			const FIntRect R(FMath::CeilToInt32(P.R), FMath::CeilToInt32(P.G), FMath::FloorToInt32(P.B), FMath::FloorToInt32(P.A));
			if (R.Width() > 0 && R.Height() > 0 && (R.Min.X > 0 || R.Min.Y > 0 || R.Max.X < 600 || R.Max.Y < 400)) Parts.Add(R);
		}
		return Parts;
	}
	bool IsSceneryPreloaded() const { return bSceneryPreloaded; }

	/** Mean terrain base colour (linear) under a world point, from ground_colour.json. False off the terrain grid, on indoor screens and when the process cannot render. */
	bool GroundColourAt(const FVector2D& WorldXY, FLinearColor& Out);

private:
	struct FScreenInfo
	{
		int32 Number = 0;
		FDinkScreenCorners Corners;
		FDinkGrassProjection GrassProjection;
		FVector Centre = FVector::ZeroVector;
		bool bIndoor = false;
		bool bDungeon = false;
		FName InteriorId;
	};

	void LoadConfig();
	void LoadShoreDressing();
	struct FShorePoint { FVector2D At; int32 Screen, Kind; uint32 Hash; };
	TMap<FIntPoint, TArray<FShorePoint>> ShorePoints;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> ShoreMeshes;
	void UpdateGrass(const FVector& Camera, FVector2D Forward, FVector2D Travel, float Density, bool bPreparingExit, bool bCrossing, bool bSuspend);
	FDinkGrassReturn GrassReturn;
	int32 HorizonDetails = 0, TrailDetails = 0, LongDetails = 0, DistantDetails = 0, PathDetails = 0, ExtendedPath = 0;
	int32 GrassPending = 0, OuterDetails = 0, AheadDetails = 0, FarDetails = 0, BuiltInRange = 0;
	int32 LastGrassScreen = INDEX_NONE, LastGrassPhysical = INDEX_NONE;
	friend struct FDinkGrassSampler;
	friend struct FDinkGrassStream;
	TSharedPtr<struct FDinkGrassStream> GrassStream;
	void RegisterGrass(FIntPoint Origin, const struct FDinkGrassWork& Work, const FVector2D& Eye);
	void ClearGrass();
	bool IsScreenDressed(int32 ScreenNumber) const;
	bool UsesAuthoredGrass(int32 ScreenNumber) const;
	bool TraceAuthoredGrass(const FVector2D& WorldXY, float& OutZ) const;
	void ApplyNeighbourFamilies(const FVector& Around);
	void PreloadScenery();
	void GatherScreens(UWorld& World);
	void LoadGroundColour();
	void UpdateIndoor(const ADinkScreenVolume* Current, float DeltaTime);
	void BuildIndoor(const ADinkScreenVolume& Current);
	void ClearIndoor();
	void FindBurnables();
	void UpdateBurnables();

	bool bActive = false;
	bool bSceneryPreloaded = false;
	TArray<FScreenInfo> Screens;
	TArray<FBox2D> ScreenBounds;
	TArray<TWeakObjectPtr<AActor>> Backdrops;
	TWeakObjectPtr<class UProceduralMeshComponent> DarklandsRange;
	TArray<TWeakObjectPtr<class UProceduralMeshComponent>> OpenSea;
	FBox2D DarklandsBounds = FBox2D(ForceInit);

	UPROPERTY(Transient)
	TObjectPtr<AActor> Holder;
	UPROPERTY(Transient)
	TObjectPtr<UPostProcessComponent> InteriorExposure;
	/** Exposure compensation for outdoor snow and shaded pine stands. Visual only. */
	UPROPERTY(Transient)
	TObjectPtr<UPostProcessComponent> OutdoorExposure;
	float CanopyShade = 0.f; // 0 in the open, 1 under a closed canopy; eased
	TMap<int32, float> SnowShare;           // outdoor screen -> share of its 96 tiles that are snow or ice (ground_classes.json), from min_share up
	float SnowBiasEV = 0.8f, SnowFullShare = 0.6f, SnowMinShare = 0.25f;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> GrassMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> AccentMeshes;
	UPROPERTY(Transient)
	TMap<TObjectPtr<class UMaterialInterface>, TObjectPtr<UMaterialInterface>> ScatterMaterials;
	UPROPERTY(Transient)
	TMap<TObjectPtr<UMaterialInterface>, TObjectPtr<UMaterialInterface>> DetailMaterials;
	UPROPERTY(Transient)
	TMap<FIntPoint, FDinkGrassCell> GrassCells;
	TMap<int32, TArray<TWeakObjectPtr<class UDinkWarpComponent>>> OutdoorExits;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialParameterCollection> WindCollection;
	float LastWind = -1.f;

	// grass carpet config (environment.json)
	float GrassDensityPerM2 = 0.f;      // carpet meshes per square metre
	float AccentDensityPerM2 = 0.f;     // taller clumps, weeds, flowers
	float GrassMinCover = 0.55f;
	float GrassScaleMin = 0.6f, GrassScaleMax = 1.3f;
	float GrassFarCm = 3800.f, GrassCellCm = 800.f, GrassShadowCm = 800.f;
	int32 CoverW = 0, CoverH = 0;
	TMap<int32, TArray<uint8>> Cover;
	TMap<int32, TArray<uint8>> WoodlandCover;
	TSet<FIntPoint> WoodlandCells;
	FDinkGrassCoverIndex GrassCover;
	void IndexGrassCover();
	float DetailRangeCm() const { return GrassFarCm + (bSceneryPreloaded ? 2.f : 1.f) * GrassCellCm; }
	float ForestFloorDensity = 0.f;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> FernMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> HerbMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> MushroomMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> LitterMeshes;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialInstanceDynamic> PineNeedles;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> Cattails;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> Lupines;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> Bracken;
	TSet<int32> FlowerKinds;
	float LastGrassDensity = -1.f;
	int32 LastFamilyScreen = -1;
	TSet<int32> DressedScreens;
	TArray<TWeakObjectPtr<class UStaticMeshComponent>> BareGround;
	double NextDressedCheck = 0.0;
	float GrassLeanDeg = 0.f;
	float GrassHeightMin = 1.f, GrassHeightMax = 1.f;
	float GrassFieldVariation = 0.f;                    // 0..1: how far world noise and path wear vary the carpet's height and density

	// ground colour grid (ground_colour.json), loaded on first use
	bool bGroundLoaded = false;
	int32 GroundW = 0, GroundH = 0;
	TMap<int32, TArray<uint8>> GroundColour;

	// Wall axes and landing in map pixels. Only the draw surface changes.
	struct FRoomEdge
	{
		FLinearColor Room, Wing, Door, Portal;
		bool bStone = false, bEmpty = false, bCarved = false;
		const TCHAR* FloorPath() const;
		const TCHAR* ThresholdPath() const;
	};
	TMap<int32, FRoomEdge> RoomEdges;
	// Keep the shared room kits resident across indoor set teardown and GC.
	UPROPERTY(Transient)
	TArray<TObjectPtr<UObject>> RoomAssets;
	void PreloadRoomAssets();
	void DressRoomEdge(const FScreenInfo& Screen, const FRoomEdge& Edge);
	/** Windows, wall pieces and a rug for one plaster room; Place(mesh, transform, shadow, lamps) adds a piece, OutDaylight gets each window's foot and inward normal. */
	void FurnishRoom(const FScreenInfo& Screen, const FRoomEdge& Edge, const FDinkIndoorLook& Look,
		TFunctionRef<void(const FString&, const FTransform&, bool, bool)> Place, TArray<TPair<FVector, FVector>>& OutDaylight) const;
	TArray<TWeakObjectPtr<ADinkScreenVolume>> RoomWallRestore;
	TArray<TPair<TWeakObjectPtr<UStaticMeshComponent>, TWeakObjectPtr<UMaterialInterface>>> RoomFloorRestore;
	// indoor set
	UPROPERTY(Transient)
	TObjectPtr<AActor> IndoorSet;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UPointLightComponent>> IndoorFireLights;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialInterface> IndoorBlack;
	TArray<float> IndoorFireBase;
	int32 IndoorScreen = -1;
	bool bIndoorDungeon = false;
	// wall heads stand on family art: the set is rebuilt once when more screens of the interior have been dressed
	int32 IndoorDressedScreens = 0;
	float IndoorDressCheck = 0.f;
	TArray<int32> IndoorSameScreens;
	TSet<int32> IndoorSkipScreens;
	TSet<int32> OpenAirRooms;
	float IndoorCeilingCm = 340.f, IndoorMarginCm = 120.f, IndoorBackdropCm = 2600.f;
	FDinkIndoorLook InteriorLook, DungeonLook;
	float FireIntensity = 0.f, FireRadiusCm = 900.f;
	FLinearColor FireColour = FLinearColor(1.f, 0.5f, 0.2f);
	TSet<FName> FireClasses;

	// burnable pines
	UPROPERTY(Transient)
	TArray<FDinkBurnable> Burnables;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> BurnBeforeMesh;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> BurnAfterMesh;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> BurnEntranceMesh;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> BurnFire;
	TSet<FName> BurnScripts;
	FName BurnClass;
	int32 BurnSequence = 20;
	bool bBurnShowCard = false;
	double NextBurnCheck = 0.0;

	// --- grass roles and field structure (round 5) ---
	/** Something the carpet reacts to: rank growth along it (fence, wall, trunk, boulder, pond rim) or wear around it (door, path). */
	struct FGrassSource
	{
		FTransform WorldToLocal = FTransform::Identity;
		FBox LocalBox = FBox(ForceInit);
		FBox2D WorldBounds = FBox2D(ForceInit);   // already grown by the reach
		bool bWear = false;
		bool bShort = false;                      // round 6: short, closed turf along it (walls, fences, path rims), not thinned
		float ReachCm = 150.f;
	};
	/** A town house footprint the carpet stays out of (round 6). */
	struct FGrassBlock
	{
		FTransform WorldToLocal = FTransform::Identity;
		FBox2D LocalRect = FBox2D(ForceInit);
		FBox2D WorldBounds = FBox2D(ForceInit);
	};
	TArray<FGrassBlock> GrassBlocks;
	// The source arrays retain their order. Rebuild the index whenever its array changes.
	TMap<FIntPoint, TArray<int32>> BlocksByCell, SourcesByCell, ClearsByCell;
	float GrassFieldScale = 1.f;            // height scale of the field patch (grass.field_scale): caps the general field's height
	float GrassFieldFootprint = 1.f;        // footprint scale of the field patch (grass.field_footprint): wider than tall keeps the ground covered
	float IndoorCeilingTileCm = 250.f;
	FLinearColor SkyTint = FLinearColor::White;   // environment.json sky.tint: colour of the sky light (warms shade)
	bool bSkyTint = false;
public:
	/** Live sky light colour (review; dink.SkyTint r g b). */
	void SetSkyTint(const FLinearColor& Colour);
	/** Component tag of a gore decal (corpse pool, hit blood, Dink's death pool) that opens the grass carpet over its footprint, as a
	 *  placed ground decal does; the 1997 picture shows the blood on the ground, not under the grass. */
	static const FName GrassClearTag;
	/** Tags Decal with GrassClearTag and has the clearings gathered again on the next tick (null-safe). */
	static void OpenGrassUnder(class UDecalComponent* Decal);
	/** A tagged decal appeared or went: the clearings are gathered again on the next tick. */
	void NoteGroundDecalsChanged() { bClearsDirty = true; }
	/** The clearings now in force (tests). */
	int32 NumGrassClears() const { return GrassClears.Num(); }
	/** Gathers the clearings now (tests). */
	void GatherGrassClearsNow() { GatherGrassClears(); }
private:
	bool bClearsDirty = false;
	// --- round 7: clearings round low family props, authored props and ground decals; feathered carpet edge ---
	struct FGrassClear
	{
		FTransform WorldToLocal = FTransform::Identity;
		FBox LocalBox = FBox(ForceInit);
		FBox2D WorldBounds = FBox2D(ForceInit);   // already grown by the reach
		float ReachCm = 40.f;
		bool bPool = false;                       // a gore pool: LocalBox holds a ragged ellipse, not a sheet
		float PoolPhase = 0.f;                    // so two pools do not share an outline
	};
	/** The outline of a pool's clearing at an angle: 1 on average, 1 +- PoolRag at most. */
	static constexpr float PoolRag = 0.2f;
	static float PoolOutline(float Angle, float Phase);
	// Static town props share a batch with buildings. Store only the low
	// instances that need the same soft grass rim as loose family props.
	TArray<TPair<FTransform, FBox>> TownGrassProps;
	TArray<FGrassClear> GrassClears;
	TMap<uint64, FBox2D> GrassClearBounds;
	float ClearMaxHeightCm = 110.f;         // grass.clear_max_height_cm: things taller than this stand in the grass (0 = no clearings)
	float ClearMaxSpanCm = 320.f;           // grass.clear_max_span_cm: longer things (fence runs, walls) are not props
	float ClearReachCm = 40.f;              // grass.clear_reach_cm: soft rim round the footprint of the lowest things
	float EdgeFeather = 1.f;                // grass.edge_feather 0..1: the carpet thins and shortens toward the end of the meadow mask
	// --- round 7: the meadow layer under the carpet is multiplied toward the grass colour (grass.ground_tint), on the
	// greybox grounds, authored meadow meshes and the backdrop, through dynamic instances (Tint<slot> of M_Env_Terrain) ---
	FLinearColor GroundTint = FLinearColor::White;
	bool bGroundTint = false, bGroundTinted = false;
	FString GrassLayer = TEXT("MeadowTurf");
	void TintMeadowGround();
	void GatherGrassClears();
	float CoverAt(const TArray<uint8>& Mask, double MapX, double MapY) const;
	float RankEdgeShare = 0.35f;            // share of the taller rank growth kept along walls and fences (grass.rank_edge_share); trunks and pond rims keep all
	float ShortReachCm = 150.f;             // short turf within this of walls, fences, paths and doors (grass.short_reach_cm)
	void GatherGrassSources();
	float MaskCoverAt(const FVector2D& WorldXY, bool bWoodland = false) const;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> GrassShortMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> GrassDryMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> GrassRankMeshes;
	TArray<FGrassSource> GrassSources;
	bool bGrassSourcesStale = true;
	float RankDensityPerM2 = 2.5f, RankReachCm = 130.f, WearReachCm = 260.f, DryShare = 0.12f, AccentCluster = 0.6f;

	// --- indoor: lit sprite cards, flames and light props ---
	struct FDinkLightProp
	{
		TObjectPtr<UStaticMesh> Mesh;
		FVector SocketCm = FVector::ZeroVector;   // flame point in Unreal mesh space
		TMap<FString, FVector2D> WallOffsets;    // select an adjacent module at a crossing or a shared span
		TMap<FName, TArray<FVector>> WallSeats;   // mesh -> local x, y (cm) and outward yaw (degrees)
		float MountCm = 0.f;                      // pivot height above the floor
		FVector2D FlameCm = FVector2D(12.0, 26.0);  // flame card width, height
	};
	void SpawnFlame(const FVector& At, const FVector2D& SizeCm, bool bWallTorch = false);
	void RelightIndoorCards(const TSet<int32>& ScreenNumbers);
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialInterface> LitCardMaterial;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialInterface> FlameMaterial;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialInterface> TorchFlameMaterial;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> LightPropMeshes;   // keeps the meshes of the prop table alive
	TMap<FName, FDinkLightProp> LightProps;            // wall_torch, hanging_lantern, brazier, candle
	TArray<TPair<TWeakObjectPtr<class UMeshComponent>, TWeakObjectPtr<class UMaterialInterface>>> IndoorCardRestore;
	TArray<TWeakObjectPtr<class UMeshComponent>> IndoorFollowed;                     // animated or scripted cards, relit frame by frame
	UPROPERTY(Transient)
	TMap<TObjectPtr<class UMaterialInterface>, TObjectPtr<class UMaterialInterface>> IndoorLitBySource;   // unlit sprite frame -> its lit copy
	UPROPERTY(Transient)
	TMap<TObjectPtr<class UMaterialInterface>, TObjectPtr<class UMaterialInterface>> IndoorLitSource;     // lit copy -> the frame it stands for

	// --- state swaps: a swapped-in mesh that follows a screen's &vision (the burnt cottage), read-only ---
	// Additional surfaces follow the swapped visual without replacing its gameplay body.
	struct FDinkStateDetail
	{
		TObjectPtr<UStaticMesh> Mesh;
		FTransform Relative;
		UStaticMeshComponent* Place(USceneComponent* Parent) const;
	};
	TArray<FDinkStateDetail> CottageDebris;
	void DressCottageFire(UWorld* World, const FVector& Centre);
	struct FDinkStateSwap
	{
		int32 Screen = 0, Vision = 0;
		FString FromName;
		TObjectPtr<UStaticMesh> From, To;
		TSet<FName> HideClasses;
		TArray<FDinkStateDetail> Details;
		TArray<TWeakObjectPtr<class UStaticMeshComponent>> ActiveDetails;
		int32 State = -1;
	};
	void UpdateStateSwaps();
	TArray<FDinkStateSwap> StateSwaps;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> StateSwapMeshes;
	double NextStateCheck = 0.0;

	// --- town houses: kit modules assembled per screen by Scripts/assemble_town_houses.py (visual only) ---
	struct FDinkTownModule
	{
		FString Mesh;
		bool bFittedToTerrain = false;
		bool bClearGrass = false;
		// Optional convex pieces in local cm for concave or open wall modules.
		TArray<TArray<FVector2D>> PlayerHullsCm;
		FVector2D Px = FVector2D::ZeroVector;
		FVector OffsetCm = FVector::ZeroVector;
		float Yaw = 0.f;
		FVector Scale = FVector::OneVector;
	};
	// Story variants are batches owned by a single vision-gated placement.
	struct FDinkTownVariant
	{
		int32 Vision = 0;
		FDinkDeckProfile Deck;
		TArray<FDinkTownModule> Modules;
	};
	struct FVisibleDeck
	{
		TWeakObjectPtr<AActor> Owner;
		FDinkDeckProfile Profile;
		FTransform WorldToLocal;
		FBox2D Bounds = FBox2D(ForceInit);
		float Z = 0.f;
	};
	TArray<FVisibleDeck> Decks;
	struct FDinkTownScreen
	{
		TMap<FString, FDinkTownVariant> Variants;
		TArray<FDinkTownModule> Modules;
		TSet<FString> Hide;
		struct FFootprint { FVector2D Px = FVector2D::ZeroVector; float Yaw = 0.f; FBox2D RectCm = FBox2D(ForceInit); };
		TArray<FFootprint> Footprints;
	};
	void LoadTownHouses();
	void LoadTownHouseFile(const TCHAR* ContentRelativePath);
	void ApplyTownHouses(int32 ScreenNumber, const FDinkScreenCorners& Corners);

	// --- forest (13 Nov 2026, visual only): the 1997 tiles paint a closed pine forest where nobody can walk and the
	// terrain layer under it is bare leaf litter. Trees of environment.json `forest` stand on the points
	// ground_classes.json lists per screen (`trees`: map x, map y, 1 on the forest's edge; written by the world
	// export, never on ground a player can reach). No collision; `dink.Forest 0` turns it off. ---
	struct FDinkForestTree { FVector2D Px = FVector2D::ZeroVector; bool bEdge = false; };
	void LoadForest();
	void ApplyForest(int32 ScreenNumber, const FDinkScreenCorners& Corners);
	TMap<int32, TArray<FDinkForestTree>> ForestTrees;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> ForestMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> ForestUnderMeshes;
	float ForestInteriorFill = 0.55f, ForestScaleMin = 0.85f, ForestScaleMax = 1.2f, ForestUnderShare = 0.4f, ForestCullCm = 26000.f;
	TSet<int32> ForestApplied;
	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> ForestActors;

	// --- relief and water tiles (13 Nov 2026, visual only, no collision): rock of environment.json `relief` on the
	// cliff-face, rock-mass and cave-wall points of ground_classes.json `relief` where nobody can stand (dink.Relief:
	// 0 off, 1 tier 1 = the 1997 hardness blocks the disc, 2 also enclosed pockets), and a water sheet over the
	// `water_tiles` of screens whose collision has no water fill (dink.WaterTiles). ---
	struct FDinkReliefRock { FVector2D Px = FVector2D::ZeroVector; float ClearPx = 0.f; int32 Tier = 1; bool bGranite = false; };
	void ApplyRelief(int32 ScreenNumber, const FDinkScreenCorners& Corners);
	/** Whether the walker collision blocks the centre and a ring of RadiusCm round it (relief rock fitting). */
	bool ReliefDiscBlocked(const FVector& Centre, double RadiusCm) const;
	/** The greybox screen actor that holds a screen's walker collision (cached; null until its level is loaded). */
	const class ADinkGreyboxScreen* FindGreyboxScreen(int32 ScreenNumber);
	TMap<int32, TWeakObjectPtr<class ADinkGreyboxScreen>> GreyboxScreens;
	double GreyboxScreensScan = -10.0;
	TMap<int32, TArray<FDinkReliefRock>> ReliefRocks;
	TMap<int32, TArray<FBox2D>> WaterTileRects;
	TMap<int32, TArray<float>> WaterTileSea; // ground_classes.json `water_sea_patch` (or `water_sea` nine times): the sea weight (0 pond .. 1 sea) at the sheet's corners, edge middles and centre
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> ReliefMeshes;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMesh>> GraniteMeshes;
	// Each fitted surface is baked around the relief grid and has no flat-map counterpart.
	TArray<TWeakObjectPtr<class UInstancedStaticMeshComponent>> FittedSurfaces;
	bool bShowFittedSurfaces = true;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> WaterTileMaterial;
	// environment.json `water_tiles.fallback_material`: the pre-water-banks rectangle sheets, drawn (with a warning) when a
	// screen's terrain mask is missing or carries no shoreline alpha (a world generated before the water banks)
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> WaterTileFallbackMaterial;
	float ReliefFill = 0.95f, ReliefSink = 0.12f, ReliefCullCm = 26000.f, WaterTileHeightCm = 3.f, WaterTileFallbackHeightCm = 9.f;
	TSet<int32> ReliefApplied;
	// Player-only blockers along the drawn waterline (ground_classes.json `water_block`, map-pixel rects): the world export
	// draws the water past the 1997 outline (natural shorelines) and blocks that band for the player only
	// (DinkPlayerBlock), so Dink stops where the water is drawn. NPCs, creatures, missiles and the 1997 hardness are unchanged.
	void ApplyWaterBlockers(int32 ScreenNumber, const FDinkScreenCorners& Corners);
	TMap<int32, TArray<FBox2D>> WaterBlockRects;
	TSet<int32> WaterBlockApplied;

	// --- ground decals for sprite classes (round 6, environment.json `decals`): blood splats, burn holes. Visual only:
	// the placement's card is hidden and a deferred decal lies at its ground point, attached to the placement actor (or, for
	// a background placement drawn as an instance, to the screen's greybox actor).
	struct FDinkDecalClass
	{
		TArray<TObjectPtr<class UMaterialInterface>> Materials;
		float SizeCm = 100.f;
		/** `pictures`: one decal per 1997 picture frame (key = sequence * 100 + frame), drawn from that very picture (Corpses/Decals).
		 *  Such a decal takes the square of CardDecalSquare (the card's longer side x 1.15, the cell of the atlas) and is not
		 *  turned, so the drops lie where the picture had them and never cover less ground than 1997. */
		TMap<int32, TObjectPtr<class UMaterialInterface>> Pictures;
	};
public:
	/**
	 * Ground square of a sprite-class decal that replaces a placement's card (15 Nov 2026, gore parity): never smaller than
	 * the 1997 picture. The greybox card is a standing quad: pivot in the middle of its bottom edge, world scale = (width m,
	 * 1, height m), local X = the screen's east. Lying on the ground the picture reaches "up" the screen, which is the card's
	 * -Y, so its middle lies (card bottom above the ground + half its height) that way. OutHalfCm = the larger of
	 * MinSideCm / 2 and half the card's longer side times Margin; OutYaw = the card's yaw (the screen's turn).
	 */
	static void CardDecalSquare(const FTransform& CardWorld, double GroundZ, double MinSideCm, double Margin, FVector& OutCentre, double& OutHalfCm, double& OutYaw);
	/**
	 * A ground decal on the landforms (#153): the lift (cm above the flat floor) of a decal whose footprint is HalfNorthCm x
	 * HalfEastCm about Centre on a screen turned by YawDeg = the ground under its centre; its box's half depth =
	 * MinHalfDepthCm plus the largest height difference to the ground under its corners and edge middles (at most 90 cm).
	 * GroundCm gives the ground height above the flat floor at a world point (flat ground: 0 and MinHalfDepthCm).
	 * With OutNormal the decal is to be TILTED onto the slope (seen in the game 23 Nov 2026: projected straight down, the drops of
	 * a splat on a bank were drawn out into streaks): OutNormal is the normal of the plane through the ground at the footprint's
	 * four edge middles (world space, at most MaxTiltDeg from upright) and the half depth is measured from that plane, along it.
	 */
	static void DecalGroundFit(TFunctionRef<double(const FVector2D&)> GroundCm, const FVector& Centre, double HalfNorthCm, double HalfEastCm, double YawDeg, double MinHalfDepthCm, double& OutLiftCm, double& OutHalfDepthCm, FVector* OutNormal = nullptr, double MaxTiltDeg = 50.0);
private:
	void ApplyDecals(int32 ScreenNumber);
	TMap<FName, FDinkDecalClass> DecalClasses;
	UPROPERTY(Transient)
	TArray<TObjectPtr<class UMaterialInterface>> DecalMaterials;
	TSet<int32> DecalScreens;
	TMap<int32, FDinkTownScreen> TownScreens;
	TSet<int32> TownApplied;
	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> TownActors;

	// perf-stutter (dink.Perf.Fixes, DinkEnvironmentNeighbours.cpp): the screens around a newly entered one are dressed
	// nearest first within a per-frame time budget instead of all in the entry frame, and a screen waits (up to
	// 2 s) until the water mask and town meshes it needs have been loaded in the background.
	// perf-2 (A180): a screen is dressed in steps (0 town, 1 forest, 2 relief, 3 water blockers, 4 decals, 5 family placements);
	// Step is where the next call goes on, so one heavy screen spreads over frames
	struct FPendingNeighbour { int32 ScreenIndex = 0; double DistSq = 0.0; double Since = 0.0; int32 Step = 0; };
	void QueueNeighbourScreens(const FVector& Around, int32 CurrentNumber);
	void DrainNeighbourScreens();
	bool IsNeighbourReady(int32 ScreenNumber) const;
	/** Dresses Item's screen from Item.Step on until DeadlineSeconds (FPlatformTime; 0 = to the end). True when finished. */
	bool ApplyNeighbourScreen(const FScreenInfo& Screen, FPendingNeighbour& Item, double DeadlineSeconds);
	void PrefetchTownMeshes();
	TArray<FPendingNeighbour> PendingNeighbours;
	int32 PendingCurrentScreen = -1;
	bool bNeighbourFollowUp = false;
	uint64 NeighbourQueueFrame = 0;   // the frame QueueNeighbourScreens ran in
	TMap<int32, TSharedPtr<struct FStreamableHandle>> MaskPrefetch;
	TSharedPtr<struct FStreamableHandle> TownPrefetch;
	bool bCompileFlushed = false;
	// screen indices whose bounds overlap a 25 m world cell, ascending: point lookups (grass samples, ground colour) test
	// these instead of all 644 screens, in the same order, so the first match is the same
	const TArray<int32>& ScreensNear(const FVector2D& WorldXY) const;
	static constexpr double ScreenGridCm = 2500.;
	mutable TMap<FIntPoint, TArray<int32>> ScreenGrid;
	mutable int32 ScreenGridCount = -1;
	// Resolve each scatter material once, including meshes without an imported twin.
	void PreloadScatterMaterials();
	TMap<const UStaticMesh*, int32> TurfCullDistances;
	void ApplyTravelGpuSettings();
	void WarmOutdoorView(const FVector& Exit);
	TWeakObjectPtr<class USceneCaptureComponent2D> StartupView;
	FName TravelGpuTag;
	void UpdateVegetationTextures();
	struct FVegetationTexture
	{
		TWeakObjectPtr<class UTexture2D> Texture;
		int64 Bytes;
	};
	TArray<FVegetationTexture> SharedTextures;
	bool bIndexedTextures = false;
	int32 LastTexturesReady = -1;
	double NextTextureCheck = 0.;
	UMaterialInterface* ScatterTwin(UMaterialInterface* Authored);
	bool bScatterPreloaded = false;
};
