#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinkLayout.h"
#include "DinkLandforms.generated.h"

class AActor;
class ADinkGreyboxScreen;
class UInstancedStaticMeshComponent;
class UProceduralMeshComponent;
struct FProcMeshTangent;
class UPrimitiveComponent;
class UMaterialInterface;
class UStaticMeshComponent;

/**
 * Landforms (owner direction of 15 Nov 2026: "real shape to the landscape"): a world heightfield made from the 1997 map by
 * Scripts/export_landforms.py (Content/Dink/Data/Environment/landforms.json + landforms.png). Banks slope into the water,
 * open ground undulates gently, rock and forest that nobody reaches rise, chasms drop; interiors, settlements, authored
 * screens and building facades stay flat. Every screen shares its edge heights with its neighbours.
 *
 * A VISUAL height layer only (coordinator decision of 16 Nov 2026): the 1997 simulation (2D positions, hardness, scripted
 * moves, timing, every collision result) is the same with the layer on and off. The ground mesh has no collision at all; the
 * player's capsule keeps walking on the importer's flat floor against the unchanged collision and only his drawn body and the
 * camera rise by the height under him (ADinkGreyboxCharacter). Other actors are drawn on the ground, but every invisible
 * collision primitive they carry (warp boxes, player-only blockers, NPC body shapes, fitted hardness) is held at its flat
 * height (FlatTag); queries between a flat body and lifted visible geometry are made in the lifted frame (GeometryLiftCm).
 */
/**
 * An opening in the drawn ground (A10, VS-08, 25 Nov 2026): a polygon in map pixels of one screen, from
 * Content/Dink/Data/Environment/landform_holes.json (hand-authored rows; doc/remaster/LANDFORM_HOLES.md). BuildScreen leaves out
 * every ground triangle whose middle lies inside it, so art placed below the ground (a crack, the pit, a cave mouth) shows
 * through. The surface the drawn bodies and decor stand on follows the row: inside the polygon it is FloorM when the row gives
 * floor_cm, otherwise the ground's own height (nothing moves). Presentation only, like the whole layer.
 */
struct DINKCORE_API FDinkLandformsHole
{
	FString Id;
	TArray<FVector2D> PolygonPx;
	FBox2D BoundsPx = FBox2D(ForceInit);
	bool bHasFloor = false;
	/** Height (m, above the 1997 floor) of the surface inside the opening when bHasFloor. */
	float FloorM = 0.f;

	bool Contains(double MapX, double MapY) const;
};

struct DINKCORE_API FDinkLandformsScreen
{
	int32 Screen = 0;
	FDinkScreenCorners Corners;
	/** GridW x GridH heights in metres, row-major, at map pixel (i * GridPx, j * GridPx). */
	TArray<float> HeightsM;
	/** Draw-only ledge and drop profile from export_chasms.py. */
	TArray<uint8> Chasm;
	FBox2D BoundsCm = FBox2D(ForceInit);
	FString Flat;
	/** Walkable 1997 water (a ford, shallows) lies below 0 here: Dink's drawn body wades (his capsule stays on the floor). */
	bool bWade = false;
	/** Openings in this screen's drawn ground (landform_holes.json); empty on every screen until art adds rows. */
	TArray<FDinkLandformsHole> Holes;
};

struct DINKCORE_API FDinkLandformsData
{
	int32 GridPx = 10;
	int32 GridW = 61;
	int32 GridH = 41;
	TMap<int32, FDinkLandformsScreen> Screens;

	/** Parses landforms.json and its 16-bit atlas (PNG bytes). */
	bool Load(const FString& Json, const TArray<uint8>& AtlasPng, FString& OutError);
	/** Height (m) at a map pixel of a screen with data (Catmull-Rom on the grid; exact at the vertices); 0 without data.
	 *  Inside an opening with a floor (FDinkLandformsHole::bHasFloor) it is that floor. */
	float HeightMAtPixel(int32 Screen, double MapX, double MapY) const;
	/** The ground's own height (m) at a map pixel, openings ignored (the mesh's vertices). */
	float SurfaceMAtPixel(int32 Screen, double MapX, double MapY) const;
	/** The opening of that screen at a map pixel, or null. */
	const FDinkLandformsHole* HoleAtPixel(int32 Screen, double MapX, double MapY) const;
	/**
	 * Parses landform_holes.json (schema dink-landform-holes/1) onto the loaded screens. A row on a screen without landforms
	 * data is skipped (OutSkipped counts them: such a screen has flat ground sheets, nothing to open). False on a malformed file.
	 */
	bool LoadHoles(const FString& Json, FString& OutError, int32& OutSkipped);
	/** The holes file's total rows on screens with data. */
	int32 NumHoles() const;
};

/** Coarse world lookup shared by the live surface and read-only foliage samples. */
struct DINKCORE_API FDinkLandformsIndex
{
	void Build(const FDinkLandformsData& Data);
	int32 ScreenAt(const FDinkLandformsData& Data, const FVector2D& WorldXY, double& OutMapX, double& OutMapY) const;
private:
	TMap<FIntPoint, TArray<int32>> Cells;
};

namespace DinkLandforms
{
	/** "Dink/Data/Environment/landforms.json" under the project content directory. */
	DINKCORE_API FString DefaultPath();
	/** "Dink/Data/Environment/landform_holes.json" under the project content directory (A10). */
	DINKCORE_API FString HolesPath();
	/**
	 * The ground triangles of a screen's NX x NY vertex grid (Step map pixels apart, row-major), two per cell, without the cells'
	 * triangles whose middle lies in one of the screen's openings. With no openings this is the full grid (BuildScreen).
	 */
	DINKCORE_API void GridTriangles(const TArray<FVector>& Vertices, int32 NX, int32 NY, int32 Step, const FDinkLandformsScreen* Screen,
		TArray<int32>& OutTriangles, int32* OutCut = nullptr);
	/** Drawn terrain only. Both detail levels use the near perimeter, with shared normals even at four-screen corners. */
	DINKCORE_API void BuildSurface(const FDinkLandformsData& Data, const FDinkLandformsScreen& Screen, bool bNear,
		TArray<FVector>& Vertices, TArray<FVector2D>& UVs, TArray<FVector>& Normals, TArray<FProcMeshTangent>& Tangents, TArray<int32>& Triangles);
	/** Keep the triangles in the original grid. A second material draws the disconnected path or sandstone lip. */
	DINKCORE_API void SplitBank(int32 Screen, const TArray<FVector2D>& UVs, TArray<int32>& Ground, TArray<int32>& Bank);
	/** Water uses the same bilinear screen coordinates as the ground and its shore mask. */
	DINKCORE_API void CreateWaterSection(UProceduralMeshComponent& Mesh, int32 Section, const FDinkScreenCorners& Corners,
		const FVector& Pivot, double HeightCm);
	/** Catmull-Rom sample of a W x H grid at grid coordinates (GX, GY), clamped at the rim (exact at the vertices). */
	DINKCORE_API float SampleGrid(const TArray<float>& Grid, int32 W, int32 H, double GX, double GY);
	/**
	 * The landforms ground height (cm) at a world point, or 0 (no subsystem, switched off, no data there). bBelowZero false
	 * clamps fords to 0 (script sprites: NPC and creature bodies keep the 1997 sweeps' floor; only the player wades).
	 */
	DINKCORE_API float HeightCm(const UWorld* World, const FVector2D& WorldXY, bool bBelowZero = true);
	/** The ground mesh is drawn only: no collision on any channel (the simulation and the player's capsule never see it). */
	DINKCORE_API void ConfigureGround(UPrimitiveComponent& Component);
	/** Tag on the ground actors. */
	DINKCORE_API extern const FName Tag;
	/** Tag on an actor whose root stands on the landforms ground (its Z = flat Z + HeightCm(XY, false)). */
	DINKCORE_API extern const FName LiftedTag;
	/** Tag on a collision primitive of a lifted actor that is held at its flat (1997 floor) height. */
	DINKCORE_API extern const FName FlatTag;
	/** True while the layer is drawn in this world. */
	DINKCORE_API bool IsActive(const UWorld* World);
	/** The player's pawn: its capsule is never lifted (only its drawn body, see ADinkGreyboxCharacter). */
	DINKCORE_API bool IsPlayerPawn(const AActor* Actor);
	/** How far the landforms lift this actor's root now (0: player, flat actors, layer off). */
	DINKCORE_API float ActorLiftCm(const AActor* Actor);
	/** Z correction from the scripted position to the eased body's XY. Preserves authored offsets and the flat collision plane. */
	DINKCORE_API float BodyGroundDeltaCm(const AActor* Actor, const FVector& Body);
	/** How far the landforms lift this primitive now (0 for a primitive held flat or on an unlifted actor). */
	DINKCORE_API float GeometryLiftCm(const UPrimitiveComponent* Component);
	/**
	 * After an actor's root lift changed from BeforeCm to AfterCm: its invisible collision primitives (shapes, hidden meshes,
	 * player-only blockers, warp boxes) go back to their flat height; ones seen for the first time are tagged FlatTag.
	 * The root itself is never held (a collision root is not lifted: script warp triggers).
	 */
	DINKCORE_API void KeepCollisionFlat(AActor& Actor, float BeforeCm, float AfterCm);
	/** The drawn ground at a world point (cm) and its normal; false off the layer (no data there or switched off). */
	DINKCORE_API bool GroundAt(const UWorld* World, const FVector2D& WorldXY, float& OutCm, FVector& OutNormal, bool bBelowZero = true);
}

UCLASS()
class DINKCORE_API UDinkLandformsSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** True while the landforms are on (dink.Landforms, -DinkLandforms=0 on the command line) and data was loaded. */
	bool IsActive() const { return bActive; }
	/** Ground height (cm) at a world point; 0 where there are no landforms. */
	float HeightCmAt(const FVector2D& WorldXY) const;
	/** True where the layer is on and has data. */
	bool HasDataAt(const FVector2D& WorldXY) const;
	/** Ground height (cm) at a map pixel of a screen; 0 where there are no landforms. */
	float HeightCmAtPixel(int32 Screen, double MapX, double MapY) const;
	/** Builds the drawn ground around a warp, load or teleport if the map isn't resident yet. */
	void EnsureAround(const FVector& WorldLocation);
	/** Build the play map at its near resolution once, after authored art and ground materials are ready. */
	void PreloadSurfaces();
	const FDinkLandformsData& GetData() const { return Data; }
	/** A field with authored collision whose drawn surface now uses the world meadow and shore masks. */
	bool UsesFieldSurface(int32 Screen) const;
	UMaterialInterface* GetChasmMaterial() const { return ChasmMaterial; }
	int32 NumBuilt() const { return Built.Num(); }

	/** What the layer added to the height of a decor instance (LiftScreenDecor); 0 for an instance it has not lifted. */
	float DecorLiftCm(const UInstancedStaticMeshComponent* Component, int32 InstanceIndex) const;
	/** Tests: replaces the loaded data (switches the layer on with it when bActivate). */
	void SetDataForTest(FDinkLandformsData&& InData, bool bActivate);
	/** Review: every placement actor, warp and decor instance on a landforms screen against the surface (console dink.LandformsAudit). */
	FString Audit(int32 MaxRows = 40) const;
	/** Switches the layer on or off at run time (review; a clean comparison starts the game with -DinkLandforms=0). */
	void SetActive(bool bOn);
	/** Puts decor that was made on a greybox screen after the layer snapped (family art dresses a screen on its first
	 *  visit: new instanced meshes and their player-only blockers at the flat ground) on the ground. Only what was not
	 *  lifted yet moves. -> instances lifted. */
	int32 SnapScreenDecor(ADinkGreyboxScreen& Screen);
	/** Ground each visible shrub independently, preserving the parent hardbox and script. */
	void RegisterShrub(UStaticMeshComponent& Piece);
	/** Keep flat coin pickups parallel to their patch of visible terrain. */
	void RegisterCoins(UStaticMeshComponent& Piece);

private:
	struct FBuilt
	{
		TWeakObjectPtr<AActor> Actor;
		TWeakObjectPtr<UProceduralMeshComponent> Mesh;
		TWeakObjectPtr<ADinkGreyboxScreen> Greybox;
		// Only components hidden by this surface. The original field collision stays registered.
		TArray<TWeakObjectPtr<UStaticMeshComponent>> FieldTiles;
		TArray<TPair<TWeakObjectPtr<UStaticMeshComponent>, double>> WaterPlants;
		int32 Step = 0;
	};

	void LoadData();
	int32 ScreenAt(const FVector2D& WorldXY, double& OutMapX, double& OutMapY) const;
	bool BuildScreen(int32 Screen, bool bNear);
	void SyncGroundMaterials();
	void FreeScreen(int32 Screen);
	void SnapPlacedActors(bool bOn);
	int32 LiftScreenDecor(ADinkGreyboxScreen& Screen);
	ADinkGreyboxScreen* FindGreybox(int32 Screen) const;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> ChasmMaterial;
	FDinkLandformsData Data;
	bool bLoaded = false;
	bool bActive = false;
	bool bResident = false;
	bool bSnapped = false;
	FDinkLandformsIndex SurfaceIndex;
	TMap<int32, FBuilt> Built;
	TMap<int32, TWeakObjectPtr<ADinkGreyboxScreen>> GreyboxByScreen;
	/** Screens whose ground could not be replaced (no shore water material on the water slot): they keep the flat ground. */
	TSet<int32> Skipped;
	/** What SnapPlacedActors added to each actor and decor instance (so switching off puts them back). */
	TMap<TWeakObjectPtr<UStaticMeshComponent>, FQuat> CoinRestRotations;
	void SeatCoins(UStaticMeshComponent& Piece) const;
	TMap<TWeakObjectPtr<UStaticMeshComponent>, float> ShrubOffsets;
	float SeatShrub(UStaticMeshComponent& Piece) const;
	TMap<TWeakObjectPtr<AActor>, float> ActorLift;
	TArray<TPair<TWeakObjectPtr<UInstancedStaticMeshComponent>, TArray<float>>> DecorLift;
	FVector LastCentre = FVector(FLT_MAX);
	double LastBuildTime = 0.0;
};
