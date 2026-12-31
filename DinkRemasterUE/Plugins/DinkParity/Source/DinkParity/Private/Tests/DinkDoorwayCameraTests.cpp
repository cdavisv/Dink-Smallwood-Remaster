// Check the projected shoulder ray in the same centimetres and yaw as the drawn threshold.
#include "DinkCameraRoom.h"
#include "DinkTestHelpers.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkDoorwayCameraTest, "Dink.Art.InteriorCamera.DoorwayClearance", DINK_TEST_FLAGS)
bool FDinkDoorwayCameraTest::RunTest(const FString&)
{
	// S619_P09 arrives 55 cm inside the south wall. A full arm crosses the dark backing.
	const FVector Spawn(27.5, -55, 150);
	const FVector Ray(45, 238, 29);
	for (const double Yaw : {0., 90., -90.})
	{
		const FRotator Rotate(0., Yaw, 0.);
		const double Reach = DinkCameraRoom::DoorFraction(Rotate.RotateVector(Spawn), Rotate.RotateVector(Ray), Yaw, 335., 20.);
		TestTrue(TEXT("Full socket ray stops at the door margin"), FMath::IsNearlyEqual(Spawn.Y + Reach * Ray.Y, -20., .001));
	}
	using DinkCameraRoom::DoorFraction;
	TestEqual(TEXT("Nadine's entry is already inside the margin"), DoorFraction(FVector(5, -10, 150), Ray, 0., 320., 20.), 0.);
	TestEqual(TEXT("A turn toward the exit releases the camera"), DoorFraction(Spawn, -Ray, 0., 335., 20.), 1.);
	TestEqual(TEXT("Parallel arm"), DoorFraction(Spawn, FVector(240, 0, 5), 0., 320., 20.), 1.);
	TestEqual(TEXT("A different wing stays independent"), DoorFraction(FVector(475, -55, 150), Ray, 0., 320., 20.), 1.);
	TestEqual(TEXT("Full length after clearing the door"), DoorFraction(FVector(0, -270, 150), Ray, 0., 320., 20.), 1.);
	TestEqual(TEXT("A pivot outside the doorway is not pulled through its wall"), DoorFraction(FVector(0, 175, 150), Ray, 0., 320., 20.), 1.);
	return true;
}
