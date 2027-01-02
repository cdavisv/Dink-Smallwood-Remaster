#include "DinkStorySubsystem.h"
#include "DinkPerfScope.h"
#include "DinkScreenIndex.h"
#include "Components/PrimitiveComponent.h"
#include "Hardness/DinkFamilyCollisionFit.h"
#include "DinkDirector.h"
#include "DinkAudioSubsystem.h"
#include "DinkGameplay.h"
#include "DinkCollision.h"
#include "Hardness/DinkHardnessActivation.h"
#include "DinkNarrativeInput.h"
#include "DinkNarrativeOverlay.h"
#include "DinkFactSubsystem.h"
#include "DinkOriginComponent.h"
#include "DinkPresentationData.h"
#include "DinkSaveGame.h"
#include "DinkSaveSubsystem.h"
#include "DinkWorldStateSubsystem.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Greybox/DinkScreenVolume.h"
#include "Dom/JsonObject.h"
#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Policies/CondensedJsonPrintPolicy.h"

namespace
{
	const FName NAME_Narrative(TEXT("narrative"));
	const FName NAME_Talk(TEXT("talk"));
	const FName NAME_Main(TEXT("main"));
	const FName NAME_Vision(TEXT("vision"));
	const FName NAME_PlayerMap(TEXT("player_map"));
}

UDinkStorySubsystem::UDinkStorySubsystem()
{
}

void UDinkStorySubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	Collection.InitializeDependency<UDinkFactSubsystem>();
	Collection.InitializeDependency<UDinkWorldStateSubsystem>();
	Collection.InitializeDependency<UDinkSaveSubsystem>();

	UGameInstance* GameInstance = GetGameInstance();
	FString Error;
	if (!SetupStandalone(GameInstance->GetSubsystem<UDinkFactSubsystem>(), GameInstance->GetSubsystem<UDinkWorldStateSubsystem>(), &Error))
	{
		UE_LOG(LogDinkNarrative, Error, TEXT("story not loaded: %s (run Scripts/sync_story.py)"), *Error);
		return;
	}
	if (UDinkSaveSubsystem* Saves = GameInstance->GetSubsystem<UDinkSaveSubsystem>())
	{
		SaveCapturedHandle = Saves->OnSnapshotCaptured.AddUObject(this, &UDinkStorySubsystem::CaptureToSave);
		SaveAppliedHandle = Saves->OnSnapshotApplied.AddUObject(this, &UDinkStorySubsystem::RestoreFromSave);
	}
	bNewGamePending = true;
	if (!IsRunningCommandlet())
	{
		// The first game world with a player decides whether the title is shown (ShouldShowTitle: never in tests or the probe).
		bTitleDecisionPending = true;
		bAutoTick = true;
		if (FSlateApplication::IsInitialized())
		{
			InputProcessor = MakeShared<FDinkNarrativeInputProcessor>(this);
			FSlateApplication::Get().RegisterInputPreProcessor(InputProcessor);
		}
	}
}

void UDinkStorySubsystem::Deinitialize()
{
	if (Gameplay) Gameplay->ShutdownRuntimeHardness();
	bAutoTick = false;
	RemoveOverlay();
	if (InputProcessor.IsValid() && FSlateApplication::IsInitialized())
	{
		FSlateApplication::Get().UnregisterInputPreProcessor(InputProcessor);
	}
	InputProcessor.Reset();
	if (UGameInstance* GameInstance = GetGameInstance())
	{
		if (UDinkSaveSubsystem* Saves = GameInstance->GetSubsystem<UDinkSaveSubsystem>())
		{
			Saves->OnSnapshotCaptured.Remove(SaveCapturedHandle);
			Saves->OnSnapshotApplied.Remove(SaveAppliedHandle);
		}
	}
	if (UDinkFactSubsystem* F = Facts.Get())
	{
		F->OnAnyFactChangedNative.Remove(FactChangedHandle);
		F->OnFactsResetNative.Remove(FactsResetHandle);
	}
	Super::Deinitialize();
}

bool UDinkStorySubsystem::SetupStandalone(UDinkFactSubsystem* InFacts, UDinkWorldStateSubsystem* InWorldState, FString* OutError)
{
	Facts = InFacts;
	WorldState = InWorldState;
	if (!Gameplay)
	{
		Gameplay = NewObject<UDinkGameplay>(this, TEXT("Gameplay"));
		Gameplay->Init(this);
	}
	if (!Director)
	{
		Director = NewObject<UDinkDirector>(this, TEXT("Director"));
		Director->Init(this);
	}
	if (!LoadStory(OutError))
	{
		return false;
	}
	BindFacts();
	PushAllFactsToInk();
	return true;
}

UWorld* UDinkStorySubsystem::GetWorld() const
{
	const UGameInstance* GameInstance = Cast<UGameInstance>(GetOuter());
	return GameInstance ? GameInstance->GetWorld() : nullptr;
}

bool UDinkStorySubsystem::LoadStory(FString* OutError)
{
	FString Json, Names;
	const FString JsonPath = FDinkInkStory::GetDataPath(TEXT("dink.json"));
	const FString NamesPath = FDinkInkStory::GetDataPath(TEXT("names.csv"));
	if (!FFileHelper::LoadFileToString(Json, *JsonPath) || !FFileHelper::LoadFileToString(Names, *NamesPath))
	{
		if (OutError)
		{
			*OutError = FString::Printf(TEXT("cannot read %s or %s"), *JsonPath, *NamesPath);
		}
		return false;
	}
	const double Start = FPlatformTime::Seconds();
	if (!Story.Load(Json, Names, OutError))
	{
		return false;
	}
	Director->BindExternals(Story);
	Story.OnIntVariableChanged = [this](const FString& Name, int32 Value) { HandleInkVariableChanged(Name, Value); };
	Story.ResetState(StorySeed); // never the C library's unseeded rand(): same seed, same story
	UE_LOG(LogDinkNarrative, Log, TEXT("story loaded: ink v%d, %d knots, %d entry points, %d globals in %.0f ms"),
		Story.GetInkVersion(), Story.Names().ScriptToKnot.Num(), Story.Names().Entries.Num(), Story.Names().GlobalToInk.Num(),
		(FPlatformTime::Seconds() - Start) * 1000.0);
	return true;
}

// ---------------------------------------------------------------------------------------------
// Facts <-> Ink

void UDinkStorySubsystem::BindFacts()
{
	UDinkFactSubsystem* F = Facts.Get();
	if (!F || FactChangedHandle.IsValid())
	{
		return;
	}
	FactChangedHandle = F->OnAnyFactChangedNative.AddUObject(this, &UDinkStorySubsystem::HandleFactChanged);
	FactsResetHandle = F->OnFactsResetNative.AddUObject(this, &UDinkStorySubsystem::HandleFactsReset);
}

void UDinkStorySubsystem::PushAllFactsToInk()
{
	UDinkFactSubsystem* F = Facts.Get();
	if (!F || !Story.IsLoaded())
	{
		return;
	}
	TGuardValue<bool> Guard(bSyncingFacts, true);
	for (const TPair<FName, FString>& Pair : Story.Names().GlobalToInk)
	{
		Story.SetInt(Pair.Value, F->GetFact(Pair.Key));
	}
}

void UDinkStorySubsystem::HandleFactChanged(FName Fact, int32 OldValue, int32 NewValue)
{
	// Side effects of engine-bound facts, whoever wrote them.
	if (Fact == NAME_Vision)
	{
        if (Gameplay) Gameplay->OriginalHardnessVisionChanged(NewValue);
		if (UWorld* World = GetWorld();World&&DinkHardness::ApplyFactVisionImmediately(Gameplay&&Gameplay->RequiresOriginalHardnessScreen(Director->GetCurrentScreen())))
		{
			if (UDinkGreyboxSubsystem* Greybox = World->GetSubsystem<UDinkGreyboxSubsystem>())
			{
				Greybox->SetScreenVision(Director->GetCurrentScreen(), NewValue);
			}
		}
	}
	if (bSyncingFacts || !Story.IsLoaded())
	{
		return;
	}
	if (const FString* InkName = Story.Names().GlobalToInk.Find(Fact))
	{
		TGuardValue<bool> Guard(bSyncingFacts, true);
		Story.SetInt(*InkName, NewValue);
	}
}

void UDinkStorySubsystem::HandleFactsReset()
{
	PushAllFactsToInk();
}

void UDinkStorySubsystem::HandleInkVariableChanged(const FString& Name, int32 Value)
{
	if (bSyncingFacts)
	{
		return;
	}
	if (const FName* Fact = Story.Names().InkToGlobal.Find(Name))
	{
		if (UDinkFactSubsystem* F = Facts.Get())
		{
			TGuardValue<bool> Guard(bSyncingFacts, true);
			F->SetFact(*Fact, Value);
		}
	}
}

// ---------------------------------------------------------------------------------------------
// Instances

bool UDinkStorySubsystem::HasProcedure(FName Script, FName Procedure) const
{
	return Story.IsLoaded() && Story.Names().HasEntry(Script, Procedure);
}

FDinkScriptInstance* UDinkStorySubsystem::FindInstance(int32 InstanceId)
{
	if (InstanceId == 0)
	{
		return nullptr;
	}
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (I->Id == InstanceId)
		{
			return I.Get();
		}
	}
	return nullptr;
}

FDinkScriptInstance* UDinkStorySubsystem::FindInstanceForSprite(int32 Sprite, FName Script)
{
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (I->IsAlive() && I->Sprite == Sprite && I->ParentId == 0 && !I->bEndWithProcedure && (Script.IsNone() || I->Script == Script))
		{
			return I.Get();
		}
	}
	return nullptr;
}

FDinkScriptInstance& UDinkStorySubsystem::CreateInstance(FName Script, int32 Sprite, int32 Screen)
{
	TUniquePtr<FDinkScriptInstance> New = MakeUnique<FDinkScriptInstance>();
	FDinkScriptInstance& I = *New;
	I.Id = NextInstanceId++;
	I.Script = Script;
	I.Sprite = Sprite;
	I.AttachedTo = Sprite;
	I.Screen = Screen;
	if (const TArray<FString>* Locals = Story.Names().ScriptLocals.Find(Script))
	{
		for (const FString& Local : *Locals)
		{
			I.Vars.Add(Local, 0);
		}
	}
	I.Vars.Add(TEXT("current_sprite"), Sprite);
	I.Vars.Add(TEXT("current_script"), I.Id);
	for (int32 A = 1; A <= 9; ++A)
	{
		I.Vars.Add(FString::Printf(TEXT("arg%d"), A), 0);
	}
	I.Vars.Add(TEXT("v_return"), 0);
	Instances.Add(MoveTemp(New));
	return I;
}

int32 UDinkStorySubsystem::StartProcedure(FName Script, FName Procedure, int32 Sprite, const TArray<int32>& Args, int32 Screen, bool bNewInstance)
{
	if (!Story.IsLoaded())
	{
		return 0;
	}
	Script = FName(*Script.ToString().ToLower());
	Procedure = FName(*Procedure.ToString().ToLower());
	const FString Path = DinkNarrative::EntryPath(Script.ToString(), Procedure.ToString());
	if (!Story.Names().EntryPaths.Contains(Path))
	{
		UE_LOG(LogDinkNarrative, Verbose, TEXT("no entry %s (script %s has no procedure %s in the converted story)"), *Path, *Script.ToString(), *Procedure.ToString());
		return 0;
	}
	FDinkScriptInstance* I = bNewInstance ? nullptr : FindInstanceForSprite(Sprite, Script);
	// The engine runs `talk`, `hit` and `damage` in the sprite's script after kill_returning_stuff (D:14215-14217, 14264-14266, 14275-14277,
	// 14413-14415, 15539-15541, 15580-15582, hurt D:9958-9968): a monster's set_callback_random retargeting (en-bong.c, s7-drag.c `target`)
	// stops when Dink hits it, and its `hit` locks it onto him.
	static const FName ProcTalk(TEXT("talk")), ProcHit(TEXT("hit")), ProcDamage(TEXT("damage"));
	if (I && (Procedure == ProcTalk || Procedure == ProcHit || Procedure == ProcDamage))
	{
		KillReturningStuff(*I);
	}
	if (!I)
	{
		int32 InstanceScreen = Screen;
		if (InstanceScreen == INDEX_NONE)
		{
			const FDinkSprite* S = Director->FindSprite(Sprite);
			InstanceScreen = (S && S->Screen > 0) ? S->Screen : Director->GetCurrentScreen();
		}
		I = &CreateInstance(Script, Sprite, InstanceScreen);
	}
	BeginProcedure(*I, Procedure, Path, Args);
	return I->Id;
}

int32 UDinkStorySubsystem::CurrentSpriteField(const FDinkScriptInstance& I)
{
	// Owner decision 16 Nov 2026 (A47), the one deviation from D:8075-8087: Martridge's scroll (s1-mh-f.c:33-40) attaches to 1000 and then
	// sets brain 12 on &current_sprite; the author meant the scroll to shrink away, so this script keeps its own sprite there.
	static const FName OwnerKeepsSprite(TEXT("s1-mh-f"));
	return I.Script == OwnerKeepsSprite && I.AttachedTo == 1000 && I.Sprite > 0 ? I.Sprite : I.AttachedTo;
}

void UDinkStorySubsystem::SetLiveCurrentSprite(FDinkScriptInstance& I)
{
	const int32 Current = CurrentSpriteField(I);
	I.Vars.Add(TEXT("current_sprite"), Current);
	if (CurrentInstanceId == I.Id && Story.IsLoaded())
	{
		TGuardValue<bool> Guard(bSyncingFacts, true);
		Story.SetInt(TEXT("current_sprite"), Current);
	}
}

void UDinkStorySubsystem::KillReturningStuff(FDinkScriptInstance& I)
{
	// kill_returning_stuff (D:5049-5070): every callback the script owns goes. Here an instance has at most one set_callback_random timer; a
	// wait or a say_stop is the instance's own Block, which the next procedure start resets (BeginProcedure), as the engine's relocated script
	// never comes back to the old line either.
	I.CallbackProc = NAME_None;
	I.NextCallbackMs = 0.0;
}

void UDinkStorySubsystem::BeginProcedure(FDinkScriptInstance& I, FName Procedure, const FString& Path, const TArray<int32>& Args)
{
	for (int32 A = 1; A <= 9; ++A)
	{
		I.Vars.Add(FString::Printf(TEXT("arg%d"), A), Args.IsValidIndex(A - 1) ? Args[A - 1] : 0);
	}
	if (Menu.InstanceId == I.Id)
	{
		Menu = FDinkMenu();
	}
	I.MenuTitle.Reset();
	I.Procedure = Procedure;
	I.State = EDinkInstanceState::Running;
	I.Block = EDinkBlock::None;
	I.BlockRef = 0;
	Story.SwitchFlow(I.FlowName());
	Story.ChoosePath(Path);
	AddEvent(TEXT("start"), Path, FString::Printf(TEXT("sprite=%d instance=%d"), I.Sprite, I.Id));
}

bool UDinkStorySubsystem::StartProcedureIn(int32 InstanceId, FName Procedure, const TArray<int32>& Args)
{
	FDinkScriptInstance* I = FindInstance(InstanceId);
	if (!I || !I->IsAlive() || !Story.IsLoaded())
	{
		return false;
	}
	Procedure = FName(*Procedure.ToString().ToLower());
	const FString Path = DinkNarrative::EntryPath(I->Script.ToString(), Procedure.ToString());
	if (!Story.Names().EntryPaths.Contains(Path))
	{
		return false;
	}
	BeginProcedure(*I, Procedure, Path, Args);
	return true;
}

int32 UDinkStorySubsystem::RunNow(int32 InstanceId)
{
	FDinkScriptInstance* Target = FindInstance(InstanceId);
	if (!Target || Target->State != EDinkInstanceState::Running || InstanceId == CurrentInstanceId)
	{
		return 0;
	}
	// run_script inside another script's command: that script's locals leave the story while the
	// other runs, and come back after (instances are TUniquePtr, so the pointer stays valid).
	FDinkScriptInstance* Outer = FindInstance(CurrentInstanceId);
	if (Outer)
	{
		SwapOut(*Outer);
	}
	const int32 Lines = StepInstance(InstanceId, MaxLinesPerStep);
	if (Outer && Outer->IsAlive())
	{
		Story.SwitchFlow(Outer->FlowName());
		SwapIn(*Outer);
	}
	return Lines;
}

int32 UDinkStorySubsystem::CreateDetachedInstance(FName Script, int32 Sprite)
{
	Script = FName(*Script.ToString().ToLower());
	if (!Story.IsLoaded() || !Story.Names().ScriptToKnot.Contains(Script))
	{
		return 0;
	}
	FDinkScriptInstance& I = CreateInstance(Script, Sprite, Director ? Director->GetCurrentScreen() : 0);
	I.AttachedTo = Sprite == UDinkDirector::HandleNoSprite ? UDinkDirector::HandleNoSprite : Sprite;
	I.State = EDinkInstanceState::Idle;
	return I.Id;
}

int32 UDinkStorySubsystem::RunForActor(AActor* Actor, FName Procedure)
{
	const UDinkOriginComponent* Origin = UDinkOriginComponent::FindOnActor(Actor);
	if (!Origin || !Director)
	{
		return 0;
	}
	const int32 Handle = Director->HandleForActor(Actor);
	const FDinkSprite* Sprite = Director->FindSprite(Handle);
	const FName Script = (Sprite && !Sprite->Script.IsNone()) ? Sprite->Script : Origin->ScriptName;
	if (Script.IsNone())
	{
		return 0;
	}
	return StartProcedure(Script, Procedure, Handle, {}, Origin->OriginId.Screen);
}

void UDinkStorySubsystem::KillInstance(int32 InstanceId, const TCHAR* Reason)
{
	if (FDinkScriptInstance* I = FindInstance(InstanceId))
	{
		FinishInstance(*I, Reason);
	}
}

void UDinkStorySubsystem::FinishInstance(FDinkScriptInstance& I, const TCHAR* Reason)
{
	if (!I.IsAlive())
	{
		return;
	}
	I.State = EDinkInstanceState::Finished;
	I.Block = EDinkBlock::None;
	if (Menu.InstanceId == I.Id)
	{
		Menu = FDinkMenu();
	}
	if (Story.IsLoaded())
	{
		Story.RemoveFlow(I.FlowName());
	}
	// Event texts are lower case whatever the FName display case: a cooked game has no case-preserving names (WITH_CASE_PRESERVING_NAME is
	// editor-only), so "main" displays as the engine's own "Main" there and a trace would differ from the editor's (AGENTS.md, Linux problems 47).
	AddEvent(TEXT("end"), FString::Printf(TEXT("%s.%s"), *I.Script.ToString().ToLower(), *I.Procedure.ToString().ToLower()), Reason);
}

void UDinkStorySubsystem::RemoveFinishedInstances()
{
	// Not while a script runs: the steps up the call stack (StepInstance's instance, RunNow's outer, `external`'s caller) hold
	// pointers to their instances, and a screen entered from inside a script (force_vision on a registered-hardness screen ends
	// every instance not attached to 1000) would free them under their feet. Advance and RunUntilIdle remove them after the step.
	if (CurrentInstanceId != 0)
	{
		return;
	}
	Instances.RemoveAll([](const TUniquePtr<FDinkScriptInstance>& I) { return !I->IsAlive(); });
}

void UDinkStorySubsystem::SwapIn(FDinkScriptInstance& I)
{
    // &current_sprite is the instance's sprite field (decipher D:3846-3910), which script_attach rewrites (D:8075-8087): CurrentSpriteField.
    I.Vars.Add(TEXT("current_sprite"),CurrentSpriteField(I));
    I.Vars.Add(TEXT("current_script"),I.Id);
	TGuardValue<bool> Guard(bSyncingFacts, true);
	for (const TPair<FString, int32>& Var : I.Vars)
	{
		Story.SetInt(Var.Key, Var.Value);
	}
}

void UDinkStorySubsystem::SwapOut(FDinkScriptInstance& I)
{
	for (TPair<FString, int32>& Var : I.Vars)
	{
		Var.Value = Story.GetInt(Var.Key, Var.Value);
	}
    // Original decipher/var_equals resolves these from the live instance,
    // not a cached local that predates force_vision's sprite1000 reassignment.
    I.Vars.Add(TEXT("current_sprite"),CurrentSpriteField(I));
    I.Vars.Add(TEXT("current_script"),I.Id);
    Story.SetInt(TEXT("current_sprite"),CurrentSpriteField(I));
    Story.SetInt(TEXT("current_script"),I.Id);
}

void UDinkStorySubsystem::TakeInkErrors(const FDinkScriptInstance* I)
{
	for (const FString& E : Story.TakeErrors())
	{
		ReportError(FString::Printf(TEXT("ink runtime (%s.%s): %s"), I ? *I->Script.ToString() : TEXT("?"), I ? *I->Procedure.ToString() : TEXT("?"), *E));
	}
}

int32 UDinkStorySubsystem::StepInstance(int32 InstanceId, int32 MaxLines)
{
	FDinkScriptInstance* I = FindInstance(InstanceId);
	if (!I || I->State != EDinkInstanceState::Running)
	{
		return 0;
	}
	TGuardValue<int32> Current(CurrentInstanceId, InstanceId);
	SwapIn(*I);
	int32 Lines = 0;
	while (Lines < MaxLines && I->State == EDinkInstanceState::Running && (!Gameplay||!Gameplay->IsHardnessLoading()))
	{
		Story.SwitchFlow(I->FlowName());
		if (!Story.CanContinue())
		{
			TArray<FDinkStoryChoice> Choices = Story.GetChoices();
			if (Choices.Num() > 0)
			{
				I->State = EDinkInstanceState::Choosing;
				OpenMenu(*I);
			}
			else if (I->bEndWithProcedure)
			{
				FinishInstance(*I, TEXT("external returned"));
			}
			else
			{
				I->State = EDinkInstanceState::Idle;
				AddEvent(TEXT("idle"), FString::Printf(TEXT("%s.%s"), *I->Script.ToString().ToLower(), *I->Procedure.ToString().ToLower()));
			}
			break;
		}
		const FDinkStoryLine Line = Story.ContinueLine();
		++Lines;
		++I->LinesRun;
		TakeInkErrors(I);
		switch (Line.Kind)
		{
		case EDinkLineKind::Command:
		{
			++StatCommands;
			AddEvent(TEXT("cmd"), Line.Text, FString::Printf(TEXT("src=%d"), Line.SourceLine));
			const FDinkCommandResult Result = Director->Execute(*I, Line);
			if (Result.bEndScript)
			{
				FinishInstance(*I, *Line.Command.ToString());
			}
			else if (Result.bStopProcedure)
			{
				if (I->bEndWithProcedure)
				{
					FinishInstance(*I, *Line.Command.ToString());
				}
				else if (I->State == EDinkInstanceState::Running)
				{
					I->State = EDinkInstanceState::Idle;
					AddEvent(TEXT("idle"), FString::Printf(TEXT("%s.%s"), *I->Script.ToString().ToLower(), *I->Procedure.ToString().ToLower()), *Line.Command.ToString().ToLower());
				}
			}
			else if (Result.Block != 0)
			{
				++StatBlocks;
				I->State = EDinkInstanceState::Blocked;
				I->Block = static_cast<EDinkBlock>(Result.Block);
				I->BlockUntilMs = Result.BlockUntilMs;
				I->BlockRef = Result.BlockRef;
			}
			break;
		}
		case EDinkLineKind::Spoken:
			++StatSpoken;
			HandleSpokenLine(*I, Line);
			break;
		case EDinkLineKind::Title:
			I->MenuTitle.Add(Line);
			AddEvent(TEXT("title"), Line.Text);
			break;
		default:
			if (!Line.Raw.TrimStartAndEnd().IsEmpty())
			{
				AddEvent(TEXT("text"), Line.Text);
				UE_LOG(LogDinkNarrative, Warning, TEXT("untagged story line in %s.%s: \"%s\""), *I->Script.ToString(), *I->Procedure.ToString(), *Line.Text);
			}
			break;
		}
	}
	if (I->IsAlive())
	{
		SwapOut(*I);
		// sp_active(own sprite, 0) / sp_script on itself: the engine lets the script run on until it yields.
		if (I->bKillPending && I->State != EDinkInstanceState::Running)
		{
			FinishInstance(*I, TEXT("its sprite was removed"));
		}
	}
	return Lines;
}

int32 UDinkStorySubsystem::ResolveSpeaker(const FString& SpeakerTag) const
{
	if (SpeakerTag.IsEmpty())
	{
		return 0;
	}
	if (SpeakerTag.IsNumeric())
	{
		return FCString::Atoi(*SpeakerTag);
	}
	return Story.GetInt(SpeakerTag, 0);
}

void UDinkStorySubsystem::HandleSpokenLine(FDinkScriptInstance& I, const FDinkStoryLine& Line)
{
	static const FName SayStop(TEXT("say_stop")), SayStopNpc(TEXT("say_stop_npc"));
	const int32 Speaker = Line.bHasXY ? UDinkDirector::HandleNoSprite : ResolveSpeaker(Line.Speaker);
	if (Speaker == 0)
	{
		// dink.cpp say/say_stop: "Sprite 0 can talk? Yeah, didn't think so." - the engine shows nothing and does not wait.
		++StatSaySkipped;
		AddEvent(TEXT("say-skipped"), Line.Text, TEXT("speaker 0"));
		return;
	}
	if (Line.SayCall == SayStopNpc)
	{
		for (const FDinkActiveText& T : ActiveTexts)
		{
			if (T.Owner == Speaker)
			{
				++StatSaySkipped;
				AddEvent(TEXT("say-skipped"), Line.Text, TEXT("say_stop_npc: speaker already talking"));
				return;
			}
		}
	}
	static const FName SayStopXY(TEXT("say_stop_xy")), SayXY(TEXT("say_xy"));
	if (Line.SayCall == SayStop || Line.SayCall == SayStopNpc || Line.SayCall == SayStopXY || Line.SayCall == SayXY)
	{
		// say_stop, say_stop_npc, say_stop_xy and say_xy call kill_returning_stuff(script) (D:7916, 7948, 7973, 7997) once the speaker
		// passed their checks (sprite 0, say_stop_npc's text_owned_by): the script's set_callback_random timer ends. s1-caves.c's `noise`
		// (wait(4000), then a say_stop) so roars twice in the original, not every 5-15 s.
		KillReturningStuff(I);
	}
	if (Line.SayCall == SayStop)
	{
		// kill_text_owned_by(speaker) and kill_text_owned_by(1) (D:7914).
		ActiveTexts.RemoveAll([this, Speaker](const FDinkActiveText& T)
		{
			const bool bKill = T.Owner == Speaker || T.Owner == 1;
			if (bKill)
			{
				RemoveTextSprite(T.Handle);
			}
			return bKill;
		});
	}
	else if (!Line.bHasXY)
	{
		// say: kill_text_owned_by(speaker) unless 1000 (D:7756).
		ActiveTexts.RemoveAll([this, Speaker](const FDinkActiveText& T)
		{
			const bool bKill = T.Owner == Speaker;
			if (bKill)
			{
				RemoveTextSprite(T.Handle);
			}
			return bKill;
		});
	}
	const int32 TextHandle = ShowText(Line, Speaker, I.Id);
	if (!Line.HandleVariable.IsEmpty())
	{
		Story.SetInt(Line.HandleVariable, TextHandle);
	}
	AddEvent(TEXT("say"), Line.Text, FString::Printf(TEXT("spk=%d col=%d id=%s %s"), Speaker, Line.Color, *Line.Id, *Line.SayCall.ToString().ToLower()));
	if (Line.IsBlockingSay())
	{
		++StatBlocks;
		I.State = EDinkInstanceState::Blocked;
		I.Block = EDinkBlock::Say;
		I.BlockRef = TextHandle;
	}
}

int32 UDinkStorySubsystem::ShowText(const FDinkStoryLine& Line, int32 Speaker, int32 InstanceId)
{
	FDinkActiveText T;
	T.Handle = Director->AllocateHandle();
	FDinkSprite& S = Director->Sprites.Add(T.Handle);
	S.Handle = T.Handle;
	S.bText = true;
	if (const FDinkSprite* Owner = Director->FindSprite(Speaker))
	{
		S.X = Owner->X;
		S.Y = Owner->Y;
		S.Screen = Owner->Screen;
	}
	T.Owner = Speaker;
	T.InstanceId = InstanceId;
	T.Text = Line.Text;
	T.LineId = Line.Id;
	T.Color = Line.Color;
	T.bBlocking = Line.IsBlockingSay();
	T.bXY = Line.bHasXY;
	T.X = Line.X;
	T.Y = Line.Y;
	// strlen of the original string, which still had its 2-character colour code when it had a colour.
	const int32 Length = Line.Text.Len() + (Line.Color != 14 ? 2 : 0);
	T.ExpireMs = NowMs + DinkNarrative::TextDurationMs(Length);
	T.ShownMs = NowMs;
	T.ShownSerial = ++LastTextSerial;
    if(Gameplay)Gameplay->RecordOriginalHardnessBirth(T.Handle);
	ActiveTexts.Add(T);
	if (OnLineShown.IsBound())
	{
		FDinkLineShown Shown;
		Shown.TextHandle = T.Handle;
		Shown.Speaker = Speaker;
		Shown.LineId = T.LineId;
		Shown.SpeakerName = T.bXY ? FString() : FDinkPresentationData::Get().SpeakerName(T.LineId, Speaker);
		Shown.Text = T.Text;
		Shown.bBlocking = T.bBlocking;
		Shown.bXY = T.bXY;
		Shown.ShownMs = NowMs;
		Shown.ExpireMs = T.ExpireMs;
		OnLineShown.Broadcast(Shown);
	}
	return T.Handle;
}

FDinkActiveText* UDinkStorySubsystem::FindText(int32 Handle)
{
	return ActiveTexts.FindByPredicate([Handle](const FDinkActiveText& T) { return T.Handle == Handle; });
}

/**
 * A text is a sprite slot with its own kill timer in the engine (dink.cpp D:16811-16823: the timer deactivates the slot it belongs to).
 * Here the active text list outlives a screen change, which releases every sprite but Dink and the survivors, and the handle is then
 * given to the next create_sprite or placement: removing "the text's handle" at its expiry deleted whatever lived there (a Bong,
 * silently, 2.7 s after its screen was entered).
 */
void UDinkStorySubsystem::RemoveTextSprite(int32 Handle)
{
	if (Director)
	{
		if (const FDinkSprite* Sprite = Director->FindSprite(Handle); Sprite && Sprite->bText)
		{
            if(Gameplay)Gameplay->RecordOriginalHardnessRelease(Handle);
			Director->Sprites.Remove(Handle);
		}
	}
}

int32 UDinkStorySubsystem::KillNonLiveTexts()
{
	// Alpha bug A60: s3-st2.c's sign ("The best in bows", a say_xy kept forever by sp_kill(&text, 0)) stayed on screen after Dink left
	// SCR_097. In the engine the rebuild's `while (kill_last_sprite());` deactivates every active sprite but Dink and the live ones, texts
	// included: say, say_stop, say_stop_npc and say_xy texts end with the old screen, say_stop_xy's text (live, D:7977) stays. A killed
	// text never runs its kill-timer callback (D:16811-16833), but the only scripts that survive the rebuild (kill_all_scripts, D:6751)
	// are attached to 1000, and a say_stop of one of those never spans a screen load in the base game; here a waiter whose text is gone
	// goes on (UpdateBlocks), as for a skipped line.
	int32 Killed = 0;
	ActiveTexts.RemoveAll([this, &Killed](const FDinkActiveText& T)
	{
		const bool bLive = T.bXY && T.bBlocking; // say_stop_xy
		if (!bLive)
		{
			RemoveTextSprite(T.Handle);
			++Killed;
		}
		return !bLive;
	});
	if (Killed > 0)
	{
		UE_LOG(LogDinkNarrative, Log, TEXT("screen build killed %d non-live text(s) (kill_last_sprite, dink.cpp:6158-6186)"), Killed);
	}
	return Killed;
}

bool UDinkStorySubsystem::SetTextKill(int32 Handle, int32 Ms)
{
	FDinkActiveText* T = FindText(Handle);
	if (!T)
	{
		return false;
	}
	constexpr double Never = 1e15; // kill 0: the kill timer never fires
	T->ExpireMs = Ms > 0 ? T->ShownMs + Ms : Never;
	return true;
}

void UDinkStorySubsystem::RemoveText(int32 Handle)
{
	ActiveTexts.RemoveAll([Handle](const FDinkActiveText& T) { return T.Handle == Handle; });
	if (Director)
	{
		if (const FDinkSprite* S = Director->FindSprite(Handle); S && S->bText)
		{
            if(Gameplay)Gameplay->RecordOriginalHardnessRelease(Handle);
			Director->Sprites.Remove(Handle);
		}
	}
}

void UDinkStorySubsystem::OpenMenu(FDinkScriptInstance& I)
{
	if (Menu.InstanceId != 0 && Menu.InstanceId != I.Id)
	{
		return; // another menu is showing; this one opens when it closes
	}
	Story.SwitchFlow(I.FlowName());
	Menu = FDinkMenu();
	Menu.InstanceId = I.Id;
	Menu.TitleColor = I.MenuTitleColor;
	for (const FDinkStoryLine& T : I.MenuTitle)
	{
		Menu.TitleLines.Add(T.bBlank ? FString() : T.Text);
	}
	Menu.Choices = Story.GetChoices();
	++StatMenus;
	TArray<FString> Texts;
	for (const FDinkStoryChoice& C : Menu.Choices)
	{
		Texts.Add(C.Text);
	}
	OfferAutosave(I);
	AddEvent(TEXT("menu"), FString::Join(Texts, TEXT(" | ")), FString::Printf(TEXT("instance=%d"), I.Id));
}

bool UDinkStorySubsystem::Choose(int32 VisibleIndex)
{
	FDinkScriptInstance* I = FindInstance(Menu.InstanceId);
	if (!I || !Menu.Choices.IsValidIndex(VisibleIndex) || I->State != EDinkInstanceState::Choosing)
	{
		return false;
	}
	const FDinkStoryChoice Picked = Menu.Choices[VisibleIndex];
	if (IsAutosaveChoice(Picked))
	{
		return LoadAutosave(); // replaces every script and this menu, as load_game does
	}
	Story.SwitchFlow(I->FlowName());
	Story.Choose(Picked.Index);
	I->MenuTitle.Reset();
	I->State = EDinkInstanceState::Running;
	Menu = FDinkMenu();
	AddEvent(TEXT("choose"), Picked.Text, Picked.OptionId);
	return true;
}

void UDinkStorySubsystem::MoveMenuSelection(int32 Delta)
{
	if (Menu.InstanceId != 0 && Menu.Choices.Num() > 0)
	{
		Menu.Selected = (Menu.Selected + Delta + Menu.Choices.Num()) % Menu.Choices.Num();
	}
}

bool UDinkStorySubsystem::SkipDialogue()
{
	bool bSkipped = false;
	ActiveTexts.RemoveAll([this, &bSkipped](const FDinkActiveText& T)
	{
		if (T.bBlocking)
		{
			bSkipped = true;
			RemoveTextSprite(T.Handle);
			OnLineSkipped.Broadcast(T.Handle);
			return true;
		}
		return false;
	});
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (I->State == EDinkInstanceState::Blocked && I->Block == EDinkBlock::Button)
		{
			I->State = EDinkInstanceState::Running;
			I->Block = EDinkBlock::None;
			bSkipped = true;
		}
	}
	if (bSkipped)
	{
		AddEvent(TEXT("skip"), FString());
	}
	return bSkipped;
}

bool UDinkStorySubsystem::CloseShownBitmap()
{
	// ThinkShowBmp (dink.cpp:16722-16740): a button closes the picture and runs on only the script that showed it.
	// Blocking say_stop lines and other wait_for_button scripts are left alone (SkipDialogue would end them too).
	if (ShownBitmap.InstanceId == 0)
	{
		return false;
	}
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (I->Id == ShownBitmap.InstanceId && I->State == EDinkInstanceState::Blocked && I->Block == EDinkBlock::Button)
		{
			I->State = EDinkInstanceState::Running;
			I->Block = EDinkBlock::None;
			AddEvent(TEXT("skip"), FString());
			return true;
		}
	}
	return false;
}

void UDinkStorySubsystem::NoteShownBitmap(int32 InstanceId, const FString& Name)
{
	ShownBitmap.InstanceId = InstanceId;
	ShownBitmap.Name = Name;
	ShownBitmap.Since = FPlatformTime::Seconds();
	AddEvent(TEXT("show_bmp"), Name);
}

const FDinkShownBitmap* UDinkStorySubsystem::GetShownBitmap() const
{
	if (ShownBitmap.InstanceId == 0)
	{
		return nullptr;
	}
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (I->Id == ShownBitmap.InstanceId)
		{
			return I->State == EDinkInstanceState::Blocked && I->Block == EDinkBlock::Button ? &ShownBitmap : nullptr;
		}
	}
	return nullptr;
}

float UDinkStorySubsystem::GetFadeAlpha() const
{
	return Director ? Director->FadeAlpha : 0.f;
}

// ---------------------------------------------------------------------------------------------
// Time

bool UDinkStorySubsystem::UpdateBlocks(bool bGameStopped)
{
	bool bChanged = false;
	for (const TUniquePtr<FDinkScriptInstance>& Ptr : Instances)
	{
		FDinkScriptInstance& I = *Ptr;
		if (I.State != EDinkInstanceState::Blocked)
		{
			continue;
		}
		if (bGameStopped && I.Block != EDinkBlock::Say && I.Block != EDinkBlock::Child)
		{
			continue;
		}
		bool bDone = false;
		switch (I.Block)
		{
		case EDinkBlock::Time: bDone = bInstantMode || NowMs >= I.BlockUntilMs; break;
		case EDinkBlock::Say: bDone = FindText(I.BlockRef) == nullptr; break;
		case EDinkBlock::Move: bDone = !Director->IsMoving(I.BlockRef); break;
		case EDinkBlock::Child:
		{
			const FDinkScriptInstance* Child = FindInstance(I.BlockRef);
			bDone = !Child || !Child->IsAlive();
			break;
		}
		case EDinkBlock::Frame: bDone = bInstantMode || NowMs > I.BlockUntilMs; break;
		case EDinkBlock::Button: bDone = bInstantMode; break;
		case EDinkBlock::Bow:
			// The release runs the script on itself (UDinkGameplay::ProcessBow). Instant mode (tests, smoke run) has no held key: the draw ends at
			// once with the power it has (0). A bow that is no longer drawn for this instance (load, reset) lets it go on too.
			bDone = bInstantMode || !Gameplay || Gameplay->GetBowInstance() != I.Id;
			if (bDone && Gameplay)
			{
				Gameplay->EndBowBlock(I.Id);
			}
			break;
		default: bDone = true; break;
		}
		if (bDone)
		{
			I.State = EDinkInstanceState::Running;
			I.Block = EDinkBlock::None;
			bChanged = true;
		}
	}
	return bChanged;
}

void UDinkStorySubsystem::Tick(float DeltaTime)
{
	DINK_PERF_SCOPE(Dink_Story_Tick);
	EnsureOverlay();
	Advance(DeltaTime);
	SyncUiMoveHold();
}

void UDinkStorySubsystem::SyncUiMoveHold()
{
	// Dink does not walk while a choice menu or a show_bmp picture is up: human_brain does not read the stick while the talk
	// menu is active (dink.cpp:14744), and the main loop draws only the picture (17327-17334). One tracked hold on the
	// controller's move-ignore counter, separate from the freeze hold and the title's own.
	UWorld* World = GetWorld();
	APlayerController* PC = World && World->IsGameWorld() ? World->GetFirstPlayerController() : nullptr;
	const bool bWant = PC && (GetActiveMenu() != nullptr || GetShownBitmap() != nullptr);
	if (UiMoveHoldController.Get() != PC)
	{
		if (APlayerController* Old = UiMoveHoldController.Get(); Old && bUiMoveHeld)
		{
			Old->SetIgnoreMoveInput(false);
		}
		bUiMoveHeld = false; // a new controller (level travel) starts with no hold of ours
		UiMoveHoldController = PC;
	}
	if (PC && bWant != bUiMoveHeld)
	{
		PC->SetIgnoreMoveInput(bWant);
		bUiMoveHeld = bWant;
	}
}

void UDinkStorySubsystem::EnsureOverlay()
{
	UWorld* World = GetWorld();
	UGameViewportClient* Viewport = World && World->IsGameWorld() ? World->GetGameViewport() : nullptr;
	if (!Viewport || !FSlateApplication::IsInitialized())
	{
		return;
	}
	// A level change removes every viewport widget (UGameEngine::LoadMap): add it again for each new world. One attempt per
	// world and viewport: a viewport without a window (headless runs) has no overlay to add to.
	if (OverlayViewport.Get() == Viewport && OverlayWorld.Get() == World)
	{
		return;
	}
	RemoveOverlay();
	OverlayViewport = Viewport;
	OverlayWorld = World;
	if (!Viewport->GetWindow().IsValid())
	{
		return;
	}
	// SNew written out: its __FILE__ put the full source path into the Shipping binary (Scripts/package.sh refuses one).
	Overlay = MakeTDecl<SDinkNarrativeOverlay>("SDinkNarrativeOverlay", "DinkStorySubsystem.cpp", __LINE__, RequiredArgs::MakeRequiredArgs(this))
		<<= SDinkNarrativeOverlay::FArguments();
	Viewport->AddViewportWidgetContent(Overlay.ToSharedRef(), 50);
}

void UDinkStorySubsystem::RemoveOverlay()
{
	if (Overlay.IsValid() && OverlayViewport.IsValid())
	{
		OverlayViewport->RemoveViewportWidgetContent(Overlay.ToSharedRef());
	}
	Overlay.Reset();
	OverlayViewport.Reset();
	OverlayWorld.Reset();
}

TStatId UDinkStorySubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDinkStorySubsystem, STATGROUP_Tickables);
}

void UDinkStorySubsystem::Advance(double DeltaSeconds)
{
	if (HandlePendingRestart()) return;
	if (!IsReady())
	{
		return;
	}
	// The controller's move hold follows its reasons (a freeze, the hardness gate) every frame: a hold whose reason went away with
	// a reset, a load or a lost pawn is given back here at the latest, and a controller that appeared later is held at once.
	Director->UpdatePlayerMoveHold();
	// The pawn may already stand on the next screen before the greybox reports it: note the crossing now, before input or scripts
	// of this frame can freeze or move Dink anew (see NoteScreenCrossing).
	if (UWorld* World = GetWorld(); World && World->IsGameWorld())
	{
		const UDinkGreyboxSubsystem* Greybox = World->GetSubsystem<UDinkGreyboxSubsystem>();
		const APlayerController* PC = World->GetFirstPlayerController();
		const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		const ADinkScreenVolume* Physical = Greybox && Pawn ? Greybox->FindScreenAt(Pawn->GetActorLocation()) : nullptr;
		if (Physical && Physical->ScreenNumber != LastScreen && LastScreen > 0)
		{
			NoteScreenCrossing();
		}
		else if (Physical && Physical->ScreenNumber == LastScreen)
		{
			CrossingFreezeSerial = CrossingMoveSerial = -1; // back before the greybox noticed: no crossing pending
		}
	}
	// The title screen (DinkTitleMenu.cpp): until the player picks New Game or Continue no script runs and no story time
	// passes; the newgame start below then runs exactly as it does without a title.
	if (bTitleDecisionPending)
	{
		DecideTitle();
	}
	if (TitleScreen.bOpen)
	{
		if (!TitleScreen.bInGame) // over a running game only the options are up and the world is paused
		{
			UpdateTitle(static_cast<float>(DeltaSeconds));
		}
		return;
	}
	// The inventory screen stops the game (dink.cpp:17361: the main loop only runs process_item): no time passes for scripts,
	// brains, texts, the status update or the world-state clock until it closes.
	if (InventoryScreen.bOpen)
	{
		return;
	}
	// A show_bmp picture (the map) stops the game the same way: the 1997 main loop only draws the picture and waits for a
	// button (dink.cpp:17327-17334); the key that closes it releases the script (SkipDialogue), which runs on next tick.
	if (GetShownBitmap())
	{
		return;
	}
    // Keep screen/load entry available while a previous capability is gated;
    // stop simulation only after giving the new screen its admission boundary.
    if(Gameplay&&Gameplay->IsHardnessLoading())
    {PollScreenChange();if(Gameplay->IsHardnessLoading())return;}
	const double DeltaMs = FMath::Max(0.0, DeltaSeconds * 1000.0);
	NowMs += DeltaMs;
	// The world-state clock (respawn timers) is game time too.
	if (UDinkWorldStateSubsystem* World = WorldState.Get())
	{
		ClockCarryMs += DeltaMs;
		const int64 Whole = FMath::FloorToInt64(ClockCarryMs);
		ClockCarryMs -= static_cast<double>(Whole);
		World->AdvanceGameTime(Whole);
	}
	PollScreenChange();
    if(Gameplay&&Gameplay->IsHardnessLoading())return;
	// stop_entire_game(1) (lraise.c's level-up menu, D:10099-10108). Every sprite is thought with get_frame (D:17423): its kill timer and
	// that timer's callback still run (D:16811-16833: so texts expire and a say_stop goes on), but no brain, animation, move or touch damage
	// (D:16850-16883). The 100 ms status update runs before (D:17339-17346). The frame then runs only the menu (process_talk,
	// D:17431-17436): no process_callbacks, so no wait ends. On the first frame without a menu the flag clears, and that frame too ends
	// there (goto flip, D:17437-17444).
	const bool bGameStopped = Director->bStopEntireGame;
	const bool bClearStop = bGameStopped && Menu.InstanceId == 0 &&
		!Instances.ContainsByPredicate([](const TUniquePtr<FDinkScriptInstance>& I) { return I->State == EDinkInstanceState::Choosing; });
	Director->Tick(DeltaMs, NowMs, bGameStopped);
	if (!bGameStopped)
	{
		UpdatePlayerPush();
	}
	Gameplay->Tick(DeltaMs, NowMs, bGameStopped);

	// Texts time out (a text is a sprite with a kill timer).
	for (int32 T = ActiveTexts.Num() - 1; T >= 0; --T)
	{
		if (ActiveTexts[T].ExpireMs <= NowMs)
		{
			RemoveTextSprite(ActiveTexts[T].Handle);
			ActiveTexts.RemoveAt(T);
		}
	}
	if (bClearStop)
	{
		// The first frame without a menu clears the flag and still ends at flip (D:17437-17444): no process_callbacks, so no wait ends
		// (bGameStopped stays true for the rest of this frame). What update_status_all started this frame (dinfo `die`, D:17346) runs
		// at once, as run_script does in the engine.
		Director->bStopEntireGame = false;
	}

	// set_callback_random: fires into an idle instance (D:11639); not while the game is stopped (the engine skips process_callbacks then).
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (!bGameStopped && !I->CallbackProc.IsNone() && I->State == EDinkInstanceState::Idle && NowMs >= I->NextCallbackMs)
		{
			I->NextCallbackMs = NowMs + I->CallbackMinMs + (I->CallbackRandomMs > 0 ? Gameplay->RandomModulo(I->CallbackRandomMs) : 0);
			StartProcedure(I->Script, I->CallbackProc, I->Sprite);
		}
	}

	for (int32 Pass = 0; Pass < 8; ++Pass)
	{
		// While the game is stopped no wait, move or frame ends; says and children do, and the menu's script goes on.
		bool bProgress = UpdateBlocks(bGameStopped);
		TArray<int32> Ids;
		for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
		{
			if (I->State == EDinkInstanceState::Running)
			{
				Ids.Add(I->Id);
			}
		}
		for (const int32 Id : Ids)
		{
			const int32 Lines = StepInstance(Id, MaxLinesPerStep);
			bProgress |= Lines > 0;
			if (Lines >= MaxLinesPerStep)
			{
				UE_LOG(LogDinkNarrative, Warning, TEXT("instance %d ran %d lines in one tick without waiting; suspended to the next tick"), Id, Lines);
			}
		}
		RemoveFinishedInstances();
		if (Menu.InstanceId == 0)
		{
			for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
			{
				if (I->State == EDinkInstanceState::Choosing)
				{
					OpenMenu(*I);
					break;
				}
			}
		}
		if (!bProgress)
		{
			break;
		}
	}
	UpdateAutosave(DeltaMs);
}

int64 UDinkStorySubsystem::RunUntilIdle(int64 MaxLines)
{
	int64 Total = 0;
	for (;;)
	{
		bool bProgress = false;
		if (bInstantMode)
		{
			Director->FinishAllMoves();
			for (int32 T = ActiveTexts.Num() - 1; T >= 0; --T)
			{
				RemoveTextSprite(ActiveTexts[T].Handle);
			}
			ActiveTexts.Reset();
			Director->FadeAlpha = Director->FadeTarget;
		}
		bProgress |= UpdateBlocks();
		if (bInstantMode && Menu.InstanceId != 0)
		{
			const int32 Pick = AutoChooser ? AutoChooser(Menu) : 0;
			bProgress |= Choose(FMath::Clamp(Pick, 0, FMath::Max(0, Menu.Choices.Num() - 1)));
		}
		TArray<int32> Ids;
		for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
		{
			if (I->State == EDinkInstanceState::Running)
			{
				Ids.Add(I->Id);
			}
		}
		for (const int32 Id : Ids)
		{
			const int64 Budget = FMath::Min<int64>(MaxLinesPerStep, MaxLines - Total);
			if (Budget <= 0)
			{
				break;
			}
			const int32 Lines = StepInstance(Id, static_cast<int32>(Budget));
			Total += Lines;
			bProgress |= Lines > 0;
		}
		RemoveFinishedInstances();
		if (Menu.InstanceId == 0)
		{
			for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
			{
				if (I->State == EDinkInstanceState::Choosing)
				{
					OpenMenu(*I);
					bProgress = true;
					break;
				}
			}
		}
		if (!bProgress || Total >= MaxLines)
		{
			break;
		}
	}
	return Total;
}

// ---------------------------------------------------------------------------------------------
// Screens and talking

void UDinkStorySubsystem::NoteScreenCrossing()
{
	if (Director && CrossingFreezeSerial < 0)
	{
		CrossingFreezeSerial = Director->GetDinkFreezeSerial();
		CrossingMoveSerial = Director->GetDinkMoveSerial();
	}
}

void UDinkStorySubsystem::PollScreenChange()
{
	UWorld* World = GetWorld();
	if (!World || !World->IsGameWorld())
	{
		return;
	}
	UDinkGreyboxSubsystem* Greybox = World->GetSubsystem<UDinkGreyboxSubsystem>();
	if (Greybox && !Greybox->WarpSuppressed)
	{
		// A script that carries Dink through hardness (nohard 1), or puts him somewhere (load_screen), triggers no warp, as in the original (see
		// UDinkWarpComponent and UDinkDirector::IsDinkPlacedByScript).
		Greybox->WarpSuppressed = [Weak = TWeakObjectPtr<UDinkDirector>(Director)](const APawn* Pawn)
		{
			return Weak.IsValid() && (Weak->IsDinkCarriedThroughHardness() || Weak->IsDinkPlacedByScript());
		};
	}
	const ADinkScreenVolume* Screen = Greybox ? Greybox->GetCurrentScreen() : nullptr;
	if (Screen && Screen->ScreenNumber != LastScreen && LastScreen > 0 && Director
		&& IsHeldWalkOff(Director->bDinkCanWalkOffScreen, Greybox->GetWarpSerial() != SeenWarpSerial, Director->GetScriptLoadedScreen() == Screen->ScreenNumber))
	{
		// dink_can_walk_off_screen: walking over an edge loads no screen (did_player_cross_screen, dink.cpp:14056). Dink stays on LastScreen.
		// (Once held, the hold stays: a load_screen may have moved it to the loaded screen before the greybox reports that one.)
		if (Director->WalkOffHeldScreen <= 0)
		{
			Director->WalkOffHeldScreen = LastScreen;
			AddEvent(TEXT("game"), FString::Printf(TEXT("walk off screen: past SCR_%d's edge onto %d's ground, no screen load"), LastScreen, Screen->ScreenNumber));
		}
		return;
	}
	if (Screen && Screen->ScreenNumber != LastScreen)
	{
		if (bNewGamePending && bRunScreenScripts)
		{
			// The start button's start-1.c / the HD engine's newgame.c: fists added and armed.
			bNewGamePending = false;
			Gameplay->StartNewGame();
		}
		OnScreenEntered(Screen->ScreenNumber);
	}
}

bool UDinkStorySubsystem::ForceOriginalHardnessVision(FDinkScriptInstance& Caller,int32 Vision)
{
    if(!Gameplay||!Gameplay->UsesOriginalHardnessProjection(Caller.Screen))return false;
    // Original force_vision moves the caller to sprite1000 before kill_all_scripts.
    DinkHardness::PreserveForceVisionCaller(Caller,UDinkDirector::HandleNoSprite);
    if(Facts.IsValid())Facts->SetFact(NAME_Vision,Vision);
    // This is nested script execution just like RunNow: save caller locals
    // before base/placement mains and restore its Ink flow afterwards.
    SwapOut(Caller);
    OnScreenEntered(Caller.Screen,true,Vision);
    if(Caller.IsAlive()){Story.SwitchFlow(Caller.FlowName());SwapIn(Caller);}
    return true;
}

void UDinkStorySubsystem::OnScreenEntered(int32 Screen,bool bForceVisionRebuild,int32 InitialVision,bool bRestartSavedRuntime)
{
    DINK_PERF_SCOPE(Dink_Story_ScreenEntered);
	if (Screen == LastScreen && !bForceVisionRebuild)
	{
		return;
	}
    const bool OriginalTransition=Gameplay&&(Gameplay->RequiresOriginalHardnessScreen(Screen)||Gameplay->RequiresOriginalHardnessScreen(LastScreen)||Gameplay->HasSelectedOriginalHardness());
    if (Gameplay)
    {
        Gameplay->InvalidateRuntimeHardnessForScreenLoad(!bForceVisionRebuild);
        if(Gameplay->RequiresOriginalHardnessScreen(Screen))Gameplay->GateOriginalHardnessTransition();
    }
	const int32 Previous = LastScreen;
	LastScreen = Screen;
	if (Director)
	{
		Director->WalkOffHeldScreen = INDEX_NONE;
	}
	// The map's dot (the original's last_map: the last screen that is not indoor).
	if (UWorld* W = GetWorld())
	{
		const UDinkGreyboxSubsystem* Greybox = W->GetSubsystem<UDinkGreyboxSubsystem>();
		if (const ADinkScreenVolume* Vol = Greybox ? Greybox->FindScreen(Screen) : nullptr; Vol && !Vol->bIndoor)
		{
			LastOutdoorScreen = Screen;
		}
	}
	AddEvent(TEXT("screen"), FString::FromInt(Screen), FString::Printf(TEXT("from %d"), Previous));
	// The full rebuild kills every non-live sprite before kill_all_scripts (D:6750-6751): the old screen's texts go first.
	KillNonLiveTexts();
	// load_map builds the hardness anew (D:5966): what draw_hard_sprite / draw_hard_map changed on the last screen is gone.
	if (Gameplay)
	{
		Gameplay->OnScreenLoaded();
	}
	// Respawn clock: leaving a screen stamps its time (update_screen_time, D:1602); entering one clears
	// the timed overrides (editor_type 6/7/8) whose time is up (fix_dead_sprites, D:917).
	if (UDinkWorldStateSubsystem* World = bForceVisionRebuild?nullptr:WorldState.Get())
	{
		if (Previous > 0)
		{
			World->NotifyScreenExited(Previous);
		}
		for (const FDinkOriginId& Back : World->ProcessRespawns(Screen))
		{
			AddEvent(TEXT("respawn"), Back.ToString());
		}
	}
	if (UDinkFactSubsystem* F = Facts.Get())
	{
		F->SetFact(NAME_PlayerMap, Screen);
	}
	if (!bRunScreenScripts)
	{
		// No scripts (tests, dink.ScreenScripts 0 in capture runs): place_sprites_game's hardness still follows the save's editor_types
		// (D:5974). No placement pass admits a marked screen here, so the hardness gate this entry closed is opened again (it held Dink
		// and stopped the story for good, alpha bug A86), and load_map's clearing of Dink's freeze and move still applies.
		if (Gameplay && Gameplay->IsHardnessLoading())
		{
			UE_LOG(LogDinkNarrative, Log, TEXT("screen scripts off: SCR_%03d keeps its legacy hardness; the loading gate opens"), Screen);
			Gameplay->FinishScriptlessHardnessLoad();
		}
		if (!bForceVisionRebuild)
		{
			Director->ConsumeScriptLoadedScreen(Screen);
			Director->ApplyLoadMapToDink();
			CrossingFreezeSerial = CrossingMoveSerial = -1;
		}
		if (Gameplay && Gameplay->HasData())
		{
			Gameplay->ApplyLoadedPlayChanges(Screen);
		}
		return;
	}

	// The engine kills every script not attached to 1000 when a screen loads (kill_all_scripts).
	TSet<int32> Keep;
	bool bSurvivorRuns = false;
	for (const TUniquePtr<FDinkScriptInstance>& I : Instances)
	{
		if (!I->IsAlive())
		{
			continue;
		}
		if (I->AttachedTo != UDinkDirector::HandleNoSprite)
		{
			FinishInstance(*I, TEXT("screen change"));
		}
		else
		{
			Keep.Add(I->Sprite);
			bSurvivorRuns |= I->State != EDinkInstanceState::Idle;
			// The engine has one current map and every sprite lives on it: a survivor (an armed item's script, the death
			// script, a cutscene that attached itself to 1000) now acts on the new screen. Its create_sprite and sp()
			// resolve against InstanceScreen; left on the screen it was created on, a spell armed in one room put its
			// missile on that room when cast in the next, where no brain thinks for it.
			I->Screen = Screen;
		}
	}
	RemoveFinishedInstances();
    // kill_last_sprite preserves every live sprite, independently of whether
    // its old script survives kill_all_scripts.
    if(OriginalTransition)for(const auto& Pair:Director->GetSprites())if(Pair.Value.bActive&&Pair.Value.GetProp(TEXT("live")))Keep.Add(Pair.Key);
    FString HardnessError;
    if(OriginalTransition&&
        ((Gameplay->RequiresOriginalHardnessScreen(Screen)&&!Gameplay->ValidateOriginalEditorCarry(Screen,InitialVision,HardnessError))||!Director->CarryOriginalLiveSprites(Screen,HardnessError)))
    {Gameplay->GateOriginalHardnessTransition();UE_LOG(LogDinkNarrative,Error,TEXT("original live carry refused: %s"),*HardnessError);return;}
	Director->ReleaseScreenSprites(Screen, Keep);
    Gameplay->BeginOriginalIdentityScreen(Screen);
    if(!Gameplay->BeginOriginalHardnessScreen(Screen,HardnessError,InitialVision))
    {UE_LOG(LogDinkNarrative,Error,TEXT("hardness screen admission refused: %s"),*HardnessError);return;}
    if(bRestartSavedRuntime)Gameplay->RearmAfterOriginalLoad(); // DISARM then ARM, as load_game does (dink.cpp:1435-1439, 1452-1456)
	Gameplay->SyncDinkFromActor();
	// load_map clears Dink's freeze on every screen load (dink.cpp:1013-1015): walking off an edge (14071-14151) and a warp
	// (15724) do it here. A script's load_screen did it already when it ran (7874-7878, UDinkDirector's load_screen), and the
	// script may have frozen him again since: then only the remaster safety rule applies (a warp or dink.Goto can change the
	// screen while Dink is frozen; if no surviving script is running, nothing could unfreeze him). force_vision is no load.
	// While dink_can_walk_off_screen is set the original loads no screen when Dink crosses an edge (did_player_cross_screen
	// returns at once, dink.cpp:14056; s2-culg.c:37-39 walks a frozen Dink off the bottom): a remaster edge change then is no load_map.
	// load_map also stops Dink's scripted move (move_active, move_nohard: the same lines). Only what Dink had when he crossed into
	// the new screen is cleared: a freeze or move started after the crossing (Esc's escape.c, a death, a spell, while the greybox had
	// not yet reported the new screen) stays. dink_can_walk_off_screen stops only edge crossings; a warp still runs load_map (15724).
	const bool bScriptLoaded = Director->ConsumeScriptLoadedScreen(Screen);
	const UDinkGreyboxSubsystem* WarpSource = GetWorld() ? GetWorld()->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
	const int32 WarpSerialNow = WarpSource ? WarpSource->GetWarpSerial() : SeenWarpSerial;
	const bool bWarped = WarpSerialNow != SeenWarpSerial;
	SeenWarpSerial = WarpSerialNow;
	const int32 FreezeLimit = CrossingFreezeSerial >= 0 ? CrossingFreezeSerial : MAX_int32;
	const int32 MoveLimit = CrossingMoveSerial >= 0 ? CrossingMoveSerial : MAX_int32;
	CrossingFreezeSerial = CrossingMoveSerial = -1;
	if (IsLoadMapEntry(bForceVisionRebuild, bScriptLoaded, bWarped, Director->bDinkCanWalkOffScreen) && Director->ApplyLoadMapToDink(FreezeLimit, MoveLimit))
	{
		UE_LOG(LogDinkNarrative, Log, TEXT("screen load stops Dink's move and clears his freeze (load_map, dink.cpp:1013-1015)"));
	}
	else if (Director->GetDink().bFrozen && !bSurvivorRuns)
	{
		UE_LOG(LogDinkNarrative, Log, TEXT("screen change ended the script that froze Dink; unfreezing him"));
		Director->SetFrozen(1, false);
	}

	// load_map clears screenlock (D:1016): a lock never outlives its screen.
	if (!bForceVisionRebuild && Director->bScreenLocked)
	{
		Gameplay->SetScreenLock(false);
	}
	// &vision is 0 when a screen loads; the base script may change it in main.
	if (UDinkFactSubsystem* F = Facts.Get())
	{
		F->SetFact(NAME_Vision, InitialVision);
	}
	// The screen's base script (map.dat): from its screen volume, or from the data table when headless.
	const ADinkScreenVolume* Volume = GetWorld() ? Director->FindScreenVolume(Screen) : nullptr;
	const FName BaseScript = Volume ? Volume->BaseScript : Gameplay->GetData().GetBaseScript(Screen);
	if (!BaseScript.IsNone() && HasProcedure(BaseScript, NAME_Main))
	{
		const int32 Id = StartProcedure(BaseScript, NAME_Main, 0, {}, Screen, /*bNewInstance*/ true);
		// dink.cpp:6805-6814: the base script's main runs with no_running_main set (only for this first run, up to its first block).
		TGuardValue<bool> NoRunningMain(bNoRunningMain, true);
		DINK_PERF_SCOPE(Dink_Story_BaseMain);
		StepInstance(Id, MaxLinesPerStep);
	}
	EnterScreenPlacements(Screen);
	if (Gameplay) Gameplay->ApplyPhysicalPlayCollision(Screen); // physical play layer only; a no-op when it is off
	UE_LOG(LogTemp,Display,TEXT("HARDNESS_ENTRY_COMPLETE screen=%d required=%d projected=%d loading=%d"),Screen,int32(Gameplay->RequiresOriginalHardnessScreen(Screen)),int32(Gameplay->UsesOriginalHardnessProjection(Screen)),int32(Gameplay->IsHardnessLoading()));
}

void UDinkStorySubsystem::EnterScreenPlacements(int32 Screen)
{
    DINK_PERF_SCOPE(Dink_Story_EnterPlacements);
    if(Gameplay&&Gameplay->IsHardnessLoading())return;
	// place_sprites_game (D:5966) runs after the base script's main (D:6805-6820, so with its &vision) and starts with update_play_changes
	// (D:5974): the hardness of the save's editor_type 1-5 placements (pitfall 77). Tagged screens do this in their own admission.
	if (Gameplay && Gameplay->HasData())
	{
		Gameplay->ApplyLoadedPlayChanges(Screen);
	}
	const int32 Vision = Facts.IsValid() ? Facts->GetFact(NAME_Vision) : 0;
	UWorld* World = GetWorld();
	TMap<int32, AActor*> Actors;
	if (auto* Index = DinkPerf::FixesEnabled() ? UDinkScreenIndexSubsystem::Get(World) : nullptr)
	{
		Index->CollectOrigins(Screen, Actors);
	}
	else if (World)
	{
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			const UDinkOriginComponent* Origin = UDinkOriginComponent::FindOnActor(*It);
			if (Origin && Origin->OriginId.Screen == Screen)
			{
				Actors.Add(Origin->OriginId.Placement, *It);
			}
		}
	}
	// Removed placements stay hidden (editor_type 1, or 6/7/8 not yet due).
	for (const TPair<int32, AActor*>& Pair : Actors)
	{
		if (WorldState.IsValid() && WorldState->IsPlacementRemoved(FDinkOriginId(Screen, Pair.Key)))
		{
			Pair.Value->SetActorHiddenInGame(true);
			Pair.Value->SetActorEnableCollision(false);
		}
	}
	// Presentation: the placements update_play_changes rewrote show the save's picture (live or drawn into the background).
	if (Gameplay && Gameplay->HasData())
	{
		Gameplay->PresentPlacementPictures(Screen);
	}
	if (!Gameplay->HasData())
	{
		// No map.dat table (Scripts/sync_gameplay_data.py not run): the actors' scripts only.
		TArray<int32> Keys;
		Actors.GetKeys(Keys);
		Keys.Sort();
		for (const int32 Key : Keys)
		{
			AActor* Actor = Actors[Key];
			const UDinkOriginComponent* Origin = UDinkOriginComponent::FindOnActor(Actor);
			const ADinkPlaceholderActor* Placeholder = Cast<ADinkPlaceholderActor>(Actor);
			if ((WorldState.IsValid() && WorldState->IsPlacementRemoved(Origin->OriginId)) || (Placeholder && Placeholder->Vision != 0 && Placeholder->Vision != Vision))
			{
				continue;
			}
			if (!Actor->ActorHasTag(DinkFamilyCollisionFit::PromotedBackgroundTag) &&
				!Origin->ScriptName.IsNone() && HasProcedure(Origin->ScriptName, NAME_Main))
			{
				RunForActor(Actor, NAME_Main);
			}
		}
		return;
	}
	// place_sprites_game (D:6040-6140): every active live placement (type 1 after update_play_changes) of the current vision becomes
	// a sprite with map.dat's fields, and its script is loaded; then every script's main runs.
	// Placements without an actor in this world (headless tests, other maps) become virtual sprites.
    // Only migrated layered sources enter the original mixed-placement phase.
    // Legacy data/UE script handles retain their existing path.
    const bool Projected=Gameplay->UsesOriginalHardnessProjection(Screen);
    if(!Projected)Gameplay->PrepareLegacyOriginalIdentity(Screen);
    FString ProjectionError;
    if(Projected&&!Gameplay->PrepareOriginalHardnessPlacements(Screen,ProjectionError))
    {UE_LOG(LogDinkNarrative,Error,TEXT("original hardness placement phase refused: %s"),*ProjectionError);return;}
    // Allocate/reuse actual UE handles in the existing data order. The separate
    // original-slot plan controls hardness ties and original main dispatch only.
    const auto Placements=Gameplay->GetData().GetPlacementsOnScreen(Screen);
    const auto OriginalOrder=Projected?Gameplay->OriginalHardnessPlacementOrder(Screen):TArray<int32>();
    TMap<int32,int32> OriginalMains;
	TArray<int32> Mains;
	for (const FDinkPlacementInfo* P : Placements)
	{
		// update_play_changes (D:5974, 5786-5811) rewrites the type before place_sprites_game reads it (D:6036, 6083): a saved editor_type 2 or
		// 4 makes a background placement a live sprite, 3 or 5 draws a live one into the background. Tagged and legacy screens alike.
		const int32 Type = Gameplay->EffectiveHardnessPlacementType(*P);
		if (Type != 1 || (P->Vision != 0 && P->Vision != Vision) || (Projected&&!OriginalOrder.Contains(P->Origin.Placement)))
		{
			continue;
		}
		if (WorldState.IsValid() && WorldState->IsPlacementRemoved(P->Origin))
		{
			continue;
		}
		AActor* Actor = Actors.FindRef(P->Origin.Placement);
		const int32 Handle = Actor ? Director->HandleForActor(Actor) : Director->HandleForPlacement(Screen, P->Origin.Placement);
		if (Handle <= 1)
		{
			continue;
		}
		if (Actor)
		{
			Actor->SetActorHiddenInGame(false);
			Actor->SetActorEnableCollision(true);
		}
        if(Projected){Gameplay->BindOriginalHardnessPlacement(P->Origin,Handle);OriginalMains.Add(P->Origin.Placement,Handle);}
        else Gameplay->BindLegacyOriginalIdentity(P->Origin,Handle);
		Mains.Add(Handle);
	}
    if(Projected){Mains.Reset();for(int32 Owner:OriginalOrder)if(const auto* H=OriginalMains.Find(Owner))Mains.Add(*H);}
    if(Projected&&!Gameplay->FinishOriginalHardnessPlacements(Screen,ProjectionError))
    {UE_LOG(LogDinkNarrative,Error,TEXT("original hardness bindings refused: %s"),*ProjectionError);return;}
	for (const int32 Handle : Mains)
	{
		const FDinkSprite* S = Director->FindSprite(Handle);
		if (S && !S->Script.IsNone() && HasProcedure(S->Script, NAME_Main))
		{
			StartProcedure(S->Script, NAME_Main, Handle, {}, Screen);
		}
	}
}

void UDinkStorySubsystem::UpdatePlayerPush()
{
	const APawn* Pawn = Cast<APawn>(Director->GetDink().Actor.Get());
	if (!Pawn)
	{
		return;
	}
	// Pushing (D:13526): Dink keeps walking into hardness. Here: movement input but (almost) no movement.
	const FVector Input = Pawn->GetLastMovementInputVector();
	const bool bWalking = Input.Size2D() > 0.1;
	const bool bStuck = Pawn->GetVelocity().Size2D() < 30.0;
	const int32 Dir = bWalking ? Director->DirFromWorld(Director->GetDink().Screen, Pawn->GetActorLocation(), Input) : 0;
	Gameplay->UpdatePush(bWalking && bStuck, Dir, NowMs);
}

bool UDinkStorySubsystem::RunPlayerButton(int32 Button)
{
	if ((Button != 5 && Button != 6) || !Director || Menu.InstanceId != 0 || Director->GetDink().bFrozen || (Gameplay && Gameplay->IsBowActive()))
	{
		return false;
	}
	const FName Script = Button == 5 ? FName(TEXT("escape")) : FName(TEXT("button6"));
	if (!HasProcedure(Script, NAME_Main))
	{
		return false;
	}
	const int32 Sprite = Button == 5 ? UDinkDirector::HandleNoSprite : 1;
	return StartProcedure(Script, NAME_Main, Sprite, {}, Director->GetDink().Screen, /*bNewInstance*/ true) != 0;
}

bool UDinkStorySubsystem::TryTalk(APawn* Pawn)
{
	if (!Pawn || !Director || Menu.InstanceId != 0)
	{
		return false;
	}
	// Frozen, or drawing the bow (Dink's brain runs process_bow and returns before the talk key, dink.cpp:14761-14766).
	if (Director->GetDink().bFrozen || (Gameplay && Gameplay->IsBowActive()))
	{
		return false;
	}
	// The original's rule first (run_through_tag_list_talk, in the screen's pixels); then, for the
	// greybox's sake, the nearest scripted actor within 3.5 m in front of the player.
	if (const int32 Target = Gameplay->FindTalkTarget(1))
	{
		const FDinkSprite* Sprite = Director->FindSprite(Target);
		UE_LOG(LogDinkNarrative, Log, TEXT("talk: sprite %d (%s, %s) from Dink at %.0f,%.0f dir %d on screen %d"), Target, Sprite ? *Sprite->Script.ToString() : TEXT("?"),
			Sprite ? *Sprite->Origin.ToString() : TEXT("-"), Director->GetDink().X, Director->GetDink().Y, Director->GetDink().Dir, Director->GetDink().Screen);
		return Sprite && NoteTalk(StartProcedure(Sprite->Script, NAME_Talk, Target, {}, Sprite->Screen));
	}
	UE_LOG(LogDinkNarrative, Log, TEXT("talk: no sprite by the original rule from Dink at %.0f,%.0f dir %d on screen %d; nearest actor in front"),
		Director->GetDink().X, Director->GetDink().Y, Director->GetDink().Dir, Director->GetDink().Screen);
	UWorld* World = Pawn->GetWorld();
	const FVector From = Pawn->GetActorLocation();
	const FVector Forward = Pawn->GetActorForwardVector();
	constexpr double MaxDistance = 350.0;
	AActor* Best = nullptr;
	double BestDistance = MaxDistance;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		AActor* Actor = *It;
		const UDinkOriginComponent* Origin = UDinkOriginComponent::FindOnActor(Actor);
		// Placements, and sprites scripts created (create_sprite + sp_script: the letter, the bridge guard...).
		// Authored targets already used physical geometry above; the legacy 3.5 m
		// fallback must not reopen their old origin-based interaction range.
		if ((!Origin && !Director->HandleByActor.Contains(Actor)) || Actor->IsHidden() || Actor == Pawn)
		{
			continue;
		}
		FVector Delta = (Actor->GetActorLocation() - From) * FVector(1, 1, 0);
		double Distance = Delta.Size();
		if (Actor->ActorHasTag(TEXT("DinkAuthoredArt")))
		{
			// Bug A66 (playtest 20 Nov 2026): the mother could not be talked to while Dink stood against her. In play (physical play
			// layer on) an authored character also answers the fallback, but only by her drawn body: within TalkReachCm + 50 cm of its
			// interaction body (never her old origin's 3.5 m). Off (the probe, parity tests): skipped as before.
			// Review of 22 Nov 2026, nit 11: part Touch (the talk is one of Dink's touches), on his screen, and not through a wall.
			if (!Gameplay || !Gameplay->IsPhysicalPlayPartOn(UDinkGameplay::EPhysicalPlayPart::Touch)) continue;
			const int32* Own = Director->HandleByActor.Find(Actor);
			const FDinkSprite* OwnSprite = Own ? Director->FindSprite(*Own) : nullptr;
			if (OwnSprite && OwnSprite->Screen != Director->GetDink().Screen) continue;
			double Body = TNumericLimits<double>::Max();
			FVector BodyNear = FVector::ZeroVector;
			TInlineComponentArray<UPrimitiveComponent*> Parts(Actor);
			for (const UPrimitiveComponent* Part : Parts)
			{
				if (!Part->IsRegistered() || !Part->ComponentHasTag(TEXT("DinkAuthoredInteraction"))) continue;
				const FVector Near = Part->Bounds.GetBox().GetClosestPointTo(From);
				if (FVector::Dist2D(Near, From) < Body) { Body = FVector::Dist2D(Near, From); BodyNear = Near; }
			}
			if (Body > 200.0) continue;
			FCollisionQueryParams WallParams(SCENE_QUERY_STAT(DinkA66TalkWall), false, Pawn);
			WallParams.AddIgnoredActor(Actor);
			FHitResult Wall;
			const FVector WallTo(BodyNear.X, BodyNear.Y, From.Z);
			if (World->LineTraceSingleByChannel(Wall, From, WallTo, ECC_Visibility, WallParams) ||
				World->LineTraceSingleByObjectType(Wall, From, WallTo, FCollisionObjectQueryParams(DinkCollision::PlayerBlock), WallParams)) continue;
			Delta = (Actor->GetActorLocation() - From) * FVector(1, 1, 0);
			Distance = Body;
		}
		if (Distance >= BestDistance || FVector::DotProduct(Delta.GetSafeNormal(), Forward) < -0.2)
		{
			continue;
		}
		const int32* Handle = Director->HandleByActor.Find(Actor);
		const FDinkSprite* Sprite = Handle ? Director->FindSprite(*Handle) : nullptr;
		if (Sprite && !Sprite->bActive)
		{
			continue;
		}
		const FName Script = Sprite ? Sprite->Script : Origin->ScriptName;
		if (Script.IsNone() || !HasProcedure(Script, NAME_Talk))
		{
			continue;
		}
		Best = Actor;
		BestDistance = Distance;
	}
	if (!Best)
	{
		return false;
	}
	if (!UDinkOriginComponent::FindOnActor(Best))
	{
		const int32 Handle = Director->HandleByActor.FindRef(Best);
		const FDinkSprite* Sprite = Director->FindSprite(Handle);
		return Sprite && NoteTalk(StartProcedure(Sprite->Script, NAME_Talk, Handle, {}, Sprite->Screen));
	}
	return NoteTalk(RunForActor(Best, NAME_Talk));
}

bool UDinkStorySubsystem::NoteTalk(int32 InstanceId)
{
	if (InstanceId == 0) return false;
	TalkInstance = InstanceId;
	++TalkSerial;
	return true;
}

// ---------------------------------------------------------------------------------------------
// Diagnostics

void UDinkStorySubsystem::ReportError(const FString& Message, bool bLogAsError)
{
	ErrorLog.Add(Message);
	if (ErrorLog.Num() > 2000)
	{
		ErrorLog.RemoveAt(0, ErrorLog.Num() - 2000);
	}
	AddEvent(TEXT("error"), Message);
	if (bQuietErrors)
	{
		UE_LOG(LogDinkNarrative, Log, TEXT("%s"), *Message);
	}
	else if (bLogAsError)
	{
		UE_LOG(LogDinkNarrative, Error, TEXT("%s"), *Message);
	}
	else
	{
		UE_LOG(LogDinkNarrative, Warning, TEXT("%s"), *Message);
	}
}

void UDinkStorySubsystem::AddEvent(FName Kind, const FString& Text, const FString& Detail)
{
	if (!bRecordEvents)
	{
		return;
	}
	FDinkNarrativeEvent E;
	E.TimeMs = NowMs;
	E.InstanceId = CurrentInstanceId;
	E.Kind = Kind;
	E.Text = Text;
	E.Detail = Detail;
	Events.Add(MoveTemp(E));
	if (Events.Num() > MaxEvents)
	{
		Events.RemoveAt(0, Events.Num() - MaxEvents);
	}
}

// ---------------------------------------------------------------------------------------------
// Save / load

bool UDinkStorySubsystem::RequestRestartGame()
{
    UWorld* World = GetWorld();
    if (!World || !World->IsGameWorld() || bInstantMode) return false;
    if (bRestartRequested || bRestartAwaitingWorld) return true;
    RestartMapName = UGameplayStatics::GetCurrentLevelName(World, true);
    if (RestartMapName.IsEmpty()) return false;
    bRestartRequested = true;
    return true;
}

bool UDinkStorySubsystem::HandlePendingRestart()
{
    UWorld* World = GetWorld();
    if (bRestartAwaitingWorld)
    {
        // OpenLevel queues travel. A further tick on the old world must not run
        // newgame or death again before the engine has replaced its actors.
        if (!World || World == RestartSourceWorld.Get() || !World->HasBegunPlay() ||
            !World->GetFirstPlayerController() || !World->GetFirstPlayerController()->GetPawn()) return true;
        bRestartAwaitingWorld = false;
        RestartSourceWorld.Reset();
        RestartMapName.Reset();
        bNewGamePending = true;
        UE_LOG(LogDinkNarrative, Display, TEXT("restart_game: fresh world ready; normal newgame startup pending"));
        return false;
    }
    if (!bRestartRequested) return false;
    if (!World || !World->IsGameWorld()) return true;
    bRestartRequested = false;
    bRestartAwaitingWorld = true;
    RestartSourceWorld = World;
    // These subsystems belong to the game instance, so level travel alone would
    // keep the dead player's facts, placement removals and running scripts.
    if (UDinkFactSubsystem* F = Facts.Get()) F->ResetToInitialValues();
    if (UDinkWorldStateSubsystem* State = WorldState.Get()) State->ResetState();
    NowMs = 0;
    ClockCarryMs = 0;
    NextInstanceId = 1;
    // The registered-hardness owners belong to the world being replaced: retained, the first one refused the new world's owner
    // of the same screen ("another retained body owner exists"), which held the loading gate and froze Dink for good, and their
    // strong component references kept the old world alive. Released before ResetRuntime, which rebuilds the slot history.
    if (Gameplay) Gameplay->ShutdownRuntimeHardness();
    ResetRuntime();
    bNewGamePending = false;
    bRunScreenScripts = true;
    UE_LOG(LogDinkNarrative, Display, TEXT("restart_game: replacing world %s with fresh initial state"), *RestartMapName);
    UGameplayStatics::OpenLevel(World, FName(*RestartMapName), true);
    return true;
}

void UDinkStorySubsystem::ResetRuntime()
{
	CloseInventory(/*bSound*/ false);
	Instances.Reset();
	ActiveTexts.Reset();
	Menu = FDinkMenu();
	CurrentInstanceId = 0;
	LastScreen = 0;
	NoteSaved();
	LastOutdoorScreen = 0;
	ShownBitmap = FDinkShownBitmap();
	if (Gameplay)
	{
		Gameplay->Reset();
		Gameplay->SetRandomSeed(StorySeed);
	}
	if (Director)
	{
		Director->ResetSprites();
		Director->FadeAlpha = Director->FadeTarget = 0.f;
	}
	if (Story.IsLoaded())
	{
		Story.ResetState(StorySeed);
		PushAllFactsToInk();
	}
}

FString UDinkStorySubsystem::SaveStateToJson()
{
	TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
	Root->SetNumberField(TEXT("version"), 1);
	Root->SetStringField(TEXT("ink"), Story.SaveStateJson());
	Root->SetNumberField(TEXT("nowMs"), NowMs);
	Root->SetNumberField(TEXT("nextInstanceId"), NextInstanceId);
	Root->SetNumberField(TEXT("lastScreen"), LastScreen);
	Root->SetNumberField(TEXT("lastOutdoorScreen"), LastOutdoorScreen);
	Root->SetNumberField(TEXT("menuInstance"), Menu.InstanceId);
	Root->SetNumberField(TEXT("menuSelected"), Menu.Selected);
	{
		TArray<TSharedPtr<FJsonValue>> Titles;
		for (const FString& T : Menu.TitleLines)
		{
			Titles.Add(MakeShared<FJsonValueString>(T));
		}
		Root->SetArrayField(TEXT("menuTitles"), Titles);
		Root->SetNumberField(TEXT("menuTitleColor"), Menu.TitleColor);
	}
	TArray<TSharedPtr<FJsonValue>> InstanceArray;
	for (const TUniquePtr<FDinkScriptInstance>& Ptr : Instances)
	{
		const FDinkScriptInstance& I = *Ptr;
		if (!I.IsAlive())
		{
			continue;
		}
		TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
		O->SetNumberField(TEXT("id"), I.Id);
		O->SetStringField(TEXT("script"), I.Script.ToString());
		O->SetStringField(TEXT("procedure"), I.Procedure.ToString());
		O->SetNumberField(TEXT("sprite"), I.Sprite);
		O->SetNumberField(TEXT("attachedTo"), I.AttachedTo);
		O->SetNumberField(TEXT("screen"), I.Screen);
		O->SetNumberField(TEXT("state"), static_cast<int32>(I.State));
		O->SetNumberField(TEXT("block"), static_cast<int32>(I.Block));
		O->SetNumberField(TEXT("blockUntilMs"), I.BlockUntilMs);
		O->SetNumberField(TEXT("blockRef"), I.BlockRef);
		O->SetNumberField(TEXT("parent"), I.ParentId);
		O->SetBoolField(TEXT("endWithProcedure"), I.bEndWithProcedure);
		O->SetStringField(TEXT("callbackProc"), I.CallbackProc.IsNone() ? FString() : I.CallbackProc.ToString());
		O->SetNumberField(TEXT("callbackMinMs"), I.CallbackMinMs);
		O->SetNumberField(TEXT("callbackRandomMs"), I.CallbackRandomMs);
		O->SetNumberField(TEXT("nextCallbackMs"), I.NextCallbackMs);
		O->SetNumberField(TEXT("menuSetY"), I.MenuSetY);
		O->SetNumberField(TEXT("menuTitleColor"), I.MenuTitleColor);
		TSharedRef<FJsonObject> Vars = MakeShared<FJsonObject>();
		for (const TPair<FString, int32>& V : I.Vars)
		{
			Vars->SetNumberField(V.Key, V.Value);
		}
		O->SetObjectField(TEXT("vars"), Vars);
		TArray<TSharedPtr<FJsonValue>> Titles;
		for (const FDinkStoryLine& T : I.MenuTitle)
		{
			TSharedRef<FJsonObject> TO = MakeShared<FJsonObject>();
			TO->SetStringField(TEXT("raw"), T.Raw);
			TO->SetStringField(TEXT("tags"), FString::Join(T.Tags, TEXT("\x1f")));
			Titles.Add(MakeShared<FJsonValueObject>(TO));
		}
		O->SetArrayField(TEXT("menuTitle"), Titles);
		InstanceArray.Add(MakeShared<FJsonValueObject>(O));
	}
	Root->SetArrayField(TEXT("instances"), InstanceArray);
	TArray<TSharedPtr<FJsonValue>> TextArray;
	for (const FDinkActiveText& T : ActiveTexts)
	{
		TSharedRef<FJsonObject> O = MakeShared<FJsonObject>();
		O->SetNumberField(TEXT("handle"), T.Handle);
		O->SetNumberField(TEXT("owner"), T.Owner);
		O->SetNumberField(TEXT("instance"), T.InstanceId);
		O->SetStringField(TEXT("text"), T.Text);
		O->SetStringField(TEXT("lineId"), T.LineId);
		O->SetNumberField(TEXT("color"), T.Color);
		O->SetNumberField(TEXT("expireMs"), T.ExpireMs);
		O->SetBoolField(TEXT("blocking"), T.bBlocking);
		O->SetBoolField(TEXT("xy"), T.bXY);
		O->SetNumberField(TEXT("x"), T.X);
		O->SetNumberField(TEXT("y"), T.Y);
		TextArray.Add(MakeShared<FJsonValueObject>(O));
	}
	Root->SetArrayField(TEXT("texts"), TextArray);
	Root->SetObjectField(TEXT("director"), Director->SaveState());
	Root->SetObjectField(TEXT("gameplay"), Gameplay->SaveState());

	FString Out;
	const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
	FJsonSerializer::Serialize(Root, Writer);
	return Out;
}

bool UDinkStorySubsystem::LoadStateFromJson(const FString& Json)
{
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid() || Root->GetIntegerField(TEXT("version")) != 1)
	{
		ReportError(TEXT("narrative save state does not parse (version 1 expected)"));
		return false;
	}
    if(Gameplay&&Gameplay->RequiresOriginalHardnessScreen(Root->GetIntegerField(TEXT("lastScreen"))))Gameplay->GateOriginalHardnessTransition();
	ResetRuntime();
	// A save made with scripts this story does not hold (DinkExpanded content packs switched off since, or a story version that
	// renamed a script): those instances, their Ink flows, texts and menu are left out, so the rest of the save loads as it was.
	TSet<int32> UnknownInstances;
	for (const TSharedPtr<FJsonValue>& V : Root->GetArrayField(TEXT("instances")))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		if (O.IsValid() && !Story.Names().ScriptToKnot.Contains(FName(*O->GetStringField(TEXT("script")))))
		{
			UnknownInstances.Add(O->GetIntegerField(TEXT("id")));
		}
	}
	FString InkState = Root->GetStringField(TEXT("ink"));
	if (UnknownInstances.Num() > 0)
	{
		UE_LOG(LogDinkNarrative, Warning, TEXT("narrative save: %d script instance(s) of scripts this story does not hold are left out"), UnknownInstances.Num());
		TSharedPtr<FJsonObject> Ink;
		const TSharedPtr<FJsonObject>* Flows = nullptr;
		if (FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(InkState), Ink) && Ink.IsValid() && Ink->TryGetObjectField(TEXT("flows"), Flows))
		{
			for (const int32 Id : UnknownInstances)
			{
				(*Flows)->RemoveField(FString::Printf(TEXT("i%d"), Id));
			}
			FString Current;
			if (Ink->TryGetStringField(TEXT("currentFlowName"), Current) && !(*Flows)->HasField(Current))
			{
				TArray<FString> Left;
				for (const auto& Flow : (*Flows)->Values)
				{
					Left.Add(FString(Flow.Key));
				}
				Ink->SetStringField(TEXT("currentFlowName"), Left.Contains(TEXT("DEFAULT_FLOW")) || Left.Num() == 0 ? FString(TEXT("DEFAULT_FLOW")) : Left[0]);
			}
			InkState.Reset();
			FJsonSerializer::Serialize(Ink.ToSharedRef(), TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&InkState));
		}
	}
	if (!Story.LoadStateJson(InkState))
	{
		ReportError(TEXT("narrative save: Ink state does not load"));
		return false;
	}
	NowMs = Root->GetNumberField(TEXT("nowMs"));
	NextInstanceId = Root->GetIntegerField(TEXT("nextInstanceId"));
	LastScreen = Root->GetIntegerField(TEXT("lastScreen"));
	LastOutdoorScreen = 0;
	Root->TryGetNumberField(TEXT("lastOutdoorScreen"), LastOutdoorScreen); // saves before 15 Nov 2026 have none
    bool SavedOriginal=false;
    const TSharedPtr<FJsonObject>* SavedGameplayPtr=nullptr;
    const auto SavedGameplay=Root->TryGetObjectField(TEXT("gameplay"),SavedGameplayPtr)?*SavedGameplayPtr:TSharedPtr<FJsonObject>();
    if(SavedGameplay.IsValid())
    {
        const auto Policy=SavedGameplay->TryGetField(TEXT("originalHardnessVisitV1"));
        if(Policy.IsValid()&&Policy->Type!=EJson::Boolean)
        {Gameplay->GateOriginalHardnessTransition();ReportError(TEXT("original hardness visit policy must be bool"));return false;}
        SavedGameplay->TryGetBoolField(TEXT("originalHardnessVisitV1"),SavedOriginal);
    }
    const bool RestartOriginalLoad=Gameplay->RequiresOriginalHardnessScreen(LastScreen)||SavedOriginal;
    if(RestartOriginalLoad)
    {
        auto DirectorState=MakeShared<FJsonObject>(*Root->GetObjectField(TEXT("director")));
        TArray<TSharedPtr<FJsonValue>> DinkOnly;
        for(const auto& V:DirectorState->GetArrayField(TEXT("sprites")))
            if(V->AsObject()->GetIntegerField(TEXT("handle"))==1)DinkOnly.Add(V);
        DirectorState->SetArrayField(TEXT("sprites"),DinkOnly);Director->LoadState(DirectorState);
    }
    else Director->LoadState(Root->GetObjectField(TEXT("director")));
	const TSharedPtr<FJsonObject>* GameplayState = nullptr;
	Gameplay->LoadState(Root->TryGetObjectField(TEXT("gameplay"), GameplayState) ? *GameplayState : nullptr);
	for (const TSharedPtr<FJsonValue>& V : Root->GetArrayField(TEXT("instances")))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		if (UnknownInstances.Contains(O->GetIntegerField(TEXT("id"))))
		{
			continue;
		}
		TUniquePtr<FDinkScriptInstance> New = MakeUnique<FDinkScriptInstance>();
		FDinkScriptInstance& I = *New;
		I.Id = O->GetIntegerField(TEXT("id"));
		I.Script = FName(*O->GetStringField(TEXT("script")));
		I.Procedure = FName(*O->GetStringField(TEXT("procedure")));
		I.Sprite = O->GetIntegerField(TEXT("sprite"));
		I.AttachedTo = O->GetIntegerField(TEXT("attachedTo"));
		I.Screen = O->GetIntegerField(TEXT("screen"));
		I.State = static_cast<EDinkInstanceState>(O->GetIntegerField(TEXT("state")));
		I.Block = static_cast<EDinkBlock>(O->GetIntegerField(TEXT("block")));
		I.BlockUntilMs = O->GetNumberField(TEXT("blockUntilMs"));
		I.BlockRef = O->GetIntegerField(TEXT("blockRef"));
		I.ParentId = O->GetIntegerField(TEXT("parent"));
		I.bEndWithProcedure = O->GetBoolField(TEXT("endWithProcedure"));
		const FString Callback = O->GetStringField(TEXT("callbackProc"));
		I.CallbackProc = Callback.IsEmpty() ? NAME_None : FName(*Callback);
		I.CallbackMinMs = O->GetIntegerField(TEXT("callbackMinMs"));
		I.CallbackRandomMs = O->GetIntegerField(TEXT("callbackRandomMs"));
		I.NextCallbackMs = O->GetNumberField(TEXT("nextCallbackMs"));
		I.MenuSetY = O->GetIntegerField(TEXT("menuSetY"));
		I.MenuTitleColor = O->GetIntegerField(TEXT("menuTitleColor"));
		for (const auto& Var : O->GetObjectField(TEXT("vars"))->Values)
		{
			I.Vars.Add(FString(*Var.Key), static_cast<int32>(Var.Value->AsNumber()));
		}
		for (const TSharedPtr<FJsonValue>& TV : O->GetArrayField(TEXT("menuTitle")))
		{
			TArray<FString> Tags;
			TV->AsObject()->GetStringField(TEXT("tags")).ParseIntoArray(Tags, TEXT("\x1f"));
			I.MenuTitle.Add(FDinkStoryLine::Parse(TV->AsObject()->GetStringField(TEXT("raw")), Tags));
		}
		Instances.Add(MoveTemp(New));
	}
	for (const TSharedPtr<FJsonValue>& V : Root->GetArrayField(TEXT("texts")))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		FDinkActiveText T;
		T.Handle = O->GetIntegerField(TEXT("handle"));
		T.Owner = O->GetIntegerField(TEXT("owner"));
		T.InstanceId = O->GetIntegerField(TEXT("instance"));
		if (UnknownInstances.Contains(T.InstanceId))
		{
			continue;
		}
		T.Text = O->GetStringField(TEXT("text"));
		T.LineId = O->GetStringField(TEXT("lineId"));
		T.Color = O->GetIntegerField(TEXT("color"));
		T.ExpireMs = O->GetNumberField(TEXT("expireMs"));
		T.bBlocking = O->GetBoolField(TEXT("blocking"));
		T.bXY = O->GetBoolField(TEXT("xy"));
		T.X = O->GetIntegerField(TEXT("x"));
		T.Y = O->GetIntegerField(TEXT("y"));
		T.ShownSerial = ++LastTextSerial; // not saved: a restored line is a new line to the click guard, and the next one differs from it
		ActiveTexts.Add(T);
	}
	const int32 MenuInstance = Root->GetIntegerField(TEXT("menuInstance"));
	if (FDinkScriptInstance* I = FindInstance(MenuInstance))
	{
		Story.SwitchFlow(I->FlowName());
		Menu = FDinkMenu();
		Menu.InstanceId = MenuInstance;
		Menu.Selected = Root->GetIntegerField(TEXT("menuSelected"));
		Menu.TitleColor = Root->GetIntegerField(TEXT("menuTitleColor"));
		for (const TSharedPtr<FJsonValue>& T : Root->GetArrayField(TEXT("menuTitles")))
		{
			Menu.TitleLines.Add(T->AsString());
		}
		Menu.Choices = Story.GetChoices();
	}
	// The fact store is the source of truth: whatever the Ink state held, facts win.
	PushAllFactsToInk();
    Gameplay->RebuildOriginalIdentityFromActualSprites();
    if(DinkHardness::RestartOriginalScreenOnLoad(RestartOriginalLoad))
    {
        const int32 LoadedScreen=LastScreen;
        for(const auto& Instance:Instances)if(Instance->IsAlive())FinishInstance(*Instance,TEXT("original marked-world load rebuild"));
        RemoveFinishedInstances();
        for(const auto& Text:ActiveTexts)RemoveTextSprite(Text.Handle);
        ActiveTexts.Reset();Menu=FDinkMenu();
        // Original load_game kills all runtime sprites, reloads smallMap and
        // restarts the screen. Saved editor overrides/pictures remain loaded.
        Director->ReleaseScreenSprites(LoadedScreen,{});
        Gameplay->RestartOriginalSavedRuntime();
        OnScreenEntered(LoadedScreen,true,0,true);
        if(Gameplay->IsHardnessLoading())
        {ReportError(TEXT("marked-world saved screen admission failed; gameplay remains gated"));return false;}
    }
    else Gameplay->FinishLegacyHardnessLoad(LastScreen);
	AddEvent(TEXT("load"), FString::Printf(TEXT("%d instances, %d texts"), Instances.Num(), ActiveTexts.Num()));
	return true;
}

void UDinkStorySubsystem::CaptureToSave(UDinkSaveGame* Save)
{
	if (Save && IsReady())
	{
		Save->SubsystemState.Add(NAME_Narrative, SaveStateToJson());
		NoteSaved(); // at a save machine too: the autosave is not needed at once after it
	}
}

static TAutoConsoleVariable<int32> CVarDinkSaveRelocate(TEXT("dink.Save.RelocateToPixel"), 1,
	TEXT("1: loading a save whose pawn transform is more than 1 m from Dink's saved 1997 pixel (a save from another world scale, WORLD_SCALE.md) stands the pawn on that pixel; 0: the saved transform as it is."));

void UDinkStorySubsystem::RestoreFromSave(const UDinkSaveGame* Save)
{
	if (!Save || !IsReady())
	{
		return;
	}
	bNewGamePending = false;
	if (const FString* State = Save->SubsystemState.Find(NAME_Narrative))
	{
		LoadStateFromJson(*State);
		// World scale (doc/remaster/WORLD_SCALE.md): the save holds the pawn's absolute transform, which belongs to the layout
		// it was written in; Dink's 1997 pixel and screen are the authority. Within one layout both agree to a fraction of a
		// pixel; a save from another layout scale is more than a metre off: stand the pawn on his saved pixel.
		if (Director && CVarDinkSaveRelocate.GetValueOnGameThread() != 0)
		{
			FDinkSprite& Dk = Director->GetDink();
			APawn* Pawn = GetWorld() ? UGameplayStatics::GetPlayerPawn(GetWorld(), 0) : nullptr;
			FVector Want;
			if (Pawn && Dk.Screen > 0 && Director->PixelToWorld(Dk.Screen, Dk.X, Dk.Y, Want) &&
				FVector::Dist2D(Pawn->GetActorLocation(), Want) > 100.0)
			{
				UE_LOG(LogDinkNarrative, Display, TEXT("save from another world scale: Dink stood %.0f cm from his saved pixel (%d: %.0f, %.0f); moved onto it"),
					FVector::Dist2D(Pawn->GetActorLocation(), Want), Dk.Screen, Dk.X, Dk.Y);
				Want.Z = Pawn->GetActorLocation().Z;
				Pawn->SetActorLocation(Want, false, nullptr, ETeleportType::TeleportPhysics);
			}
		}
	}
	else
	{
		ResetRuntime();
	}
	// The save moved the pawn in one step: have the greybox find the saved screen now. Left to its 0.25 s check, PollScreenChange
	// saw the screen the pawn had left, entered it (its scripts, its sprites, its exit time) and only then the saved one.
	if (UWorld* World = GetWorld(); World && World->IsGameWorld())
	{
		if (UDinkGreyboxSubsystem* Greybox = World->GetSubsystem<UDinkGreyboxSubsystem>())
		{
			Greybox->RefreshCurrentScreen();
		}
		// Music after a load: the director replayed the saved script track (playmidi); the loaded screen's own music wins
		// where it has one, as 1997's load_game -> StopMidi, load_map -> check_midi (dink.cpp:1331, 1020) plays it. Without
		// this a cutscene track a script never stopped (s1-h1-o.c's insper.mid) replaced the screen's music on every load.
		if (UDinkAudioSubsystem* Audio = World->GetSubsystem<UDinkAudioSubsystem>())
		{
			Audio->ReplayScreenMusic();
		}
	}
	NoteSaved();
}

FString FDinkSmokeReport::ToText() const
{
	FString Out;
	Out += FString::Printf(TEXT("entry points: %d\ncompleted: %d\nhit step cap: %d (of which looping through a blocking command - wait, move_stop... - i.e. the original's endless idle loops: %d)\nstalled: %d\nwith runtime errors: %d\n"),
		EntryPoints, Completed, HitStepCap, CapInIdleLoop, Stalled, WithErrors);
	Out += FString::Printf(TEXT("lines run: %lld; spoken lines: %d (of which not shown, as in the engine - speaker 0 or say_stop_npc while talking: %d); commands: %d; menus: %d\n"), TotalLines, SpokenLines, SaySkipped, Commands, Menus);
	Out += FString::Printf(TEXT("\ntargets the story calls but does not contain (scripts or procedures absent from the original game; count):\n"));
	TArray<FString> Missing;
	MissingTargets.GetKeys(Missing);
	Missing.Sort();
	for (const FString& M : Missing)
	{
		Out += FString::Printf(TEXT("  %s %d\n"), *M, MissingTargets[M]);
	}
	Out += TEXT("\ncommands executed (name count):\n");
	TArray<TPair<FName, int32>> Sorted;
	for (const TPair<FName, int32>& C : CommandCounts)
	{
		Sorted.Add(C);
	}
	Sorted.Sort([](const TPair<FName, int32>& A, const TPair<FName, int32>& B) { return A.Value != B.Value ? A.Value > B.Value : A.Key.LexicalLess(B.Key); });
	for (const TPair<FName, int32>& C : Sorted)
	{
		Out += FString::Printf(TEXT("  %s %d\n"), *C.Key.ToString(), C.Value);
	}
	Out += FString::Printf(TEXT("\nentry points that hit the step cap (%d):\n"), CappedEntries.Num());
	for (const FString& E : CappedEntries)
	{
		Out += TEXT("  ") + E + TEXT("\n");
	}
	Out += FString::Printf(TEXT("\nentry points that stalled (%d):\n"), StalledEntries.Num());
	for (const FString& E : StalledEntries)
	{
		Out += TEXT("  ") + E + TEXT("\n");
	}
	Out += FString::Printf(TEXT("\nerrors (%d):\n"), Errors.Num());
	for (const FString& E : Errors)
	{
		Out += TEXT("  ") + E + TEXT("\n");
	}
	return Out;
}
