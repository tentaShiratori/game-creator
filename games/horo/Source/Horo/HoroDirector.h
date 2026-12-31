#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "UObject/SoftObjectPath.h"
#include "Farewell.h"
#include "HoroDirector.generated.h"

UCLASS(Config=Game)
class AHoroDirector : public AGameModeBase
{
    GENERATED_BODY()
public:
    AHoroDirector();
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    virtual void Tick(float Delta) override;
private:
    friend class FHoroAuto;
    UPROPERTY(Config) FSoftClassPath YuClass;
    UPROPERTY(Config) FSoftClassPath DragonClass;
    UPROPERTY(Config) FSoftClassPath TurtleClass;
    UPROPERTY(Config) FSoftClassPath FoxClass;
    UPROPERTY(Config) FSoftClassPath KnightClass;
    UPROPERTY(Config) FSoftObjectPath MusicSound;
    UPROPERTY() TArray<TObjectPtr<class UAudioComponent>> Audio;
    class AHoroStage* Stage = nullptr;
    TSharedPtr<class SFarewell> UI;
    TSharedPtr<class FHoroAuto> Test;
    FFarewell Story;
    int32 Index = 0;
    float Age = 0;
    double ReadyTime = 0, ShownTime = 0;
    int32 Early=0;
    float LastPress = -10;
    bool Running = false;
    void Restart();
    void Go(int32 Next);
    void Update(float Delta);
    void Confirm();
    void Record(const FFarewellStep& S);
    void Fail(const FString& Message);
};