#include "OpenWorldBuilder.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"

AOpenWorldBuilder::AOpenWorldBuilder()
{
	PrimaryActorTick.bCanEverTick = false;
}

void AOpenWorldBuilder::BuildAround(const FVector& Origin, AActor* IgnoreActor)
{
	PlaneMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	SphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	CylinderMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	ConeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cone.Cone"));
	CubeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	BaseMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));

	const float GroundZ = SampleGroundZ(Origin, Origin.Z - 96.f, IgnoreActor);

	if (CubeMesh)
	{
		SpawnMesh(CubeMesh, FVector(Origin.X, Origin.Y, GroundZ - 58.f), FRotator::ZeroRotator, FVector(900.f, 900.f, 1.f), FLinearColor(0.34f, 0.62f, 0.24f), true);
	}

	FRandomStream Rng(20261230);

	for (int32 Index = 0; Index < 18; ++Index)
	{
		const float Angle = Rng.FRandRange(0.f, 2.f * PI);
		const float Radius = Rng.FRandRange(1800.f, 18000.f);
		const FVector HillLoc(Origin.X + FMath::Cos(Angle) * Radius, Origin.Y + FMath::Sin(Angle) * Radius, GroundZ - 80.f);
		const float Width = Rng.FRandRange(10.f, 28.f);
		const float Height = Rng.FRandRange(3.5f, 8.f);
		SpawnMesh(SphereMesh, HillLoc, FRotator::ZeroRotator, FVector(Width, Width, Height), FLinearColor(0.28f, 0.52f, 0.2f), true);
	}

	for (int32 Index = 0; Index < 70; ++Index)
	{
		const float Angle = Rng.FRandRange(0.f, 2.f * PI);
		const float Radius = Rng.FRandRange(1400.f, 20000.f);
		const FVector Base(Origin.X + FMath::Cos(Angle) * Radius, Origin.Y + FMath::Sin(Angle) * Radius, GroundZ);
		const float TrunkHeight = Rng.FRandRange(3.2f, 5.4f);
		SpawnMesh(CylinderMesh, Base + FVector(0.f, 0.f, TrunkHeight * 50.f), FRotator::ZeroRotator, FVector(0.55f, 0.55f, TrunkHeight), FLinearColor(0.32f, 0.18f, 0.08f), true);
		SpawnMesh(ConeMesh, Base + FVector(0.f, 0.f, TrunkHeight * 100.f + 80.f), FRotator::ZeroRotator, FVector(2.6f, 2.6f, 3.4f), FLinearColor(0.12f, 0.38f, 0.14f), true);
	}

	for (int32 Index = 0; Index < 40; ++Index)
	{
		const float Angle = Rng.FRandRange(0.f, 2.f * PI);
		const float Radius = Rng.FRandRange(1200.f, 19000.f);
		const FVector RockLoc(Origin.X + FMath::Cos(Angle) * Radius, Origin.Y + FMath::Sin(Angle) * Radius, GroundZ + 20.f);
		const FVector Scale(Rng.FRandRange(1.2f, 3.4f), Rng.FRandRange(1.1f, 3.0f), Rng.FRandRange(0.7f, 1.8f));
		UStaticMesh* RockMesh = (Index % 2 == 0) ? SphereMesh.Get() : CubeMesh.Get();
		SpawnMesh(RockMesh, RockLoc, FRotator(0.f, Rng.FRandRange(0.f, 360.f), 0.f), Scale, FLinearColor(0.38f, 0.38f, 0.36f), true);
	}
}

AActor* AOpenWorldBuilder::SpawnMesh(UStaticMesh* Mesh, const FVector& Location, const FRotator& Rotation, const FVector& Scale, const FLinearColor& Color, bool bEnableCollision)
{
	if (!Mesh || !GetWorld())
	{
		return nullptr;
	}

	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStaticMeshActor* MeshActor = GetWorld()->SpawnActor<AStaticMeshActor>(AStaticMeshActor::StaticClass(), Location, Rotation, Params);
	if (!MeshActor)
	{
		return nullptr;
	}

	MeshActor->Tags.Add(TEXT("PetOpenWorldGenerated"));
	MeshActor->SetMobility(EComponentMobility::Movable);
	UStaticMeshComponent* Comp = MeshActor->GetStaticMeshComponent();
	Comp->SetStaticMesh(Mesh);
	Comp->SetWorldScale3D(Scale);
	MeshActor->SetActorEnableCollision(bEnableCollision);
	Comp->SetCollisionEnabled(bEnableCollision ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
	if (bEnableCollision)
	{
		Comp->SetCollisionProfileName(TEXT("BlockAll"));
		Comp->SetCollisionObjectType(ECC_WorldStatic);
		Comp->RecreatePhysicsState();
	}

	if (BaseMaterial)
	{
		UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(BaseMaterial, MeshActor);
		Mid->SetVectorParameterValue(TEXT("Color"), Color);
		Comp->SetMaterial(0, Mid);
	}

	return MeshActor;
}

float AOpenWorldBuilder::SampleGroundZ(const FVector& Location, float FallbackZ, AActor* IgnoreActor) const
{
	if (!GetWorld())
	{
		return FallbackZ;
	}

	FHitResult Hit;
	const FVector Start = Location - FVector(0.f, 0.f, 80.f);
	const FVector End = Location - FVector(0.f, 0.f, 4000.f);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(PetOpenWorldGround), false);
	if (IgnoreActor)
	{
		Params.AddIgnoredActor(IgnoreActor);
	}
	if (GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_WorldStatic, Params))
	{
		return Hit.ImpactPoint.Z;
	}
	return FallbackZ;
}
