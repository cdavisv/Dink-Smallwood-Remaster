#include "DinkBodyAnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AttributesRuntime.h"
#include "BonePose.h"
#include "DinkCollision.h"
#include "DinkSecondaryMotion.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "HAL/IConsoleManager.h"

namespace
{
TAutoConsoleVariable<int32> CVarDinkLegs(TEXT("dink.Anim.Legs"), 1,
	TEXT("Presentation only. 1: the native body animation places the feet (pinned while planted, pivot steps when turning on the spot, the stride and stance of each character's style, two-bone leg reach with a pelvis offset) and turns NPC heads; 0: the clips as they are (for comparison)."));
TAutoConsoleVariable<int32> CVarDinkFootLock(TEXT("dink.Anim.FootLock"), 1,
	TEXT("Presentation only. 1: a foot the animation sets down stays where it landed until the animation lifts it, and steps when the body turns or shifts on the spot; 0: the feet follow the pose."));
TAutoConsoleVariable<int32> CVarDinkGroundAdapt(TEXT("dink.Anim.GroundAdapt"), 1,
	TEXT("Presentation only. 1: each foot is put on the visible ground under it (traced), the pelvis lowered so the lower foot reaches; 0: the feet stay on the plane of the capsule's floor."));
TAutoConsoleVariable<int32> CVarDinkStyle(TEXT("dink.Anim.Style"), 1,
	TEXT("Presentation only, with dink.Anim.Legs 1. 1: each character's gait style (step length and cadence, stance width, uneven steps, pivot-step pace, chest swing; animation_natural.json `style`); 0: the clip's own."));
TAutoConsoleVariable<int32> CVarDinkLegsOffLying(TEXT("dink.Anim.LegsOffLying"), 1,
	TEXT("Presentation only, with dink.Anim.Legs 1. 1: the leg layer (foot pins, leg reach, pelvis offset) fades out while the pose's pelvis is low (lying, kneeling: Botch_Faceplant); 0: it acts on every pose (the 23 Nov look: a lying hero propped on his fists, shins in the air)."));
TAutoConsoleVariable<int32> CVarDinkLookAt(TEXT("dink.Anim.LookAt"), 1,
	TEXT("Presentation only. 1: NPC heads turn towards Dink when he is near and in front of them (limited angles); 0: off."));

TAutoConsoleVariable<int32> CVarDinkWeaponCarry(TEXT("dink.Anim.WeaponCarry"), 1,
	TEXT("Presentation only. 1: while no action plays, the arm that holds a weapon carries it on guard (the arm of the pose clips Grip_R / Grip_L: forearm level at the waist, blade up and out, as the armed Dink of 1997 stands and walks); 0: the hand only closes round the grip and the arm is the clip's."));

	// Rotates one bone by a mesh-space rotation (the mesh faces +Y, +X is the character's left), worked out from the
	// posed chain so that no bone-axis convention is assumed.
	void RotateInMeshSpace(FCompactPose& Out, int32 Index, const FQuat& Delta)
	{
		if (Index == INDEX_NONE) return;
		FQuat ParentSpace = FQuat::Identity;
		for (FCompactPoseBoneIndex P = Out.GetParentBoneIndex(FCompactPoseBoneIndex(Index)); P.GetInt() != INDEX_NONE; P = Out.GetParentBoneIndex(P))
			ParentSpace = Out[P].GetRotation() * ParentSpace;
		FTransform& Bone = Out[FCompactPoseBoneIndex(Index)];
		Bone.SetRotation((ParentSpace.Inverse() * Delta * ParentSpace * Bone.GetRotation()).GetNormalized());
	}
	float YawOf(const FVector& V) { return FMath::RadiansToDegrees(FMath::Atan2(V.Y, V.X)); }
	// The grip pose of each hand (0 left, 1 right) and the bone its fingers hang on.
	const FName GripClipNames[2] = {TEXT("Grip_L"), TEXT("Grip_R")};
	const FName GripHandNames[2] = {TEXT("hand_l"), TEXT("hand_r")};
}

void FDinkGaitBlend::Solve(float Speed, TConstArrayView<float> GaitSpeeds, TConstArrayView<float> GaitStrides,
	float& OutIdle, TArray<float, TInlineAllocator<4>>& OutWeights, float& OutCyclesPerSecond, float CadencePower)
{
	const int32 N = FMath::Min(GaitSpeeds.Num(), GaitStrides.Num());
	OutWeights.Init(0.f, N);
	OutIdle = 1.f;
	OutCyclesPerSecond = 0.f;
	Speed = FMath::IsFinite(Speed) ? FMath::Max(0.f, Speed) : 0.f;
	if (N == 0 || Speed < 1.f) return;
	if (Speed <= GaitSpeeds[0])
	{
		// Slower than the slowest gait: mix in the standing pose, which shortens the step, and
		// lower the cadence a little, as a person walking slowly does. A pose mixed W parts
		// gait to 1 - W parts standing covers W^SlowStridePower of the gait's stride (measured
		// on the posed mesh, see Dink.Art.PlayerAction), so the cadence is set to whatever makes
		// cadence x covered stride equal the speed.
		const float Ratio = Speed / FMath::Max(GaitSpeeds[0], 1.f);
		const float W = FMath::Pow(Ratio, (1.f - FMath::Clamp(CadencePower, 0.f, 1.f)) / SlowStridePower);
		OutIdle = 1.f - W;
		OutWeights[0] = W;
		OutCyclesPerSecond = Speed / FMath::Max(FMath::Pow(W, SlowStridePower) * GaitStrides[0], 1.f);
		return;
	}
	OutIdle = 0.f;
	for (int32 i = 0; i + 1 < N; ++i)
	{
		if (Speed <= GaitSpeeds[i + 1])
		{
			const float W = (Speed - GaitSpeeds[i]) / FMath::Max(GaitSpeeds[i + 1] - GaitSpeeds[i], 1.f);
			OutWeights[i] = 1.f - W;
			OutWeights[i + 1] = W;
			OutCyclesPerSecond = Speed / FMath::Max(FMath::Lerp(GaitStrides[i], GaitStrides[i + 1], W), 1.f);
			return;
		}
	}
	// Faster than the fastest authored gait: same stride, quicker cadence.
	OutWeights[N - 1] = 1.f;
	OutCyclesPerSecond = Speed / FMath::Max(GaitStrides[N - 1], 1.f);
}

bool UDinkBodyAnimInstance::FindPair(const TMap<FName, FDinkBodyClip>& Library, FName Name, FDinkBodyClipPair& Out) const
{
	const FString Base = Name.ToString();
	const FDinkBodyClip* Timid = Library.Find(FName(*(Base + TEXT("_Timid"))));
	const FDinkBodyClip* Confident = Library.Find(FName(*(Base + TEXT("_Confident"))));
	const FDinkBodyClip* Plain = Library.Find(Name);
	// A missing variant is the plain clip if there is one (Jump_Timid beside the motion-capture
	// Jump; Sword_Chop_Timid beside Sword_Chop), else the other variant.
	if (!Timid) Timid = Plain ? Plain : Confident;
	if (!Confident) Confident = Plain ? Plain : Timid;
	if (!Timid || !Timid->IsValid() || !Confident->IsValid()) return false;
	Out.Timid = *Timid;
	Out.Confident = *Confident;
	return true;
}

bool UDinkBodyAnimInstance::Configure(const TMap<FName, FDinkBodyClip>& Library, FName Set)
{
	FDinkBodyClipPair NewIdle, NewFall;
	TArray<FDinkBodyClipPair> NewGaits;
	TArray<FName, TInlineAllocator<4>> GaitNames;
	FName IdleName, FallName;
	if (Set == TEXT("Hero")) { IdleName = TEXT("Idle"); FallName = TEXT("Fall"); GaitNames = {TEXT("Shuffle"), TEXT("Walk"), TEXT("Run")}; }
	else if (Set == TEXT("NpcF")) { IdleName = TEXT("NpcF_Idle"); GaitNames = {TEXT("NpcF_Walk"), TEXT("NpcF_Hurry")}; }
	else if (Set == TEXT("NpcM")) { IdleName = TEXT("NpcM_Idle"); GaitNames = {TEXT("NpcM_Walk"), TEXT("NpcM_Run")}; }
	else return false;
	if (!FindPair(Library, IdleName, NewIdle)) return false;
	for (const FName Name : GaitNames)
	{
		FDinkBodyClipPair Pair;
		if (FindPair(Library, Name, Pair) && Pair.Speed() > 1.f && Pair.Timid.StrideCm > 1.f && Pair.Confident.StrideCm > 1.f &&
			!NewGaits.ContainsByPredicate([&Pair](const FDinkBodyClipPair& G) { return FMath::IsNearlyEqual(G.Speed(), Pair.Speed(), 1.f); }))
			NewGaits.Add(Pair);
	}
	if (NewGaits.IsEmpty()) return false;
	NewGaits.Sort([](const FDinkBodyClipPair& A, const FDinkBodyClipPair& B) { return A.Speed() < B.Speed(); });
	const USkeleton* Skeleton = CurrentSkeleton;
	for (const FDinkBodyClipPair& Pair : NewGaits)
		if (Skeleton && (Pair.Timid.Sequence->GetSkeleton() != Skeleton || Pair.Confident.Sequence->GetSkeleton() != Skeleton)) return false;
	if (!FallName.IsNone()) FindPair(Library, FallName, NewFall);
	Idle = NewIdle; Fall = NewFall; Gaits = MoveTemp(NewGaits);
	SetName = Set;
	bLegsReady = false;
	bSnapStand = true;
	LastGait.Reset();
	ApproachStride = BrakeLoad = HipTrail = 0.f;
	Clips.Reset();
	for (const auto& Pair : Library)
		if (Pair.Value.IsValid() && (!Skeleton || Pair.Value.Sequence->GetSkeleton() == Skeleton)) Clips.Add(Pair.Key, Pair.Value);
	// The hero's bone-level mannerisms need both additive posture poses.
	const FDinkBodyClip* Slump = Set == TEXT("Hero") ? Clips.Find(TEXT("Posture_Timid")) : nullptr;
	const FDinkBodyClip* Proud = Set == TEXT("Hero") ? Clips.Find(TEXT("Posture_Confident")) : nullptr;
	const FDinkBodyClip* Wings = Set == TEXT("Hero") ? Clips.Find(TEXT("RunArms_Timid")) : nullptr;
	bMannerisms = Slump && Proud;
	PostureTimid = bMannerisms ? *Slump : FDinkBodyClip();
	PostureConfident = bMannerisms ? *Proud : FDinkBodyClip();
	RunArms = bMannerisms && Wings ? *Wings : FDinkBodyClip();
	StopActions();
	Phase = IdleTime = FallTime = AirAlpha = 0.f;
	BreathPhase = Effort = TurnLead = LastFacing = DescentReach = TrailingSpeed = 0.f;
	PendingImpact = -1.f;
	CatchTime = 1.e9f;
	return true;
}

float FDinkMannerMaths::GaitRoll(float Phase, float Timid, float MoveAlpha, float RunAlpha)
{
	const float A = 2.f * UE_PI * Phase;
	return FMath::Clamp(Timid, 0.f, 1.f) * FMath::Clamp(MoveAlpha, 0.f, 1.f) * FMath::Lerp(2.4f, 3.6f, FMath::Clamp(RunAlpha, 0.f, 1.f)) *
		(FMath::Sin(A) + .35f * FMath::Cos(2.f * A));
}

FVector2f FDinkMannerMaths::ArmSwingDamping(float Timid, float MoveAlpha, float RunAlpha)
{
	const float W = FMath::Clamp(Timid, 0.f, 1.f) * FMath::Clamp(MoveAlpha, 0.f, 1.f) * (1.f - .65f * FMath::Clamp(RunAlpha, 0.f, 1.f));
	// Retain the counter-swing of the opposite arm even at level one.
	return FVector2f(.10f, .07f) * W;
}

float FDinkMannerMaths::CatchCadence(float Seconds)
{
	if (Seconds <= 0.f || Seconds >= CatchSeconds) return 1.f;
	const float Recovery = CatchSeconds - CatchHang;
	// Match the areas of the two half-sines. Cadence is continuous at both ends and at release.
	const float Loss = 1.f - CatchHangRate;
	if (Seconds < CatchHang) return 1.f - Loss * FMath::Sin(UE_PI * Seconds / CatchHang);
	return 1.f + Loss * CatchHang / Recovery * FMath::Sin(UE_PI * (Seconds - CatchHang) / Recovery);
}

float FDinkMannerMaths::CatchDelay(float Seconds)
{
	if (Seconds <= 0.f || Seconds >= CatchSeconds) return 0.f;
	const float Fraction = Seconds < CatchHang ? Seconds / CatchHang : (CatchSeconds - Seconds) / (CatchSeconds - CatchHang);
	return (1.f - CatchHangRate) * CatchHang / UE_PI * (1.f - FMath::Cos(UE_PI * Fraction));
}

float FDinkMannerMaths::PostureShareFor(FName Action)
{
	const FString Name = Action.ToString();
	// Pass 1 to 3 action clips start and end in their own hunched or squared stand.
	for (const TCHAR* Prefix : {TEXT("Fist_"), TEXT("Sword_"), TEXT("Hurt"), TEXT("Stumble"), TEXT("Bow_"), TEXT("Cast")})
		if (Name.StartsWith(Prefix)) return .4f;
	return 1.f;
}

void UDinkBodyAnimInstance::SetMotion(float SpeedCm, bool bInAirborne, float InConfidence, FVector2f LeanDegrees)
{
	Speed = FMath::IsFinite(SpeedCm) ? FMath::Max(0.f, SpeedCm) : 0.f;
	bAirborne = bInAirborne;
	Confidence = FMath::IsFinite(InConfidence) ? FMath::Clamp(InConfidence, 0.f, 1.f) : 0.f;
	Lean = FVector2f(FMath::Clamp(LeanDegrees.X, -12.f, 12.f), FMath::Clamp(LeanDegrees.Y, -10.f, 10.f));
}

bool UDinkBodyAnimInstance::HasClip(FName Name) const
{
	FDinkBodyClipPair Pair;
	return FindPair(Clips, Name, Pair);
}

bool UDinkBodyAnimInstance::PlayAction(FName Name, bool bFullBody, float Scale, float BlendIn, float BlendOut, bool bHoldLastFrame)
{
	FDinkBodyClipPair Pair;
	if (!IsConfigured() || !FindPair(Clips, Name, Pair)) return false;
	// The running action (if any) fades under the new one: a combo flows instead of popping.
	Slots[1] = Slots[0];
	Slots[1].bFading = Slots[1].bActive;
	if (Slots[1].bJump) Slots[1].FadeSeconds = .14f;
	FSlot& S = Slots[0];
	S = FSlot();
	S.Clips = Pair;
	S.BlendIn = FMath::Max(.001f, BlendIn);
	S.BlendOut = FMath::Max(.001f, BlendOut);
	S.Scale = FMath::Clamp(Scale, 0.f, 1.f);
	S.bFullBody = bFullBody;
	S.bHold = bHoldLastFrame;
	S.PostureShare = FDinkMannerMaths::PostureShareFor(Name);
	S.bLand = Name == TEXT("Land");
	S.bBalance = Name == TEXT("Botch_Stagger") || Name == TEXT("Trip_Walk") || Name == TEXT("Trip_Run") || Name == TEXT("Stumble");
	S.bActive = true;
	ActionName = Name;
	return true;
}

void UDinkBodyAnimInstance::TriggerCatchStep()
{
	// The same hesitation at a sprint would drag a planted foot half a metre.
	// Set the scale once so acceleration cannot cause a discontinuity on release.
	const float Travel = Speed * FDinkMannerMaths::CatchDelay(FDinkMannerMaths::CatchHang);
	CatchScale = 15.f / FMath::Max(15.f, Travel);
	CatchTime = 0.f;
}

void UDinkBodyAnimInstance::SetJumpVelocity(float VerticalCmS, float LaunchCmS, float SecondsToFloor)
{
	if (ActionName != TEXT("Jump") || !Slots[0].bActive || !FMath::IsFinite(VerticalCmS) || !FMath::IsFinite(LaunchCmS) || LaunchCmS <= 0.f) return;
	// A held jump can linger on the way up. Do not pedal the legs or replay the takeoff.
	FSlot& Jump = Slots[0];
	Jump.bJump = true;
	Jump.SecondsToFloor = SecondsToFloor;
	Jump.Flight = FMath::Max(Jump.Flight, FMath::Clamp(.5f - .5f * VerticalCmS / LaunchCmS, 0.f, 1.4f));
}

void UDinkBodyAnimInstance::StopActions()
{
	Slots[0] = FSlot(); Slots[1] = FSlot();
	ActionName = NAME_None;
}

void UDinkBodyAnimInstance::FadeOutAction(float Seconds)
{
	if (!Slots[0].bActive) return;
	Slots[0].bFading = true;
	Slots[0].FadeSeconds = FMath::Max(.02f, Seconds);
}

bool UDinkBodyAnimInstance::IsActionActive() const { return Slots[0].bActive && !Slots[0].bFading; }
float UDinkBodyAnimInstance::GetActionTime() const { return Slots[0].bActive ? Slots[0].Time : 0.f; }

void UDinkBodyAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	Frame.Base.Reset();
	Frame.Actions.Reset();
	Frame.Lean = Lean;
	Frame.SpeechNod = SpeechNod;
	Frame.Posture = Posture;
	// The hand that holds a weapon closes round its grip (AN-05): the weight eases, the pose is the clip's held last frame.
	for (int32 S = 0; S < 2; ++S)
	{
		const FDinkBodyClip* Clip = Clips.Find(GripClipNames[S]);
		const bool bHeld = Clip && Clip->IsValid() && GripHand == GripHandNames[S];
		const float Step = FMath::IsFinite(DeltaSeconds) ? FMath::Max(DeltaSeconds, 0.f) / GripBlendSeconds : 0.f;
		GripShown[S] = bHeld ? FMath::Min(1.f, GripShown[S] + Step) : FMath::Max(0.f, GripShown[S] - Step);
		Frame.Grip[S] = FDinkBodyLayer();
		if (Clip && Clip->IsValid() && (bMannerisms || GripShown[S] > 0.f)) Frame.Grip[S] = {Clip->Sequence.Get(), Clip->Duration, GripShown[S]};
	}
	Frame.Carry = CVarDinkWeaponCarry.GetValueOnGameThread() != 0 ? 1.f : 0.f;
	if (!IsConfigured()) { PublishFrame(); return; }
	const float Dt = FMath::IsFinite(DeltaSeconds) ? FMath::Clamp(DeltaSeconds, 0.f, .25f) : 0.f;
	{
		// The leg layer's state on the frame drawn last (its evaluation has finished by now).
		const FDinkBodyAnimProxy& Proxy = GetProxyOnGameThread<FDinkBodyAnimProxy>();
		const FDinkLegTelemetry Previous = LegTelemetry;
		LegTelemetry = Proxy.Telemetry;
		// A foot that has just been pinned is a footstep.
		const UWorld* World = GetWorld();
		const float Now = World ? float(World->GetTimeSeconds()) : 0.f;
		static const FName FootNames[2] = {TEXT("foot_l"), TEXT("foot_r")};
		for (int32 S = 0; S < 2; ++S)
		{
			if (LegTelemetry.bValid && Previous.bValid && LegTelemetry.Plants[S] > Previous.Plants[S] &&
				(LastPlant[S] < 0.f || Now - LastPlant[S] >= .18f || Now < LastPlant[S]))
			{
				LastPlant[S] = Now;
				OnFootPlant().Broadcast(GetOwningActor(), FootNames[S], LegTelemetry.FootWorld[S]);
			}
		}
	}
	const float C = Confidence;
	MoveAlpha = FMath::Clamp(Speed / 120.f, 0.f, 1.f);
	// The character's own step length (and so cadence: the speed is kept), applied with the legs' reach.
	const bool bLegs = CVarDinkLegs.GetValueOnGameThread() != 0;
	const FDinkGaitStyle Style = bLegs && CVarDinkStyle.GetValueOnGameThread() != 0 ? FDinkGaitStyle::For(SetName, C) : FDinkGaitStyle();
	// The style's step length is a walk's: nothing holds a run's feet (no warp, no new pins there), so a shorter run stride
	// would only skate; it fades out between 300 and 450 cm/s.
	const float RunFade = 1.f - FMath::Clamp((Speed - 300.f) / 150.f, 0.f, 1.f);
	// Ease the foot reach with the clips. A sudden slowdown against a wall
	// otherwise shortens the extended leg by the full walk correction at once.
	const bool EaseGait = bMannerisms && bLegs && !bSnapStand && IdleShown < .999f && LastGait.Num() == Gaits.Num();
	const float Blend = EaseGait ? 1.f - FMath::Exp(-Dt / .058f) : 1.f;
	const float StrideScale = FMath::Lerp(1.f, Style.Stride, MoveAlpha * RunFade);
	const float ShownReach = FMath::Lerp(Frame.Legs.StrideScale, StrideScale, Blend);
	const float Uneven = FMath::Lerp(Frame.Legs.Style.Uneven, Style.Uneven * RunFade, Blend);
	TArray<float, TInlineAllocator<4>> Speeds, Strides, Weights;
	for (const FDinkBodyClipPair& Gait : Gaits) { Speeds.Add(Gait.Speed()); Strides.Add(Gait.Stride(C) * StrideScale); }
	float IdleWeight = 1.f;
	// The lad's shorter, quicker step is the leg layer's gait style now (FDinkGaitStyle::For by confidence, #205); the
	// mannerisms' own cadence power (FDinkMannerMaths::CadencePower, 14 Nov) on top of it made planted feet slide.
	FDinkGaitBlend::Solve(Speed, Speeds, Strides, IdleWeight, Weights, CyclesPerSecond, SlowCadence);
	if (bLegs)
	{
		// Standing <-> walking is a blend in time, not a switch by speed: the solver gives the standing pose all the
		// weight the moment the pawn stops (and a slow walk half of it at 5 cm/s), which snapped a striding leg into
		// the idle stance in one frame (a 56 cm jump of the foot on arrival, 13 Nov build). The phase freezes at a stop,
		// the stride fades into the stance over StandBlendSeconds and the pinned feet settle with a step if needed.
		float Sum = 0.f;
		for (const float W : Weights) Sum += W;
		if (Speed >= 1.f && Sum > 1.e-3f)
		{
			// Keep the stride phase continuous across gait changes. Braking and
			// reversals can otherwise remove a whole run pose in a few frames.
			LastGait.SetNumZeroed(Weights.Num());
			for (int32 i = 0; i < Weights.Num(); ++i)
				LastGait[i] = FMath::Lerp(LastGait[i], Weights[i] / Sum, Blend);
		}
		// A freshly configured body (a spawn, a load) starts in the state it is in, not blending out of a stand.
		IdleShown = bSnapStand ? IdleWeight : FMath::FInterpConstantTo(IdleShown, IdleWeight, Dt, 1.f / StandBlendSeconds);
		bSnapStand = false;
		if (LastGait.Num() == Weights.Num())
			for (int32 i = 0; i < Weights.Num(); ++i) Weights[i] = LastGait[i] * (1.f - IdleShown);
		IdleWeight = IdleShown;
		// Keep the distance clock independent of the pose blend. Feeding the
		// trailing walk stride into a new run adds extra phase on every upshift.
		// Only the slowest gait shortens its cycle by the standing weight.
		if (Speed >= 1.f && !Speeds.IsEmpty() && Speed <= Speeds[0])
			CyclesPerSecond = FMath::Min(Speed / FMath::Max(FMath::Pow(1.f - IdleShown, FDinkGaitBlend::SlowStridePower) * Strides[0], 1.f), 2.4f);
	}
	else
	{
		IdleShown = IdleWeight;
		LastGait.Reset();
	}
	// The stride warp's cadence share (FDinkGaitStyle::CadenceShare), measured by the last evaluation: walking only.
	const float CadenceWarpApplied = bLegs && CVarDinkStyle.GetValueOnGameThread() != 0 && Speed < 320.f && LegTelemetry.bValid ? FMath::Clamp(LegTelemetry.CadenceWarp, .6f, 1.6f) : 1.f;
	CyclesPerSecond *= CadenceWarpApplied;
	Frame.Legs.CadenceWarp = CadenceWarpApplied;
	BlendedStride = CyclesPerSecond > 0.f ? Speed / CyclesPerSecond : 0.f;
	// A toe catch holds the step back and then hurries two: the same ground covered in the end.
	// Integrate across the frame, even if it straddles the release. A jump cancels
	// the remaining catch so it cannot speed up the next landing.
	if (bAirborne) CatchTime = FDinkMannerMaths::CatchSeconds;
	const float Advance = Dt + CatchScale * (FDinkMannerMaths::CatchDelay(CatchTime) - FDinkMannerMaths::CatchDelay(CatchTime + Dt));
	CatchTime = FMath::Min(CatchTime + Dt, FDinkMannerMaths::CatchSeconds);
	Phase = FMath::Fmod(Phase + CyclesPerSecond * Advance, 12.f); // whole cycles of clips holding 1, 2, 3 or 4
	IdleTime += Dt;
	Frame.Legs.Style = Style;
	// Like the stride, the uneven pair of steps is a walk's: at a run's 3.5 m cycle it pushed a foot 6 cm past the leg's reach.
	Frame.Legs.Style.Uneven = Uneven;
	Frame.Legs.StrideScale = ShownReach;
	Frame.Legs.StepCycleCm = BlendedStride;
	const bool bFallReady = Fall.IsValid();
	const float RiseRate = Slots[0].bJump ? 7.f : 9.f;
	AirAlpha = bFallReady ? FMath::FInterpConstantTo(AirAlpha, bAirborne ? 1.f : 0.f, Dt, bAirborne ? RiseRate : 7.f) : 0.f;
	FallTime = AirAlpha > 0.f ? FallTime + Dt : 0.f;
	// The falling loop already raises both arms and tucks the feet. Under a real jump
	// use a relaxed base instead, so the jump supplies that motion only once. Retain
	// extension through contact, releasing to free fall if he clears a ledge.
	float ContactPhase = Phase;
	if (bAirborne)
	{
		const FSlot& Hop = Slots[0].bJump ? Slots[0] : Slots[1];
		const float Extend = FMath::Lerp(.82f, .96f, FMath::SmoothStep(.55f, .95f, Hop.Flight));
		DescentReach = Hop.bJump ? Hop.Fade * Extend * (1.f - FMath::SmoothStep(1.f, 1.4f, Hop.Flight)) : 0.f;
		// Sample the expected touchdown pose. As the clock advances, the
		// time to contact shrinks, keeping the lead leg out in front.
		ApproachStride = 0.f;
		if (Hop.bJump && Hop.SecondsToFloor >= 0.f && Hop.SecondsToFloor < .14f)
		{
			ContactPhase += CyclesPerSecond * Hop.SecondsToFloor;
			const float Reach = 1.f - FMath::SmoothStep(.01f, .14f, Hop.SecondsToFloor);
			ApproachStride = .45f * FMath::SmoothStep(100.f, 550.f, Speed) * Reach * DescentReach;
		}
	}
	else if (AirAlpha <= 0.f) DescentReach = ApproachStride = 0.f;
	const float Air = FMath::Lerp(AirAlpha, FMath::SmoothStep(0.f, 1.f, AirAlpha), .45f);
	const float Ground = 1.f - Air + Air * ApproachStride;
	const float Reach = Air * (DescentReach - ApproachStride);
	auto Add = [this](const FDinkBodyClip& Clip, float Time, float Weight)
	{
		if (Weight > .0005f) Frame.Base.Add({Clip.Sequence, Time, Weight});
	};
	auto AddPair = [&](const FDinkBodyClipPair& Pair, float Cycle, float Weight, bool bPhase)
	{
		// bPhase: Cycle counts gait cycles (phase-locked across clips); else seconds, wrapped.
		const bool bSame = Pair.Timid.Sequence == Pair.Confident.Sequence;
		Add(Pair.Timid, bPhase ? Pair.Timid.TimeAtPhase(Cycle) : FMath::Fmod(Cycle, Pair.Timid.Duration), bSame ? Weight : Weight * (1.f - C));
		if (!bSame) Add(Pair.Confident, bPhase ? Pair.Confident.TimeAtPhase(Cycle) : FMath::Fmod(Cycle, Pair.Confident.Duration), Weight * C);
	};
	AddPair(Idle, IdleTime, IdleWeight * Ground + Reach, false);
	for (int32 i = 0; i < Gaits.Num(); ++i) AddPair(Gaits[i], ContactPhase, Weights[i] * Ground, true);
	if (bFallReady) AddPair(Fall, FallTime, Air * (1.f - DescentReach), false);

	float ActionShare = 0.f, ArmShare = 0.f, PostureKeep = 1.f;
	for (FSlot& S : Slots)
	{
		if (!S.bActive) continue;
		S.Time += Dt * (Speed > 40.f ? S.RushRate : 1.f);
		if (S.bFading) S.Fade = FMath::Max(0.f, S.Fade - Dt / S.FadeSeconds);
		const float Length = S.Clips.Length();
		if (S.bHold) S.Time = FMath::Min(S.Time, Length - .001f); // waits on its last frame until replaced or stopped
		if (S.Time >= Length || S.Fade <= 0.f) { S = FSlot(); continue; }
		const float In = FMath::SmoothStep(0.f, 1.f, S.Time / S.BlendIn);
		const float Out = S.bHold ? 1.f : FMath::SmoothStep(0.f, 1.f, (Length - S.Time) / S.BlendOut);
		FDinkBodyActionFrame A;
		A.Timid = {S.Clips.Timid.Sequence, FMath::Min(S.Time, S.Clips.Timid.Duration), 1.f - C};
		A.Confident = {S.Clips.Confident.Sequence, FMath::Min(S.Time, S.Clips.Confident.Duration), C};
		A.Weight = FMath::Min(In, Out) * S.Scale * S.Fade;
		if (S.bJump)
		{
			// Sample both performances at corresponding phases. The natural jump drives
			// the motion, with a little of the novice's loose balance in his first hops.
			const float ClipPhase = .035f + .74f * FMath::Min(.81f, S.Flight);
			A.Timid.Time = S.Clips.Timid.Duration * ClipPhase;
			A.Confident.Time = S.Clips.Confident.Duration * ClipPhase;
			A.Timid.Weight = .16f * (1.f - C);
			A.Confident.Weight = 1.f - A.Timid.Weight;
			// The feet push off before the hands rise. Preserve the lead knee in a running leap.
			A.PelvisTravel = .25f;
			// The legs extend before contact, while the torso and hands stay forward into
			// the catch. Do not pass through an upright idle frame between the two clips.
			const float Extend = FMath::SmoothStep(.52f, .98f, S.Flight);
			const float Upper = 1.f - FMath::Lerp(.68f, .45f, MoveAlpha) * Extend;
			A.Weight *= FMath::Lerp(.71f, .84f, MoveAlpha) * Upper * (1.f - FMath::SmoothStep(1.f, 1.38f, S.Flight));
			A.LowerBodyWeight = (1.f - Extend) / Upper;
			A.ArmWeight = .86f * FMath::SmoothStep(0.f, .145f, S.Time) / FMath::Max(.001f, In);
			A.ArmWeight = FMath::Min(1.f, A.ArmWeight);
		}
		if (S.bBalance)
		{
			// Reach to catch balance first. Let the arms pick up the cadence before the
			// back straightens. At rest retain the authored recovery steps and look down.
			const float Progress = S.Time / Length;
			const float Recover = FMath::SmoothStep(.29f, .69f, Progress);
			A.ArmWeight = FMath::Lerp(.9f, .26f, Recover * MoveAlpha);
			A.Weight *= 1.f - MoveAlpha * .70f * FMath::SmoothStep(.42f, .85f, Progress);
		}
		if (S.bLand)
		{
			const float Resume = MoveAlpha * FMath::SmoothStep(.09f, .40f, S.Time);
			A.ArmWeight = FMath::Lerp(.70f, .22f, Resume);
			A.Weight *= 1.f - .85f * Resume;
		}
		if (!S.bJump) A.LowerBodyWeight = S.bFullBody ? 1.f : 1.f - MoveAlpha;
		if (A.Weight > .0005f) Frame.Actions.Add(A);
		ActionShare = FMath::Max(ActionShare, A.Weight);
		ArmShare = FMath::Max(ArmShare, A.Weight * A.ArmWeight);
		float Share = S.PostureShare;
		if (const FDinkBodyClip& Clip = S.Clips.Timid; Clip.PostureOnS > Clip.PostureOffS)
			Share *= 1.f - FMath::SmoothStep(Clip.PostureOffS, Clip.PostureOffS + .15f, S.Time) * (1.f - FMath::SmoothStep(Clip.PostureOnS - .25f, Clip.PostureOnS, S.Time));
		PostureKeep = FMath::Min(PostureKeep, FMath::Lerp(1.f, Share, A.Weight));
	}
	if (!Slots[0].bActive) ActionName = NAME_None;
	Frame.Manner = FDinkBodyMannerFrame();
	if (bMannerisms)
	{
		FDinkBodyMannerFrame& M = Frame.Manner;
		M.PostureTimid = PostureTimid.Sequence;
		M.PostureConfident = PostureConfident.Sequence;
		M.RunArms = RunArms.Sequence;
		M.Confidence = C;
		M.PostureWeight = PostureKeep * MannerScale;
		M.Phase = ContactPhase;
		// Use the pose actually being drawn, including the ease into and out of a stop.
		M.MoveAlpha = (1.f - IdleWeight) * Ground;
		M.RunAlpha = Weights.Num() > 1 ? Weights.Last() / FMath::Max(1.f - IdleWeight, .001f) : 0.f;
		M.Free = (1.f - ActionShare) * Ground * MannerScale;
		M.FreeArms = (1.f - ArmShare) * Ground * MannerScale;
		// Breath speeds up with exertion and settles slowly after running. Use elapsed time,
		// independent of the foot cycle, so freezing the walk never freezes the upper body.
		const float Demand = FMath::Clamp(Speed / 600.f, 0.f, 1.f);
		Effort = FMath::Lerp(Effort, Demand, 1.f - FMath::Exp(-Dt * (Demand > Effort ? 1.6f : .48f)));
		BreathPhase = FMath::Fmod(BreathPhase + Dt * (1.51f + 1.31f * Effort), 2.f * UE_PI);
		M.Breath = (FMath::Sin(BreathPhase) - .14f * FMath::Sin(2.f * BreathPhase)) * (1.f + .38f * Effort);
		M.Shift = IdleWeight * FMath::Sin(.84f * IdleTime + .3f * FMath::Sin(1.29f * IdleTime));
		// Brief looks with rests between them. Avoid a continuous clockwork pan.
		const float T = FMath::Fmod(IdleTime, 14.7f);
		auto Glance = [T](float Start, float Hold)
		{
			return FMath::SmoothStep(Start, Start + .42f, T) * (1.f - FMath::SmoothStep(Start + Hold, Start + Hold + .64f, T));
		};
		M.Glance = IdleWeight * (13.f * Glance(2.1f, 1.f) - 9.f * Glance(8.4f, .75f));
		M.Gait = (1.f - C) * (1.f - ActionShare) * MannerScale;
		if (M.Gait * M.MoveAlpha > .001f) M.ArmRest = {Idle.Timid.Sequence, FMath::Fmod(IdleTime, Idle.Timid.Duration), 1.f};
	}
	{
		// W gives way to the action clips and the run (SetArmFade): their own arm carriage stays clear of the belly.
		float ActionWeight = 0.f;
		for (const FDinkBodyActionFrame& A : Frame.Actions) ActionWeight = FMath::Max(ActionWeight, A.Weight);
		float Total = 0.f;
		for (const FDinkBodyLayer& Layer : Frame.Base) Total += Layer.Weight;
		float Run = 0.f;
		for (int32 i = 1; i < Gaits.Num(); ++i) Run += Weights[i] * Ground; // Gaits are sorted by speed: [0] is the walk
		LastArmScale = ArmPostureScale(ActionWeight, Total > KINDA_SMALL_NUMBER ? Run / Total : 0.f, ArmFade);
		Frame.Posture.W *= LastArmScale;
	}
	UpdateLegInput(Dt);
	if (bMannerisms)
	{
		const float Facing = YawOf(Frame.Legs.ComponentToWorld.GetRotation().RotateVector(FVector::YAxisVector));
		const float Change = FMath::FindDeltaAngleDegrees(LastFacing, Facing);
		if (Frame.Legs.bTeleport || FMath::Abs(Change) > 75.f) TurnLead = HipTrail = 0.f;
		else if (Dt > SMALL_NUMBER)
		{
			const float Target = FMath::Clamp(Change * .055f / Dt, -14.f, 14.f);
			TurnLead = FMath::Lerp(TurnLead, Target, 1.f - FMath::Exp(-Dt * 14.f));
			const float Trail = FMath::Clamp(Change * .026f / Dt, -13.f, 13.f);
			HipTrail = FMath::Lerp(HipTrail, Trail, 1.f - FMath::Exp(-Dt * 20.f));
		}
		LastFacing = Facing;
		Frame.Manner.Turn = TurnLead;
		Frame.Manner.HipTrail = HipTrail * Frame.Manner.MoveAlpha * Frame.Manner.Free;
		// Hands trail the accelerating trunk and swing past the hips during braking.
		// Reset on discontinuities rather than carrying a stop impulse across a warp.
		if (Frame.Legs.bTeleport || bAirborne || ActionShare > .5f)
		{
			TrailingSpeed = Speed;
			BrakeLoad = 0.f;
		}
		TrailingSpeed = FMath::Lerp(TrailingSpeed, Speed, 1.f - FMath::Exp(-Dt / .13f));
		Frame.Manner.ArmLag = FMath::Clamp((TrailingSpeed - Speed) * .032f, -5.f, 8.f);
		// Absorb the last step with the knees, then stand back up. A gradual
		// change down to a walk produces much less load than a sudden stop.
		const float Brake = FMath::SmoothStep(32.f, 245.f, TrailingSpeed - Speed);
		const float Pivot = .55f * FMath::Abs(Frame.Manner.HipTrail) / 13.f;
		const float Load = bAirborne || ActionShare > .5f ? 0.f : FMath::Max(Brake, Pivot) * Frame.Manner.Free;
		BrakeLoad = FMath::Lerp(BrakeLoad, Load, 1.f - FMath::Exp(-Dt * (Load > BrakeLoad ? 28.f : 10.f)));
		Frame.Legs.BrakeDip = 3.4f * BrakeLoad;
	}
	PublishFrame();
}

float UDinkBodyAnimInstance::ArmPostureScale(float ActionWeight, float RunShare, FVector2f Fade)
{
	return (1.f - FMath::Clamp(Fade.X, 0.f, 1.f) * FMath::Clamp(ActionWeight, 0.f, 1.f)) *
		(1.f - FMath::Clamp(Fade.Y, 0.f, 1.f) * FMath::Clamp(RunShare, 0.f, 1.f));
}

void UDinkBodyAnimInstance::PublishFrame()
{
	// The engine copies the instance into its proxy (FDinkBodyAnimProxy::PreUpdate) BEFORE NativeUpdateAnimation runs
	// (UAnimInstance::UpdateAnimation), so without this the pose of every frame would be built from the previous
	// frame's speed, clips and, for the leg layer, the previous frame's component transform: pinned feet would be put a
	// frame of travel away from where they stand. The parallel update and evaluation start after this returns.
	GetProxyOnGameThread<FDinkBodyAnimProxy>().Frame = Frame;
}

FDinkFootPlant& UDinkBodyAnimInstance::OnFootPlant()
{
	static FDinkFootPlant Event;
	return Event;
}

void UDinkBodyAnimInstance::UpdateLegInput(float Dt)
{
	FDinkLegInput& L = Frame.Legs;
	USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	UWorld* World = Mesh ? Mesh->GetWorld() : nullptr;
	L.bEnabled = CVarDinkLegs.GetValueOnGameThread() != 0 && Mesh != nullptr && World != nullptr && Dt > 0.f;
	L.BrakeDip = 0.f;
	Frame.Look = FDinkLookInput();
	if (!Mesh) return;
	const FTransform C2W = Mesh->GetComponentTransform();
	const FVector Location = C2W.GetLocation();
	L.bTeleport = !bLegsReady || FVector::DistSquared(Location, LastComponentLocation) > FMath::Square(150.);
	L.Velocity = !L.bTeleport && Dt > 0.f ? (Location - LastComponentLocation) / Dt : FVector::ZeroVector;
	LastComponentLocation = Location;
	bLegsReady = true;
	L.ComponentToWorld = C2W;
	L.DeltaTime = Dt;
	L.MoveAlpha = MoveAlpha;
	L.bStanding = Speed < 15.f;
	L.bAirborne = bAirborne || AirAlpha > .5f;
	// A landing sinks the hips into the knees for a moment, scaled by the impact speed (the Land clip carries the
	// standing crouch; moving, the legs keep running and only this absorbs it).
	if (L.bTeleport)
	{
		AirTime = LandAmplitude = 0.f;
		bWasAirborne = false;
	}
	if (bAirborne)
	{
		AirTime += Dt;
		LandAmplitude = 0.f;
	}
	if (bWasAirborne && !bAirborne)
	{
		// A short hard drop and a held hop can have the same air time. Prefer the actual
		// impact. Scripted bodies without a movement component retain their duration estimate.
		const float Load = PendingImpact >= 0.f ? PendingImpact : FMath::Clamp((AirTime - .2f) / .6f, 0.f, 1.f);
		LandAmplitude = Load * 8.f * FMath::Lerp(.35f, 1.f, MoveAlpha) * FMath::Lerp(1.2f, .85f, Confidence);
		LandTime = 0.f;
	}
	if (!bAirborne) { AirTime = 0.f; PendingImpact = -1.f; }
	bWasAirborne = bAirborne;
	LandTime += Dt;
	// Ease into the bottom of the crouch with zero velocity, then settle without a sudden reversal.
	const float Release = FMath::Max(0.f, LandTime - .075f) / .085f;
	L.LandingDip = LandAmplitude * FMath::SmoothStep(0.f, .075f, LandTime) * (1.f + Release) * FMath::Exp(-Release);
	// The visible ground under each foot, where it was drawn last frame.
	// Off screen or hidden, nobody sees the feet: keep the last ground and spend no traces.
	const bool bSeen = Mesh->WasRecentlyRendered(.25f) && !(Mesh->GetOwner() && Mesh->GetOwner()->IsHidden());
	const bool bGround = L.bEnabled && !L.bAirborne && CVarDinkGroundAdapt.GetValueOnGameThread() != 0;
	for (int32 S = 0; S < 2; ++S)
	{
		if (!bGround) Support[S] = FDinkFootSupport();
		else if (bSeen || L.bTeleport)
		{
			const FVector At = LegTelemetry.bValid && !L.bTeleport ? LegTelemetry.FootWorld[S] : C2W.TransformPosition(FVector(S == 0 ? 12.f : -12.f, 0.f, 0.f));
			float Z = 0.f;
			FVector N = FVector::UpVector;
			const bool bHit = FDinkFootGround::Trace(World, At, float(Location.Z), Mesh->GetOwner(), Z, N) && FMath::Abs(Z - Location.Z) < 30.f;
			Support[S].Update(bHit, Z - float(Location.Z), N, Dt, L.bTeleport);
		}
		L.bGround[S] = Support[S].bActive;
		L.GroundOffset[S] = Support[S].Offset;
		L.GroundNormal[S] = C2W.InverseTransformVectorNoScale(Support[S].Normal);
	}
	// The head turns towards whatever the owner asked to be looked at.
	if (L.bEnabled && LookWeight > .001f && CVarDinkLookAt.GetValueOnGameThread() != 0)
	{
		Frame.Look.Target = C2W.InverseTransformPosition(LookWorld);
		Frame.Look.Weight = LookWeight;
	}
}

void FDinkBodyAnimProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	if (const UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(InAnimInstance)) Frame = Body->Frame;
}

namespace
{
	void Sample(const FDinkBodyLayer& Layer, FPoseContext& Context, FCompactPose& Pose)
	{
		Pose.SetBoneContainer(&Context.Pose.GetBoneContainer());
		FBlendedCurve Curve;
		Curve.InitFrom(Context.Curve);
		UE::Anim::FStackAttributeContainer Attributes;
		FAnimationPoseData Data(Pose, Curve, Attributes);
		Layer.Sequence->GetAnimationPose(Data, FAnimExtractContext(double(Layer.Time), false));
	}
}

void FDinkBodyAnimProxy::BuildAdditives(FPoseContext& Output)
{
	const FDinkBodyMannerFrame& M = Frame.Manner;
	const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
	Additives.Reset();
	CachedTimid = M.PostureTimid; CachedConfident = M.PostureConfident; CachedRunArms = M.RunArms;
	AdditiveSerial = Bones.GetSerialNumber();
	if (!M.IsActive()) return;
	FCompactPose Timid, Confident, Wings;
	Sample({M.PostureTimid, 0.f, 1.f}, Output, Timid);
	Sample({M.PostureConfident, 0.f, 1.f}, Output, Confident);
	if (M.RunArms) Sample({M.RunArms, 0.f, 1.f}, Output, Wings);
	const int32 NumBones = Output.Pose.GetNumBones();
	// Bone 0 is the root: the capsule owns it.
	for (FCompactPoseBoneIndex Bone(1); Bone.GetInt() < NumBones; ++Bone)
	{
		// The clip's rotation away from the reference pose, in the bone's own frame.
		const FQuat Reference = Bones.GetRefPoseTransform(Bone).GetRotation().Inverse();
		FAdditive A{Bone.GetInt(), (Reference * Timid[Bone].GetRotation()).GetNormalized(), (Reference * Confident[Bone].GetRotation()).GetNormalized(),
			M.RunArms ? (Reference * Wings[Bone].GetRotation()).GetNormalized() : FQuat::Identity};
		// The source pose cumulatively bends the spine, neck and head by 44 degrees.
		// Preserve the difference in bearing without folding the neck or double-twisting
		// the shoulders, elbows and wrists on top of a motion-captured arm swing.
		const FString Name = Bones.GetReferenceSkeleton().GetBoneName(Bones.MakeMeshPoseIndex(Bone).GetInt()).ToString();
		const bool bHead = Name == TEXT("head") || Name.StartsWith(TEXT("neck_"));
		const bool bArm = Name.StartsWith(TEXT("upperarm")) || Name.StartsWith(TEXT("lowerarm")) || Name.StartsWith(TEXT("hand_"));
		const float Share = bHead ? .08f : bArm ? .08f : Name.StartsWith(TEXT("clavicle_")) ? .22f : Name.StartsWith(TEXT("spine_")) ? .27f : 1.f;
		A.Timid = FQuat::Slerp(FQuat::Identity, A.Timid, Share);
		A.Confident = FQuat::Slerp(FQuat::Identity, A.Confident, Share);
		A.RunArms = FQuat::Slerp(FQuat::Identity, A.RunArms, bHead ? .20f : .08f);
		const double Smallest = FMath::DegreesToRadians(.05);
		if (A.Timid.GetAngle() > Smallest || A.Confident.GetAngle() > Smallest || A.RunArms.GetAngle() > Smallest) Additives.Add(A);
	}
}

bool FDinkBodyAnimProxy::Evaluate(FPoseContext& Output)
{
	float Total = 0.f;
	for (const FDinkBodyLayer& Layer : Frame.Base) if (Layer.Sequence) Total += Layer.Weight;
	if (Total <= KINDA_SMALL_NUMBER)
	{
		Output.ResetToRefPose();
		return true;
	}
	FCompactPose& Out = Output.Pose;
	const int32 NumBones = Out.GetNumBones();
	bool bFirst = true;
	for (const FDinkBodyLayer& Layer : Frame.Base)
	{
		if (!Layer.Sequence) continue;
		FCompactPose Pose;
		Sample(Layer, Output, Pose);
		const ScalarRegister W(Layer.Weight / Total);
		for (FCompactPoseBoneIndex Bone(0); Bone.GetInt() < NumBones; ++Bone)
		{
			if (bFirst) Out[Bone] = Pose[Bone] * W;
			else Out[Bone].AccumulateWithShortestRotation(Pose[Bone], W);
		}
		bFirst = false;
	}
	for (FCompactPoseBoneIndex Bone(0); Bone.GetInt() < NumBones; ++Bone) Out[Bone].NormalizeRotation();

	const FBoneContainer& Bones = Out.GetBoneContainer();
	if (!bMaskReady || MaskSerial != Bones.GetSerialNumber() || LowerBody.Num() != NumBones)
	{
		LowerBody.Init(false, NumBones);
		LeanBones.Reset();
		ArmBonesL.Reset(); ArmBonesR.Reset();
		ChestBone = HeadBone = ClavicleL = ClavicleR = UpperArmL = UpperArmR = INDEX_NONE;
		PelvisBone = NeckBone = Spine3Bone = INDEX_NONE;
		Wrist[0] = Wrist[1] = Elbow[0] = Elbow[1] = INDEX_NONE;
		for (int32 S = 0; S < 2; ++S) { Thigh[S] = Calf[S] = Foot[S] = INDEX_NONE; GripBones[S].Reset(); CarryBones[S].Reset(); CurlSource[S] = nullptr; }
		const FReferenceSkeleton& Reference = Bones.GetReferenceSkeleton();
		for (FCompactPoseBoneIndex Bone(0); Bone.GetInt() < NumBones; ++Bone)
		{
			const FString Name = Reference.GetBoneName(Bones.MakeMeshPoseIndex(Bone).GetInt()).ToString();
			LowerBody[Bone.GetInt()] = Name == TEXT("root") || Name == TEXT("pelvis") || Name.StartsWith(TEXT("thigh")) ||
				Name.StartsWith(TEXT("calf")) || Name.StartsWith(TEXT("foot")) || Name.StartsWith(TEXT("ball")) || Name.StartsWith(TEXT("ik_foot"));
			if (Name == TEXT("spine_01") || Name == TEXT("spine_03")) LeanBones.Add(Bone.GetInt());
			if (Name == TEXT("spine_04")) ChestBone = Bone.GetInt();
			if (Name == TEXT("head"))
			{
				HeadBone = Bone.GetInt();
				FTransform Ref = FTransform::Identity;
				for (FCompactPoseBoneIndex B = Bone; B.GetInt() != INDEX_NONE; B = Out.GetParentBoneIndex(B))
					Ref = Ref * Bones.GetRefPoseTransform(B);
				HeadForward = Ref.GetRotation().UnrotateVector(FVector::YAxisVector);
			}
			if (Name == TEXT("lowerarm_l")) Elbow[0] = Bone.GetInt();
			if (Name == TEXT("lowerarm_r")) Elbow[1] = Bone.GetInt();
			if (Name == TEXT("hand_l")) Wrist[0] = Bone.GetInt();
			if (Name == TEXT("hand_r")) Wrist[1] = Bone.GetInt();
			if (Name == TEXT("clavicle_l")) ClavicleL = Bone.GetInt();
			if (Name == TEXT("clavicle_r")) ClavicleR = Bone.GetInt();
			if (Name == TEXT("upperarm_l")) UpperArmL = Bone.GetInt();
			if (Name == TEXT("upperarm_r")) UpperArmR = Bone.GetInt();
			if (Name == TEXT("upperarm_l") || Name == TEXT("lowerarm_l") || Name == TEXT("hand_l")) ArmBonesL.Add(Bone.GetInt());
			if (Name == TEXT("upperarm_r") || Name == TEXT("lowerarm_r") || Name == TEXT("hand_r")) ArmBonesR.Add(Bone.GetInt());
			if (Name == TEXT("pelvis")) PelvisBone = Bone.GetInt();
			if (Name == TEXT("neck_01")) NeckBone = Bone.GetInt();
			if (Name == TEXT("spine_03")) Spine3Bone = Bone.GetInt();
			// The arm of a side: upper arm, forearm, hand and the twist bones along them.
			for (int32 S = 0; S < 2; ++S)
			{
				const TCHAR* Side = S == 0 ? TEXT("_l") : TEXT("_r");
				if (Name.EndsWith(Side) && (Name.StartsWith(TEXT("upperarm")) || Name.StartsWith(TEXT("lowerarm")) || Name.StartsWith(TEXT("hand_")))) CarryBones[S].Add(Bone.GetInt());
			}
			// The finger bones of a hand: thumb, index, middle, ring and pinky joints anywhere below hand_l / hand_r.
			if (Name.StartsWith(TEXT("thumb_")) || Name.StartsWith(TEXT("index_")) || Name.StartsWith(TEXT("middle_")) || Name.StartsWith(TEXT("ring_")) || Name.StartsWith(TEXT("pinky_")))
			{
				for (FCompactPoseBoneIndex P = Out.GetParentBoneIndex(Bone); P.GetInt() != INDEX_NONE; P = Out.GetParentBoneIndex(P))
				{
					const FName Parent = Reference.GetBoneName(Bones.MakeMeshPoseIndex(P).GetInt());
					if (Parent == GripHandNames[0]) { GripBones[0].Add(Bone.GetInt()); break; }
					if (Parent == GripHandNames[1]) { GripBones[1].Add(Bone.GetInt()); break; }
				}
			}
			for (int32 S = 0; S < 2; ++S)
			{
				const TCHAR* Side = S == 0 ? TEXT("_l") : TEXT("_r");
				if (Name == FString(TEXT("thigh")) + Side) Thigh[S] = Bone.GetInt();
				if (Name == FString(TEXT("calf")) + Side) Calf[S] = Bone.GetInt();
				if (Name == FString(TEXT("foot")) + Side) Foot[S] = Bone.GetInt();
			}
		}
		// The leg layer needs pelvis -> thigh -> calf -> foot as direct parents; any other rig keeps the clips as they are.
		for (int32 S = 0; S < 2; ++S)
		{
			const bool bChain = PelvisBone != INDEX_NONE && Thigh[S] != INDEX_NONE && Calf[S] != INDEX_NONE && Foot[S] != INDEX_NONE &&
				Out.GetParentBoneIndex(FCompactPoseBoneIndex(Thigh[S])).GetInt() == PelvisBone &&
				Out.GetParentBoneIndex(FCompactPoseBoneIndex(Calf[S])).GetInt() == Thigh[S] &&
				Out.GetParentBoneIndex(FCompactPoseBoneIndex(Foot[S])).GetInt() == Calf[S];
			if (!bChain) { PelvisBone = INDEX_NONE; break; }
			// Planted height of the ankle: the reference pose stands on the ground.
			FTransform Ref = FTransform::Identity;
			for (FCompactPoseBoneIndex B(Foot[S]); B.GetInt() != INDEX_NONE; B = Out.GetParentBoneIndex(B)) Ref = Ref * Bones.GetRefPoseTransform(B);
			PlantedFootZ[S] = float(Ref.GetLocation().Z);
			// The foot's own axis that points forward when it stands in the reference pose: its yaw on the ground.
			FootForward[S] = Ref.GetRotation().UnrotateVector(FVector::YAxisVector);
		}
		PelvisRefZ = 0.f;
		if (PelvisBone != INDEX_NONE)
		{
			FTransform Ref = FTransform::Identity;
			for (FCompactPoseBoneIndex B(PelvisBone); B.GetInt() != INDEX_NONE; B = Out.GetParentBoneIndex(B)) Ref = Ref * Bones.GetRefPoseTransform(B);
			PelvisRefZ = float(Ref.GetLocation().Z);
		}
		// The pins are world space and per side: a level-of-detail switch keeps them; only the pose's velocities restart.
		bPrevDesired = false;
		MaskSerial = Bones.GetSerialNumber();
		bMaskReady = true;
	}
	// Slots are newest first. Lay the fading pose underneath the incoming action.
	for (int32 I = Frame.Actions.Num() - 1; I >= 0; --I)
	{
		const FDinkBodyActionFrame& Action = Frame.Actions[I];
		if (!Action.Timid.Sequence || !Action.Confident.Sequence) continue;
		FCompactPose Timid, Confident;
		const bool bBoth = Action.Timid.Sequence != Action.Confident.Sequence && Action.Timid.Weight > .001f && Action.Confident.Weight > .001f;
		Sample(Action.Timid.Weight >= Action.Confident.Weight || bBoth ? Action.Timid : Action.Confident, Output, Timid);
		if (bBoth) Sample(Action.Confident, Output, Confident);
		for (FCompactPoseBoneIndex Bone(0); Bone.GetInt() < NumBones; ++Bone)
		{
			float W = Action.Weight * (LowerBody[Bone.GetInt()] ? Action.LowerBodyWeight : 1.f);
			if (Action.ArmWeight < 1.f && (CarryBones[0].Contains(Bone.GetInt()) || CarryBones[1].Contains(Bone.GetInt()) ||
				Bone.GetInt() == ClavicleL || Bone.GetInt() == ClavicleR)) W *= Action.ArmWeight;
			if (W <= .0005f) continue;
			FTransform Pose = Timid[Bone];
			if (bBoth) { Pose.Blend(Timid[Bone], Confident[Bone], Action.Confident.Weight); }
			if (Bone.GetInt() == PelvisBone && Action.PelvisTravel < 1.f)
			{
				FVector Hip = Pose.GetTranslation();
				Hip.Z = FMath::Lerp(Out[Bone].GetTranslation().Z, Hip.Z, Action.PelvisTravel);
				Pose.SetTranslation(Hip);
			}
			FTransform Base = Out[Bone];
			Out[Bone].Blend(Base, Pose, W);
		}
	}
	// A hand that holds a weapon stays closed round its grip whatever the body plays (AN-05): its finger bones take the
	// grip pose. While no action plays, that arm takes the pose too and carries the weapon on guard; an action has its
	// own arm and wrist for as long as it is blended in. The other arm is left to the clips.
	float NoAction = 1.f;
	for (const FDinkBodyActionFrame& Action : Frame.Actions)
		if (Action.Timid.Sequence && Action.Confident.Sequence) NoAction = FMath::Min(NoAction, 1.f - FMath::Clamp(Action.Weight, 0.f, 1.f));
	for (int32 S = 0; S < 2; ++S)
	{
		const FDinkBodyLayer& Grip = Frame.Grip[S];
		if (!Grip.Sequence || GripBones[S].IsEmpty()) continue;
		// Relax the open fingers into a loose curl as pace increases. A free hand
		// never takes the carry pose, and authored actions retain their own fingers.
		const float Curl = Frame.Manner.Free * Frame.Manner.MoveAlpha * FMath::Lerp(.18f, .52f, Frame.Manner.RunAlpha);
		if (Grip.Weight <= .0005f && Curl <= .0005f) continue;
		FCompactPose Closed;
		const float Hold = FMath::Min(Grip.Weight, 1.f), Carry = Hold * NoAction * FMath::Clamp(Frame.Carry, 0.f, 1.f);
		const bool bRefresh = CurlSource[S] != Grip.Sequence;
		if (bRefresh || Carry > .0005f || Hold > .0005f) Sample(Grip, Output, Closed);
		if (bRefresh)
		{
			CurlSource[S] = Grip.Sequence;
			CurlPose[S].Reset();
			for (const int32 Index : GripBones[S]) CurlPose[S].Add(Closed[FCompactPoseBoneIndex(Index)].GetRotation());
		}
		for (int32 I = 0; I < GripBones[S].Num(); ++I)
		{
			const FCompactPoseBoneIndex Bone(GripBones[S][I]);
			if (Curl > .0005f) Out[Bone].SetRotation(FQuat::Slerp(Out[Bone].GetRotation(), CurlPose[S][I], Curl));
			if (Hold > .0005f)
			{
				const FTransform Open = Out[Bone];
				Out[Bone].Blend(Open, Closed[Bone], Hold);
			}
		}
		if (Carry > .0005f)
		{
			for (const int32 Index : CarryBones[S])
			{
				const FCompactPoseBoneIndex Bone(Index);
				const FTransform Hanging = Out[Bone];
				Out[Bone].Blend(Hanging, Closed[Bone], Carry);
			}
		}
	}
	// The pose never carries the clip's travel: the capsule owns where the character is.
	if (NumBones > 0) Out[FCompactPoseBoneIndex(0)] = Bones.GetRefPoseTransform(FCompactPoseBoneIndex(0));
	auto Tilt = [](const FVector& From, float ForwardDeg, float SideDeg, const FVector& Forward, const FVector& Side)
	{
		const FVector To = (From + Forward * FMath::Tan(FMath::DegreesToRadians(ForwardDeg)) + Side * FMath::Tan(FMath::DegreesToRadians(SideDeg))).GetSafeNormal();
		return FQuat::FindBetweenNormals(From, To);
	};
	// The hero's mannerism layer (see FDinkBodyMannerFrame).
	FVector2f Lean = Frame.Lean;
	if (const FDinkBodyMannerFrame& M = Frame.Manner; M.IsActive())
	{
		if (CachedTimid != M.PostureTimid || CachedConfident != M.PostureConfident || CachedRunArms != M.RunArms || AdditiveSerial != Bones.GetSerialNumber())
			BuildAdditives(Output);
		const float GaitShown = M.Gait * M.MoveAlpha;
		// Retain a little left/right asymmetry. A hand on a grip stays in the carry pose.
		if (GaitShown > .001f && M.ArmRest.Sequence)
		{
			const FVector2f Damping = FDinkMannerMaths::ArmSwingDamping(M.Gait, M.MoveAlpha, M.RunAlpha);
			FCompactPose Rest;
			Sample(M.ArmRest, Output, Rest);
			for (const int32 Index : ArmBonesL)
			{
				FCompactPoseBoneIndex B(Index);
				Out[B].SetRotation(FQuat::Slerp(Out[B].GetRotation(), Rest[B].GetRotation(), Damping.X * (1.f - Frame.Grip[0].Weight)));
			}
			for (const int32 Index : ArmBonesR)
			{
				FCompactPoseBoneIndex B(Index);
				Out[B].SetRotation(FQuat::Slerp(Out[B].GetRotation(), Rest[B].GetRotation(), Damping.Y * (1.f - Frame.Grip[1].Weight)));
			}
		}
		const float Wings = M.Gait * M.MoveAlpha * M.RunAlpha;
		for (const FAdditive& A : Additives)
		{
			FTransform& Bone = Out[FCompactPoseBoneIndex(A.Bone)];
			FQuat Delta = FQuat::Slerp(FQuat::Identity, FQuat::Slerp(A.Timid, A.Confident, M.Confidence), M.PostureWeight);
			if (Wings > .001f) Delta = Delta * FQuat::Slerp(FQuat::Identity, A.RunArms, Wings);
			Bone.SetRotation((Bone.GetRotation() * Delta).GetNormalized());
		}
		if (GaitShown > .001f)
		{
			// The trunk rocks over each step, unevenly; the head rolls against it and nods at a run.
			const float Roll = FDinkMannerMaths::GaitRoll(M.Phase, M.Gait, M.MoveAlpha, M.RunAlpha);
			Lean.Y += .95f * Roll;
			const float A = 2.f * UE_PI * M.Phase;
			RotateInMeshSpace(Out, HeadBone, FQuat(FVector::YAxisVector, FMath::DegreesToRadians(-.5f * Roll + 1.8f * Wings * FMath::Sin(A + .9f))) *
				FQuat(FVector::XAxisVector, FMath::DegreesToRadians(1.6f * Wings * FMath::Cos(2.f * A))));
		}
	}
	if (!Frame.Posture.IsNearlyZero3(.01f) || FMath::Abs(Frame.Posture.W) > .01f)
	{
		// The upper arms come in towards the body (a narrower carriage than the captured mannequin's).
		RotateInMeshSpace(Out, UpperArmL, Tilt(-FVector::UpVector, Frame.Posture.W, 0.f, -FVector::XAxisVector, FVector::YAxisVector));
		RotateInMeshSpace(Out, UpperArmR, Tilt(-FVector::UpVector, Frame.Posture.W, 0.f, FVector::XAxisVector, FVector::YAxisVector));
		// Chest rounds forward; the head then drops a little further; each shoulder comes forward.
		RotateInMeshSpace(Out, ChestBone, Tilt(FVector::UpVector, Frame.Posture.X, 0.f, FVector::YAxisVector, FVector::XAxisVector));
		RotateInMeshSpace(Out, HeadBone, Tilt(FVector::YAxisVector, Frame.Posture.Y, 0.f, -FVector::UpVector, FVector::XAxisVector));
		RotateInMeshSpace(Out, ClavicleL, Tilt(FVector::XAxisVector, Frame.Posture.Z, 0.f, FVector::YAxisVector, FVector::UpVector));
		RotateInMeshSpace(Out, ClavicleR, Tilt(-FVector::XAxisVector, Frame.Posture.Z, 0.f, FVector::YAxisVector, FVector::UpVector));
	}
	if (!Lean.IsNearlyZero(.01f) && LeanBones.Num() > 0)
	{
		for (const int32 Index : LeanBones)
			RotateInMeshSpace(Out, Index, Tilt(FVector::UpVector, Lean.X / LeanBones.Num(), Lean.Y / LeanBones.Num(), FVector::YAxisVector, FVector::XAxisVector));
	}
	const float LegShare = Frame.Legs.bEnabled ? LyingLegShare(Out) : 0.f;
	if (Frame.Legs.bEnabled && LegShare > .01f) ApplyChestSwing(Out);
	if (Frame.Manner.IsActive()) BalanceHero(Out);
	if (Frame.Legs.bEnabled && LegShare > .01f)
	{
		// While the pose lies or kneels the leg layer gives way (LyingLegShare): its bones go back towards the clip's.
		TArray<TPair<int32, FTransform>, TInlineAllocator<8>> Clip;
		if (LegShare < 1.f)
		{
			if (PelvisBone != INDEX_NONE) Clip.Emplace(PelvisBone, Out[FCompactPoseBoneIndex(PelvisBone)]);
			for (int32 S = 0; S < 2; ++S)
				for (const int32 Index : {Thigh[S], Calf[S], Foot[S]})
					if (Index != INDEX_NONE) Clip.Emplace(Index, Out[FCompactPoseBoneIndex(Index)]);
		}
		ApplyLegs(Out);
		for (const TPair<int32, FTransform>& Pair : Clip)
		{
			FTransform& Bone = Out[FCompactPoseBoneIndex(Pair.Key)];
			const FTransform Layered = Bone;
			Bone.Blend(Pair.Value, Layered, LegShare);
		}
		Telemetry.LegShare = LegShare;
		ApplyLook(Out);
	}
	else if (Frame.Legs.bEnabled)
	{
		// Lying: no pins are kept (he gets up into fresh ones) and the pelvis offset starts again from nothing.
		Telemetry = FDinkLegTelemetry();
		Telemetry.LegShare = 0.f;
		for (FDinkFootLock& Lock : Locks) Lock.Reset();
		bPrevDesired = false;
		PelvisOffset = PelvisVelocity = 0.f;
		ApplyLook(Out);
	}
	else
	{
		Telemetry = FDinkLegTelemetry();
		for (FDinkFootLock& Lock : Locks) Lock.Reset();
		bPrevDesired = false;
		PelvisOffset = PelvisVelocity = 0.f;
	}
	if (FMath::Abs(Frame.SpeechNod) > .01f && HeadBone != INDEX_NONE && NeckBone != INDEX_NONE)
	{
		const float Nod = FMath::DegreesToRadians(Frame.SpeechNod);
		RotateInMeshSpace(Out, NeckBone, FQuat(FVector::XAxisVector, .36f * Nod));
		RotateInMeshSpace(Out, HeadBone, FQuat(FVector::XAxisVector, .64f * Nod));
	}
	FDinkSecondaryMotion::ApplyToPose(GetSkelMeshComponent(), Out);
	return true;
}

void FDinkBodyAnimProxy::BalanceHero(FCompactPose& Out)
{
	const FDinkBodyMannerFrame& M = Frame.Manner;
	if (M.FreeArms <= .001f || PelvisBone == INDEX_NONE) return;
	const float Rest = 1.f - M.MoveAlpha;
	// The walk and jog are phase aligned. The left arm comes forward with the right
	// foot. The chest leads the hand a little, then the elbow opens on the way back.
	const float Cycle = 2.f * UE_PI * (M.Phase + .055f * M.RunAlpha);
	const float ReachForward = -FMath::Sin(Cycle);
	const float Bend = -FMath::Sin(Cycle - .30f);
	const float Torso = M.Free * M.MoveAlpha * (1.f - FMath::Max(Frame.Grip[0].Weight, Frame.Grip[1].Weight));
	const float Twist = -Torso * FMath::Lerp(3.6f, 1.8f, M.RunAlpha) * FMath::Sin(Cycle + .22f);
	const FQuat CounterTurn(FVector::ZAxisVector, FMath::DegreesToRadians(Twist));
	// Let the feet finish the old step while the shoulders lead the new one.
	const FQuat Trail(FVector::ZAxisVector, FMath::DegreesToRadians(M.HipTrail));
	RotateInMeshSpace(Out, PelvisBone, Trail.Inverse());
	RotateInMeshSpace(Out, Spine3Bone, CounterTurn * Trail);
	RotateInMeshSpace(Out, NeckBone, CounterTurn.Inverse());
	// Distribute a change in heading between chest and neck. The total turn stays
	// bounded by TurnLead, and an explicit look target retains control.
	const float TorsoTurn = .32f * M.Turn * (1.f - Frame.Look.Weight);
	RotateInMeshSpace(Out, Spine3Bone, FQuat(FVector::ZAxisVector, FMath::DegreesToRadians(M.Free * TorsoTurn)));
	const float Inhale = M.Free * M.Breath * (.45f + .55f * Rest);
	// A small shift of weight over planted feet. The ribcage expands before the
	// shoulders rise. Keep the authored leg contact, action poses and weapon hand.
	RotateInMeshSpace(Out, Spine3Bone, FQuat(FVector::YAxisVector, FMath::DegreesToRadians(1.2f * M.Free * M.Shift)));
	RotateInMeshSpace(Out, ChestBone, FQuat(FVector::XAxisVector, FMath::DegreesToRadians(.95f * Inhale)));
	RotateInMeshSpace(Out, ClavicleL, FQuat(FVector::YAxisVector, FMath::DegreesToRadians(-1.1f * Inhale)));
	RotateInMeshSpace(Out, ClavicleR, FQuat(FVector::YAxisVector, FMath::DegreesToRadians(1.1f * Inhale)));

	// The captured stance is asymmetric. When layered over the narrower hero, a wrist
	// can fall behind the hip or even cross the spine during a jog. Guide the whole
	// arm from the shoulder, never move a joint or stretch an arm to reach a point.
	const FVector Waist = ComponentSpace(Out, PelvisBone).GetLocation();
	for (int32 Side = 0; Side < 2; ++Side)
	{
		const int32 Arm = Side == 0 ? UpperArmL : UpperArmR;
		const float Share = M.FreeArms * (1.f - Frame.Grip[Side].Weight);
		if (Share < .001f || Arm == INDEX_NONE || Wrist[Side] == INDEX_NONE) continue;
		const float Swing = Share * M.MoveAlpha;
		const float Sign = Side == 0 ? 1.f : -1.f;
		const FVector Shoulder = ComponentSpace(Out, Arm).GetLocation();
		if (Swing > .001f && Elbow[Side] != INDEX_NONE)
		{
			// Use the bend plane of the sampled arm, including any humeral twist. Keep
			// a soft bend at the back and take up more of the forearm on the forward pass.
			const FVector Joint = ComponentSpace(Out, Elbow[Side]).GetLocation();
			const FVector Upper = (Joint - Shoulder).GetSafeNormal();
			const FVector Lower = (ComponentSpace(Out, Wrist[Side]).GetLocation() - Joint).GetSafeNormal();
			const FVector Axis = FVector::CrossProduct(Upper, Lower);
			const float Flex = FMath::RadiansToDegrees(FMath::Atan2(Axis.Size(), FVector::DotProduct(Upper, Lower)));
			const float Target = FMath::Lerp(28.f + Sign * 10.f * Bend, 85.f + Sign * 16.f * Bend, M.RunAlpha);
			const float Adjust = FMath::Clamp((Target - Flex) * .67f, -19.f, 12.f) * Swing * FMath::SmoothStep(1.f, 9.f, Flex);
			if (FMath::Abs(Adjust) > .001f)
				RotateInMeshSpace(Out, Elbow[Side], FQuat(Axis.GetSafeNormal(), FMath::DegreesToRadians(Adjust)));
			// The jog can take a trailing elbow above shoulder level. Ease the upper
			// arm down before the end of that arc, leaving the forward drive intact.
			const float Behind = FMath::RadiansToDegrees(FMath::Atan2(-Upper.Y, -Upper.Z));
			const float LowerBack = 27.f * FMath::SmoothStep(36.f, 100.f, Behind);
			const float Arc = Swing * (Sign * FMath::Lerp(5.2f, 1.5f, M.RunAlpha) * ReachForward + M.RunAlpha * LowerBack);
			RotateInMeshSpace(Out, Arm, FQuat(FVector::XAxisVector, FMath::DegreesToRadians(Arc)));
		}
		const FVector Hand = ComponentSpace(Out, Wrist[Side]).GetLocation();
		const FVector Reach = Hand - Shoulder;
		// As the hand clears the torso in a swing it can pass closer to the midline.
		// Preserve the shoulder-to-wrist radius. Simply pushing X then normalizing
		// pulls a bent arm back through the hip, particularly in the confident run.
		const double Forward = Hand.Y - Waist.Y;
		const double Front = FMath::SmoothStep(8., 39., Forward);
		const double MinSide = FMath::Lerp(20.5, 22.5, double(M.Confidence)) - M.MoveAlpha * Front * FMath::Lerp(4., 9., double(M.RunAlpha));
		const double Radius = Reach.Size();
		if (Radius < 1.) continue;
		FVector Aim = Reach;
		Aim.Y += M.ArmLag + Rest * FMath::Clamp((3. - Forward) * .65, -6., 12.);
		Aim = Aim.GetSafeNormal() * Radius;
		const double Limit = FMath::Clamp(MinSide - (Shoulder.X - Waist.X) * Sign, -.85 * Radius, .85 * Radius);
		// Round the transition into hip clearance instead of clipping the arc to a straight line.
		const double Margin = 4. * M.MoveAlpha;
		const double SideReach = Aim.X * Sign;
		if (SideReach < Limit + Margin)
		{
			const double Guided = SideReach <= Limit - Margin ? Limit :
				Limit + FMath::Square(SideReach - Limit + Margin) / (4. * Margin);
			const double Sagittal = FMath::Sqrt(FMath::Square(Aim.Y) + FMath::Square(Aim.Z));
			if (Sagittal < .001) continue;
			Aim *= FMath::Sqrt(FMath::Max(0., Radius * Radius - Guided * Guided)) / Sagittal;
			Aim.X = Sign * Guided;
		}
		const FQuat Guide = FQuat::FindBetweenNormals(Reach.GetSafeNormal(), Aim.GetSafeNormal());
		RotateInMeshSpace(Out, Arm, FQuat::Slerp(FQuat::Identity, Guide, Share));
	}

	if (HeadBone == INDEX_NONE || NeckBone == INDEX_NONE) return;
	// Stabilize the eye line against the chest's forward pitch. Read the posed head
	// relative to its bind pose, independent of the skeleton's local bone axes.
	const FVector View = ComponentSpace(Out, HeadBone).GetRotation().RotateVector(HeadForward);
	const float Pitch = FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(float(View.Z), -1.f, 1.f)));
	// The lad peers at the ground a few metres ahead from under his fringe; his eyes come up as he grows, and the hero
	// looks at the horizon. (At -1.7 degrees for everybody the correction took the slouch out of the authored posture.)
	const float Slouch = FMath::Square(1.f - M.Confidence) * M.PostureWeight;
	const float Neutral = FMath::Lerp(-.5f, -14.f, Slouch) - 1.25f * M.RunAlpha;
	const float Lift = FMath::Clamp((Neutral - Pitch) * .9f, -14.f, 25.f);
	// Look-at applies a relative rotation on top of this neutral pitch. Suppress only
	// the voluntary glances while aiming so an explicit target keeps the same limits.
	const float Spontaneous = 1.f - Frame.Look.Weight;
	const FQuat Gaze = FQuat(FVector::ZAxisVector, FMath::DegreesToRadians((M.Turn + M.Glance) * Spontaneous - TorsoTurn)) *
		FQuat(FVector::XAxisVector, FMath::DegreesToRadians(Lift + .7f * M.Breath * Spontaneous));
	RotateInMeshSpace(Out, NeckBone, FQuat::Slerp(FQuat::Identity, Gaze, M.Free * FMath::Lerp(.55f, .15f, Slouch)));	// his neck stays poked forward: only the chin comes up
	RotateInMeshSpace(Out, HeadBone, FQuat::Slerp(FQuat::Identity, Gaze, M.Free * FMath::Lerp(.45f, .85f, Slouch)));
}

float FDinkBodyAnimProxy::LyingLegShare(const FCompactPose& Pose) const
{
	if (CVarDinkLegsOffLying.GetValueOnAnyThread() == 0 || PelvisBone == INDEX_NONE || PelvisRefZ <= 1.f) return 1.f;
	const float Height = float(ComponentSpace(Pose, PelvisBone).GetLocation().Z) / PelvisRefZ;
	return FMath::SmoothStep(.45f, .7f, Height);
}

FTransform FDinkBodyAnimProxy::ComponentSpace(const FCompactPose& Pose, int32 Index) const
{
	FTransform T = FTransform::Identity;
	for (FCompactPoseBoneIndex B(Index); B.GetInt() != INDEX_NONE; B = Pose.GetParentBoneIndex(B)) T = T * Pose[B];
	return T;
}

void FDinkBodyAnimProxy::ApplyChestSwing(FCompactPose& Out)
{
	// A swagger is the chest swinging further against the hips than the capture does (a burly man's shoulders);
	// the head is turned back by as much so that he still looks where he goes.
	const FDinkLegInput& L = Frame.Legs;
	const float Gain = (L.Style.ChestSwing - 1.f) * L.MoveAlpha;
	if (FMath::Abs(Gain) < .01f || Spine3Bone == INDEX_NONE || NeckBone == INDEX_NONE || UpperArmL == INDEX_NONE || UpperArmR == INDEX_NONE || PelvisBone == INDEX_NONE) return;
	const FVector Hips = ComponentSpace(Out, Thigh[0]).GetLocation() - ComponentSpace(Out, Thigh[1]).GetLocation();
	const FVector Shoulders = ComponentSpace(Out, UpperArmL).GetLocation() - ComponentSpace(Out, UpperArmR).GetLocation();
	const float Twist = FMath::Clamp(FMath::FindDeltaAngleDegrees(YawOf(Hips), YawOf(Shoulders)), -25.f, 25.f);
	const float Extra = FMath::Clamp(Twist * Gain, -12.f, 12.f);
	RotateInMeshSpace(Out, Spine3Bone, FQuat(FVector::UpVector, FMath::DegreesToRadians(Extra)));
	RotateInMeshSpace(Out, NeckBone, FQuat(FVector::UpVector, FMath::DegreesToRadians(-Extra)));
}

void FDinkBodyAnimProxy::ApplyLegs(FCompactPose& Out)
{
	const FDinkLegInput& L = Frame.Legs;
	if (PelvisBone == INDEX_NONE) { Telemetry = FDinkLegTelemetry(); return; }
	const float Dt = FMath::Clamp(L.DeltaTime, 0.f, .1f);
	if (L.bTeleport)
	{
		StrideWarp = CadenceWarp = 1.f;
		for (FDinkFootLock& Lock : Locks) Lock.Reset();
		bPrevDesired = false;
		PelvisOffset = PelvisVelocity = 0.f;
	}
	const FTransform& C2W = L.ComponentToWorld;
	const float Scale = FMath::Max(.05f, float(C2W.GetScale3D().Z));
	const FTransform PelvisParent = ComponentSpace(Out, Out.GetParentBoneIndex(FCompactPoseBoneIndex(PelvisBone)).GetInt());
	FTransform PelvisCS = Out[FCompactPoseBoneIndex(PelvisBone)] * PelvisParent;
	FTransform ThighCS[2], CalfCS[2], FootCS[2];
	FVector Desired[2], Target[2];
	FDinkFootLock::FOutput Res[2];
	float DesiredYaw[2];
	for (int32 S = 0; S < 2; ++S)
	{
		ThighCS[S] = Out[FCompactPoseBoneIndex(Thigh[S])] * PelvisCS;
		CalfCS[S] = Out[FCompactPoseBoneIndex(Calf[S])] * ThighCS[S];
		FootCS[S] = Out[FCompactPoseBoneIndex(Foot[S])] * CalfCS[S];
	}
	// Stride warp (with the style; dink.Anim.Style 0 shows the clip's own stride): measured on the foot the clip has down
	// (the lower one, near its planted height) while walking, how fast it travels back under the body against how fast the
	// body goes; the step length is scaled by the ratio, so a planted foot stays where it is set down instead of skating.
	{
		const float BodySpeed = float(L.Velocity.Size2D());
		const int32 Low = FootCS[0].GetLocation().Z <= FootCS[1].GetLocation().Z ? 0 : 1;
		const float StepY = float(FootCS[Low].GetLocation().Y) * L.StrideScale;
		const float NearPlanted = (float(FootCS[Low].GetLocation().Z) - FMath::Min(LowZ[Low], PlantedFootZ[Low] + 6.f / Scale)) * Scale;
		float WarpTarget = 1.f;
		bool bMeasure = false;
		if (CVarDinkStyle.GetValueOnAnyThread() != 0 && bPrevDesired && Dt > 0.f && !L.bStanding && !L.bAirborne && BodySpeed > 30.f && BodySpeed < 320.f && NearPlanted < 2.f)
		{
			// cm/s backwards in the body (+Y is forward), at the cadence the clip would have without this layer's own share
			const float Back = -(StepY - PrevStepY[Low]) * Scale / Dt / FMath::Max(L.CadenceWarp, .1f);
			if (Back > 20.f) { WarpTarget = FMath::Clamp(BodySpeed / Back, .6f, 1.6f); bMeasure = true; }
		}
		// The correction is shared between the step length and the cadence by the style (A101: confident Dink's warp made
		// short steps on a folded knee; he now keeps the capture's stride and plays it slower). Their product is the target.
		const float Share = FMath::Clamp(L.Style.CadenceShare, 0.f, 1.f);
		const float StrideTarget = FMath::Pow(WarpTarget, 1.f - Share), CadenceTarget = FMath::Pow(WarpTarget, Share);
		// Walking only: warping a run (its stance short, its feet often both off the ground) made its slide twice as bad.
		if (bMeasure || L.bStanding || BodySpeed <= 30.f || BodySpeed >= 320.f)
		{
			StrideWarp = FMath::FInterpTo(StrideWarp, StrideTarget, Dt, bMeasure ? 4.f : 6.f);
			CadenceWarp = FMath::FInterpTo(CadenceWarp, CadenceTarget, Dt, bMeasure ? 4.f : 6.f);
		}
		Telemetry.CadenceWarp = CadenceWarp;
		for (int32 S = 0; S < 2; ++S) PrevStepY[S] = float(FootCS[S].GetLocation().Y) * L.StrideScale;
	}
	for (int32 S = 0; S < 2; ++S)
	{
		// The style's foot placement: the stride about the body's centre (the cadence was set to match it) times the
		// warp, an uneven pair of steps, the stance width. +X is the character's left.
		const float Side = S == 0 ? 1.f : -1.f;
		FVector F = FootCS[S].GetLocation();
		F.Y = F.Y * L.StrideScale * StrideWarp + Side * L.Style.Uneven * L.StepCycleCm * .25f * L.MoveAlpha / Scale;
		F.X += Side * FMath::Lerp(L.Style.StandWidthCm, L.Style.WidthCm, FMath::Clamp(L.MoveAlpha, 0.f, 1.f)) / Scale;
		Desired[S] = F;
		DesiredYaw[S] = YawOf(C2W.TransformVectorNoScale(FootCS[S].GetRotation().RotateVector(FootForward[S])));
	}
	const bool bLock = CVarDinkFootLock.GetValueOnAnyThread() != 0;
	FDinkFootLockSettings Settings;
	for (int32 S = 0; S < 2; ++S)
	{
		FDinkFootLock::FInput In;
		In.Desired = C2W.TransformPosition(Desired[S]);
		In.DesiredYaw = DesiredYaw[S];
		// Over the ground: the foot's motion in the body plus the body's travel (its turning is left out, so a body
		// turning on the spot does not drag its planted feet round).
		const FVector LocalVelocity = bPrevDesired && Dt > 0.f ? (Desired[S] - PrevDesired[S]) / Dt : FVector::ZeroVector;
		// Without last frame's pose (a warp, a level-of-detail switch) the speed is unknown: nothing new pins this frame,
		// and a pinned foot stays pinned (one fast frame never lets go).
		In.GroundSpeed = bPrevDesired ? float((C2W.TransformVector(LocalVelocity) + L.Velocity).Size2D()) : 1.e4f;
		// Planted height: the lowest the pose has put this ankle lately (creeping up 3 cm/s), never above the
		// reference stance by more than 6 cm. A clip's stance need not match the reference pose's ankle height.
		const float AnkleZ = float(FootCS[S].GetLocation().Z);
		LowZ[S] = bPrevDesired ? FMath::Min(LowZ[S] + 3.f / Scale * Dt, AnkleZ) : AnkleZ;
		In.Height = (AnkleZ - FMath::Min(LowZ[S], PlantedFootZ[S] + 6.f / Scale)) * Scale;
		In.bStanding = L.bStanding;
		In.bAllowed = bLock && !L.bAirborne;
		In.bNewPins = L.bStanding || L.Velocity.Size2D() < 320.f;
		In.bOtherPinned = Locks[1 - S].IsPinned();
		In.StepTimeScale = L.Style.StepTime;
		Res[S] = Locks[S].Update(In, Dt, Settings);
		PrevDesired[S] = Desired[S];
	}
	bPrevDesired = true;
	// Targets in component space, on the visible ground.
	float Ground[2];
	for (int32 S = 0; S < 2; ++S)
	{
		Ground[S] = L.bGround[S] && !L.bAirborne ? L.GroundOffset[S] / Scale : 0.f;
		Target[S] = C2W.InverseTransformPosition(Res[S].Position);
		Target[S].Z = Desired[S].Z + Ground[S] + Res[S].Lift / Scale;
	}
	// The pelvis goes down for the lower foot's ground, for a target a straight leg could not reach, and for a landing.
	// Both feet on visible ground above the capsule's floor (an NPC whose actor height is fixed): the body rises onto it.
	const bool bBothGround = L.bGround[0] && L.bGround[1] && !L.bAirborne;
	float Want = (bBothGround ? FMath::Min(Ground[0], Ground[1]) : FMath::Min(0.f, FMath::Min(Ground[0], Ground[1]))) - FMath::Max(L.LandingDip, L.BrakeDip) / Scale;
	for (int32 S = 0; S < 2; ++S)
	{
		// Usable reach: most of the chain, or what the clip itself already reaches (a straight stance leg is the clip's,
		// not a reason to sink the hips).
		const float Leg = FMath::Max(float(FVector::Dist(ThighCS[S].GetLocation(), CalfCS[S].GetLocation()) + FVector::Dist(CalfCS[S].GetLocation(), FootCS[S].GetLocation())) * .975f,
			float(FVector::Dist(ThighCS[S].GetLocation(), FootCS[S].GetLocation())) + .01f);
		const FVector Hip = ThighCS[S].GetLocation() + FVector(0, 0, Want);
		const float R = float(FVector::Dist2D(Hip, Target[S]));
		const float Down = float(Hip.Z - Target[S].Z);
		if (R < Leg && Down > 0.f)
		{
			const float Reach = FMath::Sqrt(FMath::Max(0.f, Leg * Leg - R * R));
			if (Down > Reach) Want -= FMath::Min(Down - Reach, 12.f / Scale);
		}
	}
	// A shorter step (the stride warp, a style's stride) brings the stance foot in under the hips; at the clip's pelvis height
	// that folds the knee 10 degrees deeper than the clip has it (a crouched shuffle, 16 Nov strips). The hips rise by as much
	// as keeps the stance leg as straight as the clip's, at most 2.8 cm, on level ground only (nothing else asked to sink them).
	if (!L.bAirborne && !L.bStanding && Want > -.5f / Scale)
	{
		const int32 St = Target[0].Z <= Target[1].Z ? 0 : 1;
		const FVector Hip = ThighCS[St].GetLocation() + FVector(0, 0, Want);
		const float Clip = float(FVector::Dist(ThighCS[St].GetLocation(), FootCS[St].GetLocation()));
		const float R = float(FVector::Dist2D(Hip, Target[St]));
		const float Down = float(Hip.Z - Target[St].Z);
		if (R < Clip && Down > 0.f)
			Want += FMath::Clamp(FMath::Sqrt(Clip * Clip - R * R) - Down, 0.f, 2.8f / Scale);
	}
	Want = FMath::Clamp(Want, -30.f / Scale, 20.f / Scale);
	if (L.bTeleport || Dt <= 0.f) { PelvisOffset = Want; PelvisVelocity = 0.f; }
	else
	{
		float Remaining = Dt;
		const float Omega = 26.f;
		while (Remaining > SMALL_NUMBER)
		{
			const float Step = FMath::Min(Remaining, 1.f / 240.f);
			PelvisVelocity += ((Want - PelvisOffset) * Omega * Omega - PelvisVelocity * 2.f * Omega) * Step;
			PelvisOffset += PelvisVelocity * Step;
			Remaining -= Step;
		}
	}
	const FVector Drop(0, 0, PelvisOffset);
	PelvisCS.AddToTranslation(Drop);
	Out[FCompactPoseBoneIndex(PelvisBone)] = PelvisCS.GetRelativeTransform(PelvisParent);
	for (int32 S = 0; S < 2; ++S)
	{
		const FVector Hip = ThighCS[S].GetLocation() + Drop, Knee = CalfCS[S].GetLocation() + Drop, Ankle = FootCS[S].GetLocation() + Drop;
		FVector Pole = Knee - (Hip + Ankle) * .5;
		Pole = Pole.SizeSquared() > 1. ? Pole.GetSafeNormal() : FVector::YAxisVector;
		// A knee may face forward or outward, never backward (a clip's own knee plane is kept otherwise).
		if (FVector::DotProduct(Pole, FVector::YAxisVector) < -.3) Pole = (Pole + 1.5 * FVector::YAxisVector).GetSafeNormal();
		FVector NewKnee, NewAnkle;
		FDinkTwoBoneIK::Solve(Hip, Knee, Ankle, Target[S], Pole, NewKnee, NewAnkle, .04f, float(FVector::Dist(Hip, Ankle)));
		const FQuat Q1 = FQuat::FindBetweenVectors(Knee - Hip, NewKnee - Hip);
		FTransform NewThigh = ThighCS[S];
		NewThigh.SetLocation(Hip);
		NewThigh.SetRotation((Q1 * ThighCS[S].GetRotation()).GetNormalized());
		const FQuat Q2 = FQuat::FindBetweenVectors(Q1.RotateVector(Ankle - Knee), NewAnkle - NewKnee);
		FTransform NewCalf = CalfCS[S];
		NewCalf.SetLocation(NewKnee);
		NewCalf.SetRotation((Q2 * Q1 * CalfCS[S].GetRotation()).GetNormalized());
		// The foot keeps the pose's orientation, turned to its pin's yaw and laid on the ground's slope.
		FQuat FootRot = FootCS[S].GetRotation();
		const float YawDelta = FMath::FindDeltaAngleDegrees(DesiredYaw[S], Res[S].Yaw);
		if (FMath::Abs(YawDelta) > .01f) FootRot = FQuat(FVector::UpVector, FMath::DegreesToRadians(YawDelta)) * FootRot;
		if (L.bGround[S])
		{
			FVector N = L.GroundNormal[S];
			const float Tilt = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(N.Z), -1.f, 1.f)));
			const float Planted = FMath::Clamp(1.f - (Desired[S].Z - LowZ[S]) * Scale / 12.f, 0.f, 1.f) * (1.f - FMath::Clamp(Res[S].Lift / 4.f, 0.f, 1.f));
			if (Tilt > .5f && Planted > 0.f)
			{
				const FQuat Slope = FQuat::FindBetweenNormals(FVector::UpVector, N);
				FootRot = FQuat::Slerp(FQuat::Identity, Slope, Planted * FMath::Min(1.f, 25.f / Tilt)) * FootRot;
			}
		}
		FTransform NewFoot = FootCS[S];
		NewFoot.SetLocation(NewAnkle);
		NewFoot.SetRotation(FootRot.GetNormalized());
		Out[FCompactPoseBoneIndex(Thigh[S])] = NewThigh.GetRelativeTransform(PelvisCS);
		Out[FCompactPoseBoneIndex(Calf[S])] = NewCalf.GetRelativeTransform(NewThigh);
		Out[FCompactPoseBoneIndex(Foot[S])] = NewFoot.GetRelativeTransform(NewCalf);
		Telemetry.State[S] = uint8(Locks[S].GetState());
		Telemetry.LockWeight[S] = Res[S].Weight;
		Telemetry.KneeFlexDeg[S] = FDinkTwoBoneIK::Flexion(Hip, NewKnee, NewAnkle, FVector::YAxisVector);
		Telemetry.Steps[S] = Locks[S].GetSteps();
		Telemetry.Plants[S] = Locks[S].GetPlants();
		if (S == 0) for (int32 R = 0; R < 3; ++R) Telemetry.Releases[R] = Locks[0].GetReleases(R) + Locks[1].GetReleases(R);
		Telemetry.FootWorld[S] = C2W.TransformPosition(NewAnkle);
	}
	Telemetry.PelvisOffsetCm = PelvisOffset * Scale;
	Telemetry.bValid = true;
}

void FDinkBodyAnimProxy::ApplyLook(FCompactPose& Out)
{
	const FDinkLookInput& Look = Frame.Look;
	Telemetry.LookYawDeg = Telemetry.LookPitchDeg = 0.f;
	if (Look.Weight < .001f || HeadBone == INDEX_NONE || NeckBone == INDEX_NONE) return;
	const FVector Head = ComponentSpace(Out, HeadBone).GetLocation();
	const FVector D = Look.Target - Head;
	if (D.SizeSquared() < 100.) return;
	// Mesh space: forward +Y, left +X. A person turns the head about 70 degrees each way and tips it 30 down, 20 up.
	const float Yaw = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(float(D.X), float(D.Y))), -70.f, 70.f);
	const float Pitch = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(float(D.Z), float(FVector(D.X, D.Y, 0).Size()))), -30.f, 20.f);
	const FQuat QYaw(FVector::UpVector, FMath::DegreesToRadians(-Yaw));
	const FQuat QPitch(QYaw.RotateVector(FVector::XAxisVector), FMath::DegreesToRadians(Pitch));
	const FQuat Q = QPitch * QYaw;
	RotateInMeshSpace(Out, NeckBone, FQuat::Slerp(FQuat::Identity, Q, .4f * Look.Weight));
	RotateInMeshSpace(Out, HeadBone, FQuat::Slerp(FQuat::Identity, Q, .6f * Look.Weight));
	Telemetry.LookYawDeg = Yaw * Look.Weight;
	Telemetry.LookPitchDeg = Pitch * Look.Weight;
}
