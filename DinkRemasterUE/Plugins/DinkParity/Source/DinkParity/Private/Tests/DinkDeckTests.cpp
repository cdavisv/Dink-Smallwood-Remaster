#include "DinkTestHelpers.h"
#include "DinkEnvironmentSubsystem.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkDeckProfileTest, "Dink.Art.Bridge.FootingOnBothBanks", DINK_TEST_FLAGS)
bool FDinkDeckProfileTest::RunTest(const FString&)
{
	const FDinkDeckProfile Deck{1190., 302., 2., 50., 600.};
	float Z = 0.f;
	TestTrue(TEXT("landward board"), Deck.Sample({0., 40.}, Z) && Z == 2.f);
	TestTrue(TEXT("halfway up the incline"), Deck.Sample({300., -270.}, Z) && Z == 27.f);
	TestTrue(TEXT("level span"), Deck.Sample({820., 10.}, Z) && Z == 52.f);
	TestTrue(TEXT("no dip at the repair join"), Deck.Sample({1190.05, -120.}, Z) && Z == 52.f);
	TestFalse(TEXT("past the break"), Deck.Sample({1192., 0.}, Z));
	TestFalse(TEXT("outside either rail"), Deck.Sample({700., 304.}, Z) || Deck.Sample({700., -304.}, Z));
	TestFalse(TEXT("off the shore end"), Deck.Sample({-2., 0.}, Z));
	TestFalse(TEXT("ordinary structure"), FDinkDeckProfile{}.Sample({0., 0.}, Z));
	return true;
}
