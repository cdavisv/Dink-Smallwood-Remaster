#pragma once

#include "CoreMinimal.h"

/** What a sound belongs to, for the player's volume sliders. */
enum class EDinkVolume : uint8 { Music, Effects, Voice };

/**
 * The player's own settings that UGameUserSettings does not hold: volumes, look, text size, brightness, and whether the content
 * notice was accepted. Saved in [DinkPlayer] of GameUserSettings.ini, apart from the saved games. Presentation only: the 1997
 * simulation, the scripts and the probe never read them. Automation, commandlets and the probe always see the defaults and never
 * write the file, so a developer's own sliders cannot change a test.
 */
struct DINKCORE_API FDinkPlayerSettings
{
	/** Percent. */
	int32 MasterVolume = 100, MusicVolume = 100, EffectsVolume = 100, VoiceVolume = 100;
	/** Mouse and right stick, percent of the default speed. */
	int32 LookSpeed = 100;
	bool bInvertLook = false;
	/** 0 normal, 1 large, 2 largest: dialogue, captions and choices. */
	int32 TextSize = 0;
	/** Percent; 100 leaves the picture as it was graded. */
	int32 Brightness = 100;
	/** The player accepted the content notice on this machine. */
	bool bContentNoticeAccepted = false;

	static constexpr int32 MinLookSpeed = 20, MaxLookSpeed = 300, MinBrightness = 60, MaxBrightness = 140, MaxTextSize = 2;

	/** The settings in force; read from the ini at first use. */
	static FDinkPlayerSettings& Get();
	/** Raised after Commit: running sounds and the picture take the new values. */
	static FSimpleMulticastDelegate& OnChanged();

	/** Clamps, saves (never under automation), applies the brightness and tells the listeners. */
	void Commit();
	/** Everything but the accepted notice back to the defaults. */
	void ResetToDefaults();
	void Clamp();
	/** Volume multiplier of a category with the master in it: a squared slider, and never quite zero, so a loop that was turned down keeps running and can be turned up again. */
	float Gain(EDinkVolume Category) const;
	/** Factor on dialogue text sizes. */
	float TextScale() const { return 1.f + 0.22f * TextSize; }
	/** Reads or writes the section of an ini file (Get and Commit use GameUserSettings.ini). */
	void Load(const FString& Ini);
	void Save(const FString& Ini) const;
	void ApplyBrightness() const;
};
