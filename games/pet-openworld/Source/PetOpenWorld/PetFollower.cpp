#include "PetFollower.h"

#include "Animation/AnimSequence.h"
#include "AnimationRuntime.h"
#include "CollisionShape.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "AIController.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "PetOpenWorld.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	struct FPetFormInfo
	{
		const TCHAR* Name;
		float Radius;
		float HalfHeight;
		/** Ground speed in cm/s at which the walk cycle does not slide. */
		float StrideSpeed;
	};

	const FPetFormInfo FormInfo[] = {
		{ TEXT("Dog"), 34.f, 40.f, 0.f },
		{ TEXT("Wolf"), 42.f, 56.f, 59.f },
		{ TEXT("Werewolf"), 42.f, 98.f, 88.f },
		{ TEXT("CyborgWerewolf"), 42.f, 98.f, 88.f },
	};
	static_assert(UE_ARRAY_COUNT(FormInfo) == static_cast<int32>(EPetForm::Count));

	const FPetFormInfo& Info(EPetForm Form)
	{
		return FormInfo[static_cast<int32>(Form)];
	}
}

APetFollower::APetFollower()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(Info(Form).Radius, Info(Form).HalfHeight);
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

	FPetFormAssets& Dog = Forms[static_cast<int32>(EPetForm::Dog)];
	Dog.Mesh = DogMeshFinder.Object;
	Dog.Idle = IdleFinder.Object;
	Dog.Walk = WalkFinder.Object;

	Weapon = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Weapon"));
	Weapon->SetupAttachment(GetMesh());
	Weapon->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Weapon->SetCanEverAffectNavigation(false);
	Weapon->SetVisibility(false);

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

	// Every form has its feet at the origin and faces +Y.
	// Character actors face +X, so yaw -90 matches the mannequin convention.
	const float HalfHeight = GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight();
	MeshComp->SetRelativeLocation(FVector(0.f, 0.f, -HalfHeight));
	MeshComp->SetRelativeRotation(FRotator(0.f, -90.f, 0.f));

	if (USkeletalMesh* Asset = FormMesh(Form))
	{
		MeshComp->SetSkeletalMeshAsset(Asset);
	}
	FitWeapon(Weapon, MeshComp, Form);
}

void APetFollower::BeginPlay()
{
	Super::BeginPlay();
	// Use the final spring arm position for this frame.
	FWorldDelegates::OnWorldPostActorTick.AddUObject(this, &APetFollower::UpdateCameraVisibility);

	for (int32 Index = 0; Index < static_cast<int32>(EPetForm::Count); ++Index)
	{
		const TCHAR* Name = FormInfo[Index].Name;
		const FString Path = FString::Printf(TEXT("/Game/Pets/%s/SK_%s"), Name, Name);
		FPetFormAssets& Assets = Forms[Index];
		Assets.Mesh = LoadObject<USkeletalMesh>(nullptr, *Path);
		Assets.Idle = LoadObject<UAnimSequence>(nullptr, *(Path + TEXT("Idle")));
		Assets.Walk = LoadObject<UAnimSequence>(nullptr, *(Path + TEXT("Walk")));
		if (!Assets.Mesh || !Assets.Idle || !Assets.Walk)
		{
			UE_LOG(LogPetOpenWorld, Error, TEXT("%s assets missing. Mesh=%d Idle=%d Walk=%d"),
				Name, Assets.Mesh != nullptr, Assets.Idle != nullptr, Assets.Walk != nullptr);
		}
	}
	Weapon->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Pets/CyborgWerewolf/SM_MechSpear")));
	SetupFormMesh();
	PlayLoopingAnimation(FormIdle(Form), 1.f);
}

const TCHAR* APetFollower::FormName(EPetForm InForm)
{
	return Info(InForm).Name;
}

void APetFollower::FitWeapon(UStaticMeshComponent* Part, USkeletalMeshComponent* Holder, EPetForm InForm)
{
	const bool bArmed = InForm == EPetForm::CyborgWerewolf;
	Part->SetVisibility(bArmed);
	if (bArmed)
	{
		// The spear origin is its grip, so it sits on the hand bone without an offset.
		const FName Bone(TEXT("Weapon_R"));
		Part->AttachToComponent(Holder, FAttachmentTransformRules::SnapToTargetIncludingScale, Bone);
		// The FBX armature carries a 100x scale down to every bone. Cancel it to keep the real size.
		const FReferenceSkeleton& Skeleton = Holder->GetSkeletalMeshAsset()->GetRefSkeleton();
		const int32 Index = Skeleton.FindBoneIndex(Bone);
		if (Index != INDEX_NONE)
		{
			Part->SetRelativeScale3D(FVector::OneVector
				/ FAnimationRuntime::GetComponentSpaceTransformRefPose(Skeleton, Index).GetScale3D());
		}
	}
}

bool APetFollower::HasForms() const
{
	for (const FPetFormAssets& Assets : Forms)
	{
		if (!Assets.Mesh || !Assets.Idle || !Assets.Walk)
		{
			return false;
		}
	}
	return Weapon->GetStaticMesh() != nullptr;
}

bool APetFollower::SetForm(EPetForm NewForm)
{
	if (NewForm >= EPetForm::Count || !HasForms())
	{
		return false;
	}

	UCapsuleComponent* Capsule = GetCapsuleComponent();
	const float OldHeight = Capsule->GetScaledCapsuleHalfHeight();
	Form = NewForm;
	Capsule->SetCapsuleSize(Info(Form).Radius, Info(Form).HalfHeight, false);
	AddActorWorldOffset(FVector::UpVector * (Capsule->GetScaledCapsuleHalfHeight() - OldHeight),
		false, nullptr, ETeleportType::TeleportPhysics);
	GetCharacterMovement()->bForceNextFloorCheck = true;
	CurrentAnimation = nullptr;
	SetupFormMesh();
	PlayLoopingAnimation(FormIdle(Form), 1.f);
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
	const TWeakObjectPtr<UPrimitiveComponent> Held(Weapon);
	bool bNear = false;
	if (PC && PC->IsLocalController() && PC->PlayerCameraManager)
	{
		const float Margin = HiddenFor.Get() == PC ? 26.f : 18.f;
		bNear = GetMesh()->Bounds.GetBox().ExpandBy(Margin).IsInsideOrOn(PC->PlayerCameraManager->GetCameraLocation());
	}

	if (HiddenFor.IsValid() && (!bNear || HiddenFor.Get() != PC))
	{
		HiddenFor->HiddenPrimitiveComponents.Remove(Component);
		HiddenFor->HiddenPrimitiveComponents.Remove(Held);
		HiddenFor.Reset();
	}
	if (bNear && !HiddenFor.IsValid() && !PC->HiddenPrimitiveComponents.Contains(Component))
	{
		PC->HiddenPrimitiveComponents.Add(Component);
		PC->HiddenPrimitiveComponents.Add(Held);
		HiddenFor = PC;
	}
}

void APetFollower::EndPlay(const EEndPlayReason::Type Reason)
{
	FWorldDelegates::OnWorldPostActorTick.RemoveAll(this);
	if (HiddenFor.IsValid())
	{
		HiddenFor->HiddenPrimitiveComponents.Remove(TWeakObjectPtr<UPrimitiveComponent>(GetMesh()));
		HiddenFor->HiddenPrimitiveComponents.Remove(TWeakObjectPtr<UPrimitiveComponent>(Weapon));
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
		if (GetWorld()->SweepSingleByChannel(Hit, Center + FVector(0, 0, FMath::Max(65.f, Shape.GetCapsuleHalfHeight() + 20.f)), Center - FVector(0, 0, 180),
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
	return CurrentAnimation && CurrentAnimation == Forms[static_cast<int32>(Form)].Walk;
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
		const float Stride = Info(Form).StrideSpeed;
		const float PlayRate = Stride > 0.f ? FMath::Clamp(Speed2D / Stride, 0.85f, Speed2D > WalkSpeed ? 3.f : 2.25f)
			: FMath::Clamp(Speed2D / WalkSpeed, 1.f, 2.f);
		PlayLoopingAnimation(Forms[static_cast<int32>(Form)].Walk, PlayRate);
		return;
	}

	PlayLoopingAnimation(FormIdle(Form), 1.f);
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
