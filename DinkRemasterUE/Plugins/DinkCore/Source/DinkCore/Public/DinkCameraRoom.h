#pragma once
#include "CoreMinimal.h"
#include "Containers/BitArray.h"

/**
 * A61 / A69 (30 Nov 2026): the room the indoor play camera must stay in. Indoors the drawn walls carry no camera collision (family art
 * and 1997 wall cards have none, the hardness prisms ignore the Camera channel), so the spring arm passed through the wall behind Dink
 * and the view showed the outside of the wall (black, entering Ethel's house) or the room floating on the interior sheet's empty plane.
 * The room is read from the screen's solid hardness (the baked prisms, one bit per 1997 map pixel): the open pixels joined to Dink's
 * pixel, plus every closed island inside them (furniture: the camera may look over a table, never through the wall). A region that
 * reaches the screen's edge is no closed room: no limit there.
 */
namespace DinkCameraRoom
{
	/** Fraction of the pivot-to-eye ray on the room side of a finite doorway, in centimetres. */
	DINKCORE_API double DoorFraction(const FVector& PivotFromDoor, const FVector& Ray, double Yaw, double Width, double Margin);
	/** Finds the open pixel nearest (SeedX, SeedY) within SearchRadius pixels; false if there is none. */
	DINKCORE_API bool FindOpenPixel(const TBitArray<>& Solid, int32 Width, int32 Height, int32 SeedX, int32 SeedY, int32 SearchRadius, int32& OutX, int32& OutY);
	/** The closed room around the seed (see above) as one bit per pixel; false (OutRoom empty) when the seed's region reaches the edge. */
	DINKCORE_API bool BuildRoom(const TBitArray<>& Solid, int32 Width, int32 Height, int32 SeedX, int32 SeedY, TBitArray<>& OutRoom);
	/** 1997's walls are 30 to 40 px deep, the drawn ones stand at the back of that strip: takes the room out to the drawn faces (map
	 *  pixels) where these lie within Reach of it, so that Dink at a wall leaves the camera the floor behind him.
	 *  Stops at a pixel of Tall (furniture a camera must not stand in; empty = none). */
	DINKCORE_API void ExtendToWalls(TBitArray<>& Room, int32 Width, int32 Height, const FIntRect& Walls, const TBitArray<>& Tall, int32 Reach = 50);
}
