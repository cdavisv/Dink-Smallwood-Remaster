#include "DinkFirstRunSettings.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkFirstRunSettingsTest, "Dink.Perf.FirstRunSettings", EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FDinkFirstRunSettingsTest::RunTest(const FString&)
{
	const float Target = 13.5f;
	TestEqual(TEXT("a fast card stays on High"), DinkFirstRun::NextLevel(2, 9.f, Target), 2);
	TestEqual(TEXT("a little too slow: Medium"), DinkFirstRun::NextLevel(2, 18.f, Target), 1);
	TestEqual(TEXT("far too slow: Low without trying Medium"), DinkFirstRun::NextLevel(2, 28.f, Target), 0);
	TestEqual(TEXT("Medium goes to Low"), DinkFirstRun::NextLevel(1, 60.f, Target), 0);
	TestEqual(TEXT("there is nothing below Low"), DinkFirstRun::NextLevel(0, 90.f, Target), 0);
	TestFalse(TEXT("a playable rate waits for the next screen"), DinkFirstRun::StepsDownAtOnce(20.f));
	TestTrue(TEXT("a slide show does not"), DinkFirstRun::StepsDownAtOnce(90.f));
	TestTrue(TEXT("150 frames are enough"), DinkFirstRun::EnoughFrames(150, 1.5));
	TestFalse(TEXT("a few slow frames are not"), DinkFirstRun::EnoughFrames(19, 6.0));
	TestTrue(TEXT("five seconds on a slow card are"), DinkFirstRun::EnoughFrames(25, 5.0));
	return true;
}

#endif
