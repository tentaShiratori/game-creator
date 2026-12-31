#include "PetOpenWorldDirector.h"

#include "PetFollower.h"
#include "PetMenu.h"
#include "PetOpenWorld.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

namespace
{
	FString EvolutionDirectory(bool bDevolution)
	{
		const FString Dir = FPaths::ProjectSavedDir() / (bDevolution ? TEXT("PetDevolutionVerify") : TEXT("PetEvolutionVerify"));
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
	PendingPNG = EvolutionDirectory(bDevolutionVerify) / (Name + TEXT(".png"));
	FScreenshotRequest::RequestScreenshot(PendingPNG, true, false);
	UE_LOG(LogPetOpenWorld, Log, TEXT("Evolution screenshot: %s"), *PendingPNG);
}

void APetOpenWorldDirector::FinishEvolutionVerify(bool bSuccess, const FString& Reason)
{
	bVerifyFinished = true;
	const FString Result = FString::Printf(TEXT("success=%s\n%s\n%s"), bSuccess ? TEXT("true") : TEXT("false"), *Reason, *Facts);
	if (!FFileHelper::SaveStringToFile(Result, *(EvolutionDirectory(bDevolutionVerify) / TEXT("result.txt")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Could not write evolution verification result"));
	}
	UE_LOG(LogPetOpenWorld, Log, TEXT("Evolution verification: %s"), *Result);
	if (Menu && UGameplayStatics::GetPlayerController(this, 0))
	{
		Menu->Click(EPetMenuAction::Quit);
	}
	else
	{
		UKismetSystemLibrary::QuitGame(this, nullptr, EQuitPreference::Quit, false);
	}
}

void APetOpenWorldDirector::UpdateEvolutionVerify(float Delta)
{
	if (FPlatformTime::Seconds() - StartedAt > 90.0)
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

	// Three steps up to the cyborg, or three steps back down to the dog.
	constexpr int32 Passes = static_cast<int32>(EPetForm::Count) - 1;
	const bool bUp = !bDevolutionVerify;
	if (!bUp && Pass == 0 && Phase == 0 && Pet->GetForm() == EPetForm::Dog && !Pet->SetForm(EPetForm::CyborgWerewolf))
	{
		FinishEvolutionVerify(false, TEXT("cannot start as the cyborg"));
		return;
	}
	const EPetForm Before = static_cast<EPetForm>(bUp ? Pass : Passes - Pass);
	const EPetForm After = static_cast<EPetForm>(static_cast<int32>(Before) + (bUp ? 1 : -1));
	const EPetMenuAction Action = bUp ? EPetMenuAction::Evolve : EPetMenuAction::Devolve;
	const FString Prefix = FString::Printf(TEXT("%d_%s"), Pass + 1, APetFollower::FormName(After));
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
		Facts += FString::Printf(TEXT("%s evolve=%d devolve=%d paused=%d inputBlocked=%d tabClose=1\n"),
			*Prefix, Menu->Offers(EPetMenuAction::Evolve), Menu->Offers(EPetMenuAction::Devolve), bPaused, bBlocked);
		if (!Menu->IsOpen() || !bPaused || !bBlocked || Pet->GetForm() != Before
			|| Menu->Offers(EPetMenuAction::Evolve) != (Before != EPetForm::CyborgWerewolf)
			|| Menu->Offers(EPetMenuAction::Devolve) != (Before != EPetForm::Dog))
		{
			FinishEvolutionVerify(false, TEXT("menu state incorrect"));
			return;
		}
		EvolutionShot(Prefix + TEXT("_menu"));
		Next();
	}
	else if (Phase == 2 && PhaseTime >= 0.25f)
	{
		FrozenPlayer = Player->GetActorLocation();
		Menu->Click(Action);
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
		const FCapture* Plan = bUp ? Forward : Reverse;
		const int32 Count = bUp ? UE_ARRAY_COUNT(Forward) : UE_ARRAY_COUNT(Reverse);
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
		const bool bCorrect = Pet->GetForm() == After
			&& Pet->GetMesh()->GetSkeletalMeshAsset() == Pet->FormMesh(After);
		// The spear must be in the hand of the cyborg, upright, at real size, and absent otherwise.
		const UStaticMeshComponent* Spear = Pet->GetWeapon();
		const bool bArmed = After == EPetForm::CyborgWerewolf;
		const float Feet = Pet->GetActorLocation().Z - Pet->GetSimpleCollisionHalfHeight();
		const FBox SpearBox = Spear->Bounds.GetBox();
		const FVector Hand = Pet->GetMesh()->GetBoneLocation(TEXT("Hand_R"));
		const float Grip = FVector::Dist(Spear->GetComponentLocation(), Hand);
		const bool bSpear = Spear->IsVisible() == bArmed && (!bArmed || (Grip < 20.f && Spear->GetUpVector().Z > 0.95f
			&& SpearBox.GetSize().Z > 220.f && SpearBox.GetSize().Z < 245.f && FMath::Abs(SpearBox.Min.Z - Feet) < 15.f));
		Facts += FString::Printf(TEXT("spear=%d ok=%d grip=%.1f length=%.1f butt=%.1f bodyHeight=%.1f\n"),
			Spear->IsVisible(), bSpear, Grip, SpearBox.GetSize().Z, SpearBox.Min.Z - Feet, Pet->GetMesh()->Bounds.BoxExtent.Z * 2);
		Facts += FString::Printf(TEXT("form=%s paused=%d inputRestored=%d playerVisible=%d petVisible=%d frozen=1\n"),
			APetFollower::FormName(Pet->GetForm()), UGameplayStatics::IsGamePaused(this), Restored(), bPlayerVisible, bPetVisible);
		if (!Restored() || !bPlayerVisible || !bPetVisible || !bCorrect || !bSpear)
		{
			FinishEvolutionVerify(false, TEXT("gameplay restoration failed"));
			return;
		}
		EvolutionShot(Prefix + TEXT("_back"));
		PetStart = Pet->GetActorLocation();
		VerifyStartLocation = Player->GetActorLocation();
		Next();
	}
	else if (Phase == 5)
	{
		Player->AddMovementInput(Player->GetActorForwardVector());
		if (Shot > 0 && PhaseTime >= 0.9f)
		{
			Shot = 0;
			EvolutionShot(Prefix + TEXT("_walk"));
		}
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
		if (!bFollowing || Pass == Passes - 1)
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
