#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "PlayerBoyAnimInstance.generated.h"

class UAnimSequence;

UCLASS()
class PETOPENWORLD_API UPlayerBoyAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	UPlayerBoyAnimInstance(const FObjectInitializer& ObjectInitializer);
	static FString MissingClipName();

	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;

private:
	friend struct FPlayerBoyAnimProxy;

	UPROPERTY()
	TArray<TObjectPtr<UAnimSequence>> Clips;
};
