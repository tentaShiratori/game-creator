#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "PlayerBoyVerify.generated.h"

UCLASS()
class UPlayerBoyVerify : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual TStatId GetStatId() const override;

private:
	void Finish(bool bSuccess, const FString& Reason);
	bool CheckPose(class ACharacter* Player, const FString& Name, bool bIdle);

	UPROPERTY()
	TObjectPtr<class ACameraActor> Camera;

	UPROPERTY()
	TObjectPtr<class UPointLightComponent> Fill;

	FString Directory;
	FString Pending;
	FString Facts;
	FVector IdleFeet[2] = {};
	FVector JogFeet[2] = {};
	double Started = 0;
	float Elapsed = 0;
	int32 Stage = 0;
	bool bDone = false;
	bool bJumped = false;
	bool bAllValid = true;
};
