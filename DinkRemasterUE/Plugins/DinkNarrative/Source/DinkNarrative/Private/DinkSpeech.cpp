#include "DinkAudioSubsystem.h"
#include "DinkBodyAnimInstance.h"
#include "DinkDirector.h"
#include "DinkHumanoidComponent.h"
#include "DinkStorySubsystem.h"
#include "Dom/JsonObject.h"
#include "Engine/GameInstance.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/Base64.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"

namespace
{
constexpr float CueRate = 40.f;
TAutoConsoleVariable<int32> SpeechTrace(TEXT("dink.Speech.Trace"), 0, TEXT("Log active speaker, elapsed time and speech pose for dialogue review."));
const FName OpenName(TEXT("Speech_Open")), RoundName(TEXT("Speech_Round")), WideName(TEXT("Speech_Wide"));

void Pose(USkeletalMeshComponent* Mesh, const FVector2f& Mouth, float Nod)
{
	if (const USkeletalMesh* Asset = Mesh->GetSkeletalMeshAsset(); Asset && Asset->FindMorphTarget(OpenName))
	{
		Mesh->SetMorphTarget(OpenName, Mouth.X);
		Mesh->SetMorphTarget(RoundName, FMath::Max(-Mouth.Y, 0.f));
		Mesh->SetMorphTarget(WideName, FMath::Max(Mouth.Y, 0.f));
	}
	if (UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(Mesh->GetAnimInstance()))
		Body->SetSpeechNod(Nod);
}

// The handful of scripted reactions without recordings (sob, sniff, etc.)
// get a short breath rather than repeated mouth flaps for the text lifetime.
FVector2f Reaction(float Seconds)
{
	const float Breath = FMath::SmoothStep(0.f, .12f, Seconds) * (1.f - FMath::SmoothStep(.17f, .48f, Seconds));
	return FVector2f(.42f, -.27f) * Breath;
}
}

int32 FDinkVoiceTable::LoadSpeech(const FString& Filename)
{
	FString Text, Schema;
	TSharedPtr<FJsonObject> Root;
	const TSharedPtr<FJsonObject>* Cues;
	const TArray<TSharedPtr<FJsonValue>>* Fallback;
	double Hz = 0.;
	if (!FFileHelper::LoadFileToString(Text, *Filename) ||
		!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root ||
		!Root->TryGetStringField(TEXT("schema"), Schema) || Schema != TEXT("dink-speech/1") ||
		!Root->TryGetNumberField(TEXT("hz"), Hz) || Hz != CueRate ||
		!Root->TryGetObjectField(TEXT("lines"), Cues) || !Root->TryGetArrayField(TEXT("fallback"), Fallback)) return 0;
	for (const auto& Id : *Fallback) UnvoicedDialogue.Add(Id->AsString());
	int32 Count = 0;
	for (const auto& Pair : (*Cues)->Values)
	{
		FDinkVoiceLine* Line = Lines.Find(FString(Pair.Key.ToView()));
		FString Encoded;
		TArray<uint8> Bytes;
		if (!Line || !Pair.Value->TryGetString(Encoded) || !FBase64::Decode(Encoded, Bytes) ||
			Bytes.Num() < 4 || (Bytes.Num() & 1) || FMath::Abs(Bytes.Num() / (2.f * CueRate) - Line->DurationS) > .15f) continue;
		Line->Speech = MoveTemp(Bytes);
		++Count;
	}
	return Count;
}

FVector2f FDinkVoiceLine::MouthAt(float Seconds) const
{
	const float Frame = Seconds * CueRate;
	if (!FMath::IsFinite(Frame) || Frame < 0.f || Frame >= Speech.Num() / 2 - 1) return FVector2f::ZeroVector;
	const int32 Index = FMath::FloorToInt(Frame);
	const auto At = [this](int32 I)
	{
		return FVector2f(Speech[2 * I] / 255.f, (Speech[2 * I + 1] - 128.f) / 127.f);
	};
	return FMath::Lerp(At(Index), At(Index + 1), Frame - Index);
}

void UDinkAudioSubsystem::ResetSpeech()
{
	for (auto& Pair : Faces)
		if (USkeletalMeshComponent* Mesh = Pair.Key.Get()) Pose(Mesh, FVector2f::ZeroVector, 0.f);
	Faces.Reset();
	SpeechStarts.Reset();
	ConversationPartner.Reset();
	if (Attention > 0.f && GetWorld() && GetWorld()->GetFirstPlayerController())
		if (const ACharacter* Hero = GetWorld()->GetFirstPlayerController()->GetCharacter())
			if (auto* Body = Cast<UDinkBodyAnimInstance>(Hero->GetMesh()->GetAnimInstance())) Body->SetLookAt(FVector::ZeroVector, 0.f);
	Attention = 0.f;
}

void UDinkAudioSubsystem::UpdateSpeech(UDinkDirector* Director, float DeltaTime)
{
	UGameInstance* GI = GetWorld()->GetGameInstance();
	const UDinkStorySubsystem* Story = GI ? GI->GetSubsystem<UDinkStorySubsystem>() : nullptr;
	if (!Story || !Director) { if (!Faces.IsEmpty() || Attention > 0.f) ResetSpeech(); return; }
	if (bVoicesPaused || Story->IsInventoryOpen()) return;
	const auto& Texts = Story->GetActiveTexts();
	if (Texts.IsEmpty() && Faces.IsEmpty() && VoiceTracker.Playing.IsEmpty() && Attention == 0.f) return;
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	ACharacter* Hero = PC ? PC->GetCharacter() : nullptr;
	USkeletalMeshComponent* Player = Hero ? Hero->GetMesh() : nullptr;
	const float Dt = FMath::Clamp(DeltaTime, 0.f, .1f);
	bool Talking = false;
	for (auto& Pair : Faces) Pair.Value.Text = 0;
	auto Speak = [&](int32 Owner, int32 Text, const FString& Id, float Time, bool Unvoiced)
	{
		if (Owner <= 0 || Owner == UDinkDirector::HandleNoSprite) return;
		const FDinkVoiceLine* Line = Voices.Find(Id);
		if (!Unvoiced && (!Line || Line->Speech.IsEmpty())) return;
		USkeletalMeshComponent* Mesh = Player;
		if (Owner != 1)
		{
			const FDinkSprite* Sprite = Director->FindSprite(Owner);
			AActor* Actor = Sprite && Sprite->bActive ? Sprite->Actor.Get() : nullptr;
			if (!Actor || Actor->IsHidden()) return;
			Mesh = Actor->FindComponentByClass<UDinkHumanoidComponent>();
		}
		if (!Mesh || !Mesh->IsVisible() || !Mesh->GetSkeletalMeshAsset()) return;
		if (Owner != 1) ConversationPartner = Mesh;
		Talking = true;
		FFace& Face = Faces.FindOrAdd(Mesh);
		Face.Text = Text;
		// A small lead compensates for jaw inertia and the next animation evaluation.
		const FVector2f Target = Unvoiced ? Reaction(Time) : Line->MouthAt(Time + .035f);
		Face.Mouth = FMath::Lerp(Face.Mouth, Target, 1.f - FMath::Exp(-Dt * 38.f));
		const float Stress = FMath::SmoothStep(.15f, .8f, Target.X);
		Face.Nod = FMath::Lerp(Face.Nod, -3.4f * Stress, 1.f - FMath::Exp(-Dt * 9.f));
		if (SpeechTrace.GetValueOnGameThread())
		{
			const FVector Head = Mesh->GetSocketLocation(TEXT("head"));
			const FVector Forward = Mesh->GetComponentQuat().GetAxisY();
			UE_LOG(LogTemp, Display, TEXT("DINK SPEECH %s %s t=%.3f jaw=%.3f lips=%.3f head=%s facing=%s"),
				*Id, *Mesh->GetSkeletalMeshAsset()->GetName(), Time, Face.Mouth.X, Face.Mouth.Y, *Head.ToCompactString(), *Forward.ToCompactString());
		}
	};

	// Follow the actual async start and the voice tracker, including tails after
	// subtitle expiry. A skipped or replaced recording loses its face immediately.
	const bool Audio = CanPlay();
	if (Audio)
		for (const auto& Voice : VoiceTracker.Playing)
			if (const double* Start = SpeechStarts.Find(Voice.Text))
				Speak(Voice.Owner, Voice.Text, Voice.LineId, GetWorld()->GetAudioTimeSeconds() - *Start, false);
	for (const FDinkActiveText& Text : Texts)
	{
		if (Text.bXY || Text.LineId.IsEmpty()) continue;
		const bool Unvoiced = Voices.UnvoicedDialogue.Contains(Text.LineId);
		if (!Audio || Unvoiced)
			Speak(Text.Owner, Text.Handle, Text.LineId, (Story->GetNowMs() - Text.ShownMs) * .001, Unvoiced);
	}
	for (auto It = Faces.CreateIterator(); It; ++It)
	{
		USkeletalMeshComponent* Mesh = It.Key().Get();
		if (!Mesh) { It.RemoveCurrent(); continue; }
		FFace& Face = It.Value();
		if (!Face.Text)
		{
			Face.Mouth *= FMath::Exp(-Dt * 34.f);
			Face.Nod *= FMath::Exp(-Dt * 14.f);
			if (Face.Mouth.IsNearlyZero(.005f) && FMath::Abs(Face.Nod) < .04f)
			{
				Pose(Mesh, FVector2f::ZeroVector, 0.f);
				It.RemoveCurrent();
				continue;
			}
		}
		Pose(Mesh, Face.Mouth, Face.Nod);
	}
	// Townspeople already look at Dink. Let him return the look when standing
	// close enough, without turning the capsule or steering a moving character.
	if (Player && (Attention > 0.f || ConversationPartner.IsValid()))
	{
		USkeletalMeshComponent* Other = ConversationPartner.Get();
		const FVector Target = Other ? Other->GetSocketLocation(TEXT("head")) : FVector::ZeroVector;
		const FVector To = Target - Player->GetSocketLocation(TEXT("head"));
		const bool Near = Other && Other->IsVisible() && To.Size2D() < 850. &&
			FVector::DotProduct(Player->GetComponentQuat().GetAxisY(), To.GetSafeNormal2D()) > -.15;
		Attention = Near ? FMath::FInterpConstantTo(Attention, Talking && Hero->GetVelocity().Size2D() < 35. ? .68f : 0.f, Dt, 2.6f) : 0.f;
		if (auto* Body = Cast<UDinkBodyAnimInstance>(Player->GetAnimInstance())) Body->SetLookAt(Target, Attention);
		if (!Talking && Attention == 0.f) ConversationPartner.Reset();
	}
}
