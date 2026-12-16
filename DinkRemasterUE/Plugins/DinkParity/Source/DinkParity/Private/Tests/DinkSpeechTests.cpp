#include "DinkTestHelpers.h"
#include "DinkAudioSubsystem.h"
#include "Animation/MorphTarget.h"
#include "Engine/SkeletalMesh.h"
#include "Misc/Paths.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkSpeechCuesTest, "Dink.Audio.Speech.DialogueCurves", DINK_TEST_FLAGS)
bool FDinkSpeechCuesTest::RunTest(const FString&)
{
	FDinkVoiceTable Table;
	const FString Root = FPaths::ProjectContentDir() / TEXT("Dink/Data/Audio");
	if (!TestTrue(TEXT("shipped voice list"), Table.Load(Root / TEXT("voice.json")))) return false;
	const int32 Lines = Table.LoadSpeech(Root / TEXT("speech.json"));
	TestEqual(TEXT("dialogue takes have speech, excluding narration and objects"), Lines, 1971);
	TestEqual(TEXT("scripted reactions without a recording"), Table.UnvoicedDialogue.Num(), 4);
	int32 Moving = 0;
	for (const auto& Pair : Table.Lines)
	{
		const FDinkVoiceLine& Line = Pair.Value;
		if (Line.Speech.IsEmpty()) continue;
		float Peak = 0.f;
		for (int32 I = 0; I < Line.Speech.Num() / 2; ++I)
		{
			const FVector2f Mouth = Line.MouthAt((I + .5f) / 40.f);
			if (Mouth.X < 0.f || Mouth.X > 1.f || FMath::Abs(Mouth.Y) > 1.f)
				return TestTrue(Pair.Key, false);
			Peak = FMath::Max(Peak, Mouth.X);
		}
		if (Peak > .1f) ++Moving;
		if (!Line.MouthAt(-.1f).IsZero() || !Line.MouthAt(0.f).IsZero() || !Line.MouthAt(Line.DurationS + .2f).IsZero())
			return TestTrue(TEXT("closed outside the recording ") + Pair.Key, false);
	}
	TestEqual(TEXT("spoken lines contain motion"), Moving, Lines);
	const auto* Reply = Table.Find(TEXT("s1-h1-m.main.009"));
	if (!TestNotNull(TEXT("Dink's opening answer"), Reply)) return false;
	TestTrue(TEXT("two words with a silent pause"), Reply->MouthAt(.3f).X > .6f &&
		Reply->MouthAt(.6f).X < .05f && Reply->MouthAt(1.1f).X > .6f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkSpeechShapeTest, "Dink.Animation.Speech.Faces", DINK_TEST_FLAGS)
bool FDinkSpeechShapeTest::RunTest(const FString&)
{
	for (const TCHAR* Name : {TEXT("Dink"), TEXT("Mother"), TEXT("Milder"), TEXT("Girl"), TEXT("Gnome"), TEXT("King"),
		TEXT("Maiden"), TEXT("MaidenBlue"), TEXT("MaidenBrown"), TEXT("MaidenRed"), TEXT("MatronGreen"),
		TEXT("Merchant"), TEXT("MerchantGreen"), TEXT("MerchantPurple"), TEXT("MerchantRed"), TEXT("OldMan"),
		TEXT("Peasant"), TEXT("Seth"), TEXT("Soldier")})
	{
		const FString Role(Name);
		const bool Main = Role == TEXT("Dink") || Role == TEXT("Mother") || Role == TEXT("Milder");
		const FString Asset = FString::Printf(TEXT("/Game/Dink/Photoreal/Characters/%s%s/SK_%s_Photoreal.SK_%s_Photoreal"),
			Main ? TEXT("") : TEXT("NPC/"), Name, Name, Name);
		USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, *Asset);
		if (!TestNotNull(Asset, Mesh)) return false;
		for (const FName Shape : {FName(TEXT("Speech_Open")), FName(TEXT("Speech_Round")), FName(TEXT("Speech_Wide"))})
		{
			const UMorphTarget* Morph = Mesh->FindMorphTarget(Shape);
			if (!TestNotNull(Role + TEXT(" ") + Shape.ToString(), Morph)) return false;
			// At maximum range these two share a 71-vertex skin with no mouth vertices.
			const int32 Levels = Role == TEXT("Milder") || Role == TEXT("Soldier") ? 3 : 4;
			for (int32 L = 0; L < Levels; ++L)
			{
				if (!TestTrue(FString::Printf(TEXT("%s %s LOD%d"), Name, *Shape.ToString(), L), Morph->HasDataForLOD(L))) return false;
				for (const auto& Delta : Morph->GetMorphTargetDeltas(L))
					if (Delta.PositionDelta.ContainsNaN() || Delta.PositionDelta.Size() > 2.6f)
						return TestTrue(TEXT("bounded facial movement on ") + Role, false);
			}
		}
	}
	return true;
}
