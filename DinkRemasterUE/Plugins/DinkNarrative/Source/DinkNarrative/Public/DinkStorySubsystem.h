#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "DinkInkStory.h"
#include "DinkStorySubsystem.generated.h"

class UGameUserSettings;
class UDinkDirector;
class UDinkGameplay;
class UDinkFactSubsystem;
class UDinkWorldStateSubsystem;
class UDinkSaveGame;
class APawn;
class APlayerController;
class AActor;
class FDinkNarrativeInputProcessor;
class SWidget;
class UGameViewportClient;

/** Life cycle of one script instance. */
enum class EDinkInstanceState : uint8
{
	/** Alive, no procedure running (DinkC instances outlive their procedures: main sets locals, talk reads them). */
	Idle,
	/** Has a procedure to step. */
	Running,
	/** Waiting for a blocking command or a say_stop to finish. */
	Blocked,
	/** Waiting for the player to pick a menu option. */
	Choosing,
	/** Ended (kill_this_task, its sprite removed, screen change, external finished). Removed after the tick. */
	Finished,
};

/** What a blocked instance waits for. */
enum class EDinkBlock : uint8
{
	None,
	/** wait(ms), fades: until NowMs >= BlockUntilMs. */
	Time,
	/** say_stop*: until text BlockRef is gone (timed out or skipped). */
	Say,
	/** move_stop: until sprite BlockRef stops moving. */
	Move,
	/** external(): until instance BlockRef has finished. */
	Child,
	/** draw_screen: one tick. */
	Frame,
	/** wait_for_button / show_bmp: until the player presses the skip key. */
	Button,
	/** activate_bow: until the attack key is let go (UDinkGameplay::ProcessBow runs the script on, dink.cpp:14615-14620). */
	Bow,
};

/**
 * One running DinkC script instance (the engine's rinfo[] entry): a script attached to a sprite,
 * with its own Ink flow (call stack, output, choices) and its own copy of the script's local
 * variables. Several are alive at once, as in the original.
 */
struct DINKNARRATIVE_API FDinkScriptInstance
{
	int32 Id = 0;
	/** Original script name ("s1-h1-m"). */
	FName Script;
	/** Procedure last started ("talk"). */
	FName Procedure;
	/** &current_sprite: the sprite handle the script belongs to (0 = none, e.g. a screen's base script). */
	int32 Sprite = 0;
	/** Owner for screen changes (script_attach): the sprite by default, 1000 = survives screen changes. */
	int32 AttachedTo = 0;
	/** Original screen the instance runs on (coordinates and sp() refer to it). */
	int32 Screen = 0;
	EDinkInstanceState State = EDinkInstanceState::Idle;
	EDinkBlock Block = EDinkBlock::None;
	double BlockUntilMs = 0.0;
	int32 BlockRef = 0;
	/** Instance that called this one with external() and waits for it (0 = none). Ends with its procedure. */
	int32 ParentId = 0;
	bool bEndWithProcedure = false;
	/** sp_active(own sprite, 0) / kill requested: ends at its next stop. */
	bool bKillPending = false;
	/** Ink VAR values that belong to this instance: the script's locals and the pseudo-variables. */
	TMap<FString, int32> Vars;
	/** Title lines and arguments of the menu being built (choice_start / title_start). */
	TArray<FDinkStoryLine> MenuTitle;
	int32 MenuSetY = 0;
	int32 MenuTitleColor = 0;
	/** set_callback_random: procedure, minimum and random part (ms), next firing time. */
	FName CallbackProc;
	int32 CallbackMinMs = 0;
	int32 CallbackRandomMs = 0;
	double NextCallbackMs = 0.0;
	/** Lines executed in total (smoke-run statistics and loop detection). */
	int64 LinesRun = 0;

	FString FlowName() const { return FString::Printf(TEXT("i%d"), Id); }
	bool IsAlive() const { return State != EDinkInstanceState::Finished; }
};

/** A text on screen (the engine's brain-8 text sprite). */
struct DINKNARRATIVE_API FDinkActiveText
{
	/** Text sprite handle (what `int &t = say_xy(...)` receives). */
	int32 Handle = 0;
	/** Speaker handle, 1000 for _xy texts. */
	int32 Owner = 0;
	int32 InstanceId = 0;
	FString Text;
	FString LineId;
	int32 Color = 14;
	double ExpireMs = 0.0;
	/** When the text was shown (its kill timer starts there: kill_timer, dink.cpp:16812); sp_kill counts from it. Not saved (a loaded text keeps ExpireMs). */
	double ShownMs = 0.0;
	bool bBlocking = false;
	bool bXY = false;
	int32 X = 0;
	int32 Y = 0;
	/**
	 * Grows by one with every text put on screen. A text's handle is reused at once (a skipped say_stop's handle goes to the next
	 * line in the same frame), this is not: presentation and input tell two lines apart by it. Not saved, not story state.
	 */
	int32 ShownSerial = 0;
};

/** The menu currently shown (one at a time, like the original's talk menu). */
struct DINKNARRATIVE_API FDinkMenu
{
	int32 InstanceId = 0;
	TArray<FString> TitleLines;
	int32 TitleColor = 0;
	TArray<FDinkStoryChoice> Choices;
	int32 Selected = 0;
};

/**
 * The inventory screen (the original's item screen, process_item, dink.cpp:16409-16636): the magic panel (2 x 4) left of the item
 * panel (4 x 4), a cursor that keeps its place between openings (g_playerInfo.curitem / item_magic), and the whole game paused
 * while it is open (the main loop draws only the item screen, dink.cpp:17361).
 */
struct DINKNARRATIVE_API FDinkInventoryScreen
{
	bool bOpen = false;
	/** The cursor is on the magic panel (item_magic). */
	bool bMagic = false;
	/** 1-based slot under the cursor (curitem): 1-16 items (4 per row), 1-8 spells (2 per row). */
	int32 Cursor = 1;
	/** Real time (FPlatformTime::Seconds) of the last open/close, for the presentation's fade. */
	double ChangedAt = 0.0;
};

/** A show_bmp picture on screen (the original's full-screen bitmap: button6.c's map, tiles\\map1.bmp). */
struct DINKNARRATIVE_API FDinkShownBitmap
{
	/** The script instance that waits for the key (EDinkBlock::Button). */
	int32 InstanceId = 0;
	/** The file the script named ("tiles\\map1.bmp"). */
	FString Name;
	/** Real time it appeared (presentation fade). */
	double Since = 0.0;

	bool IsWorldMap() const { return Name.Contains(TEXT("map"), ESearchCase::IgnoreCase); }
};

/** Pages of the title screen (DinkTitleMenu.cpp). */
enum class EDinkTitlePage : uint8
{
	/** New Game, Continue, Options, Controls, Credits, Quit. */
	Main,
	/** The ten save slots (the original's start-2.c "Continue": load_game(1..10)). */
	Continue,
	/** The keyboard, mouse and gamepad layout. */
	Controls,
	/** What the game contains and whom it is for, before the first game on a machine (REMASTER_PLAN.md: age gate and plain content notice). */
	Notice,
	/** Picture, sound, look and text (DinkOptionsMenu.cpp); also opened over a running game. */
	Options,
	/** Who made the 1997 game, and what the remaster is made of. */
	Credits,
};

/** One row of the options page. */
struct DINKNARRATIVE_API FDinkOptionRow
{
	/** Heading above the row, empty when it belongs to the one before it. */
	FString Group;
	FString Label;
	/** Its value as text; empty for a plain button (Restore defaults, Back). */
	FString Value;
	/** 0..1 for a slider, -1 for a choice. */
	float Fraction = -1.f;
	bool bEnabled = true;
};

/** One save slot as the title's Continue page shows it, read from the slot's UDinkSaveGame. */
struct DINKNARRATIVE_API FDinkTitleSlot
{
	int32 Slot = 0;
	bool bExists = false;
	int32 Level = 0;
	int32 Life = 0;
	int32 LifeMax = 0;
	int32 Gold = 0;
	/** UDinkSaveGame::GameTimeMs: the game clock when it was saved. */
	int64 PlayMs = 0;
	FDateTime SavedAtUtc;
	/** Area of the saved screen (ADinkScreenVolume::AreaName, else its region name), empty when unknown. */
	FString Area;
};

/**
 * The remaster's title screen. The 1997 game draws its title with start.c and start-1..4.c (Start, Continue, Quit); the HD
 * engine, which this remaster follows, skips start.c (`is_base_game`) and shows its own main menu. Here it is shown once
 * when a real game world starts, never under automation, the probe, capture scripts or -NoTitle (UDinkStorySubsystem::
 * ShouldShowTitle), so nothing about the 1997 simulation changes. While it is open no script runs and no story time passes;
 * the new game (newgame.c, as before) starts only when the player picks New Game, and Continue loads a slot as load_game does.
 */
struct DINKNARRATIVE_API FDinkTitleScreen
{
	bool bOpen = false;
	EDinkTitlePage Page = EDinkTitlePage::Main;
	/** Only the options page, over a running game that is paused behind it (UDinkStorySubsystem::OpenOptions). */
	bool bInGame = false;
	/** Highlighted row of the current page. */
	int32 Selected = 0;
	/** Real time (FPlatformTime::Seconds) the screen opened and the page last changed (presentation fades). */
	double OpenedAt = 0.0;
	double PageChangedAt = 0.0;
	/** Real time the screen closed (fade out), -1 while open or never shown. */
	double ClosedAt = -1.0;
	/** The autosave (slot 0) when there is one, then slots 1-10; read when the screen opens and when the Continue page is entered. */
	TArray<FDinkTitleSlot> Slots;
	/** Row rectangles of the last paint in absolute Slate (desktop) coordinates, for mouse hover and clicks; written by the overlay. */
	mutable TArray<FBox2D> RowScreenRects;
	/** Options page: the part of each row that holds the value (slider bar or the two arrows); empty boxes for plain buttons. */
	mutable TArray<FBox2D> ValueScreenRects;

	/** The row under an absolute (desktop) position, INDEX_NONE if none. */
	int32 RowAt(const FVector2D& ScreenPos) const
	{
		for (int32 i = 0; i < RowScreenRects.Num(); ++i)
		{
			if (RowScreenRects[i].IsInside(ScreenPos))
			{
				return i;
			}
		}
		return INDEX_NONE;
	}

	bool AnySave() const { return Slots.ContainsByPredicate([](const FDinkTitleSlot& S) { return S.bExists; }); }
};

/** A line shown on screen, for voice playback and other presentation listeners (UDinkStorySubsystem::OnLineShown). */
struct DINKNARRATIVE_API FDinkLineShown
{
	/** Text sprite handle; the text stays in GetActiveTexts() until it times out, is replaced, killed or skipped. */
	int32 TextHandle = 0;
	/** Speaker sprite handle (1 = Dink, 1000 = an _xy text). */
	int32 Speaker = 0;
	/** Ink line id ("s1-h1-m.talk.005"), empty for engine-made lines. */
	FString LineId;
	/** Display name from Content/Dink/Data/Presentation/speakers.csv ("Mother"), empty when unknown. */
	FString SpeakerName;
	FString Text;
	bool bBlocking = false;
	bool bXY = false;
	/** Story time (GetNowMs) the text appeared and will time out (strlen x 77 ms, at least 2.7 s). */
	double ShownMs = 0.0;
	double ExpireMs = 0.0;
};

DECLARE_MULTICAST_DELEGATE_OneParam(FOnDinkLineShown, const FDinkLineShown&);
DECLARE_MULTICAST_DELEGATE_OneParam(FOnDinkLineSkipped, int32 /*TextHandle*/);
DECLARE_MULTICAST_DELEGATE_OneParam(FOnDinkInventoryToggled, bool /*bOpen*/);

/** One thing that happened, in order (tests, the smoke run, dink.Story). */
struct DINKNARRATIVE_API FDinkNarrativeEvent
{
	double TimeMs = 0.0;
	int32 InstanceId = 0;
	/** say, cmd, title, menu, choose, end, kill, error. */
	FName Kind;
	FString Text;
	FString Detail;
};

/** Statistics of a smoke run of every entry point. */
struct DINKNARRATIVE_API FDinkSmokeReport
{
	int32 EntryPoints = 0;
	int32 Completed = 0;
	int32 HitStepCap = 0;
	/** Ran out of things to do while an instance still waited (should be 0 in stub mode). */
	int32 Stalled = 0;
	/** Of those that hit the cap: still looping through a blocking command (wait, move_stop...: the original's idle loops, which take real time). */
	int32 CapInIdleLoop = 0;
	int32 WithErrors = 0;
	int64 TotalLines = 0;
	int32 SpokenLines = 0;
	int32 Commands = 0;
	int32 Menus = 0;
	TMap<FName, int32> CommandCounts;
	/** "entry: message" for every runtime/director error. */
	TArray<FString> Errors;
	TArray<FString> CappedEntries;
	TArray<FString> StalledEntries;
	int32 SaySkipped = 0;
	TMap<FString, int32> MissingTargets;
	FString ToText() const;
};

/**
 * Owns the one converted Ink story (Content/Dink/Data/Story/dink.json, Inkpot's InkPlusPlus runtime)
 * and runs DinkC script instances on it:
 *
 *  - StartProcedure("s1-h1-m", "talk", Sprite) enters `d_s1_h1_m.on_talk` in that sprite's instance.
 *  - Each instance runs in its own Ink flow (ink 1.1 multi-flow), so an NPC's idle loop, a cutscene
 *    and the player's conversation are alive at the same time. One story = one set of globals, as in
 *    DinkC; script locals are swapped in and out per instance (DESIGN.md 5).
 *  - Every output line is classified: spoken lines go to the presentation (dialogue box), command
 *    lines to UDinkDirector, menus become choices. Blocking commands suspend only their instance.
 *  - Ink VARs and UDinkFactSubsystem are one source of truth: fact changes are pushed into the story,
 *    story assignments are written into the facts (and from there into the player's stats).
 *  - Save/load: the Ink state (all flows), the instances, the sprite handle table and the texts on
 *    screen go into UDinkSaveGame::SubsystemState["narrative"].
 *
 * Console: dink.Run, dink.Say, dink.Fact, dink.Choose, dink.Skip, dink.Story, dink.ScreenScripts.
 */
UCLASS()
class DINKNARRATIVE_API UDinkStorySubsystem : public UGameInstanceSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	UDinkStorySubsystem();

	// USubsystem
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** For tests: set up without a running game instance, using these fact/world-state objects. */
	bool SetupStandalone(UDinkFactSubsystem* InFacts, UDinkWorldStateSubsystem* InWorldState, FString* OutError = nullptr);

	bool IsReady() const { return Story.IsLoaded(); }
	FDinkInkStory& GetStory() { return Story; }
	UDinkDirector* GetDirector() const { return Director; }
	/** The engine's gameplay rules (hit, touch, push, damage and death, items, status update). */
	UDinkGameplay* GetGameplay() const { return Gameplay; }
	UDinkFactSubsystem* GetFacts() const { return Facts.Get(); }
	UDinkWorldStateSubsystem* GetWorldState() const { return WorldState.Get(); }
	virtual UWorld* GetWorld() const override;

	// ---- Running scripts ----

	/** True if the converted story has an entry point for this script procedure. */
	bool HasProcedure(FName Script, FName Procedure) const;

	/**
	 * Starts Procedure of Script for Sprite (a handle, see UDinkDirector). Reuses the instance already
	 * attached to that sprite with that script (its locals survive; the running procedure is abandoned,
	 * as run_script does), otherwise creates one. Args become &arg1..&arg9. Returns the instance ID, 0 if
	 * the story has no such entry (logged).
	 */
	/**
	 * The original's script buttons of Dink's brain (human_brain, dink.cpp:14871-14875, 14985-14993): 5 runs escape.c main (the main menu:
	 * load, restart, quit, continue) attached to 1000, 6 runs button6.c main (the map) attached to Dink. Not while Dink is frozen, a menu
	 * is open or the bow is drawn (14740-14766). False when nothing ran.
	 */
	bool RunPlayerButton(int32 Button);
	int32 StartProcedure(FName Script, FName Procedure, int32 Sprite, const TArray<int32>& Args = {}, int32 Screen = INDEX_NONE, bool bNewInstance = false);

	/** Runs Procedure of the script on the actor's origin component, for that actor's handle. */
	int32 RunForActor(AActor* Actor, FName Procedure);

	/** Relocates an existing instance to Procedure (run_script on a known instance). False if it has no such entry. */
	bool StartProcedureIn(int32 InstanceId, FName Procedure, const TArray<int32>& Args = {});
	/**
	 * The engine's run_script: steps a Running instance now, until it blocks or ends. Safe inside another
	 * instance's command (that instance's locals are swapped out and back). Does nothing for the instance
	 * being stepped. Returns the lines run.
	 */
	int32 RunNow(int32 InstanceId);
	/** load_script(Script, Sprite): a new idle instance without a procedure; Sprite 1000 survives screen changes. 0 if the story lacks the script. */
	int32 CreateDetachedInstance(FName Script, int32 Sprite);

	/** Ends an instance (removes its flow). */
	void KillInstance(int32 InstanceId, const TCHAR* Reason);

	FDinkScriptInstance* FindInstance(int32 InstanceId);
	const TArray<TUniquePtr<FDinkScriptInstance>>& GetInstances() const { return Instances; }
	/** The instance currently attached to Sprite with Script (any script if None). */
	FDinkScriptInstance* FindInstanceForSprite(int32 Sprite, FName Script = NAME_None);
	/** The instance being stepped right now (commands and externals act for it), or null. */
	FDinkScriptInstance* GetCurrentInstance() { return FindInstance(CurrentInstanceId); }

	/** Advances time and steps every runnable instance (what Tick does). */
	void Advance(double DeltaSeconds);

	/**
	 * Steps until no instance can make progress without time passing or input, or MaxLines lines ran.
	 * In instant mode blocking commands complete at once and menus are answered by AutoChooser.
	 * Returns the number of lines executed.
	 */
	int64 RunUntilIdle(int64 MaxLines = 100000);

	double GetNowMs() const { return NowMs; }

	// ---- Presentation state ----
	const TArray<FDinkActiveText>& GetActiveTexts() const { return ActiveTexts; }
	const FDinkMenu* GetActiveMenu() const { return Menu.InstanceId != 0 ? &Menu : nullptr; }
	/** Picks visible option VisibleIndex (0-based) of the active menu. */
	bool Choose(int32 VisibleIndex);
	/** Keyboard menu: move the highlight / pick the highlighted option. */
	void MoveMenuSelection(int32 Delta);
	bool ChooseSelected() { return Choose(Menu.Selected); }
	/** A script waits for the skip key (wait_for_button, show_bmp: EDinkBlock::Button). */
	bool HasButtonWait() const
	{
		return Instances.ContainsByPredicate([](const TUniquePtr<FDinkScriptInstance>& I) { return I->State == EDinkInstanceState::Blocked && I->Block == EDinkBlock::Button; });
	}
	/** The original's skip: ends the blocking texts (and button waits). Returns true if something was skipped. */
	bool SkipDialogue();
	/** Text sprite handle -> text. */
	FDinkActiveText* FindText(int32 Handle);
	void RemoveText(int32 Handle);
	/** Takes a text's sprite out of the sprite table, but only while that handle still is a text sprite (a released handle may belong to a monster by now). */
	void RemoveTextSprite(int32 Handle);
	/**
	 * A full screen build kills every text that is not `live` (kill_last_sprite, dink.cpp:6158-6186, run by BuildScreenBackground's full
	 * rebuild at 6743-6750: a screen load by edge, warp or load_screen/draw_screen, and force_vision at 8497). Only say_stop_xy makes its
	 * text live (7977). Returns how many texts were killed.
	 */
	int32 KillNonLiveTexts();
	/**
	 * sp_kill on a text sets its kill time (dink.cpp:10064-10073: g_sprite[].kill), counted from when it was shown; 0 means never (the
	 * timer test is `kill > 0`, 16811): s3-st2.c's sign stays until a screen build kills it (alpha bug A60). False if Handle is no text.
	 */
	bool SetTextKill(int32 Handle, int32 Ms);
	/** Shows a line for Speaker (handle) the way the director shows spoken lines. Returns the text handle. */
	int32 ShowText(const FDinkStoryLine& Line, int32 Speaker, int32 InstanceId);

	/** The last screen Dink entered that is not indoor (the original's last_map: the map's dot), 0 if none yet. Saved. */
	int32 GetLastOutdoorScreen() const { return LastOutdoorScreen; }

	/** show_bmp: the picture Name is on screen while instance InstanceId waits for the key (called by the director). */
	void NoteShownBitmap(int32 InstanceId, const FString& Name);
	/** The show_bmp picture the player is looking at (its script still waits for the key), null if none. */
	const FDinkShownBitmap* GetShownBitmap() const;
	/** Closes the show_bmp picture: only its script runs on (ThinkShowBmp); blocking lines stay. False if none is up. */
	bool CloseShownBitmap();

	/** Black-screen amount 0..1 (fade_down/fade_up). */
	float GetFadeAlpha() const;

	/**
	 * Voice playback hook (and any other presentation listener): broadcast after a spoken or _xy line has been put on screen,
	 * with its line id and speaker. Listening changes nothing in the story: timing, skips and blocking stay the 1997 engine's.
	 * A recording should follow its text: GetActiveTexts() stays the source of truth for what is still on screen.
	 */
	FOnDinkLineShown OnLineShown;
	/** The player skipped this blocking line (SkipDialogue). */
	FOnDinkLineSkipped OnLineSkipped;
	/** The item screen opened (true) or closed (false): the game is paused while it is open, recordings included. */
	FOnDinkInventoryToggled OnInventoryToggled;

	// ---- Inventory screen (DinkInventoryScreen.cpp) ----

	const FDinkInventoryScreen& GetInventoryScreen() const { return InventoryScreen; }
	bool IsInventoryOpen() const { return InventoryScreen.bOpen; }
	/**
	 * The original opens the item screen from Dink's brain (dink.cpp:14946-14960), which does not read keys while Dink is frozen,
	 * talking (a menu), held by sp_nocontrol (here: locked in an attack) or drawing the bow. Also false before a game has started
	 * and while a screen's hardness is loading.
	 */
	bool CanOpenInventory() const;
	/** Opens the screen and pauses the game (the world, and this subsystem's clock). False when Dink may not act. */
	bool OpenInventory();
	/** Closes the screen and unpauses what OpenInventory paused (the original's Enter, sound 17 unless bSound is false). */
	void CloseInventory(bool bSound = true);
	/** The original's cursor keys (dink.cpp:16488-16620): left from the first item column goes to the magic panel's right column, right from it back. */
	void MoveInventoryCursor(int32 DX, int32 DY);
	/** The attack button on the item screen (dink.cpp:16473-16502, 16547-16567): arms the slot under the cursor; an empty slot does nothing. */
	bool ArmInventorySelection();
	/** Arm item slot N (1-based) as choosing it on the inventory screen does; false if it is empty or Dink may not act. */
	bool QuickArmItemSlot(int32 Slot);

	// ---- Title screen (DinkTitleMenu.cpp) ----

	const FDinkTitleScreen& GetTitleScreen() const { return TitleScreen; }
	bool IsTitleOpen() const { return TitleScreen.bOpen; }
	/**
	 * Whether a game world that is starting shows the title: a game world, not automation / instant mode / a commandlet, no
	 * -NoTitle, no automation or capture script in -ExecCmds, and dink.Title.Enable 1. Never true for the probe or tests.
	 */
	bool ShouldShowTitle() const;
	/** Opens the title over the current world: Dink held still, no scripts, the title camera. False without a player. */
	bool OpenTitle();
	/** Row texts of the current page (presentation and tests). */
	TArray<FString> GetTitleRows() const;
	/** False for rows that do nothing now (Continue without saves, an empty slot). */
	bool IsTitleRowEnabled(int32 Row) const;
	void MoveTitleSelection(int32 Delta);
	/** Highlights Row (mouse hover) if it does something; the move sound when it changes. */
	void HighlightTitleRow(int32 Row);
	/** Picks the highlighted row (Enter / Space / click). */
	bool ConfirmTitle() { return ChooseTitleRow(TitleScreen.Selected); }
	/** Picks row Row (0-based; a digit or a click). False if the row is disabled or out of range. */
	bool ChooseTitleRow(int32 Row);
	/** Esc / Backspace / gamepad B: back to the main page. False on the main page. */
	bool TitleBack();
	void SetTitlePage(EDinkTitlePage Page);
	/** Re-reads slots 1-10 from disk. */
	void RefreshTitleSlots();
	/** The options page over a running game, which stops as for the item screen. False on the title, the item screen or the map. */
	bool OpenOptions();
	void CloseOptions();
	/** Rows of the options page, in order; the last is Back. */
	TArray<FDinkOptionRow> GetOptionRows() const;
	/** Left / right on an option row; bWrap goes round at the end of a choice (Enter). False when nothing changed. */
	bool AdjustOption(int32 Row, int32 Delta, bool bWrap = false);
	/** A click or drag at Fraction (0 left .. 1 right) of a row's value: sets a slider, steps a choice left or right. */
	bool SetOptionAt(int32 Row, float Fraction);
	/** Applies changed picture settings once the player has settled on them (bNow: at once). Runs while the game is paused. */
	void UpdateOptions(bool bNow = false);
	/** Whether the player's last key came from a gamepad: the overlay's key hints then name its buttons. */
	bool IsPadInUse() const { return bPadInUse; }
	void NotePadInUse(bool bPad) { bPadInUse = bPad; }
	/** Whether the menu on screen is the 1997 main menu (escape.c), which carries the hint to the options. */
	bool IsMainMenuUp() const;
	/** Esc, Start or B on the 1997 main menu: chooses the page's own way back ("Continue", "Nevermind"); false when there is none. */
	bool MainMenuBack();
	/** Tests: the picture settings the options page edits (never the user's own under automation), and the content notice on. */
	TWeakObjectPtr<UGameUserSettings> DisplaySettingsForTests;
	bool bContentNoticeForTests = false;
	/** Tests: replaces quitting the application from the title's Quit row. */
	TFunction<void()> OnTitleQuit;

	// ---- Facts ----

	/** Pushes every fact into its Ink VAR (story load, fact reset, load game). */
	void PushAllFactsToInk();

	// ---- Save / load ----

	/** Everything needed to resume mid-conversation, as JSON text. */
	FString SaveStateToJson();
	bool LoadStateFromJson(const FString& Json);
	void CaptureToSave(UDinkSaveGame* Save);
	void RestoreFromSave(const UDinkSaveGame* Save);
	/** The remaster's autosave (DinkAutosave.cpp): its own file beside the ten 1997 slots. Real time of the last one, for the overlay's note. */
	static const TCHAR* AutosaveSlotName();
	bool HasAutosave() const;
	bool Autosave();
	bool LoadAutosave();
	/** Whether nothing is going on: no conversation, cutscene, fight, menu, fade or near death. */
	bool IsCalmForAutosave() const;
	double GetAutosavedAt() const { return AutosavedAt; }
	/** Tests: the autosave file counts under automation too. */
	bool bAutosaveForTests = false;
	/** Defer restart until outside the active script; replaces the world and starts a fresh game.
	 * Returns false in standalone/instant story tests, which have no playable world to reload. */
	bool RequestRestartGame();

	/** All instances and texts gone; Ink state reset; facts pushed again. */
	void ResetRuntime();

	// ---- Interaction ----

	/**
	 * kill_returning_stuff (D:5049-5070): ends the instance's set_callback_random timer. The engine calls it from wait, say_stop,
	 * say_stop_npc, say_stop_xy, say_xy (D:7916, 7948, 7973, 7997, 8043) and when it runs a script's `talk`, `hit` or `damage`
	 * (D:14217, 14266, 14277, 14415, 15541, 15582) or `hit` from hurt() (D:9968).
	 */
	static void KillReturningStuff(FDinkScriptInstance& I);
	/** script_attach (D:8075-8087) rewrites the instance's sprite: &current_sprite follows AttachedTo at once, in the running line too. */
	void SetLiveCurrentSprite(FDinkScriptInstance& I);
	/**
	 * What &current_sprite reads: the instance's sprite field, which script_attach rewrites (D:8075-8087), i.e. AttachedTo. Owner-approved
	 * deviation (A47, 16 Nov 2026): s1-mh-f.c keeps its own sprite after script_attach(1000), so Martridge's scroll shrinks away as its
	 * author wrote (s1-mh-f.c:33-40); in the 1997 binary those sp_* went to 1000 and the scroll stayed on the floor.
	 */
	static int32 CurrentSpriteField(const FDinkScriptInstance& I);
	/** The talk key: runs `talk` of the nearest scripted actor in front of Pawn. True if one started. */
	bool TryTalk(APawn* Pawn);
	/** The last talk TryTalk started: its script instance, and a number that grows with every one (0: none yet). For presentation; not saved. */
	int32 GetTalkInstance() const { return TalkInstance; }
	int32 GetTalkSerial() const { return TalkSerial; }
	/** Screen load (the engine's load_screen + draw_screen): kills scripts of the old screen, runs `main` of the new one. */
	void OnScreenEntered(int32 Screen, bool bForceVisionRebuild=false, int32 InitialVision=0, bool bRestartSavedRuntime=false);
    bool ForceOriginalHardnessVision(FDinkScriptInstance& Caller,int32 Vision);
	/** Run screen and placement `main` procedures when the player enters a screen (dink.ScreenScripts). */
	bool bRunScreenScripts = true;
	/** A new game (no save loaded): newgame.c `main` runs before the first screen's scripts. Set in Initialize. */
	bool bNewGamePending = false;

	// ---- Modes and diagnostics ----

	/** Stub mode: every blocking command completes at once (smoke run, tests). */
	bool bInstantMode = false;
	/** In instant mode: picks a visible option for a menu (0-based); default the first. */
	TFunction<int32(const FDinkMenu&)> AutoChooser;
	/** Lines one instance may run in one step before it is suspended to the next tick (runaway loops). */
	int32 MaxLinesPerStep = 5000;
	/** Record FDinkNarrativeEvent entries (tests and dink.Story). Bounded to the last MaxEvents. */
	bool bRecordEvents = true;
	int32 MaxEvents = 4096;
	TArray<FDinkNarrativeEvent> Events;
	/** Errors reported (Ink runtime, unknown commands...). */
	TArray<FString> ErrorLog;
	/** Log reported errors at Log verbosity instead of Error (smoke run: they go into the report). */
	bool bQuietErrors = false;
	/**
	 * The original's g_dglos.no_running_main (dink.cpp:6812-6814): true only while a screen's base script runs its main during a
	 * screen build (EnterScreen). sp_script then attaches the script but does not run its main on the spot (dink.cpp:8163, 8169):
	 * init_scripts (dink.cpp:11690) runs it once the screen is built, which here is the deferred StartProcedure.
	 */
	bool bNoRunningMain = false;
	/** Seed of the Ink RANDOM state after ResetRuntime. */
	int32 StorySeed = 1997;
	/** Counters since load (smoke-run statistics). */
	int64 StatSpoken = 0;
	int64 StatCommands = 0;
	int64 StatMenus = 0;
	/** Times an instance blocked (wait, move_stop, say_stop, fades, external...). */
	int64 StatBlocks = 0;
	/** Spoken lines the engine would not show (speaker 0, say_stop_npc while the speaker talks). */
	int64 StatSaySkipped = 0;
	/** Things the story asked for that it does not contain ("external emake.medium", "sp_script en-drag"), with counts. */
	TMap<FString, int32> MissingTargets;
	void ReportError(const FString& Message, bool bLogAsError = true);
	void AddEvent(FName Kind, const FString& Text, const FString& Detail = FString());

	/**
	 * Runs every entry point once (all commands stubbed, random choices from Seed, StepCap lines each),
	 * on a fresh story state each, and reports. Resets the runtime afterwards.
	 */
	FDinkSmokeReport RunSmoke(int32 Seed, int32 StepCap, const TArray<FString>* OnlyEntries = nullptr);

	// FTickableGameObject
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool IsTickable() const override { return bAutoTick && IsReady(); }
	virtual ETickableTickType GetTickableTickType() const override { return ETickableTickType::Conditional; }
	virtual bool IsTickableWhenPaused() const override { return false; }
	virtual bool IsTickableInEditor() const override { return false; }
	/**
	 * The game world: the story ticks inside UWorld::Tick with the world's game time (time dilation applied,
	 * nothing while the world is paused), in step with the pawn and the greybox. Without a world (headless
	 * tests) the engine ticks it with its own delta. (It used to return no world, so in PIE it ran on the
	 * editor's undilated real time: `slomo` sped the world up but not the scripts and brains.)
	 */
	virtual UWorld* GetTickableGameObjectWorld() const override { return GetWorld(); }


private:
    friend class FDinkHardnessAdapterTransitions;
    friend class FDinkHardnessMarkedLoadAndVision;
	friend class UDinkDirector;
	friend class UDinkGameplay;

	bool LoadStory(FString* OutError);
	void BindFacts();
	void HandleFactChanged(FName Fact, int32 OldValue, int32 NewValue);
	void HandleFactsReset();
	void HandleInkVariableChanged(const FString& Name, int32 Value);

	FDinkScriptInstance& CreateInstance(FName Script, int32 Sprite, int32 Screen);
	void BeginProcedure(FDinkScriptInstance& Instance, FName Procedure, const FString& Path, const TArray<int32>& Args);
	/** Registers the screen's live placements as sprites (map.dat type 1, not removed, current vision) and runs their `main`. */
	void EnterScreenPlacements(int32 Screen);
	/** PIE: tells the gameplay layer whether the player walks into something (push). */
	void UpdatePlayerPush();
	/** Swap the instance's locals and pseudo-variables into the story / back out. */
	void SwapIn(FDinkScriptInstance& Instance);
	void SwapOut(FDinkScriptInstance& Instance);
	/** Runs lines of one instance until it blocks, chooses, ends or hits MaxLines. Returns lines run. */
	int32 StepInstance(int32 InstanceId, int32 MaxLines);
	void HandleSpokenLine(FDinkScriptInstance& Instance, const FDinkStoryLine& Line);
	/** Unblocks instances whose wait is over. Returns true if any changed. */
	/** bGameStopped (stop_entire_game): only says and children end; waits, moves and frames hold (no process_callbacks, no brains). */
	bool UpdateBlocks(bool bGameStopped = false);
	void FinishInstance(FDinkScriptInstance& Instance, const TCHAR* Reason);
	void RemoveFinishedInstances();
	void OpenMenu(FDinkScriptInstance& Instance);
	void TakeInkErrors(const FDinkScriptInstance* Instance);
	int32 ResolveSpeaker(const FString& SpeakerTag) const;
	void PollScreenChange();

	FDinkInkStory Story;

	UPROPERTY()
	TObjectPtr<UDinkDirector> Director;

	UPROPERTY()
	TObjectPtr<UDinkGameplay> Gameplay;

	/** Fraction of a millisecond not yet passed on to the world-state clock. */
	double ClockCarryMs = 0.0;

	TWeakObjectPtr<UDinkFactSubsystem> Facts;
	TWeakObjectPtr<UDinkWorldStateSubsystem> WorldState;
	FDelegateHandle FactChangedHandle;
	FDelegateHandle FactsResetHandle;
	FDelegateHandle SaveCapturedHandle;
	FDelegateHandle SaveAppliedHandle;
	TSharedPtr<FDinkNarrativeInputProcessor> InputProcessor;
	bool bPadInUse = false;

	/** Stable addresses: instances are only removed between steps (RemoveFinishedInstances). */
	TArray<TUniquePtr<FDinkScriptInstance>> Instances;
	TArray<FDinkActiveText> ActiveTexts;
	FDinkMenu Menu;
	FDinkInventoryScreen InventoryScreen;
	/** The inventory paused the world (and unpauses it on close); false when it was paused already. */
	bool bInventoryPausedWorld = false;
	/** The last show_bmp (GetShownBitmap checks that its script still waits). */
	FDinkShownBitmap ShownBitmap;
	/** The move hold while a choice menu or a show_bmp picture is up (SyncUiMoveHold), on this controller. */
	bool bUiMoveHeld = false;
	TWeakObjectPtr<APlayerController> UiMoveHoldController;
	void SyncUiMoveHold();
	/** The title screen (DinkTitleMenu.cpp). */
	FDinkTitleScreen TitleScreen;
	/** The first real game world has not been looked at for the title yet (set in Initialize). */
	bool bTitleDecisionPending = false;
	/** Where the pawn stood when the title opened: a tool that moves it (dink.Goto) dismisses the title as a new game. */
	FVector TitlePawnStart = FVector::ZeroVector;
	/** The title's camera (a transient actor in the game world) and the point it looks at. */
	TWeakObjectPtr<AActor> TitleCamera;
	FVector TitleFocus = FVector::ZeroVector;
	bool bTitleMusicStarted = false;
	bool bTitleSavedCursor = false;
	/** The options page paused the world, and picture settings wait to be applied since this time (-1: none). */
	bool bOptionsPausedWorld = false;
	double DisplayChangedAt = -1.0;
	UGameUserSettings* GetDisplaySettings() const;
	bool NeedsContentNotice() const;
	/** Highlight of the main page when it opens: Continue when there is a save, else New Game. */
	void ShowMainPage();
	/** Holds Dink and frees the mouse while a title or options page is up, and gives both back. */
	void HoldForPages(APlayerController& PC, bool bHold);
	/** The first game world with a player: decides once whether to show the title. */
	void DecideTitle();
	/** Camera drift, music, and a tool moving the pawn. */
	void UpdateTitle(float DeltaSeconds);
	/** Closes the title and gives Dink back; with bNewGame the newgame start stays pending, otherwise a load follows. */
	void CloseTitle(bool bNewGame);
	void PlaceTitleCamera(double Seconds);
	void PlayInterfaceSound(int32 Sound, int32 Speed);
	/** The Slate overlay that draws texts, menus, the fade and the inventory screen (DinkNarrativeOverlay.cpp), on the current world's game viewport. */
	TSharedPtr<SWidget> Overlay;
	TWeakObjectPtr<UGameViewportClient> OverlayViewport;
	TWeakObjectPtr<UWorld> OverlayWorld;
	void EnsureOverlay();
	void RemoveOverlay();
	/** Travel is asynchronous; never run startup scripts on the dying world. */
	bool HandlePendingRestart();
	bool bRestartRequested = false;
	bool bRestartAwaitingWorld = false;
	TWeakObjectPtr<UWorld> RestartSourceWorld;
	FString RestartMapName;

	int32 NextInstanceId = 1;
	/** FDinkActiveText::ShownSerial of the last text shown. */
	int32 LastTextSerial = 0;
	int32 CurrentInstanceId = 0;
	int32 TalkInstance = 0, TalkSerial = 0;
	bool NoteTalk(int32 InstanceId);
	double NowMs = 0.0;
	/** Guards against echoing a value back to where it came from. */
	bool bSyncingFacts = false;
	bool bAutoTick = false;
	int32 LastScreen = 0;
	/** Dink's freeze and move serials when his pawn was first seen outside LastScreen (NoteScreenCrossing), -1 when not seen. */
	int32 CrossingFreezeSerial = -1;
	int32 CrossingMoveSerial = -1;
	/** The greybox's warp serial at the last screen entry: a different one now means this entry is a warp. */
	int32 SeenWarpSerial = 0;
public:
	/**
	 * The pawn has left LastScreen (seen every Advance, before scripts run; the greybox reports the new screen up to ~0.25 s later):
	 * remembers Dink's freeze and move serials, so the screen entry's load_map clears only what was there before the crossing.
	 * Tests call it directly. Only the first call per crossing counts.
	 */
	void NoteScreenCrossing();
	/** Whether a screen entry is a load_map for Dink (see OnScreenEntered): not force_vision, not the screen a script's load_screen already
	 *  loaded, and not an edge crossing while dink_can_walk_off_screen is set (dink.cpp:14056); a warp is one either way (15724). */
	static bool IsLoadMapEntry(bool bForceVisionRebuild, bool bScriptLoaded, bool bWarped, bool bWalkOffScreen)
	{
		return !bForceVisionRebuild && !bScriptLoaded && (bWarped || !bWalkOffScreen);
	}
	/** Whether the pawn's new screen is NOT entered: an edge crossing while dink_can_walk_off_screen is set loads no screen
	 *  (did_player_cross_screen returns at once, dink.cpp:14056). A warp (15724) and the screen a script's load_screen loaded are entered. */
	static bool IsHeldWalkOff(bool bWalkOffScreen, bool bWarped, bool bScriptLoaded)
	{
		return bWalkOffScreen && !bWarped && !bScriptLoaded;
	}
private:
	int32 LastOutdoorScreen = 0;

	void UpdateAutosave(double DeltaMs);
	/** The game was just saved or loaded: the autosave waits its time again. */
	void NoteSaved();
	/** Puts the autosave on top of a 1997 load menu that has just opened. */
	void OfferAutosave(const FDinkScriptInstance& Instance);
	static bool IsAutosaveChoice(const FDinkStoryChoice& Choice);
	double AutosaveMs = 0.0;
	double AutosaveCalmMs = 0.0;
	double AutosavedAt = -1.0;
	int32 AutosaveScreen = 0;
};
