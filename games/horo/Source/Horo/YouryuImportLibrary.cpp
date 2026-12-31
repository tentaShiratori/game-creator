#include "YouryuImportLibrary.h"
#include "Animation/Skeleton.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkeletalMeshSocket.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkeletalMeshLODRenderData.h"

FString UYouryuImportLibrary::PrepareYouryu(USkeletalMesh* Mesh, int32 EmberSlot)
{
#if WITH_EDITOR
    if (!Mesh || !Mesh->GetSkeleton()) return TEXT("Missing Youryu skeleton");
    USkeleton* Rig=Mesh->GetSkeleton();
    Rig->Modify();
    for (int32 I=0;I<Rig->GetReferenceSkeleton().GetNum();++I)
    {
        Rig->SetBoneTranslationRetargetingMode(I,EBoneTranslationRetargetingMode::Animation);
        if (Rig->GetBoneTranslationRetargetingMode(I)!=EBoneTranslationRetargetingMode::Animation)
            return TEXT("Translation retargeting failed");
    }
    Rig->MarkPackageDirty();
    auto* Data=Mesh->GetResourceForRendering();
    if (!Data || !Data->LODRenderData.Num()) return TEXT("No Youryu LOD0");
    const auto& Lod=Data->LODRenderData[0];
    if (!Mesh->GetHasVertexColors() || !Lod.StaticVertexBuffers.ColorVertexBuffer.GetNumVertices())
        return TEXT("Missing LOD0 vertex colors");
    FBox Bounds(ForceInit);
    for (const auto& Section : Lod.RenderSections)
        if (Section.MaterialIndex==EmberSlot)
            for (int32 I=0;I<Section.GetNumVertices();++I)
            {
                const uint32 Vertex=Section.BaseVertexIndex+I;
                if (Lod.StaticVertexBuffers.ColorVertexBuffer.VertexColor(Vertex).G < .05f*255.f)
                    Bounds+=FVector(Lod.StaticVertexBuffers.PositionVertexBuffer.VertexPosition(Vertex));
            }
    const auto& Ref=Mesh->GetRefSkeleton();
    int32 Spine=Ref.FindBoneIndex(TEXT("spine_02"));
    if (!Bounds.IsValid) return TEXT("No M_Ember crystal vertices with G < 0.05");
    if (Bounds.GetSize().GetMax()>4) return TEXT("M_Ember crystal exceeds 4 cm");
    if (Spine==INDEX_NONE) return TEXT("Missing spine_02");
    Mesh->Modify();
    auto& Sockets=Mesh->GetMeshOnlySocketList();
    USkeletalMeshSocket* Socket=nullptr;
    for (auto& S : Sockets) if (S && S->SocketName==TEXT("YouryuCoal")) Socket=S.Get();
    if (!Socket)
    {
        Socket=NewObject<USkeletalMeshSocket>(Mesh);
        Socket->SocketName=TEXT("YouryuCoal");
        Sockets.Add(Socket);
    }
    Socket->BoneName=TEXT("spine_02");
    Socket->RelativeLocation=Ref.GetBoneAbsoluteTransform(Spine).InverseTransformPosition(Bounds.GetCenter());
    Mesh->MarkPackageDirty();
    UE_LOG(LogTemp,Display,TEXT("Youryu M_Ember ref=%s socket=%s"),*Bounds.GetCenter().ToString(),*Socket->RelativeLocation.ToString());
    return FString();
#else
    return TEXT("Editor only");
#endif
}
