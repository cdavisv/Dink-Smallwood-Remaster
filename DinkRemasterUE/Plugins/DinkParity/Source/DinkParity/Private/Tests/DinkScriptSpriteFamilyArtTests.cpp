// Sprites that scripts create (create_sprite: dropped gold, hearts, potions) have no card and no origin ID; they were
// drawn as the grey marker cylinder. This checks, in the real world in PIE, that such a sprite shows the family mesh of
// its picture when families.json has a row for it, that the mesh follows sp_size and a change of picture, that a
// picture without a row keeps the marker, and that nothing but the look changes (no collision, no authored-art tag).
#include "DinkTestHelpers.h"
#include "DinkArtFamilySubsystem.h"
#include "DinkCreatureClassComponent.h"
#include "DinkDirector.h"
#include "DinkOriginComponent.h"
#include "DinkScriptSpriteComponent.h"
#include "DinkStorySubsystem.h"
#include "Greybox/DinkGreyboxSubsystem.h"
#include "Greybox/DinkPlaceholderActor.h"
#include "Greybox/DinkScreenVolume.h"
#include "AssetCompilingManager.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInterface.h"
#include "Editor.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "FileHelpers.h"
#include "HAL/FileManager.h"
#include "Misc/PackageName.h"
#include "Tests/AutomationEditorCommon.h"

namespace
{
	UStaticMeshComponent* ScriptFamilyMesh(const AActor& Actor)
	{
		return Actor.FindComponentByTag<UStaticMeshComponent>(UDinkArtFamilySubsystem::ScriptSpriteTag);
	}

	UStaticMeshComponent* PictureCard(const AActor& Actor)
	{
		return Actor.FindComponentByTag<UStaticMeshComponent>(UDinkArtFamilySubsystem::ScriptPictureTag);
	}

	/** Drawn = the marker of an unbound picture, a family mesh or a picture card is visible. */
	#define GUARD_DRAWN(A) (!(A)->Marker->bHiddenInGame || ((A)->FindComponentByTag<UStaticMeshComponent>(UDinkArtFamilySubsystem::ScriptSpriteTag) != nullptr) \
		|| ((A)->FindComponentByTag<UStaticMeshComponent>(UDinkArtFamilySubsystem::ScriptPictureTag) != nullptr))

	class FDinkScriptSpriteFamilyCheck : public IAutomationLatentCommand
	{
	public:
		explicit FDinkScriptSpriteFamilyCheck(FAutomationTestBase* InTest) : Test(InTest) {}

		bool Update() override
		{
			UWorld* World = GEditor ? GEditor->PlayWorld.Get() : nullptr;
			UDinkStorySubsystem* Story = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UDinkStorySubsystem>() : nullptr;
			if (Began == 0) Began = FPlatformTime::Seconds();
			if (FPlatformTime::Seconds() - Began > 120)
			{
				Test->AddError(TEXT("script sprite family art check timed out"));
				return true;
			}
			if (!Story || Story->bNewGamePending) return false;
			UDinkArtFamilySubsystem* Family = World->GetSubsystem<UDinkArtFamilySubsystem>();
			UDinkGreyboxSubsystem* Greybox = World->GetSubsystem<UDinkGreyboxSubsystem>();
			UDinkDirector* Director = Story->GetDirector();
			if (!Test->TestNotNull(TEXT("family subsystem exists in PIE"), Family) || !Test->TestNotNull(TEXT("greybox subsystem"), Greybox) ||
				!Test->TestNotNull(TEXT("director"), Director))
				return true;
			if (!Greybox->GetCurrentScreen()) return false;
			FAssetCompilingManager::Get().FinishAllCompilation();
			if (!Test->TestTrue(TEXT("family subsystem is ready"), Family->IsReady())) return true;

			// A picture with a family row and one without, read from the world's own placements (not from the subsystem's index).
			// The gold heap (178/4) is what enemies drop; any other bound picture serves when the manifest has no gold row.
			int32 BoundSeq = 0, BoundFrame = 0, FreeSeq = 0, FreeFrame = 0;
			const FDinkFamilyBinding* Binding = nullptr;
			for (TActorIterator<ADinkPlaceholderActor> It(World); It; ++It)
			{
				if (!It->Origin || It->Origin->Sequence <= 0 || It->Origin->Frame <= 0) continue;
				const FDinkFamilyBinding* B = DinkArtFamily::Resolve(Family->GetBindings(), It->Origin->Sequence, It->Origin->ClassId, It->Origin->Frame);
				const int32 Key = It->Origin->Sequence << 16 | It->Origin->Frame;
				if (B && LoadObject<UStaticMesh>(nullptr, *B->Mesh, nullptr, LOAD_NoWarn | LOAD_Quiet))
				{
					const bool bGold = It->Origin->Sequence == 178 && It->Origin->Frame == 4;
					const bool bHaveGold = BoundSeq == 178 && BoundFrame == 4;
					if (!Binding || (bGold && !bHaveGold) || (!bHaveGold && Key < (BoundSeq << 16 | BoundFrame)))
					{
						Binding = B;
						BoundSeq = It->Origin->Sequence;
						BoundFrame = It->Origin->Frame;
					}
				}
				else if (!B && (FreeSeq == 0 || Key < (FreeSeq << 16 | FreeFrame)))
				{
					FreeSeq = It->Origin->Sequence;
					FreeFrame = It->Origin->Frame;
				}
			}
			if (!Test->TestNotNull(TEXT("the world places a picture whose family has a mesh"), Binding) ||
				!Test->TestTrue(TEXT("the world places a picture without a family row"), FreeSeq > 0))
				return true;
			Test->AddInfo(FString::Printf(TEXT("bound picture %d/%d (family %s), unbound picture %d/%d"), BoundSeq, BoundFrame, *Binding->Family, FreeSeq, FreeFrame));

			FDinkScriptInstance Caller;
			Caller.Id = 900101;
			Caller.Sprite = 1;
			Caller.Screen = Greybox->GetCurrentScreen()->ScreenNumber;
			auto Create = [&](int32 X, int32 Seq, int32 Frame) -> ADinkScriptSpriteActor*
			{
				TSet<int32> Had;
				for (const auto& Pair : Director->GetSprites()) Had.Add(Pair.Key);
				Director->Execute(Caller, FDinkStoryLine::Parse(FString::Printf(TEXT(">> create_sprite %d 200 6 %d %d"), X, Seq, Frame), {TEXT("cmd"), TEXT("src:1")}));
				for (const auto& Pair : Director->GetSprites())
					if (!Had.Contains(Pair.Key) && Pair.Value.bSpawned && Pair.Value.Actor.IsValid())
					{
						Handle = Pair.Key;
						return Cast<ADinkScriptSpriteActor>(Pair.Value.Actor.Get());
					}
				return nullptr;
			};

			// make.gheart, make.heart and the small food heart are far smaller than their
			// picture when the unscaled source mesh is used. Check fit and the live pickup size.
			for (const int32 Seq : {52, 53, 54})
			{
				ADinkScriptSpriteActor* Heart = Create(180 + (Seq-52)*40, Seq, 1);
				if (!Test->TestNotNull(TEXT("spawn a heart"), Heart)) return true;
				const int32 HeartHandle = Handle;
				UStaticMeshComponent* Token = ScriptFamilyMesh(*Heart);
				if (!Test->TestNotNull(TEXT("heart is a mesh"), Token)) return true;
				const double Width = Seq == 54 ? 42.5 : 82.5;
				auto Extent = [](UStaticMeshComponent& Part)
				{
					const FVector D = Part.Bounds.GetBox().GetSize();
					return FMath::Max(D.X, D.Z);
				};
				Test->TestTrue(TEXT("heart fits its first picture"), FMath::IsNearlyEqual(Extent(*Token), Width, .5));
				Director->SpriteProperty(nullptr, TEXT("pframe"), HeartHandle, 3);
				Director->SpriteProperty(nullptr, TEXT("size"), HeartHandle, 150);
				Token = ScriptFamilyMesh(*Heart);
				if (!Test->TestNotNull(TEXT("the next heart frame stays dressed"), Token)) return true;
				Test->TestTrue(TEXT("sp_size applies to the fitted mesh"), FMath::IsNearlyEqual(Extent(*Token), Width * 1.5, .5));
				Director->SpriteProperty(nullptr, TEXT("active"), HeartHandle, 0);
			}
			ADinkScriptSpriteActor* Heap = Create(300, BoundSeq, BoundFrame);
			if (!Test->TestNotNull(TEXT("create_sprite spawns the script sprite actor"), Heap)) return true;
			const int32 HeapHandle = Handle;
			UStaticMeshComponent* Mesh = ScriptFamilyMesh(*Heap);
			if (!Test->TestNotNull(TEXT("a created sprite of a bound picture carries the family mesh"), Mesh)) return true;
			const FString Path = Mesh->GetStaticMesh() ? Mesh->GetStaticMesh()->GetPathName() : FString();
			Test->TestTrue(TEXT("the mesh is the family's mesh or one of its variants"), Path == Binding->Mesh || Binding->Variants.Contains(Path));
			Test->TestTrue(TEXT("the grey marker is hidden"), Heap->Marker->bHiddenInGame);
			Test->TestFalse(TEXT("the family mesh is drawn"), Mesh->bHiddenInGame);
			Test->TestFalse(TEXT("the actor itself stays visible"), Heap->IsHidden());
			Test->TestTrue(TEXT("the family mesh has no collision"), Mesh->GetCollisionEnabled() == ECollisionEnabled::NoCollision);
			Test->TestFalse(TEXT("the family mesh makes no overlap events"), Mesh->GetGenerateOverlapEvents());
			Test->TestFalse(TEXT("the family mesh does not affect navigation"), Mesh->CanEverAffectNavigation());
			Test->TestTrue(TEXT("the mesh carries the family tag"), Mesh->ComponentHasTag(UDinkArtFamilySubsystem::FamilyTag));
			Test->TestFalse(TEXT("the actor is not authored art (touch keeps the sprite's pixel box)"), Heap->ActorHasTag(TEXT("DinkAuthoredArt")));
			Test->TestTrue(TEXT("the mesh has its real size, not the marker's scale"), Mesh->GetComponentScale().Equals(FVector::OneVector, 0.001));
			const double GroundZ = Heap->GetActorLocation().Z - 60.0;
			Test->TestTrue(TEXT("the mesh stands on the sprite's ground point"), FMath::Abs(Mesh->Bounds.GetBox().Min.Z - GroundZ) < 2.0);
			Test->TestTrue(TEXT("the mesh stands at the sprite's spot"),
				FVector2D::Distance(FVector2D(Mesh->Bounds.Origin), FVector2D(Heap->GetActorLocation())) < 5.0);

			// The twinkle a gold heap creates over itself (brain 15, brain_parm = the heap) has no art: its marker is hidden
			// while it rides on a sprite that shows a family mesh, and only then.
			{
				ADinkScriptSpriteActor* Rider = Create(300, FreeSeq, FreeFrame);
				const int32 RiderHandle = Handle;
				if (Test->TestNotNull(TEXT("a second sprite spawns on the heap"), Rider))
				{
					Test->TestNotNull(TEXT("an unbound sprite that follows nothing shows its 1997 picture on a card"), PictureCard(*Rider));
					Test->TestTrue(TEXT("and no grey marker"), Rider->Marker->bHiddenInGame);
					Director->SpriteProperty(nullptr, TEXT("brain"), RiderHandle, 15);
					Director->SpriteProperty(nullptr, TEXT("brain_parm"), RiderHandle, HeapHandle);
					Test->TestTrue(TEXT("a rider on a dressed sprite hides its marker"), Rider->Marker->bHiddenInGame);
					Test->TestNull(TEXT("the rider gets no mesh of its own"), ScriptFamilyMesh(*Rider));
					Test->TestNull(TEXT("nor a picture card over the heap's mesh"), PictureCard(*Rider));
				}
			}

			// sp_size: the mesh follows the script's size, still on the ground.
			Director->SpriteProperty(nullptr, TEXT("size"), HeapHandle, 200);
			Mesh = ScriptFamilyMesh(*Heap);
			if (Test->TestNotNull(TEXT("the mesh is still there after sp_size"), Mesh))
			{
				Test->TestTrue(TEXT("sp_size 200 doubles the mesh"), Mesh->GetComponentScale().Equals(FVector(2.0), 0.001));
				Test->TestTrue(TEXT("the doubled mesh still stands on the ground"), FMath::Abs(Mesh->Bounds.GetBox().Min.Z - GroundZ) < 2.0);
			}
			Director->SpriteProperty(nullptr, TEXT("size"), HeapHandle, 100);

			// A picture without a row: the marker comes back; and the mesh returns with the bound picture.
			Director->SpriteProperty(nullptr, TEXT("pseq"), HeapHandle, FreeSeq);
			Director->SpriteProperty(nullptr, TEXT("pframe"), HeapHandle, FreeFrame);
			Test->TestNull(TEXT("a picture without a family row drops the mesh"), ScriptFamilyMesh(*Heap));
			Test->TestNotNull(TEXT("and shows its 1997 picture on a card instead (A53: never the grey marker)"), PictureCard(*Heap));
			Test->TestTrue(TEXT("with the marker hidden"), Heap->Marker->bHiddenInGame);
			Director->SpriteProperty(nullptr, TEXT("pseq"), HeapHandle, BoundSeq);
			Director->SpriteProperty(nullptr, TEXT("pframe"), HeapHandle, BoundFrame);
			Test->TestNotNull(TEXT("the bound picture brings the mesh back"), ScriptFamilyMesh(*Heap));
			Test->TestTrue(TEXT("and hides the marker again"), Heap->Marker->bHiddenInGame);
			Test->TestNull(TEXT("and drops the picture card"), PictureCard(*Heap));

			// nodraw hides the whole actor, mesh included.
			Director->SpriteProperty(nullptr, TEXT("nodraw"), HeapHandle, 1);
			Test->TestTrue(TEXT("sp_nodraw hides the actor with its mesh"), Heap->IsHidden());
			Director->SpriteProperty(nullptr, TEXT("nodraw"), HeapHandle, 0);
			// so does disabled (the 1997 draw list skips the sprite), and neither undoes the other
			Director->SpriteProperty(nullptr, TEXT("disabled"), HeapHandle, 1);
			Test->TestTrue(TEXT("sp_disabled hides the actor with its mesh"), Heap->IsHidden());
			Director->SpriteProperty(nullptr, TEXT("nodraw"), HeapHandle, 0);
			Test->TestTrue(TEXT("nodraw 0 does not show a disabled sprite"), Heap->IsHidden());
			Director->SpriteProperty(nullptr, TEXT("disabled"), HeapHandle, 0);
			Test->TestFalse(TEXT("sp_disabled 0 shows it again"), Heap->IsHidden());

			ADinkScriptSpriteActor* Plain = Create(360, FreeSeq, FreeFrame);
			if (Test->TestNotNull(TEXT("create_sprite of an unbound picture spawns"), Plain))
			{
				Test->TestNull(TEXT("an unbound picture gets no family mesh"), ScriptFamilyMesh(*Plain));
				UStaticMeshComponent* Card = PictureCard(*Plain);
				if (Test->TestNotNull(TEXT("an unbound picture is drawn as its 1997 picture on a card"), Card))
				{
					const FString Expected = FString::Printf(TEXT("MI_Sprite_%d_%02d"), FreeSeq, FreeFrame);
					Test->TestTrue(TEXT("the card carries that picture's material"), Card->GetMaterial(0) && Card->GetMaterial(0)->GetName() == Expected);
					Test->TestTrue(TEXT("the card has no collision"), Card->GetCollisionEnabled() == ECollisionEnabled::NoCollision);
					FIntVector4 Pic;
					if (Test->TestTrue(TEXT("the picture's size is known"), UDinkArtFamilySubsystem::PictureInfo(FreeSeq, FreeFrame, Pic)))
						Test->TestTrue(TEXT("the card has the picture's true size (0.025 m per pixel)"),
							FMath::IsNearlyEqual(Card->GetComponentScale().X, Pic.X * 0.025, 0.01) && FMath::IsNearlyEqual(Card->GetComponentScale().Z, Pic.Y * 0.025, 0.01));
				}
				Test->TestTrue(TEXT("and no grey marker"), Plain->Marker->bHiddenInGame);
				Test->TestTrue(TEXT("an unbound marker keeps its scale"), Plain->GetActorScale3D().Equals(FVector(.3, .3, .6), .001));
			}

			// 31 Dec 2026, "script_only" rows: the arrow flies at the height of the bow, the star that struck draws nothing itself
			// (its burst is particles), the bomb's iron glows with the script's pictures. None of it has collision.
			if (ADinkScriptSpriteActor* Arrow = Create(200, 25, 6); Test->TestNotNull(TEXT("an arrow is shot"), Arrow))
			{
				UStaticMeshComponent* Shaft = ScriptFamilyMesh(*Arrow);
				if (Test->TestNotNull(TEXT("the arrow is a mesh"), Shaft))
				{
					Test->TestTrue(TEXT("it leaves at the height of the bow"), FMath::Abs(Shaft->Bounds.Origin.Z - (Arrow->GetActorLocation().Z - 60.0) - 128.0) < 3.0);
					Test->TestTrue(TEXT("it points east"), Shaft->GetForwardVector().Equals(FVector::ForwardVector, 0.01));
					Test->TestTrue(TEXT("no collision"), Shaft->GetCollisionEnabled() == ECollisionEnabled::NoCollision);
				}
				Test->TestNull(TEXT("no card"), PictureCard(*Arrow));
				Director->SpriteProperty(nullptr, TEXT("active"), Handle, 0);
			}
			if (ADinkScriptSpriteActor* Star = Create(220, 163, 1); Test->TestNotNull(TEXT("an ice star is thrown"), Star))
			{
				Test->TestNotNull(TEXT("the star is a mesh"), ScriptFamilyMesh(*Star));
				Director->SpriteProperty(nullptr, TEXT("seq"), Handle, 94);
				Test->TestNull(TEXT("burst: the star is gone"), ScriptFamilyMesh(*Star));
				Test->TestNull(TEXT("no card of the garden's spray"), PictureCard(*Star));
				Test->TestTrue(TEXT("no marker"), Star->Marker->bHiddenInGame);
				Director->SpriteProperty(nullptr, TEXT("active"), Handle, 0);
			}
			if (ADinkScriptSpriteActor* Bomb = Create(240, 420, 1); Test->TestNotNull(TEXT("a bomb is dropped"), Bomb))
			{
				auto Heat = [&]() -> float
				{
					float H = -1.f;
					UStaticMeshComponent* Iron = ScriptFamilyMesh(*Bomb);
					UMaterialInterface* M = Iron ? Iron->GetMaterial(0) : nullptr;
					return M && M->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Heat")), H) ? H : -1.f;
				};
				Test->TestEqual(TEXT("cold iron"), Heat(), 0.f);
				Director->SpriteProperty(nullptr, TEXT("pframe"), Handle, 3);
				Test->TestEqual(TEXT("red hot on picture 3"), Heat(), 1.f);
				Director->SpriteProperty(nullptr, TEXT("active"), Handle, 0);
			}

			// Seth (A53): s7-mil.c:9-13 loads his pose into 580 (dink.ini has none) and his walks over the green gnome of 581-589
			// with init("load_sequence_now ..."); figure_out reloads an active sequence (dink.cpp:2335-2366). His cards show
			// the init file's frames, never the grey marker and never the gnome.
			Director->Execute(Caller, FDinkStoryLine::Parse(TEXT(">> init \"load_sequence_now graphics\\effects\\magic\\pose 580 75 41 129 -30 -16 31 10\""), {TEXT("cmd"), TEXT("src:1")}));
			Director->Execute(Caller, FDinkStoryLine::Parse(TEXT(">> init \"load_sequence_now graphics\\effects\\magic\\seth1w 581 75 43 133 -19 -16 23 16\""), {TEXT("cmd"), TEXT("src:1")}));
			Test->TestEqual(TEXT("the init line names the picture of 580"), UDinkArtFamilySubsystem::InitSequencePicture(580), FString(TEXT("init_pose")));
			Test->TestEqual(TEXT("and replaces the gnome's 581"), UDinkArtFamilySubsystem::InitSequencePicture(581), FString(TEXT("init_seth1w")));
			Test->TestTrue(TEXT("a hero sequence is left to the hero"), UDinkArtFamilySubsystem::InitSequencePicture(79).IsEmpty() &&
				!UDinkArtFamilySubsystem::RegisterInitSequencePicture(TEXT("load_sequence_now graphics\\dink\\walk\\ds-w9- 79 43 38 72 -14 -9 14 9")));
			for (const TPair<int32, FString>& Seth : TArray<TPair<int32, FString>>{{580, TEXT("MI_Sprite_init_pose_01")}, {581, TEXT("MI_Sprite_init_seth1w_01")}})
			{
				ADinkScriptSpriteActor* S = Create(540 + Seth.Key - 580, Seth.Key, 1);
				if (!Test->TestNotNull(*FString::Printf(TEXT("create_sprite of Seth's %d spawns"), Seth.Key), S)) continue;
				UStaticMeshComponent* Card = PictureCard(*S);
				Test->TestNull(*FString::Printf(TEXT("Seth's %d gets no family mesh of the old picture"), Seth.Key), ScriptFamilyMesh(*S));
				if (Test->TestNotNull(*FString::Printf(TEXT("Seth's %d is drawn as his 1997 picture on a card"), Seth.Key), Card))
					Test->TestTrue(*FString::Printf(TEXT("with %s"), *Seth.Value), Card->GetMaterial(0) && Card->GetMaterial(0)->GetName() == Seth.Value);
				Test->TestTrue(TEXT("and no grey marker"), S->Marker->bHiddenInGame);
			}
			UDinkArtFamilySubsystem::ClearInitSequencePictures();
			Director->InitLines.Reset();

			// s2-bar starts with an empty sprite. A class body is attached before
			// a picture update clears the director's no-picture flag.
			ADinkScriptSpriteActor* Keeper = Create(390, 0, 0);
			if (Test->TestNotNull(TEXT("tavern sprite spawns"), Keeper))
			{
				// Headless PIE leaves class art off. Reproduce the presenter's attachment
				// and marker state without enabling class art for the card tests below.
				UDinkCreatureClassComponent* Body = NewObject<UDinkCreatureClassComponent>(Keeper);
				Keeper->AddInstanceComponent(Body);
				Body->SetupAttachment(Keeper->GetRootComponent());
				Body->RegisterComponent();
				Keeper->Marker->SetHiddenInGame(true);
				Director->SpriteProperty(nullptr, TEXT("pseq"), Handle, 391);
				Director->SpriteProperty(nullptr, TEXT("pframe"), Handle, 1);
				Test->TestFalse(TEXT("merchant body stays visible"), Body->bHiddenInGame);
				Test->TestTrue(TEXT("first picture keeps the grey cylinder hidden"), Keeper->Marker->bHiddenInGame);
				Test->TestNull(TEXT("no duplicate merchant card"), PictureCard(*Keeper));
			}

			// A sprite without a picture (create_sprite x, y, brain, 0, 0: touch, hardness and warp sprites) is never drawn
			// by the original (getpic, draw_sprite_game, dink.cpp:443-445, 5498): no grey marker until it gets a picture.
			ADinkScriptSpriteActor* Blank = Create(420, 0, 0);
			const int32 BlankHandle = Handle;
			if (Test->TestNotNull(TEXT("create_sprite without a picture spawns"), Blank))
			{
				Test->TestTrue(TEXT("a sprite without a picture shows no marker"), Blank->Marker->bHiddenInGame);
				Test->TestFalse(TEXT("the actor itself stays (script, touch box)"), Blank->IsHidden());
				Director->SpriteProperty(nullptr, TEXT("pseq"), BlankHandle, FreeSeq);
				Director->SpriteProperty(nullptr, TEXT("pframe"), BlankHandle, FreeFrame);
				Test->TestNotNull(TEXT("a picture given later is drawn on a card"), PictureCard(*Blank));
				Test->TestTrue(TEXT("still without the marker"), Blank->Marker->bHiddenInGame);
				Director->SpriteProperty(nullptr, TEXT("pseq"), BlankHandle, 0);
				Test->TestTrue(TEXT("pseq 0 hides it again"), Blank->Marker->bHiddenInGame);
				Test->TestNull(TEXT("and removes the card"), PictureCard(*Blank));
			}

			// The Terris guards (s2-ryan3.c:47-72, s2-bar.c:192-229): create_sprite(x, y, 9, 0, 0), sp_base_walk 290, then they
			// walk: the picture comes from changedir, never from an sp_ command. The sprite must be drawn once it has one.
			ADinkScriptSpriteActor* Guard = Create(480, 0, 0);
			const int32 GuardHandle = Handle;
			if (Test->TestNotNull(TEXT("a guard made without a picture spawns"), Guard))
			{
				Director->SpriteProperty(nullptr, TEXT("brain"), GuardHandle, 9);
				Director->SpriteProperty(nullptr, TEXT("base_walk"), GuardHandle, 290);
				Test->TestTrue(TEXT("no picture yet: nothing drawn"), Guard->Marker->bHiddenInGame);
				if (FDinkSprite* S = Director->FindSprite(GuardHandle))
				{
					S->Props.Add(TEXT("seq"), 292);   // what changedir gives a sprite walking south on base 290 (dink.cpp changedir)
					S->Dir = 2;
				}
				Director->Tick(1000.0 / 60.0, FPlatformTime::Seconds() * 1000.0);
				Test->TestTrue(TEXT("walking gave the guard a picture: it is drawn (never invisible while it fights)"), GUARD_DRAWN(Guard));
				FIntVector4 GuardPic;
				if (UDinkArtFamilySubsystem::PictureInfo(292, 1, GuardPic))
				{
					Test->TestNotNull(TEXT("as its 1997 picture on a card (A53)"), PictureCard(*Guard));
					Test->TestTrue(TEXT("and not as the grey marker"), Guard->Marker->bHiddenInGame);
				}
			}
			return true;
		}

	private:
		FAutomationTestBase* Test;
		double Began = 0;
		int32 Handle = 0;
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDinkScriptSpriteFamilyArtTest, "Dink.Art.Family.ScriptSpriteShowsFamilyMesh", DINK_TEST_FLAGS)
bool FDinkScriptSpriteFamilyArtTest::RunTest(const FString&)
{
	if (!IFileManager::Get().FileExists(*DinkArtFamily::DefaultFamiliesPath()))
	{
		AddWarning(TEXT("skipped: no families.json"));
		return true;
	}
	const FString File = FPackageName::LongPackageNameToFilename(TEXT("/Game/Dink/_Generated/Maps/L_Greybox_World"), FPackageName::GetMapPackageExtension());
	if (!IFileManager::Get().FileExists(*File))
	{
		AddWarning(TEXT("skipped: greybox world not imported (Scripts/import_greybox.sh --region all)"));
		return true;
	}
	if (!TestNotNull(TEXT("real world map loads"), UEditorLoadingAndSavingUtils::LoadMap(File))) return false;
	FAssetCompilingManager::Get().FinishAllCompilation();
	ADD_LATENT_AUTOMATION_COMMAND(FStartPIECommand(false));
	ADD_LATENT_AUTOMATION_COMMAND(FDinkScriptSpriteFamilyCheck(this));
	ADD_LATENT_AUTOMATION_COMMAND(FEndPlayMapCommand());
	return true;
}
