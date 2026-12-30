#include "PetFollower.h"

#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "AIController.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "UObject/ConstructorHelpers.h"

APetFollower::APetFollower()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(34.f, 40.f);

	bUseControllerRotationPitch = false;
	bUseControllerRotationYaw = false;
	bUseControllerRotationRoll = false;

	GetCharacterMovement()->bOrientRotationToMovement = true;
	GetCharacterMovement()->RotationRate = FRotator(0.f, 540.f, 0.f);
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	GetCharacterMovement()->bRunPhysicsWithNoController = true;
	AutoPossessAI = EAutoPossessAI::PlacedInWorldOrSpawned;
	AIControllerClass = AAIController::StaticClass();
	GetCharacterMovement()->JumpZVelocity = 420.f;
	GetCharacterMovement()->AirControl = 0.3f;
	GetCharacterMovement()->BrakingDecelerationWalking = 1800.f;

	GetMesh()->SetHiddenInGame(true);
	GetMesh()->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	BodyMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BodyMesh"));
	BodyMesh->SetupAttachment(RootComponent);
	BodyMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	HeadMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("HeadMesh"));
	HeadMesh->SetupAttachment(RootComponent);
	HeadMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	EarLeftMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("EarLeftMesh"));
	EarLeftMesh->SetupAttachment(RootComponent);
	EarLeftMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	EarRightMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("EarRightMesh"));
	EarRightMesh->SetupAttachment(RootComponent);
	EarRightMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereMesh(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> ConeMesh(TEXT("/Engine/BasicShapes/Cone.Cone"));
	if (SphereMesh.Succeeded())
	{
		BodyMesh->SetStaticMesh(SphereMesh.Object);
		HeadMesh->SetStaticMesh(SphereMesh.Object);
	}
	if (ConeMesh.Succeeded())
	{
		EarLeftMesh->SetStaticMesh(ConeMesh.Object);
		EarRightMesh->SetStaticMesh(ConeMesh.Object);
	}

	BodyMesh->SetRelativeLocation(FVector(0.f, 0.f, -8.f));
	BodyMesh->SetRelativeScale3D(FVector(0.7f, 0.55f, 0.5f));

	HeadMesh->SetRelativeLocation(FVector(28.f, 0.f, 16.f));
	HeadMesh->SetRelativeScale3D(FVector(0.38f, 0.34f, 0.34f));

	EarLeftMesh->SetRelativeLocation(FVector(30.f, -10.f, 36.f));
	EarLeftMesh->SetRelativeRotation(FRotator(0.f, 0.f, -18.f));
	EarLeftMesh->SetRelativeScale3D(FVector(0.12f, 0.08f, 0.22f));

	EarRightMesh->SetRelativeLocation(FVector(30.f, 10.f, 36.f));
	EarRightMesh->SetRelativeRotation(FRotator(0.f, 0.f, 18.f));
	EarRightMesh->SetRelativeScale3D(FVector(0.12f, 0.08f, 0.22f));
}

void APetFollower::BeginPlay()
{
	Super::BeginPlay();
	BuildSimpleBody();
}

void APetFollower::BuildSimpleBody()
{
	const FLinearColor BodyColor(1.0f, 0.62f, 0.12f);
	const FLinearColor HeadColor(1.0f, 0.82f, 0.28f);
	ApplyColor(BodyMesh, BodyColor);
	ApplyColor(HeadMesh, HeadColor);
	ApplyColor(EarLeftMesh, BodyColor);
	ApplyColor(EarRightMesh, BodyColor);
}

void APetFollower::ApplyColor(UStaticMeshComponent* MeshComp, const FLinearColor& Color)
{
	if (!MeshComp)
	{
		return;
	}

	UMaterialInterface* BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (!BaseMat)
	{
		return;
	}

	UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(BaseMat, this);
	Mid->SetVectorParameterValue(TEXT("Color"), Color);
	MeshComp->SetMaterial(0, Mid);
}

void APetFollower::SetFollowTarget(AActor* InTarget)
{
	FollowTarget = InTarget;
}

float APetFollower::GetDistanceToTarget() const
{
	if (!FollowTarget.IsValid())
	{
		return TNumericLimits<float>::Max();
	}
	return FVector::Dist(GetActorLocation(), FollowTarget->GetActorLocation());
}

void APetFollower::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	AActor* Target = FollowTarget.Get();
	if (!Target)
	{
		return;
	}

	const FVector TargetLocation = Target->GetActorLocation();
	const FVector PetLocation = GetActorLocation();
	FVector ToTarget = TargetLocation - PetLocation;
	ToTarget.Z = 0.f;
	const float Distance = ToTarget.Size();

	if (Distance > TeleportDistance)
	{
		const FVector Behind = TargetLocation - Target->GetActorForwardVector() * 160.f + FVector(0.f, 0.f, 20.f);
		SetActorLocation(Behind, false, nullptr, ETeleportType::TeleportPhysics);
		GetCharacterMovement()->StopMovementImmediately();
		return;
	}

	if (Distance <= WaitDistance)
	{
		GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
		return;
	}

	if (Distance > FollowDistance)
	{
		const float Speed = Distance > CatchUpDistance ? RunSpeed : WalkSpeed;
		GetCharacterMovement()->MaxWalkSpeed = Speed;
		const FVector Direction = ToTarget.GetSafeNormal();
		AddMovementInput(Direction, 1.f);

		if (GetVelocity().Size2D() < 20.f)
		{
			const FVector Next = PetLocation + Direction * Speed * DeltaSeconds;
			SetActorLocation(FVector(Next.X, Next.Y, PetLocation.Z), true);
		}
	}
}
