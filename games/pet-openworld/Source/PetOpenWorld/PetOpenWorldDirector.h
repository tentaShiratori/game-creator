#pragma once

#include "CoreMinimal.h"
#include "Containers/Ticker.h"
#include "GameFramework/Actor.h"
#include "PetOpenWorldDirector.generated.h"

class FPetMenu;
class APetFollower;
class AOpenWorldBuilder;

UCLASS()
class PETOPENWORLD_API APetOpenWorldDirector : public AActor
{
	GENERATED_BODY()

public:
	APetOpenWorldDirector();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

	APetFollower* GetPet() const { return Pet; }

	static APetOpenWorldDirector* EnsureSpawned(UWorld* World);

private:
	FTSTicker::FDelegateHandle MenuTicker;
	bool TickMenu(float Delta);
	void UpdateEvolutionVerify(float Delta);
	void FinishEvolutionVerify(bool bSuccess, const FString& Reason);
	void EvolutionShot(const FString& Name);
	TSharedPtr<FPetMenu> Menu;
	bool bEvolutionVerify = false;
	/** Checks the way back from the cyborg to the dog instead of the way up. */
	bool bDevolutionVerify = false;
	double StartedAt = 0;
	int32 Pass = 0;
	int32 Phase = 0;
	int32 Shot = 0;
	float PhaseTime = 0.f;
	FString Facts;
	FString PendingPNG;
	FVector PetStart = FVector::ZeroVector;
	FVector FrozenPlayer = FVector::ZeroVector;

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
