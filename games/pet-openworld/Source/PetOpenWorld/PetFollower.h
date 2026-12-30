#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "PetFollower.generated.h"

class UStaticMeshComponent;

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

protected:
	virtual void BeginPlay() override;

private:
	void BuildSimpleBody();
	void ApplyColor(UStaticMeshComponent* MeshComp, const FLinearColor& Color);

	UPROPERTY(VisibleAnywhere, Category = "Pet")
	TObjectPtr<UStaticMeshComponent> BodyMesh;

	UPROPERTY(VisibleAnywhere, Category = "Pet")
	TObjectPtr<UStaticMeshComponent> HeadMesh;

	UPROPERTY(VisibleAnywhere, Category = "Pet")
	TObjectPtr<UStaticMeshComponent> EarLeftMesh;

	UPROPERTY(VisibleAnywhere, Category = "Pet")
	TObjectPtr<UStaticMeshComponent> EarRightMesh;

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
};
