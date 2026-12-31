#include "PetEncounter.h"

#include "PetBattleStage.h"
#include "PetFollower.h"
#include "PetMenu.h"
#include "PetOpenWorld.h"
#include "PetSlime.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

namespace
{
	FString BattleDirectory()
	{
		const FString Dir = FPaths::ProjectSavedDir() / TEXT("PetBattleVerify");
		IFileManager::Get().MakeDirectory(*Dir, true);
		return Dir;
	}

	void BattleKey(const FKey& Key)
	{
		const FKeyEvent Event(Key, FModifierKeysState(), 0, false, 0, 0);
		FSlateApplication::Get().ProcessKeyDownEvent(Event);
		FSlateApplication::Get().ProcessKeyUpEvent(Event);
	}
}

void FPetEncounter::Capture(const FString& Name)
{
	PendingPNG = BattleDirectory() / (Name + TEXT(".png"));
	if (!IFileManager::Get().Delete(*PendingPNG, false, true))
		return Finish(false, TEXT("cannot remove ") + PendingPNG);
	FScreenshotRequest::RequestScreenshot(PendingPNG, true, false);
	UE_LOG(LogPetOpenWorld, Log, TEXT("Battle screenshot: %s"), *PendingPNG);
}

void FPetEncounter::Finish(bool bSuccess, const FString& Reason)
{
	bVerifying = false;
	const FString Result = FString::Printf(TEXT("success=%s\n%s step=%d turns=%d\n%s"),
		bSuccess ? TEXT("true") : TEXT("false"), *Reason, Step, Turns, *Facts);
	if (!FFileHelper::SaveStringToFile(Result, *(BattleDirectory() / TEXT("result.txt")),
		FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Could not write battle result"));
	}
	UE_LOG(LogPetOpenWorld, Log, TEXT("Battle verification: %s"), *Result);
	if (Active()) Stop();
	if (Menu.PC.IsValid())
	{
		UKismetSystemLibrary::QuitGame(Menu.PC.Get(), Menu.PC.Get(), EQuitPreference::Quit, false);
	}
	else
	{
		FPlatformMisc::RequestExit(false);
	}
}

void FPetEncounter::Verify(float Delta)
{
	using PetBattle::ESpecies;
	struct FPass
	{
		EPetForm Form;
		ESpecies Species;
		const TCHAR *Intro, *Attack, *Result, *After;
	};
	static constexpr FPass Passes[] = {
		{EPetForm::Dog, ESpecies::Dog, TEXT("02_intro"), nullptr, TEXT("07_win"), TEXT("08_after_win")},
		{EPetForm::Wolf, ESpecies::Wolf, TEXT("08_wolf_intro"), TEXT("08_wolf_slime_attack"), TEXT("09_loss"), TEXT("10_after_loss")},
		{EPetForm::Werewolf, ESpecies::Werewolf, TEXT("11_werewolf_intro"), TEXT("12_werewolf_slime_attack"),
			TEXT("13_werewolf_loss"), TEXT("14_werewolf_after_loss")},
		{EPetForm::CyborgWerewolf, ESpecies::CyborgWerewolf, TEXT("15_cyborg_werewolf_intro"), TEXT("16_cyborg_werewolf_slime_attack"),
			TEXT("17_cyborg_werewolf_loss"), TEXT("18_cyborg_werewolf_after_loss")}
	};
	const FPass& Pass = Passes[VerifyPass];
	const bool bLossPass = VerifyPass > 0;
	if (FPlatformTime::Seconds() - Started > 90.0) return Finish(false, TEXT("timeout"));
	if (bUnavailable) return Finish(false, TEXT("battle unavailable"));
	if (!PendingPNG.IsEmpty())
	{
		if (FScreenshotRequest::IsScreenshotRequested()) return;
		if (IFileManager::Get().FileSize(*PendingPNG) <= 0) return Finish(false, TEXT("missing ") + PendingPNG);
		PendingPNG.Reset();
	}
	APlayerController* PC = Menu.PC.Get();
	APawn* Player = PC ? PC->GetPawn() : nullptr;
	if (!Player || !Menu.Pet.IsValid()) return;
	Wait += Delta;
	auto Next = [&]()
	{
		++Step;
		Wait = 0.f;
	};
	if (Step == 0)
	{
		if (Wait < 1.4f || Cooldown > 0.f || Slimes.IsEmpty()) return;
		Subject = Slimes[0];
		const FVector Forward = FRotator(0, PC->GetControlRotation().Yaw, 0).Vector();
		Player->SetActorLocation(Subject->GetActorLocation() - Forward * 300.f
			+ FVector(0, 0, Player->GetSimpleCollisionHalfHeight() - 38), false, nullptr, ETeleportType::TeleportPhysics);
		PC->SetControlRotation(FRotator(-12, Forward.Rotation().Yaw + 32.f, 0));
		bHadHUD = PC->GetHUD() && PC->GetHUD()->bShowHUD;
		Next();
		return;
	}
	if (Step == 1)
	{
		if (Wait < 0.45f) return;
		if (!bLossPass) Capture(TEXT("01_field"));
		Next();
		return;
	}
	if (Step == 2)
	{
		if (!Subject.IsValid()) return Finish(false, TEXT("missing field slime"));
		const FVector Offset = (Player->GetActorLocation() - Subject->GetActorLocation()).GetSafeNormal2D();
		Player->SetActorLocation(Subject->GetActorLocation() + Offset * (Player->GetSimpleCollisionRadius() + 39.f)
			+ FVector(0, 0, Player->GetSimpleCollisionHalfHeight() - 38), false, nullptr, ETeleportType::TeleportPhysics);
		Next();
		return;
	}
	if (Step == 3)
	{
		if (!Active())
		{
			if (Wait > 0.25f) Step = 2;
			return;
		}
		Frozen = Player->GetActorLocation();
		BattleKey(EKeys::Tab);
		if (Phase != EPhase::Intro || Opponent != Subject || Menu.IsOpen() || Menu.IsPlaying())
			return Finish(false, TEXT("contact or Tab failed"));
		Facts += TEXT("tabBlocked=1\n");
		if (Menu.Pet->GetForm() != Pass.Form || State.Side[0].Species != Pass.Species)
			return Finish(false, TEXT("wrong form or species"));
		if (!Stage.IsValid() || Stage->IsWeaponVisible() != (Pass.Form == EPetForm::CyborgWerewolf))
			return Finish(false, TEXT("wrong stage weapon visibility"));
		Capture(Pass.Intro);
		Next();
		return;
	}
	if (Step == 9)
	{
		if (Active()) Wait = 0.f;
		if (Wait < 0.85f) return;
		const bool bRestored = !Menu.bLocked && !Menu.IsOpen() && !Menu.IsPlaying()
			&& !UGameplayStatics::IsGamePaused(PC) && !PC->IsMoveInputIgnored() && !PC->IsLookInputIgnored()
			&& !PC->bShowMouseCursor && PC->GetViewTarget() == Player && !Menu.Pet->IsHidden()
			&& (PC->GetHUD() && PC->GetHUD()->bShowHUD) == bHadHUD && !Panel && !Stage.IsValid();
		Facts += FString::Printf(TEXT("loss=%d restored=%d slimePresent=%d\n"), bLossPass, bRestored, Subject.IsValid());
		if (!bRestored || Subject.IsValid() != bLossPass) return Finish(false, TEXT("restoration or removal failed"));
		BattleKey(EKeys::Tab);
		if (!Menu.IsOpen()) return Finish(false, TEXT("Tab not restored"));
		BattleKey(EKeys::Tab);
		Capture(Pass.After);
		Next();
		return;
	}
	if (Step == 10)
	{
		if (bLossPass && (Active() || Cooldown <= 0.f)) return Finish(false, TEXT("loss cooldown"));
		if (VerifyPass + 1 == UE_ARRAY_COUNT(Passes)) return Finish(true, TEXT("all forms verified"));
		++VerifyPass;
		if (!Menu.Pet->SetForm(Passes[VerifyPass].Form)) return Finish(false, TEXT("form unavailable"));
		Turns = 0;
		Wait = 0.f;
		Step = 0;
		return;
	}
	if (!Active() || !UGameplayStatics::IsGamePaused(PC) || !PC->IsMoveInputIgnored() || !PC->IsLookInputIgnored()
		|| PC->GetViewTarget() != Stage.Get() || !Menu.Pet->IsHidden() || !Player->GetActorLocation().Equals(Frozen, 0.1))
		return Finish(false, TEXT("stage isolation failed"));
	if (Phase == EPhase::Intro) return;
	if (Phase == EPhase::Select)
	{
		if (Step == 4)
		{
			if (!bLossPass) Capture(TEXT("03_select"));
			Next();
			return;
		}
		if (Turns == 0)
		{
			BattleKey(EKeys::Right);
			if (Selected != 1) return Finish(false, TEXT("navigation failed"));
			BattleKey(EKeys::Enter);
		}
		else
		{
			BattleKey(Turns >= 4 && State.bNear ? EKeys::One : EKeys::Three);
		}
		if (Phase != EPhase::Playback) return Finish(false, TEXT("move rejected"));
		++Turns;
		return;
	}
	if (Phase == EPhase::Playback)
	{
		const auto& Event = Events[Current];
		if (bLossPass && Step == 5 && Event.Side == 1 && Event.Type == PetBattle::EEvent::Use)
		{
			if (Time >= 0.4f)
			{
				Capture(Pass.Attack);
				Next();
			}
			return;
		}
		if (!bLossPass && Event.Side == 0)
		{
			if (Event.Type == PetBattle::EEvent::Use && ((Step == 5 && Event.Index == 1) || (Step == 7 && Event.Index == 2)))
			{
				if (Time >= 0.4f)
				{
					Capture(Step == 5 ? TEXT("04_melee") : TEXT("06_ranged"));
					Next();
				}
				return;
			}
			if (Step == 6 && Event.Type == PetBattle::EEvent::Range && Event.State.bNear)
			{
				if (Time >= 0.54f)
				{
					Capture(TEXT("05_near"));
					Next();
				}
				return;
			}
		}
		if (Time >= 0.18f && Event.Type != PetBattle::EEvent::Faint) BattleKey(EKeys::SpaceBar);
		return;
	}
	if (Phase == EPhase::Result)
	{
		if (Step != (bLossPass ? 6 : 8) || (State.Side[0].HP == 0) != bLossPass)
			return Finish(false, TEXT("unexpected winner or missing shot"));
		Capture(Pass.Result);
		Step = 9;
		Wait = 0.f;
	}
}
