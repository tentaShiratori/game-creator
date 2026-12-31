#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PetBattle.h"
#include "PetBattleStage.generated.h"

class APetFollower;
class APetSlime;
class UCameraComponent;
class UInstancedStaticMeshComponent;

UCLASS()
class APetBattleStage : public AActor
{
	GENERATED_BODY()

public:
	APetBattleStage();
	bool Start(APlayerController* Controller, APetFollower* Follower, APetSlime* Enemy);
	void Advance(const PetBattle::FEvent* Event, float Progress, float Delta);
	bool IsWeaponVisible() const;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	UPROPERTY()
	TObjectPtr<UCameraComponent> Camera;
	UPROPERTY()
	TObjectPtr<USkeletalMeshComponent> PetModel;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Weapon;
	UPROPERTY()
	TObjectPtr<USkeletalMeshComponent> SlimeModel;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Ground;
	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> Hills;
	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> GrassBlades;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Projectile;

	TWeakObjectPtr<APetFollower> Pet;
	TWeakObjectPtr<APetSlime> Slime;
	TWeakObjectPtr<APlayerController> PC;
	TWeakObjectPtr<AActor> OldView;
	bool bShowHUD = false;
	bool bMoveCamera = false;
	bool bDebug = false;
	bool bPetHidden = false;
	bool bStarted = false;
	float Clock = 0.f;
	float Distance = 155.f;
	int32 Fallen = INDEX_NONE;
	int32 Clip = INDEX_NONE;
};
