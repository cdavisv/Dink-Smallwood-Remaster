// A207 (30 Nov 2026): the render-only context manifests run environment.json "mesh_swaps" like authored screens do, as
// presentation only: no player blocker, no collision, the element's placement scale kept, and mesh_swap_only_tag honoured
// (the vista's old cottages stay). Headless: the swap is forced past its rendering-process check.
#include "DinkTestHelpers.h"
#include "DinkArtContextActor.h"
#include "DinkEnvMeshSwap.h"
#include "DinkPlayerBlockers.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "Misc/ScopeExit.h"
#include "UObject/Package.h"

namespace
{
TSharedPtr<FJsonObject> SwapContextSpec(const TArray<TPair<FString, double>>& Rows)
{
	auto M = MakeShared<FJsonObject>(), C = MakeShared<FJsonObject>();
	M->SetStringField(TEXT("schema"), TEXT("dink-art/1"));
	M->SetNumberField(TEXT("screen"), 1);
	C->SetStringField(TEXT("visibility"), TEXT("owner_screen_only"));
	C->SetBoolField(TEXT("render_only"), true);
	M->SetObjectField(TEXT("context"), C);
	auto V = [](FVector X) { return TArray<TSharedPtr<FJsonValue>>{MakeShared<FJsonValueNumber>(X.X), MakeShared<FJsonValueNumber>(X.Y), MakeShared<FJsonValueNumber>(X.Z)}; };
	TArray<TSharedPtr<FJsonValue>> Elements;
	int32 I = 0;
	for (const TPair<FString, double>& Row : Rows)
	{
		auto R = MakeShared<FJsonObject>();
		R->SetStringField(TEXT("mesh"), Row.Key);
		R->SetBoolField(TEXT("collision"), false);
		R->SetBoolField(TEXT("camera_occluder"), false);
		++I;
		R->SetArrayField(TEXT("world_cm"), V(FVector(1000.0 * I, 500.0 * I, 0)));
		R->SetArrayField(TEXT("rotation_deg"), V(FVector(0, 30.0 * I, 0)));
		R->SetArrayField(TEXT("scale"), V(FVector(Row.Value)));
		Elements.Add(MakeShared<FJsonValueObject>(R));
	}
	M->SetArrayField(TEXT("elements"), Elements);
	return M;
}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkArtContextMeshSwapTest, "Dink.Art.Context.MeshSwapPresentationOnly", DINK_TEST_FLAGS)
bool FDinkArtContextMeshSwapTest::RunTest(const FString&)
{
	TestTrue(TEXT("plain name is a swap visual"), DinkEnvMeshSwap::IsSwapVisual(NewObject<UStaticMeshComponent>(GetTransientPackage(), FName(TEXT("EnvSwapVisual")))));
	TestTrue(TEXT("numbered name is a swap visual"), DinkEnvMeshSwap::IsSwapVisual(NewObject<UStaticMeshComponent>(GetTransientPackage(), FName(TEXT("EnvSwapVisual"), 4))));
	TestFalse(TEXT("other names are not"), DinkEnvMeshSwap::IsSwapVisual(NewObject<UStaticMeshComponent>(GetTransientPackage(), FName(TEXT("EnvSwapVisualX")))));

	const FString Grass = TEXT("/Game/Dink/Kits/StonebrookExterior/SM_Grass_Meadow_01.SM_Grass_Meadow_01");
	const FString Boulder = TEXT("/Game/Dink/Kits/StonebrookExterior/SM_Boulder_Fieldstone_01.SM_Boulder_Fieldstone_01");
	const FString Fence = TEXT("/Game/Dink/Kits/StonebrookExterior/SM_Fence_SplitRail_4m_01.SM_Fence_SplitRail_4m_01");
	const FString Cottage = TEXT("/Game/Dink/Kits/StonebrookExterior/SM_Cottage_Stonebrook_01.SM_Cottage_Stonebrook_01");
	const FString Plain = TEXT("/Game/Dink/Photoreal/Structures/SM_Fence_SplitRail_4m_PR.SM_Fence_SplitRail_4m_PR");
	TMap<FString, UStaticMesh*> Meshes;
	for (const FString& Path : {Grass, Boulder, Fence, Cottage, Plain})
	{
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Path);
		if (!TestNotNull(*FString::Printf(TEXT("mesh loads: %s"), *Path), Mesh)) return false;
		Meshes.Add(Path, Mesh);
	}
	// the vista's own scales: grass tufts 0.68, field stones 0.05, the fence 1, the cottage 0.97
	const TArray<TPair<FString, double>> Rows = {{Grass, 0.68}, {Boulder, 0.05}, {Boulder, 0.07}, {Fence, 1.0}, {Cottage, 0.97}, {Plain, 1.0}};

	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, TEXT("DinkContextSwapTest"));
	FWorldContext& WorldContext = GEngine->CreateNewWorldContext(EWorldType::Game);
	WorldContext.SetCurrentWorld(World);
	ON_SCOPE_EXIT { GEngine->DestroyWorldContext(World); World->DestroyWorld(false); };

	// This west gate run is shorter than the other rails on the pen.
	AActor* Pen = World->SpawnActor<AActor>();
	Pen->Tags.Add(TEXT("DinkArtScreen_407"));
	UStaticMeshComponent* Rail = NewObject<UStaticMeshComponent>(Pen);
	Pen->SetRootComponent(Rail);
	Rail->SetStaticMesh(Meshes.FindRef(Fence));
	Rail->SetRelativeScale3D(FVector(.75213186, 1., 1.));
	Rail->RegisterComponent();
	const auto OriginalCollision = Rail->GetCollisionEnabled();
	DinkEnvMeshSwap::FOptions Options;
	Options.bIgnoreRenderCheck = true;
	TestEqual(TEXT("authored rail dressed"), DinkEnvMeshSwap::Apply(Rail, Options), 1);
	TestEqual(TEXT("pen collision retained"), Rail->GetCollisionEnabled(), OriginalCollision);
	TestTrue(TEXT("original rail retains its scale"), FMath::IsNearlyEqual(Rail->GetComponentScale().X, .75213186, 1e-5));
	auto* Visual = Cast<UStaticMeshComponent>(Rail->GetChildComponent(0));
	if (!TestNotNull(TEXT("post assembly present"), Visual)) return false;
	TestTrue(TEXT("outer posts meet at the actual pitch"), FMath::IsNearlyEqual(400. * Visual->GetComponentScale().X, 314.39, .02));
	TestEqual(TEXT("post assembly is visual only"), Visual->GetCollisionEnabled(), ECollisionEnabled::NoCollision);

	// Screen 438 has one willow dressed over the authored oak proxy. Compare
	// both renders at the actual coordinates so the variant hash is identical.
	UStaticMesh* Oak = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Dink/Kits/StonebrookExterior/SM_Oak_Stonebrook_01.SM_Oak_Stonebrook_01"));
	if (!TestNotNull(TEXT("pond proxy"), Oak)) return false;
	const FString Willow = TEXT("/Game/Dink/Photoreal/Vegetation/SM_Veg_Willow_01.SM_Veg_Willow_01");
	const UStaticMesh* FirstHull = nullptr;
	for (const FString& Model : {FString(), Willow, FString(TEXT("/Game/Dink/Missing/Tree.Tree"))})
	{
		AActor* Tree = World->SpawnActor<AActor>();
		Tree->Tags.Add(TEXT("DinkArtScreen_438"));
		UStaticMeshComponent* Trunk = NewObject<UStaticMeshComponent>(Tree);
		Tree->SetRootComponent(Trunk);
		Trunk->SetStaticMesh(Oak);
		Trunk->SetWorldTransform(FTransform(FRotator(0., 74.9006185, 0.), FVector(117508.62952, 47915.9085, 0.), FVector(1.1)));
		Trunk->RegisterComponent();
		const FTransform Before = Trunk->GetComponentTransform();
		const auto Solid = Trunk->GetCollisionEnabled();
		DinkEnvMeshSwap::FOptions Pond;
		Pond.bIgnoreRenderCheck = true;
		Pond.VisualMesh = Model;
		TestEqual(TEXT("pond swap"), DinkEnvMeshSwap::Apply(Trunk, Pond), 1);
		auto* Crown = Cast<UStaticMeshComponent>(Trunk->GetChildComponent(0));
		auto* Block = Tree->FindComponentByClass<UDinkPlayerBlockerComponent>();
		if (!TestNotNull(TEXT("pond crown"), Crown) || !TestNotNull(TEXT("pond blocker"), Block)) return false;
		if (!FirstHull) FirstHull = Block->Mesh.Get();
		if (!TestNotNull(TEXT("ordinary oak hull"), FirstHull)) return false;
		TestTrue(TEXT("original solid trunk stays"), Trunk->GetStaticMesh() == Oak && Trunk->GetComponentTransform().Equals(Before));
		TestEqual(TEXT("tree collision unchanged"), Trunk->GetCollisionEnabled(), Solid);
		TestTrue(TEXT("trunk blocker follows the same tree"), Block->Mesh.Get() == FirstHull && Block->Drawn.Get() == Crown);
		TestEqual(TEXT("crown species and fallback"), Crown->GetStaticMesh()->GetPathName(), Model == Willow ? Willow : FirstHull->GetPathName());
		TestEqual(TEXT("no new crown collision"), Crown->GetCollisionEnabled(), ECollisionEnabled::NoCollision);
		TestTrue(TEXT("root position and natural scale"), Crown->GetComponentLocation().Equals(Before.GetLocation(), .01)
			&& Crown->GetComponentScale().Equals(FVector::OneVector, 1.e-4));
	}

	// without the test override a headless process keeps the manifest as written
	ADinkArtContextActor* AsWritten = ADinkArtContextActor::CreateFromManifest(*World, SwapContextSpec(Rows), Meshes, 1);
	if (!TestNotNull(TEXT("context builds"), AsWritten)) return false;
	int32 Visuals = 0;
	for (UStaticMeshComponent* M : TInlineComponentArray<UStaticMeshComponent*>(AsWritten)) Visuals += DinkEnvMeshSwap::IsSwapVisual(M) ? 1 : 0;
	TestEqual(TEXT("headless: no swap (rendering processes only)"), Visuals, 0);

	ADinkArtContextActor* Context = ADinkArtContextActor::CreateFromManifest(*World, SwapContextSpec(Rows), Meshes, 1, true);
	if (!TestNotNull(TEXT("context builds with swaps"), Context)) return false;
	TestTrue(TEXT("context keeps no actor collision"), !Context->GetActorEnableCollision());
	TArray<UStaticMeshComponent*> Elements;
	TArray<UStaticMeshComponent*> Swaps;
	for (UStaticMeshComponent* M : TInlineComponentArray<UStaticMeshComponent*>(Context))
		(DinkEnvMeshSwap::IsSwapVisual(M) ? Swaps : Elements).Add(M);
	TestEqual(TEXT("six elements"), Elements.Num(), 6);
	TestEqual(TEXT("grass, two stones and the fence are swapped; the cottage and the photoreal fence are not"), Swaps.Num(), 4);
	TSet<FName> Names;
	for (UStaticMeshComponent* V : Swaps)
	{
		Names.Add(V->GetFName());
		UStaticMeshComponent* Element = Cast<UStaticMeshComponent>(V->GetAttachParent());
		if (!TestNotNull(TEXT("visual hangs on its element"), Element)) continue;
		TestTrue(TEXT("visual draws a photoreal mesh"), V->GetStaticMesh() && V->GetStaticMesh()->GetPathName().StartsWith(TEXT("/Game/Dink/Photoreal/")));
		TestEqual(TEXT("visual has no collision"), V->GetCollisionEnabled(), ECollisionEnabled::NoCollision);
		TestFalse(TEXT("visual has no overlaps"), V->GetGenerateOverlapEvents());
		TestFalse(TEXT("visual never affects navigation"), V->CanEverAffectNavigation());
		TestTrue(TEXT("visual keeps the element's placement scale"), V->GetComponentScale().Equals(Element->GetComponentScale(), 1e-4));
		TestTrue(TEXT("visual stands where the element stands"), V->GetComponentLocation().Equals(Element->GetComponentLocation(), 0.01));
		TestTrue(TEXT("old element no longer drawn"), Element->bHiddenInGame);
		TestEqual(TEXT("old element keeps no collision"), Element->GetCollisionEnabled(), ECollisionEnabled::NoCollision);
	}
	TestEqual(TEXT("each visual has its own name"), Names.Num(), Swaps.Num());
	for (UStaticMeshComponent* E : Elements)
	{
		const FString Path = E->GetStaticMesh()->GetPathName();
		if (Path == Cottage || Path == Plain)
		{
			TestFalse(*FString::Printf(TEXT("%s stays drawn (mesh_swap_only_tag / not in mesh_swaps)"), *Path), E->bHiddenInGame);
			TestEqual(TEXT("no visual on it"), E->GetNumChildrenComponents(), 0);
		}
	}
	TArray<UDinkPlayerBlockerComponent*> Blockers;
	Context->GetComponents(Blockers);
	TestEqual(TEXT("no player blocker in a render-only context"), Blockers.Num(), 0);
	TArray<UPrimitiveComponent*> Prims;
	Context->GetComponents(Prims);
	for (UPrimitiveComponent* P : Prims)
		TestEqual(*FString::Printf(TEXT("%s has no collision"), *P->GetName()), P->GetCollisionEnabled(), ECollisionEnabled::NoCollision);
	return true;
}
