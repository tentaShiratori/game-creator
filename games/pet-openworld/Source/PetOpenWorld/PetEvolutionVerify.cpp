#include "PetOpenWorldDirector.h"

#include "PetFollower.h"
#include "PetMenu.h"
#include "PetOpenWorld.h"
#include "Components/SkeletalMeshComponent.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

namespace
{
	FString EvolutionDirectory()
	{
		const FString Dir = FPaths::ProjectSavedDir() / TEXT("PetEvolutionVerify");
		IFileManager::Get().MakeDirectory(*Dir, true);
		return Dir;
	}

	void InjectTab()
	{
		const FKeyEvent Event(EKeys::Tab, FModifierKeysState(), 0, false, 0, 0);
		FSlateApplication::Get().ProcessKeyDownEvent(Event);
		FSlateApplication::Get().ProcessKeyUpEvent(Event);
	}
}

void APetOpenWorldDirector::EvolutionShot(const FString& Name)
{
	PendingPNG = EvolutionDirectory() / (Name + TEXT(".png"));
	FScreenshotRequest::RequestScreenshot(PendingPNG, true, false);
	UE_LOG(LogPetOpenWorld, Log, TEXT("Evolution screenshot: %s"), *PendingPNG);
}

void APetOpenWorldDirector::FinishEvolutionVerify(bool bSuccess, const FString& Reason)
{
	bVerifyFinished = true;
	const FString Result = FString::Printf(TEXT("success=%s\n%s\n%s"), bSuccess ? TEXT("true") : TEXT("false"), *Reason, *Facts);
	if (!FFileHelper::SaveStringToFile(Result, *(EvolutionDirectory() / TEXT("result.txt")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Could not write evolution verification result"));
	}
	UE_LOG(LogPetOpenWorld, Log, TEXT("Evolution verification: %s"), *Result);
	if (Menu && UGameplayStatics::GetPlayerController(this, 0))
	{
		Menu->Click(1);
	}
	else
	{
		UKismetSystemLibrary::QuitGame(this, nullptr, EQuitPreference::Quit, false);
	}
}

void APetOpenWorldDirector::UpdateEvolutionVerify(float Delta)
{
	if (FPlatformTime::Seconds() - StartedAt > 52.0)
	{
		FinishEvolutionVerify(false, FString::Printf(TEXT("timeout pass=%d phase=%d"), Pass, Phase));
		return;
	}
	if (!PendingPNG.IsEmpty())
	{
		if (FScreenshotRequest::IsScreenshotRequested())
		{
			return;
		}
		if (IFileManager::Get().FileSize(*PendingPNG) <= 0)
		{
			FinishEvolutionVerify(false, TEXT("missing ") + PendingPNG);
			return;
		}
		PendingPNG.Reset();
	}
	APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0);
	ACharacter* Player = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
	if (!Menu || !Player || !IsValid(Pet.Get()))
	{
		return;
	}

	const FString Prefix = Pass == 0 ? TEXT("evolve") : TEXT("devolve");
	auto Restored = [&]()
	{
		return !Menu->IsOpen() && !Menu->IsPlaying() && !UGameplayStatics::IsGamePaused(this)
			&& !PC->IsMoveInputIgnored() && !PC->IsLookInputIgnored() && !PC->bShowMouseCursor
			&& PC->GetViewTarget() == Player;
	};
	auto Next = [&]()
	{
		++Phase;
		PhaseTime = 0.f;
	};
	PhaseTime += Delta;
	if (Phase == 0 && PhaseTime >= 1.6f)
	{
		InjectTab();
		if (!Menu->IsOpen())
		{
			FinishEvolutionVerify(false, TEXT("Tab did not open menu"));
			return;
		}
		InjectTab();
		if (!Restored())
		{
			FinishEvolutionVerify(false, TEXT("Tab did not restore gameplay"));
			return;
		}
		InjectTab();
		Next();
	}
	else if (Phase == 1 && PhaseTime >= 0.35f)
	{
		const bool bPaused = UGameplayStatics::IsGamePaused(this);
		const bool bBlocked = PC->IsMoveInputIgnored() && PC->IsLookInputIgnored() && PC->bShowMouseCursor;
		Facts += FString::Printf(TEXT("%s label=%s paused=%d inputBlocked=%d tabClose=1\n"),
			*Prefix, *Menu->Label(), bPaused, bBlocked);
		if (!Menu->IsOpen() || !bPaused || !bBlocked || Menu->Label() != (Pass == 0 ? TEXT("進化") : TEXT("退化")))
		{
			FinishEvolutionVerify(false, TEXT("menu state incorrect"));
			return;
		}
		EvolutionShot(TEXT("menu_") + Prefix);
		Next();
	}
	else if (Phase == 2 && PhaseTime >= 0.25f)
	{
		FrozenPlayer = Player->GetActorLocation();
		Menu->Click(0);
		InjectTab();
		if (!Menu->IsPlaying() || Menu->IsOpen())
		{
			FinishEvolutionVerify(false, TEXT("stage failed to start or Tab interrupted it"));
			return;
		}
		Next();
	}
	else if (Phase == 3)
	{
		struct FCapture { float At; const TCHAR* Name; };
		static const FCapture Forward[] = {
			{0.35f, TEXT("start")}, {1.7f, TEXT("spin")}, {3.18f, TEXT("glow")},
			{3.92f, TEXT("peak")}, {6.32f, TEXT("reveal")}
		};
		static const FCapture Reverse[] = {
			{0.35f, TEXT("start")}, {3.92f, TEXT("peak")}, {6.32f, TEXT("reveal")}
		};
		const FCapture* Plan = Pass == 0 ? Forward : Reverse;
		const int32 Count = Pass == 0 ? UE_ARRAY_COUNT(Forward) : UE_ARRAY_COUNT(Reverse);
		if (Menu->IsPlaying())
		{
			if (!UGameplayStatics::IsGamePaused(this) || !Pet->IsHidden() || PC->GetViewTarget() == Player
				|| !Player->GetActorLocation().Equals(FrozenPlayer, 0.1))
			{
				FinishEvolutionVerify(false, TEXT("stage isolation failed"));
				return;
			}
			if (Shot < Count && Menu->Elapsed() >= Plan[Shot].At)
			{
				EvolutionShot(Prefix + TEXT("_") + Plan[Shot++].Name);
			}
		}
		else if (Shot != Count)
		{
			FinishEvolutionVerify(false, TEXT("stage ended early"));
		}
		else
		{
			Next();
		}
	}
	else if (Phase == 4 && PhaseTime >= 0.9f)
	{
		const int32 HeadIndex = Player->GetMesh()->GetBoneIndex(TEXT("Head"));
		const auto& Pose = Player->GetMesh()->GetComponentSpaceTransforms();
		const double HeadHeight = Pose.IsValidIndex(HeadIndex)
			? Player->GetMesh()->GetComponentTransform().TransformPosition(Pose[HeadIndex].GetLocation()).Z
				- Player->GetActorLocation().Z + Player->GetSimpleCollisionHalfHeight() : -1.0;
		const bool bPlayerVisible = !Player->IsHidden() && Player->GetMesh()->IsVisible()
			&& HeadHeight >= 90.0 && HeadHeight <= 150.0;
		const bool bPetVisible = !Pet->IsHidden() && Pet->GetMesh()->IsVisible()
			&& !PC->HiddenPrimitiveComponents.Contains(TWeakObjectPtr<UPrimitiveComponent>(Pet->GetMesh()));
		const bool bCorrect = Pet->IsWolf() == (Pass == 0)
			&& Pet->GetMesh()->GetSkeletalMeshAsset() == Pet->FormMesh(Pass == 0);
		Facts += FString::Printf(TEXT("form=%s paused=%d inputRestored=%d playerVisible=%d petVisible=%d frozen=1\n"),
			Pet->IsWolf() ? TEXT("wolf") : TEXT("dog"), UGameplayStatics::IsGamePaused(this), Restored(), bPlayerVisible, bPetVisible);
		if (!Restored() || !bPlayerVisible || !bPetVisible || !bCorrect)
		{
			FinishEvolutionVerify(false, TEXT("gameplay restoration failed"));
			return;
		}
		EvolutionShot(Pass == 0 ? TEXT("back_wolf") : TEXT("back_dog"));
		PetStart = Pet->GetActorLocation();
		VerifyStartLocation = Player->GetActorLocation();
		Next();
	}
	else if (Phase == 5)
	{
		Player->AddMovementInput(Player->GetActorForwardVector());
		if (PhaseTime >= 1.45f)
		{
			Next();
		}
	}
	else if (Phase == 6 && PhaseTime >= 0.9f)
	{
		const float Moved = FVector::Dist2D(VerifyStartLocation, Player->GetActorLocation());
		const float Followed = FVector::Dist2D(PetStart, Pet->GetActorLocation());
		const bool bFollowing = Moved > 200.f && Followed > 100.f && Pet->GetDistanceToTarget() < 500.f;
		Facts += FString::Printf(TEXT("following=%d playerMoved=%.1f petMoved=%.1f distance=%.1f\n"),
			bFollowing, Moved, Followed, Pet->GetDistanceToTarget());
		if (!bFollowing || Pass == 1)
		{
			FinishEvolutionVerify(bFollowing, bFollowing ? TEXT("complete") : TEXT("follow failed"));
			return;
		}
		++Pass;
		Phase = 0;
		Shot = 0;
		PhaseTime = 0.f;
	}
}
