#pragma once
#include "Animation/AnimInstance.h"
#include "HoroActorVisual.h"
#include "YouryuAnim.generated.h"

class UAnimSequence;

UCLASS(Transient)
class UYouryuAnim : public UAnimInstance
{
    GENERATED_BODY()
public:
    virtual bool CanRunParallelWork() const override { return false; }
    void SetFrame(const FHoroPose& Pose, const FVector& Goal, const FVector& PalmOffset,
        const FQuat& MeshRotation, const TArray<TObjectPtr<UAnimSequence>>& Sequences);
protected:
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
    virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy) override;
};