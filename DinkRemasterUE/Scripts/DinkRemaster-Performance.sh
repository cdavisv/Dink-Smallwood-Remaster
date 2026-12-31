#!/bin/sh
# The optional Linux travel profile leaves the standard launcher and saved
# quality levels alone. TSR reconstructs at the window's output resolution.
set -eu
base=$(dirname "$(readlink -f "$0")")
settings=r.Vulkan.Submission.UseInterruptThread=0,r.Vulkan.Submission.UseSubmissionThread=0
settings="$settings,r.VolumetricCloud.ShadowMap.MaxResolution=256,r.Shadow.Virtual.CoarsePagePixelThresholdDynamic=64"
settings="$settings,r.Shadow.Virtual.CoarsePagePixelThresholdStatic=8,r.Shadow.Virtual.ResolutionLodBiasDirectional=-0.5"
settings="$settings,r.VolumetricCloud.ShadowMap.RaySampleMaxCount=12,r.ScreenPercentage=66.67"
# Spread new Lumen surface cards across frames during a fast turn. Keep direct
# shadow resolution consistent when the sun moves and retain soft penumbrae.
settings="$settings,r.LumenScene.SurfaceCache.CardCapturesPerFrame=64,r.Lumen.ScreenProbeGather.RadianceCache.NumProbesToTraceBudget=96"
settings="$settings,r.Shadow.Virtual.ResolutionLodBiasDirectionalMoving=-0.5,r.Shadow.Virtual.SMRT.RayCountDirectional=3,r.Shadow.Virtual.SMRT.SamplesPerRayDirectional=3"
# Limit the travel profile only. Console commands can still uncap a benchmark.
settings="$settings,t.MaxFPS=60"
exec "$base/DinkRemaster.sh" "-ForceDPCVars=$settings" "$@"
