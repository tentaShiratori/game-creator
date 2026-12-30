#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "PetOpenWorldGameMode.generated.h"

UCLASS()
class PETOPENWORLD_API APetOpenWorldGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	APetOpenWorldGameMode();

	virtual void StartPlay() override;
	virtual void SetPlayerDefaults(APawn* PlayerPawn) override;
};
