#include "YouryuAnim.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AnimSequence.h"
#include "BoneContainer.h"
#include "TwoBoneIK.h"

namespace
{
    using Index=FCompactPoseBoneIndex;

    FTransform Component(const FCompactPose& Bones,Index Bone)
    {
        FTransform Result=Bones[Bone];
        for (Index Parent=Bones.GetParentBoneIndex(Bone);Parent.GetInt()>=0;Parent=Bones.GetParentBoneIndex(Parent))
            Result*=Bones[Parent];
        return Result;
    }

    struct FYouryuProxy final : FAnimInstanceProxy
    {
        explicit FYouryuProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}
        FHoroPose Frame;
        FVector Goal=FVector::ZeroVector, PalmOffset=FVector::ZeroVector;
        FQuat MeshRotation=FQuat::Identity;
        TArray<UAnimSequence*> Clips;

        void Sample(FPoseContext& Out,int32 Slot,float Time,bool Loop=false) const
        {
            UAnimSequence* Clip=Clips[Slot];
            double Duration=Clip->GetPlayLength();
            double At=Loop?FMath::Fmod(double(Time),Duration):FMath::Clamp(double(Time),0.,Duration);
            FAnimationPoseData Data(Out);
            Clip->GetAnimationPose(Data,FAnimExtractContext(At,false,FDeltaTimeRecord(),Loop));
        }

        virtual bool Evaluate(FPoseContext& Output) override
        {
            Output.ResetToRefPose();
            if (Clips.Num()!=5) return true;
            const auto& P=Frame;
            Sample(Output,0,P.Time,true);
            auto& Bones=Output.Pose;
            const auto& Required=Bones.GetBoneContainer();
            auto Find=[&](const TCHAR* Name)
            {
                int32 Id=Required.GetReferenceSkeleton().FindBoneIndex(FName(Name));
                return Id<0?Index(INDEX_NONE):Required.MakeCompactPoseIndex(FMeshPoseBoneIndex(Id));
            };
            Index Neck=Find(TEXT("neck_01")), Head=Find(TEXT("head"));
            Index Upper=Find(TEXT("upperarm_l")), Lower=Find(TEXT("lowerarm_l")), Hand=Find(TEXT("hand_l"));
            if (Neck.GetInt()<0 || Head.GetInt()<0 || Upper.GetInt()<0 || Lower.GetInt()<0 || Hand.GetInt()<0)
                return true;

            if (P.Offer>0 && P.Lower<1)
            {
                FPoseContext Reach(Output);
                float Weight=FMath::SmoothStep(0.f,.30f,P.Offer)*(1-P.Lower);
                if (P.Offer<1)
                {
                    // OfferPaw starts standing. Keep the seated pelvis and skip the standing lead-in.
                    Sample(Reach,1,.82f+2.18f*P.Offer);
                    for (auto I : Bones.ForEachBoneIndex())
                    {
                        Index Parent=I;
                        while (Parent.GetInt()>=0 && Parent!=Upper) Parent=Bones.GetParentBoneIndex(Parent);
                        if (Parent==Upper || I==Bones.GetParentBoneIndex(Upper))
                            Bones[I].BlendWith(Reach.Pose[I],Weight);
                        else Bones[I].BlendWith(Reach.Pose[I],FMath::SmoothStep(.1f,.9f,P.Offer));
                    }
                }
                else
                {
                    Sample(Reach,2,P.HoldTime,true);
                    for (auto I : Bones.ForEachBoneIndex()) Bones[I].BlendWith(Reach.Pose[I],Weight);
                }
                FTransform A=Component(Bones,Upper), B=Component(Bones,Lower), C=Component(Bones,Hand);
                Index Shoulder=Bones.GetParentBoneIndex(Upper);
                FTransform Parent=Component(Bones,Shoulder);
                FVector Target=Goal;
                if (P.Release>0)
                {
                    // The snout tip in the FBX rest pose is 23.2 cm ahead of the head joint.
                    FTransform Rest=Required.GetRefPoseTransform(Head);
                    for (Index I=Bones.GetParentBoneIndex(Head);I.GetInt()>=0;I=Bones.GetParentBoneIndex(I))
                        Rest*=Required.GetRefPoseTransform(I);
                    FVector Tip=Rest.InverseTransformVector(MeshRotation.UnrotateVector(FVector(23.2,0,5.5)));
                    FVector Nose=MeshRotation.RotateVector(Component(Bones,Head).TransformPosition(Tip));
                    FVector Out(FMath::Max(38.,Nose.X+9.),-10,FMath::Min(26.,Nose.Z-10.));
                    Target=FMath::Lerp(Goal,MeshRotation.UnrotateVector(Out),P.Release);
                    FVector Forward=MeshRotation.UnrotateVector(FVector(1,0,.08).GetSafeNormal());
                    FQuat Turn=FQuat::FindBetweenNormals(C.TransformVector(PalmOffset).GetSafeNormal(),Forward);
                    C.SetRotation((FQuat::Slerp(FQuat::Identity,Turn,P.Release)*C.GetRotation()).GetNormalized());
                }
                FVector Wrist=Target-C.TransformVector(PalmOffset);
                if (P.Release>0)
                {
                    double Length=FVector::Dist(A.GetLocation(),B.GetLocation())+FVector::Dist(B.GetLocation(),C.GetLocation());
                    FVector Span=Wrist-A.GetLocation();
                    FVector Shift=(Span-Span.GetClampedToMaxSize(Length-.5)).GetClampedToMaxSize(5.)*P.Release*(1-P.Lower);
                    Parent.AddToTranslation(Shift);
                    A.AddToTranslation(Shift);
                    B.AddToTranslation(Shift);
                    C.AddToTranslation(Shift);
                    Bones[Shoulder]=Parent.GetRelativeTransform(Component(Bones,Bones.GetParentBoneIndex(Shoulder)));
                }
                float Alpha=FMath::SmoothStep(.25f,.74f,P.Offer)*(1-P.Lower);
                FVector Pole=B.GetLocation()+MeshRotation.UnrotateVector(FVector(-7,-10,-14));
                AnimationCore::SolveTwoBoneIK(A,B,C,Pole,Wrist,false,1.,1.);
                Bones[Upper].BlendWith(A.GetRelativeTransform(Parent),Alpha);
                Bones[Lower].BlendWith(B.GetRelativeTransform(A),Alpha);
                Bones[Hand].BlendWith(C.GetRelativeTransform(B),Alpha);
            }

            // Keep the seated legs and retain idle blinks when the gesture is less closed.
            if (P.SnortPhase>0 || P.Droop>0)
            {
                FPoseContext Gesture(Output);
                bool Snorting=P.SnortPhase>0;
                const float Strength=Snorting?.67f:.28f*(1-P.Sit);
                Sample(Gesture,Snorting?3:4,Snorting?P.SnortPhase*Clips[3]->GetPlayLength():P.Droop*2.5f);
                for (Index Lid : {Find(TEXT("eyelid_l")),Find(TEXT("eyelid_r"))})
                {
                    if (Lid.GetInt()<0) continue;
                    const FQuat Rest=Required.GetRefPoseTransform(Lid).GetRotation();
                    FQuat Delta=Gesture.Pose[Lid].GetRotation()*Rest.Inverse();
                    if (!Snorting) Delta=FQuat::Slerp(FQuat::Identity,Delta,1-P.Sit);
                    if (Delta.AngularDistance(FQuat::Identity)>Bones[Lid].GetRotation().AngularDistance(Rest))
                        Bones[Lid].SetRotation((Delta*Rest).GetNormalized());
                }
                for (Index I : {Neck,Find(TEXT("neck_02")),Head,Find(TEXT("jaw"))})
                {
                    if (I.GetInt()<0) continue;
                    FQuat Delta=Gesture.Pose[I].GetRotation()*Required.GetRefPoseTransform(I).GetRotation().Inverse();
                    Bones[I].SetRotation((FQuat::Slerp(FQuat::Identity,Delta,Strength)*Bones[I].GetRotation()).GetNormalized());
                }
            }
            auto Tilt=[&](Index I,float Pitch,float Yaw)
            {
                FTransform Parent=Component(Bones,Bones.GetParentBoneIndex(I));
                FQuat Basis=MeshRotation*Parent.GetRotation();
                FQuat Delta=Basis.Inverse()*FRotator(Pitch,Yaw,0).Quaternion()*Basis;
                Bones[I].SetRotation((Delta*Bones[I].GetRotation()).GetNormalized());
            };
            Index Spine=Find(TEXT("spine_02"));
            if (Spine.GetInt()>=0) Tilt(Spine,4*P.Proud+1.4f*P.Laugh,0);
            float Pitch=16*P.Gaze+2*P.Proud-4*P.Droop*(1-P.Sit);
            float Yaw=-16*P.Droop*(1-P.Sit)+FMath::Clamp(P.Track+(-22+42*P.Bond)*P.Gaze,-31.f,28.f);
            Tilt(Neck,Pitch*.38f,Yaw*.4f);
            Tilt(Head,Pitch*.62f,Yaw*.6f);
            return true;
        }
    };
}

FAnimInstanceProxy* UYouryuAnim::CreateAnimInstanceProxy() { return new FYouryuProxy(this); }
void UYouryuAnim::DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy) { delete static_cast<FYouryuProxy*>(Proxy); }

void UYouryuAnim::SetFrame(const FHoroPose& Pose,const FVector& Goal,const FVector& PalmOffset,
    const FQuat& MeshRotation,const TArray<TObjectPtr<UAnimSequence>>& Sequences)
{
    auto& State=GetProxyOnGameThread<FYouryuProxy>();
    State.Frame=Pose;
    State.Goal=Goal;
    State.PalmOffset=PalmOffset;
    State.MeshRotation=MeshRotation;
    State.Clips.Reset();
    for (const auto& Clip : Sequences) State.Clips.Add(Clip.Get());
}
