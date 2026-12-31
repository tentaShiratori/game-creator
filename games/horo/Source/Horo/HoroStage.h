#pragma once
#include "HoroActorVisual.h"
#include "Farewell.h"
#include "UObject/SoftObjectPath.h"
#include "HoroStage.generated.h"

UCLASS()
class AHoroStage : public AActor
{
    GENERATED_BODY()
public:
    AHoroStage();
    bool Build(const TArray<FSoftClassPath>& Classes);
    void ResetScene();
    void BeginStep(const FFarewellStep& S);
    void Advance(float Delta, float Age);
    bool IsInitial(float ExpectedBlack = 0) const;
    FVector CameraEye() const { return Eye; }
    float Fade = 0;
    FString View;
private:
    void Landscape();
    void Portal();
    void Frame(float Delta);
    void Perform(const FString& Cue, float T);
    void Place();
    TArray<AHoroActorVisual*> CastList;
    class UCameraComponent* Lens = nullptr;
    USceneComponent* Gate = nullptr;
    UStaticMeshComponent *Sky = nullptr, *Forest = nullptr, *Pool = nullptr, *Thread = nullptr, *Drop = nullptr, *Mark = nullptr;
    FHoroPose Pose;
    FFarewellStep Step;
    class UDirectionalLightComponent* EdgeLight=nullptr;
    class UPointLightComponent *Spill = nullptr, *Rim = nullptr;
    float Gather=0, Open=0, Walk=0, Turn=0, Enter=0, Tear=0, Black=0;
    float Aim=.5f, ShotAge=0;
    FVector Eye, Focus;
    float Field=0;
    FVector BondEye, BondTarget, BondSpot, BondPaw;
    float BondFov=0, BondYaw=0, Curtain=0;
    bool Fresh=true, Crossing=false, Solo=false;
};
