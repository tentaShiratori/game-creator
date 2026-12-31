#pragma once
#include "HoroActorVisual.h"
#include "YouryuVisual.generated.h"

class UAnimSequence;
class USkeletalMeshComponent;
class UPointLightComponent;
class UMaterialInstanceDynamic;

UCLASS(Config=Game)
class AYouryuVisual : public AHoroActorVisual
{
    GENERATED_BODY()
public:
    virtual void Build() override;
    virtual void SetPose(const FHoroPose& Pose) override;
    virtual FVector Hand() const override;
    virtual FVector Chest() const override;
    virtual FVector Tear(float T) const override;
    virtual bool UsesPawContact() const override { return true; }
    virtual bool IsReady() const override { return Ready; }
private:
    UPROPERTY(Config) bool FullPower=false;
    UPROPERTY() TArray<TObjectPtr<UAnimSequence>> Clips;
    UPROPERTY() TObjectPtr<USkeletalMeshComponent> Body;
    UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Crystal;
    UPointLightComponent* Flame=nullptr;
    UStaticMeshComponent* Bloom=nullptr;
    FVector PalmOffset, UnderEye, Cheek, Chin;
    bool Ready=false;
};