#include "Greybox/DinkGreyboxCharacter.h"
#include "DinkPlayerSettings.h"
#include "DinkLandforms.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkScreenVolume.h"
#include "DinkCollision.h"
#include "DinkPerfScope.h"
#include "DinkCoreModule.h"
#include "DinkArtSubsystem.h"
#include "DinkBodyAnimInstance.h"
#include "DinkInteriorCameraComponent.h"
#include "DinkInventoryComponent.h"
#include "DinkStatsComponent.h"
#include "Animation/AnimInstance.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "CollisionQueryParams.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputAction.h"
#include "InputActionValue.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "InputTriggers.h"
#include "Dom/JsonObject.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

const FName ADinkGreyboxCharacter::BlinkShape(TEXT("Face_Blink"));
const FName ADinkGreyboxCharacter::ScrawnyShape(TEXT("Physique_Scrawny"));
const FName ADinkGreyboxCharacter::BrawnyShape(TEXT("Physique_Brawny"));

static TAutoConsoleVariable<float> CVarDinkHeroConfidence(TEXT("dink.HeroConfidence"), -1.f,
	TEXT("Review tool: 0..1 shows the hero at that confidence at once (build, posture, gait and the player-only jump) whatever his stats; -1 = earned from his level, strength and defense."));

ADinkGreyboxCharacter::ADinkGreyboxCharacter()
{
	// A 56 cm shoulder width fits the original house's 61 cm diagonal clearance between
	// the round table and bed. The template's 84 cm capsule seals that passage.
	GetCapsuleComponent()->InitCapsuleSize(28.f, 96.f);
	// Player-only blockers (DinkCollision::PlayerBlock) stop the player and nothing else.
	GetCapsuleComponent()->SetCollisionResponseToChannel(DinkCollision::PlayerBlock, ECR_Block);
	bUseControllerRotationPitch = false;
	bUseControllerRotationYaw = false;
	bUseControllerRotationRoll = false;

	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->bOrientRotationToMovement = true;
	Move->RotationRate = FRotator(0.f, 300.f, 0.f);
	Move->MaxAcceleration = 900.f;       // BaseAcceleration (UpdateGait scales it by PaceScale)
	Move->GroundFriction = 6.f;
	Move->MaxWalkSpeed = RunSpeed;
	Move->MinAnalogWalkSpeed = 20.f;
	Move->BrakingDecelerationWalking = 850.f;   // BaseBraking
	Move->JumpZVelocity = 280.f;
	Move->GravityScale = 1.45f;
	Move->AirControl = .2f;
	Move->BrakingDecelerationFalling = 150.f;
	Move->MaxStepHeight = 35.f;
	Move->GetNavAgentPropertiesRef().bCanJump = true;
	JumpMaxHoldTime = .08f;
	JumpMaxCount = 1;

	ThirdPersonMapping = CreateDefaultSubobject<UInputMappingContext>(TEXT("ThirdPersonControls"));
	WalkInputAction = CreateDefaultSubobject<UInputAction>(TEXT("WalkAction"));
	JumpInputAction = CreateDefaultSubobject<UInputAction>(TEXT("JumpAction"));
	ZoomInputAction = CreateDefaultSubobject<UInputAction>(TEXT("ZoomAction"));
	WalkInputAction->ValueType = EInputActionValueType::Boolean;
	JumpInputAction->ValueType = EInputActionValueType::Boolean;
	ZoomInputAction->ValueType = EInputActionValueType::Axis1D;
	ThirdPersonMapping->MapKey(WalkInputAction, EKeys::LeftShift);
	ThirdPersonMapping->MapKey(WalkInputAction, EKeys::Gamepad_LeftShoulder);
	ThirdPersonMapping->MapKey(JumpInputAction, EKeys::SpaceBar);
	ThirdPersonMapping->MapKey(JumpInputAction, EKeys::Gamepad_FaceButton_Bottom);
	ThirdPersonMapping->MapKey(ZoomInputAction, EKeys::MouseWheelAxis);
	ThirdPersonMapping->MapKey(ZoomInputAction, EKeys::Gamepad_DPad_Up).Triggers.Add(CreateDefaultSubobject<UInputTriggerPressed>(TEXT("ZoomInPress")));
	FEnhancedActionKeyMapping& ZoomOut = ThirdPersonMapping->MapKey(ZoomInputAction, EKeys::Gamepad_DPad_Down);
	ZoomOut.Triggers.Add(CreateDefaultSubobject<UInputTriggerPressed>(TEXT("ZoomOutPress")));
	ZoomOut.Modifiers.Add(CreateDefaultSubobject<UInputModifierNegate>(TEXT("ZoomOutDirection")));

	CameraBoom = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraBoom"));
	CameraBoom->SetupAttachment(RootComponent);
	CameraBoom->TargetArmLength = 400.f;
	CameraBoom->bUsePawnControlRotation = true;

	FollowCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FollowCamera"));
	FollowCamera->SetupAttachment(CameraBoom, USpringArmComponent::SocketName);
	FollowCamera->bUsePawnControlRotation = false;
	CreateDefaultSubobject<UDinkInteriorCameraComponent>(TEXT("InteriorCamera"));

	GetMesh()->SetRelativeLocationAndRotation(FVector(0.f, 0.f, -96.f), FRotator(0.f, -90.f, 0.f));

	Stats = CreateDefaultSubobject<UDinkStatsComponent>(TEXT("Stats"));
	Stats->bMirrorToFacts = true;
	Inventory = CreateDefaultSubobject<UDinkInventoryComponent>(TEXT("Inventory"));

	MeshAsset = TSoftObjectPtr<USkeletalMesh>(FSoftObjectPath(TEXT("/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple.SKM_Manny_Simple")));
	AnimClass = TSoftClassPtr<UAnimInstance>(FSoftObjectPath(TEXT("/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.ABP_Unarmed_C")));
	MappingContexts.Add(TSoftObjectPtr<UInputMappingContext>(FSoftObjectPath(TEXT("/Game/Input/IMC_Default.IMC_Default"))));
	MappingContexts.Add(TSoftObjectPtr<UInputMappingContext>(FSoftObjectPath(TEXT("/Game/Input/IMC_MouseLook.IMC_MouseLook"))));
	MoveAction = TSoftObjectPtr<UInputAction>(FSoftObjectPath(TEXT("/Game/Input/Actions/IA_Move.IA_Move")));
	LookAction = TSoftObjectPtr<UInputAction>(FSoftObjectPath(TEXT("/Game/Input/Actions/IA_Look.IA_Look")));
	MouseLookAction = TSoftObjectPtr<UInputAction>(FSoftObjectPath(TEXT("/Game/Input/Actions/IA_MouseLook.IA_MouseLook")));
}

void ADinkGreyboxCharacter::BeginPlay()
{
	Super::BeginPlay();
	if (USkeletalMesh* Mesh = MeshAsset.LoadSynchronous())
	{
		GetMesh()->SetSkeletalMesh(Mesh);
		if (UClass* Anim = AnimClass.LoadSynchronous())
		{
			GetMesh()->SetAnimInstanceClass(Anim);
		}
		if (UDinkArtSubsystem* Art = GetWorld()->GetSubsystem<UDinkArtSubsystem>()) Art->ApplyPlayer(*GetMesh());
	}
	else
	{
		UE_LOG(LogDink, Warning, TEXT("Greybox character: %s missing; run Scripts/copy_template_content.sh"), *MeshAsset.ToString());
	}
}

void ADinkGreyboxCharacter::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UEnhancedInputLocalPlayerSubsystem* Input = BoundInputSubsystem.Get())
		Input->RemoveMappingContext(ThirdPersonMapping);
	BoundInputSubsystem.Reset();
	Super::EndPlay(Reason);
}

void ADinkGreyboxCharacter::NotifyControllerChanged()
{
	if (UEnhancedInputLocalPlayerSubsystem* Input = BoundInputSubsystem.Get())
		Input->RemoveMappingContext(ThirdPersonMapping);
	BoundInputSubsystem.Reset();
	StopJumping();
	Super::NotifyControllerChanged();
	if (APlayerController* PC = Cast<APlayerController>(Controller))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Input = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			BoundInputSubsystem = Input;
			Input->AddMappingContext(ThirdPersonMapping, 1);
			for (const TSoftObjectPtr<UInputMappingContext>& Soft : MappingContexts)
			{
				if (UInputMappingContext* Context = Soft.LoadSynchronous())
				{
					Input->AddMappingContext(Context, 0);
				}
				else
				{
					UE_LOG(LogDink, Warning, TEXT("Greybox character: input mapping %s missing"), *Soft.ToString());
				}
			}
		}
	}
}

void ADinkGreyboxCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	UEnhancedInputComponent* Input = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!Input)
	{
		UE_LOG(LogDink, Error, TEXT("Greybox character needs the Enhanced Input component (Config/DefaultInput.ini)"));
		return;
	}
	if (UInputAction* A = MoveAction.LoadSynchronous())
	{
		Input->BindAction(A, ETriggerEvent::Triggered, this, &ADinkGreyboxCharacter::Move);
	}
	if (UInputAction* A = LookAction.LoadSynchronous()) // the gamepad's right stick
	{
		Input->BindAction(A, ETriggerEvent::Triggered, this, &ADinkGreyboxCharacter::StickLook);
	}
	if (UInputAction* A = MouseLookAction.LoadSynchronous())
	{
		Input->BindAction(A, ETriggerEvent::Triggered, this, &ADinkGreyboxCharacter::Look);
	}
	// Dialogue's Slate handler consumes Space before Enhanced Input sees it.
	Input->BindAction(WalkInputAction, ETriggerEvent::Started, this, &ADinkGreyboxCharacter::StartWalking);
	Input->BindAction(WalkInputAction, ETriggerEvent::Completed, this, &ADinkGreyboxCharacter::StopWalking);
	Input->BindAction(WalkInputAction, ETriggerEvent::Canceled, this, &ADinkGreyboxCharacter::StopWalking);
	Input->BindAction(JumpInputAction, ETriggerEvent::Started, this, &ADinkGreyboxCharacter::Jump);
	Input->BindAction(JumpInputAction, ETriggerEvent::Completed, this, &ADinkGreyboxCharacter::StopJumping);
	Input->BindAction(JumpInputAction, ETriggerEvent::Canceled, this, &ADinkGreyboxCharacter::StopJumping);
	Input->BindAction(ZoomInputAction, ETriggerEvent::Triggered, this, &ADinkGreyboxCharacter::Zoom);
}

namespace
{
	TAutoConsoleVariable<int32> CVarHeroRunByDefault(TEXT("dink.Hero.RunByDefault"), 0,
		TEXT("0: Dink walks under the player's control and runs while the run key (Left Shift, left shoulder button) is held; 1: he runs and the key walks."));
	TAutoConsoleVariable<int32> CVarHeroGait(TEXT("dink.Hero.Gait"), 0,
		TEXT("Review only. 0: normal; 1: every movement walks; 2: every movement runs."));
	TAutoConsoleVariable<float> CVarHeroGaitChange(TEXT("dink.Hero.GaitChangeRate"), 900.f,
		TEXT("How fast the player's top speed moves between walk and run when the run key changes, cm/s per second."));
	TAutoConsoleVariable<float> CVarHeroTurnRate(TEXT("dink.Hero.TurnRate"), 900.f,
		TEXT("How fast Dink turns to the player's direction keys, degrees per second (the original turns on the key's frame; 300 is the rate movement fed by the bot and scripts keeps)."));
	TAutoConsoleVariable<int32> CVarHeroOriginalHold(TEXT("dink.Hero.OriginalInputHold"), 1,
		TEXT("1: as in 1997, Dink stands still for an attack or a spell (sp_nocontrol), only turns while the bow is drawn, and a key diagonal is 0.943 of the straight walk; 0: the keys always walk at full speed."));
	TAutoConsoleVariable<int32> CVarHeroWorldScalePace(TEXT("dink.Hero.WorldScalePace"), 1,
		TEXT("1: the run speed and its acceleration follow the world scale (hero_pace.json: the screen kind's layout scale over the scale the 6 m/s run was tuned at), so a running Dink keeps his margin over the monsters, which move in 1997 pixels; 0: the fixed 6 m/s run."));
	/** The hero's base acceleration and braking, cm/s^2 (scaled with the run by PaceScale). */
	constexpr float BaseAcceleration = 900.f, BaseBraking = 850.f;
	/** hero_pace.json: kind -> run factor, kind -> walk factor. Loaded once. */
	struct FHeroPaceTable
	{
		TMap<FName, float> Run, Walk;
		TMap<int32, float> Screens;
		FHeroPaceTable()
		{
			FString Text;
			TSharedPtr<FJsonObject> Root;
			if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("Dink/Data/Gameplay/hero_pace.json")))) return;
			const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
			if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid()) return;
			const auto Read = [&Root](const TCHAR* Field)
			{
				TMap<FString, float> Out;
				const TSharedPtr<FJsonObject>* Obj = nullptr;
				if (!Root->TryGetObjectField(Field, Obj) || !Obj || !Obj->IsValid()) return Out;
				for (const auto& KV : (*Obj)->Values)
				{
					double V = 0.0;
					if (KV.Value.IsValid() && KV.Value->TryGetNumber(V) && V > 0.1 && V < 10.0) Out.Add(FString(*KV.Key), float(V));
				}
				return Out;
			};
			for (const TPair<FString, float>& KV : Read(TEXT("run"))) Run.Add(FName(*KV.Key), KV.Value);
			for (const TPair<FString, float>& KV : Read(TEXT("walk"))) Walk.Add(FName(*KV.Key), KV.Value);
			for (const TPair<FString, float>& KV : Read(TEXT("screens"))) Screens.Add(FCString::Atoi(*KV.Key), KV.Value);
		}
	};
	const FHeroPaceTable& HeroPace() { static const FHeroPaceTable Table; return Table; }
	/** Yaw rate movement fed directly (bot, scripted moves, tests) has always turned the pawn at; it stays for them. */
	constexpr float FedTurnRate = 300.f;
	/** The original's diagonal against its straight walk: 2 + 2 px a frame against 3 (sqrt(8) / 3). */
	constexpr float OriginalDiagonalScale = 0.9428090f;
}

void ADinkGreyboxCharacter::SetRunKeyHeld(bool bHeld)
{
	bRunKeyHeld = bHeld;
}

bool ADinkGreyboxCharacter::IsHumanSteering() const
{
	return GetWorld() && GetWorld()->GetTimeSeconds() - LastHumanMoveSeconds < HumanSteerGraceSeconds;
}

float ADinkGreyboxCharacter::PaceScale() const
{
	if (CVarHeroWorldScalePace.GetValueOnGameThread() == 0) return 1.f;
	const UWorld* World = GetWorld();
	const UDinkGreyboxSubsystem* Greybox = World ? World->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
	const ADinkScreenVolume* Screen = Greybox ? Greybox->GetCurrentScreen() : nullptr;
	if (!Screen) return 1.f;
	const float* Factor = HeroPace().Screens.Find(Screen->ScreenNumber);
	if (!Factor) Factor = HeroPace().Run.Find(Screen->Kind);
	return Factor ? *Factor : 1.f;
}

float ADinkGreyboxCharacter::WalkPaceScale() const
{
	if (CVarHeroWorldScalePace.GetValueOnGameThread() == 0) return 1.f;
	const UWorld* World = GetWorld();
	const UDinkGreyboxSubsystem* Greybox = World ? World->GetSubsystem<UDinkGreyboxSubsystem>() : nullptr;
	const ADinkScreenVolume* Screen = Greybox ? Greybox->GetCurrentScreen() : nullptr;
	const float* Factor = Screen ? HeroPace().Walk.Find(Screen->Kind) : nullptr;
	return Factor ? *Factor : 1.f;
}

float ADinkGreyboxCharacter::DesiredTopSpeed() const
{
	const float Run = RunSpeed * PaceScale(), Walk = WalkSpeed * WalkPaceScale();
	const int32 Forced = CVarHeroGait.GetValueOnGameThread();
	if (Forced == 1) return Walk * DinkSpeedScale;
	if (Forced == 2) return Run * DinkSpeedScale;
	// Only a person at the controls walks: the bot, scripted moves and the debug commands feed
	// movement directly and keep the run speed (in 1997 pixels) their routes and timings were measured with.
	if (!IsHumanSteering()) return Run * DinkSpeedScale;
	const bool bRun = (CVarHeroRunByDefault.GetValueOnGameThread() != 0) != bRunKeyHeld;
	return (bRun ? Run : Walk) * DinkSpeedScale;
}

void ADinkGreyboxCharacter::UpdateGait(float DeltaSeconds)
{
	UCharacterMovementComponent* Movement = GetCharacterMovement();
	const float Target = DesiredTopSpeed();
	// The acceleration follows the run's world-scale factor too, so a start and a stop cover the same pixels as before.
	const float Pace = PaceScale();
	Movement->MaxAcceleration = BaseAcceleration * Pace;
	Movement->BrakingDecelerationWalking = BaseBraking * Pace;
	// Without a person steering the speed is exactly what it always was; with one it eases.
	const bool Steering = IsHumanSteering();
	const float Speed = Movement->Velocity.Size2D();
	// After an idle the script speed is still set. Only ease down from speed Dink
	// actually has, or the first walking step accelerates well past the walk.
	const float From = FMath::Min(Movement->MaxWalkSpeed, FMath::Max(Target, Speed));
	Movement->MaxWalkSpeed = Steering || CVarHeroGait.GetValueOnGameThread() != 0
		? FMath::FInterpConstantTo(From, Target, DeltaSeconds, CVarHeroGaitChange.GetValueOnGameThread())
		: Target;

	// Give the outside foot time to take the weight at speed. A reversal turns
	// fastest as the old stride brakes, then eases onto the new heading. Combat
	// still reads the intended facing immediately. Scripted travel keeps its rate.
	Movement->RotationRate.Yaw = FedTurnRate;
	if (Steering && bPlayerFacing)
	{
		const float Remaining = FMath::Abs(FMath::FindDeltaAngleDegrees(GetActorRotation().Yaw, PlayerFacing.Rotation().Yaw));
		const float Run = FMath::SmoothStep(WalkSpeed, RunSpeed * Pace, Speed);
		const float MaxYaw = FMath::Max(FedTurnRate, CVarHeroTurnRate.GetValueOnGameThread());
		const float Turn = MaxYaw * FMath::Lerp(1.f, .56f, Run) * (Movement->IsFalling() ? .65f : 1.f);
		Movement->RotationRate.Yaw = FMath::Min(Turn, FMath::Max(100.f, Remaining * 19.f));
	}
	// Something other than the player's keys moves him (the bot, a scripted move): the keys' direction is no longer his facing.
	if (bPlayerFacing && !IsHumanSteering() && GetVelocity().Size2D() > 10.f) bPlayerFacing = false;
}

void ADinkGreyboxCharacter::SetPlayerHold(EDinkPlayerHold Hold)
{
	if (CVarHeroOriginalHold.GetValueOnGameThread() == 0) Hold = EDinkPlayerHold::None;
	if (Hold == PlayerHold) return;
	const EDinkPlayerHold Previous = PlayerHold;
	PlayerHold = Hold;
	// dink.cpp:14742: with nocontrol set human_brain returns before the movement keys; with the bow drawn it returns from
	// process_bow (14761-14766). Dink stands where he is on that frame: the player's walk stops at once (not a slide).
	if (Previous == EDinkPlayerHold::None && IsHumanSteering())
		if (UCharacterMovementComponent* Movement = GetCharacterMovement(); Movement && Movement->IsMovingOnGround())
		{
			Movement->Velocity.X = 0.0; Movement->Velocity.Y = 0.0;
			ConsumeMovementInputVector();
		}
}

bool ADinkGreyboxCharacter::HasPlayerKeysThisFrame() const
{
	// This frame's input or the last frame's (input may be read before or after the world's clock moved this frame).
	const UWorld* World = GetWorld();
	return World && World->GetTimeSeconds() - LastHumanMoveSeconds <= World->GetDeltaSeconds() + 1.e-3;
}

bool ADinkGreyboxCharacter::HasPlayerLookThisFrame() const
{
	const UWorld* World = GetWorld();
	return World && World->GetTimeSeconds() - LastHumanLookSeconds <= World->GetDeltaSeconds() + 1.e-3;
}

bool ADinkGreyboxCharacter::GetPlayerFacing(FVector& OutDirection) const
{
	if (!bPlayerFacing) return false;
	OutDirection = PlayerFacing;
	return true;
}

void ADinkGreyboxCharacter::FaceDirectionNow(const FVector& Direction)
{
	const FVector Flat = FVector(Direction.X, Direction.Y, 0.0).GetSafeNormal();
	if (Flat.IsNearlyZero()) return;
	SetActorRotation(FRotator(0.0, Flat.Rotation().Yaw, 0.0));
}

void ADinkGreyboxCharacter::Jump()
{
	if (Controller && !Controller->IsMoveInputIgnored() && !Stats->IsDead()) Super::Jump();
}

void ADinkGreyboxCharacter::Landed(const FHitResult& Hit)
{
	const bool Allowed = Controller && !Controller->IsMoveInputIgnored() && !Stats->IsDead();
	// Clumsy landings become rare as Dink grows into a hero.
	if (Allowed) HeroPhysicality.Land(FMath::Max(0.f, -GetVelocity().Z), AirSeconds,
		FDinkHeroPhysicality::BotchChance(HeroPhysicality.GetConfidence(), LandingStumbleChance));
	AirSeconds = 0.f;
	Super::Landed(Hit);
}

void ADinkGreyboxCharacter::OnJumped_Implementation()
{
	Super::OnJumped_Implementation();
	if (UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetMesh()->GetAnimInstance()))
	{
		if (Body->PlayAction(TEXT("Jump"), true, 1.f, .105f, .16f))
			Body->SetJumpVelocity(GetVelocity().Z, GetCharacterMovement()->JumpZVelocity);
	}
}

namespace
{
	bool IsAttackClip(FName Name)
	{
		const FString Text = Name.ToString();
		return Text.StartsWith(TEXT("Fist_")) || Text.StartsWith(TEXT("Sword_")) || Text.StartsWith(TEXT("Bow_")) || Text == TEXT("Cast");
	}
	FAutoConsoleCommandWithWorldAndArgs CmdHeroMannerism(TEXT("dink.Hero.Mannerism"),
		TEXT("Review tool: dink.Hero.Mannerism trip|stagger|faceplant|scratch|scuff|nose|proud|wobble|jump|jumpclean|jumpstagger|jumpfaceplant plays that moment on the hero now, whatever the dice say. Cosmetic."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
		{
			APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
			ADinkGreyboxCharacter* Hero = PC ? Cast<ADinkGreyboxCharacter>(PC->GetPawn()) : nullptr;
			const bool bDone = Hero && Args.Num() > 0 && Hero->ForceMannerism(FName(*Args[0].ToLower()));
			UE_LOG(LogDink, Display, TEXT("DINK MANNERISM %s: %s"), Args.Num() > 0 ? *Args[0] : TEXT("?"), bDone ? TEXT("played") : TEXT("refused"));
		}));
}

void ADinkGreyboxCharacter::PlayBotch(UDinkBodyAnimInstance& Body, FDinkHeroPhysicality::EBotch Kind)
{
	if (Kind == FDinkHeroPhysicality::EBotch::Faceplant && Body.PlayAction(TEXT("Botch_Faceplant"), true, 1.f, .04f, .25f))
	{
		// The capsule stays his to steer: if the player walks off he scrambles up instead of sliding.
		Body.SetActionRushWhenMoving(2.5f);
		return;
	}
	if (Kind != FDinkHeroPhysicality::EBotch::None && Body.PlayAction(TEXT("Botch_Stagger"), false, 1.f, .12f, .36f))
	{
		if (GetVelocity().Size2D() > FDinkHeroPhysicality::WalkTripSpeed) Body.TriggerCatchStep();
		return;
	}
	// A toe catch: the upper body lurches while the legs hang a step and hurry two.
	const bool bRunning = GetVelocity().Size2D() > FDinkHeroPhysicality::RunTripSpeed;
	if (Kind == FDinkHeroPhysicality::EBotch::None && Body.PlayAction(bRunning ? TEXT("Trip_Run") : TEXT("Trip_Walk"), false, 1.f, .105f, .29f))
	{
		Body.TriggerCatchStep();
		return;
	}
	Body.PlayAction(TEXT("Stumble"), false, 1.f, .08f, .25f);
}

bool ADinkGreyboxCharacter::ForceMannerism(FName Kind)
{
	UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetMesh()->GetAnimInstance());
	if (!Body) return false;
	if (Kind == TEXT("trip")) { PlayBotch(*Body, FDinkHeroPhysicality::EBotch::None); return true; }
	if (Kind == TEXT("stagger")) { PlayBotch(*Body, FDinkHeroPhysicality::EBotch::Stagger); return true; }
	if (Kind == TEXT("faceplant")) { PlayBotch(*Body, FDinkHeroPhysicality::EBotch::Faceplant); return true; }
	if (Kind == TEXT("wobble")) { HeroPhysicality.KickWobble(1.f); return true; }
	// jump, jumpclean, jumpstagger, jumpfaceplant: a real jump of the capsule, with the landing chosen.
	if (Kind.ToString().StartsWith(TEXT("jump")))
	{
		const FString How = Kind.ToString().Mid(4);
		if (How == TEXT("clean")) HeroPhysicality.ForceNextLanding(FDinkHeroPhysicality::EBotch::None);
		else if (How == TEXT("stagger")) HeroPhysicality.ForceNextLanding(FDinkHeroPhysicality::EBotch::Stagger);
		else if (How == TEXT("faceplant")) HeroPhysicality.ForceNextLanding(FDinkHeroPhysicality::EBotch::Faceplant);
		Jump();
		bReviewJump = bPressedJump;
		return bPressedJump;
	}
	static const TPair<const TCHAR*, const TCHAR*> Fidgets[] = {{TEXT("scratch"), TEXT("Fidget_Scratch")}, {TEXT("scuff"), TEXT("Fidget_Scuff")},
		{TEXT("nose"), TEXT("Fidget_Nose")}, {TEXT("proud"), TEXT("Fidget_Proud")}};
	for (const auto& Row : Fidgets)
		if (Kind == Row.Key && Body->PlayAction(Row.Value, false, 1.f, .2f, .3f)) { FidgetClip = Row.Value; return true; }
	return false;
}

void ADinkGreyboxCharacter::UpdateMannerisms(UDinkBodyAnimInstance& Body, bool bAllowed, bool bTeleported, bool bGrounded)
{
	float Impact = 0.f;
	// Only one contact pose per landing. Starting Land and Botch together used to discard
	// the airborne pose before either new clip had any weight.
	const bool bLanded = HeroPhysicality.ConsumeLanding(Impact);
	const bool bStumbled = HeroPhysicality.ConsumeStumbleStart();
	if (bAllowed && bLanded) Body.SetLandingImpact(Impact);
	if (bAllowed && bStumbled) PlayBotch(Body, HeroPhysicality.GetBotch());
	else if (bAllowed && bLanded && !IsAttackClip(Body.GetActionName()))
		Body.PlayAction(TEXT("Land"), false, FMath::Lerp(.37f, .96f, Impact), .105f, .34f);
	const int32 Life = Stats->Stats.Life;
	if (bAllowed && !bTeleported && PreviousLife > 0 && Life < PreviousLife && Life > 0)
	{
		// A blow keeps anything clumsy away for a while: a fight is never hidden by a pratfall.
		HeroPhysicality.NotifyCombat();
		if (!Body.IsActionActive() || !IsAttackClip(Body.GetActionName())) Body.PlayAction(TEXT("Hurt"), false, 1.f, .04f, .2f);
	}
	PreviousLife = Life;
	// His own attacks count as a fight too; an unsure Dink rocks on his feet as the swing ends.
	const bool bAttacking = Body.IsActionActive() && IsAttackClip(Body.GetActionName());
	const float AttackTime = bAttacking ? Body.GetActionTime() : 0.f;
	if (bAttacking)
	{
		HeroPhysicality.NotifyCombat();
		if (PreviousAttackTime < .3f && AttackTime >= .3f) HeroPhysicality.KickWobble(Body.GetActionName().ToString().Contains(TEXT("Slash_2")) ? -1.f : 1.f);
	}
	PreviousAttackTime = AttackTime;
	// Standing about. The lad scratches, scuffs a toe and wipes his nose on his sleeve every few
	// seconds; the hero stands planted and now and then squares his shoulders.
	FVector2f Roll;
	if (HeroPhysicality.ConsumeFidget(Roll) && bAllowed && !Body.IsActionActive())
	{
		static const FName Timid[] = {TEXT("Fidget_Scratch"), TEXT("Fidget_Scuff"), TEXT("Fidget_Nose")};
		const FName Clip = Roll.X < HeroPhysicality.GetConfidence() ? FName(TEXT("Fidget_Proud")) : Timid[FMath::Min(2, int32(Roll.Y * 3.f))];
		FidgetClip = Body.PlayAction(Clip, false, 1.f, .2f, .3f) ? Clip : FName();
	}
	if (!FidgetClip.IsNone())
	{
		if (Body.GetActionName() != FidgetClip || !Body.IsActionActive()) FidgetClip = NAME_None;
		else if (!bAllowed || !bGrounded || GetVelocity().Size2D() > 15.f) { Body.FadeOutAction(.2f); FidgetClip = NAME_None; }
	}
}

void ADinkGreyboxCharacter::UpdateConfidence(bool bSnap)
{
	const FDinkStats& S = Stats->Stats;
	const float Forced = CVarDinkHeroConfidence.GetValueOnGameThread();
	if (Forced >= 0.f) HeroPhysicality.SetTargetConfidence(Forced, true);
	else HeroPhysicality.SetTargetConfidence(FDinkHeroPhysicality::ConfidenceFor(S.Level, S.Strength, S.Defense), bSnap);
	// Player-only jump (the original has none): a stronger Dink hops higher and steers in the air.
	const float C = HeroPhysicality.GetConfidence();
	if (C != AppliedJumpConfidence || bSnap)
	{
		UCharacterMovementComponent* Move = GetCharacterMovement();
		Move->JumpZVelocity = FMath::Lerp(TimidJumpZ, ConfidentJumpZ, C);
		Move->AirControl = FMath::Lerp(TimidAirControl, ConfidentAirControl, C);
		AppliedJumpConfidence = C;
	}
}

void ADinkGreyboxCharacter::Zoom(const FInputActionValue& Value)
{
	ZoomCamera(Value.Get<float>());
}

void ADinkGreyboxCharacter::ZoomCamera(float Steps)
{
	if (UDinkInteriorCameraComponent* Camera = FindComponentByClass<UDinkInteriorCameraComponent>())
		Camera->AddZoomInput(Steps);
}

void ADinkGreyboxCharacter::Tick(float DeltaSeconds)
{
	DINK_PERF_SCOPE(Dink_Character_Tick);
	if (APlayerController* PC = Cast<APlayerController>(Controller); PC && IsLocallyControlled())
	{
		// Poll held controls too: losing focus or a consumed menu key-up must never stick a gait/jump.
		const bool Held = PC->IsInputKeyDown(EKeys::LeftShift) || PC->IsInputKeyDown(EKeys::Gamepad_LeftShoulder);
		if (Held != bRunKeyHeld) SetRunKeyHeld(Held);
		if (bReviewJump && GetCharacterMovement()->IsFalling()) bReviewJump = false; // the review command's jump has left the ground
		if (PC->IsMoveInputIgnored() || Stats->IsDead() ||
			(!bReviewJump && !PC->IsInputKeyDown(EKeys::SpaceBar) && !PC->IsInputKeyDown(EKeys::Gamepad_FaceButton_Bottom))) StopJumping();
	}
	UpdateGait(DeltaSeconds);
	Super::Tick(DeltaSeconds);
	const FVector Location = GetActorLocation();
	const bool Teleported = !bBodyLocationReady || FVector::DistSquared(Location, PreviousBodyLocation) >= FMath::Square(200.);
	if (Teleported) { HeroPhysicality.Cancel(); AirSeconds = 0.f; }
	// Loads and warps show the earned build at once; a level-up straightens him over a few seconds.
	UpdateConfidence(Teleported);
	const bool Grounded = GetCharacterMovement()->IsMovingOnGround();
	const bool Allowed = Controller && !Controller->IsMoveInputIgnored() && !Stats->IsDead();
	if (!Allowed) AirSeconds = 0.f;
	else if (!Grounded) AirSeconds += DeltaSeconds;
	else AirSeconds = 0.f;
	const float TurnRate = !Teleported && DeltaSeconds > SMALL_NUMBER
        ? FMath::FindDeltaAngleDegrees(PreviousBodyYaw, GetActorRotation().Yaw) / DeltaSeconds : 0.f;
    HeroPhysicality.Update(DeltaSeconds, GetVelocity().Size2D(), Grounded, Allowed && !Teleported, TurnRate,
        RunTripsPerSecond, WalkTripsPerSecond);
    PreviousBodyYaw = GetActorRotation().Yaw;
	PreviousBodyLocation = Location; bBodyLocationReady = true;
	// Body language is bone-level: the animation instance mixes timid and confident clips and
	// leans the trunk; the mesh itself is no longer rocked. A wall the clearance found last
	// frame holds back part of the lean (eased, cosmetic).
	if (UDinkBodyAnimInstance* Body = Cast<UDinkBodyAnimInstance>(GetMesh()->GetAnimInstance()))
	{
		Body->SetMotion(GetVelocity().Size2D(), !Grounded, HeroPhysicality.GetConfidence(),
			HeroPhysicality.GetLean() * (1.f - .8f * WallLeanDamping));
		if (!Grounded)
		{
			// Only prepare a contact pose when there is a walkable floor within
			// the last fraction of a running jump. Never cycle on the way off a ledge.
			const FVector Travel = GetVelocity();
			float Touchdown = -1.f;
			const UCharacterMovementComponent* Move = GetCharacterMovement();
			if (Travel.Z < -75. && Travel.Size2D() > 100. && Body->GetActionName() == TEXT("Jump"))
			{
				const FVector Sole = Location - FVector(0, 0, GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
				FHitResult Floor;
				const FCollisionQueryParams Params(SCENE_QUERY_STAT(DinkLanding), false, this);
				if (GetWorld()->LineTraceSingleByChannel(Floor, Sole + FVector(0,0,4), Sole - FVector(0,0,45),
					ECC_Pawn, Params) && Move->IsWalkable(Floor))
				{
					const double Drop = FMath::Max(0., Sole.Z - Floor.ImpactPoint.Z);
					const double FinalSpeed = FMath::Sqrt(Travel.Z * Travel.Z + 2. * FMath::Abs(Move->GetGravityZ()) * Drop);
					Touchdown = 2. * Drop / (FinalSpeed - Travel.Z);
				}
			}
			Body->SetJumpVelocity(Travel.Z, Move->JumpZVelocity, Touchdown);
		}
		// With authored posture clips only the row's arm clearance is needed.
		Body->SetMannerScale(1.f - .8f * WallLeanDamping);
		if (UDinkArtSubsystem* Art = GetWorld()->GetSubsystem<UDinkArtSubsystem>())
		{
			FVector4f Row = Art->GetAnimationPosture(TEXT("Hero"), HeroPhysicality.GetConfidence()) * (1.f - .8f * WallLeanDamping);
			if (Body->HasMannerisms()) Row = FVector4f(0.f, 0.f, 0.f, Row.W);
			Body->SetPosture(Row);
			Body->SetArmFade(Art->GetAnimationArmFade(TEXT("Hero")));
		}
		UpdateMannerisms(*Body, Allowed, Teleported, Grounded);
	}
	const FVector BaseLocation = GetMesh()->GetRelativeLocation() - AppliedBodyOffset;
	// His build grows with confidence. A hero mesh that carries the two build shapes changes
	// shape (trunk, neck, arms and legs; head, hands and feet stay his own) and is a touch
	// smaller all over as a lad; any other mesh falls back to the old narrowed frame. Either
	// way the scale is composed on whatever scale art authored. Visual only.
	USkeletalMesh* ShownMesh = GetMesh()->GetSkeletalMeshAsset();
	if (ShownMesh != BuildMesh.Get())
	{
		BuildMesh = ShownMesh;
		bBuildShapes = ShownMesh && ShownMesh->FindMorphTarget(ScrawnyShape) && ShownMesh->FindMorphTarget(BrawnyShape);
		AppliedBuild = FVector2f(-1.f, -1.f);
		bBlinkShape = ShownMesh && ShownMesh->FindMorphTarget(BlinkShape);
		AppliedBlink = -1.f;
	}
	const FVector BaseScale = GetMesh()->GetRelativeScale3D() / AppliedPhysique;
	AppliedPhysique = bBuildShapes ? HeroPhysicality.GetBuildScale() : HeroPhysicality.GetPhysiqueScale();
	if (const FVector2f Build = HeroPhysicality.GetBuild(); bBuildShapes && !Build.Equals(AppliedBuild, 1e-4f))
	{
		GetMesh()->SetMorphTarget(ScrawnyShape, Build.X, false);
		GetMesh()->SetMorphTarget(BrawnyShape, Build.Y, false);
		AppliedBuild = Build;
	}
	if (bBlinkShape)
	{
		BlinkClock = FMath::Fmod(BlinkClock + DeltaSeconds, 21.7f);
		const float Blink = Stats->IsDead() ? 1.f : FDinkHeroPhysicality::BlinkAmount(BlinkClock);
		if (!FMath::IsNearlyEqual(Blink, AppliedBlink, .0001f))
		{
			GetMesh()->SetMorphTarget(BlinkShape, Blink, true);
			AppliedBlink = Blink;
		}
	}
	// Wall clearance composes with the physicality offset: measure the mesh where the body
	// layer puts it, then pull it back along the facing (actor-local -X) by the overlap. It
	// rises at once (nothing shows through the wall) and releases over a few tenths of a second.
	// Landforms are a visual layer: the capsule keeps walking on the 1997 floor (the simulation reads its XY), the drawn
	// body stands on the ground under it, and the camera boom rises with him so the framing is unchanged.
	const float GroundLift = Cast<APlayerController>(Controller) != nullptr ? DinkLandforms::HeightCm(GetWorld(), FVector2D(GetActorLocation())) : 0.f;
	const FVector BodyOffset(0.f, 0.f, GroundLift);
	if (CameraBoom && !FMath::IsNearlyEqual(GroundLift, AppliedGroundLift, 0.01f))
	{
		CameraBoom->SetRelativeLocation(CameraBoom->GetRelativeLocation() + FVector(0.f, 0.f, GroundLift - AppliedGroundLift));
		AppliedGroundLift = GroundLift;
	}
	const float WallNeeded = ShouldClearWalls() ? MeasureWallOverlap(FTransform(GetMesh()->GetRelativeRotation().Quaternion(),
		BaseLocation + BodyOffset, BaseScale * AppliedPhysique)) : 0.f;
	WallPullback = (Teleported || WallNeeded >= WallPullback) ? WallNeeded
		: FMath::FInterpTo(WallPullback, WallNeeded, DeltaSeconds, 6.f);
	const float LeanTarget = FMath::Clamp(WallNeeded / 8.f, 0.f, 1.f);
	WallLeanDamping = Teleported ? LeanTarget : FMath::FInterpTo(WallLeanDamping, LeanTarget, DeltaSeconds, 8.f);
	if (WallLeanDamping < KINDA_SMALL_NUMBER) WallLeanDamping = 0.f;
	AppliedBodyOffset = BodyOffset - FVector(WallPullback, 0.f, 0.f);
	GetMesh()->SetRelativeLocation(BaseLocation + AppliedBodyOffset);
	GetMesh()->SetRelativeScale3D(BaseScale * AppliedPhysique);
}

bool ADinkGreyboxCharacter::ShouldClearWalls() const
{
	// The player only: the probe bot drives this pawn through a player controller too, which
	// is fine because only the mesh moves; NPCs and unpossessed copies never run it.
	return bWallClearance && GetMesh() && GetWorld() && Cast<APlayerController>(Controller) != nullptr;
}

void ADinkGreyboxCharacter::GetWallProbePoints(TArray<FVector, TInlineAllocator<3>>& Out) const
{
	// Mesh component space of the 89-bone rig: feet at the origin, facing +Y, centimetres.
	// The live pose (walk, posture clip, head-down) is used when the mesh has one; the
	// fallbacks are Dink's bind-pose bones.
	struct FProbe { const TCHAR* Bone; FVector BindPose; FVector Reach; };
	const FProbe Probes[] = {
		{TEXT("head"), FVector(0., .7, 162.6), FVector(0., HeadReach, HeadLift)},
		{TEXT("upperarm_l"), FVector(19., -2.6, 143.6), FVector(0., ShoulderReach, 0.)},
		{TEXT("upperarm_r"), FVector(-19., -2.6, 143.6), FVector(0., ShoulderReach, 0.)}};
	const USkeletalMeshComponent* Body = GetMesh();
	const bool bLive = Body && Body->GetSkeletalMeshAsset() && Body->GetNumComponentSpaceTransforms() > 0;
	for (const FProbe& Probe : Probes)
	{
		FVector Bone = Probe.BindPose;
		if (bLive)
		{
			const int32 Index = Body->GetBoneIndex(FName(Probe.Bone));
			const FVector Live = Index != INDEX_NONE ? Body->GetBoneTransform(Index, FTransform::Identity).GetLocation() : FVector::ZeroVector;
			if (Index != INDEX_NONE && Live.Z > 60. && Live.Z < 240.) Bone = Live;
		}
		Out.Add(Bone + Probe.Reach);
	}
}

FVector ADinkGreyboxCharacter::GetHeadReachPoint() const
{
	TArray<FVector, TInlineAllocator<3>> Points;
	GetWallProbePoints(Points);
	return GetMesh() ? GetMesh()->GetComponentTransform().TransformPosition(Points[0]) : GetActorLocation();
}

float ADinkGreyboxCharacter::MeasureWallOverlap(const FTransform& MeshRelative) const
{
	const UWorld* World = GetWorld();
	const UCapsuleComponent* Capsule = GetCapsuleComponent();
	if (!World || !Capsule) return 0.f;
	TArray<FVector, TInlineAllocator<3>> Points;
	GetWallProbePoints(Points);
	const FTransform Actor = GetActorTransform();
	const FVector Axis = GetActorLocation(), Up = GetActorUpVector();
	const FVector Facing = GetActorForwardVector().GetSafeNormal2D();
	FCollisionQueryParams Params(SCENE_QUERY_STAT(DinkWallClearance), false, this);
	// Whatever stops the capsule stops the head; other bodies (NPCs, ragdolls) do not.
	FCollisionResponseParams Responses(Capsule->GetCollisionResponseToChannels());
	Responses.CollisionResponse.SetResponse(ECC_Pawn, ECR_Ignore);
	Responses.CollisionResponse.SetResponse(ECC_PhysicsBody, ECR_Ignore);
	float Needed = 0.f;
	for (const FVector& Local : Points)
	{
		const FVector Point = Actor.TransformPosition(MeshRelative.TransformPosition(Local));
		// Short sweep from the capsule axis at the point's height out to the point.
		const FVector Start = Axis + Up * FVector::DotProduct(Point - Axis, Up);
		if (FVector::DistSquared(Start, Point) < 1.) continue;
		FHitResult Hit;
		if (!World->SweepSingleByChannel(Hit, Start, Point, FQuat::Identity, Capsule->GetCollisionObjectType(),
			FCollisionShape::MakeSphere(WallProbeRadius), Params, Responses) || Hit.bStartPenetrating) continue;
		const double Depth = FVector::DotProduct(Hit.Location - Point, Hit.Normal);
		const double Along = FVector::DotProduct(-Facing, Hit.Normal); // what a pull-back gains per cm
		if (Depth <= 0. || Along < .2) continue; // side walls: pulling back would not help
		Needed = FMath::Max(Needed, float(Depth / Along));
	}
	return FMath::Min(Needed, MaxWallPullback);
}

void ADinkGreyboxCharacter::Move(const FInputActionValue& Value)
{
	PlayerMoveInput(Value.Get<FVector2D>());
}

void ADinkGreyboxCharacter::PlayerMoveInput(FVector2D Axis)
{
	if (Controller)
	{
		if (!Axis.IsNearlyZero() && GetWorld()) LastHumanMoveSeconds = GetWorld()->GetTimeSeconds();
		const FRotator Yaw(0.f, Controller->GetControlRotation().Yaw, 0.f);
		const FVector Forward = FRotationMatrix(Yaw).GetUnitAxis(EAxis::X), Right = FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y);
		// The original ignores the direction keys while sp_nocontrol is set (an attack, a spell: dink.cpp:14742), and while a
		// choice menu is open or Dink is frozen (goto freeze, 14744-14757): no step, no turn, no new facing.
		if (PlayerHold == EDinkPlayerHold::Rooted || Controller->IsMoveInputIgnored()) return;
		const FVector Wanted = FVector(Forward * Axis.Y + Right * Axis.X).GetSafeNormal2D();
		if (!Wanted.IsNearlyZero())
		{
			PlayerFacing = Wanted;
			bPlayerFacing = true;
		}
		// With the bow drawn the keys turn him on the spot (process_bow, dink.cpp:14568-14598).
		if (PlayerHold == EDinkPlayerHold::TurnOnly)
		{
			if (!Wanted.IsNearlyZero()) FaceDirectionNow(Wanted);
			return;
		}
		// A key or d-pad diagonal: the original moves speed - speed / 3 on each axis (dink.cpp:15044-15070, 2 + 2 px against
		// 3 px straight), so the diagonal is 2.83 / 3 = 0.943 of the straight speed. Analog sticks keep their own magnitude.
		const bool bDigitalDiagonal = FMath::IsNearlyEqual(FMath::Abs(Axis.X), 1.f, .01f) && FMath::IsNearlyEqual(FMath::Abs(Axis.Y), 1.f, .01f);
		const float DiagonalScale = bDigitalDiagonal && CVarHeroOriginalHold.GetValueOnGameThread() != 0 ? OriginalDiagonalScale / UE_SQRT_2 : 1.f;
		AddMovementInput(Forward, Axis.Y * DiagonalScale);
		AddMovementInput(Right, Axis.X * DiagonalScale);
	}
}

void ADinkGreyboxCharacter::Look(const FInputActionValue& Value)
{
	PlayerLookInput(Value.Get<FVector2D>()); // the mouse: a distance, whatever time it took
}

FVector2D ADinkGreyboxCharacter::StickLookStep(FVector2D Stick, float DeltaSeconds)
{
	// A stick is a speed. Times InputYawScale (2.5), a full stick turns 180 degrees a second and tilts 110; the square of the
	// deflection leaves room to aim. A long hitch does not throw the view around.
	return Stick * Stick.Size() * FVector2D(72., 44.) * FMath::Min(DeltaSeconds, .1f);
}

void ADinkGreyboxCharacter::StickLook(const FInputActionValue& Value)
{
	if (const UWorld* World = GetWorld()) PlayerLookInput(StickLookStep(Value.Get<FVector2D>(), World->GetDeltaSeconds()));
}

void ADinkGreyboxCharacter::PlayerLookInput(FVector2D Axis)
{
	if (!Axis.IsZero() && GetWorld()) LastHumanLookSeconds = GetWorld()->GetTimeSeconds();
	// The player's look speed and inverted vertical look (options menu); 100 and off leave the input as it is.
	const FDinkPlayerSettings& Player = FDinkPlayerSettings::Get();
	Axis *= Player.LookSpeed / 100.0;
	if (Player.bInvertLook) Axis.Y = -Axis.Y;
	AddControllerYawInput(Axis.X);
	// Start a vertical look from the displayed limit. Otherwise a long drag under the
	// ground leaves many degrees of invisible input to undo before the view responds.
	if (Controller && !FMath::IsNearlyZero(Axis.Y) && !Controller->IsLookInputIgnored())
	{
		if (const auto* Camera = FindComponentByClass<UDinkInteriorCameraComponent>())
		{
			FRotator View = Controller->GetControlRotation().GetNormalized();
			if (View.Pitch > Camera->GetFloorPitchLimit())
			{
				View.Pitch = Camera->GetFloorPitchLimit();
				Controller->SetControlRotation(View);
			}
		}
	}
	AddControllerPitchInput(Axis.Y);
}

ADinkGreyboxGameMode::ADinkGreyboxGameMode()
{
	DefaultPawnClass = ADinkGreyboxCharacter::StaticClass();
}
