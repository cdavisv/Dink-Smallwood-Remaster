#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "DinkOriginId.h"
#include "DinkRandom.h"
#include <vector>
#include <array>
#include "DinkGameplay.generated.h"

class APlayerController;
class UPrimitiveComponent;
class UDinkStorySubsystem;
struct FDinkRuntimeHardnessState;
struct FDinkHardnessProjection;
struct FDinkOriginalSlotHistory;
struct FDinkHardnessFitSet;
namespace DinkHardness { struct PhysicsOwner; struct Stamp; }
class UDinkDirector;
class FJsonObject;
struct FDinkSprite;

/**
 * One call of the original's random_blood (dink.cpp:6675-6700): a damaging hit leaves a blood spurt, sequence 187 + rand() % 3
 * (or the sprite's sp_blood_seq / sp_blood_num), played once by brain 5 and then drawn into the background, where it stays
 * until the screen is drawn again (one_time_brain, D:15741-15768). Making one draws the original's rand() for the spurt
 * (D:6693), as 1997 does, and writes nothing to the event trace; the picture is drawn by UDinkBloodPresenter.
 */
struct DINKNARRATIVE_API FDinkBloodEvent
{
	/** Sprite that bled (1 = Dink). */
	int32 Sprite = 0;
	int32 Screen = 0;
	/** The hit sprite's position in engine pixels (x includes the 20 px status bar), and the original's spurt point y - YOffset. */
	double X = 0.0, Y = 0.0;
	int32 YOffset = 40;
	/** sp_blood_seq / sp_blood_num of the sprite, 0 when unset (the engine then uses 187 and 3). */
	int32 BloodSeq = 0, BloodNum = 0;
	/** The spurt sequence the original's draw chose (BloodSeq or 187, plus rand() % BloodNum or 3). */
	int32 Seq = 0;
	/** Increases by one with every event (never reset), so a reader can tell new ones. */
	uint32 Serial = 0;
};

/** One frame of dink.ini (Content/Dink/Data/Gameplay/frames.csv). */
struct DINKNARRATIVE_API FDinkFrameInfo
{
	int32 DelayMs = 0;
	/** set_frame_special: the frame on which an attack animation hits (dink.cpp D:16971). */
	bool bSpecial = false;
	/** Hardbox relative to the sprite position (engine pixels). */
	int32 Left = 0;
	int32 Top = 0;
	int32 Right = 0;
	int32 Bottom = 0;
	/** SET_FRAME_FRAME <seq> <frame> -1: the animation wraps to frame 1 here (frame[] == -1, D:16996). */
	bool bLoop = false;
	/** A slot without a picture: the animation ends here (frame[] < 1, D:17010). */
	bool bEmpty = false;
	/** The picture's size (getpic()'s box: right = Width, bottom = Height). */
	int32 Width = 0;
	int32 Height = 0;
    /** Additive canonical reader presentation metadata. Legacy rows remain gameplay-compatible. */
    int32 OriginX = 0, OriginY = 0;
    FString PictureDescriptorSha1;
};

/**
 * One screen's hardness map as the engine builds it on load (g_hitmap: tile hardness, then the hardboxes of
 * placements with hard == 0 as 100 + placement index), from Content/Dink/Data/Gameplay/Hardness/SCR_nnn.txt.
 * Codes: 0 free, 1 solid, 2 low (missiles and flyers cross), 3 other, 100+n sprite hardbox of placement n.
 * The file's last block ("tiles", Vision TileLayerVision) is the tile layer alone (fill_whole_hard, D:654).
 */
struct DINKNARRATIVE_API FDinkHardnessMap
{
	static constexpr int32 Width = 600;
	static constexpr int32 Height = 400;
	/** Vision value of the "tiles" block: the tile layer without placements (fill_whole_hard, dink.cpp:654-681). */
	static constexpr int32 TileLayerVision = -1;
	int32 Screen = 0;
	int32 Vision = 0;
	TArray<uint8> Codes;

	/** Blocks a walker in the screen's solid collision (codes 1, 3 and every hardbox); 2 (low) and 0 do not. */
	static bool IsSolidCode(int32 Code) { return Code != 0 && Code != 2; }

	/** get_hard (D:527): map pixel (engine x - 20, y); 0 outside the 600x400 map. */
	int32 Get(int32 MapX, int32 MapY) const
	{
		return MapX < 0 || MapY < 0 || MapX >= Width || MapY >= Height || Codes.Num() != Width * Height ? 0 : Codes[MapY * Width + MapX];
	}
	void Set(int32 MapX, int32 MapY, uint8 Code)
	{
		if (Codes.Num() != Width * Height) { Codes.SetNumZeroed(Width * Height); }
		if (MapX >= 0 && MapY >= 0 && MapX < Width && MapY < Height) { Codes[MapY * Width + MapX] = Code; }
	}
	/** Parses one vision block of the text format (see Scripts/sync_gameplay_data.py). */
	static TMap<int32, TSharedPtr<FDinkHardnessMap>> ParseFile(int32 Screen, const FString& Text);
};

/**
 * The 3D adaptation layer over the Classic brains (REMASTER_PLAN section 2 "AI": short attack wind-ups,
 * at most two attackers at once). Numbers come from Content/Dink/Data/AI/adaptation.ini; play reads the
 * file (Enabled=1 there), parity tests switch it off. Off = the original's rules exactly.
 */
struct DINKNARRATIVE_API FDinkAdaptationSettings
{
	bool bEnabled = false;
	/** Telegraph: the attacker stops, faces its target and waits this long before its attack starts. */
	double WindUpMs = 450.0;
	/** Sprites that may be winding up or attacking the same target at once; the others hold position. */
	int32 MaxAttackers = 2;
	/** Hold behaviour of a capped attacker: 0 stand still facing the target, 1 also re-aim every HoldReaimMs. */
	double HoldReaimMs = 400.0;
	FString Source;
	/** Reads the ini (missing file: defaults, disabled). */
	bool Load(const FString& Path, FString* OutError = nullptr);
	static FString DefaultPath();
};

/** Physical reach for authored geometry; independent of each region's legacy pixel scale. */
struct DINKNARRATIVE_API FDinkAuthoredInteractionSettings
{
	double AttackReachCm = 85.0;
	double AttackHalfWidthCm = 18.0;
	double TalkReachCm = 150.0;
	double TalkHalfWidthCm = 50.0;
	double PickupReachCm = 30.0;
	double ElevatedPickupReachCm = 85.0;
	double ElevatedPickupMinHeightCm = 45.0;
	double PickupShoulderHeightCm = 140.0;
	double ContactReachCm = 5.0;
	static FString DefaultPath();
	void Load();
};

/** Physical play layer settings (Content/Dink/Data/Play/physical_play.ini and relaxed_hardboxes.json; PHYSICAL_PLAY_LAYER.md). */
struct DINKNARRATIVE_API FDinkPhysicalPlaySettings
{
	/** The ini's Mode: 0 off, 1 auto, 2 on (the console variable dink.PhysicalPlay, when set, wins). */
	int32 Mode = 1;
	/**
	 * The layer's parts (coordinator decision on PR #160, 16 Nov 2026), each also a console variable dink.PhysicalPlay.<Part>
	 * (-1 the ini, 0 off, 1 on), all inert while the layer itself is off. Collision: relaxed hardboxes (Dink walks up to the drawn
	 * object). Touch: pickups and touch scripts at the drawn item. Bodies: bug A21's player-only box on living creatures. Hits:
	 * Dink's blows land at drawn contact. CreatureReach: creature blows and missiles at Dink by his drawn body and the creature's
	 * drawn reach. All five are ON (Hits and CreatureReach: owner decision of 19 Nov 2026, drawn contact for both sides, option (c)
	 * of doc/remaster/COMBAT_REACH_OPTIONS.md); a part switched off, or the layer off, leaves its decisions to the 1997 code path.
	 */
	bool bCollision = true;
	bool bTouch = true;
	bool bBodies = true;
	bool bHits = true;
	bool bCreatureReach = true;
	/** Class ids whose still, 1997-solid bodies (brain 0, sp_hard 0) part Bodies boxes too (A354, the seated King). */
	TSet<FName> StillBodies;
	/** Placement indices per screen whose 1997 hardbox the player may enter (the drawn mesh's player-only blocker still stops him). */
	TMap<int32, TSet<int32>> Relaxed;
	/**
	 * The drawn footprint of each relaxed placement (map pixels, inclusive: the dink.PhysAudit body-height slice of its mesh), keyed by
	 * screen * 1000 + placement. With part Collision on, the 1997 hardness the simulation reads (get_hard: missiles, brains, pushes)
	 * keeps a relaxed box only inside its drawn footprint (review of PR #160, finding 2: no safe pocket, no fireball dying in the air).
	 */
	TMap<int32, FIntRect> Feet;
	/**
	 * Tile cells (row * 12 + column, 50 px tiles) per screen whose 1997 tile hardness draws as open ground in the remaster (painted
	 * boulders of the grass_rocky tiles, playtest 20 Nov P1). With part Collision on, neither Dink nor the simulation meets it.
	 */
	TMap<int32, TSet<int32>> OpenTiles;
	/**
	 * A71 (23 Nov 2026): relaxed placements that are interior or dungeon wall modules, keyed screen * 1000 + placement, with their
	 * 1997 box (map pixels, inclusive). Their walls have no player-only hull: instead Dink's own collision keeps the box inside its Feet
	 * (the drawn wall strip, run on to the box's ends), measured on the wall mesh at each screen entry, so he walks up to the drawn wall.
	 */
	TMap<int32, FIntRect> Trimmed;
	/** The trimmed walls that run east-west (the generator's strip is wider than tall); the others run north-south. */
	TSet<int32> TrimAlongX;
	/**
	 * Sealed gaps (world scale, 26 Nov 2026; Content/Dink/Data/Play/sealed_gaps.json): rectangles of 1997 walkable ground (map pixels,
	 * inclusive) per screen inside a hardness outline that Dink's capsule could not enter at the reference scale and fits at the enlarged
	 * scale (the one-row slit of SCR_189/190). With part Collision on they join the screen's low collision: Dink's capsule only (get_hard,
	 * brains and missiles keep the 1997 hardness). Reviewed rows of Scripts/check_capsule_gaps.py.
	 */
	TMap<int32, TArray<FIntRect>> Sealed;
	/**
	 * A71 joints (world scale, 26 Nov 2026), per screen: map-pixel rects (inclusive) where two trimmed walls' drawn strips are staggered
	 * (SCR_713 P06 / P13): each strip over the other's box and a plug across the slot between them. A trimmed wall's box pixel inside a
	 * joint stays solid for Dink whichever wall's box owns it, so trimming both walls opens no way the 1997 boxes closed.
	 */
	TMap<int32, TArray<FIntRect>> Joints;
	FString Source;
	static FString DefaultIniPath();
	static FString DefaultRelaxedPath();
	static FString DefaultSealedPath();
	void Load();
	/** Parses relaxed_hardboxes.json text (tests). */
	bool ParseRelaxed(const FString& Json);
	/** Parses sealed_gaps.json text (tests): {"screens": {"190": [{"rect": [l, t, r, b], ...}, ...]}}. */
	bool ParseSealed(const FString& Json);
};

/** One map.dat placement (Content/Dink/Data/Gameplay/placements.csv). */
struct DINKNARRATIVE_API FDinkPlacementInfo
{
	FDinkOriginId Origin;
	/** 0 background, 1 live sprite, 2 hardness only. Only type 1 becomes a sprite with a script (place_sprites_game). */
	int32 Type = 0;
	/** Engine x (map x + the 20 px status bar) and y. */
	int32 X = 0;
	int32 Y = 0;
	int32 Seq = 0;
	int32 Frame = 0;
	int32 Size = 100;
	int32 Vision = 0;
	int32 Brain = 0;
	FName Script;
	int32 Hitpoints = 0;
	int32 Strength = 0;
	int32 Defense = 0;
	int32 Exp = 0;
	int32 NoHit = 0;
	int32 TouchDamage = 0;
	int32 Speed = 0;
	int32 Timing = 0;
	int32 BaseWalk = -1;
	int32 BaseIdle = -1;
	int32 BaseAttack = -1;
	int32 BaseHit = 0;
	int32 BaseDie = -1;
	/** map.dat's hard flag, inverted: 0 = the hardbox is stamped into the hardness (D:6136), 1 = none. */
	int32 Hard = 0;
	int32 Sound = 0;
	int32 Que = 0;
	bool bHasQueSource = false;
	/**
	 * map.dat's prop flag (g_smallMap.sprite[n].prop): get_hard reads this placement's stamped hardbox as 0 when it is not 0 (walk-through,
	 * dink.cpp:569-575) and special_block warps Dink to WarpMap when it is 1 (D:15337-15341). 1 on the 93 sprite warps, 0 elsewhere.
	 */
	int32 Prop = 0;
	/** map.dat's warp_map: the screen special_block sends Dink to (process_warp_man D:15718); 0 for none. */
	int32 WarpMap = 0;
};

/** A drawn body's own box in the world: centre and rotation (Frame, no scale) and half size (cm). */
struct FDinkDrawnBody
{
	FTransform Frame;
	FVector Extent = FVector::ZeroVector;
	/** How far the landforms lift the component the body came from (0 for flat-held authored body boxes): Frame less this is the flat floor's frame. */
	float LiftCm = 0.f;
};

/** The original's per-frame and per-placement data (Scripts/sync_gameplay_data.py; never hand-edited). */

class DINKNARRATIVE_API FDinkGameplayData
{
public:
	/** Loads frames.csv and placements.csv from Content/Dink/Data/Gameplay. */
	bool Load(FString* OutError = nullptr);
	bool IsLoaded() const { return Frames.Num() > 0 && Placements.Num() > 0; }
	/**
	 * Content/Dink/Data/Gameplay/<File>. When that file does not exist and an extra data directory holds it, that one (DinkExpanded
	 * content packs: their own screens' hardness). With no extra directory this is the 1997 path, unchanged.
	 */
	static FString GetDataPath(const TCHAR* File);
	/**
	 * Extra gameplay data directories (empty unless the DinkExpanded plugin's switch is on). Each may hold placements.csv and
	 * screens.csv with the 1997 tables' exact header: their rows are appended after the 1997 rows (packs own screen numbers no
	 * 1997 map record uses, so no 1997 row is replaced), and Hardness/ files for those screens. Set before Load.
	 */
	static TArray<FString>& ExtraDataDirs();

	const FDinkFrameInfo* FindFrame(int32 Seq, int32 Frame) const;
	/** g_seq[Seq].active: dink.ini defines the sequence. */
	bool SeqExists(int32 Seq) const { return Seq > 0 && FrameCounts.Contains(Seq); }
	/** g_seq[Seq].frame[Frame] as the animator reads it: 1 a picture, 0 end of the animation, -1 wrap to frame 1. */
	int32 FrameCode(int32 Seq, int32 Frame) const;
	/** Delay of a frame (dink.ini set_frame_delay or the sequence default), ms. */
	int32 FrameDelay(int32 Seq, int32 Frame) const;
	/** The screen's hardness for a &vision value (falls back to vision 0); null if the screen has no data. Loaded on first use. */
	const FDinkHardnessMap* GetHardness(int32 Screen, int32 Vision) const;
	/** Tests: replace a screen's hardness (all visions). Null removes the override. */
	void SetHardnessOverride(int32 Screen, TSharedPtr<FDinkHardnessMap> Map);
	/** The screen's tile layer (get_hard_map, D:582: what fill_hardxy and fill_whole_hard copy back); null without data or with a test override. */
	const FDinkHardnessMap* GetTileHardness(int32 Screen) const;
    const std::array<int,100>* GetEditorHardFlags(int32 Screen) const;
	/**
	 * A sequence a script's init("load_sequence_now ...") defines that dink.ini does not (s7-mil.c:13: Seth's pose 580): its hardbox, for every
	 * frame (figure_out, dink.cpp:2335-2344: a sequence not yet active is read from the line, ReadFromLoadSequenceString 2216-2226, and every
	 * frame gets the line's hardbox, LoadSpriteSingleFrame 1899-1922). Only the hardbox is known here (no pictures, no frame count).
	 */
	void AddInitSequence(int32 Seq, const FDinkFrameInfo& Box) { InitSequences.Add(Seq, Box); }
	const FDinkFrameInfo* FindInitSequence(int32 Seq) const { return InitSequences.Find(Seq); }
	/**
	 * figure_out for a sequence that is already active (dink.cpp:2343-2366): the line is read (ReadFromLoadSequenceString, 2165-2226) and
	 * the sequence reloaded (FreeSequence, ReloadSequence 2229), so every picture of it gets the line's hardbox (LoadSpriteSingleFrame,
	 * 1899-1922): left/right from the line when its right > 0, else -/+ a quarter of the picture's width; top/bottom from the line when its
	 * bottom > 0, else -/+ a tenth of its height. Frame delays and special frames stay (the reload does not run setup_anim again, 2025).
	 * dink.ini's boxes are kept to put back (RestoreInitSequences). Returns the number of frames changed (alpha bug A96).
	 */
	int32 ReloadSequenceBoxes(int32 Seq, int32 Left, int32 Top, int32 Right, int32 Bottom);
	/** dink.ini's boxes again for every frame a reload changed, and no init-only sequence (a loaded game applies its own init lines). */
	void RestoreInitSequences();
	/** Time from the start of Seq until its first special (hit) frame shows; INDEX_NONE if it has none. */
	int32 HitFrameDelayMs(int32 Seq) const;
	/** Sum of the sequence's frame delays, ms (0 if the sequence is unknown). */
	int32 SequenceDurationMs(int32 Seq) const;
	const FDinkPlacementInfo* FindPlacement(const FDinkOriginId& Origin) const;
	/** Placements of a screen in placement order. */
	TArray<const FDinkPlacementInfo*> GetPlacementsOnScreen(int32 Screen) const;
	/** The screen's base script (map.dat), None if it has none. */
	FName GetBaseScript(int32 Screen) const { return BaseScripts.FindRef(Screen); }

	int32 NumFrames() const { return Frames.Num(); }
	int32 NumPlacements() const { return Placements.Num(); }

private:
    friend class FDinkHardnessRetainedLegacyOwner;
    mutable TMap<int32,std::array<int,100>> EditorHardFlags;
	static int64 Key(int32 Seq, int32 Frame) { return static_cast<int64>(Seq) * 1000 + Frame; }
	TMap<int64, FDinkFrameInfo> Frames;
	TMap<int32, int32> FrameCounts;
	TMap<FDinkOriginId, FDinkPlacementInfo> Placements;
	TMap<int32, TArray<FDinkOriginId>> ByScreen;
	TMap<int32, FName> BaseScripts;
	TMap<int32, FDinkFrameInfo> InitSequences;
	/** dink.ini's box (left, top, right, bottom) of every frame ReloadSequenceBoxes changed. */
	TMap<int64, FIntRect> ReloadedBoxes;
	/** Screen -> vision -> map (lazy; the files are ~9 KB each). */
	mutable TMap<int32, TMap<int32, TSharedPtr<FDinkHardnessMap>>> Hardness;
	TMap<int32, TSharedPtr<FDinkHardnessMap>> HardnessOverrides;
};

/**
 * The no-spam rule for the player's attack key, in game time. Pure state, no engine access.
 *  - Press while idle: the attack starts now and Dink is locked for the attack's own length.
 *  - Press while locked: remembered (one deep); it starts when the lock ends.
 *  - A held key does nothing more: there is no auto-repeat, at any cadence.
 */
struct DINKNARRATIVE_API FDinkAttackGate
{
	enum class EPress : uint8 { Start, Buffered, Ignored };
	/** The key went down at NowMs. Ignored when it was already down (an OS auto-repeat). */
	EPress Press(double NowMs)
	{
		if (bHeld) return EPress::Ignored;
		bHeld = true;
		if (NowMs >= LockUntilMs) return EPress::Start;
		bBuffered = true;
		return EPress::Buffered;
	}
	void Release() { bHeld = false; }
	/** An attack actually started at NowMs and locks Dink for LockMs. */
	void Started(double NowMs, double LockMs) { LockUntilMs = NowMs + FMath::Max(0., LockMs); bBuffered = false; }
	/** True once when a remembered press is due; the caller starts the attack and calls Started. */
	bool TakeBuffered(double NowMs)
	{
		if (!bBuffered || NowMs < LockUntilMs) return false;
		bBuffered = false;
		return true;
	}
	void Reset() { *this = FDinkAttackGate(); }
	bool IsHeld() const { return bHeld; }
	bool IsLocked(double NowMs) const { return NowMs < LockUntilMs; }
	bool HasBuffered() const { return bBuffered; }
	double GetLockUntilMs() const { return LockUntilMs; }
private:
	double LockUntilMs = -1.;
	bool bHeld = false, bBuffered = false;
};

/** A melee hit waiting for its attack animation's special frame. */
struct DINKNARRATIVE_API FDinkPendingHit
{
	int32 Sprite = 0;
	int32 Seq = 0;
	double AtMs = 0.0;
};

/**
 * The bow being drawn: the engine's attackinfo_struct g_dglos.g_bowStatus (dink.h:367-376), set by the DinkC command
 * activate_bow (dink.cpp:9397-9408), charged and released by process_bow (dink.cpp:14564-14621) from Dink's brain while it is
 * active (dink.cpp:14761-14766), `hitme` set by the 100 ms status timer (dink.cpp:17339-17344).
 */
struct DINKNARRATIVE_API FDinkBowStatus
{
	/** g_bowStatus.active: the bow is drawn; Dink's brain does nothing else (no walking, attack, magic or talk keys). */
	bool bActive = false;
	/** g_bowStatus.script: the script instance blocked in activate_bow (the item's `use`), run on at the release. */
	int32 Instance = 0;
	/** g_bowStatus.hitme: false until the first 100 ms status tick after activate_bow; the pull adds nothing before it. */
	bool bHitMe = false;
	/** g_bowStatus.time: the draw, 0..500 (7 per pull tick). */
	int32 Time = 0;
	/** g_bowStatus.last_power: the draw at the last release (get_last_bow_power). */
	int32 LastPower = 0;
	/** g_bowStatus.pull_wait: engine ms of the next pull (every 10 ms, i.e. every 60 Hz frame). */
	double PullWaitMs = 0.0;
	/** g_bowStatus.wait: engine ms until which a diagonal aim holds against a single key (process_bow, 100 ms, D:14566-14596). */
	double TurnWaitMs = 0.0;
};

/**
 * The original engine's gameplay rules that decide WHEN a script procedure runs, ported from
 * source/dink/dink.cpp onto the director's sprite records (engine pixel space, so they work the same
 * for greybox actors and for virtual sprites in headless tests):
 *
 *  - hit:   run_through_tag_list (D:15460-15596), when an attack animation reaches its special frame;
 *           every live sprite whose hardbox (+5/+5/+5/+10) holds the attacker's position after the
 *           28 px (or sp_range) forward reach; melee damage = DinkRules::ResolveMeleeHit; sets
 *           &missle_source, &enemy_sprite, last_hit and runs `hit`.
 *  - touch: run_through_touch_damage_list (D:15629-15680) for Dink every tick: touch_damage -1 only
 *           runs `touch` (again every tick until the script clears it), > 0 hurts Dink (defense rule)
 *           with 400 ms immunity and runs `touch`.
 *  - push:  walking into hardness in a cardinal direction for 600 ms (D:13526, 14768), then `push`
 *           of scripted sprites whose hardbox +2 holds Dink (run_through_tag_list_push, D:15600).
 *  - damage and death: hurt_thing (D:6656) accumulates damage; each tick the sprite's brain applies it
 *           (pill_brain 9, dragon_brain 10, people_brain 16: hitpoints, `die`, corpse, exp through
 *           add_exp only when Dink dealt the last hit; duck_brain 3: `die` then `duckdie`;
 *           pig_brain 4); Dink loses &life.
 *  - status (every 100 ms while &update_status is 1, D:5836-5963): spell charge, level-up (lraise
 *           `raise`), Dink's death (dinfo `die`).
 *  - items and magic: arm_weapon / add_item / kill_cur_item ... run the item scripts' arm, disarm,
 *           pickup, use, holdingdrop and drop procedures (D:1480-1600, 6915-6955, 7850-7870, 14819, 14941).
 *  - brains (ThinkSprite, D:16790-16880, in DinkBrains.cpp): every non-Dink sprite thinks at the engine's
 *           60 Hz step, gated by sp_timing, and runs its brain: 0 none (follow), 2 bounce, 3 duck, 4 pig,
 *           5/6/7 play once / repeat / play once and vanish, 9 monster (diagonal wander, chase sp_target,
 *           melee with base_attack), 10 dragon (cardinal wander, script ATTACK), 11/17 missile (hardness:
 *           walls stop it, low hardness 2 lets flyers pass, sprite hardboxes run `hit`/`damage`),
 *           12 scale and vanish, 15 shadow, 16 people (sit / walk). Movement is in screen pixels against
 *           the screen's hardness map; the animator advances seq/frame from dink.ini and lands a melee hit on
 *           a special frame (run_through_tag_list). Scripted move/move_stop (the director) take priority.
 *  - the 3D adaptation layer (Adaptation, off unless enabled): telegraphed wind-up, attacker cap.
 *
 * One seedable random source stands in for the C library's rand(): DinkC random(), the combat rolls and
 * set_callback_random draw from it in call order.
 */
UCLASS()
class DINKNARRATIVE_API UDinkGameplay : public UObject
{
	GENERATED_BODY()

public:
	void Init(UDinkStorySubsystem* InStory);
	const FDinkGameplayData& GetData() const { return Data; }
	bool HasData() const { return Data.IsLoaded(); }

    // Explicit staged-world admission only; legacy aggregate collision is never toggled here.
    // Observes original birth/rank phases without changing UE script handles.
    void ResetOriginalSlotHistory();
    void BeginOriginalIdentityScreen(int32 Screen);
    void PrepareLegacyOriginalIdentity(int32 Screen);
    void BindLegacyOriginalIdentity(const FDinkOriginId& Origin,int32 Handle);
    void RebuildOriginalIdentityFromActualSprites();
    bool HasSelectedOriginalHardness() const;
    bool HasOriginalIdentityOnScreen(int32 Screen) const;
    bool BeginOriginalHardnessScreen(int32 Screen, FString& Error, int32 InitialVision=0);
    void RestartOriginalSavedRuntime();
    /** After an original-style load: the armed item's and spell's DISARM on a freshly loaded script, then ARM (load_game, dink.cpp:1435-1439, 1452-1456). */
    void RearmAfterOriginalLoad();
    void FinishLegacyHardnessLoad(int32 Screen) { if(!RequiresOriginalHardnessScreen(Screen))SetHardnessLoading(false); }
    /** dink.ScreenScripts 0 (capture and dev runs): no placement pass will admit a marked screen's projection, so the gate the entry
     *  closed would stay closed for good (Dink held, the story stopped). The screen keeps its legacy hardness instead. */
    void FinishScriptlessHardnessLoad() { HardnessProjection.Reset(); SetHardnessLoading(false); }
    void GateOriginalHardnessTransition() { SetHardnessLoading(true); }
    bool IsHardnessLoading() const { return bHardnessLoading; }
    bool UsesOriginalHardnessProjection(int32 Screen) const;
    bool RequiresOriginalHardnessScreen(int32 Screen) const;
    FDinkOriginId OriginalHardnessOwnerOrigin(const FDinkSprite& Sprite) const;
    bool ValidateOriginalEditorCarry(int32 Screen,int32 Vision,FString& Error) const;
    bool OriginalEditorHardFlag(int32 Screen,int32 Index,int32& Hard) const;
    void ApplyOriginalHardnessVision(int32 Screen,int32 Vision,bool bBackgroundOnly);
    bool PrepareOriginalHardnessPlacements(int32 Screen, FString& Error);
    TArray<int32> OriginalHardnessPlacementOrder(int32 Screen) const;
    void BindOriginalHardnessPlacement(const FDinkOriginId& Origin, int32 Handle);
    bool FinishOriginalHardnessPlacements(int32 Screen, FString& Error);
    int32 EffectiveHardnessPlacementType(const FDinkPlacementInfo& Placement) const;
    void RecordOriginalHardnessBirth(int32 Handle);
    void RecordOriginalHardnessRelease(int32 Handle);
    void RecordOriginalHardnessReactivation(int32 Handle);
    void OriginalHardnessVisionChanged(int32 Vision);
    bool AdmitRuntimeHardness(int32 Screen, int32 Vision, TSharedPtr<DinkHardness::PhysicsOwner> Owner, FString& Error);
    bool GetDisplayedHardnessBox(const FDinkSprite& Sprite, int32& L, int32& T, int32& R, int32& B) const;
    bool RedrawRuntimeHardness(int32 Handle, FString& Error);
    bool RedrawRuntimeHardnessMap(int32 Screen,FString& Error);
    void InvalidateRuntimeHardnessForScreenLoad(bool bResetTransientEditorHard=true);
    /** Release owned world bodies/caches on GI shutdown; never rebuild or admit. */
    void ShutdownRuntimeHardness();
    void RecordEditorHardness(const FDinkOriginId& Origin, int32 Value);
    int32 EditorHardnessPicture(const FDinkOriginId& Origin, bool bSequence, int32 Value);
    bool TryRuntimeHardnessCode(int32 Screen, int32 Vision, int32 MapX, int32 MapY, int32& Code) const;


	// ---- Random ----

	/** Reseeds the default stream (and drops an injected source). */
	void SetRandomSeed(int32 Seed);
	/** Injects a source (tests: FDinkScriptedRandomSource); null restores the seeded stream. */
	void SetRandomSource(TSharedPtr<IDinkRandomSource> Source);
	IDinkRandomSource& Rng();
	/** DinkC random(range, base): (rand() % range) + base; base when range is 0 (dink.cpp "random"). */
	int32 Random(int32 Range, int32 Base);
	/** rand() % N for engine-internal draws (set_callback_random timers). */
	int32 RandomModulo(int32 N) { return N > 0 ? Rng().RandomModulo(N) : 0; }

	// ---- Sprite data ----

	/** Copies map.dat's live-sprite fields onto a placement sprite (place_sprites_game, D:6080-6110). */
	void InitPlacementSprite(FDinkSprite& Sprite) const;
	/**
	 * Presentation only, on every screen entry (legacy and tagged screens alike): a placement whose save holds an editor_type 2-5
	 * shows the picture update_play_changes gives it (editor_seq / editor_frame, D:5829-5830), whether place_sprites_game then draws it
	 * into the background (3, 5: D:6036-6054) or makes it a live sprite born with that picture (2, 4: D:6083ff). The placement actor's
	 * card gets that picture's material at that picture's size and pivot, and its family mesh is looked up from that picture
	 * (UDinkArtFamilySubsystem::SetPlacementPicture). A placement without such an override shows its imported picture again. Fitted
	 * barrels publish their own released picture and are left alone. Nothing here touches hardness, collision or scripts.
	 */
	void PresentPlacementPictures(int32 Screen) const;
	/** One placement actor of PresentPlacementPictures: Seq/Frame is the picture to show; bSaved when it comes from the save. */
	bool PresentPlacementPicture(class ADinkPlaceholderActor& Actor, int32 Seq, int32 Frame, bool bSaved) const;
	/**
	 * Presentation only, during a visit: a placement sprite whose animation shows a new picture (pseq/pframe, ThinkSprite's animator,
	 * D:16956-17060) gets that picture's family mesh when families.json binds that very picture (a sequence-and-frame row): the chest
	 * a hit opens (ch1-*: sp_seq 175, D:hit) lifts its lid as its picture does, not only on the next visit. Pictures without such a
	 * row change nothing (a barrel's break animation keeps its mesh). Hardness, collision and scripts are untouched.
	 */
	void PresentAnimatedPlacement(const FDinkSprite& Sprite) const;
	/**
	 * The DinkC init("load_sequence_now <file> <seq> <speed> <x> <y> <left> <top> <right> <bottom>") line (figure_out, dink.cpp:2318-2366): a
	 * sequence the base data (dink.ini) does not define gets that hardbox for its frames (FDinkGameplayData::AddInitSequence); one it defines
	 * is reloaded with the line's box (FDinkGameplayData::ReloadSequenceBoxes, alpha bug A96). False if the line changes no box.
	 */
	bool ApplyInitLine(const FString& Line);
	/** A loaded game starts from dink.ini's sequences and applies its own init lines again (UDinkDirector::LoadState). */
	void RestoreInitSequences() { Data.RestoreInitSequences(); }
	/** Absolute hardbox of a sprite (getpic(): its current sequence/frame); false if no picture data. */
	bool GetHardbox(const FDinkSprite& Sprite, int32& L, int32& T, int32& R, int32& B) const;
	/** Script set sp_seq: a sequence with a hit frame schedules that sprite's melee test. */
	void OnSequenceSet(int32 Handle, int32 Seq);

	// ---- Player actions (keys, console, tests) ----

	/**
	 * Attack key, pressed and let go at once (a tap): the armed weapon's `use` (D:14819); the hit lands on the animation's hit frame.
	 * False if nothing ran (also while the bow is drawn: Dink's brain only processes the bow then, D:14761-14766).
	 */
	bool PlayerAttack();
	/**
	 * Attack key down (the original's button 1, sjoy.joybit[1]): runs the armed weapon's `use` as PlayerAttack does and keeps the key held.
	 * With the bow armed (item-b1/b2/b3 `use`: activate_bow) the draw grows while the key is held and the arrow leaves on
	 * PlayerAttackRelease (process_bow, D:14564-14621). The input layer binds the key's press and release to these two.
	 */
	bool PlayerAttackPress();
	/** Attack key up (sjoy.letgo[1], D:12091): a drawn bow is released at its next engine frame. */
	void PlayerAttackRelease();
	bool IsAttackHeld() const { return bAttackHeld; }
	/**
	 * Review only (console dink.AttackHold, capture scripts): the attack key goes down as PlayerAttackPress (the armed item's `use`;
	 * with the bow the draw grows while it is held) and comes up again by itself after Seconds of game time (PlayerAttackRelease,
	 * the bow shoots), or at ReviewAttackRelease when Seconds <= 0. Nothing calls it in play or in the probe. Returns what
	 * PlayerAttackPress returned (false: nothing armed, frozen, or the bow already drawn; the key is still held then).
	 */
	bool ReviewAttackHold(double Seconds);
	/** Review only: the held key comes up now (a second dink.AttackHold, or dink.AttackRelease). False if it was not held. */
	bool ReviewAttackRelease();
	/** Review only: game time (ms, the story clock) at which a dink.AttackHold lets go by itself; < 0 when none is pending. */
	double GetReviewReleaseAtMs() const { return ReviewReleaseAtMs; }
	/**
	 * The player's attack key, as the keyboard/gamepad layer reports it (the probe bot and the console keep calling
	 * PlayerAttack/PlayerAttackPress directly and are not gated). One attack per press: holding the key never repeats.
	 * While Dink is still locked in the previous attack (the original's sp_nocontrol: until its sequence has played,
	 * 400 ms for the fists) a press is remembered, one deep, and starts the next attack the moment the lock ends, so
	 * a quick second and third press chain into the combo. Returns true when an attack started on this call.
	 */
	bool InputAttackPressed();
	void InputAttackReleased();
	const FDinkAttackGate& GetAttackGate() const { return AttackGate; }
	/**
	 * Human pace: the share (0..1] of its original speed a sprite moves at, from Content/Dink/Data/Gameplay/npc_pace.json and the
	 * layout scale of its screen, so that townsfolk walk at a walking pace in the remaster's larger rooms. 1 for every sprite that
	 * matches no class, for Dink, and whenever the pace is off (dink.Npc.HumanPace 0, or 1 during automated tests and headless runs).
	 */
	double PaceScale(const FDinkSprite& S) const;
	/** World speed (cm/s) the pace table gives a sprite with this brain/script and sp_speed; 0 when no class matches. */
	double PaceSpeedCm(int32 Brain, FName Script, int32 Speed) const;
	bool IsHumanPaceActive() const;
	/** Length of a sequence's frames in ms (0 if unknown): how long the original keeps Dink in an attack. */
	int32 SequenceDurationMs(int32 Seq) const { return Data.SequenceDurationMs(Seq); }
	/**
	 * True while Dink is held by sp_nocontrol for the sequence a script started (an attack 100 + dir, a spell 320 + dir): the
	 * original's human_brain returns before the movement keys until that sequence has played (dink.cpp:14742, 16958). The
	 * player's own keys follow it (ADinkGreyboxCharacter::SetPlayerHold); nothing in the simulation reads it.
	 */
	bool IsDinkHeldBySequence() const;
	/** sp_nocontrol(1, Value) ran (the director): it holds Dink for the sequence playing now. */
	void OnDinkNoControl(int32 Value);

	// ---- The bow (D:9397-9420, 14564-14621, 17344) ----

	/** Most power a draw reaches (D:14604). */
	static constexpr int32 BowMaxPower = 500;
	/** Power per pull tick once `hitme` is set (D:14603). */
	static constexpr int32 BowPullPerTick = 7;
	/** A pull tick every 10 ms of engine time (D:14602): at the engine's 60 Hz, once a frame. */
	static constexpr double BowPullTickMs = 10.0;
	/** activate_bow (D:9397-9408), from the director: Dink stops (seq 0, pseq 100 + dir, pframe 1) and the bow is drawn for InstanceId. */
	void ActivateBow(int32 InstanceId);
	/** process_bow (D:14564-14621) for one engine frame at TickMs: aim, pull, and the release when the attack key is up. TickBrains calls it first in each frame. */
	void ProcessBow(double TickMs);
	/** The bow block of InstanceId ended without a release (instant mode): the draw so far becomes the last power, the bow is put down. */
	void EndBowBlock(int32 InstanceId);
	bool IsBowActive() const { return Bow.bActive; }
	/** The instance waiting in activate_bow, 0 if the bow is not drawn. */
	int32 GetBowInstance() const { return Bow.bActive ? Bow.Instance : 0; }
	/** The current draw (0..500). */
	int32 GetBowPower() const { return Bow.Time; }
	/** get_last_bow_power (D:9410-9414). */
	int32 GetLastBowPower() const { return Bow.LastPower; }
	const FDinkBowStatus& GetBowStatus() const { return Bow; }
	/** Magic key: the armed spell's `use` when &magic_level >= &magic_cost (D:14941). */
	bool PlayerCastMagic();
	/** The inventory screen's arm (UDinkStorySubsystem::ArmInventorySelection, quick-arm keys) and dink.Arm: item slot N (1-based, &cur_weapon) as arm_weapon does. */
	bool ArmItemSlot(int32 Slot);
	/** The inventory screen's arm and dink.ArmMagic: spell slot N (1-based, &cur_magic) as arm_magic does. */
	bool ArmMagicSlot(int32 Slot);
	/** Per frame from the player controller: Dink walks into hardness (not low hardness) in a numpad direction. */
	/** The first hardness code within Dink's capsule radius + 4 px ahead of him in cardinal Dir (0: none, or not cardinal). */
	int32 BlockingHardnessAhead(int32 Dir) const;
	void UpdatePush(bool bBlockedByHardness, int32 Dir, double NowMs);
	/** New game: runs newgame.c `main` (fists added and armed, as the start button's start-1.c does). */
	void StartNewGame();
	/** Dink's pixel position and screen from the player pawn (PIE); nothing for a virtual Dink. */
	void SyncDinkFromActor();
	/**
	 * SyncDinkFromActor plus Dink's dir from the pawn's facing (the original's dir is where Dink faces). The attack,
	 * magic and talk keys call it before their scripts read sp_dir(1, -1); nothing for a virtual Dink.
	 */
	void SyncDinkFacingFromActor();

	// ---- Engine ports ----

	void RunThroughTagList(int32 Attacker);
	void RunThroughTouchDamageList(int32 H);
	void RunThroughTagListPush(int32 H);
	/**
	 * run_through_tag_list_talk (D:14171): the first sprite (handle order) whose hardbox + 10 px, plus 50 px
	 * (35 up/down) in Dink's facing direction, holds Dink and whose script has `talk`. 0 if none.
	 */
	int32 FindTalkTarget(int32 H);
	/** hurt_thing: defense rule, adds to the sprite's pending damage. Returns the damage added. */
	int32 HurtThing(int32 Target, int32 Damage);
	/**
	 * hurt_thing followed by the original's "if (hurt_thing(...) > 0) random_blood(x, y - 40, h)" (the DinkC hurt command
	 * D:9953-9954, touch damage D:15672-15673). Returns the damage added.
	 */
	int32 HurtAndBleed(int32 Target, int32 Damage);
	/**
	 * Review only (console dink.HurtSprite): what one of Dink's melee blows does to Target in run_through_tag_list
	 * (D:15520-15590), with Damage in place of the strength roll: hit sound, target set when the sprite attacks,
	 * last_hit 1, hurt_thing, random_blood when it hurt, then the sprite's `hit` procedure with &enemy_sprite 1.
	 * A nohit sprite with a script only gets its `hit`. The kill, if any, follows when its brain thinks. Returns the
	 * damage added; -1 when Target is not a live sprite.
	 */
	int32 ReviewBlow(int32 Target, int32 Damage);
	/**
	 * Review only (dink.HurtSprite): true while stop_entire_game(1) holds the world (lraise.c's level-up menu, D:10099-10108).
	 * No brain thinks then (D:17414-17423), so a blow's damage would only pile up on the sprite until the menu is answered:
	 * the console refuses the blow instead. A capture that kills sprites one after the other hits this after the kill that
	 * levels Dink up (SCR_680: the first goblin's 150 exp, 23 Nov 2026).
	 */
	bool IsReviewBlowHeld() const;
	/**
	 * Review only (dink.HurtSprite): the live sprite an argument names. A placement origin (S680_P12), a handle (17), a
	 * script name (s3-mog: the live sprite carrying it, the one nearest Dink on his screen first) or `nearest` (the live
	 * sprite with hitpoints nearest Dink on his screen). Script-made sprites have no origin; this finds them. 0 if none.
	 */
	int32 FindReviewSprite(const FString& Arg) const;
	/** A random_blood call (see FDinkBloodEvent): one draw from the random stream, as the original's, and no trace line. */
	void NoteBlood(int32 Handle, int32 YOffset = 40);
	/** The latest blood events, oldest first (at most MaxBloodEvents). */
	const TArray<FDinkBloodEvent>& GetBloodEvents() const { return BloodEvents; }
	uint32 GetBloodSerial() const { return BloodSerial; }
	static constexpr int32 MaxBloodEvents = 256;
	/** add_exp: only when Dink dealt the last hit unless bAlways (the add_exp command). */
	void AddExp(int32 Amount, int32 Sprite, bool bAlways = false);
	/** Applies pending damage the way each sprite's brain does on its next think. */
	void ProcessDamage();
	/** One 100 ms status update (D:5836): magic charge, level-up, Dink's death. */
	void StatusTick();

	// ---- Item scripts (commands) ----

	/** add_item / add_magic: inventory slot, then the item script's `pickup` (D:6915-6955). */
	int32 AddItem(FName Script, bool bMagic);
	/** arm_weapon / arm_magic: `disarm` of the old script, `arm` of the slot's script (D:7850-7870). */
	void ArmWeapon();
	void ArmMagic();
	/** kill_cur_item (D:1480): disarm, then holdingdrop and drop of the item. */
	void KillCurItem();
	/** kill_this_item (D:1505): drop of that item (holdingdrop and disarm first if armed). */
	void KillThisItem(FName Script);
	int32 GetWeaponInstance() const { return WeaponInstance; }
	int32 GetMagicInstance() const { return MagicInstance; }

	// ---- Brains (DinkBrains.cpp) ----

	/** Run the brains at all (on by default; tests of other rules may switch them off). */
	bool bBrainsEnabled = true;
	/** The 3D adaptation layer (loaded from Content/Dink/Data/AI/adaptation.ini by Init). */
	FDinkAdaptationSettings Adaptation;
	/** One engine frame (the original is locked at 60 fps, D:17300). */
	static constexpr double EngineFrameMs = 1000.0 / 60.0;
	/** Advances the brains by whole engine frames (60 Hz) of game time. */
	void TickBrains(double DeltaMs);
	/**
	 * ThinkSprite (D:16790) for one sprite at engine time TickMs: the sp_timing gate, its brain, the hardness
	 * check of the move it made and its animation (with the special-frame hit). Public so a State Tree task can
	 * drive one sprite; the brains are plain C++ on the director's sprite records.
	 */
	void ThinkSprite(int32 Handle, double TickMs);
	/**
	 * get_hard on Screen for engine pixel X (with the 20 px bar), Y. The map a draw_hard_sprite / draw_hard_map of this screen visit
	 * left (GetLiveHardness) if there is one; else the loaded map, where removed placements' hardboxes read as 0.
	 */
	int32 GetHard(int32 Screen, int32 X, int32 Y) const;
	/** get_distance_and_dir (D:12405, smooth_follow off as in the base game): the larger axis distance; cardinal dir. */
	int32 GetDistanceAndDir(int32 H, int32 H1, int32& OutDir) const;
	/** changedir (D:5596): mx/my from speed and dir, the walk sequence base+dir with the engine's fallbacks. */
	void ChangeDir(FDinkSprite& S, int32 Dir, int32 Base);
	/** automove + move (D:12214, 13520): steps mx/my one pixel at a time, recording the path. */
	void AutoMove(FDinkSprite& S);
	/** check_if_move_is_legal (D:13416): the first hard pixel on the path stops the sprite before it; returns its code. */
	int32 CheckIfMoveIsLegal(FDinkSprite& S);
	/** Sprites (other than Except) winding up or in an attack animation against Target. */
	int32 CountAttackers(int32 Target, int32 Except) const;
	// ---- Hardness the scripts change (sp_hard, draw_hard_sprite, draw_hard_map) ----

	/**
	 * sp_hard on a placement's sprite also sets the placement's flag in the loaded map (dink.cpp:9979-9998: g_smallMap.sprite[sp_index].hard
	 * = the sprite's new value), which draw_hard_* read (fill_hard_sprites D:7016). It lasts until the screen loads again (load_map reads
	 * map.dat). Hard is the inverted engine flag: 0 = hard.
	 */
	void SetPlacementHard(const FDinkOriginId& Origin, int32 Hard);
	/**
	 * draw_hard_sprite (dink.cpp:8089-8104): update_play_changes, then the tile hardness back under the sprite's hardbox (its picture's box at
	 * its position, fill_hardxy D:597-614), then the hardboxes of the background placements (fill_back_sprites D:6832-6895) and of every active
	 * sprite (fill_hard_sprites D:6972-7031) stamped again over the whole map. Also gives the greybox's solid collision the new hardness.
	 */
	void DrawHardSprite(int32 Handle);
	/** draw_hard_map (dink.cpp:8224-8232): update_play_changes, the whole tile layer (fill_whole_hard D:654), fill_hard_sprites, fill_back_sprites. */
	void DrawHardMap(int32 Screen);
	/** The map a draw_hard_* left on Screen in this screen visit (what GetHard reads); null if no script redrew it since the screen loaded. */
	const FDinkHardnessMap* GetLiveHardness(int32 Screen) const;
	/** A screen load (load_map + place_sprites_game build g_hitmap anew, D:5966): drops the redrawn maps and the visit's sp_hard and sp_prop flags. */
	void OnScreenLoaded();
	/**
	 * Physical play layer (doc/remaster/PHYSICAL_PLAY_LAYER.md): in play, Dink's collision, hits and touches follow the drawn 3D
	 * shapes; the 1997 boxes stay for everything else. dink.PhysicalPlay 0 off, 1 auto (on in a rendering game that is not an
	 * automation test), 2 on. Off in the probe and parity tests.
	 */
	bool IsPhysicalPlayActive() const;
	/** One part of the layer (FDinkPhysicalPlaySettings): the layer is active and that part is on (its console variable, else the ini). */
	enum class EPhysicalPlayPart : uint8 { Collision, Touch, Bodies, Hits, CreatureReach };
	bool IsPhysicalPlayPartOn(EPhysicalPlayPart Part) const;
	/** After a screen's entry: with the layer on, the screen's solid collision drops the relaxed hardboxes (Data/Play/relaxed_hardboxes.json). */
	void ApplyPhysicalPlayCollision(int32 Screen);
	FDinkPhysicalPlaySettings& GetPhysicalPlaySettings() { return PhysicalPlay; }
	/**
	 * Creature bodies (bug A21, owner decision of 16 Nov 2026): with the layer on, every living creature body (an actor tagged
	 * DinkCreature whose sprite is active, has a brain and is drawn) carries a player-only blocker (profile DinkPlayerBlock, a box
	 * inside its drawn body), so Dink cannot stand on or inside a pillbug. Only the player capsule meets it: the creature's own moves,
	 * its 1997 touch and hit boxes, missiles and the simulation are unchanged, so it still reaches and bites Dink. While Dink already
	 * overlaps a body (it walked into him) that blocker is off until he is clear, so a body never traps him. With the layer off every
	 * blocker is removed (the probe and parity tests never see one). Called every gameplay tick.
	 */
	void UpdateCreatureBodyBlockers();
	/**
	 * Bug A13 (SP-08, 25 Nov 2026): 1997 parks some placements outside the 600 x 400 playfield (the red knight S241_P03 at map
	 * y 564). The original draws a sprite clipped to the field and stamps hardness only inside it, so a placement whose whole
	 * picture lies outside is never seen and blocks nothing; the remaster put it on the neighbouring screen's ground (a knight
	 * inside a pine). Such a placement actor is drawn by no render pass and its body shapes and player-only blockers collide
	 * with nothing (tag DinkPlayerBlockers::ParkedTag) until its sprite, moved by a script, shows a picture that reaches into
	 * the field again. Presentation and 3D collision only: the actor is not moved or hidden (scripts own those flags) and
	 * the 2D simulation is untouched. Background instances are not covered. dink.ParkedPlacements 0 = the look before.
	 * Called every gameplay tick (and at screen entry).
	 */
	void UpdateParkedPlacements();
	/**
	 * The picture of a sprite at engine (X, Y) (x includes the 20 px status bar) lies wholly outside the 600 x 400 playfield: 1997
	 * draws it with its registration point (OriginX, OriginY) on the sprite's point, scaled by SizePercent (get_box, D:3164-3260).
	 * A picture of no size counts by its point alone.
	 */
	static bool PictureOutsideField(double X, double Y, int32 Width, int32 Height, int32 OriginX, int32 OriginY, int32 SizePercent);
	/** An actor UpdateParkedPlacements keeps out of the render passes and collision now (tests, review). */
	static bool IsParked(const AActor* Actor);
	/** The creature-body blocker of an actor, or null (tests, review). */
	static class UBoxComponent* FindCreatureBodyBlocker(const AActor* Actor);
	/**
	 * place_sprites_game (D:5966-6140) after the base script's main: it runs update_play_changes first (D:5974), so the save's editor_type of
	 * each placement decides whether its hardbox is stamped (removed: no; 2/3: no; 4/5: yes) and with which picture. Where that differs from
	 * map.dat's loaded map, the screen gets that map for GetHard (as a live map whose Base is the baked map) and the greybox's solid collision
	 * follows. Legacy (untagged) screens only; the original-hardness path of tagged screens applies its own editor flags. (Pitfall 77.)
	 */
	void ApplyLoadedPlayChanges(int32 Screen);

	// ---- The placement's prop flag (sp_prop, owner decision OD1 of 9 Nov 2026) ----

	/**
	 * sp_prop on a placement's sprite: g_smallMap.sprite[n].prop = Prop until the screen loads again (load_map reads map.dat anew). No 1997
	 * command writes prop; the remaster's director defines sp_prop to (doc/remaster/verbatim_review.md OD1). What the engine does with the flag:
	 * get_hard reads a stamped hardbox (100 + n) of a placement with prop != 0 as 0, so it is walk-through (dink.cpp:569-575), and special_block
	 * warps Dink when the walk code runs into one with prop == 1 (D:15337-15341, called from D:16906-16909). Here: on a sprite warp (map.dat
	 * prop 1) 0 switches its greybox trigger off (its hardbox stays solid, as a prop-0 placement's stamped hardbox is) and 1 back on; on any other
	 * placement a non-zero prop makes its stamped hardbox walk-through (GetHard, the greybox's solid collision) and warps nowhere: only the 93
	 * map.dat warps have a trigger (the engine would also warp on prop 1 to the placement's warp_map, 0 for most). A value equal to map.dat's
	 * drops the change. Not saved: a load is a screen load.
	 */
	void SetPlacementProp(const FDinkOriginId& Origin, int32 Prop);
	/** The placement's prop now: what sp_prop set in this screen visit, else map.dat's (0 for an unknown placement). */
	int32 GetPlacementProp(const FDinkOriginId& Origin) const;

	/** screenlock(n) (D:10083): the flag, the greybox barriers of Dink's screen; a screen load clears it (D:1016). */
	void SetScreenLock(bool bLocked);
	bool IsScreenLocked() const;
	/** did_player_cross_screen (D:14049): false while the screen is locked (Dink is clamped at the edge). */
	bool CanDinkLeaveScreen() const { return !IsScreenLocked(); }
	/** Engine time of the last brain frame. */
	double GetBrainClockMs() const { return BrainClockMs; }

	// ---- Time ----

	/** Called by the story subsystem every tick before scripts step. bGameStopped (stop_entire_game, A44): only the 100 ms status timer
	 *  runs (D:17339-17346 come before the ThinkSprite loop, D:17414-17423). */
	void Tick(double DeltaMs, double NowMs, bool bGameStopped = false);
	/** Lands every pending hit now (instant mode). */
	void FlushPendingHits();

	// ---- Save ----
	TSharedPtr<FJsonObject> SaveState() const;
	void LoadState(const TSharedPtr<FJsonObject>& State);
	void Reset();

	/** Status updates done (tests). */
	int64 StatusTicks = 0;
	/** Gameplay events in order ("hit S002_P21 by 1", "die 7", "drop 9 heart", ...), for tests and dink.Story. */
	TArray<FString> Events;


private:
	TArray<FDinkBloodEvent> BloodEvents;
	uint32 BloodSerial = 0;
	UDinkDirector* Director() const;
	TArray<int32> LiveSprites(int32 Screen) const;
	void RunProc(int32 Handle, FName Proc);
	void RunInstanceProc(int32 InstanceId, FName Proc);
	int32 NewItemInstance(FName Script);
	void Die(int32 Handle);
	void AddKillSprite(int32 Handle);
	// Brains (DinkBrains.cpp)
	void Animate(FDinkSprite& S, double TickMs);
	void NoBrain(FDinkSprite& S);
	void BounceBrain(FDinkSprite& S);
	void DuckBrain(FDinkSprite& S, double TickMs);
	void PigBrain(FDinkSprite& S, double TickMs);
	void OneTimeBrain(FDinkSprite& S, bool bForReal);
    bool CommitFittedBrain5Background(int32 Handle,FString& Error);
	void RepeatBrain(FDinkSprite& S);
	void PillBrain(FDinkSprite& S, double TickMs);
	void DragonBrain(FDinkSprite& S, double TickMs);
	void MissileBrain(FDinkSprite& S, bool bRepeat);
	void ScaleBrain(FDinkSprite& S);
	void ShadowBrain(FDinkSprite& S);
	void PeopleBrain(FDinkSprite& S, double TickMs);
	void FindAction(FDinkSprite& S, double TickMs);
	bool ProcessFollow(FDinkSprite& S);
	void ProcessTarget(FDinkSprite& S);
	int32 AutoReverse(FDinkSprite& S);
	int32 AutoReverseDiag(FDinkSprite& S);
	/** Adaptation layer: may this sprite start its attack now? Handles the wind-up and the attacker cap. */
	bool AdaptationAllowsAttack(FDinkSprite& S, int32 Target, int32& InOutDir, double TickMs);
	void RunAttackScript(FDinkSprite& S);
	enum class EAuthoredInteraction { Hit, Talk, Touch, Push };
	bool UsesAuthoredGeometry(const FDinkSprite& Attacker, const FDinkSprite& Target) const;
	bool AuthoredActorMoveBlocked(const FDinkSprite& Sprite, const FIntPoint& From, const FIntPoint& To, FQuat* OutFacing = nullptr) const;
	bool AuthoredGeometryMatches(const FDinkSprite& Attacker, const FDinkSprite& Target, EAuthoredInteraction Kind, double* OutDistanceCm = nullptr) const;
	FDinkAuthoredInteractionSettings AuthoredInteraction;
	FDinkPhysicalPlaySettings PhysicalPlay;
	/** Blockers made by UpdateCreatureBodyBlockers (removed when their creature dies or leaves, or the layer goes off). */
	TArray<TWeakObjectPtr<class UBoxComponent>> CreatureBodyBlockers;
	/** UpdateParkedPlacements: the placement actors whose imported picture lies outside the field (found once per world). */
	TArray<TWeakObjectPtr<AActor>> ParkCandidates;
	TWeakObjectPtr<UWorld> ParkCandidatesWorld;
	/** What UpdateParkedPlacements turned off on a parked actor's components (put back exactly when it is drawn again). */
	struct FParkedDraw { bool bMainPass = true, bDepthPass = true, bShadow = true, bIndirect = true, bRayTracing = true; };
	TMap<TWeakObjectPtr<class UPrimitiveComponent>, FParkedDraw> ParkedDraw;
	TMap<TWeakObjectPtr<class UPrimitiveComponent>, uint8> ParkedCollision;
	double NextParkScanSeconds = 0.0;
	/**
	 * The physical play layer decides this interaction by the drawn shapes: Dink's touch, talk or push (part Touch), Dink's blow (part
	 * Hits) or a creature's blow at Dink (part CreatureReach), against a target with drawn geometry. False: the 1997 boxes decide.
	 */
	bool UsesPhysicalPlay(const FDinkSprite& Attacker, const FDinkSprite& Target, EAuthoredInteraction Kind) const;
public:
	/** The physical play layer's box of a drawn body without usable physics (a skinned creature): its mesh's own bounds, turned with it. */
	static FDinkDrawnBody DrawnBodyBox(const UPrimitiveComponent& Component);
	/** A creature's drawn body for the layer: the union of its authored body boxes, else its skinned body's own box, else a visible mesh's. */
	static bool CreatureDrawnBody(const AActor& Actor, FDinkDrawnBody& Out);
	/** Part CreatureReach: a creature's blow at Dink lands at drawn contact (AuthoredGeometryMatches delegates here). */
	bool CreatureReachMatches(const FDinkSprite& Attacker, const FDinkSprite& Target, double* OutDistanceCm = nullptr, bool* OutSightBlocked = nullptr) const;
	/**
	 * missile_brain's overlap test (D:14316-14330): the missile's pixel inside Target's hardbox grown by the missile's sp_range, or a
	 * fitted target's own geometry (FittedMissileMatches). Physical play layer, part CreatureReach (drawn contact for both, owner
	 * decision 19 Nov 2026): a missile at Dink meets his drawn body instead, his capsule grown by sp_range in cm (his 1997 box,
	 * 28 x 18 px plus the range, is about twice the drawn Dink: a fireball that flew past him on screen still burnt him).
	 */
	bool MissileHitsTarget(const FDinkSprite& Missile, const FDinkSprite& Target, int32 Range) const;
	/**
	 * Part CreatureReach: a creature pursuing Dink starts its blow when its drawn reach meets him (facing Dir), not at its 1997
	 * sp_distance (50-60 px: metres in the drawn world, where the blow could only miss). Read by pill_brain's attack test.
	 */
	bool CreatureReachesDink(const FDinkSprite& Creature, int32 Dir, bool* OutSightBlocked = nullptr) const;
	/**
	 * Part CreatureReach on: how far (cm, from its drawn body's centre, in any facing) a creature's blow can reach Dink's capsule's
	 * centre; 0 with the part off or nothing drawn. For a player who keeps out of a foe's reach (the probe bot).
	 */
	double CreatureReachRadiusCm(const FDinkSprite& Creature) const;
	/**
	 * For a player that aims by the 1997 boxes (the probe bot) while the layer is on. LegacyHitBoxContains: the 1997 blow box of an
	 * attacker at pixel (Ax, Ay) facing Dir with sp_range Range contains the target (the box test of RunThroughTagList, D:15460-15527).
	 * DrawnInteractionLands: the layer's test for Dink against Target (a blow if bHit, else a touch) passes now, or the layer does not
	 * decide that interaction (its part is off, or the target keeps its 1997 box), so the 1997 box the bot aimed by decides.
	 * DrawnClosestPoint: the point of Target's drawn geometry closest to From (cm); false if nothing is drawn.
	 * HasPendingHit: Sprite's blow is between its key press and its hit frame. None of these changes any state.
	 */
	bool LegacyHitBoxContains(const FDinkSprite& Target, int32 Ax, int32 Ay, int32 Dir, int32 Range) const;
	bool DrawnInteractionLands(int32 Target, bool bHit) const;
	/**
	 * Physical play layer, part Touch (review of PR #160, 22 Nov 2026, finding 1): no spot for Dink's capsule at the drawn pickup (16
	 * directions, against it and half its pickup reach off, each free of blocking geometry and with nothing solid between it and the
	 * pickup), e.g. a potion drawn against a decoration's player-only hull. Such a pickup is collected by its 1997 touch box.
	 */
	bool PickupUnreachableInPlay(const FDinkSprite& Pickup) const;
	/**
	 * The same for any drawn target, with capsule spots up to MaxGapCm off its drawn body. Dink's blow (part Hits) at a target no
	 * capsule spot within his reach can see (22 Nov 2026: SCR_190's duck-bugs sitting in the low ditch, 2.7 m from the bank) lands by
	 * the 1997 blow box, as without the layer.
	 */
	bool DrawnTargetUnreachableInPlay(const FDinkSprite& Target, double MaxGapCm) const;
	bool DrawnClosestPoint(int32 Target, const FVector& From, FVector& Out) const;
	bool HasPendingHit(int32 Sprite) const { for (const FDinkPendingHit& P : PendingHits) if (P.Sprite == Sprite) return true; return false; }
	/** Milliseconds until Sprite's pending blow reaches its hit frame (negative: none pending). */
	double PendingHitInMs(int32 Sprite) const { double Best = -1.0; for (const FDinkPendingHit& P : PendingHits) if (P.Sprite == Sprite && (Best < 0.0 || P.AtMs - NowMs < Best)) Best = FMath::Max(0.0, P.AtMs - NowMs); return Best; }
private:
	/** Code 100 + n of a placement whose box the player may enter (relaxed_hardboxes.json), with the layer on. */
	bool IsRelaxedForPlayer(int32 Screen, int32 Code) const;
	/** A relaxed wall (PhysicalPlay.Trimmed): Dink's collision keeps its box inside its drawn strip. */
	bool IsTrimmedForPlayer(int32 Screen, int32 Code) const { return Code > 100 && PhysicalPlay.Trimmed.Contains(Screen * 1000 + Code - 100) && IsRelaxedForPlayer(Screen, Code); }
	/**
	 * Review of 22 Nov 2026, finding 5: relaxed_hardboxes.json predates later art changes, so at each screen entry (with the screen's
	 * art in place) a relaxed placement whose drawn footprint has no player-only blocker over it (PR #129's hull: nothing would stop
	 * Dink at the drawn thing) keeps its 1997 box. Keyed screen * 1000 + placement; filled by ApplyPhysicalPlayCollision.
	 */
	TSet<int32> RelaxedWithoutBlocker;
	void CheckRelaxedBlockers(int32 Screen);
	/** A71: a trimmed wall's drawn strip (PhysicalPlay.Feet) from its wall mesh; false if no wall module runs across its 1997 box. */
	bool MeasureWallStrip(int32 Screen, int32 N, const FIntRect& Box, bool bAlongX, const TArray<class UStaticMeshComponent*, TInlineAllocator<64>>& Walls);
public:
	/**
	 * Physical play layer, part Collision: the 1997 hardness Code at map pixel (MapX, MapY) as play reads it. A relaxed placement's
	 * code counts only inside its drawn footprint, a tile code only outside the screen's open tiles (PhysicalPlay.Feet / OpenTiles).
	 * The code itself when the part is off, so the 1997 path is untouched.
	 */
	int32 PlayHardness(int32 Screen, int32 MapX, int32 MapY, int32 Code) const;
	/** An original-hardness screen's source (FDinkRuntimeHardnessSource::Load) with the open tiles cleared from its tile base in play. */
	bool LoadPlayHardnessSource(int32 Screen, const FString& File, int32 Vision, struct FDinkRuntimeHardnessSource& Out, FString& Error) const;
	/** The screen has open tiles (playtest P1) with part Collision on: its low collision is rebuilt without them. */
	bool HasOpenTilesForPlayer(int32 Screen) const;
	/** The screen has sealed gaps (PhysicalPlay.Sealed) with part Collision on: its low collision is rebuilt with them. */
	bool HasSealsForPlayer(int32 Screen) const;
	/** A sealed gap of the screen holds map pixel X, Y (part Collision on). */
	bool IsSealedForPlayer(int32 Screen, int32 MapX, int32 MapY) const;
private:
	int32 CapsuleMarginPixels(const FDinkSprite& Dink) const;
	void Note(const FString& E);
	// Hardness redrawing (DinkGameplay.cpp, "Hardness the scripts change")
	struct FLiveHardness
	{
		/** g_hitmap of the screen after the draws so far. */
		TSharedPtr<FDinkHardnessMap> Map;
		/** What the greybox's baked collision shows: map.dat's loaded map as the importer baked it (no play changes). */
		TArray<uint8> Base;
	};
	FDinkHardnessMap& EnsureLiveHardness(int32 Screen);
	/** The engine's map placement j after update_play_changes (D:5773-5832): active, type, hard flag, picture. False if it does not exist. */
	bool MapPlacement(const FDinkPlacementInfo& P, bool& bActive, int32& Type, int32& Hard, int32& Seq, int32& Frame) const;
	/** add_hardness (D:487-501): the absolute hardbox [L, R) x [T, B) (engine pixels: map x + 20) set to Code, clipped to the map. */
	static void AddHardness(FDinkHardnessMap& Map, int32 L, int32 T, int32 R, int32 B, uint8 Code);
	void FillBackSprites(FDinkHardnessMap& Map, int32 Screen) const;
	void FillHardSprites(FDinkHardnessMap& Map, int32 Screen) const;
	/** The greybox's solid collision of Screen follows the live map (UDinkGreyboxSubsystem::ApplyScreenSolidChanges); no-op without a world. */
	void SyncGreyboxHardness(int32 Screen);
	/** Physical play layer: the screen's low collision without the low hardness of its open tiles (PhysicalPlay.OpenTiles), with its sealed gaps. */
	void SyncGreyboxLowHardness(int32 Screen);
	void RestoreGreyboxHardness();
	TMap<int32, FLiveHardness> LiveHardness;
	/** sp_hard on placement sprites in this screen visit: g_smallMap.sprite[n].hard (D:9997). */
	TMap<FDinkOriginId, int32> VisitPlacementHard;
	/** sp_prop on placement sprites in this screen visit, only where it differs from map.dat: g_smallMap.sprite[n].prop. */
	TMap<FDinkOriginId, int32> VisitPlacementProp;
	/** A stamped hardbox code (100 + n) of Screen that an sp_prop of this visit made walk-through (prop != 0 where map.dat has 0, D:569). */
	bool IsWalkThroughByProp(int32 Screen, int32 Code) const;
	/** map.dat's loaded map of Screen for the current &vision, as the importer baked it into the greybox; false without data. */
	bool BuildBakedCodes(int32 Screen, TArray<uint8>& OutCodes) const;
	/** The loaded map of Screen as the engine holds it after update_play_changes (removed and editor_type 2/3 placements' boxes show the tile
	 * layer, editor_type 4/5 ones are stamped with their saved picture); false without data. */
	bool BuildLoadedCodes(int32 Screen, TArray<uint8>& OutCodes, int32& OutVision) const;

	void SetFact(const TCHAR* Name, int32 Value);
	int32 GetFact(const TCHAR* Name) const;
	bool IsFrozenDink() const;

	UPROPERTY()
	TObjectPtr<UDinkStorySubsystem> Story;

    void SaveEditorPictures(TSharedRef<FJsonObject> State) const;
    void LoadEditorPictures(const TSharedPtr<FJsonObject>& State);
    void RefuseOriginalHardnessProjection();
    bool AdmitRuntimeHardnessFromSourceFile(int32 Screen,int32 Vision,TSharedPtr<DinkHardness::PhysicsOwner> Owner,const FString& SourceFile,FString& Error);
    int32 EffectiveHardnessFlag(const FDinkPlacementInfo& Placement) const;
    void EffectiveHardnessPicture(const FDinkPlacementInfo& Placement, int32& Seq, int32& Frame) const;
    bool BuildHardnessDrawStamps(int32 Screen, int32 Vision, std::vector<DinkHardness::Stamp>& Out, FString& Error, bool bWholeMap=false, FDinkHardnessFitSet* Fits=nullptr) const;
    bool PrepareHardnessFit(const FDinkSprite& Sprite, uint8 Code, bool bPrebirth, FDinkHardnessFitSet& Fits, std::vector<DinkHardness::Stamp>& Runs, bool& Replaced, FString& Error) const;
    bool RefreshOriginalHardnessProp(int32 Screen,FString& Error);
    bool PublishHardnessFitVisuals(const TSharedPtr<FDinkHardnessFitSet>& Before, FString& Error);
    bool FittedMissileMatches(const FDinkSprite& Missile,const FDinkSprite& Target,int32 Range) const;
    bool HasHardnessFitInstance(const FDinkSprite& Sprite) const;
    UPrimitiveComponent* FindHardnessFitPrimitive(const FDinkSprite& Sprite, FString* Error=nullptr) const;
    friend class FDinkHardnessShadowRoundTrip;
    friend class FDinkHardnessRetainedLegacyOwner;
    friend class FDinkHardnessEditorCarryActor;
    friend class FDinkHardnessFittedLifecycle;
    // Read-only access for real-map acceptance; no admission/path override.
    friend class FDinkRealBarrelCheck;
#if WITH_DEV_AUTOMATION_TESTS
    friend class FDinkBarrelAttackNativeDiagnostic; // read-only developer metrology; no gameplay seam
#endif
    friend class FDinkRolloutRuntimeCheck;
    friend class FDinkRolloutBackgroundCheck;
    bool ValidateRetainedLegacyEditorFlags(int32 Screen,FString& Error) const;
    int32 InspectOriginalShadowSlot(int32 Handle) const;
    bool ReserveOriginalEditorSlot(int32 Owner);
    TSharedPtr<FDinkOriginalSlotHistory> OriginalSlotHistory;
    void SetHardnessLoading(bool Loading);
    bool bHardnessLoading=false;
    TSharedPtr<FDinkHardnessProjection> HardnessProjection;
    // Retain registered physical bodies independently of transient map/session lifetime.
    TMap<int32, TSharedPtr<DinkHardness::PhysicsOwner>> HardnessOwners;
    struct FEditorHardnessState { int32 Hard = 0, Seq = 0, Frame = 0; bool bHardSet = false; };
    TMap<FDinkOriginId, FEditorHardnessState> EditorHardness;
    TMap<int64, TSharedPtr<FDinkRuntimeHardnessState>> RuntimeHardness;
    static int64 RuntimeHardnessKey(int32 Screen, int32 Vision)
    { return (static_cast<int64>(Screen) << 32) | static_cast<uint32>(Vision); }
	FDinkGameplayData Data;
	TSharedPtr<IDinkRandomSource> RandomSource;
	/** The seeded stream (RandomSource points at it unless a test injected another source). */
	TSharedPtr<FDinkStreamRandomSource> StreamSource;
	int32 Seed = 1997;
	int32 WeaponInstance = 0;
	int32 MagicInstance = 0;
	int32 DeathInstance = 0;
	TArray<FDinkPendingHit> PendingHits;
	FDinkBowStatus Bow;
	/** The attack key is held (PlayerAttackPress .. PlayerAttackRelease): the original's sjoy.joybit[1]. */
	bool bAttackHeld = false;
	/** A dink.AttackHold with a duration: the story-clock time its key comes up (< 0: none). Review only. */
	double ReviewReleaseAtMs = -1.0;
	FDinkAttackGate AttackGate;
	struct FPaceClass { TArray<int32> Brains; TArray<FName> Scripts; double WalkCm = 120.0, MaxCm = 170.0; };
	TArray<FPaceClass> PaceClasses;
	mutable TMap<int32, double> PaceCmPerPixel;
	void LoadPace();
	/** True while the armed spell's `use` runs: its sp_seq must not be shown as a weapon attack. */
	bool bCastingMagic = false;
	bool StartGatedAttack();
	double NowMs = 0.0;
	double NextStatusMs = 100.0;
	bool bPushActive = false;
	/** Dink's last scripted sequence and when it started (IsDinkHeldBySequence). */
	int32 DinkHoldSeq = 0;
	double DinkHoldSeqStartMs = -1.0;
	bool bDinkNoControlForSeq = false;
	/** draw_damage / add_exp's rising number over a sprite (UDinkFloatingNumbers; presentation only). */
	void ShowFloatingNumber(int32 Handle, int32 Value, bool bExperience) const;
	/** Sets the player pawn's EDinkPlayerHold from the sequence hold and the bow (presentation of the player's keys only). */
	void UpdatePlayerHold();
	int32 PushDir = 0;
	double PushStartMs = 0.0;
	/** Brain clock: engine frames run at BrainClockMs, BrainCarryMs of game time not yet used. */
	double BrainClockMs = 0.0;
	double BrainCarryMs = 0.0;
	/** moveman / lpx / lpy of the sprite thinking now: the pixels its last automove passed (index 0 = start). */
	TArray<FIntPoint> MovePath;
};
