#include "PetEncounter.h"

#include "PetBattleStage.h"
#include "PetFollower.h"
#include "PetMenu.h"
#include "PetOpenWorld.h"
#include "PetSlime.h"
#include "Camera/PlayerCameraManager.h"
#include "CollisionShape.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Widgets/SWidget.h"

FPetEncounter::FPetEncounter(FPetMenu& Owner, bool bVerify)
	: Menu(Owner), Random(bVerify ? 17 : FMath::Rand()), bVerifying(bVerify), Started(FPlatformTime::Seconds())
{
}

void FPetEncounter::Field(float Delta)
{
	if (Menu.bLocked || bUnavailable || UGameplayStatics::IsGamePaused(Menu.PC.Get())) return;
	APawn* Player = Menu.PC->GetPawn();
	if (!Player) return;
	UWorld* World = Player->GetWorld();
	Cooldown -= Delta;
	Respawn -= Delta;
	for (float& Delay : VictoryDelays) Delay -= Delta;
	VictoryDelays.RemoveAll([](float Delay) { return Delay <= 0.f; });
	const int32 TargetCount = 5 - VictoryDelays.Num();
	Slimes.RemoveAll([Player](const auto& Slime)
	{
		if (!Slime.IsValid()) return true;
		if (FVector::Dist2D(Player->GetActorLocation(), Slime->GetActorLocation()) <= 4500.f) return false;
		Slime->Destroy();
		return true;
	});
	if (Slimes.Num() < TargetCount && Respawn <= 0.f)
	{
		Respawn = 2.f;
		for (int32 I = 0; I < 20 && Slimes.Num() < TargetCount; ++I)
		{
			const float Angle = Menu.PC->GetControlRotation().Yaw + 72.f * I + 13.f;
			const FVector Point = Player->GetActorLocation() + FRotator(0, Angle, 0).Vector() * (920.f + 65.f * I);
			FHitResult Hit;
			if (!World->SweepSingleByChannel(Hit, Point + FVector(0, 0, 260), Point - FVector(0, 0, 900),
				FQuat::Identity, ECC_Pawn, FCollisionShape::MakeCapsule(38.f, 38.f))
				|| Hit.bStartPenetrating || Hit.ImpactNormal.Z < 0.8 || Hit.Location.Z > Point.Z + 80)
			{
				continue;
			}
			APetSlime* Enemy = World->SpawnActor<APetSlime>(Hit.Location + FVector(0, 0, 2), FRotator(0, Angle + 180, 0));
			if (!Enemy) continue;
			if (!Enemy->LoadForm())
			{
				Enemy->Destroy();
				bUnavailable = true;
				return;
			}
			Slimes.Add(Enemy);
		}
	}
	// Let verification position the player before the surviving slime can trigger a rematch.
	if (Cooldown > 0.f || (bVerifying && Step < 3)) return;
	for (const auto& Enemy : Slimes)
	{
		const FVector Offset = Player->GetActorLocation() - Enemy->GetActorLocation();
		if (Offset.Size2D() <= Player->GetSimpleCollisionRadius() + 45.f
			&& FMath::Abs(Offset.Z) < Player->GetSimpleCollisionHalfHeight() + 34.f)
		{
			Start(Enemy.Get());
			break;
		}
	}
}

void FPetEncounter::Start(APetSlime* Enemy)
{
	using namespace PetBattle;
	UWorld* World = Menu.PC->GetWorld();
	Viewport = World->GetGameViewport();
	if (!Viewport.IsValid() || !Menu.Lock(true)) return;
	Stage = World->SpawnActor<APetBattleStage>(FVector(0, 0, 50000), FRotator::ZeroRotator);
	if (!Stage.IsValid() || !Stage->Start(Menu.PC.Get(), Menu.Pet.Get(), Enemy))
	{
		bUnavailable = true;
		Stop();
		return;
	}
	Opponent = Enemy;
	State = FState();
	static constexpr ESpecies SpeciesByForm[] = {
		ESpecies::Dog, ESpecies::Wolf, ESpecies::Werewolf, ESpecies::CyborgWerewolf
	};
	static_assert(UE_ARRAY_COUNT(SpeciesByForm) == static_cast<int32>(EPetForm::Count));
	State.Side[0] = FFighter(SpeciesByForm[static_cast<int32>(Menu.Pet->GetForm())]);
	if (bVerifying && VerifyPass > 0) State.Side[0].HP = 1;
	Phase = EPhase::Intro;
	Time = 0.f;
	Duration = 1.15f;
	Selected = 0;
	Message = TEXT("スライムが あらわれた！");
	BuildPanel();
	Refresh();
	Viewport->AddViewportWidgetContent(Panel.ToSharedRef(), 1000);
}

void FPetEncounter::Stop()
{
	if (Viewport.IsValid() && Panel) Viewport->RemoveViewportWidgetContent(Panel.ToSharedRef());
	Panel.Reset();
	if (Stage.IsValid()) Stage->Destroy();
	Stage.Reset();
	Opponent.Reset();
	Events.Reset();
	Phase = EPhase::Field;
	Menu.Resume();
}

void FPetEncounter::Update(float Delta)
{
	if (!Menu.PC.IsValid() || !Menu.Pet.IsValid())
	{
		if (Active()) Stop();
	}
	else if (!Active())
	{
		Field(Delta);
	}
	else if (!Stage.IsValid() || !Opponent.IsValid() || !Viewport.IsValid() || !Menu.PC->PlayerCameraManager)
	{
		Stop();
	}
	else
	{
		Time += Delta;
		if (Phase != EPhase::Select && Time >= Duration) Advance();
		if (Active())
		{
			const float Progress = FMath::Min(1.f, Time / Duration);
			Stage->Advance(Phase == EPhase::Playback ? &Events[Current] : nullptr, Progress, Delta);
			if (Phase == EPhase::Fade)
			{
				Menu.PC->PlayerCameraManager->SetManualCameraFade(Progress, FLinearColor::Black, false);
			}
		}
	}
	if (bVerifying) Verify(Delta);
}

void FPetEncounter::Advance()
{
	using namespace PetBattle;
	Time = 0.f;
	if (Phase == EPhase::Result)
	{
		Phase = EPhase::Fade;
		Duration = 0.45f;
		Panel->SetVisibility(EVisibility::Collapsed);
		return;
	}
	if (Phase == EPhase::Fade)
	{
		if (State.Side[1].HP == 0)
		{
			Opponent->Destroy();
			VictoryDelays.Add(15.f);
		}
		Cooldown = 5.f;
		Stop();
		Menu.PC->PlayerCameraManager->StartCameraFade(1.f, 0.f, 0.4f, FLinearColor::Black, false, false);
		return;
	}
	if (Phase == EPhase::Playback && Events.IsValidIndex(Current + 1))
	{
		Play(Current + 1);
		return;
	}
	if (State.Finished())
	{
		Phase = EPhase::Result;
		Duration = 1.8f;
		Message = State.Side[0].HP ? TEXT("勝利！　スライムを たおした！") : TEXT("敗北…　少し休もう");
	}
	else
	{
		Phase = EPhase::Select;
		Message = TEXT("どうする？");
		if (State.Side[0].CanUse(Rest))
		{
			Selected = 0;
		}
		else if (!State.Side[0].CanUse(Selected))
		{
			Selected = 0;
			while (Selected < 3 && !State.Side[0].CanUse(Selected)) ++Selected;
		}
	}
	Refresh();
}

void FPetEncounter::Play(int32 Index)
{
	using namespace PetBattle;
	Current = Index;
	Phase = EPhase::Playback;
	Time = 0.f;
	Duration = 0.72f;
	const PetBattle::FEvent& Event = Events[Current];
	const ESpecies Species = Event.State.Side[Event.Side].Species;
	const TCHAR* Name = Stats(Species).Name;
	switch (Event.Type)
	{
	case EEvent::Use:
		Message = FString::Printf(TEXT("%s の %s！"), Name, Move(Species, Event.Index).Name);
		Duration = 1.f;
		break;
	case EEvent::Range:
		Message = Event.State.bNear ? TEXT("間合いが 近くなった！") : TEXT("間合いが 遠くなった！");
		break;
	case EEvent::Damage:
		Message = FString::Printf(TEXT("%s に %d ダメージ！"), Name, Event.Amount);
		break;
	case EEvent::Drain:
		Message = FString::Printf(TEXT("%s の MP が %d 減った！"), Name, Event.Amount);
		break;
	case EEvent::Shaken:
		Message = FString::Printf(TEXT("%s は 動揺している！"), Name);
		break;
	case EEvent::Rest:
		Message = FString::Printf(TEXT("%s は 息をととのえる　MP +%d"), Name, Event.Amount);
		break;
	case EEvent::Faint:
		Message = FString::Printf(TEXT("%s は たおれた…"), Name);
		Duration = 1.f;
		break;
	}
	Refresh();
}
