#include "DinkWeather.h"
#include "DinkWeatherState.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "TextureResource.h"
#include "UObject/UObjectIterator.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "Scalability.h"

namespace
{
	TAutoConsoleVariable<float> RainAmount(TEXT("dink.World.Rain"), -1.f,
		TEXT("-1: passing fronts. 0: clear. 0..1: steady precipitation (snow on Snow Isle)."));
	TAutoConsoleVariable<int32> ShoreReflections(TEXT("dink.World.Planar"), -1,
		TEXT("-1: Epic and Cinematic reflection quality. 0: native water only. 1: mirrored shore capture."));
	const FName WeatherParam(TEXT("Weather")), MirrorEye(TEXT("MirrorEye")), MirrorForward(TEXT("MirrorForward"));
	const FName CloudCoverage(TEXT("Cloud_GlobalCoverage"));
	constexpr double MirrorFov = 106.;
}

float DinkWeather::Precipitation(double Seconds, float Override, bool bExposed)
{
	if (!bExposed || !FMath::IsFinite(Seconds) || !FMath::IsFinite(Override)) return 0.f;
	if (Override >= 0.f) return FMath::Min(Override, 1.f);
	// A shared clock lets a front cross screen boundaries without restarting. The first
	// two minutes stay clear. Subsequent showers alternate between drizzle and heavy rain.
	const double T = FMath::Fmod(Seconds, 360.);
	const double Envelope = FMath::SmoothStep(120., 157., T) * (1. - FMath::SmoothStep(222., 260., T));
	return float(Envelope * (.68 + .22 * FMath::Sin(.041 * Seconds) + .1 * FMath::Sin(.16 * Seconds)));
}

void FDinkWeatherState::Initialize(AActor& Holder, UMaterialParameterCollection* Collection)
{
	UWorld* World = Holder.GetWorld();
	if (Collection) Parameters = World->GetParameterCollectionInstance(Collection);
	for (TActorIterator<ADirectionalLight> It(World); It; ++It)
	{
		if (!It->ActorHasTag(TEXT("DinkKey=Env:Sun"))) continue;
		Sun = Cast<UDirectionalLightComponent>(It->GetLightComponent());
		if (Sun.IsValid())
		{
			SunLux = Sun->Intensity;
			Scatter = Sun->VolumetricScatteringIntensity;
		}
		break;
	}
	for (TActorIterator<AExponentialHeightFog> It(World); It; ++It)
	{
		if (!It->ActorHasTag(TEXT("DinkKey=Env:HeightFog"))) continue;
		Fog = It->GetComponent();
		if (Fog.IsValid())
		{
			Density = Fog->FogDensity;
			Extinction = Fog->VolumetricFogExtinctionScale;
		}
		break;
	}
	// Only the imported cloud material owns the coverage parameter. Keep its authored clear value.
	for (TActorIterator<AVolumetricCloud> It(World); It; ++It)
	{
		if (!It->ActorHasTag(TEXT("DinkKey=Env:VolumetricCloud"))) continue;
		auto* Layer = It->FindComponentByClass<UVolumetricCloudComponent>();
		auto* Base = Layer ? Layer->GetMaterial() : nullptr;
		if (Base && Base->GetScalarParameterValue(FMaterialParameterInfo(CloudCoverage), Coverage))
		{
			Cloud = UMaterialInstanceDynamic::Create(Base, Layer);
			Layer->SetMaterial(Cloud.Get());
		}
		break;
	}
	Grade = NewObject<UPostProcessComponent>(&Holder, TEXT("RainGrade"));
	Grade->SetupAttachment(Holder.GetRootComponent());
	Grade->bEnabled = false;
	Grade->bUnbound = true;
	Grade->Priority = 12.f; // Leave metering to the canopy, snow and room providers.
	FPostProcessSettings& S = Grade->Settings;
	S.bOverride_ColorSaturation = S.bOverride_ColorContrast = S.bOverride_ColorGain = true;
	S.ColorSaturation = FVector4(1., 1., 1., .83);
	S.ColorContrast = FVector4(1., 1., 1., .96);
	S.ColorGain = FVector4(.95, 1., 1.06, 1.);
	// Keep Dink readable in the deep shade under eaves without lifting the white sky.
	S.bOverride_ColorGamma = true;
	S.ColorGamma = FVector4(1., 1., 1., 1.13);
	S.bOverride_BloomIntensity = S.bOverride_BloomThreshold = true;
	S.BloomIntensity = .46f;
	S.BloomThreshold = .85f;
	Grade->RegisterComponent();
	Holder.AddInstanceComponent(Grade.Get());
}

void FDinkWeatherState::Light(float Amount)
{
	if (Grade.IsValid())
	{
		Grade->bEnabled = Amount > 0.f;
		Grade->BlendWeight = Amount;
	}
	// Bound render-state updates while the front moves. Always restore the exact dry values.
	if (Amount == LastLight || (Amount > 0.f && Amount < 1.f && FMath::Abs(Amount - LastLight) < .01f)) return;
	LastLight = Amount;
	if (Cloud.IsValid()) Cloud->SetScalarParameterValue(CloudCoverage, FMath::Lerp(Coverage, FMath::Max(Coverage, .83f), Amount));
	if (Sun.IsValid())
	{
		Sun->SetIntensity(SunLux * (1.f - .48f * Amount));
		Sun->SetVolumetricScatteringIntensity(Scatter * (1.f + Amount));
	}
	if (Fog.IsValid())
	{
		Fog->SetFogDensity(Density + .014f * Amount);
		Fog->SetVolumetricFogExtinctionScale(Extinction * (1.f + .8f * Amount));
	}
}

void FDinkWeatherState::Clear()
{
	Transforms.Reset();
	Data.Reset();
	if (!bParked && Pool.IsValid()) Pool->ClearInstances();
	bParked = true;
	Storm = Wetness = 0.f;
	bOutside = false;
	bFrozen = false;
	Light(0.f);
	if (Parameters.IsValid()) Parameters->SetVectorParameterValue(WeatherParam, FLinearColor::Transparent);
	StopMirror();
}

void FDinkWeatherState::Update(float Dt, bool bExposed, bool bSnow, double Time)
{
	if (!bExposed)
	{
		if (bOutside) Clear();
		return;
	}
	const float Target = DinkWeather::Precipitation(Time, RainAmount.GetValueOnGameThread(), true);
	Storm = bOutside ? FMath::FInterpConstantTo(Storm, Target, Dt, .4f) : Target;
	const float Liquid = bSnow ? 0.f : Storm;
	Wetness = !bOutside || bSnow ? Liquid : FMath::FInterpConstantTo(Wetness, Liquid, Dt, Wetness < Liquid ? .22f : .025f);
	bOutside = true;
	bFrozen = bSnow;
	Light(Storm);
	if (Parameters.IsValid())
		Parameters->SetVectorParameterValue(WeatherParam, FLinearColor(Liquid, Wetness, .65f * Liquid, 0.f));
}

void FDinkWeatherState::Draw(const FVector& Camera, const FVector& Forward, FVector Wind, float Budget, float Dt)
{
	Transforms.Reset();
	Data.Reset();
	if (!Pool.IsValid() || Budget <= 0.f) return;
	Clock += Dt;
	Travel += FVector2D(Wind) * Dt;
	const float Gale = FMath::SmoothStep(160.f, 570.f, float(Wind.Size()));
	const int32 Leaves = bFrozen ? 0 : FMath::RoundToInt(45.f * Gale * Budget);
	const int32 Drops = FMath::RoundToInt((bFrozen ? 710.f : 3600.f) * Storm * Budget);
	// Stable samples in a wrapping world-space box. Moving the box follows the view
	// without gluing the drops to the lens. No actor spawns, traces or gameplay RNG.
	for (int32 Kind = 0; Kind < 2; ++Kind)
	{
		const bool Leaf = Kind == 1, bRain = !Leaf && !bFrozen;
		// Rain is drawn nearer and denser: beyond ten metres the fog and the wet ground carry it.
		const double Half = bRain ? 780. : 1060., Reach = bRain ? 1100. : 1530.;
		const FVector Centre = Camera + Forward.GetSafeNormal2D() * (bRain ? 420. : 545.);
		FRandomStream Random(Leaf ? 227 : 191);
		for (int32 I = 0; I < (Leaf ? Leaves : Drops); ++I)
		{
			const float Seed = Random.FRand();
			const double Phase = Clock * (1.8 + Seed) + Seed * 87.;
			const double Sway = Leaf ? 65. : bFrozen ? 23. : 0.;
			const double Fall = (Leaf ? 68. : bFrozen ? 115. : 1260.) * (.8 + Seed * .4);
			const double Drag = Leaf ? .88 : bFrozen ? .55 : .52;
			auto Wrap = [&Random](double Offset, double Extent)
			{
				const double X = Random.FRand() + Offset / (Extent * 2.);
				return (X - FMath::Floor(X) - .5) * (Extent * 2.);
			};
			FVector P;
			P.X = Centre.X + Wrap(Travel.X * Drag + (Sway > 0. ? Sway * FMath::Sin(Phase) : 0.) - Centre.X, Half);
			P.Y = Centre.Y + Wrap(Travel.Y * Drag + (Sway > 0. ? Sway * FMath::Cos(Phase) : 0.) - Centre.Y, Half);
			P.Z = Centre.Z + Wrap(-Clock * Fall - Centre.Z, 540.);
			const FVector ToEye = Camera - P;
			const float D = float(ToEye.Size());
			if (D < 70.f || D > Reach || FVector::DotProduct(ToEye, Forward) > -.3 * D) continue;
			const float Fade = FMath::SmoothStep(70.f, 200.f, D) * (1.f - FMath::SmoothStep(float(Reach * .65), float(Reach), D));
			const FVector EyeDir = ToEye / D;
			if (Leaf)
			{
				const FQuat Spin = FRotator(Phase * 83., Seed * 360., Phase * 54.).Quaternion();
				Transforms.Emplace(Spin, P, FVector(.07 + .04 * Seed, .036 + .024 * Seed, 1.));
				Data.Append({.18f + .33f * Seed, .13f + .08f * Seed, .032f, .94f * Fade, 2.f, Seed});
			}
			else if (bFrozen)
			{
				Transforms.Emplace(FRotationMatrix::MakeFromZ(EyeDir).ToQuat(), P, FVector(.024 + .05 * Seed));
				Data.Append({.94f, .97f, 1.f, Fade, 0.f, Seed});
			}
			else
			{
				const FVector Velocity = Wind * Drag - FVector::UpVector * Fall;
				// A streak of a thirtieth of a second, a few millimetres wide; far ones are held at about a pixel and fade instead.
				const double Length = FVector::CrossProduct(Velocity, EyeDir).Size() * .032;
				const double Thin = .5 + .5 * Seed, Width = FMath::Max(Thin, .004 * D); // of the plane; the soft edge leaves about half
				Transforms.Emplace(FRotationMatrix::MakeFromZX(EyeDir, Velocity).ToQuat(), P,
					FVector(FMath::Max(Length, 1.) * .01, Width * .01, 1.));
				Data.Append({.82f, .91f, 1.f, Fade * (.38f + .3f * Seed) * float(FMath::Sqrt(Thin / Width)), 0.f, Seed});
			}
		}
	}
}

bool DinkWeather::MirrorView(const FVector& Eye, FRotator View, FTransform& Capture, FMatrix& Projection)
{
	if (Eye.ContainsNaN() || View.ContainsNaN() || Eye.Z <= ShoreZ + 5. || View.Pitch > 32.) return false;
	View.Pitch = FMath::Clamp(-View.Pitch, -32., 89.);
	View.Roll = 0.;
	const FVector Origin(Eye.X, Eye.Y, 2. * ShoreZ - Eye.Z);
	Capture = FTransform(View, Origin);
	const double HalfWidth = FMath::Tan(FMath::DegreesToRadians(MirrorFov * .5));
	const double HalfHeight = HalfWidth * 9. / 16.;
	// Reversed Z: W-Z is the signed height above the waterline (plus 2 cm clearance
	// for the water itself), scaled so the upper far corner has depth zero.
	const double Up = Capture.GetUnitAxis(EAxis::Z).Z;
	const double Forward = Capture.GetUnitAxis(EAxis::X).Z;
	const double Scale = 1. / (Forward + HalfHeight * Up);
	Projection = FMatrix(
		FPlane(1. / HalfWidth, 0., 0., 0.),
		FPlane(0., 1. / HalfHeight, -Up * Scale, 0.),
		FPlane(0., 0., 1. - Forward * Scale, 1.),
		FPlane(0., 0., (ShoreZ + 2. - Origin.Z) * Scale, 0.));
	return true;
}

bool DinkWeather::ShoreInView(const FTransform& Pose, const FBox& Bounds)
{
	// The component also contains the terrain. Test the horizontal water sheet
	// against the four side planes, allowing for small camera moves between captures.
	const FVector Centre(Bounds.GetCenter().X, Bounds.GetCenter().Y, ShoreZ);
	const FVector Extent(Bounds.GetExtent().X, Bounds.GetExtent().Y, 0.);
	const FVector Delta = Centre - Pose.GetLocation();
	const FVector Forward = Pose.GetUnitAxis(EAxis::X);
	const double Width = FMath::Tan(FMath::DegreesToRadians(MirrorFov * .5));
	auto Intersects = [&](const FVector& Normal)
	{
		return FVector::DotProduct(Delta, Normal) + FVector::DotProduct(Extent, Normal.GetAbs()) >= -50.;
	};
	const FVector Right = Pose.GetUnitAxis(EAxis::Y);
	const FVector Up = Pose.GetUnitAxis(EAxis::Z);
	const FVector Horizontal = Forward * Width;
	const FVector Vertical = Horizontal * (9. / 16.);
	return Intersects(Horizontal + Right) && Intersects(Horizontal - Right) &&
		Intersects(Vertical + Up) && Intersects(Vertical - Up);
}

void DinkWeather::ConfigureMirror(USceneCaptureComponent2D& Capture)
{
	// OnRegister restores the archetype's ShowFlags before applying these settings.
	// Direct ShowFlags edits would silently start a second shadow and fog pass.
	// The sky light is off too: without the main view's history it burns foliage out to
	// tens of thousands of times white, which showed as glaring blobs on the water.
	TArray<FEngineShowFlagsSetting> Settings;
	for (const TCHAR* Name : { TEXT("Cloud"), TEXT("ScreenSpaceReflections"), TEXT("LumenReflections"),
		TEXT("ContactShadows"), TEXT("DynamicShadows"), TEXT("VolumetricFog"), TEXT("Translucency"), TEXT("PostProcessing"),
		TEXT("SkyLighting") })
	{
		FEngineShowFlagsSetting& Flag = Settings.AddDefaulted_GetRef();
		Flag.ShowFlagName = Name;
		Flag.Enabled = false;
	}
	Capture.SetShowFlagSettings(Settings);
}

float DinkWeather::MirrorInterval(const FTransform& Previous, const FTransform& Current, bool bReflecting)
{
	// Compare to the last capture so slow movement accumulates. The shader continues
	// animating the water and reprojecting the saved texture on every rendered frame.
	const double DistanceSq = FVector::DistSquared(Previous.GetLocation(), Current.GetLocation());
	const double Facing = FVector::DotProduct(Previous.GetUnitAxis(EAxis::X), Current.GetUnitAxis(EAxis::X));
	if (DistanceSq > FMath::Square(150.) || Facing < FMath::Cos(FMath::DegreesToRadians(12.))) return 0.f;
	if (!bReflecting) return .2f;
	const bool bStill = DistanceSq < FMath::Square(2.) && Facing > FMath::Cos(FMath::DegreesToRadians(.2));
	return bStill ? 1.f / 8.f : 1.f / 20.f;
}

void FDinkWeatherState::StopMirror()
{
	if (bReflecting && Parameters.IsValid()) Parameters->SetVectorParameterValue(MirrorEye, FLinearColor::Transparent);
	bReflecting = false;
	MirrorAge = 1.f;
}

void FDinkWeatherState::PrepareMirror()
{
	// Allocate once. Visibility, material binding and the first actual
	// reflection still depend on the live camera at the shore.
	if (Mirror.IsValid() || Shores.IsEmpty() || !Parameters.IsValid() || !Pool.IsValid()) return;
	const int32 Mode = ShoreReflections.GetValueOnGameThread();
	if (Mode == 0 || (Mode < 0 && Scalability::GetQualityLevels().ReflectionQuality < 3)) return;
	AActor* Owner = Pool->GetOwner();
	Mirror = NewObject<USceneCaptureComponent2D>(Owner, TEXT("ShoreCapture"));
	Mirror->bCaptureEveryFrame = false;
	Mirror->bCaptureOnMovement = false;
	Mirror->CaptureSource = SCS_SceneColorHDR;
	Mirror->FOVAngle = MirrorFov;
	Mirror->bUseCustomProjectionMatrix = true;
	Mirror->MaxViewDistanceOverride = 11000.f;
	// At 512x288 the reflection needs silhouettes and the sky, not
	// a second cloud march or reflections of the reflected view.
	Mirror->LODDistanceFactor = 2.f;
	DinkWeather::ConfigureMirror(*Mirror.Get());
	Mirror->TextureTarget = NewObject<UTextureRenderTarget2D>(Owner);
	Mirror->TextureTarget->InitCustomFormat(512, 288, PF_FloatRGBA, true);
	Mirror->SetupAttachment(Owner->GetRootComponent());
	Mirror->RegisterComponent();
	Owner->AddInstanceComponent(Mirror.Get());
}

void FDinkWeatherState::Reflect(const FVector& Camera, FRotator View, float Dt)
{
	const int32 Mode = ShoreReflections.GetValueOnGameThread();
	FTransform Pose;
	FMatrix Projection;
	if (!Parameters.IsValid() || !Pool.IsValid() || bFrozen || Mode == 0 ||
		(Mode < 0 && Scalability::GetQualityLevels().ReflectionQuality < 3) ||
		!DinkWeather::MirrorView(Camera, View, Pose, Projection))
	{
		StopMirror();
		return;
	}
	MirrorAge += Dt;
	if (MirrorAge < DinkWeather::MirrorInterval(LastMirrorPose, Pose, bReflecting)) return;
	LastMirrorPose = Pose;
	MirrorAge = 0.f;
	bool bNearWater = false;
	for (int32 I = Shores.Num() - 1; I >= 0; --I)
	{
		FShore& Shore = Shores[I];
		UMeshComponent* Mesh = Shore.Mesh.Get();
		if (!Mesh)
		{
			Shores.RemoveAtSwap(I);
			continue;
		}
		if (!Mesh->IsVisible() || Mesh->bHiddenInGame ||
			Mesh->Bounds.GetBox().ComputeSquaredDistanceToPoint(Camera) > FMath::Square(4800.) ||
			!DinkWeather::ShoreInView(Pose, Mesh->Bounds.GetBox())) continue;
		if (!Mirror.IsValid()) PrepareMirror();
		if (!Mirror.IsValid()) continue;
		// A surface rebuild may have put the original material back.
		if (!Shore.Bound.IsValid() || Mesh->GetMaterial(Shore.Slot) != Shore.Bound.Get())
		{
			Shore.Bound = Mesh->CreateDynamicMaterialInstance(Shore.Slot);
			if (!Shore.Bound.IsValid()) continue;
			Shore.Bound->SetTextureParameterValue(TEXT("ShoreMirror"), Mirror->TextureTarget);
			Shore.Bound->SetScalarParameterValue(TEXT("MirrorBound"), 1.f);
		}
		bNearWater = true;
	}
	if (!bNearWater)
	{
		StopMirror();
		MirrorAge = 0.f;
		return;
	}
	const FVector Origin = Pose.GetLocation();
	const FVector Forward = Pose.GetUnitAxis(EAxis::X);
	Parameters->SetVectorParameterValue(MirrorEye, FLinearColor(Origin.X, Origin.Y, Origin.Z, .68f));
	Parameters->SetVectorParameterValue(MirrorForward, FLinearColor(Forward.X, Forward.Y, Forward.Z, Projection.M[0][0] * .5));
	Mirror->SetWorldTransform(Pose);
	Mirror->CustomProjectionMatrix = Projection;
	Mirror->CaptureSceneDeferred();
	bReflecting = true;
}

#if !UE_BUILD_SHIPPING
// Review: what the shore capture holds (RGBA floats, row by row) and what each show flag adds to it.
static FAutoConsoleCommandWithWorldAndArgs GDinkMirrorCommand(
	TEXT("dink.World.Mirror"), TEXT("dink.World.Mirror dump <file> | flag <show flag> <0|1>: review of the mirrored shore capture."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		for (TObjectIterator<USceneCaptureComponent2D> It; It; ++It)
		{
			if (It->GetWorld() != World || It->GetFName() != TEXT("ShoreCapture") || !It->TextureTarget) continue;
			if (Args.Num() == 2 && Args[0] == TEXT("dump"))
			{
				TArray<FLinearColor> Pixels;
				It->TextureTarget->GameThread_GetRenderTargetResource()->ReadLinearColorPixels(Pixels);
				FFileHelper::SaveArrayToFile(TArrayView<const uint8>(reinterpret_cast<const uint8*>(Pixels.GetData()), Pixels.Num() * sizeof(FLinearColor)), *Args[1]);
			}
			else if (Args.Num() == 3 && Args[0] == TEXT("flag"))
			{
				TArray<FEngineShowFlagsSetting> Settings = It->GetShowFlagSettings();
				FEngineShowFlagsSetting* Flag = Settings.FindByPredicate([&Args](const FEngineShowFlagsSetting& F) { return F.ShowFlagName == Args[1]; });
				if (!Flag)
				{
					Flag = &Settings.AddDefaulted_GetRef();
					Flag->ShowFlagName = Args[1];
				}
				Flag->Enabled = Args[2] == TEXT("1");
				It->SetShowFlagSettings(Settings);
			}
		}
	}));
#endif
