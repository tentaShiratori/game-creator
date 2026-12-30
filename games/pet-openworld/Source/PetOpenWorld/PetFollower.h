#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "PetFollower.generated.h"

class UAnimSequence;
class USkeletalMesh;
class UStaticMeshComponent;

/** Evolution order. The menu moves one step at a time. */
enum class EPetForm : uint8 { Dog, Wolf, Werewolf, CyborgWerewolf, Count };

/** Loaded assets of one form. The fixed sizes live in PetFollower.cpp. */
USTRUCT()
struct FPetFormAssets
{
	GENERATED_BODY()

	UPROPERTY()
	TObjectPtr<USkeletalMesh> Mesh;

	UPROPERTY()
	TObjectPtr<UAnimSequence> Idle;

	UPROPERTY()
	TObjectPtr<UAnimSequence> Walk;
};

UCLASS()
class PETOPENWORLD_API APetFollower : public ACharacter
{
	GENERATED_BODY()

public:
	APetFollower();

	virtual void Tick(float DeltaSeconds) override;

	EPetForm GetForm() const { return Form; }
	bool CanEvolve() const { return Form != EPetForm::CyborgWerewolf; }
	bool CanDevolve() const { return Form != EPetForm::Dog; }
	bool SetForm(EPetForm NewForm);
	static const TCHAR* FormName(EPetForm InForm);
	USkeletalMesh* FormMesh(EPetForm InForm) const { return Forms[static_cast<int32>(InForm)].Mesh; }
	UAnimSequence* FormIdle(EPetForm InForm) const { return Forms[static_cast<int32>(InForm)].Idle; }
	UStaticMeshComponent* GetWeapon() const { return Weapon; }
	/** Shows the spear in the hand of the cyborg and hides it for every other form. */
	static void FitWeapon(UStaticMeshComponent* Part, USkeletalMeshComponent* Holder, EPetForm InForm);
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

	EPetForm Form = EPetForm::Dog;

	UPROPERTY()
	FPetFormAssets Forms[static_cast<int32>(EPetForm::Count)];

	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Weapon;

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
