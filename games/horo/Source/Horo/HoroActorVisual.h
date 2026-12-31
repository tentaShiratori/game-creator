#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "HoroActorVisual.generated.h"

class UStaticMeshComponent;

struct FHoroPose
{
    float Time = 0, Ember = .5f, Grip = 0, Snort = 0, Laugh = 0, Proud = 0, Sit = 0;
    float Offer=0, HoldTime=0, Release=0, Lower=0, SnortPhase=0, Droop=0;
    bool FollowPaw=false;
    float Track = 0, Bond = 0, Gaze = 1, Book = 0, Press = 0, Walk = 0;
    bool Printed = false;
    FVector Contact = FVector(17,0,40);
};

UCLASS(Abstract)
class AHoroActorVisual : public AActor
{
    GENERATED_BODY()
public:
    AHoroActorVisual();
    virtual void Build() {}
    virtual bool IsReady() const { return true; }
    virtual bool UsesPawContact() const { return false; }
    virtual void SetPose(const FHoroPose& Pose) {}
    virtual FVector Hand() const { return GetActorLocation(); }
    virtual FVector Chest() const { return GetActorLocation(); }
    virtual FVector Tear(float T) const { return Chest()+FVector(0,0,20*(1-T)); }
};

UCLASS(Abstract)
class AHoroProxy : public AHoroActorVisual
{
    GENERATED_BODY()
public:
    virtual void Build() override;
    virtual void SetPose(const FHoroPose& Pose) override;
    virtual FVector Hand() const override;
protected:
    USceneComponent *Torso = nullptr, *Head = nullptr;
    UStaticMeshComponent *Palm = nullptr, *Arm = nullptr;
    UStaticMeshComponent* Ball(USceneComponent* Parent, FVector Pos, FVector Size, uint32 RGB, float Rough = .7f);
};

UCLASS()
class AYuVisual : public AHoroProxy
{
    GENERATED_BODY()
public:
    virtual void Build() override;
    virtual void SetPose(const FHoroPose& Pose) override;
private:
    UStaticMeshComponent* Forearm=nullptr;
    UStaticMeshComponent* Shorts[2]={};
    UStaticMeshComponent* Shins[2]={};
    UStaticMeshComponent* Fingers[5] = {};
    USceneComponent* Net=nullptr;
    USceneComponent *Hat = nullptr, *Book = nullptr, *Print = nullptr, *Feet[2] = {};
};

UCLASS()
class ADragonVisual : public AHoroProxy
{
    GENERATED_BODY()
public:
    virtual void Build() override;
    virtual void SetPose(const FHoroPose& Pose) override;
    virtual FVector Chest() const override;
    virtual FVector Tear(float T) const override;
private:
    UStaticMeshComponent* Coal = nullptr;
    class UPointLightComponent* Fire = nullptr;
};

UCLASS()
class ATurtleVisual : public AHoroProxy
{
    GENERATED_BODY()
public:
    virtual void Build() override;
};

UCLASS()
class AFoxVisual : public AHoroProxy
{
    GENERATED_BODY()
public:
    virtual void Build() override;
};

UCLASS()
class AKnightVisual : public AHoroProxy
{
    GENERATED_BODY()
public:
    virtual void Build() override;
};
