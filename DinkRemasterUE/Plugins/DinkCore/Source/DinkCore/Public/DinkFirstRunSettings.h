// The rules of the first-run quality measuring (DinkFirstRunSettings.cpp), apart from the engine so that they can be tested.
#pragma once

#include "CoreMinimal.h"

namespace DinkFirstRun
{
	/** The level to try next (0 Low .. 2 High) after a median GPU frame time: one down, two when the next one cannot be enough. */
	DINKCORE_API int32 NextLevel(int32 Level, float MedianMs, float TargetMs);
	/** Too slow to wait for the next screen change. */
	DINKCORE_API bool StepsDownAtOnce(float MedianMs);
	/** 150 frames, or five seconds of play on a card that needs longer for them. */
	DINKCORE_API bool EnoughFrames(int32 Frames, double Seconds);
}
