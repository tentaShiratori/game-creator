#include "Shapes.h"
#include "Engine/StaticMesh.h"

namespace Shapes
{
    C Paint(uint32 RGB)
    {
        return C::FromSRGBColor(FColor(RGB>>16, RGB>>8, RGB, 255));
    }

    Mesh* Add(USceneComponent* Parent, const TCHAR* Shape, V Pos, V Size, uint32 RGB,
        R Rot, float Rough, float Metal, const TCHAR* Material)
    {
        Mesh* Part = Attach<Mesh>(Parent);
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,
            *FString::Printf(TEXT("/Engine/BasicShapes/%s.%s"),Shape,Shape)));
        Part->SetRelativeLocationAndRotation(Pos, Rot);
        Part->SetRelativeScale3D(Size/100.);
        auto* Base = LoadObject<UMaterialInterface>(nullptr,
            *FString::Printf(TEXT("/Game/Horo/M_Horo%s.M_Horo%s"),Material,Material));
        if (Base)
        {
            auto* M = Part->CreateDynamicMaterialInstance(0,Base);
            M->SetVectorParameterValue(TEXT("Color"), Paint(RGB));
            M->SetScalarParameterValue(TEXT("Roughness"), Rough);
            M->SetScalarParameterValue(TEXT("Metallic"), Metal);
        }
        return Part;
    }

    UMaterialInstanceDynamic* Mat(Mesh* Part)
    {
        return CastChecked<UMaterialInstanceDynamic>(Part->GetMaterial(0));
    }

    void Span(Mesh* Part, V From, V To, float Width)
    {
        Part->SetRelativeLocationAndRotation((From+To)*.5, FRotationMatrix::MakeFromZ(To-From).Rotator());
        Part->SetRelativeScale3D(V(Width,Width,(To-From).Size()+.4*Width)/100.);
    }
}