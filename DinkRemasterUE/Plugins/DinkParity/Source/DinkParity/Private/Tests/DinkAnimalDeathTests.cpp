// Dink.AI.Animals.PigAndDuckDeaths (alpha bug A49): the deaths of brain 4 (pig) and brain 3 (duck) as the 1997 brains decide them.
// pig_brain (source/dink/dink.cpp:13356): a sprite in a scripted move runs process_move and returns before the damage test (13360-13364),
// so a hit waits for the move's end; a kill sets speed 0, base_walk -1, seq 164 and brain 7 (13378-13381): the pig plays the burst
// sequence and one_time_brain_for_real removes it when the sequence ends (15785-15789). duck_brain (12723): the first death needs the
// duck's picture in its walk base (in_this_base(pseq, base_walk), 12744); otherwise the damage stays and waits.

#include "DinkTestHelpers.h"
#include "DinkDirector.h"
#include "DinkFactSubsystem.h"
#include "DinkGameplay.h"
#include "DinkStorySubsystem.h"
#include "DinkWorldStateSubsystem.h"

namespace DinkAnimalDeathTest
{
	struct FEnv
	{
		UDinkStorySubsystem* Story = nullptr;
		UDinkDirector* D = nullptr;
		UDinkGameplay* G = nullptr;
	};

	bool Make(FAutomationTestBase& Test, FEnv& E)
	{
		UGameInstance* GI = DinkTest::MakeOuterGameInstance();
		UDinkFactSubsystem* Facts = NewObject<UDinkFactSubsystem>(GI);
		FString Error;
		Test.TestTrue(TEXT("facts table loads"), Facts->LoadInitialFactsFromFile(UDinkFactSubsystem::GetDefaultInitialFactsPath(), &Error));
		UDinkWorldStateSubsystem* World = NewObject<UDinkWorldStateSubsystem>(GI);
		E.Story = NewObject<UDinkStorySubsystem>(GI);
		Test.TestTrue(FString::Printf(TEXT("story loads (%s)"), *Error), E.Story->SetupStandalone(Facts, World, &Error));
		E.Story->StorySeed = 1997;
		E.Story->ResetRuntime();
		E.D = E.Story->GetDirector();
		E.G = E.Story->GetGameplay();
		if (!Test.TestTrue(TEXT("gameplay data loaded (Scripts/sync_gameplay_data.py)"), E.G && E.G->HasData()))
		{
			return false;
		}
		E.G->Adaptation.bEnabled = false;
		E.G->SetRandomSeed(1997);
		return true;
	}

	void Frame(FEnv& E)
	{
		E.Story->Advance(1.0 / 60.0);
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkAnimalDeathTest, "Dink.AI.Animals.PigAndDuckDeaths", DINK_TEST_FLAGS)
bool FDinkAnimalDeathTest::RunTest(const FString& Parameters)
{
	using namespace DinkAnimalDeathTest;
	FEnv E;
	if (!Make(*this, E))
	{
		return false;
	}
	E.Story->OnScreenEntered(407); // the pig pen
	E.Story->RunUntilIdle();
	E.D->GetDink().X = 1000; // far away: no touch, no talk
	const int32 Pig = E.D->HandleForPlacement(407, 2);
	FDinkSprite* P = E.D->FindSprite(Pig);
	if (!TestTrue(TEXT("S407_P02 is a pig (brain 4)"), P && P->bActive && P->GetProp(TEXT("brain")) == 4))
	{
		return false;
	}
	P->Props.Add(TEXT("defense"), 0);

	// A hit during a scripted move waits for the move's end (D:13360-13364).
	E.D->StartMove(*P, 3, FMath::RoundToInt(P->X) + 30, /*NoHard*/ 1);
	TestTrue(TEXT("the pig is in a scripted move"), P->bMoving);
	const int32 Hp0 = P->GetProp(TEXT("hitpoints"));
	E.G->HurtThing(Pig, 1000);
	E.G->ProcessDamage();
	P = E.D->FindSprite(Pig);
	TestEqual(TEXT("moving: the damage is not taken yet"), P->GetProp(TEXT("hitpoints")), Hp0);
	TestTrue(TEXT("moving: the damage waits"), P->Damage > 0);
	TestEqual(TEXT("moving: still brain 4"), P->GetProp(TEXT("brain")), 4);
	int32 Frames = 0;
	while (E.D->FindSprite(Pig)->bMoving && Frames < 600)
	{
		Frame(E);
		++Frames;
	}
	TestTrue(TEXT("the move ends"), Frames < 600);
	Frame(E);
	P = E.D->FindSprite(Pig);
	TestTrue(TEXT("after the move the waiting damage kills the pig"), P && P->GetProp(TEXT("hitpoints")) < 1);

	// The kill: speed 0, base_walk -1, seq 164, brain 7, and the pig stays active while the burst plays (D:13378-13381).
	TestTrue(TEXT("the pig is still an active sprite (its slot is taken)"), P && P->bActive);
	TestEqual(TEXT("brain 7 (one_time_brain_for_real)"), P ? P->GetProp(TEXT("brain")) : -1, 7);
	TestEqual(TEXT("speed 0"), P ? P->GetProp(TEXT("speed")) : -1, 0);
	TestEqual(TEXT("base_walk -1"), P ? P->GetProp(TEXT("base_walk"), 0) : 0, -1);
	TestTrue(TEXT("the burst sequence 164 plays"), P && (P->GetProp(TEXT("seq")) == 164 || P->GetProp(TEXT("pseq")) == 164));
	TestTrue(TEXT("marked as a burst kill for the class layer"), P && P->bBurstKill);
	Frames = 0;
	while (E.D->FindSprite(Pig) && E.D->FindSprite(Pig)->bActive && Frames < 600)
	{
		Frame(E);
		++Frames;
	}
	AddInfo(FString::Printf(TEXT("the burst sequence played %d frames"), Frames));
	TestTrue(TEXT("one_time_brain_for_real removes it when sequence 164 ends"), Frames > 0 && Frames < 600);

	// A duck whose picture is not in its walk base takes no first death (D:12744): the damage waits.
	const int32 Duck = E.D->CreateVirtualSprite(407, 300, 300);
	FDinkSprite* K = E.D->FindSprite(Duck);
	UDinkDirector::InitCreatedSprite(*K);
	K->Props.Add(TEXT("brain"), 3);
	K->Props.Add(TEXT("base_walk"), 20);
	K->Props.Add(TEXT("pseq"), 31);
	K->Props.Add(TEXT("pframe"), 1);
	K->Props.Add(TEXT("defense"), 0);
	E.G->HurtThing(Duck, 5);
	E.G->ProcessDamage();
	K = E.D->FindSprite(Duck);
	TestTrue(TEXT("pseq 31 is not in base 20: no death"), K && K->bActive && !K->bHeadless);
	TestTrue(TEXT("pseq 31: the damage waits"), K && K->Damage > 0);
	// Its picture back in the walk base: the next damage pass takes the first death.
	K->Props.Add(TEXT("pseq"), 23);
	E.G->ProcessDamage();
	K = E.D->FindSprite(Duck);
	TestTrue(TEXT("pseq 23 in base 20: the head flies off, the body runs on"), K && K->bActive && K->bHeadless);
	TestEqual(TEXT("the damage is used up"), K ? K->Damage : -1, 0);
	return true;
}
