#include "DinkCreatureSubsystem.h"
#include "DinkCreatureClassComponent.h"
#include "DinkCoreModule.h"
#include "DinkDecalShaders.h"
#include "Components/DecalComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "GameFramework/Actor.h"
#include "LocalVertexFactory.h"
#include "Materials/Material.h"
#include "Materials/MaterialInterface.h"
#include "Misc/App.h"
#include "PSOPrecache.h"

// Blood and thrown parts of the class-bound creatures. The 1997 game paints them into its sprites (the headless duck's
// fountain in sequences 111-119, the head that flies off in 121-129, the burst of sequence 164); the remaster's
// simulation draws none of it, so the presentation layer does. Nothing here touches a sprite or the simulation's
// random stream, and nothing collides.

static TAutoConsoleVariable<int32> CVarDinkCreatureGoreLog(TEXT("dink.CreatureGoreLog"), 0, TEXT("1 = log the blood drops, gobbets and feathers in the air a few times a second (review aid)."));
namespace
{
	const FName GoreTag(TEXT("DinkCreatureCorpse"));
	constexpr float GravityCmS2 = 980.f;
	/** A burst's stain starts this large and spreads to its full size while the blood comes down. */
	constexpr float SpreadFrom = 0.3f;
}

void DinkDecalShaders::Prepare(UMaterialInterface* Material)
{
	if (!Material || !FApp::CanEverRender()) return;
	Material->ConditionalPostLoad();
	Material->EnsureIsComplete(); // an uncooked game loads a shader at its first use; a packaged one has them (this does nothing there)
#if UE_WITH_PSO_PRECACHING
	if (Material->GetMaterial()->MaterialDomain != MD_DeferredDecal || !IsComponentPSOPrecachingEnabled()) return;
	// The same request as UDecalComponent::PrecachePSOs, so that the component finds it done.
	FPSOPrecacheVertexFactoryDataList Factories;
	Factories.Add(FPSOPrecacheVertexFactoryData(&FLocalVertexFactory::StaticType));
	TArray<FMaterialPSOPrecacheRequestID> Requests;
	Material->PrecachePSOs(Factories, FPSOPrecacheParams(), EPSOPrecachePriority::High, Requests);
#endif
}

USceneComponent* UDinkCreatureSubsystem::GoreRoot()
{
	UWorld* World = GetWorld();
	if (!CorpseHolder && World)
	{
		CorpseHolder = World->SpawnActor<AActor>();
		if (!CorpseHolder) return nullptr;
		USceneComponent* Root = NewObject<USceneComponent>(CorpseHolder, TEXT("Root"));
		Root->SetMobility(EComponentMobility::Movable);
		CorpseHolder->SetRootComponent(Root);
		Root->RegisterComponent();
	}
	return CorpseHolder ? CorpseHolder->GetRootComponent() : nullptr;
}

UStaticMeshComponent* UDinkCreatureSubsystem::AddGoreMesh(UStaticMesh* Mesh, const FTransform& Transform)
{
	USceneComponent* Root = GoreRoot();
	if (!Root || !Mesh) return nullptr;
	UStaticMeshComponent* Body = NewObject<UStaticMeshComponent>(CorpseHolder);
	Body->SetMobility(EComponentMobility::Movable);
	Body->SetupAttachment(Root);
	Body->SetStaticMesh(Mesh);
	Body->SetCollisionProfileName(TEXT("NoCollision"));
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetGenerateOverlapEvents(false);
	Body->SetCanEverAffectNavigation(false);
	Body->ComponentTags.Add(GoreTag);
	Body->bReceivesDecals = false;
	Body->RegisterComponent();
	Body->SetWorldTransform(Transform);
	return Body;
}

UInstancedStaticMeshComponent* UDinkCreatureSubsystem::GoreInstances(TObjectPtr<UInstancedStaticMeshComponent>& Slot, UStaticMesh* Mesh, bool bShadow)
{
	USceneComponent* Root = GoreRoot();
	if (!Root || !Mesh) return nullptr;
	if (!Slot)
	{
		Slot = NewObject<UInstancedStaticMeshComponent>(CorpseHolder);
		Slot->SetMobility(EComponentMobility::Movable);
		Slot->SetupAttachment(Root);
		Slot->SetStaticMesh(Mesh);
		Slot->SetCollisionProfileName(TEXT("NoCollision"));
		Slot->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Slot->SetGenerateOverlapEvents(false);
		Slot->SetCanEverAffectNavigation(false);
		Slot->SetCastShadow(bShadow);
		Slot->bReceivesDecals = false;
		Slot->ComponentTags.Add(GoreTag);
		Slot->SetHasPerInstancePrevTransforms(true);
		Slot->RegisterComponent();
	}
	return Slot;
}

int32 UDinkCreatureSubsystem::GetLandedFeatherCount() const
{
	return LandedFeathers ? LandedFeathers->GetInstanceCount() : 0;
}

void UDinkCreatureSubsystem::EmitBlood(UStaticMesh* DropMesh, const FVector& From, const FVector& Direction, float SpeedCmS, float SpreadDeg, int32 Count,
	float SizeCm, float GroundZ, const FVector& Carry, int32 MaxInAir)
{
	USceneComponent* Root = GoreRoot();
	if (!Root || !DropMesh || Count <= 0) return;
	if (!GoreInstances(DropInstances, DropMesh, false)) return;
	const FVector Axis = Direction.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	const float Cone = FMath::DegreesToRadians(FMath::Clamp(SpreadDeg, 0.f, 89.f));
	// Twice as many as asked and a third as thick: at the full size a drop was as long as the duck's head (seen 30 Dec 2026).
	for (int32 Index = 0; Index < 2 * Count && BloodDrops.Num() < FMath::Min(MaxInAir, MaxBloodDrops); ++Index)
	{
		FBloodDrop Drop;
		Drop.Location = From + FMath::VRand() * (0.6f * SizeCm);
		Drop.Velocity = FMath::VRandCone(Axis, Cone) * SpeedCmS * FMath::FRandRange(0.55f, 1.f) + Carry;
		Drop.SizeCm = SizeCm * (FMath::FRand() < 0.06f ? FMath::FRandRange(0.5f, 0.8f) : FMath::FRandRange(0.14f, 0.42f)); // mostly fine drops, some gobbets
		Drop.GroundZ = GroundZ;
		BloodDrops.Add(Drop);
	}
}

void UDinkCreatureSubsystem::SpreadDecal(UDecalComponent& Decal, float Seconds)
{
	SpreadingDecals.RemoveAll([&Decal](const FSpreadingDecal& Each) { return Each.Decal == &Decal; });
	if (Seconds <= 0.f) return;
	Decal.SetRelativeScale3D(FVector(1.0, SpreadFrom, SpreadFrom));
	SpreadingDecals.Add({ &Decal, 0.f, Seconds });
}

void UDinkCreatureSubsystem::AddBloodDecal(UMaterialInterface* Material, const FVector& Ground, float YawDeg, float SizeCm, float SpreadS)
{
	USceneComponent* Root = GoreRoot();
	if (!Root || !Material || SizeCm <= 0.f) return;
	// At the cap the oldest stain is moved, not destroyed and made again: a running headless duck lays one every few
	// tens of centimetres, and creating and destroying decal components that often churns the renderer's decal pass
	// (bug list A13 is a crash there).
	BloodDecals.RemoveAll([](const TObjectPtr<UDecalComponent>& Decal) { return !IsValid(Decal); });
	UDecalComponent* Decal = nullptr;
	if (BloodDecals.Num() >= MaxBloodDecals)
	{
		Decal = BloodDecals[0];
		BloodDecals.RemoveAt(0);
		if (Decal->GetDecalMaterial() != Material) Decal->SetDecalMaterial(Material);
		Decal->DecalSize = FVector(45.0, SizeCm * 0.5, SizeCm * 0.5);
		Decal->MarkRenderStateDirty();
	}
	else
	{
		Decal = NewObject<UDecalComponent>(CorpseHolder);
		Decal->SetupAttachment(Root);
		Decal->SetDecalMaterial(Material);
		Decal->DecalSize = FVector(45.0, SizeCm * 0.5, SizeCm * 0.5); // X is the projection depth: down, through the grass blades
		Decal->SetFadeScreenSize(0.f);
		Decal->ComponentTags.Add(GoreTag);
		Decal->RegisterComponent();
		++BloodDecalsMade;
	}
	// The box is sunk so that it reaches the grass tips and the soles of whoever stands in it, not up their legs.
	Decal->SetWorldLocationAndRotation(Ground - FVector(0.0, 0.0, UDinkCreatureSubsystem::DecalSinkCm), FRotator(-90.0, YawDeg, 0.0));
	Decal->SetRelativeScale3D(FVector::OneVector);
	SpreadDecal(*Decal, SpreadS);
	BloodDecals.Add(Decal);
}

void UDinkCreatureSubsystem::ThrowPart(UStaticMesh* Flying, UStaticMesh* Landed, UMaterialInterface* LandedDecal, float DecalSizeCm, const FVector& From,
	const FVector& Velocity, float GroundZ, double Scale)
{
	UStaticMeshComponent* Body = AddGoreMesh(Flying, FTransform(FRotator(FMath::FRandRange(-40.f, 40.f), FMath::FRandRange(0.f, 360.f), 0.f), From, FVector(Scale)));
	if (!Body) return;
	FFlyingPart Part;
	Part.Velocity = Velocity;
	Part.Spin = FRotator(FMath::FRandRange(380.f, 720.f) * (FMath::RandBool() ? 1.f : -1.f), FMath::FRandRange(-200.f, 200.f), FMath::FRandRange(-260.f, 260.f));
	Part.GroundZ = GroundZ;
	Part.DecalSizeCm = DecalSizeCm;
	Part.Scale = Scale;
	Part.Landed = Landed;
	Part.LandedDecal = LandedDecal;
	FlyingParts.Add(Part);
	FlyingMeshes.Add(Body);
	UE_LOG(LogDink, Display, TEXT("DINK CREATURE CLASS: part thrown from %s at %.0f cm/s"), *From.ToCompactString(), Velocity.Size());
}

bool UDinkCreatureSubsystem::Burst(FName ClassId, int32 Sequence, int32 Brain, const FVector& Ground, int32 SizePercent)
{
	const int32 Index = ClassBindings.IndexOfByPredicate([ClassId](const FDinkCreatureClassBinding& B) { return B.ClassId == ClassId; });
	if (Index == INDEX_NONE || !LoadedClasses.IsValidIndex(Index) || !LoadedClasses[Index].IsValid()) return false;
	const FDinkCreatureClassBinding& Binding = ClassBindings[Index];
	const FDinkCreatureBurst* Row = Binding.BurstFor(Sequence, Brain);
	if (!Row)
	{
		UE_LOG(LogDink, Display, TEXT("DINK CREATURE CLASS: %s has no burst for sequence %d, brain %d"), *ClassId.ToString(), Sequence, Brain);
		return false;
	}
	const double Scale = Binding.Scale * FMath::Max(1, SizePercent) / 100.0;
	const int32 BurstIndex = int32(Row - Binding.Bursts.GetData());
	EmitBlood(LoadedClasses[Index]->BloodDrop, Ground + FVector(0.0, 0.0, 14.0 * Scale), FVector::UpVector, Row->DropSpeedCmS * FMath::Sqrt(float(Scale)), 78.f, Row->Drops,
		Row->DropSizeCm * Scale, Ground.Z);
	// The core: sequence 164 is a ball of blood that starts small and dense where the animal stood and grows to radius_cm
	// (83 px across beside a 31 px duck). Drops sent evenly to every side made a pom-pom of it (seen 30 Dec 2026), so the
	// blood leaves the whole body in uneven jets, a mist of fine drops around them, and falls at its own weight.
	const float Radius = Row->RadiusCm * float(Scale);
	const FVector Middle = Ground + FVector(0.0, 0.0, Radius * 0.4);
	if (Row->Blobs > 0 && GoreInstances(BlobInstances, LoadedClasses[Index]->BloodBlob, false))
	{
		struct FJet { FVector Axis; float Cone, Speed; };
		TArray<FJet, TInlineAllocator<20>> Jets;
		const float Full = 2.9f * Radius * FMath::Sqrt(105.f / FMath::Max(20.f, Radius)); // cm/s: a pig's furthest drops rise about radius_cm
		for (int32 Jet = FMath::RandRange(13, 19); Jet > 0; --Jet)
		{
			FVector Axis = FMath::VRand();
			Axis.Z = FMath::Abs(Axis.Z) * 1.1 + 0.15; // up and out: what goes down is the stain
			Jets.Add({ Axis.GetSafeNormal(), FMath::DegreesToRadians(FMath::FRandRange(3.f, 15.f)), Full * FMath::FRandRange(0.55f, 1.35f) });
		}
		for (int32 Blob = 0; Blob < Row->Blobs && BloodDrops.Num() < MaxBloodDrops; ++Blob)
		{
			FBloodDrop Drop;
			const bool bMist = FMath::FRand() < 0.35f;
			// The square of a random number: the first jets carry far more than the last ones.
			const FJet& Jet = Jets[FMath::Min(Jets.Num() - 1, int32(FMath::Square(FMath::FRand()) * Jets.Num()))];
			FVector Out = bMist ? FMath::VRand() : FMath::VRandCone(Jet.Axis, Jet.Cone);
			if (bMist) Out.Z = FMath::Abs(Out.Z);
			const float Speed = bMist ? Full * FMath::FRandRange(0.15f, 0.8f) : Jet.Speed * FMath::FRandRange(0.3f, 1.f);
			Drop.Kind = 1;
			Drop.Location = Middle + FMath::VRand() * Radius * 0.24f * FMath::Sqrt(FMath::FRand());
			Drop.Velocity = Out * Speed;
			Drop.Rotation = FRotator(0.f, 0.f, FMath::FRandRange(0.f, 360.f)); // the roll about its flight
			const float Size = bMist ? FMath::FRandRange(0.12f, 0.35f) : FMath::FRand() < 0.05f ? FMath::FRandRange(1.f, 1.9f) : FMath::FRandRange(0.2f, 0.65f);
			Drop.SizeCm = Row->BlobSizeCm * Scale * Size;
			Drop.GroundZ = Ground.Z;
			Drop.Life = Row->DurationS * FMath::FRandRange(1.2f, 1.7f);
			Drop.Drag = bMist ? 2.2f : 0.7f; // fine drops are stopped by the air
			BloodDrops.Add(Drop);
		}
	}
	if (Row->Feathers > 0 && GoreInstances(FeatherInstances, LoadedClasses[Index]->Feather, false))
	{
		GoreInstances(LandedFeathers, LoadedClasses[Index]->Feather, false);
		for (int32 Feather = 0; Feather < Row->Feathers && BloodDrops.Num() < MaxBloodDrops; ++Feather)
		{
			FBloodDrop Drop;
			Drop.Kind = 2;
			Drop.Location = Middle + FMath::VRand() * 0.3 * Radius;
			Drop.Velocity = FMath::VRandCone(FVector::UpVector, FMath::DegreesToRadians(75.f)) * FMath::FRandRange(120.f, 420.f) * FMath::Sqrt(float(Scale));
			Drop.Rotation = FRotator(FMath::FRandRange(0.f, 360.f), FMath::FRandRange(0.f, 360.f), FMath::FRandRange(0.f, 360.f));
			Drop.Spin = FRotator(FMath::FRandRange(-500.f, 500.f), FMath::FRandRange(-300.f, 300.f), FMath::FRandRange(-500.f, 500.f));
			Drop.SizeCm = 7.f * Scale * FMath::FRandRange(0.6f, 1.4f);
			Drop.GroundZ = Ground.Z;
			Drop.Gravity = 0.22f;
			Drop.Drag = 2.6f;
			BloodDrops.Add(Drop);
		}
	}
	if (UMaterialInterface* Decal = LoadedClasses[Index]->BurstDecals[BurstIndex]) AddBloodDecal(Decal, Ground, FMath::FRandRange(0.f, 360.f), Row->DecalSizeCm * Scale, 0.55f);
	++BurstCount;
	UE_LOG(LogDink, Display, TEXT("DINK CREATURE CLASS: %s burst at %s (sequence %d, brain %d, %d drops, %d gobbets, %d feathers; %d particles now in the air)"), *ClassId.ToString(),
		*Ground.ToString(), Sequence, Brain, Row->Drops, Row->Blobs, Row->Feathers, BloodDrops.Num());
	return true;
}

void UDinkCreatureSubsystem::SetGoreInstances(UInstancedStaticMeshComponent& Instances, const TArray<FTransform>& Transforms, const TArray<FTransform>& Previous)
{
	// The instances are moved in place every frame; only the difference in count is added or removed (from the end, so
	// no index moves), and the whole set is cleared only when nothing of it is left in the air.
	const int32 Have = Instances.GetInstanceCount(), Want = Transforms.Num();
	if (Want == 0)
	{
		if (Have > 0) Instances.ClearInstances();
		return;
	}
	if (Have > Want)
	{
		TArray<int32> Tail;
		Tail.Reserve(Have - Want);
		for (int32 Index = Have - 1; Index >= Want; --Index) Tail.Add(Index);
		Instances.RemoveInstances(Tail, /*bInstanceArrayAlreadySortedInReverseOrder*/ true);
	}
	const int32 Kept = FMath::Min(Have, Want);
	// Each drop's own place of the frame before goes along: without it the renderer takes the drops for still ones and its
	// frame blending smears every one into a spoke.
	if (Kept > 0) Instances.BatchUpdateInstancesTransforms(0, TArray<FTransform>(Transforms.GetData(), Kept), TArray<FTransform>(Previous.GetData(), Kept), /*bWorldSpace*/ true, /*bMarkRenderStateDirty*/ true, /*bTeleport*/ true);
	if (Want > Have) Instances.AddInstances(TArray<FTransform>(Transforms.GetData() + Have, Want - Have), /*bShouldReturnIndices*/ false, /*bWorldSpace*/ true, /*bUpdateNavigation*/ false);
}

void UDinkCreatureSubsystem::StepGore(float DeltaTime)
{
	const UWorld* GoreWorld = GetWorld();
	const float WorldDt = GoreWorld ? GoreWorld->GetDeltaSeconds() : 0.f;
	const float Dt = FMath::Clamp(WorldDt > 0.f ? WorldDt : DeltaTime, 0.f, 0.05f); // the world's own step, slowed with the game (a world that has not ticked: the caller's)
	if (Dt <= 0.f) return;
	for (int32 Index = FlyingParts.Num() - 1; Index >= 0; --Index)
	{
		FFlyingPart& Part = FlyingParts[Index];
		UStaticMeshComponent* Body = FlyingMeshes[Index];
		if (!Body)
		{
			FlyingParts.RemoveAt(Index);
			FlyingMeshes.RemoveAt(Index);
			continue;
		}
		Part.Velocity.Z -= GravityCmS2 * Dt;
		FVector Location = Body->GetComponentLocation() + Part.Velocity * Dt;
		if (Location.Z <= Part.GroundZ && Part.Velocity.Z < 0.f)
		{
			// It lands: the part lying in its pool, as the last frame of the original's sequence, until the screen is left.
			Location.Z = Part.GroundZ;
			const float Yaw = FMath::FRandRange(0.f, 360.f);
			if (UStaticMeshComponent* Landed = AddGoreMesh(Part.Landed, FTransform(FRotator(0.0, Yaw, 0.0), Location, FVector(Part.Scale)))) Corpses.Add(Landed);
			if (Part.LandedDecal) AddBloodDecal(Part.LandedDecal, Location, Yaw, Part.DecalSizeCm);
			UE_LOG(LogDink, Display, TEXT("DINK CREATURE CLASS: part landed at %s"), *Location.ToCompactString());
			Body->DestroyComponent();
			FlyingParts.RemoveAt(Index);
			FlyingMeshes.RemoveAt(Index);
			continue;
		}
		Body->SetWorldLocationAndRotation(Location, Body->GetComponentRotation() + Part.Spin * Dt);
	}
	for (int32 Index = SpreadingDecals.Num() - 1; Index >= 0; --Index)
	{
		FSpreadingDecal& Each = SpreadingDecals[Index];
		Each.Age += Dt;
		const float T = FMath::Clamp(Each.Age / Each.Seconds, 0.f, 1.f);
		const float Size = FMath::Lerp(SpreadFrom, 1.f, 1.f - FMath::Square(1.f - T));
		if (UDecalComponent* Decal = Each.Decal.Get()) Decal->SetRelativeScale3D(FVector(1.0, Size, Size));
		if (T >= 1.f || !Each.Decal.IsValid()) SpreadingDecals.RemoveAtSwap(Index);
	}
	TArray<FTransform> Kinds[3], Before[3];
	TArray<FTransform> Landed;
	for (int32 Index = BloodDrops.Num() - 1; Index >= 0; --Index)
	{
		FBloodDrop& Drop = BloodDrops[Index];
		Drop.Age += Dt;
		Drop.Velocity.Z -= GravityCmS2 * Drop.Gravity * Dt;
		Drop.Velocity *= FMath::Max(0.f, 1.f - Drop.Drag * Dt); // air
		Drop.Location += Drop.Velocity * Dt;
		Drop.Rotation += Drop.Spin * Dt;
		const bool bDown = Drop.Location.Z <= Drop.GroundZ;
		if (bDown || (Drop.Life > 0.f && Drop.Age >= Drop.Life))
		{
			// A feather lies where it came down, flat, until the screen is left.
			if (Drop.Kind == 2 && bDown) Landed.Emplace(FRotator(0.0, Drop.Rotation.Yaw, FMath::FRandRange(-12.f, 12.f)), FVector(Drop.Location.X, Drop.Location.Y, Drop.GroundZ + 1.5), FVector(Drop.SizeCm));
			BloodDrops.RemoveAtSwap(Index);
			continue;
		}
		if (Drop.Kind == 0)
		{
			// The mesh is 1 cm long along +X: it points along its flight and draws out with its speed.
			const float Stretch = 1.f + FMath::Min(2.5f, float(Drop.Velocity.Size()) / 260.f);
			Kinds[0].Emplace(Drop.Velocity.ToOrientationQuat(), Drop.Location, FVector(Drop.SizeCm * Stretch, Drop.SizeCm, Drop.SizeCm));
		}
		else if (Drop.Kind == 1)
		{
			// A droplet of the core: full size at once, gone in the last fifth of its time if it has not landed.
			const float T = Drop.Life > 0.f ? Drop.Age / Drop.Life : 0.f;
			const float Size = Drop.SizeCm * (T > 0.8f ? FMath::Max(0.05f, (1.f - T) / 0.2f) : 1.f);
			const float Stretch = 1.f + FMath::Min(2.2f, float(Drop.Velocity.Size()) / 170.f) / (1.f + 0.12f * FMath::Square(Drop.SizeCm)); // fine drops draw out to strings while they are fast, gobbets hardly
			Kinds[1].Emplace(Drop.Velocity.ToOrientationQuat() * Drop.Rotation.Quaternion(), Drop.Location, FVector(Size * Stretch, Size * 0.8f, Size * 0.75f));
		}
		else
		{
			Kinds[2].Emplace(Drop.Rotation, Drop.Location, FVector(Drop.SizeCm));
		}
		const FTransform& Now = Kinds[Drop.Kind].Last();
		Before[Drop.Kind].Add(Drop.bShown ? Drop.Shown : Now);
		Drop.Shown = Now;
		Drop.bShown = true;
	}
	int32 Kind = 0;
	for (UInstancedStaticMeshComponent* Instances : { DropInstances.Get(), BlobInstances.Get(), FeatherInstances.Get() })
	{
		if (Instances) SetGoreInstances(*Instances, Kinds[Kind], Before[Kind]);
		++Kind;
	}
	if (LandedFeathers && Landed.Num() > 0 && LandedFeathers->GetInstanceCount() < 400) LandedFeathers->AddInstances(Landed, false, true);
	// Review aid (dink.CreatureGoreLog 1): what is in the air, a few times a second.
	static int32 Calls = 0;
	if (CVarDinkCreatureGoreLog.GetValueOnGameThread() != 0 && (Kinds[0].Num() + Kinds[1].Num() + Kinds[2].Num()) > 0 && (++Calls % 20) == 0)
	{
		UE_LOG(LogDink, Display, TEXT("DINK GORE: dt %.4f; %d drops, %d gobbets, %d feathers in the air; instances %d / %d / %d, landed feathers %d, stains %d%s"), Dt,
			Kinds[0].Num(), Kinds[1].Num(), Kinds[2].Num(), DropInstances ? DropInstances->GetInstanceCount() : -1, BlobInstances ? BlobInstances->GetInstanceCount() : -1,
			FeatherInstances ? FeatherInstances->GetInstanceCount() : -1, GetLandedFeatherCount(), BloodDecals.Num(),
			Kinds[1].Num() > 0 ? *FString::Printf(TEXT("; first gobbet at %s scale %s"), *Kinds[1][0].GetLocation().ToString(), *Kinds[1][0].GetScale3D().ToString()) : TEXT(""));
	}
}

void UDinkCreatureSubsystem::ClearGore()
{
	BloodDrops.Reset();
	SpreadingDecals.Reset();
	FlyingParts.Reset();
	for (UStaticMeshComponent* Body : FlyingMeshes) if (Body) Body->DestroyComponent();
	FlyingMeshes.Reset();
	for (UInstancedStaticMeshComponent* Instances : { DropInstances.Get(), BlobInstances.Get(), FeatherInstances.Get(), LandedFeathers.Get() })
		if (Instances) Instances->ClearInstances();
	for (UDecalComponent* Decal : BloodDecals) if (Decal) Decal->DestroyComponent();
	BloodDecals.Reset();
}
