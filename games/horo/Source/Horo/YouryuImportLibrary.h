#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "YouryuImportLibrary.generated.h"

class USkeletalMesh;

UCLASS()
class UYouryuImportLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="Youryu")
    static FString PrepareYouryu(USkeletalMesh* Mesh, int32 EmberSlot);
};