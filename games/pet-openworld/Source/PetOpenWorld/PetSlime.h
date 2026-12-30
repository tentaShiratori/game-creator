#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "PetSlime.generated.h"

class UAnimSequence;

UCLASS()
class APetSlime : public ACharacter
{
	GENERATED_BODY()

public:
	APetSlime();
	bool LoadForm();
	virtual void Tick(float DeltaSeconds) override;

	enum EClip { Idle, Walk, Attack, Spit, HitReact, Faint };
	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> Clips;

private:
	FVector Home = FVector::ZeroVector;
	FVector Direction = FVector::ZeroVector;
	float Remaining = 2.f;
	bool bWalking = false;
};
