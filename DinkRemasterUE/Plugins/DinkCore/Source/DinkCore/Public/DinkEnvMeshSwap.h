#pragma once

#include "CoreMinimal.h"

class AActor;
class UObject;
class UStaticMeshComponent;

/**
 * environment.json "mesh_swaps" (photoreal pass): an element that names an old stylised mesh keeps its component (hidden,
 * with its collision) and gets a visual-only child component "EnvSwapVisual" with the photoreal mesh. Authored screens
 * (DinkArtSubsystem) and, since A207 (30 Nov 2026), the render-only context manifests (ADinkArtContextActor: the Stonebrook
 * vista, underfloor and perimeter skirt) run it. Rendering processes only; `dink.EnvMeshSwaps 0` turns it off.
 */
namespace DinkEnvMeshSwap
{
	struct FOptions
	{
		/** Authored screens: the photoreal mesh's blocker from Data/Art/player_blockers.json stops the player. Context
		 *  manifests are presentation only and pass false: no blocker, no collision of any kind. */
		bool bPlayerBlocker = true;
		/** Authored screens draw the new mesh at world scale 1 (the old one may have been scaled to a sprite). A context element's
		 *  scale is the manifest's placement (the vista's 0.05 field stones, 0.7 grass tufts): the swap keeps it. */
		bool bKeepElementScale = false;
		/** Tests only: swap in a process that cannot render (headless automation). */
		bool bIgnoreRenderCheck = false;
		/** Optional authored visual. Keep the selected variant's player hull and the original component's collision. */
		FString VisualMesh;
	};
	/** Swaps Component's mesh when environment.json lists it (and mesh_swap_only_tag, if any, tags the owner). Returns 1 when a
	 *  visual was added, else 0. */
	DINKCORE_API int32 Apply(UStaticMeshComponent* Component, const FOptions& Options);
	/** The swap visual's name. A context actor owns several, named EnvSwapVisual_<n>: compare with IsSwapVisual. */
	DINKCORE_API extern const FName VisualName;
	/** True for every swap visual, whatever its instance number. */
	DINKCORE_API bool IsSwapVisual(const UObject* Component);

	/** Select the visible model of an authored barrel. The original hit surface stays on the card. */
	DINKCORE_API void ShowBarrelPicture(AActor& Actor, int32 Sequence, int32 Frame);
}
