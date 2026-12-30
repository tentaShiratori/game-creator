#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "OpenWorldBuilder.generated.h"

class UStaticMesh;
class UMaterialInterface;

UCLASS()
class PETOPENWORLD_API AOpenWorldBuilder : public AActor
{
	GENERATED_BODY()

public:
	AOpenWorldBuilder();

	void BuildAround(const FVector& Origin, AActor* IgnoreActor);

private:
	AActor* SpawnMesh(UStaticMesh* Mesh, const FVector& Location, const FRotator& Rotation, const FVector& Scale, const FLinearColor& Color, bool bEnableCollision);
	float SampleGroundZ(const FVector& Location, float FallbackZ, AActor* IgnoreActor) const;

	UPROPERTY()
	TObjectPtr<UStaticMesh> PlaneMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> SphereMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> CylinderMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> ConeMesh;

	UPROPERTY()
	TObjectPtr<UStaticMesh> CubeMesh;

	UPROPERTY()
	TObjectPtr<UMaterialInterface> BaseMaterial;
};
