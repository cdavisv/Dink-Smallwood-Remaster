// Small, observable controls for manual/desktop playtesting. Movement still comes from normal input.
#include "DinkCoreModule.h"
#include "DinkInteriorCameraComponent.h"
#include "DinkLayout.h"
#include "DinkOriginComponent.h"
#include "EngineUtils.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/SpringArmComponent.h"

static FAutoConsoleCommandWithWorld GDinkPlayerCommand(
	TEXT("dink.Player"), TEXT("Print the player's world/map position, physical radius, and camera angles for a reproducible playtest."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		UDinkGreyboxSubsystem* Grey = World ? World->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
		if (!Pawn || !Grey)
		{
			UE_LOG(LogDink, Display, TEXT("DINK PLAYER: no player"));
			return;
		}
		const FVector Position = Pawn->GetActorLocation();
		const ADinkScreenVolume* Screen = Grey->FindScreenAt(Position);
		double MapX = 0.0, MapY = 0.0;
		if (Screen)
		{
			DinkLayout::MetresToMapPixel(Screen->Corners, DinkLayout::UnrealToMetres(Position), MapX, MapY);
		}
		const UCapsuleComponent* Capsule = Pawn->FindComponentByClass<UCapsuleComponent>();
		const FRotator View = PC->GetControlRotation();
		UE_LOG(LogDink, Display, TEXT("DINK PLAYER: screen=%d map=%.3f,%.3f world=%.3f,%.3f,%.3f yaw=%.3f pitch=%.3f radius=%.1f move_ignored=%d"),
			Screen ? Screen->ScreenNumber : 0, MapX, MapY, Position.X, Position.Y, Position.Z,
			View.Yaw, FRotator::NormalizeAxis(View.Pitch), Capsule ? Capsule->GetScaledCapsuleRadius() : 0.f,
			PC->IsMoveInputIgnored() ? 1 : 0);
	}));

// A62 (25 Nov 2026): what the play camera's spring-arm probe meets, for a rendered look at a camera that closes in.
static FAutoConsoleCommandWithWorld GDinkCameraProbeCommand(
	TEXT("dink.CameraProbe"), TEXT("Print the play camera's arm (wanted and actual), the eye's distance to Dink's head and every hit of the arm's own probe sweep."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ACharacter* Pawn = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
		USpringArmComponent* Arm = Pawn ? Pawn->FindComponentByClass<USpringArmComponent>() : nullptr;
		UCameraComponent* Camera = Pawn ? Pawn->FindComponentByClass<UCameraComponent>() : nullptr;
		if (!Arm || !Camera)
		{
			UE_LOG(LogDink, Display, TEXT("DINK CAMERA PROBE: no player camera"));
			return;
		}
		const FVector Pivot = Arm->GetComponentLocation() + Arm->TargetOffset;
		const FVector Wanted = Arm->GetUnfixedCameraPosition();
		const FVector Eye = Camera->GetComponentLocation();
		const USkeletalMeshComponent* Body = Pawn->GetMesh();
		const FVector Head = Body && Body->GetBoneIndex(TEXT("head")) != INDEX_NONE ? Body->GetSocketLocation(TEXT("head")) : Pawn->GetActorLocation() + FVector(0, 0, 70);
		UE_LOG(LogDink, Display, TEXT("DINK CAMERA PROBE: target arm %.1f, pivot %s, eye %s (%.1f from the pivot, %.1f from the head), wanted eye %s, control %s, probe %.0f cm on channel %d"),
			Arm->TargetArmLength, *Pivot.ToCompactString(), *Eye.ToCompactString(), FVector::Dist(Eye, Pivot), FVector::Dist(Eye, Head), *Wanted.ToCompactString(),
			*PC->GetControlRotation().ToCompactString(), Arm->ProbeSize, int32(Arm->ProbeChannel.GetValue()));
		TArray<FHitResult> Hits;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(DinkCameraProbe), false, Pawn);
		World->SweepMultiByChannel(Hits, Pivot, Wanted, FQuat::Identity, Arm->ProbeChannel, FCollisionShape::MakeSphere(Arm->ProbeSize), Params);
		for (const FHitResult& Hit : Hits)
		{
			UE_LOG(LogDink, Display, TEXT("DINK CAMERA PROBE: hit %s / %s (profile %s) at %.1f cm, normal %s, start-penetrating %d, blocking %d"),
				Hit.GetActor() ? *Hit.GetActor()->GetName() : TEXT("-"), Hit.GetComponent() ? *Hit.GetComponent()->GetName() : TEXT("-"),
				Hit.GetComponent() ? *Hit.GetComponent()->GetCollisionProfileName().ToString() : TEXT("-"), Hit.Distance, *Hit.ImpactNormal.ToCompactString(),
				Hit.bStartPenetrating ? 1 : 0, Hit.bBlockingHit ? 1 : 0);
		}
		if (Hits.IsEmpty()) UE_LOG(LogDink, Display, TEXT("DINK CAMERA PROBE: no hit"));
		if (const UDinkInteriorCameraComponent* Rule = Pawn->FindComponentByClass<UDinkInteriorCameraComponent>())
		{
			UE_LOG(LogDink, Display, TEXT("DINK CAMERA PROBE: interior %d, view cuts %d, clear pitch %.1f lift %.1f arm %.1f, body hidden %d, room known %d cap %.1f, eye over the room %d, pivot push %s slide %s"),
				Rule->bInteriorMode ? 1 : 0, Rule->TeleportCutCount, Rule->InteriorClearPitch, Rule->InteriorClearLift, Rule->InteriorClearArm,
				Rule->bInteriorHeroHidden ? 1 : 0, Rule->bInteriorRoomKnown ? 1 : 0, Rule->InteriorRoomArmCap, Rule->IsOverRoom(Eye) ? 1 : 0, *Rule->OutdoorPivotPush.ToCompactString(), *Rule->OutdoorPivotSlide.ToCompactString());
		}
	}));

static FAutoConsoleCommandWithWorldAndArgs GDinkViewCommand(
	TEXT("dink.View"), TEXT("dink.View <yaw> <pitch>: set the normal third-person camera orientation in degrees; does not move the player."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		if (!PC || Args.Num() != 2 || !Args[0].IsNumeric() || !Args[1].IsNumeric())
		{
			UE_LOG(LogDink, Display, TEXT("usage: dink.View <yaw> <pitch>"));
			return;
		}
		PC->SetControlRotation(FRotator(FMath::Clamp(FCString::Atod(*Args[1]), -80.0, 60.0), FCString::Atod(*Args[0]), 0.0));
	}));


static FAutoConsoleCommandWithWorldAndArgs GDinkOriginCommand(
	TEXT("dink.Origin"), TEXT("dink.Origin <S001_P26>: print an original placement's live world/map position for interaction debugging."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		FDinkOriginId Id;
		if (!World || Args.Num() != 1 || !FDinkOriginId::Parse(Args[0], Id))
		{
			UE_LOG(LogDink, Display, TEXT("usage: dink.Origin <S001_P26>"));
			return;
		}
		UDinkGreyboxSubsystem* Grey = World->GetSubsystem<UDinkGreyboxSubsystem>();
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			const UDinkOriginComponent* Origin = UDinkOriginComponent::FindOnActor(*It);
			if (!Origin || !(Origin->OriginId == Id)) continue;
			const FVector Position = It->GetActorLocation();
			const ADinkScreenVolume* Screen = Grey ? Grey->FindScreenAt(Position) : nullptr;
			double MapX = 0.0, MapY = 0.0;
			if (Screen) DinkLayout::MetresToMapPixel(Screen->Corners, DinkLayout::UnrealToMetres(Position), MapX, MapY);
			UE_LOG(LogDink, Display, TEXT("DINK ORIGIN: %s screen=%d map=%.3f,%.3f world=%.3f,%.3f,%.3f hidden=%d"),
				*Id.ToString(), Screen ? Screen->ScreenNumber : 0, MapX, MapY, Position.X, Position.Y, Position.Z, It->IsHidden() ? 1 : 0);
			return;
		}
		UE_LOG(LogDink, Display, TEXT("DINK ORIGIN: %s not found in this map"), *Id.ToString());
	}));

// ---------------------------------------------------------------------------------------------
// dink.CaptureScript <file>: timed console-command runner for rendered lighting review without any
// keyboard input. One instruction per line: `wait <seconds>`, `shot <png path>` (viewport without
// UI), `fps <label>` (average frame rate since the previous instruction, plus the mean game-thread,
// render-thread and GPU milliseconds of those frames as `stat unit` measures them), or any console command.
#include "Containers/Ticker.h"
#include "DynamicRHI.h"
#include "Engine/Engine.h"
#include "Misc/FileHelper.h"
#include "RenderTimer.h"
#include "UnrealClient.h"

namespace
{
	struct FDinkCaptureScript
	{
		TArray<FString> Lines;
		int32 Next = 0;
		double WaitUntil = 0.0;
		double MarkTime = 0.0;
		uint64 MarkFrame = 0;
		TWeakObjectPtr<UWorld> World;
		/** Sums of the per-frame timings since the mark (ms) and the number of frames sampled. */
		double GameMs = 0.0, RenderMs = 0.0, GpuMs = 0.0, GpuMaxMs = 0.0;
		int32 Samples = 0;
		uint64 LastSampledFrame = 0;
		void ResetMark(double Now) { MarkTime = Now; MarkFrame = GFrameCounter; GameMs = RenderMs = GpuMs = GpuMaxMs = 0.0; Samples = 0; }
		/** Longest frame since the last `wait` (hitch review, bug list A15), and the wall clock of the last tick. */
		double MaxFrameSeconds = 0.0;
		double LastTick = 0.0;
	};

	bool TickCaptureScript(TSharedRef<FDinkCaptureScript> S)
	{
		const double Now = FPlatformTime::Seconds();
		if (S->LastTick > 0.0) S->MaxFrameSeconds = FMath::Max(S->MaxFrameSeconds, Now - S->LastTick);
		S->LastTick = Now;
		if (S->LastSampledFrame != GFrameCounter)
		{
			// the timings `stat unit` shows: last completed frame of each thread and of the GPU
			S->LastSampledFrame = GFrameCounter;
			const double Gpu = FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0));
			S->GameMs += FPlatformTime::ToMilliseconds(GGameThreadTime);
			S->RenderMs += FPlatformTime::ToMilliseconds(GRenderThreadTime);
			S->GpuMs += Gpu;
			S->GpuMaxMs = FMath::Max(S->GpuMaxMs, Gpu);
			++S->Samples;
		}
		while (S->Next < S->Lines.Num())
		{
			if (Now < S->WaitUntil) return true;
			UWorld* World = S->World.Get();
			if (!World) return false;
			FString Line = S->Lines[S->Next++].TrimStartAndEnd();
			if (Line.IsEmpty() || Line.StartsWith(TEXT("#"))) continue;
			FString Rest;
			if (Line.Split(TEXT(" "), nullptr, &Rest) && Line.StartsWith(TEXT("wait ")))
			{
				S->WaitUntil = Now + FCString::Atod(*Rest);
				S->ResetMark(Now);
				S->MaxFrameSeconds = 0.0;
				return true;
			}
			// "shotui" keeps the menus, captions and status bar in the picture
			const bool bWithUI = Line.StartsWith(TEXT("shotui "));
			if (bWithUI || Line.StartsWith(TEXT("shot ")))
			{
				FScreenshotRequest::RequestScreenshot(Rest.TrimStartAndEnd(), bWithUI, false);
				UE_LOG(LogDink, Display, TEXT("DINK CAPTURE: shot %s"), *Rest);
				S->WaitUntil = Now + 0.5;
				return true;
			}
			if (Line.StartsWith(TEXT("fps ")))
			{
				const double Seconds = Now - S->MarkTime;
				const uint64 Frames = GFrameCounter - S->MarkFrame;
				const double N = FMath::Max(1, S->Samples);
				UE_LOG(LogDink, Display, TEXT("DINK CAPTURE: fps %s %.1f (%llu frames in %.2fs) game %.2f ms render %.2f ms gpu %.2f ms (max %.2f), longest frame %.1f ms"), *Rest,
					Seconds > 0.0 ? double(Frames) / Seconds : 0.0, Frames, Seconds, S->GameMs / N, S->RenderMs / N, S->GpuMs / N, S->GpuMaxMs, S->MaxFrameSeconds * 1000.0);
				continue;
			}
			UE_LOG(LogDink, Display, TEXT("DINK CAPTURE: exec %s"), *Line);
			if (GEngine) GEngine->Exec(World, *Line);
		}
		return false;
	}
}

static FAutoConsoleCommandWithWorldAndArgs GDinkCaptureScriptCommand(
	TEXT("dink.CaptureScript"), TEXT("dink.CaptureScript <file>: run timed console commands and viewport screenshots (wait/shot/fps lines)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		TSharedRef<FDinkCaptureScript> S = MakeShared<FDinkCaptureScript>();
		if (!World || Args.Num() != 1 || !FFileHelper::LoadFileToStringArray(S->Lines, *Args[0]))
		{
			UE_LOG(LogDink, Display, TEXT("usage: dink.CaptureScript <file>"));
			return;
		}
		S->World = World;
		S->ResetMark(FPlatformTime::Seconds());
		FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([S](float) { return TickCaptureScript(S); }));
	}));

// ---------------------------------------------------------------------------------------------
// Lighting review helpers (photoreal pass): live tweaks of the importer's unbound post volume and
// sky light so several candidate values can be captured in one session, and an audit of the
// camera-occluder materials. None of them is used by gameplay.
#include "Components/PostProcessComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/LightComponent.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "UObject/UObjectIterator.h"
#include "Materials/MaterialInterface.h"

static FAutoConsoleCommandWithWorldAndArgs GDinkEnvPostCommand(
	TEXT("dink.EnvPost"), TEXT("dink.EnvPost <minev|maxev|bias|shadow|highlight|detail|leak|toe|gather|sky|artbias|sunshadow|sunyaw|sunpitch|sunint|sunangle|suntemp|contactlen|contactnoncast|mie|mieaniso|aerial|rayleigh|skytint|fogdensity|fogfalloff|fog2|fogstart|fogvol|fogz|fogmax|slope|shoulder|whiteclip|blackclip|saturation|contrast|gain|vignette|bloom|whitetemp|lumendetail|reflq|scenelq> <value>: live lighting tweak for review captures (skytint takes r g b)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		if (!World || Args.Num() < 2) return;
		const float V = FCString::Atof(*Args[1]);
		const FString& K = Args[0];
		if (K == TEXT("sky"))
		{
			for (TActorIterator<ASkyLight> It(World); It; ++It) It->GetLightComponent()->SetIntensity(V);
			return;
		}
		if (K == TEXT("skytint") && Args.Num() == 4)
		{
			for (TActorIterator<ASkyLight> It(World); It; ++It)
				It->GetLightComponent()->SetLightColor(FLinearColor(V, FCString::Atof(*Args[2]), FCString::Atof(*Args[3])));
			return;
		}
		if (K == TEXT("sunshadow") || K == TEXT("sunyaw") || K == TEXT("sunpitch") || K == TEXT("sunint") || K == TEXT("sunangle")
			|| K == TEXT("suntemp") || K == TEXT("contactlen") || K == TEXT("contactnoncast"))
		{
			for (TActorIterator<ADirectionalLight> It(World); It; ++It)
			{
				ULightComponent* L = It->GetLightComponent();
				UDirectionalLightComponent* D = Cast<UDirectionalLightComponent>(L);
				if (K == TEXT("sunshadow")) { L->SetCastShadows(V != 0.f); continue; }
				if (K == TEXT("sunint")) { L->SetIntensity(V); continue; }
				if (K == TEXT("suntemp")) { L->SetTemperature(V); continue; }
				if (K == TEXT("sunangle")) { if (D) D->SetLightSourceAngle(V); continue; }
				if (K == TEXT("contactlen")) { L->ContactShadowLength = V; L->MarkRenderStateDirty(); continue; }
				if (K == TEXT("contactnoncast")) { L->ContactShadowNonCastingIntensity = V; L->MarkRenderStateDirty(); continue; }
				FRotator R = It->GetActorRotation();
				(K == TEXT("sunyaw") ? R.Yaw : R.Pitch) = V;
				It->SetActorRotation(R);
			}
			return;
		}
		if (K == TEXT("mie") || K == TEXT("mieaniso") || K == TEXT("aerial") || K == TEXT("rayleigh"))
		{
			for (TObjectIterator<USkyAtmosphereComponent> It; It; ++It)
			{
				if (It->GetWorld() != World) continue;
				if (K == TEXT("mie")) It->SetMieScatteringScale(V);
				else if (K == TEXT("mieaniso")) It->SetMieAnisotropy(V);
				else if (K == TEXT("aerial")) It->SetAerialPespectiveViewDistanceScale(V);
				else It->SetRayleighScatteringScale(V);
			}
			return;
		}
		if (K.StartsWith(TEXT("fog")))
		{
			for (TActorIterator<AExponentialHeightFog> It(World); It; ++It)
			{
				UExponentialHeightFogComponent* F = It->GetComponent();
				if (K == TEXT("fogdensity")) F->SetFogDensity(V);
				else if (K == TEXT("fogfalloff")) F->SetFogHeightFalloff(V);
				else if (K == TEXT("fogmax")) F->SetFogMaxOpacity(V);
				else if (K == TEXT("fog2")) F->SetSecondFogDensity(V);
				else if (K == TEXT("fogstart")) F->SetStartDistance(V);
				else if (K == TEXT("fogvol")) F->SetVolumetricFog(V != 0.f);
				else if (K == TEXT("fogz")) { It->GetRootComponent()->SetMobility(EComponentMobility::Movable); It->SetActorLocation(FVector(0, 0, V)); }
			}
			return;
		}
		if (K == TEXT("artbias"))
		{
			for (TObjectIterator<UPostProcessComponent> It; It; ++It)
				if (It->GetWorld() == World && It->GetFName() == TEXT("ArtExposure")) It->Settings.AutoExposureBias = V;
			return;
		}
		for (TActorIterator<APostProcessVolume> It(World); It; ++It)
		{
			if (!It->bUnbound) continue;
			FPostProcessSettings& S = It->Settings;
			if (K == TEXT("minev")) { S.bOverride_AutoExposureMinBrightness = true; S.AutoExposureMinBrightness = V; }
			else if (K == TEXT("maxev")) { S.bOverride_AutoExposureMaxBrightness = true; S.AutoExposureMaxBrightness = V; }
			else if (K == TEXT("bias")) { S.bOverride_AutoExposureBias = true; S.AutoExposureBias = V; }
			else if (K == TEXT("shadow")) { S.bOverride_LocalExposureShadowContrastScale = true; S.LocalExposureShadowContrastScale = V; }
			else if (K == TEXT("highlight")) { S.bOverride_LocalExposureHighlightContrastScale = true; S.LocalExposureHighlightContrastScale = V; }
			else if (K == TEXT("detail")) { S.bOverride_LocalExposureDetailStrength = true; S.LocalExposureDetailStrength = V; }
			else if (K == TEXT("leak")) { S.bOverride_LumenSkylightLeaking = true; S.LumenSkylightLeaking = V; }
			else if (K == TEXT("toe")) { S.bOverride_FilmToe = true; S.FilmToe = V; }
			else if (K == TEXT("gather")) { S.bOverride_LumenFinalGatherQuality = true; S.LumenFinalGatherQuality = V; }
			else if (K == TEXT("lumendetail")) { S.bOverride_LumenSceneDetail = true; S.LumenSceneDetail = V; }
			else if (K == TEXT("reflq")) { S.bOverride_LumenReflectionQuality = true; S.LumenReflectionQuality = V; }
			else if (K == TEXT("scenelq")) { S.bOverride_LumenSceneLightingQuality = true; S.LumenSceneLightingQuality = V; }
			else if (K == TEXT("slope")) { S.bOverride_FilmSlope = true; S.FilmSlope = V; }
			else if (K == TEXT("shoulder")) { S.bOverride_FilmShoulder = true; S.FilmShoulder = V; }
			else if (K == TEXT("whiteclip")) { S.bOverride_FilmWhiteClip = true; S.FilmWhiteClip = V; }
			else if (K == TEXT("blackclip")) { S.bOverride_FilmBlackClip = true; S.FilmBlackClip = V; }
			else if (K == TEXT("saturation")) { S.bOverride_ColorSaturation = true; S.ColorSaturation = FVector4(V, V, V, 1.0); }
			else if (K == TEXT("contrast")) { S.bOverride_ColorContrast = true; S.ColorContrast = FVector4(V, V, V, 1.0); }
			else if (K == TEXT("gain")) { S.bOverride_ColorGain = true; S.ColorGain = FVector4(V, V, V, 1.0); }
			else if (K == TEXT("vignette")) { S.bOverride_VignetteIntensity = true; S.VignetteIntensity = V; }
			else if (K == TEXT("bloom")) { S.bOverride_BloomIntensity = true; S.BloomIntensity = V; }
			else if (K == TEXT("whitetemp")) { S.bOverride_WhiteTemp = true; S.WhiteTemp = V; }
		}
	}));

static FAutoConsoleCommandWithWorld GDinkOccluderAuditCommand(
	TEXT("dink.OccluderAudit"), TEXT("Print every camera-occluder mesh of screen 1 with its material paths (for the camera fade mapping)."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		if (!World) return;
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (!It->ActorHasTag(TEXT("DinkArtScreen_1")) || !It->ActorHasTag(TEXT("DinkCameraOccluder"))) continue;
			TInlineComponentArray<UStaticMeshComponent*> Meshes(*It);
			for (const UStaticMeshComponent* M : Meshes)
			{
				FString Line = FString::Printf(TEXT("DINK OCCLUDER: %s"), M->GetStaticMesh() ? *M->GetStaticMesh()->GetPathName() : TEXT("none"));
				for (int32 Slot = 0; Slot < M->GetNumMaterials(); ++Slot)
					Line += TEXT(" | ") + (M->GetMaterial(Slot) ? M->GetMaterial(Slot)->GetPathName() : FString(TEXT("null")));
				UE_LOG(LogDink, Display, TEXT("%s"), *Line);
			}
		}
	}));

#include "GameFramework/SpringArmComponent.h"

static FAutoConsoleCommandWithWorldAndArgs GDinkCameraDistanceCommand(
	TEXT("dink.CameraDistance"), TEXT("dink.CameraDistance <cm>: review-only camera boom length of the player's third-person camera."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (!Pawn || Args.Num() != 1) return;
		if (USpringArmComponent* Boom = Pawn->FindComponentByClass<USpringArmComponent>()) Boom->TargetArmLength = FMath::Clamp(FCString::Atof(*Args[0]), 60.f, 2000.f);
	}));

#include "GameFramework/WorldSettings.h"

static FAutoConsoleCommandWithWorldAndArgs GDinkTimeDilationCommand(
	TEXT("dink.TimeDilation"), TEXT("dink.TimeDilation <0.01..4>: review-only game speed, for frame-by-frame animation captures (Scripts/AnimationQA)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		if (World && World->IsGameWorld() && Args.Num() == 1)
			World->GetWorldSettings()->SetTimeDilation(FMath::Clamp(FCString::Atof(*Args[0]), .01f, 4.f));
	}));

// ---------------------------------------------------------------------------------------------
// Calibration stage (photoreal pass): put one mesh on the ground near the player and look at it
// through a fixed camera that matches a Blender reference render, and override material
// parameters live so several candidate values fit in one capture session. Review only.
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Animation/SkeletalMeshActor.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Components/PrimitiveComponent.h"

namespace
{
	FVector GDinkCalAnchor = FVector::ZeroVector;
	/** Yaw the dink.CalCam offsets are turned by: 0 after dink.CalAnchor (world axes, as before), the body's facing after dink.CalAnchorNpc. */
	double GDinkCalYaw = 0.0;
	TWeakObjectPtr<ACameraActor> GDinkCalCamera;
	TArray<TWeakObjectPtr<AActor>> GDinkCalActors;
}

static FAutoConsoleCommandWithWorldAndArgs GDinkCalAnchorCommand(
	TEXT("dink.CalAnchor"), TEXT("dink.CalAnchor [dx dy]: calibration origin = the player's ground point plus an offset in cm; removes earlier calibration meshes."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (!Pawn) return;
		const UCapsuleComponent* Capsule = Pawn->FindComponentByClass<UCapsuleComponent>();
		GDinkCalAnchor = Pawn->GetActorLocation() - FVector(0, 0, Capsule ? Capsule->GetScaledCapsuleHalfHeight() : 0.f);
		GDinkCalYaw = 0.0;
		if (Args.Num() >= 2) GDinkCalAnchor += FVector(FCString::Atod(*Args[0]), FCString::Atod(*Args[1]), 0.0);
		for (const TWeakObjectPtr<AActor>& A : GDinkCalActors) if (A.IsValid()) A->Destroy();
		GDinkCalActors.Reset();
		UE_LOG(LogDink, Display, TEXT("DINK CAL: anchor %s"), *GDinkCalAnchor.ToString());
	}));

static FAutoConsoleCommandWithWorldAndArgs GDinkCalAnchorOriginCommand(
	TEXT("dink.CalAnchorOrigin"), TEXT("dink.CalAnchorOrigin <S001_P26> [dx dy]: calibration origin = where that placement's actor is now (a walking creature), plus an offset in cm; world axes."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		FDinkOriginId Id;
		if (!World || Args.Num() < 1 || !FDinkOriginId::Parse(Args[0], Id)) return;
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			const UDinkOriginComponent* Origin = UDinkOriginComponent::FindOnActor(*It);
			if (!Origin || !(Origin->OriginId == Id)) continue;
			GDinkCalAnchor = It->GetActorLocation();
			GDinkCalYaw = 0.0;
			if (Args.Num() >= 3) GDinkCalAnchor += FVector(FCString::Atod(*Args[1]), FCString::Atod(*Args[2]), 0.0);
			return;
		}
		UE_LOG(LogDink, Display, TEXT("DINK CAL: no actor of %s"), *Args[0]);
	}));

static FAutoConsoleCommandWithWorldAndArgs GDinkCalSpawnCommand(
	TEXT("dink.CalSpawn"), TEXT("dink.CalSpawn <mesh object path> <x> <y> <z> <yaw> <scale>: a mesh without collision at anchor + offset (cm)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		if (!World || Args.Num() != 6) return;
		UObject* Object = LoadObject<UObject>(nullptr, *Args[0]);
		UStaticMesh* Mesh = Cast<UStaticMesh>(Object);
		USkeletalMesh* Figure = Cast<USkeletalMesh>(Object);   // people and creatures that only a script brings (in their rest pose)
		if (!Mesh && !Figure) { UE_LOG(LogDink, Display, TEXT("DINK CAL: no mesh %s"), *Args[0]); return; }
		FActorSpawnParameters SP;
		SP.ObjectFlags |= RF_Transient;
		const float Scale = FCString::Atof(*Args[5]);
		const FTransform At(FRotator(0.0, FCString::Atod(*Args[4]), 0.0), GDinkCalAnchor + FVector(FCString::Atod(*Args[1]), FCString::Atod(*Args[2]), FCString::Atod(*Args[3])), FVector(Scale));
		if (Figure)
		{
			ASkeletalMeshActor* B = World->SpawnActor<ASkeletalMeshActor>(ASkeletalMeshActor::StaticClass(), At, SP);
			if (!B) return;
			B->GetSkeletalMeshComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			B->GetSkeletalMeshComponent()->SetSkeletalMesh(Figure);
			GDinkCalActors.Add(B);
			return;
		}
		AStaticMeshActor* A = World->SpawnActor<AStaticMeshActor>(AStaticMeshActor::StaticClass(), At, SP);
		if (!A) return;
		A->GetStaticMeshComponent()->SetMobility(EComponentMobility::Movable);
		A->GetStaticMeshComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		A->GetStaticMeshComponent()->SetStaticMesh(Mesh);
		GDinkCalActors.Add(A);
	}));

static FAutoConsoleCommandWithWorldAndArgs GDinkCalCamCommand(
	TEXT("dink.CalCam"), TEXT("dink.CalCam <x y z> <tx ty tz> <hfov> [1]: fixed camera at anchor + offset looking at anchor + target (cm), player hidden unless the eighth argument is 1; dink.CalCam off restores."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (!Pawn) return;
		if (Args.Num() != 7 && Args.Num() != 8)
		{
			PC->SetViewTarget(Pawn);
			Pawn->SetActorHiddenInGame(false);
			return;
		}
		double V[7];
		for (int32 I = 0; I < 7; ++I) V[I] = FCString::Atod(*Args[I]);
		const FRotator Frame(0.0, GDinkCalYaw, 0.0);
		const FVector From = GDinkCalAnchor + Frame.RotateVector(FVector(V[0], V[1], V[2]));
		const FVector To = GDinkCalAnchor + Frame.RotateVector(FVector(V[3], V[4], V[5]));
		ACameraActor* Camera = GDinkCalCamera.Get();
		if (!Camera)
		{
			FActorSpawnParameters SP;
			SP.ObjectFlags |= RF_Transient;
			Camera = World->SpawnActor<ACameraActor>(ACameraActor::StaticClass(), FTransform(From), SP);
			GDinkCalCamera = Camera;
		}
		if (!Camera) return;
		Camera->GetCameraComponent()->bConstrainAspectRatio = false;
		Camera->GetCameraComponent()->SetFieldOfView(float(V[6]));
		Camera->SetActorLocationAndRotation(From, (To - From).Rotation());
		PC->SetViewTarget(Camera);
		Pawn->SetActorHiddenInGame(Args.Num() != 8 || Args[7] != TEXT("1"));
	}));

// Review captures of the humanoid NPCs and of the hero's clips (photoreal pass: hair, shoulders).
#include "DinkHumanoidComponent.h"
#include "DinkBodyAnimInstance.h"
#include "GameFramework/Character.h"

static FAutoConsoleCommandWithWorldAndArgs GDinkCalAnchorNpcCommand(
	TEXT("dink.CalAnchorNpc"), TEXT("dink.CalAnchorNpc [n]: calibration origin = the feet of the n-th nearest humanoid NPC body (0 = nearest), and dink.CalCam offsets are then in that body's own frame (x forward, y to its right)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (!Pawn) return;
		TArray<UDinkHumanoidComponent*> Bodies;
		for (TObjectIterator<UDinkHumanoidComponent> It; It; ++It)
			if (It->GetWorld() == World && It->IsRegistered() && It->GetSkeletalMeshAsset() && It->GetOwner() && !It->GetOwner()->IsHidden()) Bodies.Add(*It);
		const FVector Here = Pawn->GetActorLocation();
		Bodies.Sort([&Here](const UDinkHumanoidComponent& A, const UDinkHumanoidComponent& B) { return FVector::DistSquared(A.GetComponentLocation(), Here) < FVector::DistSquared(B.GetComponentLocation(), Here); });
		const int32 Index = Args.Num() > 0 ? FCString::Atoi(*Args[0]) : 0;
		if (!Bodies.IsValidIndex(Index)) { UE_LOG(LogDink, Display, TEXT("DINK CAL: no humanoid NPC body %d (%d in the world)"), Index, Bodies.Num()); return; }
		const UDinkHumanoidComponent* Body = Bodies[Index];
		GDinkCalAnchor = Body->GetComponentLocation();
		// The mesh faces +Y in its own space: the body's forward is the component's right-hand axis.
		GDinkCalYaw = Body->GetComponentRotation().Yaw + 90.0;
		UE_LOG(LogDink, Display, TEXT("DINK CAL: anchor %s on %s (%s), facing %.1f, %.0f cm from the player"), *GDinkCalAnchor.ToString(), *GetNameSafe(Body->GetOwner()),
			*GetNameSafe(Body->GetSkeletalMeshAsset()), GDinkCalYaw, FVector::Dist(GDinkCalAnchor, Here));
	}));

static FAutoConsoleCommandWithWorldAndArgs GDinkHeroPlayCommand(
	TEXT("dink.Hero.Play"), TEXT("dink.Hero.Play <clip> [hold]: plays a clip of the animation pass on the hero's whole body (Sword_Slash_1, Bow_Draw, Cast, Fist_Cross ...), cosmetic only; with hold it stays on the last frame. dink.Hero.Play jump makes him jump; dink.Hero.Play stop ends the clip."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ACharacter* Hero = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
		UDinkBodyAnimInstance* Body = Hero && Hero->GetMesh() ? Cast<UDinkBodyAnimInstance>(Hero->GetMesh()->GetAnimInstance()) : nullptr;
		if (!Hero || Args.Num() < 1) return;
		if (Args[0] == TEXT("jump")) { Hero->Jump(); return; }
		if (!Body) { UE_LOG(LogDink, Display, TEXT("DINK HERO PLAY: the hero does not run the native body animation")); return; }
		if (Args[0] == TEXT("stop")) { Body->StopActions(); return; }
		const bool bPlayed = Body->PlayAction(FName(*Args[0]), true, 1.f, .07f, .2f, Args.Num() > 1 && Args[1] == TEXT("hold"));
		UE_LOG(LogDink, Display, TEXT("DINK HERO PLAY: %s %s"), *Args[0], bPlayed ? TEXT("playing") : TEXT("not found"));
	}));

static FAutoConsoleCommandWithWorldAndArgs GDinkMatParamCommand(
	TEXT("dink.MatParam"), TEXT("dink.MatParam <material name part> <parameter> <value> [g b]: live scalar (one value) or colour (three) override on every component using a matching material."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		if (!World || (Args.Num() != 3 && Args.Num() != 5)) return;
		int32 Count = 0;
		for (TObjectIterator<UPrimitiveComponent> It; It; ++It)
		{
			if (It->GetWorld() != World) continue;
			for (int32 Slot = 0; Slot < It->GetNumMaterials(); ++Slot)
			{
				UMaterialInterface* M = It->GetMaterial(Slot);
				if (!M) continue;
				bool bMatch = false;
				for (const UMaterialInterface* Walk = M; Walk && !bMatch; )
				{
					bMatch = Walk->GetName().Contains(Args[0]);
					const UMaterialInstance* Instance = Cast<UMaterialInstance>(Walk);
					Walk = Instance ? Instance->Parent.Get() : nullptr;
				}
				if (!bMatch) continue;
				UMaterialInstanceDynamic* Dynamic = Cast<UMaterialInstanceDynamic>(M);
				if (!Dynamic) Dynamic = It->CreateAndSetMaterialInstanceDynamic(Slot);
				if (!Dynamic) continue;
				if (Args.Num() == 3) Dynamic->SetScalarParameterValue(FName(*Args[1]), FCString::Atof(*Args[2]));
				else Dynamic->SetVectorParameterValue(FName(*Args[1]), FLinearColor(FCString::Atof(*Args[2]), FCString::Atof(*Args[3]), FCString::Atof(*Args[4])));
				++Count;
			}
		}
		UE_LOG(LogDink, Display, TEXT("DINK CAL: %s.%s set on %d slots"), *Args[0], *Args[1], Count);
	}));

// Review captures: walk the pawn with ordinary movement input (real collision, real overlaps, so door warps fire
// exactly as for a player) toward a map pixel of the screen it stands on.
static FAutoConsoleCommandWithWorldAndArgs GDinkWalkToCommand(
	TEXT("dink.WalkTo"), TEXT("dink.WalkTo <mapx> <mapy> [seconds]: walk the player by movement input toward a map pixel of the current screen; logs DINK WALK when it arrives, changes screen or times out."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		UDinkGreyboxSubsystem* Grey = World ? World->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
		const ADinkScreenVolume* Screen = Grey ? Grey->GetCurrentScreen() : nullptr;
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		if (!Screen || !PC || !PC->GetPawn() || Args.Num() < 2) return;
		const FVector Target = DinkLayout::MapPixelToUnreal(Screen->Corners, FCString::Atod(*Args[0]), FCString::Atod(*Args[1]));
		const int32 StartScreen = Screen->ScreenNumber;
		const double Until = FPlatformTime::Seconds() + (Args.Num() > 2 ? FCString::Atod(*Args[2]) : 8.0);
		TWeakObjectPtr<UWorld> WeakWorld(World);
		UE_LOG(LogDink, Display, TEXT("DINK WALK: from %s toward %s on screen %d"), *PC->GetPawn()->GetActorLocation().ToString(), *Target.ToString(), StartScreen);
		FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([WeakWorld, Target, StartScreen, Until](float)
		{
			UWorld* W = WeakWorld.Get();
			APlayerController* Controller = W ? W->GetFirstPlayerController() : nullptr;
			APawn* Pawn = Controller ? Controller->GetPawn() : nullptr;
			UDinkGreyboxSubsystem* G = W ? W->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
			if (!Pawn || !G) return false;
			const ADinkScreenVolume* Now = G->GetCurrentScreen();
			const FVector To = Target - Pawn->GetActorLocation();
			const TCHAR* Result = nullptr;
			if (Now && Now->ScreenNumber != StartScreen) Result = TEXT("screen changed");
			else if (To.Size2D() < 12.0) Result = TEXT("arrived");
			else if (FPlatformTime::Seconds() > Until) Result = TEXT("timed out (blocked?)");
			if (Result)
			{
				UE_LOG(LogDink, Display, TEXT("DINK WALK: %s; now on screen %d at %s, %.0f cm from the target"), Result, Now ? Now->ScreenNumber : -1, *Pawn->GetActorLocation().ToString(), To.Size2D());
				return false;
			}
			Pawn->AddMovementInput(To.GetSafeNormal2D(), 1.f);
			return true;
		}));
	}));
