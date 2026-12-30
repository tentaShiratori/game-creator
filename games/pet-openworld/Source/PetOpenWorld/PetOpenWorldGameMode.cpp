#include "PetOpenWorldGameMode.h"

#include "GameFramework/Pawn.h"
#include "GameFramework/SpringArmComponent.h"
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

void APetOpenWorldGameMode::SetPlayerDefaults(APawn* PlayerPawn)
{
	Super::SetPlayerDefaults(PlayerPawn);
	if (USpringArmComponent* Boom = PlayerPawn->FindComponentByClass<USpringArmComponent>())
	{
		Boom->TargetArmLength = 320.f;
		Boom->TargetOffset = FVector(0.f, 0.f, 35.f);
	}
}
