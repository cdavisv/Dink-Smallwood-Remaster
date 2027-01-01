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

	/** Dink's turn, degrees a second, and the angle at which he looks at the other one well enough. */
	static constexpr float DinkTurnRate = 260.f;
	static constexpr float DinkDeadBand = 6.f;
	/** Further apart than this it is no talk face to face any more, cm. */
	static constexpr double FarCm = 700.0;
	/** The other one goes on looking for a moment after the last words, s. */
	static constexpr float LingerSeconds = 1.f;

private:
	void Begin(int32 InstanceId);
	void End();
	static void SetBodyYaw(AActor& Actor, bool bFace, const FVector& Towards);

	int32 SeenSerial = -1;
	int32 Instance = 0, Handle = 0;
	TWeakObjectPtr<AActor> Other;
	FVector OtherAt = FVector::ZeroVector, DinkAt = FVector::ZeroVector;
	int32 OtherDir = 0, DinkDir = 0;
	bool bOtherFree = false, bDinkFree = false;
	float Quiet = 0.f;
};
