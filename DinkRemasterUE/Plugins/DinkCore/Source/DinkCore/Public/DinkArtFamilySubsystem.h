#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Hardness/DinkFamilyCollisionFit.h"
#include "DinkFamilyAnchor.h"
#include "DinkArtFamilySubsystem.generated.h"

class ADinkGreyboxScreen;
class ADinkPlaceholderActor;
class ADinkScreenVolume;
class FJsonObject;
class USceneComponent;
class UStaticMesh;

/**
 * How a family mesh is sized (families.json `fit`). The default is None: the mesh's real size, like the player and the
 * dressed screens; the greybox cards are layout-scaled (settlements x4), so the card-fitting modes are opt-in only.
 */
enum class EDinkFamilyFit : uint8
{
	/** Opt-in: uniform scale so the mesh fits inside the layout-scaled card, its width (east-west) and its height. */
	Footprint,
	/** Opt-in: uniform scale so the mesh is as tall as the layout-scaled card. */
	Height,
	/** Default: the mesh's authored real size (scale 1), standing at the card's ground point. */
	None,
};

/** One row of Content/Dink/Data/Art/families.json. */
/** One further card of a placed effect (families.json "effect_layers"): see FDinkFamilyBinding::EffectLayers. */
struct DINKCORE_API FDinkFamilyEffectLayer
{
	/** x along the card (cm, to the viewer's right), y towards the viewer (cm; negative = behind the card), z up (cm). */
	FVector OffsetCm = FVector::ZeroVector;
	double Scale = 1.0;
	/** The flipbook of this card runs this many seconds ahead of the first card's. */
	double PhaseSeconds = 0.0;
	bool bMirror = false;
	/** Horizontal turn relative to the facing card. Zero preserves a parallel layer. */
	double LayerYaw = 0.;
};

struct DINKCORE_API FDinkFamilyBinding
{
	/** As written: a sequence ("173 bonuses/barrels/barel-": the leading number counts) or a class id ("barrel"). */
	FString Family;
	/** Leading number of a sequence family, INDEX_NONE for a class family. */
	int32 Sequence = INDEX_NONE;
	/** Optional frame of a sequence family (JSON "frame", 1-based): the row then binds that one picture and wins over class rows. 0 = every frame. */
	int32 Frame = 0;
	/** Class id from sprite_classes.csv, None for a sequence family. */
	FName ClassId;
	/** Object path of the static mesh, normalised to "/Game/...Pkg.Name". */
	FString Mesh;
	/** Optional further meshes of the same family (JSON "variants"); a placement picks one by a stable hash of its origin ID. */
	TArray<FString> Variants;
	/** Explicit actor models face the sprite view, plus YawOffset. They keep the family's script and vision rules. */
	TMap<FName, FString> ActorMeshes;
	/** Mesh per background origin. Keep the whole decor component if any specified model is missing. */
	TMap<FName, FString> InstanceMeshes;
	/** "stands_as": "/Game/...": the mesh is placed by that mesh's bounds instead of its own (size fit, front anchor, the
	 *  middle it stands on). For the states of one thing that share a pivot (a chest and the same chest with its lid up):
	 *  an open lid widens the bounds, and a mesh placed by its own bounds would step aside as the lid goes up. Such a row
	 *  also stands on the card of the placement's own (imported) picture and takes the "yaw_offset" of that picture's
	 *  row, whatever picture the script shows or the save holds (the 1997 scripts open a 177 chest with the pictures of
	 *  175: the same chest seen from its other side). */
	FString StandsAs;
	/** "ground": "pivot": the mesh continues below its pivot on purpose (tree roots, the buried foot of a gravestone), so its
	 *  pivot height stands on the ground. Without it the lowest vertex does, and the root would lift the whole thing. */
	bool bGroundAtPivot = false;
	/** "camera_body": true: a placement at least CameraBodyHeightCm tall stops the outdoor camera (big boulders hid Dink from
	 *  between him and the eye). The camera channel only; movement stays on the 1997 hardness. Needs a collision body. */
	bool bCameraBody = false;
	static constexpr double CameraBodyHeightCm = 150.0;   // the 190 cm boulders of 601 hid Dink too
	EDinkFamilyFit Fit = EDinkFamilyFit::None;
	/** true: the mesh front faces the sprite's view (south, the original camera); false: a stable per-origin yaw. */
	bool bYawFromSprite = false;
	/** Added to the chosen yaw (degrees; JSON "yaw_offset"): for modules whose sprite shows them edge-on. */
	double YawOffset = 0.0;
	/**
	 * Multiplies the mesh's size after `fit` (JSON "scale", default 1, 0.05..20). For small things that the layout-scaled
	 * 1997 picture shows several times their real size (a shell, a starfish, a flask): at real size they cannot be seen
	 * from the play camera, at the card's size they are absurd close up; a row picks the largest size that is still believable.
	 */
	double Scale = 1.0;
	/** 0..1 (JSON "anchor_front"): moves the mesh back (north) by this share of half its depth, so at 1 its front edge, not its centre, stands on the sprite's bottom edge. For deep modules such as the curved wall. */
	double AnchorFront = 0.0;
	/** JSON "anchor": "card" (default), "hardbox" or "hardbox_inner" (DinkFamilyAnchor.h): stand the mesh on the 1997 hardbox, not the card. */
	EDinkFamilyAnchor Anchor = EDinkFamilyAnchor::Card;
	/** true: also dress placements that carry a DinkC script (default: scripted placements keep their card). */
	bool bScripted = false;
	/** "shrink_on_pickup": the placement's collisionless mesh follows the script's brain 12 size. */
	bool bShrinkOnPickup = false;
	/** Fit a script spawn to the first picture at the base 2.5 cm per pixel, then apply sp_size. */
	bool bFitScriptPicture = false;
	/** "faces_camera": a flat pickup (a heart) turns its broad side to the camera, as its 1997 picture did. Presentation only. */
	bool bFacesCamera = false;
	/**
	 * JSON "offset_cm": {"S439_P05": [x, y, z]}: the mesh or effect card of single placements moves by this in world axes
	 * (cm; x east, y south, z up) after the anchor and every other rule. For the few placements whose 1997 point is not
	 * where the thing stands in the built world: the fires the picture paints on the cottage roof (their points lie on
	 * the ground north of the real-size cottage), flames and burn marks on a wall face, a flight of stairs against the
	 * drawn wall. Presentation only. An optional fourth number is a size factor for that placement, including instanced decor:
	 * the roof fires of screen 439 are 2.2 times their picture, as the cottage is real size on a layout four times the
	 * picture's.
	 */
	TMap<FName, FVector> OffsetCm;
	TMap<FName, double> OffsetScale;
	/** Per-placement length for a shortened run beside an opening. */
	TMap<FName, double> SpanCm;
	/** pitch_deg per origin for placed props. Negative tilts the local +X end into the soil. */
	TMap<FName, double> PitchDegrees;
	/**
	 * JSON "scripted_scripts": DinkC script names whose placements are dressed like unscripted ones although the row is not
	 * "scripted" (scripts read to never change, move or remove their own sprite's picture: a talking tree, a table that
	 * says "Ouch, splinters"). Other scripted placements of the row keep their card.
	 */
	TArray<FName> ScriptedScripts;
	/**
	 * JSON "span": "width" (1) or "height" (2, edge-on strips): the module is repeated along its own X axis until it fills
	 * that dimension of the layout-scaled card, each copy scaled along X only to close the run exactly (a 4.38 m interior
	 * wall sprite takes two 2.5 m modules at 0.876). "stretch" (3): one module scaled along X to the card's width.
	 * 0 (default): one module at its authored size.
	 */
	uint8 Span = 0;
	/** Optional JSON "span_fill": mesh of the further modules of a span; the main mesh then stands at JSON "span_end" ("left" -1, "right" +1). */
	FString SpanFill;
	int8 SpanEnd = 0;
	/**
	 * JSON "effect" instead of "mesh": object path of a material drawn on a camera-facing card of "effect_size_cm"
	 * (default 50) for pictures that are light, not things: the twinkle over a gold heap. Used for sprites that scripts
	 * create (DressScriptSprite); placed sprites of such a row keep their card.
	 *
	 * JSON "effect_placed": true (fire of the burning house): placed sprites of the row draw the effect too, also on
	 * screens an art manifest dresses (no manifest draws effects). Their own upright card stays where the importer put
	 * it (so it still faces the camera and follows the screen and vision rules of every card) but shows the effect
	 * material. "effect_fit": [w, h] is the part of the flipbook frame the 1997 picture corresponds to (the flames fill
	 * 0.73 of a frame that leaves room for their sway): the card grows by 1/w and 1/h about the middle of its bottom
	 * edge, then sinks by "effect_sink" (fraction of the new height: the margin under the flames in the frame).
	 * "effect_ground": true stands that bottom edge on the ground instead: a 1997 picture drawn above its sort point
	 * (the flames, 21 px up) is a thing standing further north, so the card moves north by the height it floated at;
	 * one drawn below it (the embers) moves south.
	 * "effect_light": [r, g, b, candela, radius_cm] adds a point light without shadows at "effect_light_height"
	 * (fraction of the new height, default 0.35), just in front of the card. "effect_light_flicker" (0 to 0.9,
	 * default 0) is the part of that intensity that wavers, as firelight does.
	 * "effect_plume": {"material": "/Game/...", "size_cm": [w, h], "origins": ["S439_P05", ...]} adds a second,
	 * camera-facing card over the named placements: the smoke column of a fire under the open sky (its foot in the
	 * upper flames). Only the named placements get it: under a roof the column would stand in the rafters.
	 */
	FString Effect;
	double EffectSizeCm = 50.0;
	/** "effect_offset_cm": [x, y, z] moves the card of a script-created sprite (world axes: x east, y south, z up):
	 *  a missile's picture hangs above and beside its sprite point (dink.ini's picture offsets), so its card does too.
	 *  Script-created sprites only; placed effects use "offset_cm". On such a sprite "effect_light" is a light at the
	 *  card's middle for as long as the sprite lives (a flying fireball, an explosion's flash). */
	FVector EffectOffsetCm = FVector::ZeroVector;
	bool bEffectPlaced = false;
	/** Only the placements with calibrated offsets take this effect. */
	bool bEffectAtOffsetsOnly = false;
	bool AllowsEffectAt(const FString& Origin) const
	{
		return !bEffectAtOffsetsOnly || OffsetCm.Contains(FName(*Origin));
	}
	/**
	 * JSON "placements_only" (A209, 30 Nov 2026): the row dresses placed sprites only; a sprite a script creates with the same
	 * picture keeps its 1997 card (ResolveScriptSprite returns nullptr): the shop's bombs on their shelf are a row, the bomb Dink
	 * drops (dam-bom.c, 420/1) is not; the table-top food and the notices likewise.
	 */
	bool bPlacementsOnly = false;
	/**
	 * JSON "script_only" (31 Dec 2026): the row dresses only sprites that scripts create (create_sprite), before every other row of
	 * the picture; placed sprites never see it. The dropped bomb, the arrow in flight and the scroll of the hellfire chest, next to
	 * the "placements_only" rows of the same pictures. With it:
	 *  - "script_lift_cm": [from, to, over]: the middle of the mesh flies this high (UDinkScriptFlightComponent);
	 *  - "script_spin_dps": [pitch, yaw, roll], "script_pose_deg": [pitch, yaw, roll], "script_face_travel": tumbles and turns;
	 *  - "script_heat": [h1, h2, ...]: scalar parameter Heat of the mesh's material per frame (the bomb glows before it bursts);
	 *  - "script_draws_nothing": the picture is not a thing (the painted shadow under a missile: the mesh casts a real one);
	 *  - "script_above": the 1997 picture is drawn "up the screen", which on the ground is north of the person it belongs to: the
	 *    effect stands above that person instead, 2.5 cm to the pixel;
	 *  - "script_on_mesh" {"mesh": path, "at_cm": [x, y, z], "within_cm": r}: the effect sits on the nearest such script mesh (the
	 *    spark on the bomb's fuse).
	 */
	bool bScriptOnly = false;
	bool bScriptDrawsNothing = false;
	bool bScriptAbove = false;
	bool bScriptFlies = false;
	bool bScriptFaceTravel = false;
	FVector ScriptLiftCm = FVector::ZeroVector;
	FRotator ScriptSpin = FRotator::ZeroRotator;
	FRotator ScriptPose = FRotator::ZeroRotator;
	TArray<float> ScriptHeat;
	FString ScriptOnMesh;
	FVector ScriptOnMeshAtCm = FVector::ZeroVector;
	double ScriptOnMeshWithinCm = 400.0;
	/** A frame-specific appearance keeps the existing class variant's player footprint at the card origin. */
	bool bClassBlocker = false;
	FVector2D EffectFit = FVector2D(1.0, 1.0);
	double EffectSink = 0.0;
	bool bEffectGround = false;
	FLinearColor EffectLight = FLinearColor::Black;
	double EffectLightCandela = 0.0;
	double EffectLightRadiusCm = 0.0;
	double EffectLightHeight = 0.35;
	double EffectLightFlicker = 0.0;
	FString EffectPlume;
	FVector2D EffectPlumeSizeCm = FVector2D(300.0, 600.0);
	TSet<FName> EffectPlumeOrigins;
	/** "effect_layers": [[x, y, z, scale, phase_s, mirror], ...] (placed effects): further cards of the same flipbook
	 *  beside, behind and in front of the placement's own card, each with its own size, its own place in the loop and
	 *  optionally mirrored, so a fire is a depth of flames that part as the camera moves and never one picture. They
	 *  are attached to the placement's card: they face the camera with it and follow its screen and vision rules. */
	TArray<FDinkFamilyEffectLayer> EffectLayers;
	/** "effect_decal": {"size_cm": [w, h], "depth_cm": d, "towards": "down"|"north"|"south"|"east"|"west",
	 *  "origins": {"S001_P35": "north"}} (placed effects): the row's effect material is a deferred-decal material and is
	 *  projected onto what stands there (a burn on a roof or a wall) instead of being drawn on the camera-facing card,
	 *  which is hidden. "origins" gives single placements another direction. */
	bool bEffectDecal = false;
	FVector2D EffectDecalSizeCm = FVector2D(100.0, 100.0);
	double EffectDecalDepthCm = 120.0;
	FName EffectDecalTowards = TEXT("down");
	TMap<FName, FName> EffectDecalOrigins;
	FString Note;
};

/** Origin IDs and screens the authored-art manifests (Codex's DinkArtSubsystem, creatures, characters) already handle. */
struct DINKCORE_API FDinkFamilyPrecedence
{
	TSet<FString> Origins;
	TSet<int32> Screens;

	/** Adds one parsed Data/Art manifest; schemas other than dink-art/creatures/characters add nothing. */
	void AddManifest(const FJsonObject& Manifest);
	/** Every *.json in Directory except SkipFile (families.json itself). */
	static FDinkFamilyPrecedence LoadDirectory(const FString& Directory, const FString& SkipFile);
};

/** Why a placement is or is not dressed by its family. */
enum class EDinkFamilyDecision : uint8
{
	Bound,
	HardnessOnly,
	ScreenDressed,
	OriginHandled,
	NoBinding,
	Scripted,
};

/** What the resolver needs to know about one placement. */
struct DINKCORE_API FDinkFamilyPlacement
{
	FString Origin;
	int32 Screen = 0;
	int32 Sequence = 0;
	int32 Frame = 0;
	FName ClassId;
	bool bScripted = false;
	/** The placement's DinkC script (none when unscripted), matched against the row's ScriptedScripts. */
	FName ScriptName;
	bool bHardnessOnly = false;
};

namespace DinkArtFamily
{
	/** "Dink/Data/Art/families.json" under the project content directory. */
	DINKCORE_API FString DefaultFamiliesPath();

	/** Parses families.json text (schema dink-art-families/1). Rows with errors are left out and reported. */
	DINKCORE_API bool ParseFamilies(const FString& Json, TArray<FDinkFamilyBinding>& Out, TArray<FString>& Errors);

	/** The binding for a placement: a sequence-and-frame row wins over a class row, which wins over a plain sequence row. */
	DINKCORE_API const FDinkFamilyBinding* Resolve(const TArray<FDinkFamilyBinding>& Bindings, int32 Sequence, FName ClassId, int32 Frame = 0);
	/** The binding for a sprite a script created. As Resolve, but an "effect_placed" row (a fire sized from a placed
	 *  sprite's own card) never takes it: the picture's own sequence row is tried instead, and nullptr when that is a
	 *  placed-effect row too (the sprite then shows its 1997 picture). */
	DINKCORE_API const FDinkFamilyBinding* ResolveScriptSprite(const TArray<FDinkFamilyBinding>& Bindings, int32 Sequence, FName ClassId, int32 Frame = 0);

	/** Precedence, in order: hardness-only proxy, dressed screen, origin-bound, no binding, scripted (unless the row allows). */
	DINKCORE_API EDinkFamilyDecision Decide(const FDinkFamilyPlacement& Placement, const FDinkFamilyPrecedence& Precedence,
		const TArray<FDinkFamilyBinding>& Bindings, const FDinkFamilyBinding*& OutBinding);

	/**
	 * Uniform scale for a mesh of MeshSizeCm (bounding box) replacing a card of SpriteWidthCm x SpriteHeightCm. The width
	 * compared is the mesh's X extent when its yaw comes from the sprite, else its larger horizontal extent. Clamped to
	 * [MinScale, MaxScale]; 1 when a size is missing.
	 */
	DINKCORE_API float FitScale(EDinkFamilyFit Fit, double SpriteWidthCm, double SpriteHeightCm, const FVector& MeshSizeCm, bool bYawFromSprite);
	constexpr float MinScale = 0.05f;
	constexpr float MaxScale = 20.f;

	/** One module of a span: which mesh, where along the run (cm from its middle, along the module's X) and how long (0 = authored length). */
	struct FSpanPiece
	{
		bool bFill = false;
		double OffsetCm = 0.0;
		double LengthCm = 0.0;
	};
	/** The modules that fill SpanCm with modules of ModuleCm (one unscaled piece when the binding has no span). */
	DINKCORE_API void SpanPieces(const FDinkFamilyBinding& Binding, double SpanCm, double ModuleCm, TArray<FSpanPiece>& Out);
	/** MeshTransform for one span piece: moved along the yawed X axis and scaled along X only. */
	DINKCORE_API FTransform SpanTransform(const FBox& MeshBounds, const FVector& Ground, double YawDegrees, float Scale, const FSpanPiece& Piece, double PitchDegrees = 0.0);

	/** The bounds a mesh is placed by: cut at the pivot height when it carries a buried root ("ground": "pivot"). */
	DINKCORE_API FBox SeatBounds(const FBox& MeshBounds, bool bGroundAtPivot);

	/** Places a mesh whose local bounds are MeshBounds so that its horizontal centre and its bottom land on Ground. */
	DINKCORE_API FTransform MeshTransform(const FBox& MeshBounds, const FVector& Ground, double YawDegrees, float Scale);

	/** Deterministic yaw in [0, 360) from the origin ID (no random stream is touched). */
	DINKCORE_API double StableYaw(const FString& Origin);

	/** Deterministic variant index in [0, Count) from the origin ID; independent of StableYaw. */
	DINKCORE_API int32 StableVariant(const FString& Origin, int32 Count);

	/** Depth (the sprite's view axis) in cm of a mesh of MeshSizeCm turned by YawDegrees about Z and scaled. */
	DINKCORE_API double DepthAfterYaw(const FVector& MeshSizeCm, double YawDegrees, float Scale);

	DINKCORE_API const TCHAR* DecisionName(EDinkFamilyDecision Decision);
}

/**
 * Sprite-family art binding (visual only). At screen activation, every greybox placement of that screen whose sprite
 * family (sequence or sprite_classes.csv class) has a mesh in Content/Dink/Data/Art/families.json gets that mesh as a
 * child component, at real size (default) standing at the card's ground point, and the card is hidden. Placements and screens that the authored
 * art manifests already handle (replacements, hide_origins, hide_origins_by_vision, warp_overrides, hide_screen_visuals,
 * authored collision, creature and character bindings) are left alone. Collision, hardness, origin IDs, scripts and
 * gameplay never change: the new components have no collision and the placement actor keeps everything it had.
 * `dink.FamilyArt 0` (before play) or `dink.ArtEnabled 0` leaves the greybox as it is.
 */
UCLASS()
class DINKCORE_API UDinkArtFamilySubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	/** Tag on every family component and on the actors that carry one. Never DinkAuthoredArt: gameplay keeps pixel rules. */
	static const FName FamilyTag;
	static const FName PickupMeshTag;
	/** Tag on the collisionless meshes of "faces_camera" rows. */
	static const FName FacesCameraTag;

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;

	/** Tag on the family mesh that stands for a sprite a script created (create_sprite). */
	static const FName ScriptSpriteTag;
	/** Tag on the camera-facing effect card of a script-created sprite (rows with "effect"). */
	static const FName ScriptEffectTag;
	/** Tag on the card that shows a script-created sprite's 1997 picture when its picture has no family mesh. */
	static const FName ScriptPictureTag;
	/**
	 * Tag on every component of a family effect (rows with "effect"): a placed effect's card and its layers, decal, light and
	 * smoke column (DressPlacedEffect); a script sprite's effect card and light (DressScriptSprite). dink.FamilyArt 0 at run
	 * time hides exactly these (takeover A8, 25 Nov 2026: a capture could not hide the fires of the burning cottage).
	 */
	static const FName EffectTag;

	/**
	 * Review switch at run time: false hides every family effect of the world (EffectTag, bHiddenInGame) and every one dressed
	 * while it is off; true gives each back the bHiddenInGame it had when this hid it. The family meshes are not touched (they
	 * are chosen at play start). Called when dink.FamilyArt changes. Presentation only.
	 */
	void SetEffectsShown(bool bShown);
	bool AreEffectsShown() const { return !bEffectsHidden; }

	/** The picture cards made by DressScriptSprite; UDinkGreyboxSubsystem turns them to face the camera each frame. */
	static TArray<TWeakObjectPtr<class UStaticMeshComponent>>& ScriptPictureCards();
	/** Registers a collisionless mesh of a "faces_camera" row for FaceCamera. */
	static void FollowCamera(class UStaticMeshComponent& Mesh);
	/** Turns the "faces_camera" meshes of this world within Range (cm) about their vertical axis to Camera. Returns how many it turned. */
	static int32 FaceCamera(const UWorld& World, const FVector& Camera, double Range);
	/** Pixel width, height and origin (x, y) of a 1997 picture "<seq>_<frame:02d>" from Data/Art/sprite_pictures.json. */
	static bool PictureInfo(int32 Sequence, int32 Frame, FIntVector4& Out);
	/** The same for a picture key ("<seq>_<frame:02d>" or "init_<file>_<frame:02d>"). */
	static bool PictureInfoForKey(const FString& Key, FIntVector4& Out);
	/**
	 * A script's init("load_sequence_now <file> <seq> ...") line loads <file>'s frames into <seq>, replacing what dink.ini put
	 * there (figure_out, dink.cpp:2335-2366: FreeSequence + ReloadSequence for an active sequence): Seth's pose 580 and walks
	 * 581/583/587/589 (s7-mil.c:9-13) over the green gnome. Picture cards of that sequence then show "init_<file>_<frame>"
	 * (sprite_pictures.json, imported by the bundle) and no family mesh of the old picture. Hero sequences
	 * (graphics\dink\...) are skipped: the hero is drawn by his own mesh. Presentation only. False if the line defines nothing.
	 */
	static bool RegisterInitSequencePicture(const FString& Line);
	/** Forgets every init picture (a loaded game registers its own lines again). */
	static void ClearInitSequencePictures();
	/** "init_<file>" for a sequence an init line replaced, else empty. */
	static FString InitSequencePicture(int32 Sequence);

	/**
	 * Presentation of a sprite a script created (create_sprite: pickups, dropped gold and hearts). Such a sprite has no
	 * origin ID and no card; it is a small marker actor. When the picture it shows (sequence and frame) belongs to a
	 * family with a mesh in families.json, the actor gets that mesh as a child without collision, standing at
	 * Actor location + GroundOffset at Size times its real size (or fitted first frame), with the marker hidden.
	 * Call again when the picture or the size changes: the mesh follows, and a picture without a family row gets the
	 * marker back. Actors that another layer presents (script characters, creatures, food) are left alone.
	 * Visual only: touch, hit and talk keep the sprite's pixel box. Returns true when a family mesh is shown.
	 * A picture without a family mesh (script people, Seth, effects) is drawn as the 1997 picture on a camera-facing card
	 * (MI_Sprite_<seq>_<frame> of the import, real size from sprite_pictures.json, its origin on the ground point) and the
	 * grey marker is hidden; true is returned then too. bAllowPictureCard false leaves that out (a twinkle riding a heap).
	 * The marker stays only when the picture was never imported.
	 */
	bool DressScriptSprite(AActor* Actor, int32 Sequence, int32 Frame, const FVector& GroundOffset, float Size = 1.f, bool bAllowPictureCard = true);

	/**
	 * Class id of a sprite picture, learnt from the placements of the loaded world (sprite_classes.csv is import-time
	 * data). Frame 0 asks for the sequence as a whole: the class when every placed frame of it has the same one.
	 */
	FName ClassOfPicture(int32 Sequence, int32 Frame) const;

	/**
	 * The picture a placement shows instead of its imported one: the save's editor_seq / editor_frame, which update_play_changes
	 * (dink.cpp:5773-5832) gives a placement with a saved editor_type 2-5 on every screen load, its script cleared (5831). The
	 * family row is then looked up from that picture (a row with its sequence and frame, else its class, else its sequence; a
	 * scripted-only restriction reads bScripted) and a placement this layer dressed already is dressed again from it. Sequence <= 0
	 * forgets the picture: the imported one again. Placements with a fitted collision body are left to that layer. Visual only.
	 * A copy of a cross-screen duplicate (A208) then lets UDinkFamilyDuplicatesSubsystem decide again which copy draws the
	 * object (DinkFamilyDuplicates.h: copies showing different pictures are drawn by the copy of the screen Dink is on).
	 * Returns true when a family mesh shows for the placement.
	 */
	bool SetPlacementPicture(ADinkPlaceholderActor& Actor, int32 Sequence, int32 Frame, bool bScripted);

	/**
	 * During a visit: the placement's sprite now shows Sequence/Frame (its animation). When families.json has a row for that very
	 * picture (sequence and frame) and it is not the mesh the placement shows already, the placement is dressed from that picture
	 * (SetPlacementPicture). Any other picture changes nothing. Returns true when the mesh changed.
	 */
	bool FollowPlacementPicture(ADinkPlaceholderActor& Actor, int32 Sequence, int32 Frame);

	/**
	 * Review R11 of #166: the flicker light and smoke plume of a placed effect (DressPlacedEffect) hang under the
	 * placement's card and are part of its picture, so they take the card's visible flag (both ways). Called by
	 * DressPlacedEffect and by UDinkGreyboxSubsystem whenever it changes a card's visible flag (dink.LegacyCardsCurrentScreen
	 * renders cards only on the current screen; SetVisibility does not propagate). Only children carrying FamilyTag follow:
	 * any other child of a card keeps its own flag.
	 */
	static void FollowCardVisibility(const USceneComponent* Card);

	/** Dresses one screen (idempotent; called on screen activation). Returns the placements dressed by this call. A screen
	 *  begun by ApplyScreenUntil is finished here, at once. */
	int32 ApplyScreen(int32 ScreenNumber);
	/**
	 * perf-2 (A180, dink.Perf.Fixes): ApplyScreen spread over several calls, for the neighbour screens the environment dresses
	 * under a frame budget. Dresses the screen's placements, then its decor instances, in ApplyScreen's order, until
	 * FPlatformTime::Seconds() passes DeadlineSeconds (0 = no limit; at least one placement or decor screen per call).
	 * True once the whole screen is dressed. Presentation only: the dressed result is ApplyScreen's.
	 */
	bool ApplyScreenUntil(int32 ScreenNumber, double DeadlineSeconds);
	/** Dressed middle piece of a dungeon wall span, including the visible copy across screen boundaries. */
	const UStaticMesh* FindWallPiece(const FString& Origin, FTransform& OutWorld) const;

	/** The screen is completely dressed (a screen ApplyScreenUntil has begun but not finished is not). */
	bool IsScreenApplied(int32 ScreenNumber) const { return AppliedScreens.Contains(ScreenNumber) && !PartialScreens.Contains(ScreenNumber); }
	/** The screen has been activated: dressed, or begun by ApplyScreenUntil (a placement changed there is dressed at once). */
	bool IsScreenStarted(int32 ScreenNumber) const { return AppliedScreens.Contains(ScreenNumber); }
	/** The screen Dink was last seen on (the greybox's screen change), 0 before the first. */
	int32 GetCurrentScreen() const { return CurrentScreen; }
	bool IsReady() const { return bReady; }
	/**
	 * Readies every effect material of the rows (the one-shot flipbooks scripts create: 161, 167, 70, 164, the fireballs)
	 * before its first use; called at each screen entry. Uncooked (the editor, `-game` from the project): a material
	 * whose shader map is still compiling is drawn with the engine's default material (FMaterial::GetShaders marks the
	 * shader missing, MaterialShared.cpp; FMaterialRenderProxy falls back), the white card of the 161 burst at its first
	 * use on SCR_086 (s7-mil.c:125): such compiles are finished here. Cooked: a card waits for its PSOs before it is drawn
	 * (r.PSOPrecache.ProxyCreationStrategy 1), which would skip a one-shot's first frames: one hidden card holding every
	 * effect material requests them once. Presentation only. Returns the materials whose compile it had to finish.
	 */
	int32 WarmEffects();
	/** The hidden warm-up card (its elements are the effect materials), nullptr before the first screen entry. */
	const class UMaterialBillboardComponent* GetWarmCard() const { return WarmCard; }
	const TArray<FDinkFamilyBinding>& GetBindings() const { return Bindings; }
    /** Typed producer for the single marked-world authority.
     * Absence of policy preserves PR40/41. */
    /** Warm projections of dressed props. This does not admit a body or change a placement. */
    void PreloadFitFootprints() const;
    bool PrepareCollisionFit(const FDinkOriginId& Origin,const FDinkFamilyFitSpriteState& Sprite,
        FDinkFamilyCollisionFitCandidate& Out,FString& Error) const;
    bool ValidateCollisionFit(const FDinkFamilyCollisionFitCandidate& Candidate,
        const FDinkFamilyFitSpriteState& Current,FString& Error) const;
    bool ApplyCollisionFitVisual(FDinkFamilyCollisionFitCandidate& Candidate,
        const FDinkFamilyFitSpriteState& Current,const IDinkFamilyFitVisualAuthority& Authority,FString& Error);
    bool IsCollisionFitRequested(const FDinkOriginId& Origin) const;
    bool PrepareCollisionFitReleaseCandidate(const FDinkOriginId& Origin,const FDinkFamilyFitSpriteState& Current,
        FDinkFamilyCollisionFitCandidate& Out,FString& Error) const;
    bool ReleaseCollisionFitVisual(const FDinkFamilyCollisionFitCandidate& Candidate,
        const FDinkFamilyFitSpriteState& Current,const IDinkFamilyFitVisualAuthority& Authority,FString& Error);
    const TArray<FDinkFamilyCollisionFitRule>& GetCollisionFitRules() const { return CollisionFitRules; }
    bool HasCollisionFitPolicyError() const { return bCollisionFitPolicyError; }
	const FDinkFamilyPrecedence& GetPrecedence() const { return Precedence; }
	/** Placements dressed so far, and skip counts by decision. */
	int32 GetDressedCount() const { return Dressed; }
	const TMap<EDinkFamilyDecision, int32>& GetDecisionCounts() const { return DecisionCounts; }

protected:
	virtual bool DoesSupportWorldType(EWorldType::Type WorldType) const override;

private:
    friend class FDinkHardnessFittedLifecycle; // native scratch-policy fixture; no public bypass
	struct FWallPiece
	{
		TWeakObjectPtr<UStaticMeshComponent> Component;
		int32 InstanceIndex = INDEX_NONE;
	};
	TMap<FString, FWallPiece> WallPieces;

	friend class UDinkFamilyDuplicatesSubsystem; // A208 copies: their pictures, DressActor when a copy draws again
    static UStaticMeshComponent* MakeUnpublishedReleasedVisual(ADinkPlaceholderActor& Actor,UStaticMesh& Mesh);
    bool LoadCollisionFitPolicy(const FString& File,FString& Text,FString& Error);
    bool PrepareCollisionFitImpl(const FDinkOriginId& Origin,const FDinkFamilyFitSpriteState& Sprite,
        FDinkFamilyCollisionFitCandidate& Out,FString& Error,bool Release) const;
	void ScreenChanged(ADinkScreenVolume* Screen);
	void BuildIndex(UWorld& World);
	/** ApplyScreen / ApplyScreenUntil: dress from where the screen's job stopped until the deadline (0 = to the end); OutState
	 *  is the job after the call (its Count = placements dressed on the screen so far). True when the screen is finished. */
	struct FPartialScreen { int32 NextActor = 0; int32 NextGreybox = 0; int32 Count = 0; };
	bool ApplyScreenSteps(int32 ScreenNumber, double DeadlineSeconds, FPartialScreen& OutState);
	UStaticMesh* MeshFor(const FDinkFamilyBinding& Binding);
	/** The binding's mesh or one of its variants for this origin; falls back to the main mesh when a variant is missing. */
	UStaticMesh* MeshFor(const FDinkFamilyBinding& Binding, const FString& Origin);
	UStaticMesh* ClassBlocker(FName ClassId, const FString& Origin, const FVector& Ground, double CardYaw, FTransform& Out);
	UStaticMesh* LoadFamilyMesh(const FString& Path, const FString& Family);
	bool DressActor(ADinkPlaceholderActor& Actor);
	/** What the resolver is told about a placement actor: its imported picture, or the one SetPlacementPicture registered. */
	FDinkFamilyPlacement PlacementOf(ADinkPlaceholderActor& Actor) const;
	/** The picture the placement shows: registered by SetPlacementPicture, else the imported one. */
	void ShownPicture(ADinkPlaceholderActor& Actor, int32& OutSequence, int32& OutFrame) const;
	/** DressActor would give the placement a family mesh for the picture it shows (a bound mesh row whose mesh loaded). */
	bool WouldDressMesh(ADinkPlaceholderActor& Actor) const;
	/** A placed sprite of an "effect_placed" row: its card shows the effect material (and carries the row's light). */
	bool DressPlacedEffect(ADinkPlaceholderActor& Actor, const FDinkFamilyBinding& Binding);
	int32 DressInstances(ADinkGreyboxScreen& Screen);

	TArray<FDinkFamilyBinding> Bindings;
    TArray<FDinkFamilyCollisionFitRule> CollisionFitRules;
    FDinkReleasedFamilyVisualBinding ReleasedVisualBinding;
    bool bCollisionFitPolicyError=true; // unavailable until the mandatory file has been read and parsed
	FDinkFamilyPrecedence Precedence;
	UPROPERTY(Transient)
	TMap<FString, TObjectPtr<UStaticMesh>> Meshes;
	TSet<FString> MissingMeshes;
	UPROPERTY(Transient)
	TMap<FString, TObjectPtr<class UMaterialInterface>> Effects;
	/** Keep the startup script's picture sequence resident until this world closes. */
	TSharedPtr<struct FStreamableHandle> StartupPictures;
	/** WarmEffects: a hidden card holding every effect material (its PSO requests), on a transient holder actor. */
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialBillboardComponent> WarmCard;
	TMap<int32, TArray<TWeakObjectPtr<ADinkPlaceholderActor>>> ActorsByScreen;
	TMap<int32, TArray<TWeakObjectPtr<ADinkGreyboxScreen>>> GreyboxByScreen;
	/** SetPlacementPicture: the picture DressActor looks the family row up from, per placement (the imported one when absent). */
	struct FPlacementPicture { int32 Sequence = 0; int32 Frame = 0; bool bScripted = false; };
	TMap<TWeakObjectPtr<ADinkPlaceholderActor>, FPlacementPicture> PlacementPictures;
	/** (sequence << 16 | frame) -> class id, from every placement; frame 0 holds the sequence's class when it is unique (None otherwise). */
	TMap<int32, FName> ClassByPicture;
	TSet<int32> AppliedScreens;
	/** ApplyScreenUntil: the screens begun and not finished, with the next placement / decor screen to dress. */
	TMap<int32, FPartialScreen> PartialScreens;
	TMap<EDinkFamilyDecision, int32> DecisionCounts;
	FDelegateHandle ScreenHandle;
	TWeakObjectPtr<class UDinkGreyboxSubsystem> Greybox;
	int32 Dressed = 0;
	int32 CurrentScreen = 0;
	bool bReady = false;
	bool bIndexed = false;
	/** dink.FamilyArt 0 at run time (SetEffectsShown): effects are hidden, and the bHiddenInGame each had before. */
	bool bEffectsHidden = false;
	TMap<TWeakObjectPtr<USceneComponent>, bool> EffectHiddenBefore;
	FDelegateHandle FamilyArtChangedHandle;
	void HideEffectsOf(AActor& Actor);
};
