#include "YouryuVisual.h"
#include "YouryuAnim.h"
#include "Shapes.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/Scene.h"

namespace
{
    template<typename T>
    T* LoadYouryu(const FString& Name)
    {
        return LoadObject<T>(nullptr,*FString::Printf(TEXT("/Game/Horo/Youryu/%s.%s"),*Name,*Name));
    }
}

void AYouryuVisual::Build()
{
    auto Error=[](const FString& Detail)
    {
        UE_LOG(LogTemp,Error,TEXT("HORO_YOURYU_ERROR %s. Run Tools/import_youryu.py"),*Detail);
    };
    USkeletalMesh* Asset=LoadYouryu<USkeletalMesh>(TEXT("SK_Youryu"));
    if (!Asset || !Asset->GetSkeleton()) { Error(TEXT("Missing SK_Youryu or Skeleton")); return; }
    for (const TCHAR* Name : {TEXT("SitIdle"),TEXT("OfferPaw"),TEXT("OfferHold"),TEXT("Snort"),TEXT("Droop")})
    {
        UAnimSequence* Clip=LoadYouryu<UAnimSequence>(FString(TEXT("AS_Youryu_"))+Name);
        if (!Clip || Clip->GetSkeleton()!=Asset->GetSkeleton() || Clip->GetPlayLength()<=0)
        { Error(Name); return; }
        Clips.Add(Clip);
    }
    Body=Shapes::Attach<USkeletalMeshComponent>(GetRootComponent());
    Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Body->SetSkeletalMesh(Asset);
    Body->SetLightingChannels(true,true,false);
    Body->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    Body->SetComponentTickEnabled(false);
    Body->SetForcedLOD(1);
    const auto& Ref=Asset->GetRefSkeleton();
    for (const TCHAR* Name : {TEXT("pelvis"),TEXT("spine_02"),TEXT("neck_01"),TEXT("neck_02"),
        TEXT("eyelid_l"),TEXT("eyelid_r"),TEXT("head"),TEXT("hand_l"),TEXT("middle_l"),TEXT("clavicle_l"),TEXT("upperarm_l"),TEXT("lowerarm_l")})
        if (Body->GetBoneIndex(Name)<0) { Error(Name); return; }
    if (!Body->DoesSocketExist(TEXT("YouryuCoal"))) { Error(TEXT("Missing YouryuCoal")); return; }

    auto Rest=[&](FName Name){ return Ref.GetBoneAbsoluteTransform(Body->GetBoneIndex(Name)); };
    const FTransform Skull=Rest(TEXT("head"));
    FVector Forward=Skull.GetLocation()-Rest(TEXT("pelvis")).GetLocation();
    Forward.Z=0;
    Body->SetRelativeRotation(FRotator(0,-Forward.Rotation().Yaw,0));
    PalmOffset=Rest(TEXT("hand_l")).InverseTransformPosition(Rest(TEXT("middle_l")).GetLocation())*.78;
    auto Face=[&](FVector FromHead)
    {
        return Skull.InverseTransformVector(Body->GetRelativeRotation().UnrotateVector(FromHead));
    };
    UnderEye=Face(FVector(14.1,10.2,5.1));
    Cheek=Face(FVector(15.7,10.3,1.7));
    Chin=Face(FVector(16.6,6.5,-3.4));

    int32 Shell=Body->GetMaterialIndex(TEXT("M_Obsidian"));
    int32 Ember=Body->GetMaterialIndex(TEXT("M_Ember"));
    UMaterialInterface* Skin=LoadYouryu<UMaterialInterface>(FullPower?TEXT("MI_Youryu_Full"):TEXT("MI_Youryu_Spent"));
    if (Shell<0 || Ember<0 || !Skin) { Error(TEXT("Missing Youryu materials")); return; }
    Body->SetMaterial(Shell,Skin);
    Crystal=Body->CreateDynamicMaterialInstance(Ember);
    if (!Crystal) { Error(TEXT("Missing M_YouryuEmber")); return; }
    Crystal->SetScalarParameterValue(TEXT("CrackGlow"),FullPower?4.f:0.f);
    Crystal->SetScalarParameterValue(TEXT("Roughness"),FullPower?.23f:.38f);
    Bloom=Shapes::Add(GetRootComponent(),TEXT("Plane"),FVector(0),FVector(1),0xff8c38,
        FRotator(90,0,0),0,0,TEXT("Ember"));
    Bloom->SetCastShadow(false);
    Flame=Shapes::Attach<UPointLightComponent>(GetRootComponent());
    Flame->SetIntensityUnits(ELightUnits::Candelas);
    Flame->SetLightColor(FLinearColor(1,.24f,.04f));
    Flame->SetAttenuationRadius(23);
    Flame->SetCastShadows(false);
    Body->SetAnimInstanceClass(UYouryuAnim::StaticClass());
    Ready=Body->GetAnimInstance()!=nullptr;
    if (!Ready) Error(TEXT("Cannot initialize UYouryuAnim"));
}

void AYouryuVisual::SetPose(const FHoroPose& P)
{
    FVector Goal=P.Contact+FVector(4+P.Book*(11-10*P.Press),3+P.Book*(12-11*P.Press),0);
    auto* Anim=CastChecked<UYouryuAnim>(Body->GetAnimInstance());
    Anim->SetFrame(P,Body->GetComponentTransform().InverseTransformPosition(Goal),PalmOffset,
                   Body->GetRelativeRotation().Quaternion(),Clips);
    // No tick function means RefreshBoneTransforms completes before the child's grip is placed.
    Body->TickAnimation(0.f,false);
    Body->RefreshBoneTransforms();
    FVector Center=Chest();
    FVector Normal=GetActorForwardVector();
    Bloom->SetWorldLocation(Center+Normal*1.05);
    Flame->SetWorldLocation(Center+Normal*3.4);
    float Energy=P.Ember*(1+.08f*FMath::Sin(P.Time*2.3f));
    float Boost=FMath::SmoothStep(.05f,.2f,P.Ember);
    float Radius=(.052f+.103f*Energy)*(1+.14f*Boost);
    Bloom->SetRelativeScale3D(FVector(Radius,Radius,1));
    Shapes::Mat(Bloom)->SetScalarParameterValue(TEXT("Strength"),1.6f+3*Energy+.44f*Boost);
    Shapes::Mat(Bloom)->SetScalarParameterValue(TEXT("Haze"),.036f+.115f*Energy);
    Crystal->SetScalarParameterValue(TEXT("Power"),.94f+6*Energy+.5f*Boost);
    Flame->SetIntensity(.0007f+.055f*Energy*Energy);
}

FVector AYouryuVisual::Hand() const
{
    return Body->GetSocketTransform(TEXT("hand_l")).TransformPosition(PalmOffset);
}

FVector AYouryuVisual::Chest() const
{
    return Body->GetSocketLocation(TEXT("YouryuCoal"));
}

FVector AYouryuVisual::Tear(float T) const
{
    FVector Local=T<.55f?FMath::Lerp(UnderEye,Cheek,T/.55f):FMath::Lerp(Cheek,Chin,(T-.55f)/.45f);
    return Body->GetSocketTransform(TEXT("head")).TransformPosition(Local);
}
