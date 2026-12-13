#pragma once

#include "CoreMinimal.h"
#include "DinkDirector.h"
#include "DinkGameplay.h"

/**
 * Where the probe bot stands to talk to a healer's counter (alpha bug A68). The counters S033_P19 (s2-healp) and S195_P19 (s4-healp),
 * seq 64 frame 2 with the box x -88..88, y -42..9, stand against their house's west wall: the generic stand-by spot 25 px west of the box
 * was inside that wall (probe_ch19.sav left Dink at 78,212 on SCR_195, where the wall S195_P11's 1997 box is x 85-133), a spot a player
 * cannot reach. The spot is now Gap px below the box's bottom on the counter's x, on the room's floor and within the 1997 talk box (the box
 * grown by 10 px all round, UDinkGameplay::FindTalkTarget), so the talk works facing east as before: the probe traces Dink's facing (an
 * elixir drunk after a heal logs it), and the stand-by must not move the probe's md5s.
 */
namespace DinkProbeStandSpot
{
	inline bool SouthOf(const UDinkGameplay& Game, const FDinkSprite& Target, int32 Gap, double& OutX, double& OutY)
	{
		int32 L = 0, T = 0, R = 0, B = 0;
		if (!Game.GetHardbox(Target, L, T, R, B))
		{
			return false;
		}
		OutX = Target.X;
		OutY = B + Gap;
		return true;
	}
}
