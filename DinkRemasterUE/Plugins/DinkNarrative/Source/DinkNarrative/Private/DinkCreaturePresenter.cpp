#include "DinkCreaturePresenter.h"
#include "DinkCreatureClassComponent.h"
#include "DinkCreatureComponent.h"
#include "DinkCreatureEvents.h"
#include "DinkCreatureOneShots.h"
#include "DinkCreatureSubsystem.h"
#include "DinkDirector.h"
#include "DinkGameplay.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "DinkOriginComponent.h"
#include "DinkScriptSpriteComponent.h"
#include "DinkStorySubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"

namespace
{
	const FName C_PFrame(TEXT("pframe"));
	const FName C_Seq(TEXT("seq")), C_PSeq(TEXT("pseq")), C_Frame(TEXT("frame")), C_BaseWalk(TEXT("base_walk")), C_BaseDeath(TEXT("base_death")),
		C_Size(TEXT("size")), C_Hitpoints(TEXT("hitpoints")), C_Brain(TEXT("brain"));
}

bool UDinkCreaturePresenter::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

void FDinkCreaturePresentTickFunction::ExecuteTick(float DeltaTime, ELevelTick TickType, ENamedThreads::Type CurrentThread, const FGraphEventRef& MyCompletionGraphEvent)
{
	if (!IsValid(Target) || TickType == LEVELTICK_ViewportsOnly) return;
	Target->Present();
	// The drops and thrown parts of the last frame move on (their own time, nothing of the simulation's).
	if (UDinkCreatureSubsystem* Creatures = Target->GetWorld() ? Target->GetWorld()->GetSubsystem<UDinkCreatureSubsystem>() : nullptr) Creatures->StepGore(DeltaTime);
}

void UDinkCreaturePresenter::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (!UDinkCreatureSubsystem::IsClassArtAllowed() || !InWorld.PersistentLevel || PresentTick.IsTickFunctionRegistered()) return;
	PresentTick.Target = this;
	PresentTick.TickGroup = TG_PostUpdateWork;
	PresentTick.bCanEverTick = true;
	PresentTick.bStartWithTickEnabled = true;
	PresentTick.RegisterTickFunction(InWorld.PersistentLevel);
}

void UDinkCreaturePresenter::Deinitialize()
{
	if (PresentTick.IsTickFunctionRegistered()) PresentTick.UnRegisterTickFunction();
	Super::Deinitialize();
}

float UDinkCreaturePresenter::SequenceDuration(const UDinkGameplay& Game, int32 Sequence)
{
	if (Sequence <= 0) return 0.f;
	if (const float* Known = Durations.Find(Sequence)) return *Known;
	// The animator shows frame f for its delay and ends at the first slot without a picture (UDinkGameplay::Animate).
	const FDinkGameplayData& Data = Game.GetData();
	int32 Ms = 0;
	for (int32 Frame = 1; Frame <= 64 && Data.FrameCode(Sequence, Frame) >= 1; ++Frame) Ms += FMath::Max(0, Data.FrameDelay(Sequence, Frame));
	return Durations.Add(Sequence, Ms / 1000.f);
}

void UDinkCreaturePresenter::Present()
{
	UWorld* World = GetWorld();
	UDinkCreatureSubsystem* Creatures = World ? World->GetSubsystem<UDinkCreatureSubsystem>() : nullptr;
	const UGameInstance* Instance = World ? World->GetGameInstance() : nullptr;
	const UDinkStorySubsystem* Story = Instance ? Instance->GetSubsystem<UDinkStorySubsystem>() : nullptr;
	// const: this layer reads the simulation and writes only to its own bodies.
	const UDinkDirector* Director = Story ? Story->GetDirector() : nullptr;
	const UDinkGameplay* Game = Story ? Story->GetGameplay() : nullptr;
	if (!Creatures || !Director || !Game || Creatures->GetClassBindings().IsEmpty()) return;

	const int32 Screen = Director->GetCurrentScreen();
	const int32 ResetSerial = Director->GetSpriteResetSerial();
	if (Screen != SeenScreen || ResetSerial != SeenResetSerial)
	{
		// The original redraws the screen: its corpse sprites go, and the sprites of the old screen did not die. A save
		// restored on the same screen does the same without a change of number: the director drops its sprites and makes
		// them again under the handles they had, so everything remembered by handle is stale (the carcass of a pillbug that
		// is alive again; a recreated script sprite's body that still needs this step as its tick prerequisite).
		SeenScreen = Screen;
		SeenResetSerial = ResetSerial;
		Seen.Reset();
		ScriptRemains.Reset();
		Creatures->ClearCorpses();
	}
	if (UDinkCreatureEventSubsystem* Events = World->GetSubsystem<UDinkCreatureEventSubsystem>()) Events->Observe(*Director);
	TSet<int32, DefaultKeyFuncs<int32>, TInlineSetAllocator<64>> Alive;
	for (const TPair<int32, FDinkSprite>& Pair : Director->GetSprites())
	{
		const FDinkSprite& Sprite = Pair.Value;
		AActor* Actor = Sprite.Actor.Get();
		if (Pair.Key == 1 || Sprite.bText || !Sprite.bActive || !Actor || (Sprite.Screen > 0 && Sprite.Screen != Screen)) continue;
		// A pig killed by pig_brain stays active while it plays sequence 164 under brain 7 (dink.cpp:13378-13381): its body bursts now.
		if (Sprite.bBurstKill) continue;
		const int32 Seq = Sprite.GetProp(C_Seq), PSeq = Sprite.GetProp(C_PSeq), Size = Sprite.GetProp(C_Size, 100);
		UDinkCreatureClassComponent* Body = UDinkCreatureSubsystem::FindClassBody(Actor);
		DinkCreatureClass::FSpriteView View;
		View.Seq = Seq;
		View.PSeq = PSeq;
		View.BaseWalk = Sprite.GetProp(C_BaseWalk, -1);
		if (Body)
		{
			if (UDinkCreatureClassComponent* Next = Creatures->ExchangeClassBody(*Body, View, Actor->IsA<ADinkScriptSpriteActor>() ? -ScriptSpriteLiftCm : 0.f, Size > 0 ? Size : 100))
			{
				Body = Next;
				Seen.Remove(Pair.Key); // a body never seen: it gets its tick order below, and the old one's life points are not its own
			}
		}
		else if (Sprite.bSpawned && Actor->IsA<ADinkScriptSpriteActor>())
		{
			const float Yaw = float(DinkCreatureClass::DirYawDegrees(DinkCreatureClass::DirOfSequence(Seq > 0 ? Seq : PSeq)));
			Body = Creatures->PresentScriptSprite(Actor, View, -ScriptSpriteLiftCm, Yaw, Size > 0 ? Size : 100);
		}
		if (!Body)
		{
			// The placements with a creature row of their own (creatures.json `placements`: the five Stonebrook pigs that feed, the
			// pillbugs of screen 438) have no class body, but they die as their class does. Without this they were gone without a
			// body or a drop of blood (seen 30 Dec 2026, SCR_407).
			const ADinkPlaceholderActor* Placed = Cast<ADinkPlaceholderActor>(Actor);
			if (!Placed || !Placed->Origin || !Actor->FindComponentByClass<UDinkCreatureComponent>()) continue;
			FSeen& Entry = Seen.FindOrAdd(Pair.Key);
			Entry.ClassId = Placed->Origin->ClassId;
			Entry.Ground = Actor->GetActorLocation();
			Entry.Yaw = float(Actor->GetActorRotation().Yaw); // the director turns these actors with their sprite (ApplyDir)
			Entry.Hitpoints = Sprite.GetProp(C_Hitpoints);
			Entry.Brain = Sprite.GetProp(C_Brain);
			Entry.Sequence = Seq > 0 ? Seq : PSeq;
			Entry.SizePercent = Size > 0 ? Size : 100;
			Alive.Add(Pair.Key);
			continue;
		}
		// A script that lays the remains out itself: Mog's `die` (en-gmog.c:44-53) takes the brain away and shows the corpse
		// picture 785 on the LIVING sprite (it goes on talking), so add_kill_sprite never runs. A still picture that is a
		// corpse of the class's rows is drawn as that corpse in its pool, with the death clip, exactly as a kill's; the
		// standing body is hidden while the sprite shows it. The corpse goes with the screen (ClearCorpses).
		const bool bRemainsPicture = Seq <= 0 && PSeq > 0 && Creatures->GetClassBindings().ContainsByPredicate([Body, PSeq](const FDinkCreatureClassBinding& B)
			{ return B.ClassId == Body->GetClassId() && B.Corpses.ContainsByPredicate([PSeq](const FDinkCreatureCorpse& C) { return C.Sequences.Contains(PSeq); }); });
		if (bRemainsPicture && !ScriptRemains.Contains(Pair.Key) &&
			Creatures->LeaveCorpse(Body->GetClassId(), -1, Sprite.Dir, Body->GetShownLocation(), Body->GetShownYaw(), Size > 0 ? Size : 100, PSeq - 5))
		{
			ScriptRemains.Add(Pair.Key);
			if (UDinkCreatureDeathSubsystem* Deaths = World->GetSubsystem<UDinkCreatureDeathSubsystem>()) Deaths->BeginDeath(*Body, Creatures->GetNewestCorpse());
			Body->SetHiddenInGame(true);
		}
		else if (!bRemainsPicture && ScriptRemains.Remove(Pair.Key) > 0) Body->SetHiddenInGame(false); // the script stood it up again
		if (ScriptRemains.Contains(Pair.Key))
		{
			Alive.Add(Pair.Key); // followed, but neither posed nor read for a later kill: its remains already lie there
			// The director shows a script sprite's grey marker again when its picture changes to one no layer draws (785 here).
			if (const ADinkScriptSpriteActor* ScriptActor = Cast<ADinkScriptSpriteActor>(Actor); ScriptActor && ScriptActor->Marker && !ScriptActor->Marker->bHiddenInGame)
				ScriptActor->Marker->SetHiddenInGame(true);
			Seen.Remove(Pair.Key);
			continue;
		}
		// The body shows this frame's sprite: it ticks after this step (both are in TG_PostUpdateWork).
		if (!Seen.Contains(Pair.Key) && PresentTick.IsTickFunctionRegistered()) Body->PrimaryComponentTick.AddPrerequisite(this, PresentTick);
		FDinkCreatureSpriteState State;
		State.Seq = Seq;
		State.PSeq = PSeq;
		State.Frame = Sprite.GetProp(C_Frame);
		State.PFrame = Sprite.GetProp(C_PFrame);
		State.Dir = Sprite.Dir;
		State.SizePercent = Size > 0 ? Size : 100;
		State.SequenceDurationS = SequenceDuration(*Game, Seq);
		FQuat Facing;
		if (Director->GetSpriteFacingRotation(Sprite, Facing))
		{
			State.bHasFacing = true;
			State.FacingYawDeg = float(Facing.Rotator().Yaw);
		}
		Body->ApplySpriteState(State);
		if (const FSeen* Before = Seen.Find(Pair.Key); Before && (UDinkCreatureEventSubsystem::CostsLife(Before->Hitpoints, Sprite.GetProp(C_Hitpoints)) ||
			(!Before->bHeadless && Sprite.bHeadless))) Body->PlayOneShot(EDinkCreatureOneShot::Hit); // a hit that costs life, or the duck's head-pop
		FSeen& Entry = Seen.FindOrAdd(Pair.Key);
		Entry.ClassId = Body->GetClassId();
		Entry.Ground = Body->GetShownLocation();
		Entry.Yaw = Body->GetShownYaw();
		Entry.Hitpoints = Sprite.GetProp(C_Hitpoints);
		Entry.Brain = Sprite.GetProp(C_Brain);
		Entry.Sequence = Seq > 0 ? Seq : PSeq;
		Entry.SizePercent = State.SizePercent;
		Entry.bHeadless = Sprite.bHeadless;
		Alive.Add(Pair.Key);
	}
	for (auto It = Seen.CreateIterator(); It; ++It)
	{
		if (Alive.Contains(It.Key())) continue;
		const FSeen& Last = It.Value();
		const FDinkSprite* Sprite = Director->FindSprite(It.Key());
		// The kill path of UDinkGameplay::ProcessDamage (pill_brain 9, dragon_brain 10): the hit points ran out, `die` ran
		// and left the brain alone, add_kill_sprite (dink.cpp:12359) removed the sprite. Anything else that removes a
		// sprite (sp_active, sp_kill, a script's own handling) leaves no corpse, as in the original.
		// The brain is no witness: a goblin (en-gh, en-gs: brain 16) killed by one blow is brain 9 from its `hit`, or 0 from
		// people_brain, before this step sees it again, and every such goblin vanished without a body (seen 29 Dec 2026, SCR_712).
		const bool bKilled = Sprite && !Sprite->bActive && Last.Hitpoints >= 1 && Sprite->GetProp(C_Hitpoints) < 1 && (Sprite->bKillSprite ||
			((Last.Brain == 9 || Last.Brain == 10) && Sprite->GetProp(C_Brain) == Last.Brain));
		// The port removes the sprite without the direction change the engine makes for the corpse; it is made here.
		if (bKilled)
		{
			// Where the body is shown now: it moved once more after this step last read it (the bodies tick after the
			// presenter), and it stays put once its actor is hidden. A sprite whose actor is gone keeps the last reading.
			const UDinkCreatureClassComponent* Body = UDinkCreatureSubsystem::FindClassBody(Sprite->Actor.Get());
			if (Creatures->LeaveCorpse(Last.ClassId, Sprite->GetProp(C_BaseDeath, -1), DinkCreatureClass::KillDir(Last.Brain, Sprite->Dir),
				Body ? Body->GetShownLocation() : Last.Ground, Body ? Body->GetShownYaw() : Last.Yaw, Last.SizePercent, Sprite->GetProp(C_BaseWalk, 0)) && Body)
				if (UDinkCreatureDeathSubsystem* Deaths = World->GetSubsystem<UDinkCreatureDeathSubsystem>()) Deaths->BeginDeath(*Body, Creatures->GetNewestCorpse());
		}
		else if (Sprite && Sprite->bBurstKill)
		{
			// duck_brain's second hit (dink.cpp:12728-12740) and pig_brain's kill (13370-13382): the sprite goes in the blood
			// burst of sequence 164. Only that kill path marks it (UDinkGameplay::ProcessDamage): a duck or pig a script
			// removes (sp_active 0, sp_kill) bursts no more than in the original. The row decides by the picture and the
			// brain the sprite had; a row without `bursts` leaves nothing.
			// With a burst_death clip (owner decision 16 Nov 2026: no creature death is withheld) the body first falls where it
			// stood and the same burst comes where the clip ends; without one (or dink.Creature.DeathClips 0) at once, as in 1997.
			const UDinkCreatureClassComponent* Body = UDinkCreatureSubsystem::FindClassBody(Sprite->Actor.Get());
			const FName ClassId = Last.ClassId;
			const int32 Sequence = Last.Sequence, Brain = Last.Brain, SizePercent = Last.SizePercent;
			TWeakObjectPtr<UDinkCreatureSubsystem> WeakCreatures(Creatures);
			UDinkCreatureDeathSubsystem* Deaths = World->GetSubsystem<UDinkCreatureDeathSubsystem>();
			if (!Body || !Deaths || !Deaths->BeginBurstDeath(*Body, [WeakCreatures, ClassId, Sequence, Brain, SizePercent](const FVector& Ground)
				{
					if (UDinkCreatureSubsystem* C = WeakCreatures.Get()) C->Burst(ClassId, Sequence, Brain, Ground, SizePercent);
				}))
			{
				Creatures->Burst(ClassId, Sequence, Brain, Body ? Body->GetShownLocation() : Last.Ground, SizePercent);
			}
		}
		It.RemoveCurrent();
	}
}
