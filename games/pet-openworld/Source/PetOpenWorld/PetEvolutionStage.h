#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PetEvolutionStage.generated.h"

class APetFollower;
class UCameraComponent;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;

UCLASS()
class APetEvolutionStage : public AActor
{
	GENERATED_BODY()

public:
	APetEvolutionStage();
	bool Start(APlayerController* Controller, APetFollower* Follower);
	void Advance(float Seconds);
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	void ShowForm(bool bWolf);
	void DrawEnergy(float Time, float Charge, float Burst);

	UPROPERTY()
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY()
	TObjectPtr<USkeletalMeshComponent> Display;

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Shell;

	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> Rings;

	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> Sparks;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Aura;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Sky;

	TWeakObjectPtr<APlayerController> PC;
	TWeakObjectPtr<APetFollower> Pet;
	TWeakObjectPtr<AActor> OldView;
	bool bStarted = false;
	bool bWasWolf = false;
	bool bSwapped = false;
	bool bShowHUD = false;
	bool bDebug = false;
	bool bMoveCamera = false;
	bool bPetHidden = false;
};
