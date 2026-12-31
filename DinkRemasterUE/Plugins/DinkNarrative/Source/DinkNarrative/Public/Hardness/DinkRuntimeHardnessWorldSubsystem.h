#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "DinkRuntimeHardnessWorldSubsystem.generated.h"
namespace DinkHardness { struct PhysicsOwner; }

/** Explicit new-world capability and retained physical owners. Sidecars alone
 * never opt a legacy world into different script/placement semantics. */
UCLASS()
class DINKNARRATIVE_API UDinkRuntimeHardnessWorldSubsystem : public UWorldSubsystem
{
    GENERATED_BODY()
public:
    bool RequiresScreenCapability(int32 Screen) const;
    bool IsAuthoredCollisionScreen(int32 Screen) const;
    TSharedPtr<DinkHardness::PhysicsOwner> AcquireOrRearm(int32 Screen, int32 Vision, FString& Error);
    /** Prime independent, single-use implicit meshes from an already cooked fit asset. */
    void PrimeCookedCopies(class UBodySetup& Source, int32 Count);
#if WITH_DEV_AUTOMATION_TESTS
    bool FinishCookedCopiesForTest(UBodySetup& Source);
#endif
    virtual void Initialize(FSubsystemCollectionBase& Collection) override;
    virtual void Deinitialize() override;
protected:
    virtual bool DoesSupportWorldType(EWorldType::Type WorldType) const override;
private:
    friend class UDinkHardnessPrismComponent;
    void PreloadCollision();
    TSharedPtr<class FDinkCollisionPages> CollisionPages;
    TMap<TWeakObjectPtr<UBodySetup>, TSharedPtr<struct FDinkCookedCopyPool>> CookedCopies;
    struct FEntry;
    TMap<int32,TSharedPtr<FEntry>> Owners;
    /** Screen hosts by screen number. GetHard asks RequiresScreenCapability for every pixel it reads, so the hosts are
     * indexed once instead of iterated per call; the marker tag itself is still read live on each query. The index is
     * rebuilt after a host spawns or a level is added to or removed from this world. */
    mutable TMultiMap<int32, TWeakObjectPtr<class ADinkGreyboxScreen>> HostIndex;
    mutable bool bHostIndexDirty = true;
    FDelegateHandle SpawnHandle, LevelAddedHandle, LevelRemovedHandle;
    void RebuildHostIndex() const;
};
