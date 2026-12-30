#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "PetFollower.generated.h"

class UAnimSequence;
class USkeletalMesh;

UCLASS()
class PETOPENWORLD_API APetFollower : public ACharacter
{
	GENERATED_BODY()

public:
	APetFollower();

	virtual void Tick(float DeltaSeconds) override;

	void SetFollowTarget(AActor* InTarget);

	UFUNCTION(BlueprintPure, Category = "Pet")
	float GetDistanceToTarget() const;

	UFUNCTION(BlueprintPure, Category = "Pet")
	bool IsPlayingWalkAnimation() const;

protected:
	virtual void BeginPlay() override;

private:
	void SetupDogMesh();
	void UpdateLocomotionAnimation(bool bFollowing);
	void PlayLoopingAnimation(UAnimSequence* Animation, float PlayRate);

	UPROPERTY()
	TObjectPtr<USkeletalMesh> DogMeshAsset;

	UPROPERTY()
	TObjectPtr<UAnimSequence> IdleAnimation;

	UPROPERTY()
	TObjectPtr<UAnimSequence> WalkAnimation;

	UPROPERTY()
	TObjectPtr<UAnimSequence> CurrentAnimation;

	UPROPERTY()
	TWeakObjectPtr<AActor> FollowTarget;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float WaitDistance = 180.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float FollowDistance = 220.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float CatchUpDistance = 900.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float TeleportDistance = 3500.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float WalkSpeed = 520.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float RunSpeed = 980.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float MoveAnimSpeedThreshold = 20.f;
};
