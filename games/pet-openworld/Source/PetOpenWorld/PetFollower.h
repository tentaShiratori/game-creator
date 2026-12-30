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

	bool IsWolf() const { return bWolf; }
	bool SetWolf(bool bNewWolf);
	USkeletalMesh* FormMesh(bool bForWolf) const;
	UAnimSequence* FormIdle(bool bForWolf) const;
	bool HasForms() const;
	void ReturnBesideTarget();

	void SetFollowTarget(AActor* InTarget);

	UFUNCTION(BlueprintPure, Category = "Pet")
	float GetDistanceToTarget() const;

	UFUNCTION(BlueprintPure, Category = "Pet")
	bool IsPlayingWalkAnimation() const;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	void UpdateCameraVisibility(UWorld* World, ELevelTick TickType, float Delta);
	TWeakObjectPtr<APlayerController> HiddenFor;

	bool bWolf = false;

	UPROPERTY()
	TObjectPtr<USkeletalMesh> WolfMeshAsset;

	UPROPERTY()
	TObjectPtr<UAnimSequence> WolfIdle;

	UPROPERTY()
	TObjectPtr<UAnimSequence> WolfWalk;

	void SetupFormMesh();
	void UpdateLocomotionAnimation(float DeltaSeconds);
	void UpdateFollowOffset(const AActor& Target);

	FVector OffsetOrigin = FVector::ZeroVector;
	FVector FollowOffset = FVector::ZeroVector;
	float FollowSide = 0.f;
	float StillTime = 0.f;
	bool bPursuing = false;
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
	float WaitDistance = 14.f;

	UPROPERTY(EditAnywhere, Category = "Pet")
	float FollowDistance = 40.f;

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
