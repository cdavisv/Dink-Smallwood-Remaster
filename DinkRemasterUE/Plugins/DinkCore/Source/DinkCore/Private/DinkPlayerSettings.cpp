#include "DinkPlayerSettings.h"
#include "DinkCoreModule.h"
#include "Engine/Engine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/DelayedAutoRegister.h"

namespace
{
	const TCHAR* const Section = TEXT("DinkPlayer");

	bool UsesFile()
	{
		return GConfig && !GIsAutomationTesting && !IsRunningCommandlet() && !GIsEditor;
	}
}

FDinkPlayerSettings& FDinkPlayerSettings::Get()
{
	static FDinkPlayerSettings Settings;
	static bool bLoaded = false;
	if (!bLoaded && UsesFile())
	{
		bLoaded = true;
		Settings.Load(GGameUserSettingsIni);
	}
	return Settings;
}

FSimpleMulticastDelegate& FDinkPlayerSettings::OnChanged()
{
	static FSimpleMulticastDelegate Delegate;
	return Delegate;
}

void FDinkPlayerSettings::Clamp()
{
	for (int32* Volume : { &MasterVolume, &MusicVolume, &EffectsVolume, &VoiceVolume }) *Volume = FMath::Clamp(*Volume, 0, 100);
	LookSpeed = FMath::Clamp(LookSpeed, MinLookSpeed, MaxLookSpeed);
	TextSize = FMath::Clamp(TextSize, 0, MaxTextSize);
	Brightness = FMath::Clamp(Brightness, MinBrightness, MaxBrightness);
}

void FDinkPlayerSettings::Load(const FString& Ini)
{
	GConfig->GetInt(Section, TEXT("MasterVolume"), MasterVolume, Ini);
	GConfig->GetInt(Section, TEXT("MusicVolume"), MusicVolume, Ini);
	GConfig->GetInt(Section, TEXT("EffectsVolume"), EffectsVolume, Ini);
	GConfig->GetInt(Section, TEXT("VoiceVolume"), VoiceVolume, Ini);
	GConfig->GetInt(Section, TEXT("LookSpeed"), LookSpeed, Ini);
	GConfig->GetBool(Section, TEXT("InvertLook"), bInvertLook, Ini);
	GConfig->GetInt(Section, TEXT("TextSize"), TextSize, Ini);
	GConfig->GetInt(Section, TEXT("Brightness"), Brightness, Ini);
	GConfig->GetBool(Section, TEXT("ContentNoticeAccepted"), bContentNoticeAccepted, Ini);
	Clamp(); // a hand-edited file
}

void FDinkPlayerSettings::Save(const FString& Ini) const
{
	GConfig->SetInt(Section, TEXT("MasterVolume"), MasterVolume, Ini);
	GConfig->SetInt(Section, TEXT("MusicVolume"), MusicVolume, Ini);
	GConfig->SetInt(Section, TEXT("EffectsVolume"), EffectsVolume, Ini);
	GConfig->SetInt(Section, TEXT("VoiceVolume"), VoiceVolume, Ini);
	GConfig->SetInt(Section, TEXT("LookSpeed"), LookSpeed, Ini);
	GConfig->SetBool(Section, TEXT("InvertLook"), bInvertLook, Ini);
	GConfig->SetInt(Section, TEXT("TextSize"), TextSize, Ini);
	GConfig->SetInt(Section, TEXT("Brightness"), Brightness, Ini);
	GConfig->SetBool(Section, TEXT("ContentNoticeAccepted"), bContentNoticeAccepted, Ini);
	GConfig->Flush(false, Ini);
}

void FDinkPlayerSettings::Commit()
{
	Clamp();
	if (UsesFile())
	{
		Save(GGameUserSettingsIni);
		ApplyBrightness();
	}
	OnChanged().Broadcast();
}

void FDinkPlayerSettings::ResetToDefaults()
{
	const bool bAccepted = bContentNoticeAccepted;
	*this = FDinkPlayerSettings();
	bContentNoticeAccepted = bAccepted;
}

float FDinkPlayerSettings::Gain(EDinkVolume Category) const
{
	const int32 Own = Category == EDinkVolume::Music ? MusicVolume : Category == EDinkVolume::Voice ? VoiceVolume : EffectsVolume;
	const float Linear = (MasterVolume / 100.f) * (Own / 100.f);
	return FMath::Max(Linear * Linear, 0.001f);
}

void FDinkPlayerSettings::ApplyBrightness() const
{
	if (GEngine) GEngine->DisplayGamma = 2.2f * Brightness / 100.f;
}

static FDelayedAutoRegisterHelper GDinkPlayerSettingsStart(EDelayedRegisterRunPhase::EndOfEngineInit, []
{
	// 100 leaves the engine's own value alone (the `gamma` console command and capture scripts).
	if (UsesFile() && FDinkPlayerSettings::Get().Brightness != 100) FDinkPlayerSettings::Get().ApplyBrightness();
});
