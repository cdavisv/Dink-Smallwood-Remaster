#include "Hardness/DinkFoundationLiveGeometry.h"

#include "Chaos/ImplicitObjectScaled.h"
#include "Chaos/ShapeInstance.h"
#include "Chaos/TriangleMeshImplicitObject.h"
#include "Physics/PhysicsInterfaceCore.h"
#include "PhysicsEngine/BodyInstance.h"
#include <bit>

namespace DinkFoundationLiveGeometry
{
    FTriangleKey TriangleSignature(const FVector3f& A, const FVector3f& B, const FVector3f& C)
    {
        // Avoid formatting every coordinate nine times under the scene lock.
        // Compare all three rotations so ties on the first vertex are exact.
        const FVector3f Vertices[] = {A, B, C};
        FTriangleKey Key;
        for (int32 I = 0; I < 9; ++I)
        {
            const float V = Vertices[I / 3][I % 3];
            Key[I] = V == 0.f ? 0u : std::bit_cast<uint32>(V);
        }
        FTriangleKey Best = Key;
        for (int32 Rotation : {3, 6})
        {
            FTriangleKey Rotated;
            for (int32 I = 0; I < 9; ++I) Rotated[I] = Key[(I + Rotation) % 9];
            if (Rotated < Best) Best = Rotated;
        }
        return Best;
    }

    bool ReadTriangleSignatures(const FBodyInstance& Body, const FTransform* ExpectedBodyPose,
        TArray<FTriangleKey>& Out, FString& Error)
    {
        TArray<FTriangleKey> Triangles;
        bool bReadTriangles = false;
        Error.Reset();
        FPhysicsCommand::ExecuteRead(Body.GetPhysicsActorHandle(), [&](const FPhysicsActorHandle& Actor)
        {
            if (ExpectedBodyPose &&
                !FPhysicsInterface::GetGlobalPose_AssumesLocked(Actor).Equals(*ExpectedBodyPose, 1e-4))
            {
                Error = TEXT("live physics body pose differs");
                return;
            }

            TArray<FPhysicsShapeHandle> Shapes;
            if (FPhysicsInterface::GetAllShapes_AssumedLocked(Actor, Shapes) != 1 ||
                Shapes.Num() != 1 || !Shapes[0].IsValid() ||
                !FPhysicsInterface::IsQueryShape(Shapes[0]) ||
                !FPhysicsInterface::IsSimulationShape(Shapes[0]))
            {
                Error = TEXT("requires one live query and simulation shape");
                return;
            }

            // Chaos registers unit-scale static mesh shapes as instanced
            // triangle meshes. GetTriMeshGeometry uses a checked dispatcher
            // that does not handle triangle meshes in the installed engine.
            const Chaos::FImplicitObjectRef Geometry = Shapes[0].Shape->GetGeometry();
            if (!Geometry)
            {
                Error = TEXT("live shape has no geometry");
                return;
            }

            Chaos::FVec3 Scale(1);
            Chaos::FReal Margin = 0;
            const auto* TriangleMesh = Chaos::UnwrapImplicit<Chaos::FTriangleMeshImplicitObject>(
                *Geometry, Scale, Margin);
            // The expected triangles are in the fixed component's local
            // frame. Transformed shapes or actual scale/margin cannot match.
            if (!TriangleMesh || Scale != Chaos::FVec3(1) || Margin != 0)
            {
                Error = FString::Printf(
                    TEXT("unsupported live triangle geometry type=%u scale=(%.17g,%.17g,%.17g) margin=%.17g"),
                    static_cast<uint32>(Geometry->GetType()),
                    double(Scale.X), double(Scale.Y), double(Scale.Z), double(Margin));
                return;
            }

            const uint64 ParticleCount = TriangleMesh->Particles().Size();
            auto ReadIndices = [&](const auto& Indices)
            {
                Triangles.Reserve(Indices.Num());
                for (const auto& Index : Indices)
                {
                    if (uint64(Index[0]) >= ParticleCount || uint64(Index[1]) >= ParticleCount ||
                        uint64(Index[2]) >= ParticleCount)
                    {
                        Error = TEXT("live triangle has an invalid vertex index");
                        return false;
                    }
                    Triangles.Add(TriangleSignature(FVector3f(TriangleMesh->Particles().GetX(Index[0])),
                        FVector3f(TriangleMesh->Particles().GetX(Index[1])),
                        FVector3f(TriangleMesh->Particles().GetX(Index[2]))));
                }
                return true;
            };
            const auto& Elements = TriangleMesh->Elements();
            bReadTriangles = Elements.RequiresLargeIndices()
                ? ReadIndices(Elements.GetLargeIndexBuffer())
                : ReadIndices(Elements.GetSmallIndexBuffer());
        });
        if (!bReadTriangles)
        {
            if (Error.IsEmpty())
            {
                Error = TEXT("live physics read did not complete");
            }
            return false;
        }
        Out = MoveTemp(Triangles);
        return true;
    }
}
