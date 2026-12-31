#pragma once

#include "CoreMinimal.h"

class FJsonObject;

/**
 * Class-wide creature art: one row of `classes` in Content/Dink/Data/Art/creatures.json binds a sprite class
 * (tools/data/sprite_classes.csv `class_id`) to an animated mesh, so every placement of that class on every screen, and
 * every sprite a script creates with one of the row's sequences, is shown by the creature instead of a sprite card.
 *
 * Presentation only. The DinkC scripts and the sprite simulation keep driving position, facing, brain, speed, hits,
 * death and removal; the mesh follows the sprite. A class row adds no collision, no body boxes, no actor tag that
 * gameplay reads and never writes to a sprite. Origin rows (`placements`) and every other Data/Art manifest that names
 * an origin keep precedence. Mirrored by Scripts/art_coverage.py (creature_class_rows / "class-bound").
 */

/** One gait clip of a locomotion set and the ground speed it was authored for (its feet do not slide at that speed). */
struct DINKCORE_API FDinkCreatureGait
{
	FString Clip;
	float SpeedCmS = 0.f;
	/** Gait cycles the clip holds. */
	float Cycles = 1.f;
};

/**
 * Locomotion by measured speed (JSON `locomotion`: {"idle": clip, "gaits": [{"clip", "speed_cm_s", "cycles"}]}, gaits
 * slowest first). Clips are blended natively and the cycle advances by distance over the blended stride, so no blend
 * space asset is needed and the feet keep their ground at any speed.
 */
struct DINKCORE_API FDinkCreatureLocomotion
{
	FString Idle;
	TArray<FDinkCreatureGait> Gaits;
	/**
	 * A posture the body keeps while it walks (JSON `posture`, optional): {"clip": clip (default: the idle), "weight": 0..1
	 * (default 1), "bones": [bone names] (default: every spine, neck and head bone)}. The clip's rotations of those bones away
	 * from the reference pose are laid over the gaits in the share the gaits have (the idle already holds them): the old man
	 * of AN_Stoop_Stand stays bent over his cane when he walks (takeover A4, 25 Nov 2026). Empty clip: none.
	 * "hold": [bone names] (default: none): these bones do not get the clip on top of the gait, they take the clip's own rotation,
	 * "hold_weight" of it (default 1): the arm with the cane keeps its place and does not swing (30 Dec 2026).
	 */
	FString PostureClip;
	float PostureWeight = 0.f;
	TArray<FName> PostureBones, PostureHold;
	float PostureHoldWeight = 1.f;
	bool IsSet() const { return !Idle.IsEmpty() && Gaits.Num() > 0; }
};

/**
 * Blood of a role (JSON `gore` inside a role): what the 1997 frames paint into the sprite and the remaster's simulation
 * does not draw. Presentation only: nothing here reads or advances the simulation's random stream.
 *   {"bone": "neck_02", "drops_per_second": 80, "drop_speed_cm_s": 280, "spread_deg": 18, "drop_size_cm": 1.6,
 *    "trail": {"material": decal, "every_cm": 80, "size_cm": 34},
 *    "severed": {"flying": static mesh, "landed": static mesh, "decal": decal, "decal_size_cm": 60, "speed_cm_s": 320, "drops": 30}}
 */
struct DINKCORE_API FDinkCreatureGore
{
	/** Bone the blood leaves from (the neck stump); the part thrown at the start of the role leaves from there too. */
	FName Bone;
	/** The fountain while the sprite is in the role (the headless duck, sequences 111-119: blood sprays from the neck in every frame). */
	float DropsPerSecond = 0.f, DropSpeedCmS = 280.f, SpreadDeg = 18.f, DropSizeCm = 1.6f;
	/** A stain left on the ground along the way. */
	FString TrailDecal;
	float TrailEveryCm = 80.f, TrailSizeCm = 34.f;
	/**
	 * Thrown once when the sprite enters the role from another one (duck_brain, dink.cpp:12745-12775: the head sprite of
	 * sequences 121-129 flies off along the duck's direction, lands in its pool and stays until the screen is left).
	 */
	FString FlyingMesh, LandedMesh, LandedDecal;
	float LandedDecalSizeCm = 60.f, ThrowSpeedCmS = 320.f;
	/** Drops thrown with the part. */
	int32 SeveredDrops = 0;
	bool HasFountain() const { return DropsPerSecond > 0.f; }
	bool HasSevered() const { return !FlyingMesh.IsEmpty(); }
};

/**
 * Blood left when a sprite of the class is removed by its brain's kill path without a corpse (JSON `bursts`): the dead
 * duck's sequence 164 (dink.cpp:12728-12740).
 *   {"sequences": [111, 113, 117, 119], "brain": 3, "drops": 140, "drop_speed_cm_s": 420, "drop_size_cm": 2.0,
 *    "decal": {"material": decal, "size_cm": 150}}
 */
struct DINKCORE_API FDinkCreatureBurst
{
	/** Picture sequences the sprite showed when it was removed. */
	TArray<int32> Sequences;
	/** Brain the sprite had (duck_brain is 3); 0 = any. */
	int32 Brain = 0;
	int32 Drops = 120;
	float DropSpeedCmS = 420.f, DropSizeCm = 2.f;
	FString Decal;
	float DecalSizeCm = 150.f;
	/** The dense core of the burst (JSON `blobs`, `blob_size_cm`, `radius_cm`): dark gobbets that hang as a ball for `duration_s`, the time the sprite sequence plays. */
	int32 Blobs = 0;
	float BlobSizeCm = 12.f, RadiusCm = 30.f, DurationS = 0.8f;
	/** Feathers thrown out (JSON `feathers`); they drift down and lie where they land until the screen is left. */
	int32 Feathers = 0;
};

/** How one group of sprite sequences is shown (JSON `roles`, keyed by a free name). */
struct DINKCORE_API FDinkCreatureRole
{
	FName Name;
	/** Sprite sequences (dink.ini numbers) that mean this role: the walk facings, an attack, the headless run. */
	TArray<int32> Sequences;
	/** true (JSON "locomotion": true, or an object with the role's own set): idle and gaits by measured speed. Otherwise `Clip`. */
	bool bLocomotion = false;
	/** Animation sequence path played for the role (empty with bLocomotion). */
	FString Clip;
	/** Clip loops while the sprite stays in the role; false plays it once over the sprite sequence's own duration and holds the last pose. */
	bool bLoop = false;
	/** Optional skeletal mesh shown in this role instead of the row's mesh (same skeleton): the headless duck. */
	FString Mesh;
	/** The role's own locomotion set (with bLocomotion); unset = the row's. */
	FDinkCreatureLocomotion Locomotion;
	/** Blood of the role (JSON `gore`); unset for most roles. */
	FDinkCreatureGore Gore;
};

/** What the original leaves where a sprite of the class is killed (add_kill_sprite, dink.cpp:12359). */
struct DINKCORE_API FDinkCreatureCorpse
{
	/** Death sequences (base_death + facing) the corpse stands for; the kill leaves it only when the sprite's own death sequence is one of them. */
	TArray<int32> Sequences;
	/** Static mesh path left on the ground until the player leaves the screen, as the original's corpse sprite. */
	FString Mesh;
	FVector OffsetCm = FVector::ZeroVector;
	double YawOffset = 0.0;
	double Scale = 1.0;
	/**
	 * Optional blood on the ground (JSON `decal`: {"material", "size_cm": [along, across], "depth_cm"}): a deferred decal
	 * projected straight down under the corpse, so the pool also stains the grass that would hide a flat mesh. The
	 * texture's right is the corpse's forward. The corpse mesh itself receives no decal.
	 */
	FString DecalMaterial;
	FVector2D DecalSizeCm = FVector2D::ZeroVector;
	double DecalDepthCm = 45.0;
};

/**
 * A material pulse while the sprite shows one still picture (JSON `flash`: {"parameter", "pseq", "pframe", "rise_s",
 * "fall_s"}). Seth's cast (s7-boss.c:46-66): his standing picture 580 flickers between frame 1 and frame 2, which shows
 * his face and hands lit red; the class body sets the scalar `parameter` (0..1) on its materials, rising while the sprite
 * stands on that frame (sp_seq 0, sp_pseq / sp_pframe the row's) and falling otherwise. A material without the parameter
 * ignores it. Presentation only: nothing flows back to the sprite.
 */
struct DINKCORE_API FDinkCreatureFlash
{
	FName Parameter;
	int32 PSeq = 0, PFrame = 0;
	float RiseS = 0.08f, FallS = 0.25f;
	bool IsValid() const { return !Parameter.IsNone() && PSeq > 0 && PFrame > 0; }
};

/** One row of `classes`. */
struct DINKCORE_API FDinkCreatureClassBinding
{
	FName ClassId;
	FString Mesh;
	FDinkCreatureLocomotion Locomotion;
	TArray<FDinkCreatureRole> Roles;
	/** sequence -> index into Roles. */
	TMap<int32, int32> RoleBySequence;
	TArray<FDinkCreatureCorpse> Corpses;
	TArray<FDinkCreatureBurst> Bursts;
	/** Static mesh of one drop of blood (JSON `blood_drop`), 1 cm long along +X; needed by `gore` and `bursts`. */
	FString BloodDrop;
	/** Static meshes of a 1 cm gobbet (JSON `blood_blob`) and of a 1 cm feather lying in XY (JSON `feather`); needed by bursts that name blobs or feathers. */
	FString BloodBlob, Feather;
	/** Material overrides by slot name (one mesh, several colours: the slimes). */
	TMap<FName, FString> Materials;
	FVector OffsetCm = FVector::ZeroVector;
	/** Pitch, yaw, roll added to the facing (degrees), as the origin rows' rotation_deg. */
	FVector RotationDeg = FVector::ZeroVector;
	double Scale = 1.0;
	/** A scripted breach is visible only during its one-shot sequence. The actor and hit box stay put. */
	double BreachDurationS = 0.;
	FVector2D LandingOffsetPx = FVector2D::ZeroVector;
	/** Optional material pulse (see FDinkCreatureFlash). */
	FDinkCreatureFlash Flash;
	/** Below this measured speed the creature stands (idle clip only), cm/s. */
	float StationarySpeedCmS = 5.f;
	/** Cross-fade between roles and between two plays of a clip, s. */
	float BlendTimeS = 0.12f;
	/** Averaging time of the shown position, s (the sprite moves in whole pixels on 60 Hz frames). 0 glues the mesh to the sprite. */
	float SmoothTimeS = 0.1f;
	float TurnRateDegS = 540.f;
	/** Beyond this distance from the camera the mesh is not drawn (and its pose not evaluated), cm. 0 = never culled. */
	float CullDistanceCm = 15000.f;
	FString Note;
	/** Placements at a screen edge whose figure the neighbour screen also places on the same spot: they get no body (creatures.json "border_copies"). */
	TArray<FString> BorderCopies;

	const FDinkCreatureRole* RoleFor(int32 Sequence) const
	{
		const int32* Index = RoleBySequence.Find(Sequence);
		return Index ? &Roles[*Index] : nullptr;
	}
	/**
	 * creatures.json "borrowed_bases": a placement of this class whose script gives it another creature's base (S712_P15, a goblin
	 * soldier under en-gh: base_walk 760, base_attack 750). Those sequences play as this row's own of the same direction. They do not
	 * claim script-made sprites: a sequence still belongs to one class (FindBySprite).
	 */
	TMap<int32, int32> BorrowedBases;
	int32 OwnSequence(int32 Sequence) const
	{
		const int32* Own = Sequence > 0 ? BorrowedBases.Find(Sequence / 10 * 10) : nullptr;
		return Own ? *Own + Sequence % 10 : Sequence;
	}
	/** Burst for a sprite removed while it showed Sequence with Brain; nullptr when the row has none. */
	const FDinkCreatureBurst* BurstFor(int32 Sequence, int32 Brain) const
	{
		return Bursts.FindByPredicate([Sequence, Brain](const FDinkCreatureBurst& B) { return (B.Brain == 0 || B.Brain == Brain) && B.Sequences.Contains(Sequence); });
	}
	/** Corpse for a kill: the sprite's death sequence with the engine's mirrored-facing fallback (dink.cpp:12392-12404). */
	/** BaseWalk: the sprite's base_walk, for a sprite without base_death: the original leaves base_walk + 5 if that sequence exists (dink.cpp:12371-12383). */
	const FDinkCreatureCorpse* CorpseFor(int32 BaseDeath, int32 Dir, int32 BaseWalk = 0) const;
};

/** Why a placement is or is not shown by its class row. */
enum class EDinkCreatureClassDecision : uint8
{
	Bound,
	NoRow,
	/** A creatures/characters/replacement/hide row of any Data/Art manifest names this origin. */
	OriginPrecedence,
	/** Type 2 hardness proxy or a placement without a picture. */
	NoPicture,
};

namespace DinkCreatureClass
{
	/** The sprite a role and a corpse are decided from, as the simulation holds it. Plain data: no world needed. */
	struct FSpriteView
	{
		/** Animating sequence (sp_seq), 0 when the picture stands still. */
		int32 Seq = 0;
		/** Picture sequence (sp_pseq): what a still sprite shows. */
		int32 PSeq = 0;
		int32 BaseWalk = -1;
	};

	/**
	 * Reads `classes` of a parsed creatures.json. Rows that lack a class, a mesh, a locomotion role or name a sequence
	 * twice are skipped and reported; a class listed twice keeps its first row. Returns the rows kept.
	 */
	DINKCORE_API int32 ParseBindings(const FJsonObject& Manifest, TArray<FDinkCreatureClassBinding>& Out, TArray<FString>* Problems = nullptr);

	/** Class row of a placement, by its class id; origins a manifest already binds are never taken. */
	DINKCORE_API EDinkCreatureClassDecision Decide(const TArray<FDinkCreatureClassBinding>& Bindings, FName ClassId, const FString& Origin,
		const TSet<FString>& PrecedenceOrigins, bool bHasPicture, const FDinkCreatureClassBinding*& OutBinding);

	/** Class row of a script-made sprite: the first row one of whose sequences is the sprite's picture, else one of its walk base's facings. */
	DINKCORE_API const FDinkCreatureClassBinding* FindBySprite(const TArray<FDinkCreatureClassBinding>& Bindings, const FSpriteView& Sprite);

	/** Role shown for the sprite: its animating sequence, else its still picture, else the first locomotion role. */
	DINKCORE_API const FDinkCreatureRole* RoleForSprite(const FDinkCreatureClassBinding& Binding, const FSpriteView& Sprite);

	/**
	 * The direction a killed sprite's corpse is made for. pill_brain and people_brain turn a missing direction into 3 and a
	 * cardinal one into its diagonal first (change_dir_to_diag, dink.cpp:12877-12885, called at 12908-12909 and 13106-13108);
	 * dragon_brain passes the direction as it is (dink.cpp:13254).
	 */
	DINKCORE_API int32 KillDir(int32 Brain, int32 Dir);

	/** Numpad direction of a walk sequence (131 -> 1), 0 when the last digit is not a direction. */
	DINKCORE_API int32 DirOfSequence(int32 Sequence);

	/**
	 * The flash's level after DeltaS: towards 1 at 1/RiseS per second while the sprite stands on the flash picture (Seq 0,
	 * PSeq and PFrame the row's), else towards 0 at 1/FallS. Pure maths.
	 */
	DINKCORE_API float StepFlash(const FDinkCreatureFlash& Flash, int32 Seq, int32 PSeq, int32 PFrame, float Current, float DeltaS);

	/** Screen-space angle of a numpad direction, degrees from east towards south (the director's DirAngle). */
	DINKCORE_API double DirYawDegrees(int32 Dir);

	/**
	 * Weights of idle and of each gait (slowest first) and the cycles per second at which the blended stride covers
	 * exactly Speed. Strides are the ground one cycle of each gait covers (speed x duration / cycles). Below Stationary the
	 * creature stands. Pure maths.
	 */
	DINKCORE_API void SolveGaits(float Speed, float Stationary, TConstArrayView<float> GaitSpeeds, TConstArrayView<float> GaitStrides,
		float& OutIdle, TArray<float, TInlineAllocator<4>>& OutWeights, float& OutCyclesPerSecond);
}
