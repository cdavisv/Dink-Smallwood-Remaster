#include "Hardness/DinkRuntimeHardnessWorldSubsystem.h"
#include "Hardness/DinkRegisteredHardnessOwner.h"
#include "DinkPerfScope.h"
#include "Hardness/DinkHardnessFoundationSource.h"
#include "DinkArtSubsystem.h"
#include "DinkArtFamilySubsystem.h"
#include "Engine/StaticMesh.h"
#include "HAL/IConsoleManager.h"
#include "Misc/App.h"
#include "Hardness/DinkRuntimeHardnessSource.h"
#include "DinkGameplay.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Greybox/DinkScreenVolume.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"

#if PLATFORM_LINUX && !WITH_EDITOR
#include "DinkCollisionPages.h"
#include "HAL/PlatformFileManager.h"
#include "IPlatformFilePak.h"
#include "Misc/Paths.h"

static TAutoConsoleVariable<int32> CVarDinkCollisionPages(TEXT("dink.Perf.CollisionPages"), 1,
    TEXT("Keep up to 2 MiB of collision input pages resident during play on Linux. Set at startup."));

static TSharedPtr<FDinkCollisionPages> KeepCollisionPages(const TArray<FString>& Files)
{
    if (Files.IsEmpty() || !CVarDinkCollisionPages.GetValueOnGameThread()) return nullptr;
    auto* Paks = static_cast<FPakPlatformFile*>(FPlatformFileManager::Get().FindPlatformFile(FPakPlatformFile::GetTypeName()));
    if (!Paks) return nullptr;

    auto Pages = MakeShared<FDinkCollisionPages>();
    int32 Pinned = 0;
    for (const FString& File : Files)
    {
        TRefCountPtr<FPakFile> Pak;
        FPakEntry Entry;
        if (!Paks->FindFileInPakFiles(*File, &Pak, &Entry) || !Pak || Entry.Size <= 0 || Entry.Size > 2 * 1024 * 1024)
            continue;
        // Include the serialized header and the on-disk (possibly compressed)
        // payload. A missing or unpinnable entry uses the usual read path.
        const FString Path = FPaths::ConvertRelativePathToFull(Pak->GetFilename());
        if (Pages->Pin(TCHAR_TO_UTF8(*Path), Entry.Offset, Entry.GetSerializedSize(Pak->GetInfo().Version) + Entry.Size))
            ++Pinned;
    }
    UE_LOG(LogTemp, Display, TEXT("DINK HARDNESS: pinned %d/%d collision inputs (%lld KiB)"), Pinned, Files.Num(), (long long)(Pages->Bytes() / 1024));
    return Pages;
}
#endif

struct UDinkRuntimeHardnessWorldSubsystem::FEntry
{
    TSharedPtr<FDinkRegisteredHardnessOwner> Owner;
    TSharedPtr<FDinkHardnessFoundationSource> Source;
    TWeakObjectPtr<ADinkGreyboxScreen> Host;
    TWeakObjectPtr<ADinkScreenVolume> Volume;
};

bool UDinkRuntimeHardnessWorldSubsystem::DoesSupportWorldType(EWorldType::Type Type) const
{ return Type==EWorldType::Game || Type==EWorldType::PIE; }

void UDinkRuntimeHardnessWorldSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
    Super::Initialize(Collection);
    bHostIndexDirty=true;
    if(UWorld* World=GetWorld())
    {
        // Broadcast after every world subsystem has applied its startup art.
        World->OnWorldBeginPlay.AddUObject(this, &UDinkRuntimeHardnessWorldSubsystem::PreloadCollision);
        SpawnHandle=World->AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateWeakLambda(this,[this](AActor* Actor)
        { if(Actor&&Actor->IsA<ADinkGreyboxScreen>())bHostIndexDirty=true; }));
    }
    auto Dirty=[this](ULevel*,UWorld* InWorld){ if(InWorld==GetWorld())bHostIndexDirty=true; };
    LevelAddedHandle=FWorldDelegates::LevelAddedToWorld.AddWeakLambda(this,Dirty);
    LevelRemovedHandle=FWorldDelegates::LevelRemovedFromWorld.AddWeakLambda(this,Dirty);
}

void UDinkRuntimeHardnessWorldSubsystem::PreloadCollision()
{
    const auto* Preload = IConsoleManager::Get().FindConsoleVariable(TEXT("dink.PreloadScenery"));
    if (!FApp::CanEverRender() || !DinkPerf::FixesEnabled() || !Preload || !Preload->GetInt()) return;
    DINK_PERF_SCOPE(Dink_Hard_PreloadCollision);
    RebuildHostIndex();
    TSet<int32> Versioned;
    bool bTablesPrimed = false;
    TArray<FString> Inputs;
    for (const auto& Pair : HostIndex)
    {
        const auto* Host = Pair.Value.Get();
        if (!Host || !Host->ActorHasTag(TEXT("DinkHardnessWorldV1")) || Versioned.Contains(Pair.Key)) continue;
        if (Versioned.IsEmpty())
        {
            Inputs.Add(FDinkGameplayData::GetDataPath(TEXT("frames.csv")));
            Inputs.Add(FDinkGameplayData::GetDataPath(TEXT("placements.csv")));
        }
        Versioned.Add(Pair.Key);
        FDinkRuntimeHardnessSource Layer;
        FString Error;
        // Script main may select a different vision during this very entry.
        for (int32 Vision : {0, 1, 2})
        {
            const FString File = Vision == 0 ? FString::Printf(TEXT("Hardness/SCR_%03d_layers.json"), Pair.Key)
                : FString::Printf(TEXT("Hardness/SCR_%03d_v%d_layers.json"), Pair.Key, Vision);
            Inputs.Add(FDinkGameplayData::GetDataPath(*File));
            FDinkRuntimeHardnessSource::Load(Inputs.Last(), Vision, Layer, Error);
        }
        // Touch the individual descriptors while loading. Only the first
        // successful verification needs to warm the two shared CSV tables.
        FDinkHardnessFoundationSource Foundation;
        const FString Descriptor = FString::Printf(TEXT("Hardness/Foundations/SCR_%03d.json"), Pair.Key);
        Inputs.Add(FDinkGameplayData::GetDataPath(*Descriptor));
        if (FDinkHardnessFoundationSource::Load(Inputs.Last(), Pair.Key, Foundation, Error)
            && !bTablesPrimed) bTablesPrimed = Foundation.VerifyGameplayInputs(Error);
    }
#if PLATFORM_LINUX && !WITH_EDITOR
    CollisionPages = KeepCollisionPages(Inputs);
#endif
    // Preparation grants no capability. Entering a screen still validates its
    // current sources, placement, pose and physics policy before registration.
    const auto* Families = GetWorld()->GetSubsystem<UDinkArtFamilySubsystem>();
    if (!Families || Versioned.IsEmpty()) return;
    TMap<FString, int32> Demand;
    for (const auto& Rule : Families->GetCollisionFitRules())
        if (Versioned.Contains(Rule.Origin.Screen)) ++Demand.FindOrAdd(Rule.Mesh);
    for (const auto& Pair : Demand)
        if (auto* Mesh = FindObject<UStaticMesh>(nullptr, *Pair.Key))
            if (auto* Setup = Mesh->GetBodySetup()) PrimeCookedCopies(*Setup, Pair.Value);
}

void UDinkRuntimeHardnessWorldSubsystem::RebuildHostIndex() const
{
    HostIndex.Reset();
    if(UWorld* World=GetWorld())
        for(TActorIterator<ADinkGreyboxScreen> It(World);It;++It)HostIndex.Add(It->ScreenNumber,*It);
    bHostIndexDirty=false;
}

bool UDinkRuntimeHardnessWorldSubsystem::RequiresScreenCapability(int32 Screen) const
{
    if(!GetWorld())return false;
    if(bHostIndexDirty)RebuildHostIndex();
    bool bStale=false;
    for(auto It=HostIndex.CreateConstKeyIterator(Screen);It;++It)
    {
        const ADinkGreyboxScreen* Host=It.Value().Get();
        if(!Host||Host->ScreenNumber!=Screen){bStale=true;continue;}
        if(Host->ActorHasTag(TEXT("DinkHardnessWorldV1")))return true;
    }
    if(bStale)
    {
        // A host went away or was renumbered after the index was built: one full look, as before the index.
        RebuildHostIndex();
        for(auto It=HostIndex.CreateConstKeyIterator(Screen);It;++It)
            if(const ADinkGreyboxScreen* Host=It.Value().Get();Host&&Host->ActorHasTag(TEXT("DinkHardnessWorldV1")))return true;
    }
    // New Data alone MUST NOT change an old world's placement/main order.
    return false;
}

bool UDinkRuntimeHardnessWorldSubsystem::IsAuthoredCollisionScreen(int32 Screen) const
{
    const auto* Art=GetWorld()?GetWorld()->GetSubsystem<UDinkArtSubsystem>():nullptr;
    return Art && Art->UsesAuthoredCollision(Screen);
}

TSharedPtr<DinkHardness::PhysicsOwner> UDinkRuntimeHardnessWorldSubsystem::AcquireOrRearm(
    int32 Screen,int32 Vision,FString& Error)
{
    DINK_PERF_SCOPE(Dink_Hard_Acquire);
    auto Fail=[&Error](const TCHAR* Why)->TSharedPtr<DinkHardness::PhysicsOwner>{Error=Why;return nullptr;};
    UWorld* World=GetWorld();
    if(!IsInGameThread() || !World || !RequiresScreenCapability(Screen))return Fail(TEXT("no explicit runtime-hardness world capability"));
    const auto* Art=World->GetSubsystem<UDinkArtSubsystem>();
    if(!Art || !Art->HasCompletedInitialApplication())return Fail(TEXT("art collision application not complete; hold loading gate"));
    if(Art->UsesAuthoredCollision(Screen))return Fail(TEXT("authored collision screen excludes legacy proxy activation"));
    ADinkGreyboxScreen* Host=nullptr;ADinkScreenVolume* Volume=nullptr;
    for(TActorIterator<ADinkGreyboxScreen> It(World);It;++It)
        if(It->ScreenNumber==Screen && It->ActorHasTag(TEXT("DinkHardnessWorldV1")))
        {if(Host)return Fail(TEXT("ambiguous versioned hardness host"));Host=*It;}
    for(TActorIterator<ADinkScreenVolume> It(World);It;++It)
        if(It->ScreenNumber==Screen){if(Volume)return Fail(TEXT("ambiguous logical screen volume"));Volume=*It;}
    if(!Host || !Volume || !Host->CollisionSolid || !Host->CollisionLow)return Fail(TEXT("versioned screen components missing"));
    auto Source=MakeShared<FDinkHardnessFoundationSource>();
    const FString File=FDinkGameplayData::GetDataPath(*FString::Printf(TEXT("Hardness/Foundations/SCR_%03d.json"),Screen));
    // Both Create and RearmForScreenBuild call ValidateFoundation, which
    // verifies the current file bytes and live instances via the callback below.
    // Re-entry must also match the original descriptor, host and volume.
    if (!FDinkHardnessFoundationSource::Load(File, Screen, *Source, Error)) return nullptr;
    if(auto* Existing=Owners.Find(Screen))
    {
        const auto& Entry=**Existing;
        if(Entry.Host.Get()!=Host || Entry.Volume.Get()!=Volume || Entry.Source->SourceTextSha1!=Source->SourceTextSha1)
            return Fail(TEXT("hardness generation changed; explicit world rebuild required"));
        if(!Entry.Owner->RearmForScreenBuild(Vision,Error))return nullptr;
        return Entry.Owner;
    }
    const TWeakObjectPtr<UWorld> WeakWorld=World;
    const TWeakObjectPtr<ADinkGreyboxScreen> WeakHost=Host;
    const TWeakObjectPtr<ADinkScreenVolume> WeakVolume=Volume;
    FDinkHardnessWorldDefinition Definition;
    Definition.Host=Host;Definition.Screen=Volume;Definition.SolidPolicy=Host->CollisionSolid;
    Definition.LowPolicy=Host->CollisionLow;Definition.Vision=Vision;Definition.HeightCm=Source->HeightCm;
    Definition.ImmutableFloorFill.Add(Host->CollisionSolid);
    if(Host->CollisionLow->GetStaticMesh())Definition.ImmutableFloorFill.Add(Host->CollisionLow);
    Definition.IsAuthoredCollisionScreen=[WeakWorld,Screen] {
        const auto* Art=WeakWorld.IsValid()?WeakWorld->GetSubsystem<UDinkArtSubsystem>():nullptr;
        return !Art || !Art->HasCompletedInitialApplication() || Art->UsesAuthoredCollision(Screen);
    };
    Definition.VerifyImmutableFoundation=[Source,WeakHost,WeakVolume](FString& OutError) {
        if(!WeakHost.IsValid()||!WeakVolume.IsValid()){OutError=TEXT("foundation actor lifetime expired");return false;}
        return Source->VerifyGameplayInputs(OutError)&&Source->VerifyInstances(*WeakVolume.Get(),*WeakHost.Get(),OutError);
    };
    auto Owner=FDinkRegisteredHardnessOwner::Create(MoveTemp(Definition),Error);
    if(!Owner)return nullptr;
    auto Entry=MakeShared<FEntry>();Entry->Owner=Owner;Entry->Source=Source;Entry->Host=Host;Entry->Volume=Volume;
    Owners.Add(Screen,Entry);Error.Reset();return Owner;
}

void UDinkRuntimeHardnessWorldSubsystem::Deinitialize()
{
    for(auto& Pair:Owners)if(Pair.Value && Pair.Value->Owner)Pair.Value->Owner->InvalidateForScreenRebuild();
    Owners.Reset();
    CookedCopies.Reset();
    CollisionPages.Reset();
    if (UWorld* World = GetWorld()) World->OnWorldBeginPlay.RemoveAll(this);
    if(UWorld* World=GetWorld();World&&SpawnHandle.IsValid())World->RemoveOnActorSpawnedHandler(SpawnHandle);
    FWorldDelegates::LevelAddedToWorld.Remove(LevelAddedHandle);
    FWorldDelegates::LevelRemovedFromWorld.Remove(LevelRemovedHandle);
    HostIndex.Reset();bHostIndexDirty=true;
    Super::Deinitialize();
}
