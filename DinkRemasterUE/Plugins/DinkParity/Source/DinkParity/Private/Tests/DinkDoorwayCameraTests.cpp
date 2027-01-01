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

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkRoomReachesDrawnWallsTest, "Dink.Art.InteriorCamera.RoomReachesTheDrawnWalls", DINK_TEST_FLAGS)
bool FDinkRoomReachesDrawnWallsTest::RunTest(const FString&)
{
	// SCR_228 in small: 1997's solid strip is 33 px deep, the drawn wall stands at its back. A camera that stopped at the strip had no
	// room behind Dink at the south wall and looked straight down through the ceiling beams.
	constexpr int32 W = 120, H = 120;
	TBitArray<> Solid(true, W * H), Room;
	for (int32 Y = 40; Y < 80; ++Y) for (int32 X = 40; X < 80; ++X) Solid[Y * W + X] = false;
	if (!TestTrue(TEXT("a closed room"), DinkCameraRoom::BuildRoom(Solid, W, H, 60, 60, Room))) return false;
	TestFalse(TEXT("the strip is not in it"), bool(Room[90 * W + 60]));
	TBitArray<> Far = Room;
	TBitArray<> Tall(false, W * H);
	for (int32 Y = 85; Y < 110; ++Y) for (int32 X = 41; X < 50; ++X) Tall[Y * W + X] = true;   // a shelf at the south wall
	DinkCameraRoom::ExtendToWalls(Room, W, H, FIntRect(10, 10, 110, 110), Tall);
	TestTrue(TEXT("up to the shelf"), bool(Room[84 * W + 45]));
	TestFalse(TEXT("not into the shelf"), bool(Room[95 * W + 45]));
	TestTrue(TEXT("the floor in front of the drawn wall is"), bool(Room[109 * W + 60]) && bool(Room[60 * W + 10]) && bool(Room[10 * W + 109]));
	TestFalse(TEXT("nothing behind the drawn wall"), bool(Room[110 * W + 60]) || bool(Room[60 * W + 9]));
	DinkCameraRoom::ExtendToWalls(Far, W, H, FIntRect(0, 0, 120, 120), TBitArray<>(), 30);
	TestEqual(TEXT("walls too far off change nothing"), Far.CountSetBits(), 1600);
	return true;
}

