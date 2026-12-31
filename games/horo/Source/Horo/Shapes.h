#pragma once
#include "CoreMinimal.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace Shapes
{
    using Mesh = UStaticMeshComponent;
    using V = FVector;
    using C = FLinearColor;
    using R = FRotator;
    template<class T>
    T* Attach(USceneComponent* Parent)
    {
        T* Part = NewObject<T>(Parent->GetOwner());
        Part->SetupAttachment(Parent);
        Part->SetMobility(EComponentMobility::Movable);
        Part->RegisterComponent();
        return Part;
    }
    C Paint(uint32 RGB);
    Mesh* Add(USceneComponent* Parent, const TCHAR* Shape, V Pos, V Size, uint32 RGB,
        R Rot = R::ZeroRotator, float Rough = .72f, float Metal = 0, const TCHAR* Material = TEXT("Surface"));
    UMaterialInstanceDynamic* Mat(Mesh* Part);
    void Span(Mesh* Part, V From, V To, float Width);
}