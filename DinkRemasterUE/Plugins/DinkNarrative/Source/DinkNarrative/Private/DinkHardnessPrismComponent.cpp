#include "Hardness/DinkHardnessPrismComponent.h"
#include "Hardness/DinkHardnessShell.h"
#include "Hardness/DinkFamilyCollisionFit.h"
#include "Hardness/DinkFamilyFitMath.h"
#include "Hardness/DinkRuntimeHardnessWorldSubsystem.h"
#include "Tasks/Task.h"
#include "Tasks/Pipe.h"
#include "DinkPerfScope.h"
#include "Chaos/TriangleMeshImplicitObject.h"
#include "Engine/World.h"
#include "PhysicsEngine/BodySetup.h"
#include "Physics/PhysicsInterfaceCore.h"
#include "Physics/PhysScene.h"
#include "Physics/Experimental/PhysScene_Chaos.h"

namespace
{
DinkCookedMeshIdentity::Snapshot CookedIdentity(const Chaos::FTriangleMeshImplicitObject& Mesh)
{
    DinkCookedMeshIdentity::Snapshot Result;
    const auto& Positions = Mesh.Particles().AllX();
    const auto& Indices = Mesh.Elements();
    Result.LargeIndices = Indices.RequiresLargeIndices();
    Result.Faces.reserve(Indices.GetNumTriangles());
    // Chaos stores contiguous float32 triples. Preserve every bit, including
    // signed zero, without calling the exported particle accessor per axis.
    static_assert(sizeof(Positions[0]) == sizeof(DinkCookedMeshIdentity::ParticleBits));
    Result.Particles.resize(Positions.Num());
    if (Positions.Num()) FMemory::Memcpy(Result.Particles.data(), Positions.GetData(), Positions.Num() * sizeof(Positions[0]));
    auto Read=[&](const auto& Elements)
    {
        int32 Number=0;
        for(const auto& Triangle:Elements)
        {
            DinkCookedMeshIdentity::Face Item;
            for(int32 Corner=0;Corner<3;++Corner)Item.Indices[Corner]=uint32(Triangle[Corner]);
            Item.Material=Mesh.GetMaterialIndex(Number);Item.ExternalFace=Mesh.GetExternalFaceIndexFromInternal(Number++);
            Result.Faces.push_back(Item);
        }
    };
    if (Result.LargeIndices) Read(Indices.GetLargeIndexBuffer()); else Read(Indices.GetSmallIndexBuffer());
    return Result;
}
bool MatchesCookedIdentity(const DinkCookedMeshIdentity::Snapshot& Frozen,
                           const Chaos::FTriangleMeshImplicitObject& Mesh)
{
    DINK_PERF_SCOPE(Dink_Hard_MatchCookedIdentity);
    // Called from readiness/commit paths: stream fixed values, allocate nothing.
    const auto& Positions = Mesh.Particles().AllX();
    const auto& Indices = Mesh.Elements();
    if (Frozen.LargeIndices != Indices.RequiresLargeIndices() ||
        Frozen.Particles.size() != SIZE_T(Positions.Num()) || Frozen.Particles.empty() ||
        Frozen.Faces.size() != SIZE_T(Indices.GetNumTriangles()) ||
        FMemory::Memcmp(Frozen.Particles.data(), Positions.GetData(), Positions.Num() * sizeof(Positions[0])) != 0) return false;
    auto Match=[&](const auto& Elements)
    {
        int32 Number=0;
        for(const auto& Triangle:Elements)
        {
            const auto& Item=Frozen.Faces[Number];
            for(int32 Corner=0;Corner<3;++Corner)if(Item.Indices[Corner]!=uint32(Triangle[Corner]))return false;
            if(Item.Material!=Mesh.GetMaterialIndex(Number) || Item.ExternalFace!=Mesh.GetExternalFaceIndexFromInternal(Number))return false;
            ++Number;
        }
        return true;
    };
    return Frozen.LargeIndices ? Match(Indices.GetLargeIndexBuffer()) : Match(Indices.GetSmallIndexBuffer());
}
}

// Face order may change when copying. Exact associations guarantee the
// same referenced particle set, so these immutable extrema apply to every
// admitted copy. Never substitute a hull for the actual collision shape.
struct FDinkCookedBounds
{
    TArray<int32> Referenced;
    TArray<FVector2D> Outline;
    FBox All = FBox(ForceInit), Used = FBox(ForceInit);

    FDinkCookedBounds(const DinkCookedMeshIdentity::Snapshot& Source,
                      const Chaos::FTriangleMeshImplicitObject& Original)
    {
        const auto& Positions = Original.Particles().AllX();
        TBitArray<> Marked(false, Positions.Num());
        for (const auto& Face : Source.Faces)
            for (uint32 Index : Face.Indices) Marked[Index] = true;
        std::vector<DinkFamilyFit::Point> XY;
        const int32 Count = Marked.CountSetBits();
        XY.reserve(Count);
        Referenced.Reserve(Count);
        for (int32 I = 0; I < Positions.Num(); ++I)
        {
            const FVector P(Positions[I]);
            All += P;
            if (!Marked[I]) continue;
            Used += P;
            Referenced.Add(I);
            XY.push_back({P.X, P.Y});
        }
        if (auto Hull = DinkFamilyFit::ConvexHull(std::move(XY)))
            for (const auto& P : *Hull) Outline.Emplace(P.X, P.Y);
    }
};

// A private, never-registered seed is the only geometry read by background
// tasks. No worker reads a UObject, live physics body, or world state.
struct FDinkCookedCopyPool
{
    struct FSeed
    {
        Chaos::FTriangleMeshImplicitObjectPtr Mesh;
        TSharedPtr<const DinkCookedMeshIdentity::Snapshot> Original;
    };
    struct FReady
    {
        Chaos::FTriangleMeshImplicitObjectPtr Mesh;
        TSharedPtr<const DinkCookedMeshIdentity::Snapshot> SourceEpoch;
        std::optional<DinkCookedMeshIdentity::Snapshot> OwnedEpoch;
        TSharedPtr<const FDinkCookedBounds> Bounds;

        bool Admit(TSharedPtr<const DinkCookedMeshIdentity::Snapshot> FrozenSource,
                   Chaos::FTriangleMeshImplicitObject& Copy)
        {
            auto Owned = CookedIdentity(Copy);
            if (!FrozenSource || !DinkCookedMeshIdentity::SameAssociations(*FrozenSource, Owned)) return false;
            Mesh = Chaos::FTriangleMeshImplicitObjectPtr(&Copy);
            SourceEpoch = MoveTemp(FrozenSource);
            OwnedEpoch = MoveTemp(Owned);
            return true;
        }
    };
    TSharedRef<FSeed, ESPMode::ThreadSafe> Seed = MakeShared<FSeed, ESPMode::ThreadSafe>();
    TSharedPtr<const FDinkCookedBounds> Bounds;
    // A crowded entrance can consume all nine slots at once. Rebuild one
    // spatial tree at a time instead of competing with that frame on nine cores.
    UE::Tasks::FPipe Builder{TEXT("Dink fitted collision copies")};
    TArray<UE::Tasks::TTask<FReady>> Slots;
    FGuid Guid;
    const Chaos::FTriangleMeshImplicitObject* Original = nullptr;
    bool bDoubleSided = false;

    ~FDinkCookedCopyPool()
    {
        // Drain only on world teardown, before the module can unload.
        Builder.WaitUntilEmpty();
    }

    UE::Tasks::TTask<FReady> Refill()
    {
        return Builder.Launch(TEXT("DinkHardnessPrismCopy"), [Data = Seed]()
        {
            FReady Result;
            auto Copied = Data->Mesh->DeepCopyGeometry();
            auto* Copy = Copied ? Copied->AsA<Chaos::FTriangleMeshImplicitObject>() : nullptr;
            if (Copy && Copy != Data->Mesh.GetReference()) Result.Admit(Data->Original, *Copy);
            return Result;
        }, UE::Tasks::ETaskPriority::BackgroundNormal);
    }

    FReady Take(const UBodySetup& Source)
    {
        if (Guid != Source.BodySetupGuid || bDoubleSided != Source.bDoubleSidedGeometry ||
            Original != Source.TriMeshGeometries[0].GetReference()) return {};
        for (auto& Slot : Slots)
        {
            if (!Slot.IsCompleted()) continue;
            FReady Ready = MoveTemp(Slot.GetResult());
            Slot = Refill();
            if (!Ready.SourceEpoch || !MatchesCookedIdentity(*Ready.SourceEpoch, *Original)) return {};
            Ready.Bounds = Bounds;
            // Stock registration can initialize the source cull flag after warmup.
            Ready.Mesh->SetCullsBackFaceRaycast(Original->GetCullsBackFaceRaycast());
            return Ready;
        }
        return {};
    }
};

void UDinkRuntimeHardnessWorldSubsystem::PrimeCookedCopies(UBodySetup& Source, int32 Count)
{
    if (!IsInGameThread() || !Chaos::TriMeshPerPolySupport || Count < 1 || CookedCopies.Contains(&Source) ||
        Source.CollisionTraceFlag != CTF_UseComplexAsSimple || !Source.bCreatedPhysicsMeshes ||
        Source.bFailedToCreatePhysicsMeshes || Source.TriMeshGeometries.Num() != 1 || !Source.TriMeshGeometries[0]) return;
    // The busiest imported screen has nine barrel placements. Bound the
    // total across meshes even if a new family policy contains many variants.
    int32 Remaining = 9;
    for (const auto& Pair : CookedCopies) Remaining -= Pair.Value->Slots.Num();
    if (Remaining <= 0) return;
    auto Pool = MakeShared<FDinkCookedCopyPool>();
    Pool->Guid = Source.BodySetupGuid;
    Pool->bDoubleSided = Source.bDoubleSidedGeometry;
    Pool->Original = Source.TriMeshGeometries[0].GetReference();
    auto Copied = Pool->Original->DeepCopyGeometry();
    auto* Copy = Copied ? Copied->AsA<Chaos::FTriangleMeshImplicitObject>() : nullptr;
    if (!Copy || Copy == Pool->Original) return;
    Pool->Seed->Mesh = Chaos::FTriangleMeshImplicitObjectPtr(Copy);
    Pool->Seed->Original = MakeShared<DinkCookedMeshIdentity::Snapshot>(CookedIdentity(*Pool->Original));
    if (!DinkCookedMeshIdentity::ValidIndices(*Pool->Seed->Original)) return;
    Pool->Bounds = MakeShared<FDinkCookedBounds>(*Pool->Seed->Original, *Pool->Original);
    for (int32 I = 0; I < FMath::Min(Count, Remaining); ++I) Pool->Slots.Add(Pool->Refill());
    CookedCopies.Add(&Source, MoveTemp(Pool));
}

#if WITH_DEV_AUTOMATION_TESTS
bool UDinkRuntimeHardnessWorldSubsystem::FinishCookedCopiesForTest(UBodySetup& Source)
{
    const auto* Pool = CookedCopies.Find(&Source);
    if (!Pool) return false;
    for (auto& Slot : (*Pool)->Slots)
        if (!Slot.GetResult().OwnedEpoch) return false;
    return !(*Pool)->Slots.IsEmpty();
}
#endif

UDinkHardnessPrismComponent::UDinkHardnessPrismComponent(const FObjectInitializer& Initializer)
    : Super(Initializer)
{
    bAlwaysCreatePhysicsState = true;
    BodyInstance.bAutoWeld = false;
    bUseArchetypeBodySetup = false;
    SetMobility(EComponentMobility::Static);
    SetGenerateOverlapEvents(false);
    SetCanEverAffectNavigation(false);
    SetVisibility(false); SetHiddenInGame(true); SetCastShadow(false);
}

bool UDinkHardnessPrismComponent::PrepareGeometry(const TArray<TArray<FVector>>& Prisms,
                                                 const UPrimitiveComponent& Reference)
{
    DINK_PERF_SCOPE(Dink_Hard_PrismGeometry);
    if (IsRegistered() || ShapeBodySetup || Prisms.IsEmpty() || Reference.GetGenerateOverlapEvents()) return false;
    const FBodyInstance* ReferenceBody = Reference.GetBodyInstance();
    if (!ReferenceBody || ReferenceBody->bSimulatePhysics || Reference.GetCollisionEnabled() != ECollisionEnabled::QueryAndPhysics) return false;
    TArray<FVector3f> Vertices;
    TArray<Chaos::TVec3<int32>> Indices;
    for (const auto& Prism : Prisms)
    {
        if (Prism.Num()!=8) return false;
        std::array<DinkHardness::ShellPoint,8> P;
        for(unsigned I=0;I<8;++I) P[I]={float(Prism[I].X),float(Prism[I].Y),float(Prism[I].Z)};
        const auto Shell=DinkHardness::OpenPrismShell(P);
        if(!Shell) return false;
        for(const auto& Triangle:*Shell)
        {
            const int32 First=Vertices.Num();
            for(const auto& Point:Triangle) Vertices.Add(FVector3f(Point.X,Point.Y,Point.Z));
            Indices.Add(Chaos::TVec3<int32>(First,First+1,First+2));
        }
    }
    Chaos::FTriangleMeshImplicitObject::ParticlesType Particles;
    Particles.AddParticles(Vertices.Num());
    FBox Bounds(ForceInit);
    for(int32 I=0;I<Vertices.Num();++I) { Particles.SetX(I,Vertices[I]); Bounds+=FVector(Vertices[I]); }
    TArray<uint16> Materials; Materials.Init(0,Indices.Num());
    Chaos::FTriangleMeshImplicitObjectPtr Mesh(new Chaos::FTriangleMeshImplicitObject(
        MoveTemp(Particles),MoveTemp(Indices),MoveTemp(Materials),nullptr,nullptr,false));
    if(Mesh->Elements().GetNumTriangles()!=Prisms.Num()*10) return false;
    UBodySetup* Setup=NewObject<UBodySetup>(this,NAME_None,RF_Transient);
    Setup->CollisionTraceFlag=CTF_UseComplexAsSimple;
    if(const UBodySetup* RefSetup=ReferenceBody->GetBodySetup()) Setup->bDoubleSidedGeometry=RefSetup->bDoubleSidedGeometry;
    Setup->TriMeshGeometries.Add(MoveTemp(Mesh));
    Setup->bCreatedPhysicsMeshes=true; // actual runtime triangle object above; not a cooked-asset claim
    Setup->bFailedToCreatePhysicsMeshes=false;
    BodyInstance.SetObjectType(Reference.GetCollisionObjectType());
    BodyInstance.CopyRuntimeBodyInstancePropertiesFrom(ReferenceBody);
    BodyInstance.SetPhysMaterialOverride(ReferenceBody->GetSimplePhysicalMaterial());
    // Only this new, unregistered body is disabled. bAlwaysCreatePhysicsState
    // requests an actual inert representation; missing bodies fail preparation.
    BodyInstance.SetCollisionEnabled(ECollisionEnabled::NoCollision,false);
    bDesiredNavigation=Reference.CanEverAffectNavigation();
    CanCharacterStepUpOn=Reference.CanCharacterStepUpOn;
    LocalGeometryBounds=Bounds; ShapeBodySetup=Setup;
    return true;
}

bool UDinkHardnessPrismComponent::PrepareCookedMeshGeometry(UBodySetup& Source, const UPrimitiveComponent& Reference,
    const FDinkFamilyCollisionFitCandidate* Fit)
{
    DINK_PERF_SCOPE(Dink_Hard_PrepareCookedMesh);
    if(IsRegistered() || ShapeBodySetup || Source.CollisionTraceFlag!=CTF_UseComplexAsSimple ||
       Source.TriMeshGeometries.Num()!=1 || !Source.TriMeshGeometries[0] || !Source.bCreatedPhysicsMeshes ||
       Source.bFailedToCreatePhysicsMeshes || Reference.GetGenerateOverlapEvents())return false;
    const auto* Body=Reference.GetBodyInstance();
    if(!Body || Body->bSimulatePhysics || Reference.GetCollisionEnabled()!=ECollisionEnabled::QueryAndPhysics)return false;
    auto* Setup=NewObject<UBodySetup>(this,NAME_None,RF_Transient);
    Setup->CollisionTraceFlag=CTF_UseComplexAsSimple;
    Setup->bDoubleSidedGeometry=Source.bDoubleSidedGeometry;
    // Engine registration writes the implicit's cull flag. Never share that
    // mutable cache with the source asset. Installed DeepCopyGeometry preserves
    // particles/elements/materials/remaps; it does not cook/reconstruct faces.
    if(!Chaos::TriMeshPerPolySupport)return false; // required to retain an existing vertex remap
    FDinkCookedCopyPool::FReady Ready;
    if (IsInGameThread() && DinkPerf::FixesEnabled() && GetWorld())
        if (auto* Runtime = GetWorld()->GetSubsystem<UDinkRuntimeHardnessWorldSubsystem>())
            if (const auto* Pool = Runtime->CookedCopies.Find(&Source)) Ready = (*Pool)->Take(Source);
    if (!Ready.OwnedEpoch)
    {
        DINK_PERF_SCOPE(Dink_Hard_CopyOnEntry);
        auto Copied = Source.TriMeshGeometries[0]->DeepCopyGeometry();
        auto* Fresh = Copied ? Copied->AsA<Chaos::FTriangleMeshImplicitObject>() : nullptr;
        if (!Fresh || Fresh == Source.TriMeshGeometries[0].GetReference()) return false;
        auto Snapshot = MakeShared<DinkCookedMeshIdentity::Snapshot>(CookedIdentity(*Source.TriMeshGeometries[0]));
        if (!Ready.Admit(MoveTemp(Snapshot), *Fresh)) return false;
    }
    const auto* Copy = Ready.Mesh.GetReference();
    Setup->TriMeshGeometries.Add(MoveTemp(Ready.Mesh));
    CookedSource=&Source;SourceRawCullBeforeRegistration=Source.TriMeshGeometries[0]->GetCullsBackFaceRaycast();
    Setup->bCreatedPhysicsMeshes=true;Setup->bFailedToCreatePhysicsMeshes=false;
    FBox Bounds = Ready.Bounds ? Ready.Bounds->All : FBox(ForceInit);
    if (!Bounds.IsValid)
        for (const auto& Position : Copy->Particles().AllX()) Bounds += FVector(Position);
    if(!Bounds.IsValid)return false;
    BodyInstance.SetObjectType(Reference.GetCollisionObjectType());
    BodyInstance.CopyRuntimeBodyInstancePropertiesFrom(Body);
    BodyInstance.SetPhysMaterialOverride(Body->GetSimplePhysicalMaterial());
    BodyInstance.SetCollisionEnabled(ECollisionEnabled::NoCollision,false);
    bDesiredNavigation=Reference.CanEverAffectNavigation();CanCharacterStepUpOn=Reference.CanCharacterStepUpOn;
    LocalGeometryBounds=Bounds;ShapeBodySetup=Setup;
    // CopySlowImpl legitimately rebuilds BVH face order. Verify every exact
    // association BEFORE publishing an admitted pair of ordered epoch snapshots.
    PreparedSourceGuid=Source.BodySetupGuid;PreparedSourceDoubleSided=Source.bDoubleSidedGeometry;
    PreparedSourceImplicit=Source.TriMeshGeometries[0].GetReference();PreparedOwnedImplicit=Copy;PreparedOwnedSetup=Setup;
    // The validated fit already projects every referenced vertex. Extrema
    // over the convex hull and the exact Z range are the world-space box.
    if (Fit && Fit->Geometry && Fit->Geometry->BodySetup.Get() == &Source)
    {
        FittedPose = Fit->ProposedWorld;
        for (const FVector2D& Point : Fit->WorldFootprint)
        {
            FittedBounds += FVector(Point, Fit->MinWorldZ);
            FittedBounds += FVector(Point, Fit->MaxWorldZ);
        }
    }
    CookedBounds = MoveTemp(Ready.Bounds);
    SourceEpoch = MoveTemp(Ready.SourceEpoch);
    OwnedEpoch = MoveTemp(Ready.OwnedEpoch);
    // Take checked the current source against the frozen seed. The private
    // copy is exclusively ours since admission. Fresh copies admitted both
    // snapshots above. No registration or physics handoff has happened yet.
    return MatchesCookedSetup(Source);
}

bool UDinkHardnessPrismComponent::MatchesCookedSetup(const UBodySetup& Source) const
{
    if(!ShapeBodySetup || ShapeBodySetup==&Source || Source.TriMeshGeometries.Num()!=1 ||
       ShapeBodySetup->TriMeshGeometries.Num()!=1 || !Source.TriMeshGeometries[0] || !ShapeBodySetup->TriMeshGeometries[0] ||
       ShapeBodySetup->bDoubleSidedGeometry!=Source.bDoubleSidedGeometry)return false;
    const auto& A=*Source.TriMeshGeometries[0];const auto& B=*ShapeBodySetup->TriMeshGeometries[0];
    if(&A==&B || A.Particles().Size()!=B.Particles().Size() ||
       A.Elements().RequiresLargeIndices()!=B.Elements().RequiresLargeIndices() ||
       A.Elements().GetNumTriangles()!=B.Elements().GetNumTriangles() ||
       B.GetCullsBackFaceRaycast()!=(IsRegistered()?!Source.bDoubleSidedGeometry:SourceRawCullBeforeRegistration))return false;
    if(CookedSource.Get()!=&Source || PreparedOwnedSetup.Get()!=ShapeBodySetup ||
       Source.BodySetupGuid!=PreparedSourceGuid || Source.bDoubleSidedGeometry!=PreparedSourceDoubleSided ||
       &A!=PreparedSourceImplicit || &B!=PreparedOwnedImplicit ||
       !SourceEpoch || !OwnedEpoch)return false;
    return true;
}

bool UDinkHardnessPrismComponent::ValidateCookedMeshGeometry(const UBodySetup& Source) const
{
    const FCookedBody Pair(this, &Source);
    return ValidateCookedBatch(MakeArrayView(&Pair, 1));
}

bool UDinkHardnessPrismComponent::ValidateCookedBatch(TConstArrayView<FCookedBody> Bodies)
{
    // This witness lives only for this uninterrupted pass. Preparation and
    // commit each start with an empty witness, even for the same body set.
    const Chaos::FTriangleMeshImplicitObject* LastSource = nullptr;
    const DinkCookedMeshIdentity::Snapshot* LastEpoch = nullptr;
    for (const auto& Pair : Bodies)
    {
        const auto* C = Pair.Key;
        if (!C || !Pair.Value || !C->MatchesCookedSetup(*Pair.Value)) return false;
        if (LastSource != C->PreparedSourceImplicit || LastEpoch != C->SourceEpoch.Get())
        {
            LastSource = C->PreparedSourceImplicit;
            LastEpoch = C->SourceEpoch.Get();
            if (!MatchesCookedIdentity(*LastEpoch, *LastSource)) return false;
        }
        // Every owned mesh remains independent and must match its own order.
        if (!MatchesCookedIdentity(*C->OwnedEpoch, *C->PreparedOwnedImplicit)) return false;
    }
    return true;
}

bool UDinkHardnessPrismComponent::FinalizeRegisteredPreparation(const UPrimitiveComponent& Reference)
{
    return ConfigureRegisteredInert(Reference) &&
        (!PreparedOwnedImplicit || (CookedSource.IsValid() && ValidateCookedMeshGeometry(*CookedSource.Get())));
}

bool UDinkHardnessPrismComponent::ConfigureRegisteredInert(const UPrimitiveComponent& Reference)
{
    if (!ValidateRegisteredInert() || !GetWorld() || !Reference.GetBodyInstance()) return false;
    // Check registration and cull policy on both sides of the filter update.
    // A configured shape is still inert. Readiness requires the geometry pass.
    if (PreparedOwnedImplicit && !CookedSource.IsValid()) return false;
    if(CookedSource.IsValid() &&
       (!MatchesCookedSetup(*CookedSource.Get()) ||
        CookedSource->TriMeshGeometries[0]->GetCullsBackFaceRaycast()!=SourceRawCullBeforeRegistration))return false;
    bool Configured=false;
    // Supported profile restoration updates the actual triangle filters. It may
    // allocate, so stays in PREPARATION. Nested writer locks are recursive in
    // installed default editor/game Chaos locks (Framework/Threading.h).
    FPhysicsCommand::ExecuteWrite(GetWorld()->GetPhysicsScene(),[&]() {
        BodyInstance.CopyRuntimeBodyInstancePropertiesFrom(Reference.GetBodyInstance());
        const auto Actor=BodyInstance.GetPhysicsActorHandle();
        TArray<FPhysicsShapeHandle> Shapes;
        FPhysicsInterface::GetAllShapes_AssumedLocked(Actor,Shapes);
        for(const auto& Shape:Shapes)
        {
            FPhysicsInterface::SetIsQueryShape(Shape,false);
            FPhysicsInterface::SetIsSimulationShape(Shape,false);
        }
        GetWorld()->GetPhysicsScene()->UpdateActorInAccelerationStructure(Actor);
        Configured=Shapes.Num()==1;
    });
    return Configured && ValidateRegisteredInert() &&
        (!PreparedOwnedImplicit || (CookedSource.IsValid() && MatchesCookedSetup(*CookedSource.Get()) &&
         CookedSource->TriMeshGeometries[0]->GetCullsBackFaceRaycast()==SourceRawCullBeforeRegistration));
}

void UDinkHardnessPrismComponent::UpdateBodySetup() {}
FBoxSphereBounds UDinkHardnessPrismComponent::CalcBounds(const FTransform& LocalToWorld) const
{
    if (CookedSource.IsValid() && ShapeBodySetup && ShapeBodySetup->TriMeshGeometries.Num()==1 &&
        ShapeBodySetup->TriMeshGeometries[0])
    {
        // The cooked copy is installed before registration. Transform its triangle
        // vertices so an angled barrel does not inherit its rotated local AABB.
        const auto& Mesh=*ShapeBodySetup->TriMeshGeometries[0];
        DINK_PERF_SCOPE(Dink_Hard_FittedBounds);
        if (PreparedOwnedImplicit == &Mesh)
        {
            // Registration requests local as well as world bounds. Translation
            // alone does not change the extrema relative to the component pivot.
            if (CookedBounds && CookedBounds->Used.IsValid && LocalToWorld.GetRotation() == FQuat::Identity &&
                LocalToWorld.GetScale3D() == FVector::OneVector)
                return FBoxSphereBounds(CookedBounds->Used.ShiftBy(LocalToWorld.GetTranslation()));
            if (FittedBounds.IsValid && LocalToWorld.GetRotation() == FittedPose.GetRotation() &&
                LocalToWorld.GetScale3D() == FittedPose.GetScale3D())
                return FBoxSphereBounds(FittedBounds.ShiftBy(LocalToWorld.GetTranslation() - FittedPose.GetTranslation()));
        }
        FBox WorldBounds(ForceInit);
        if (CookedBounds && PreparedOwnedImplicit == &Mesh && OwnedEpoch &&
            OwnedEpoch->Particles.size() == SIZE_T(Mesh.Particles().Size()))
        {
            const FMatrix Matrix = LocalToWorld.ToMatrixWithScale();
            // Converting the relative rotation through a rotator can change
            // quaternion bits. For an upright pose, XY extrema still lie on
            // the same local outline and Z is independent of horizontal axes.
            const FQuat Q = LocalToWorld.GetRotation();
            if (Q.X == 0. && Q.Y == 0. && !CookedBounds->Outline.IsEmpty())
            {
                for (const auto& P : CookedBounds->Outline)
                    WorldBounds += FVector(Matrix.TransformPosition(FVector(P, CookedBounds->Used.Min.Z)));
                WorldBounds += FVector(Matrix.TransformPosition(FVector(CookedBounds->Outline[0], CookedBounds->Used.Max.Z)));
                return FBoxSphereBounds(WorldBounds);
            }
            DINK_PERF_SCOPE(Dink_Hard_TiltedBounds);
            const auto& Positions = Mesh.Particles().AllX();
            for (int32 I : CookedBounds->Referenced)
                WorldBounds += FVector(Matrix.TransformPosition(FVector(Positions[I])));
            return FBoxSphereBounds(WorldBounds);
        }
        auto AddVertices=[&](const auto& Triangles)
        {
            for(const auto& Triangle:Triangles)
                for(int32 Corner=0;Corner<3;++Corner)
                    WorldBounds+=LocalToWorld.TransformPosition(FVector(Mesh.Particles().GetX(Triangle[Corner])));
        };
        if(Mesh.Elements().RequiresLargeIndices())AddVertices(Mesh.Elements().GetLargeIndexBuffer());
        else AddVertices(Mesh.Elements().GetSmallIndexBuffer());
        if(WorldBounds.IsValid)return FBoxSphereBounds(WorldBounds);
    }
    return FBoxSphereBounds(LocalGeometryBounds).TransformBy(LocalToWorld);
}

bool UDinkHardnessPrismComponent::ValidateRegisteredInert() const
{
    if(!IsRegistered() || !IsPhysicsStateCreated() || !ShapeBodySetup || ShapeBodySetup->TriMeshGeometries.Num()!=1 ||
        GetGenerateOverlapEvents() || CanEverAffectNavigation() || !BodyInstance.IsValidBodyInstance()) return false;
    bool Valid=false;
    FPhysicsCommand::ExecuteRead(BodyInstance.GetPhysicsActorHandle(),[&](const FPhysicsActorHandle& Actor) {
        TArray<FPhysicsShapeHandle> Shapes;
        Valid=FPhysicsInterface::GetAllShapes_AssumedLocked(Actor,Shapes)==1 &&
            FPhysicsInterface::GetGlobalPose_AssumesLocked(Actor).Equals(GetComponentTransform(),1e-4);
        for(const auto& Shape:Shapes) Valid &= FPhysicsInterface::GetShapeType(Shape)==ECollisionShapeType::Trimesh &&
            !FPhysicsInterface::IsQueryShape(Shape) && !FPhysicsInterface::IsSimulationShape(Shape);
    });
    return Valid;
}
