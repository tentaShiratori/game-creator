#include "PetFollower.h"

#include "Animation/AnimSequence.h"
#include "CollisionShape.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "AIController.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "PetOpenWorld.h"
#include "UObject/ConstructorHelpers.h"

APetFollower::APetFollower()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(34.f, 40.f);
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);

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

	SetupFormMesh();
}

void APetFollower::SetupFormMesh()
{
	USkeletalMeshComponent* MeshComp = GetMesh();
	if (!MeshComp)
	{
		return;
	}

	MeshComp->SetHiddenInGame(false);
	MeshComp->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
	MeshComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	MeshComp->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	MeshComp->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;

	// Both forms have their feet at the origin and length along Y.
	// Character actors face +X, so yaw -90 matches the mannequin convention.
	const float HalfHeight = GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
	MeshComp->SetRelativeLocation(FVector(0.f, 0.f, -HalfHeight));
	MeshComp->SetRelativeRotation(FRotator(0.f, -90.f, 0.f));

	if (USkeletalMesh* Asset = FormMesh(bWolf))
	{
		MeshComp->SetSkeletalMeshAsset(Asset);
	}
}

void APetFollower::BeginPlay()
{
	Super::BeginPlay();
	// Use the final spring arm position for this frame.
	FWorldDelegates::OnWorldPostActorTick.AddUObject(this, &APetFollower::UpdateCameraVisibility);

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

	WolfMeshAsset = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Pets/Wolf/SK_Wolf.SK_Wolf"));
	WolfIdle = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Pets/Wolf/SK_WolfIdle.SK_WolfIdle"));
	WolfWalk = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Pets/Wolf/SK_WolfWalk.SK_WolfWalk"));
	SetupFormMesh();

	if (!DogMeshAsset || !IdleAnimation || !WalkAnimation)
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Dog assets missing. Mesh=%s Idle=%s Walk=%s"),
			DogMeshAsset ? TEXT("ok") : TEXT("missing"),
			IdleAnimation ? TEXT("ok") : TEXT("missing"),
			WalkAnimation ? TEXT("ok") : TEXT("missing"));
	}

	PlayLoopingAnimation(IdleAnimation, 1.f);
}

USkeletalMesh* APetFollower::FormMesh(bool bForWolf) const
{
	return bForWolf ? WolfMeshAsset.Get() : DogMeshAsset.Get();
}

UAnimSequence* APetFollower::FormIdle(bool bForWolf) const
{
	return bForWolf ? WolfIdle.Get() : IdleAnimation.Get();
}

bool APetFollower::HasForms() const
{
	return DogMeshAsset && IdleAnimation && WalkAnimation && WolfMeshAsset && WolfIdle && WolfWalk;
}

bool APetFollower::SetWolf(bool bNewWolf)
{
	if (!HasForms())
	{
		return false;
	}

	UCapsuleComponent* Capsule = GetCapsuleComponent();
	const float OldHeight = Capsule->GetScaledCapsuleHalfHeight();
	bWolf = bNewWolf;
	Capsule->SetCapsuleSize(bWolf ? 42.f : 34.f, bWolf ? 56.f : 40.f, false);
	AddActorWorldOffset(FVector::UpVector * (Capsule->GetScaledCapsuleHalfHeight() - OldHeight),
		false, nullptr, ETeleportType::TeleportPhysics);
	GetCharacterMovement()->bForceNextFloorCheck = true;
	CurrentAnimation = nullptr;
	SetupFormMesh();
	PlayLoopingAnimation(FormIdle(bWolf), 1.f);
	return true;
}

void APetFollower::UpdateCameraVisibility(UWorld* World, ELevelTick, float)
{
	if (World != GetWorld())
	{
		return;
	}

	APlayerController* PC = World->GetFirstPlayerController();
	const TWeakObjectPtr<UPrimitiveComponent> Component(GetMesh());
	bool bNear = false;
	if (PC && PC->IsLocalController() && PC->PlayerCameraManager)
	{
		const float Margin = HiddenFor.Get() == PC ? 26.f : 18.f;
		bNear = GetMesh()->Bounds.GetBox().ExpandBy(Margin).IsInsideOrOn(PC->PlayerCameraManager->GetCameraLocation());
	}

	if (HiddenFor.IsValid() && (!bNear || HiddenFor.Get() != PC))
	{
		HiddenFor->HiddenPrimitiveComponents.Remove(Component);
		HiddenFor.Reset();
	}
	if (bNear && !HiddenFor.IsValid() && !PC->HiddenPrimitiveComponents.Contains(Component))
	{
		PC->HiddenPrimitiveComponents.Add(Component);
		HiddenFor = PC;
	}
}

void APetFollower::EndPlay(const EEndPlayReason::Type Reason)
{
	FWorldDelegates::OnWorldPostActorTick.RemoveAll(this);
	if (HiddenFor.IsValid())
	{
		HiddenFor->HiddenPrimitiveComponents.Remove(TWeakObjectPtr<UPrimitiveComponent>(GetMesh()));
	}
	Super::EndPlay(Reason);
}

void APetFollower::ReturnBesideTarget()
{
	AActor* Target = FollowTarget.Get();
	if (!Target)
	{
		return;
	}

	FCollisionQueryParams Query(SCENE_QUERY_STAT(PetReturn), false, this);
	const FCollisionShape Shape = GetCapsuleComponent()->GetCollisionShape();
	UpdateFollowOffset(*Target);
	for (float Side : { FollowSide, -FollowSide })
	{
		const FVector Center = OffsetOrigin + Target->GetActorRightVector() * (130.f * Side)
			- Target->GetActorForwardVector() * 60.f;
		FHitResult Hit;
		if (GetWorld()->SweepSingleByChannel(Hit, Center + FVector(0, 0, 65), Center - FVector(0, 0, 180),
			FQuat::Identity, ECC_Pawn, Shape, Query) && GetCharacterMovement()->IsWalkable(Hit))
		{
			FollowSide = Side;
			FollowOffset = Center - OffsetOrigin;
			bPursuing = false;
			SetActorLocationAndRotation(Hit.Location + FVector(0, 0, 2), Target->GetActorRotation(),
				false, nullptr, ETeleportType::TeleportPhysics);
			GetCharacterMovement()->StopMovementImmediately();
			return;
		}
	}
}

void APetFollower::SetFollowTarget(AActor* InTarget)
{
	if (FollowTarget.Get() != InTarget)
	{
		FollowTarget = InTarget;
		FollowSide = 0.f;
		bPursuing = false;
	}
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
	return CurrentAnimation && CurrentAnimation == (bWolf ? WolfWalk : WalkAnimation);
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

void APetFollower::UpdateLocomotionAnimation(float DeltaSeconds)
{
	const float Speed2D = GetVelocity().Size2D();
	const bool bWalking = IsPlayingWalkAnimation();
	const float Threshold = bWalking ? MoveAnimSpeedThreshold * 0.5f : MoveAnimSpeedThreshold;
	StillTime = Speed2D > Threshold ? 0.f : StillTime + DeltaSeconds;
	if (Speed2D > Threshold || (bWalking && StillTime < 0.22f))
	{
		const float PlayRate = bWolf ? FMath::Clamp(Speed2D / 59.f, 0.85f, Speed2D > WalkSpeed ? 3.f : 2.25f)
			: FMath::Clamp(Speed2D / WalkSpeed, 1.f, 2.f);
		PlayLoopingAnimation(bWolf ? WolfWalk : WalkAnimation, PlayRate);
		return;
	}

	PlayLoopingAnimation(FormIdle(bWolf), 1.f);
}

void APetFollower::UpdateFollowOffset(const AActor& Target)
{
	OffsetOrigin = Target.GetActorLocation();
	const FVector Right = Target.GetActorRightVector();
	const float Lateral = FVector::DotProduct(GetActorLocation() - OffsetOrigin, Right);
	// Keep the current side until the pet is clearly across the player's centerline.
	if (FollowSide == 0.f || Lateral * FollowSide < -35.f)
	{
		FollowSide = Lateral < 0.f ? -1.f : 1.f;
	}
	FollowOffset = Right * (130.f * FollowSide) - Target.GetActorForwardVector() * 60.f;
}

void APetFollower::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	AActor* Target = FollowTarget.Get();
	if (Target)
	{
		const FVector TargetLocation = Target->GetActorLocation();
		// Turning in place should not send a settled pet around the player.
		if (FollowSide == 0.f || FVector::Dist2D(TargetLocation, OffsetOrigin) > 5.f)
		{
			UpdateFollowOffset(*Target);
		}

		FVector ToSlot = TargetLocation + FollowOffset - GetActorLocation();
		ToSlot.Z = 0.f;
		const float Distance = ToSlot.Size();
		if (FVector::Dist2D(TargetLocation, GetActorLocation()) > TeleportDistance)
		{
			SetActorLocation(TargetLocation + FollowOffset + FVector(0, 0, 20), false, nullptr, ETeleportType::TeleportPhysics);
			GetCharacterMovement()->StopMovementImmediately();
			bPursuing = false;
		}
		else
		{
			bPursuing = Distance > (bPursuing ? WaitDistance : FollowDistance);
			if (bPursuing)
			{
				// Leave some speed in reserve for lateral corrections during a run.
				const float TargetSpeed = Target->GetVelocity().Size2D();
				const float Limit = Distance > CatchUpDistance ? RunSpeed
					: FMath::Clamp(TargetSpeed * 1.25f, WalkSpeed, RunSpeed);
				GetCharacterMovement()->MaxWalkSpeed = FMath::Min(Limit, Distance * 6.f);
				AddMovementInput(ToSlot.GetSafeNormal(), 1.f);
			}
		}
	}
	UpdateLocomotionAnimation(DeltaSeconds);
}
