#include "PetOpenWorldSubsystem.h"

#include "PetOpenWorldDirector.h"
#include "Engine/World.h"

void UPetOpenWorldSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);

	if (InWorld.IsGameWorld())
	{
		APetOpenWorldDirector::EnsureSpawned(&InWorld);
	}
}
