#include "PetOpenWorldGameMode.h"

#include "PetOpenWorldDirector.h"
#include "UObject/ConstructorHelpers.h"

APetOpenWorldGameMode::APetOpenWorldGameMode()
{
	static ConstructorHelpers::FClassFinder<APawn> PlayerPawnBPClass(TEXT("/Game/ThirdPerson/Blueprints/BP_ThirdPersonCharacter"));
	if (PlayerPawnBPClass.Succeeded())
	{
		DefaultPawnClass = PlayerPawnBPClass.Class;
	}

	static ConstructorHelpers::FClassFinder<APlayerController> PlayerControllerBPClass(TEXT("/Game/ThirdPerson/Blueprints/BP_ThirdPersonPlayerController"));
	if (PlayerControllerBPClass.Succeeded())
	{
		PlayerControllerClass = PlayerControllerBPClass.Class;
	}
}

void APetOpenWorldGameMode::StartPlay()
{
	Super::StartPlay();
	APetOpenWorldDirector::EnsureSpawned(GetWorld());
}
