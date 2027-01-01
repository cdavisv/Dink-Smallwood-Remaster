#pragma once
#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DinkCameraFoliage.h"
#include "DinkInteriorCameraComponent.generated.h"

class USpringArmComponent;
class UCameraComponent;
class UStaticMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class ADinkScreenVolume;

USTRUCT()
struct FDinkCameraOccluder
{
    GENERATED_BODY()
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Component;
    UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> OriginalMaterials;
    UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> OriginalOverrides;
    FName CollisionProfile;
    FName ManagedCollisionProfile;
    FCollisionResponseContainer CollisionResponses;
    ECollisionEnabled::Type CollisionEnabled = ECollisionEnabled::NoCollision;
    ECollisionChannel CollisionObjectType = ECC_WorldStatic;
    UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> ManagedOverrides;
    UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> FadeMaterials;
    ECollisionResponse CameraResponse = ECR_Block;
    float Opacity = 1.f;
};

/** One crown faded because it stands between the camera and Dink (DinkCameraFoliage). */
USTRUCT()
struct FDinkFoliageFade
{
    GENERATED_BODY()
    /** The tree's own component: a plain mesh, or the instanced component one of whose instances it is. */
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Source;
    /** Instance index in Source, or INDEX_NONE for a plain mesh component. */
    int32 Instance = INDEX_NONE;
    /** An instance fades through a stand-in mesh at its place while the instance itself is shrunk to nothing. */
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Proxy;
    FTransform InstanceTransform;
    UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> OriginalOverrides;
    UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> FadeMaterials;
    float Opacity = 1.f;
    double HoldUntil = 0.0;
    bool bInTheWay = false;
};

/** Interior presentation only. Original controller input, Pawn collision and warp rules stay authoritative. */
UCLASS(ClassGroup=(Dink), meta=(BlueprintSpawnableComponent))
class DINKCORE_API UDinkInteriorCameraComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UDinkInteriorCameraComponent();
    /** Historical cutaway mode for comparison fixtures only. Normal play keeps architecture opaque. */
    UPROPERTY(Transient) bool bEnableWallCutaway = false;
    /** Positive steps move closer. Kept separate from interior/outdoor base distances. */
    void AddZoomInput(float Steps);
    float GetZoomOffset() const { return ZoomOffset; }
    float GetDesiredArmLength() const;
    /** Highest upward look angle before the camera meets the rendered ground. */
    double GetFloorPitchLimit() const { return FloorPitchLimit; }
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float ZoomStep = 35.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float MinimumArmLength = 180.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float MaximumOutdoorArmLength = 650.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float MaximumInteriorArmLength = 320.f;
    virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* TickFunction) override;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorArmLength = 240.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") FVector InteriorPivotOffset = FVector(0,0,52);
    UPROPERTY(EditAnywhere, Category="Dink|Camera") FVector InteriorShoulderOffset = FVector(0,45,0);
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorFieldOfView = 70.f;
    /** Collision-validated outdoor lift for a real blocker or authored portal; zero in interiors/free views. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") float OutdoorHeadroomLift = 0.f;
    /** Presentation-only portal cap; requested user zoom remains separate. Zero means no authored cap. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") float OutdoorPortalArmCap = 0.f;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") bool bOutdoorPortalFramingFeasible = true;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") FString OutdoorPortalOwner;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") FString OutdoorPortalMeshSHA;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") bool bInteriorMode = false;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") int32 FadingOccluderCount = 0;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") int32 ManagedOccluderCount = 0;
    /** Crowns (trees, tall bushes) faded this frame because they stand between the camera and Dink. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") int32 FadingFoliageCount = 0;
    /** Crown candidates near Dink, from the last gather. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") int32 FoliageCandidateCount = 0;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") FVector FloorFramingShift = FVector::ZeroVector;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") bool bFloorFramingAvailable = false;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") bool bFloorFramingFeasible = true;
    /**
     * A62 (25 Nov 2026): indoors, when the arm's probe would stop within InteriorMinimumClearArm of the pivot (Dink with his back to a
     * wall: the camera sat in his hair), the camera looks down from higher instead: a steeper pitch (at most InteriorMaximumClearPitch)
     * from a pivot raised by up to InteriorMaximumClearLift (swept for the ceiling): the least change that clears the minimum arm, else
     * the one that puts the eye farthest from his head. The player's control rotation is not changed. If the eye still ends nearer than InteriorHeadClearance to Dink's head, his body is not drawn for this
     * view (owner-no-see) rather than filling the frame from inside his hair. Play camera only.
     */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorMinimumClearArm = 120.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorMaximumClearPitch = -75.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorMaximumClearLift = 100.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorHeadClearance = 58.f;
    /**
     * 23 Dec 2026: the same rule outdoors. With a wall, boulder or trunk right behind Dink the arm collapsed to nothing and the frame was
     * drawn from inside his sleeve. It starts later than indoors (the doorway headroom rule owns arms of 70 cm and more) and never runs
     * while an authored exterior portal caps the arm.
     */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float OutdoorMinimumClearArm = 70.f;
    /** Outdoors a searched view keeps the eye this much farther from Dink's head than InteriorHeadClearance, so he is in the picture and drawn. */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float OutdoorHeadMargin = 25.f;
    /**
     * 23 Dec 2026: beside a boulder or a wall the pivot itself (Dink's own axis) can lie inside the camera hull, and then the arm's sweep
     * is stopped at its start whatever the pitch. The pivot is moved out of the hull first, by at most OutdoorMaximumPivotPush, and eases
     * back when he steps away. Zero wherever the pivot is clear.
     */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float OutdoorMaximumPivotPush = 80.f;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") FVector OutdoorPivotPush = FVector::ZeroVector;
    /**
     * With his back flat against a wall there is no view behind him at any pitch: the pivot also slides away from that wall, by up to
     * this much as the arm falls below OutdoorMinimumClearArm, so that the clearance rule finds a view down on him from in front of it.
     */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float OutdoorMaximumPivotSlide = 60.f;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") FVector OutdoorPivotSlide = FVector::ZeroVector;
    /** What the clearance rule applies now: pitch (degrees below the player's, <= 0), pivot lift (cm), the clear arm it found (cm). */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") float InteriorClearPitch = 0.f;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") float InteriorClearLift = 0.f;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") float InteriorClearArm = 0.f;
    /** Dink's body is not drawn for the play camera (its eye is inside InteriorHeadClearance of his head). */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") bool bInteriorHeroHidden = false;
    /**
     * A69 (30 Nov 2026): when Dink is moved in one step (a warp through a door, dink.Goto, a load) the play view cuts for
     * TeleportCutFrames frames: the renderer drops the old place's history, so eye adaptation starts at the new place's exposure
     * instead of easing for seconds from daylight into a dark room (the black second entering Ethel's house), and TAA / motion blur
     * do not smear the old view into the new one. A move of more than TeleportCutDistance in one tick, or a new warp, is a step.
     * Presentation only: nothing here touches Dink, his movement or the story.
     */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float TeleportCutDistance = 300.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") int32 TeleportCutFrames = 3;
    /** How many view cuts this camera has started (one per step; tests and dink.CameraProbe read it). */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") int32 TeleportCutCount = 0;
    /**
     * A61 / A69 (30 Nov 2026): indoors the eye stays over the room Dink stands in (DinkCameraRoom.h: the screen's solid hardness, the
     * open floor joined to Dink plus its furniture), at least InteriorRoomMargin inside it. The drawn walls have no camera collision,
     * so the arm used to pass through the wall behind him: the view showed the wall's dark outside (the black entry of Ethel's house)
     * or the room floating on the interior sheet's empty plane. The room limit counts as the arm's clear length for the A62 rule
     * (UpdateInteriorClearance): near a wall the camera looks down more steeply / from higher rather than leaving the room; what
     * remains caps the arm. Rooms whose open floor reaches the screen's edge, and screens without greybox hardness, are not limited.
     */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorRoomMargin = 20.f;
    /** By a drawn wall the camera first tries a view that still looks into the room: at most this much steeper (deg, <= 0), from a pivot
     *  raised up to InteriorMaximumClearLift, with an arm of at least InteriorRoomMinimumArm (cm); the A62 steep views come after. */
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorRoomMaximumExtraPitch = -20.f;
    UPROPERTY(EditAnywhere, Category="Dink|Camera") float InteriorRoomMinimumArm = 80.f;
    /** The arm length the room allows this tick (cm), or 0 when the room does not shorten the arm. */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") float InteriorRoomArmCap = 0.f;
    /** A closed room was found around Dink on this screen (the limit applies). */
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Dink|Camera") bool bInteriorRoomKnown = false;
    /** Is this world point over the room the camera keeps to (true when no room is known)? Tests and dink.CameraProbe use it. */
    bool IsOverRoom(const FVector& Point) const;
protected:
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
private:
    void SelectScreen(ADinkScreenVolume* Screen);
    void RestoreOccluders();
    void RestoreCamera();
    void UpdateFraming(float DeltaTime);
    void UpdateOutdoorHeadroom();
    void UpdateOutdoorPivotPush(float DeltaTime);
    double FloorPitchLimit = 90.;
    void UpdateInteriorClearance(float DeltaTime);
    void SetHeroHidden(bool bHidden);
    void ReleaseInteriorClearance();
    void UpdateTeleportCut(const APawn& Pawn);
    void UpdateRoom();
    /** The longest arm (<= Length) whose line from Pivot to its eye stays over the room, along rotation R with the arm's socket offset. */
    double RoomReach(const FVector& Pivot, const FRotator& R, double Length) const;
    bool IsOverRoomWithin(const FVector& Point, double Margin) const;
    bool CalculateFraming(float ShoulderY, const FMatrix& Projection, FVector2D& Shift) const;
    /** Fades the crowns between the camera and Dink (see DinkCameraFoliage.h); restores them when they are clear. */
    void UpdateFoliage(float DeltaTime);
    void GatherFoliage(const FVector& Here);
    bool FoliageSupported(UStaticMeshComponent& Component);
    bool BeginFoliageFade(FDinkFoliageFade& Entry);
    void EndFoliageFade(FDinkFoliageFade& Entry);
    void RestoreFoliage();
    UPROPERTY() TObjectPtr<USpringArmComponent> Arm;
    UPROPERTY() TObjectPtr<UCameraComponent> Camera;
    UPROPERTY() TArray<FDinkCameraOccluder> Occluders;
    UPROPERTY() TArray<FDinkFoliageFade> FoliageFades;
    struct FFoliageCandidate { TWeakObjectPtr<UStaticMeshComponent> Component; int32 Instance = INDEX_NONE; DinkCameraFoliage::FCrown Crown; };
    TArray<FFoliageCandidate> FoliageCandidates;
    TArray<TWeakObjectPtr<UStaticMeshComponent>> TallMeshes;
    double NextTallMeshScan = -1.;
    /** Base material path (lower case) -> its camera fade variant (camera_materials.json "foliage_variants"). */
    TMap<FString,FString> FoliageVariants;
    UPROPERTY() TMap<TObjectPtr<UMaterialInterface>,TObjectPtr<UMaterialInterface>> FoliageVariantByBase;
    TMap<TWeakObjectPtr<UMaterialInterface>,bool> FoliageMaterialSupported;
    FVector FoliageGatherOrigin = FVector(TNumericLimits<double>::Max());
    double FoliageGatherTime = -1.0;
    TWeakObjectPtr<ADinkScreenVolume> FoliageGatherScreen;
    TWeakObjectPtr<ADinkScreenVolume> CurrentScreen;
    TMap<FString,FString> MaterialVariants;
    TMap<int32,TArray<FVector2D>> RoomFloors;
    TMap<int32,double> RoomFloorHeights;
    FVector PreviousPawnLocation = FVector::ZeroVector;
    float ShoulderTargetSign = 1.f;
    float CurrentShoulderY = 45.f;
    bool bSnapFraming = true;
    FVector InteriorClearAppliedOffset = FVector::ZeroVector;
    FVector CutPawnLocation = FVector::ZeroVector;
    bool bCutHaveLocation = false;
    int32 CutWarpSerial = INDEX_NONE;
    int32 CutFramesLeft = 0;
    bool bSnapClearance = false;
    bool bShoulderDropped = false;
    TBitArray<> RoomPixels;
    bool bRoomDressed=false;   // the furniture of RoomScreen stood when its room was made
    TWeakObjectPtr<ADinkScreenVolume> RoomScreen;
    int32 RoomTries = 0;
    float OutdoorArm = 400.f;
    float UncappedOutdoorArm = 400.f;
    float OutdoorFOV = 90.f;
    FVector OutdoorPivot = FVector::ZeroVector;
    FVector OutdoorSocket = FVector::ZeroVector;
    bool bSelectedScreen = false;
    bool bAppliedCutaway = false;
    float ZoomOffset = 0.f;
};
