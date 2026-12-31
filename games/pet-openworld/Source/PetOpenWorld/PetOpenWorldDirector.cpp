#include "PetOpenWorldDirector.h"

#include "PetFollower.h"
#include "PetMenu.h"
#include "Framework/Application/SlateApplication.h"
#include "OpenWorldBuilder.h"
#include "PetOpenWorld.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

APetOpenWorldDirector::APetOpenWorldDirector()
{
	PrimaryActorTick.bCanEverTick = true;
}

APetOpenWorldDirector* APetOpenWorldDirector::EnsureSpawned(UWorld* World)
{
	if (!World)
	{
		return nullptr;
	}

	for (TActorIterator<APetOpenWorldDirector> It(World); It; ++It)
	{
		return *It;
	}

	return World->SpawnActor<APetOpenWorldDirector>(APetOpenWorldDirector::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator);
}

void APetOpenWorldDirector::BeginPlay()
{
	Super::BeginPlay();
	if (FParse::Param(FCommandLine::Get(), TEXT("PetBattleVerify")))
	{
		const FString Result = FPaths::ProjectSavedDir() / TEXT("PetBattleVerify/result.txt");
		if (!IFileManager::Get().Delete(*Result, false, true))
		{
			UE_LOG(LogPetOpenWorld, Error, TEXT("Cannot remove old battle result: %s"), *Result);
		}
	}
	bVerifyMode = FParse::Param(FCommandLine::Get(), TEXT("PetOpenWorldVerify"));
	bDevolutionVerify = FParse::Param(FCommandLine::Get(), TEXT("PetDevolutionVerify"));
	bEvolutionVerify = bDevolutionVerify || FParse::Param(FCommandLine::Get(), TEXT("PetEvolutionVerify"));
	SetupWorldAndPet();
	StartedAt = FPlatformTime::Seconds();
	// Run outside world ticks so a paused verification click can spawn the stage safely.
	MenuTicker = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateUObject(this, &APetOpenWorldDirector::TickMenu));
}

bool APetOpenWorldDirector::TickMenu(float Delta)
{
	if (!Menu && FSlateApplication::IsInitialized())
	{
		if (APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0))
		{
			Menu = MakeShared<FPetMenu>(PC, Pet.Get());
			if (!bVerifyMode && !bEvolutionVerify && !FParse::Param(FCommandLine::Get(), TEXT("PlayerBoyVerify")))
			{
				Menu->EnableBattles(FParse::Param(FCommandLine::Get(), TEXT("PetBattleVerify")));
			}
			FSlateApplication::Get().RegisterInputPreProcessor(Menu, 0);
		}
	}
	const float RealDelta = FMath::Min(0.15f, Delta);
	if (Menu)
	{
		Menu->Update(RealDelta);
	}
	if (bEvolutionVerify && !bVerifyFinished)
	{
		UpdateEvolutionVerify(RealDelta);
	}
	return true;
}

void APetOpenWorldDirector::EndPlay(const EEndPlayReason::Type Reason)
{
	FTSTicker::RemoveTicker(MenuTicker);
	if (Menu)
	{
		if (FSlateApplication::IsInitialized())
		{
			FSlateApplication::Get().UnregisterInputPreProcessor(Menu);
		}
		Menu->Shutdown();
		Menu.Reset();
	}
	Super::EndPlay(Reason);
}

void APetOpenWorldDirector::SetupWorldAndPet()
{
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}

	APawn* PlayerPawn = UGameplayStatics::GetPlayerPawn(World, 0);
	const FVector Origin = PlayerPawn ? PlayerPawn->GetActorLocation() : FVector::ZeroVector;

	WorldBuilder = World->SpawnActor<AOpenWorldBuilder>(AOpenWorldBuilder::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator);
	if (WorldBuilder)
	{
		WorldBuilder->BuildAround(Origin, PlayerPawn);
	}

	for (TActorIterator<AStaticMeshActor> It(World); It; ++It)
	{
		if (It->ActorHasTag(TEXT("PetOpenWorldGenerated")))
		{
			continue;
		}

		It->SetActorHiddenInGame(true);
		It->SetActorEnableCollision(false);
	}

	const FVector PetSpawn = Origin + (PlayerPawn ? PlayerPawn->GetActorRotation() : FRotator::ZeroRotator)
		.RotateVector(FVector(-60.f, 130.f, 20.f));
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	Pet = World->SpawnActor<APetFollower>(APetFollower::StaticClass(), PetSpawn, FRotator::ZeroRotator, Params);
	if (Pet && PlayerPawn)
	{
		Pet->SetFollowTarget(PlayerPawn);
		Pet->SpawnDefaultController();
	}

	if (GEngine)
	{
		GEngine->AddOnScreenDebugMessage(1, 12.f, FColor::White, TEXT("WASD: 移動  マウス: カメラ  Space: ジャンプ  Shift: ダッシュ  Tab: メニュー"));
		GEngine->AddOnScreenDebugMessage(2, 12.f, FColor::Orange, TEXT("ペットが後ろからついてきます"));
	}

	bWorldReady = true;
	if (PlayerPawn)
	{
		VerifyStartLocation = PlayerPawn->GetActorLocation();
	}

	UE_LOG(LogPetOpenWorld, Log, TEXT("World ready. Player=%s Pet=%s"),
		PlayerPawn ? *PlayerPawn->GetActorLocation().ToCompactString() : TEXT("none"),
		Pet ? *Pet->GetActorLocation().ToCompactString() : TEXT("none"));
}

void APetOpenWorldDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!bWorldReady)
	{
		return;
	}

	APawn* PlayerPawn = UGameplayStatics::GetPlayerPawn(this, 0);
	if (Pet && PlayerPawn)
	{
		Pet->SetFollowTarget(PlayerPawn);
	}

	UpdateDash();

	if (bVerifyMode && !bVerifyFinished)
	{
		UpdateVerify(DeltaSeconds);
	}
}

void APetOpenWorldDirector::UpdateDash()
{
	APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0);
	ACharacter* Character = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
	if (!PC || !Character)
	{
		return;
	}

	const bool bDash = PC->IsInputKeyDown(EKeys::LeftShift) || PC->IsInputKeyDown(EKeys::RightShift);
	Character->GetCharacterMovement()->MaxWalkSpeed = bDash ? 950.f : 500.f;
}

void APetOpenWorldDirector::UpdateVerify(float DeltaSeconds)
{
	VerifyTime += DeltaSeconds;

	APawn* PlayerPawn = UGameplayStatics::GetPlayerPawn(this, 0);
	ACharacter* Character = Cast<ACharacter>(PlayerPawn);

	if (VerifyStep == 0 && VerifyTime >= 2.0f)
	{
		CaptureShot(TEXT("01_start"));
		VerifyStep = 1;
	}
	else if (VerifyStep == 1 && VerifyTime >= 2.4f)
	{
		VerifyStep = 2;
	}
	else if (VerifyStep == 2)
	{
		if (Character)
		{
			const FVector Forward = Character->GetActorForwardVector();
			Character->AddMovementInput(Forward, 1.f);
			if (UCharacterMovementComponent* MoveComp = Character->GetCharacterMovement())
			{
				MoveComp->MaxWalkSpeed = 600.f;
			}
		}
		if (VerifyTime >= 6.5f)
		{
			CaptureShot(TEXT("02_run"));
			VerifyStep = 3;
		}
	}
	else if (VerifyStep == 3 && VerifyTime >= 8.0f)
	{
		CaptureShot(TEXT("03_pet_follow"));
		VerifyStep = 4;
	}
	else if (VerifyStep == 4 && VerifyTime >= 15.0f)
	{
		CaptureShot(TEXT("04_pet_idle"));
		const float Moved = PlayerPawn ? FVector::Dist2D(PlayerPawn->GetActorLocation(), VerifyStartLocation) : 0.f;
		const float PetDistance = Pet ? Pet->GetDistanceToTarget() : TNumericLimits<float>::Max();
		const bool bMoved = Moved > 400.f;
		const bool bPetClose = PetDistance < 700.f;
		const bool bIdle = Pet && !Pet->IsPlayingWalkAnimation();
		FinishVerify(bMoved && bPetClose && bIdle, FString::Printf(TEXT("moved=%.1f petDistance=%.1f idle=%s"), Moved, PetDistance, bIdle ? TEXT("true") : TEXT("false")));
	}
}

void APetOpenWorldDirector::CaptureShot(const FString& Name)
{
	const FString Dir = FPaths::ProjectSavedDir() / TEXT("PetOpenWorldVerify");
	IFileManager::Get().MakeDirectory(*Dir, true);
	const FString Path = Dir / (Name + TEXT(".png"));
	FScreenshotRequest::RequestScreenshot(Path, false, false);
	UE_LOG(LogPetOpenWorld, Log, TEXT("Screenshot requested: %s"), *Path);
}

void APetOpenWorldDirector::FinishVerify(bool bSuccess, const FString& Detail)
{
	bVerifyFinished = true;
	const FString Dir = FPaths::ProjectSavedDir() / TEXT("PetOpenWorldVerify");
	IFileManager::Get().MakeDirectory(*Dir, true);
	const FString Result = FString::Printf(TEXT("success=%s %s\n"), bSuccess ? TEXT("true") : TEXT("false"), *Detail);
	FFileHelper::SaveStringToFile(Result, *(Dir / TEXT("result.txt")));
	UE_LOG(LogPetOpenWorld, Log, TEXT("Verify finished: %s"), *Result);

	if (APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0))
	{
		PC->ConsoleCommand(TEXT("quit"));
	}
}
