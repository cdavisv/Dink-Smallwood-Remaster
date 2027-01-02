// The remaster's options page (EDinkTitlePage::Options): on the title, and over a running game with O, F10 or, on the pad, Y
// in the main menu. The 1997 game has no options beyond escape.c's gamepad buttons, so this page is kept out of its scripts: it
// opens beside them, stops the game as the item screen does, and no script or probe can see it. The picture settings are the
// engine's own (UGameUserSettings, saved in GameUserSettings.ini), the rest is FDinkPlayerSettings in the same file.

#include "DinkStorySubsystem.h"
#include "DinkPlayerSettings.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "GameFramework/GameUserSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "Misc/ConfigCacheIni.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"

DEFINE_LOG_CATEGORY_STATIC(LogDinkOptions, Log, All);

namespace
{
	enum class EOption : uint8
	{
		Quality, WindowMode, Resolution, RenderScale, FrameLimit, VSync, Brightness,
		Master, Music, Effects, Voice,
		LookSpeed, InvertLook, TextSize,
		Reset, Back, Num
	};

	/** Changed picture settings wait this long for the next press: a mode switch or a quality rebuild for every step would stutter. */
	constexpr double DisplaySettleSeconds = 0.6;

	const TCHAR* const QualityNames[] = { TEXT("Low"), TEXT("Medium"), TEXT("High"), TEXT("Epic"), TEXT("Cinematic") };
	const TCHAR* const TextSizeNames[] = { TEXT("Normal"), TEXT("Large"), TEXT("Largest") };
	const EWindowMode::Type WindowModes[] = { EWindowMode::WindowedFullscreen, EWindowMode::Fullscreen, EWindowMode::Windowed };
	const TCHAR* const WindowModeNames[] = { TEXT("Borderless"), TEXT("Fullscreen"), TEXT("Window") };
	/** 0 is the project's own choice for the display. */
	const int32 RenderScales[] = { 0, 50, 58, 67, 77, 87, 100 };
	/** 0 is no limit. */
	const int32 FrameLimits[] = { 30, 40, 60, 75, 90, 120, 144, 165, 240, 0 };

	/** The level all quality groups share, -1 when they differ. Not GetOverallScalabilityLevel: that compares the render scale too, which is a row of its own here. */
	int32 QualityLevel(const UGameUserSettings& Display)
	{
		const Scalability::FQualityLevels& Q = Display.ScalabilityQuality;
		for (const int32 Other : { Q.AntiAliasingQuality, Q.ShadowQuality, Q.GlobalIlluminationQuality, Q.ReflectionQuality, Q.PostProcessQuality,
			Q.TextureQuality, Q.EffectsQuality, Q.FoliageQuality, Q.ShadingQuality, Q.LandscapeQuality })
		{
			if (Other != Q.ViewDistanceQuality)
			{
				return -1;
			}
		}
		return Q.ViewDistanceQuality;
	}

	/** Index of the entry nearest to Value (a file may hold any number); 0 only matches 0. */
	template <int32 N>
	int32 Nearest(const int32 (&List)[N], int32 Value)
	{
		int32 Best = INDEX_NONE;
		for (int32 i = 0; i < N; ++i)
		{
			if (List[i] == Value) return i;
			if (List[i] != 0 && Value != 0 && (Best == INDEX_NONE || FMath::Abs(List[i] - Value) < FMath::Abs(List[Best] - Value))) Best = i;
		}
		return FMath::Max(Best, 0);
	}

	/** The next index: round the end with bWrap, else held at it. */
	int32 Step(int32 Index, int32 Delta, int32 Count, bool bWrap)
	{
		return bWrap ? (Index + Delta + Count) % Count : FMath::Clamp(Index + Delta, 0, Count - 1);
	}

	TArray<FIntPoint> Resolutions(const UGameUserSettings& Display)
	{
		TArray<FIntPoint> List;
		if (!GIsAutomationTesting)
		{
			UKismetSystemLibrary::GetSupportedFullscreenResolutions(List);
			if (Display.GetFullscreenMode() == EWindowMode::Windowed || List.IsEmpty())
			{
				TArray<FIntPoint> Windows;
				UKismetSystemLibrary::GetConvenientWindowedResolutions(Windows);
				for (const FIntPoint& R : Windows) List.AddUnique(R);
			}
		}
		else
		{
			List = { FIntPoint(1280, 720), FIntPoint(1920, 1080), FIntPoint(2560, 1440) };
		}
		List.RemoveAll([](const FIntPoint& R) { return R.X < 1024 || R.Y < 576; });
		List.AddUnique(Display.GetScreenResolution());
		List.Sort([](const FIntPoint& A, const FIntPoint& B) { return A.X != B.X ? A.X < B.X : A.Y < B.Y; });
		return List;
	}

	int32 WindowModeIndex(const UGameUserSettings& Display)
	{
		for (int32 i = 0; i < UE_ARRAY_COUNT(WindowModes); ++i) if (WindowModes[i] == Display.GetFullscreenMode()) return i;
		return 0;
	}

	FString Percent(int32 V) { return FString::Printf(TEXT("%d%%"), V); }

	/** A slider's integer, its range and its step; null for the other rows. */
	struct FSlider { int32* Value = nullptr; int32 Min = 0, Max = 100, Step = 5; };

	FSlider SliderOf(EOption Option, FDinkPlayerSettings& P)
	{
		switch (Option)
		{
		case EOption::Brightness: return { &P.Brightness, FDinkPlayerSettings::MinBrightness, FDinkPlayerSettings::MaxBrightness, 5 };
		case EOption::Master: return { &P.MasterVolume };
		case EOption::Music: return { &P.MusicVolume };
		case EOption::Effects: return { &P.EffectsVolume };
		case EOption::Voice: return { &P.VoiceVolume };
		case EOption::LookSpeed: return { &P.LookSpeed, FDinkPlayerSettings::MinLookSpeed, FDinkPlayerSettings::MaxLookSpeed, 10 };
		default: return {};
		}
	}
}

UGameUserSettings* UDinkStorySubsystem::GetDisplaySettings() const
{
	if (GIsAutomationTesting)
	{
		return DisplaySettingsForTests.Get();
	}
	return GEngine ? GEngine->GetGameUserSettings() : nullptr;
}

bool UDinkStorySubsystem::IsMainMenuUp() const
{
	static const FName Escape(TEXT("escape"));
	const FDinkMenu* Shown = GetActiveMenu();
	const FDinkScriptInstance* Instance = Shown ? const_cast<UDinkStorySubsystem*>(this)->FindInstance(Shown->InstanceId) : nullptr;
	return Instance && Instance->Script == Escape;
}

bool UDinkStorySubsystem::MainMenuBack()
{
	if (!IsMainMenuUp()) return false;
	// escape.c's rows that lead back, one on each of its pages
	static const TCHAR* const Back[] = { TEXT("Continue"), TEXT("Nevermind"), TEXT("No, go back!"),
		TEXT("I was just kidding, back to the action, please"), TEXT("Done"), TEXT("Ok") };
	for (int32 Row = Menu.Choices.Num() - 1; Row >= 0; --Row)
	{
		const FString Text = Menu.Choices[Row].Text.TrimStartAndEnd();
		for (const TCHAR* Way : Back)
		{
			if (Text.Equals(Way, ESearchCase::IgnoreCase)) return Choose(Row);
		}
	}
	return false;
}

bool UDinkStorySubsystem::OpenOptions()
{
	if (!IsReady() || TitleScreen.bOpen || InventoryScreen.bOpen || GetShownBitmap() || bNewGamePending)
	{
		return false;
	}
	TitleScreen.bOpen = true;
	TitleScreen.bInGame = true;
	TitleScreen.OpenedAt = FPlatformTime::Seconds();
	TitleScreen.ClosedAt = -1.0;
	SetTitlePage(EDinkTitlePage::Options);
	UWorld* World = GetWorld();
	if (World && World->IsGameWorld())
	{
		if (!World->IsPaused())
		{
			bOptionsPausedWorld = UGameplayStatics::SetGamePaused(World, true);
		}
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			HoldForPages(*PC, true);
		}
	}
	PlayInterfaceSound(18, 22050);
	OnInventoryToggled.Broadcast(true); // the recordings pause with the game, as under the item screen
	return true;
}

void UDinkStorySubsystem::CloseOptions()
{
	if (!TitleScreen.bOpen || !TitleScreen.bInGame)
	{
		return;
	}
	UpdateOptions(/*bNow*/ true);
	TitleScreen.bOpen = false;
	TitleScreen.ClosedAt = FPlatformTime::Seconds();
	if (UWorld* World = GetWorld())
	{
		if (APlayerController* PC = World->GetFirstPlayerController())
		{
			HoldForPages(*PC, false);
		}
		if (bOptionsPausedWorld)
		{
			UGameplayStatics::SetGamePaused(World, false);
		}
	}
	bOptionsPausedWorld = false;
	PlayInterfaceSound(17, 22050);
	OnInventoryToggled.Broadcast(false);
}

TArray<FDinkOptionRow> UDinkStorySubsystem::GetOptionRows() const
{
	FDinkPlayerSettings& Player = FDinkPlayerSettings::Get();
	const UGameUserSettings* Display = GetDisplaySettings();
	TArray<FDinkOptionRow> Rows;
	Rows.SetNum(static_cast<int32>(EOption::Num));
	auto Row = [&Rows](EOption O, const TCHAR* Label, const FString& Value) -> FDinkOptionRow&
	{
		FDinkOptionRow& R = Rows[static_cast<int32>(O)];
		R.Label = Label;
		R.Value = Value;
		return R;
	};
	auto OnOff = [](bool b) { return FString(b ? TEXT("On") : TEXT("Off")); };

	if (Display)
	{
		const int32 Level = QualityLevel(*Display);
		const bool bBorderless = Display->GetFullscreenMode() == EWindowMode::WindowedFullscreen;
		const FIntPoint Size = bBorderless && !GIsAutomationTesting ? Display->GetDesktopResolution() : Display->GetScreenResolution();
		const int32 Scale = FMath::RoundToInt(Display->ScalabilityQuality.ResolutionQuality);
		const int32 Limit = FMath::RoundToInt(Display->GetFrameRateLimit());
		Row(EOption::Quality, TEXT("Quality"), Level >= 0 && Level < UE_ARRAY_COUNT(QualityNames) ? QualityNames[Level] : TEXT("Custom"));
		Row(EOption::WindowMode, TEXT("Window"), WindowModeNames[WindowModeIndex(*Display)]);
		Row(EOption::Resolution, TEXT("Resolution"), FString::Printf(TEXT("%d x %d"), Size.X, Size.Y)).bEnabled = !bBorderless; // borderless is the desktop's
		Row(EOption::RenderScale, TEXT("Render scale"), Scale <= 0 ? TEXT("Automatic") : Percent(Scale));
		Row(EOption::FrameLimit, TEXT("Frame limit"), Limit <= 0 ? FString(TEXT("None")) : FString::FromInt(Limit));
		Row(EOption::VSync, TEXT("Vertical sync"), OnOff(Display->IsVSyncEnabled()));
	}
	else
	{
		const TPair<EOption, const TCHAR*> Missing[] = { { EOption::Quality, TEXT("Quality") }, { EOption::WindowMode, TEXT("Window") }, { EOption::Resolution, TEXT("Resolution") },
			{ EOption::RenderScale, TEXT("Render scale") }, { EOption::FrameLimit, TEXT("Frame limit") }, { EOption::VSync, TEXT("Vertical sync") } };
		for (const TPair<EOption, const TCHAR*>& M : Missing) Row(M.Key, M.Value, TEXT("-")).bEnabled = false;
	}
	Rows[static_cast<int32>(EOption::Quality)].Group = TEXT("PICTURE");

	Row(EOption::Brightness, TEXT("Brightness"), FString());
	Row(EOption::Master, TEXT("Master volume"), FString()).Group = TEXT("SOUND");
	Row(EOption::Music, TEXT("Music"), FString());
	Row(EOption::Effects, TEXT("Effects"), FString());
	Row(EOption::Voice, TEXT("Voices"), FString());
	Row(EOption::LookSpeed, TEXT("Look speed"), FString()).Group = TEXT("PLAY");
	Row(EOption::InvertLook, TEXT("Invert vertical look"), OnOff(Player.bInvertLook));
	Row(EOption::TextSize, TEXT("Text size"), TextSizeNames[Player.TextSize]);
	Row(EOption::Reset, TEXT("Restore defaults"), FString());
	Row(EOption::Back, TEXT("Back"), FString());
	for (int32 i = 0; i < Rows.Num(); ++i)
	{
		if (const FSlider S = SliderOf(static_cast<EOption>(i), Player); S.Value)
		{
			Rows[i].Value = Percent(*S.Value);
			Rows[i].Fraction = static_cast<float>(*S.Value - S.Min) / (S.Max - S.Min);
		}
	}
	return Rows;
}

bool UDinkStorySubsystem::AdjustOption(int32 RowIndex, int32 Delta, bool bWrap)
{
	const TArray<FDinkOptionRow> Rows = GetOptionRows();
	if (!TitleScreen.bOpen || TitleScreen.Page != EDinkTitlePage::Options || Delta == 0 || !Rows.IsValidIndex(RowIndex) || !Rows[RowIndex].bEnabled)
	{
		return false;
	}
	const EOption Option = static_cast<EOption>(RowIndex);
	FDinkPlayerSettings& Player = FDinkPlayerSettings::Get();
	UGameUserSettings* Display = GetDisplaySettings();
	const FString Before = Rows[RowIndex].Value;
	Delta = FMath::Sign(Delta);
	bool bPlayer = true;
	if (const FSlider S = SliderOf(Option, Player); S.Value)
	{
		*S.Value = FMath::Clamp(*S.Value + Delta * S.Step, S.Min, S.Max);
	}
	else switch (Option)
	{
	case EOption::InvertLook: Player.bInvertLook = !Player.bInvertLook; break;
	case EOption::TextSize: Player.TextSize = Step(Player.TextSize, Delta, FDinkPlayerSettings::MaxTextSize + 1, bWrap); break;
	case EOption::Reset:
		if (!bWrap) return false; // only a press, never a stray left or right
		Player.ResetToDefaults();
		if (Display)
		{
			Display->SetToDefaults();
			Display->ScalabilityQuality.ResolutionQuality = 0.f; // the project's own render scale
			Display->SetVSyncEnabled(false); // SetToDefaults leaves it as it is
			if (!GIsAutomationTesting)
			{
				Display->SetScreenResolution(Display->GetDesktopResolution()); // the engine's default is 0 x 0, "the desktop" only at launch
			}
			DisplayChangedAt = FPlatformTime::Seconds();
		}
		Player.Commit();
		PlayInterfaceSound(17, 22050);
		return true;
	case EOption::Back: return false;
	default: bPlayer = false; break;
	}
	if (!bPlayer && Display)
	{
		switch (Option)
		{
		case EOption::Quality:
		{
			// The level sets its own render scale; the player's stays.
			const float Scale = Display->ScalabilityQuality.ResolutionQuality;
			const int32 Level = QualityLevel(*Display);
			Display->SetOverallScalabilityLevel(Level < 0 ? 2 : Step(Level, Delta, UE_ARRAY_COUNT(QualityNames), bWrap));
			Display->ScalabilityQuality.ResolutionQuality = Scale;
			if (!GIsAutomationTesting)
			{
				GConfig->SetBool(TEXT("DinkPerf"), TEXT("FirstRunDone"), true, GGameUserSettingsIni); // the first-run measuring ends here
			}
			break;
		}
		case EOption::WindowMode:
			Display->SetFullscreenMode(WindowModes[Step(WindowModeIndex(*Display), Delta, UE_ARRAY_COUNT(WindowModes), bWrap)]);
			if (Display->GetFullscreenMode() == EWindowMode::WindowedFullscreen && !GIsAutomationTesting)
			{
				Display->SetScreenResolution(Display->GetDesktopResolution());
			}
			break;
		case EOption::Resolution:
		{
			const TArray<FIntPoint> List = Resolutions(*Display);
			Display->SetScreenResolution(List[Step(FMath::Max(0, List.IndexOfByKey(Display->GetScreenResolution())), Delta, List.Num(), bWrap)]);
			break;
		}
		case EOption::RenderScale:
			Display->ScalabilityQuality.ResolutionQuality = RenderScales[Step(Nearest(RenderScales, FMath::RoundToInt(Display->ScalabilityQuality.ResolutionQuality)), Delta, UE_ARRAY_COUNT(RenderScales), bWrap)];
			break;
		case EOption::FrameLimit:
			Display->SetFrameRateLimit(FrameLimits[Step(Nearest(FrameLimits, FMath::RoundToInt(Display->GetFrameRateLimit())), Delta, UE_ARRAY_COUNT(FrameLimits), bWrap)]);
			break;
		case EOption::VSync: Display->SetVSyncEnabled(!Display->IsVSyncEnabled()); break;
		default: return false;
		}
	}
	if (GetOptionRows()[RowIndex].Value == Before)
	{
		return false; // at the end already
	}
	if (bPlayer) Player.Commit();
	else DisplayChangedAt = FPlatformTime::Seconds();
	PlayInterfaceSound(11, 22050);
	return true;
}

bool UDinkStorySubsystem::SetOptionAt(int32 RowIndex, float Fraction)
{
	const TArray<FDinkOptionRow> Rows = GetOptionRows();
	if (!TitleScreen.bOpen || TitleScreen.Page != EDinkTitlePage::Options || !Rows.IsValidIndex(RowIndex) || !Rows[RowIndex].bEnabled)
	{
		return false;
	}
	FDinkPlayerSettings& Player = FDinkPlayerSettings::Get();
	const FSlider S = SliderOf(static_cast<EOption>(RowIndex), Player);
	if (!S.Value)
	{
		return AdjustOption(RowIndex, Fraction < 0.5f ? -1 : 1);
	}
	const int32 Before = *S.Value;
	*S.Value = S.Min + FMath::RoundToInt(FMath::Clamp(Fraction, 0.f, 1.f) * (S.Max - S.Min) / S.Step) * S.Step;
	if (*S.Value == Before)
	{
		return false;
	}
	Player.Commit();
	return true;
}

void UDinkStorySubsystem::UpdateOptions(bool bNow)
{
	if (DisplayChangedAt < 0.0 || (!bNow && FPlatformTime::Seconds() - DisplayChangedAt < DisplaySettleSeconds))
	{
		return;
	}
	DisplayChangedAt = -1.0;
	UGameUserSettings* Display = GetDisplaySettings();
	if (!Display || GIsAutomationTesting)
	{
		return; // tests edit a settings object of their own and never the running picture
	}
	Display->ApplySettings(/*bCheckForCommandLineOverrides*/ false); // saves too
	Display->ConfirmVideoMode();
	UE_LOG(LogDinkOptions, Display, TEXT("Picture settings applied: quality %d, %dx%d mode %d, render scale %.0f, limit %.0f, vsync %d"), QualityLevel(*Display),
		Display->GetScreenResolution().X, Display->GetScreenResolution().Y, static_cast<int32>(Display->GetFullscreenMode()), Display->ScalabilityQuality.ResolutionQuality,
		Display->GetFrameRateLimit(), Display->IsVSyncEnabled() ? 1 : 0);
}
