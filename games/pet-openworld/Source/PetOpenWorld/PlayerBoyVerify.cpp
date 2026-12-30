#include "PlayerBoyVerify.h"
#include "PlayerBoyAnimInstance.h"

#include "PetOpenWorld.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "InputKeyEventArgs.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

namespace
{
	enum EBoyShot
	{
		IdleFront, IdleSide, IdleBack, WalkSide, JogFront, JogSideA, JogSideB,
		DashSide, JumpUp, Fall, Land, Gameplay, ShotCount
	};

	const TCHAR* const BoyShots[] = {
		TEXT("idle_front"), TEXT("idle_side"), TEXT("idle_back"), TEXT("walk_side"),
		TEXT("jog_front"), TEXT("jog_side_a"), TEXT("jog_side_b"), TEXT("dash_side"),
		TEXT("jump_up"), TEXT("fall"), TEXT("land"), TEXT("gameplay_view")
	};
	static_assert(UE_ARRAY_COUNT(BoyShots) == ShotCount);
}

bool UPlayerBoyVerify::ShouldCreateSubsystem(UObject* Outer) const
{
	return FParse::Param(FCommandLine::Get(), TEXT("PlayerBoyVerify")) && Super::ShouldCreateSubsystem(Outer);
}

void UPlayerBoyVerify::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	Started = FPlatformTime::Seconds();
	Directory = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("PlayerBoyVerify"));
	IFileManager::Get().MakeDirectory(*Directory, true);
	FFileHelper::SaveStringToFile(TEXT("success=false\nrunning\n"), *(Directory / TEXT("result.txt")));
}

TStatId UPlayerBoyVerify::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UPlayerBoyVerify, STATGROUP_Tickables);
}

void UPlayerBoyVerify::Finish(bool bSuccess, const FString& Reason)
{
	bDone = true;
	const FString Result = FString::Printf(TEXT("success=%s\n%s\n%s"), bSuccess ? TEXT("true") : TEXT("false"), *Reason, *Facts);
	if (!FFileHelper::SaveStringToFile(Result, *(Directory / TEXT("result.txt")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Cannot save PlayerBoyVerify result"));
	}
	UE_LOG(LogPetOpenWorld, Log, TEXT("PlayerBoyVerify %s"), *Result);
	UKismetSystemLibrary::QuitGame(this, nullptr, EQuitPreference::Quit, false);
}

bool UPlayerBoyVerify::CheckPose(ACharacter* Player, const FString& Name, bool bIdle)
{
	const USkeletalMeshComponent* Mesh = Player->GetMesh();
	const auto& Pose = Mesh->GetComponentSpaceTransforms();
	const FVector Bottom = Player->GetActorLocation() - FVector::UpVector * Player->GetSimpleCollisionHalfHeight();
	bool bValid = Mesh->IsVisible() && !Player->IsHidden() && Cast<UPlayerBoyAnimInstance>(Mesh->GetAnimInstance());
	double IdleDelta = 0;
	double JogDelta = 0;
	Facts += FString::Printf(TEXT("%s speed=%.1f vz=%.1f"), *Name, Player->GetVelocity().Size2D(), Player->GetVelocity().Z);
	for (const TCHAR* Bone : { TEXT("Head"), TEXT("Foot_L"), TEXT("Foot_R"), TEXT("Toe_L"), TEXT("Toe_R"),
		TEXT("Hand_L"), TEXT("Hand_R") })
	{
		int32 Index = Mesh->GetBoneIndex(FName(Bone));
		if (Index == INDEX_NONE)
		{
			Index = Mesh->GetBoneIndex(FName(*FString(Bone).Replace(TEXT("_"), TEXT("."))));
		}
		if (!Pose.IsValidIndex(Index))
		{
			Facts += FString::Printf(TEXT(" missing=%s"), Bone);
			bValid = false;
			continue;
		}
		const FVector Point = Mesh->GetComponentTransform().TransformPosition(Pose[Index].GetLocation()) - Bottom;
		Facts += FString::Printf(TEXT(" %s=(%.2f,%.2f,%.2f)"), Bone, Point.X, Point.Y, Point.Z);
		bValid &= !Point.ContainsNaN();
		if (FCString::Strcmp(Bone, TEXT("Head")) == 0)
		{
			bValid &= Point.Z >= (Stage == Land ? 70 : 90) && Point.Z <= 150;
		}
		if (FString(Bone).StartsWith(TEXT("Foot")))
		{
			bValid &= !bIdle || (Point.Z >= 9 && Point.Z <= 18);
			// Compare evaluated mesh-space positions so jumping or turning the actor cannot pass a frozen pose.
			const int32 Side = FCString::Strcmp(Bone, TEXT("Foot_L")) == 0 ? 0 : 1;
			const FVector Foot = Pose[Index].GetLocation();
			if (Stage == IdleFront)
			{
				IdleFeet[Side] = Foot;
			}
			if (Stage == JogSideA)
			{
				JogFeet[Side] = Foot;
			}
			IdleDelta = FMath::Max(IdleDelta, FVector::Dist(Foot, IdleFeet[Side]));
			if (Stage == JogSideB)
			{
				JogDelta = FMath::Max(JogDelta, FVector::Dist(Foot, JogFeet[Side]));
			}
		}
		// The capsule bottom normally sits about 2 cm above the floor.
		if (bIdle && FString(Bone).StartsWith(TEXT("Toe")))
		{
			bValid &= Point.Z >= -1 && Point.Z <= 7;
		}
	}
	if (Stage >= WalkSide && Stage <= Fall)
	{
		Facts += FString::Printf(TEXT(" footDeltaFromIdle=%.2f"), IdleDelta);
		bValid &= IdleDelta > 3.0;
	}
	if (Stage == JogSideB)
	{
		Facts += FString::Printf(TEXT(" jogPhaseFootDelta=%.2f"), JogDelta);
		bValid &= JogDelta > 10.0;
	}
	Facts += TEXT("\n");
	return bValid;
}

void UPlayerBoyVerify::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	if (bDone || !Started)
	{
		return;
	}
	if (FPlatformTime::Seconds() - Started > 35)
	{
		Finish(false, FString::Printf(TEXT("Timeout at stage %d"), Stage));
		return;
	}
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	ACharacter* Player = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
	if (!Player)
	{
		return;
	}
	if (!Pending.IsEmpty() && !FScreenshotRequest::IsScreenshotRequested())
	{
		if (IFileManager::Get().FileSize(*Pending) <= 0)
		{
			Finish(false, TEXT("Missing screenshot ") + Pending);
			return;
		}
		Pending.Reset();
		Elapsed = 0;
		if (++Stage == ShotCount)
		{
			Finish(bAllValid, bAllValid ? TEXT("All shots verified. Coordinates in cm relative to capsule bottom.")
				: TEXT("Bone checks failed. Coordinates in cm relative to capsule bottom."));
			return;
		}
		if (Stage == DashSide || Stage == JumpUp)
		{
			PC->InputKey(FInputKeyEventArgs(nullptr, FInputDeviceId::CreateFromInternalId(0), EKeys::LeftShift,
				Stage == DashSide ? IE_Pressed : IE_Released, FPlatformTime::Cycles64()));
		}
		if (Stage == Gameplay)
		{
			PC->SetViewTarget(Player);
			Camera->Destroy();
		}
	}

	if (!Camera && Stage != Gameplay)
	{
		const FString Missing = UPlayerBoyAnimInstance::MissingClipName();
		if (!Missing.IsEmpty())
		{
			Finish(false, TEXT("Missing or empty boy animation: ") + Missing);
			return;
		}
		Camera = GetWorld()->SpawnActor<ACameraActor>();
		if (!Camera)
		{
			Finish(false, TEXT("Camera spawn failed"));
			return;
		}
		Camera->GetCameraComponent()->SetFieldOfView(65.f);
		Fill = NewObject<UPointLightComponent>(Camera);
		Fill->SetMobility(EComponentMobility::Movable);
		Fill->SetupAttachment(Camera->GetRootComponent());
		Fill->SetRelativeLocation(FVector(90, 40, 65));
		Fill->SetIntensity(2400.f);
		Fill->SetAttenuationRadius(550.f);
		Fill->SetCastShadows(false);
		Fill->RegisterComponent();
		PC->SetViewTarget(Camera);
	}
	Elapsed += DeltaTime;
	const FVector Forward = Player->GetActorForwardVector();
	if (Stage != Gameplay)
	{
		const FVector Direction = (Stage == IdleFront || Stage == JogFront) ? Forward :
			(Stage == IdleBack ? -Forward : Player->GetActorRightVector());
		const FVector Offset = Direction * 285 + FVector(0, 0, 15);
		Camera->SetActorLocationAndRotation(Player->GetActorLocation() + Offset, (-Offset).Rotation());
	}
	if (Stage >= WalkSide && Stage <= DashSide)
	{
		Player->AddMovementInput(Forward, Stage == WalkSide ? 0.26f : 1.f);
	}
	const FVector Velocity = Player->GetVelocity();
	const float Speed = Velocity.Size2D();
	const bool bFalling = Player->GetCharacterMovement()->IsFalling();
	if (Stage == JumpUp && !bJumped && Speed < 5 && !bFalling)
	{
		Player->Jump();
		bJumped = true;
		Elapsed = 0;
	}
	if (!Pending.IsEmpty() || FScreenshotRequest::IsScreenshotRequested())
	{
		return;
	}
	bool bReady = Elapsed >= 0.35f;
	switch (Stage)
	{
	case IdleFront: bReady = Elapsed >= 1.5f && !bFalling; break;
	case WalkSide: bReady = Elapsed >= 0.55f && Speed > 70 && Speed < 185; break;
	case JogFront: bReady = Elapsed >= 0.45f && Speed > 450; break;
	case JogSideA: bReady = Elapsed >= 0.18f && Speed > 450; break;
	case JogSideB: bReady = Elapsed >= 0.16f && Speed > 450; break;
	case DashSide: bReady = Speed >= 900 && Elapsed >= 0.4f; break;
	case JumpUp: bReady = bJumped && Elapsed >= 0.13f && Velocity.Z > 0; break;
	case Fall: Player->StopJumping(); bReady = bFalling && Velocity.Z < -150; break;
	case Land:
		if (bFalling)
		{
			Elapsed = 0;
		}
		bReady = !bFalling && Elapsed >= 0.075f;
		break;
	case Gameplay: bReady = Elapsed >= 0.75f && PC->GetViewTarget() == Player; break;
	default: break;
	}
	if (bReady)
	{
		const FString Name = BoyShots[Stage];
		const bool bValid = CheckPose(Player, Name, Stage <= IdleBack || Stage == Gameplay);
		Pending = Directory / (Name + TEXT(".png"));
		IFileManager::Get().Delete(*Pending);
		FScreenshotRequest::RequestScreenshot(Pending, false, false);
		if (!bValid)
		{
			bAllValid = false;
			Facts += TEXT("Invalid pose: ") + Name + TEXT("\n");
		}
	}
}
