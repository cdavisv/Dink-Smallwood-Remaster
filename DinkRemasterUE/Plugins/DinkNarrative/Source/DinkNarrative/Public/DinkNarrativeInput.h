#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "Framework/Application/IInputProcessor.h"

class UDinkStorySubsystem;

/**
 * Keyboard, mouse and gamepad for the narrative layer, as a Slate input pre-processor so it needs no input assets. The keyboard
 * and gamepad keys of each action are data, DinkInput::Bindings() (DinkInputBindings.h, with the gamepad layout); the keyboard:
 *
 * Bindings (14 Nov 2026, owner playtest):
 *   E                talk to the nearest scripted placement in front of the player (DinkC `talk`)
 *   F / Left Ctrl /  attack: the armed item's `use` (fists, sword, pig feed...; the original's Ctrl). One attack per press,
 *   left click       however long the key is held (UDinkGameplay::InputAttackPressed); the release lets a drawn bow go.
 *                    A key down that follows an up of the same key within RepeatGuardSeconds is an OS auto-repeat that
 *                    was not flagged as one (X11 sends release+press pairs) and counts as still held. A fast second click
 *                    arrives from Slate as a double-click: it is a press like any other.
 *   Q                cast the armed spell when charged (the original's Shift)
 *   Enter / I        open the inventory (the original's Enter, button 4: dink.cpp:14946-14960)
 *   1-9, 0           quick-arm item slot 1-10 (what choosing it on the inventory screen does) when no menu is open.
 *                    Not in the 1997 game: added at the owner's playtest request (14 Nov 2026, "number-key quick-arm").
 *   Esc / M          the original's main menu (escape.c) and map (button6.c), UDinkStorySubsystem::RunPlayerButton
 *
 * Precedence, first match wins (the console is never touched: nothing acts while it is open):
 *   1. Inventory open:   arrows / WASD / the wheel move the cursor; F, Left Ctrl, Space, gamepad A or X, or left click arm the slot under it
 *                        (the original arms with the attack button, dink.cpp:16473; Space, left click and the digits here
 *                        are the owner's 14 Nov 2026 additions, not 1997 keys); 1-9, 0 arm that item slot;
 *                        Enter, I, Escape or gamepad B close it (the original closes with Enter, dink.cpp:16630). The game is paused.
 *   2. Menu (choice):    Up/Down, W/S or the mouse wheel move the highlight; Enter, Space, E or left click pick it;
 *                        1-9 pick directly.
 *   3. Blocking text or wait_for_button: while Dink is held (frozen in a cutscene, or a wait_for_button) Enter, Space, E,
 *                        gamepad A or left click skip it (the original's skip); while he can move freely only Space and
 *                        gamepad A skip, and the other keys go on to step 4 (owner's playtest decision, 15 Nov 2026).
 *   4. Otherwise:        Enter / I open the inventory when Dink may act (UDinkStorySubsystem::CanOpenInventory: not frozen,
 *                        no bow drawn, not locked in an attack; the original opens it from Dink's brain only); E talks;
 *                        F / Ctrl / left click attack; Q casts; digits quick-arm; Esc / M run escape.c / button6.c.
 * So Enter always does the most immediate thing: close the inventory, pick the option, skip the line, and only then open
 * the inventory. While Dink is frozen in a cutscene with nothing to skip, Enter does nothing (as in the original).
 * Mouse buttons are never consumed: the click still reaches the viewport, which needs it for focus and mouse capture
 * (the camera's mouse look). A click is game input only when it lands on the game viewport (or the viewport holds the
 * mouse capture) AND the viewport already had focus in the active window at the previous frame (AcceptsClick): clicks
 * on editor panels in PIE, on other windows, and the click that activates or focuses the game window do nothing. The
 * wheel likewise acts only over the game viewport. A left click on a menu or a skippable line within
 * MouseConfirmGuardSeconds of it appearing is ignored, so a player hammering the attack button does not pick the first
 * option by accident.
 *
 * The Slate handlers only check that a game world is running and the console is closed, then call the Process*
 * functions, which tests drive directly (they need no world).
 */
class DINKNARRATIVE_API FDinkNarrativeInputProcessor : public IInputProcessor
{
public:
	explicit FDinkNarrativeInputProcessor(UDinkStorySubsystem* InStory) : Story(InStory) {}

	virtual void Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor) override;
	virtual bool HandleKeyDownEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override;
	virtual bool HandleKeyUpEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override;
	virtual bool HandleMouseButtonDownEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseButtonUpEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseButtonDoubleClickEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseWheelOrGestureEvent(FSlateApplication& SlateApp, const FPointerEvent& InWheelEvent, const FPointerEvent* InGestureEvent) override;
	virtual bool HandleMouseMoveEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual const TCHAR* GetDebugName() const override { return TEXT("DinkNarrativeInput"); }

	static constexpr double RepeatGuardSeconds = 0.04;
	/** Clicks this soon after a menu or a skippable line appeared do not pick or skip it (tests set 0). */
	double MouseConfirmGuardSeconds = 0.3;

	/** A key went down (after the world/console checks). True if the narrative layer used it (the key is consumed). */
	bool ProcessKeyDown(const FKey& Key, bool bRepeat = false);
	void ProcessKeyUp(const FKey& Key);
	/** A mouse button went down (a double-click counts as a down). True if it did something; the caller never consumes it. */
	bool ProcessMouseDown(const FKey& Button);
	void ProcessMouseUp(const FKey& Button);
	/**
	 * The title screen (FDinkTitleScreen) takes every key first while it is open: Up/Down, W/S, the d-pad and the wheel move
	 * the highlight (rows that do nothing are skipped); Enter, Space, E, F, gamepad A or a left click on a row pick it; 1-9, 0
	 * pick a row directly; Esc, Backspace or gamepad B go back to the main page. Talk, attack, magic, map and inventory keys
	 * do nothing; any other key (the console key) passes. The mouse highlights the row under it. On the options page Left/Right,
	 * A/D, the d-pad or a click on the value change it, a slider can be dragged, and held keys repeat.
	 */
	bool ProcessTitleKey(const FKey& Key);
	/** A click (bClick) or a move of the mouse at an absolute position while the title is open. True if a row was hit. */
	bool ProcessTitlePointer(const FVector2D& ScreenPos, bool bClick, bool bDrag = false);
	/** Wheel: Delta > 0 is up. True if a menu or the inventory used it. */
	bool ProcessWheel(float Delta);
	/** Tick's release check: a key-up that outlived the repeat guard at Now, or the window lost (no key-up will come), lets the attack go. */
	void UpdateRelease(double Now, bool bAppActive);
	/** Tick's note of what is on screen (a menu, the newest blocking line by its ShownSerial) and since when; the click guard reads it. */
	void ObserveScreen(double Now);
	/** The attack input currently held (F, Left Ctrl or the left mouse button), invalid if none. */
	const FKey& GetAttackKeyDown() const { return AttackKeyDown; }
	/** Tick's focus note: did the game viewport (or a widget inside it) have focus in the active window this frame? */
	void NoteViewportFocus(bool bFocused) { bViewportFocusedAtLastTick = bFocused; }
	/**
	 * The click rule: a mouse button is game input only when it is over the game viewport and the viewport was already
	 * focused at the last tick (Slate ticks the pre-processor after the frame's input, so that is the state before this
	 * click). The click that focuses the window, and clicks on editor panels in PIE, are not.
	 */
	bool AcceptsClick(bool bOverGameViewport) const { return bOverGameViewport && bViewportFocusedAtLastTick; }

private:
	TWeakObjectPtr<UDinkStorySubsystem> Story;
	/** The attack key that is down, and a release that is waiting out the repeat guard. */
	FKey AttackKeyDown;
	double PendingReleaseAt = -1.;
	/** What was on screen last tick, and since when (for the click guard). */
	int32 SeenMenuInstance = 0;
	int32 SeenBlockingText = 0; // FDinkActiveText::ShownSerial, not the reused handle
	double MenuSeenAt = -1.;
	double BlockingTextSeenAt = -1.;
	bool bViewportFocusedAtLastTick = false;
	void ReleaseAttack();
	bool PressAttack(const FKey& Key);
	/** Story ready, a game world, the console closed. */
	bool IsGameInputAllowed() const;
	bool ClickGuarded(double SeenAt) const;
	/** The running world's game viewport widget (null without a world or viewport). */
	TSharedPtr<class SViewport> GameViewportWidget() const;
	bool IsViewportFocused(FSlateApplication& SlateApp) const;
	bool IsOverGameViewport(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) const;
};
