#include "PetSlime.h"

#include "PetOpenWorld.h"
#include "Animation/AnimSequence.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/CharacterMovementComponent.h"

APetSlime::APetSlime()
{
	PrimaryActorTick.bCanEverTick = true;
	GetCapsuleComponent()->InitCapsuleSize(38.f, 38.f);
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
	GetMesh()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	GetMesh()->SetRelativeLocationAndRotation(FVector(0, 0, -38), FRotator(0, -90, 0));
	bUseControllerRotationYaw = false;
	AutoPossessAI = EAutoPossessAI::Disabled;
	GetCharacterMovement()->bRunPhysicsWithNoController = true;
	GetCharacterMovement()->bOrientRotationToMovement = true;
	GetCharacterMovement()->MaxWalkSpeed = 48.f;
}

bool APetSlime::LoadForm()
{
	USkeletalMesh* Form = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Enemies/Slime/SK_Slime.SK_Slime"));
	for (const TCHAR* Suffix : {TEXT("Idle"), TEXT("Walk"), TEXT("Attack"), TEXT("Spit"), TEXT("Hit"), TEXT("Faint")})
	{
		const FString Path = FString::Printf(TEXT("/Game/Enemies/Slime/SK_Slime%s.SK_Slime%s"), Suffix, Suffix);
		UAnimSequence* Clip = LoadObject<UAnimSequence>(nullptr, *Path);
		if (!Form || !Clip || !Form->GetSkeleton() || Form->GetSkeleton() != Clip->GetSkeleton())
		{
			UE_LOG(LogPetOpenWorld, Error, TEXT("Missing or incompatible SK_Slime or %s. Battle disabled."), *Path);
			return false;
		}
		Clips.Add(Clip);
	}
	GetMesh()->SetSkeletalMeshAsset(Form);
	GetMesh()->PlayAnimation(Clips[Idle], true);
	Home = GetActorLocation();
	return true;
}

void APetSlime::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Remaining -= DeltaSeconds;
	if (Remaining <= 0.f)
	{
		bWalking = !bWalking;
		Remaining = FMath::FRandRange(1.2f, 3.f);
		const FVector ToHome = Home - GetActorLocation();
		Direction = ToHome.SizeSquared2D() > 180 * 180 ? ToHome.GetSafeNormal2D()
			: FRotator(0, FMath::FRandRange(-180.f, 180.f), 0).Vector();
		GetMesh()->PlayAnimation(Clips[bWalking ? Walk : Idle], true);
	}
	if (bWalking)
	{
		AddMovementInput(Direction, 1.f, true);
	}
}
