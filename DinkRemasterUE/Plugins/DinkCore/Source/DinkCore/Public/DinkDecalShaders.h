#pragma once
#include "CoreMinimal.h"
class UMaterialInterface;

namespace DinkDecalShaders
{
	/** Gets the shaders of a blood material (a decal's, a drop mesh's, the damage number's) ready while the game loads. Without it the engine starts
	 * on them when the first blood is shed and draws its stand-in until they are ready: a black square and grey drops where the
	 * first pig burst (seen 30 Dec 2026). */
	DINKCORE_API void Prepare(UMaterialInterface* Material);
}
