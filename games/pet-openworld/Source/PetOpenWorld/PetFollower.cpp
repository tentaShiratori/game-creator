#include "PetFollower.h"

#include "Animation/AnimSequence.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "AIController.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "PetOpenWorld.h"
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

	static ConstructorHelpers::FObjectFinder<USkeletalMesh> DogMeshFinder(TEXT("/Game/Pets/Dog/SK_Dog.SK_Dog"));
	static ConstructorHelpers::FObjectFinder<UAnimSequence> IdleFinder(TEXT("/Game/Pets/Dog/SK_DogIdle.SK_DogIdle"));
	static ConstructorHelpers::FObjectFinder<UAnimSequence> WalkFinder(TEXT("/Game/Pets/Dog/SK_DogWalk.SK_DogWalk"));

	if (DogMeshFinder.Succeeded())
	{
		DogMeshAsset = DogMeshFinder.Object;
	}
	if (IdleFinder.Succeeded())
	{
		IdleAnimation = IdleFinder.Object;
	}
	if (WalkFinder.Succeeded())
	{
		WalkAnimation = WalkFinder.Object;
	}

	SetupDogMesh();
}

void APetFollower::SetupDogMesh()
{
	USkeletalMeshComponent* MeshComp = GetMesh();
	if (!MeshComp)
	{
		return;
	}

	MeshComp->SetHiddenInGame(false);
	MeshComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	MeshComp->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	MeshComp->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;

	// SK_Dog is authored with feet at the origin and length along Y.
	// Character actors face +X, so yaw -90 matches the mannequin convention.
	const float HalfHeight = GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
	MeshComp->SetRelativeLocation(FVector(0.f, 0.f, -HalfHeight));
	MeshComp->SetRelativeRotation(FRotator(0.f, -90.f, 0.f));

	if (DogMeshAsset)
	{
		MeshComp->SetSkeletalMeshAsset(DogMeshAsset);
	}
}

void APetFollower::BeginPlay()
{
	Super::BeginPlay();

	if (!DogMeshAsset)
	{
		DogMeshAsset = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Pets/Dog/SK_Dog.SK_Dog"));
	}
	if (!IdleAnimation)
	{
		IdleAnimation = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Pets/Dog/SK_DogIdle.SK_DogIdle"));
	}
	if (!WalkAnimation)
	{
		WalkAnimation = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Pets/Dog/SK_DogWalk.SK_DogWalk"));
	}

	SetupDogMesh();

	if (!DogMeshAsset || !IdleAnimation || !WalkAnimation)
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Dog assets missing. Mesh=%s Idle=%s Walk=%s"),
			DogMeshAsset ? TEXT("ok") : TEXT("missing"),
			IdleAnimation ? TEXT("ok") : TEXT("missing"),
			WalkAnimation ? TEXT("ok") : TEXT("missing"));
	}

	PlayLoopingAnimation(IdleAnimation, 1.f);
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

bool APetFollower::IsPlayingWalkAnimation() const
{
	return CurrentAnimation && CurrentAnimation == WalkAnimation;
}

void APetFollower::PlayLoopingAnimation(UAnimSequence* Animation, float PlayRate)
{
	USkeletalMeshComponent* MeshComp = GetMesh();
	if (!MeshComp || !Animation)
	{
		return;
	}

	if (CurrentAnimation != Animation)
	{
		MeshComp->PlayAnimation(Animation, true);
		CurrentAnimation = Animation;
		UE_LOG(LogPetOpenWorld, Log, TEXT("Pet animation -> %s"), *Animation->GetName());
	}

	MeshComp->SetPlayRate(PlayRate);
}

void APetFollower::UpdateLocomotionAnimation(bool bFollowing)
{
	const float Speed2D = GetVelocity().Size2D();
	const bool bCurrentlyWalking = CurrentAnimation && CurrentAnimation == WalkAnimation;
	const float Threshold = bCurrentlyWalking ? MoveAnimSpeedThreshold * 0.5f : MoveAnimSpeedThreshold;
	if ((bFollowing || Speed2D > Threshold) && WalkAnimation)
	{
		const float SpeedForRate = FMath::Max(Speed2D, bFollowing ? GetCharacterMovement()->MaxWalkSpeed : Speed2D);
		const float PlayRate = FMath::Clamp(SpeedForRate / WalkSpeed, 1.f, 2.f);
		PlayLoopingAnimation(WalkAnimation, PlayRate);
		return;
	}

	PlayLoopingAnimation(IdleAnimation, 1.f);
}

void APetFollower::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	AActor* Target = FollowTarget.Get();
	if (!Target)
	{
		UpdateLocomotionAnimation(false);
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
		UpdateLocomotionAnimation(false);
		return;
	}

	if (Distance <= WaitDistance)
	{
		GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
		UpdateLocomotionAnimation(false);
		return;
	}

	bool bFollowing = false;
	if (Distance > FollowDistance)
	{
		bFollowing = true;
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

	UpdateLocomotionAnimation(bFollowing);
}
