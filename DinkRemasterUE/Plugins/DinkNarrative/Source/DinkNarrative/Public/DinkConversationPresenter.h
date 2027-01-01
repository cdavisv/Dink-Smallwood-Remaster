#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinkConversationPresenter.generated.h"

class AActor;

/**
 * Two people who talk look at each other. A 1997 sprite has four or eight pictures and keeps the one it stood with: whoever
 * Dink spoke to from the side answered the wall. In a talk the player starts, the drawn body of the other one turns to Dink,
 * and Dink turns to them; when the talk is over the other one turns back.
 *
 * Presentation only: the sprites' directions, places and the random stream are never written, and nothing runs in a process
 * that cannot render. The script wins: once it turns or walks one of the two, that one is left alone for the rest of the
 * talk, and the player's own keys always win over Dink's turn. dink.TalkFacing 0: off.
 *
 * The camera comes along: whoever was spoken to from the side, or walked up to straight ahead, stood beside the picture or
 * behind Dink's back. The view turns gently until the other one is seen next to Dink, and leaves it to the player for the
 * rest of the talk as soon as he looks around himself. dink.TalkCamera 0: off.
 */
UCLASS()
class DINKNARRATIVE_API UDinkConversationPresenter : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** One pass. Tests call it. */
	void Present(float DeltaTime);
	bool IsTalking() const { return Handle != 0; }

	/** The yaw after one step from Yaw to Wanted: nothing within DeadBand (a glance is enough), else at most Rate degrees a second. */
	static float StepYaw(float Yaw, float Wanted, float DeadBand, float Rate, float DeltaTime);

	/**
	 * How far the other one is out of place in the picture, degrees: 0 when seen beside Dink and well inside the picture. Both
	 * angles are measured from the middle of the picture to the right.
	 */
	static float ViewError(float OtherAngle, float DinkAngle, float Clear = 15.f);
	/**
	 * The angle between the two to ask for, degrees. However the view circles Dink, two who stand TalkCm apart are never seen
	 * further apart than asin(TalkCm / ViewCm): from far away a part of that has to do, or the view would circle for ever.
	 */
	static float ClearAngle(float TalkCm, float ViewCm);
	/**
	 * The smallest turn of the view, degrees to the right, after which both are seen, the other one preferably from the front
	 * (BackCost); 0 when they are now. Talk: from Dink to the other one on the ground, cm. The view circles Dink ViewCm away and sees him DinkAngle from the middle of the picture.
	 * Worked out once as a talk begins: following the error frame by frame turned the wrong way while the other one stood
	 * between the view and Dink, and never rested where the two could not be seen far enough apart (review of PR #309).
	 */
	static float PlanTurn(const FVector2D& Talk, float ViewYaw, float ViewCm, float DinkAngle);

	/** Dink's turn, degrees a second, and the angle at which he looks at the other one well enough. */
	static constexpr float DinkTurnRate = 260.f;
	static constexpr float DinkDeadBand = 6.f;
	/** Further apart than this it is no talk face to face any more, cm. */
	static constexpr double FarCm = 700.0;
	/** The other one goes on looking for a moment after the last words, s. */
	static constexpr float LingerSeconds = 1.f;
	/** The view's turn: fastest, degrees a second, and the time it takes to get going, s. */
	static constexpr float ViewTurnRate = 80.f;
	static constexpr float ViewEaseSeconds = .6f;
	/** Degrees more the view turns to see the other one's face instead of the back of his head. */
	static constexpr float BackCost = 60.f;

private:
	void Begin(int32 InstanceId);
	void End();
	void TurnView(AActor& Hero, const AActor& Actor, float DeltaTime);
	static void SetBodyYaw(AActor& Actor, bool bFace, const FVector& Towards);

	int32 SeenSerial = -1;
	int32 Instance = 0, Handle = 0;
	TWeakObjectPtr<AActor> Other;
	FVector OtherAt = FVector::ZeroVector, DinkAt = FVector::ZeroVector;
	int32 OtherDir = 0, DinkDir = 0;
	bool bOtherFree = false, bDinkFree = false;
	float Quiet = 0.f;
	bool bViewFree = false;
	float ViewAge = 0.f, ViewTurn = 0.f;
	FRotator ViewSet = FRotator::ZeroRotator;
};
