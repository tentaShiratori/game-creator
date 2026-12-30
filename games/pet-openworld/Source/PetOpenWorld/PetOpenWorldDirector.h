#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "PetOpenWorldDirector.generated.h"

class APetFollower;
class AOpenWorldBuilder;

UCLASS()
class PETOPENWORLD_API APetOpenWorldDirector : public AActor
{
	GENERATED_BODY()

public:
	APetOpenWorldDirector();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	APetFollower* GetPet() const { return Pet; }

	static APetOpenWorldDirector* EnsureSpawned(UWorld* World);

private:
	void SetupWorldAndPet();
	void UpdateDash();
	void UpdateVerify(float DeltaSeconds);
	void CaptureShot(const FString& Name);
	void FinishVerify(bool bSuccess, const FString& Detail);

	UPROPERTY()
	TObjectPtr<APetFollower> Pet;

	UPROPERTY()
	TObjectPtr<AOpenWorldBuilder> WorldBuilder;

	bool bWorldReady = false;
	bool bVerifyMode = false;
	bool bVerifyFinished = false;
	float VerifyTime = 0.f;
	int32 VerifyStep = 0;
	FVector VerifyStartLocation = FVector::ZeroVector;
};
