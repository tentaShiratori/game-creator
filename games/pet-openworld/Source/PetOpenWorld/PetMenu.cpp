#include "PetMenu.h"
#include "PetEncounter.h"

#include "PetEvolutionStage.h"
#include "PetFollower.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SViewport.h"
#include "Widgets/Text/STextBlock.h"

FPetMenu::FPetMenu(APlayerController* Controller, APetFollower* Follower)
	: PC(Controller), Pet(Follower)
{
}

void FPetMenu::EnableBattles(bool bVerify)
{
	Battle = MakeShared<FPetEncounter>(*this, bVerify);
}

bool FPetMenu::HandleKeyDownEvent(FSlateApplication& App, const FKeyEvent& Event)
{
	if (!PC.IsValid() || !PC->GetWorld()->GetGameViewport())
	{
		return false;
	}
	// In PIE the editor shares this Slate application with the game.
	if ((!bLocked || (Battle && Battle->Active())) && PC->GetWorld()->WorldType == EWorldType::PIE)
	{
		const TSharedPtr<SViewport> Viewport = PC->GetWorld()->GetGameViewport()->GetGameViewportWidget();
		if (!Viewport || (!Viewport->HasKeyboardFocus() && !Viewport->HasFocusedDescendants()))
		{
			return false;
		}
	}
	const FKey Key = Event.GetKey();
	if (Battle && Battle->Active())
	{
		return Battle->KeyDown(Event);
	}
	if (Key == EKeys::Tab && !Event.IsAltDown() && !Event.IsControlDown())
	{
		if (!Event.IsRepeat() && !bPlaying)
		{
			if (IsOpen())
			{
				Resume();
			}
			else if (Pet.IsValid() && !UGameplayStatics::IsGamePaused(PC.Get()))
			{
				Open();
			}
		}
		return true;
	}
	if (IsOpen() && (Key == EKeys::Up || Key == EKeys::Down))
	{
		Selected = (Selected + (Key == EKeys::Down ? 1 : Actions.Num() - 1)) % Actions.Num();
		return true;
	}
	if (IsOpen() && Key == EKeys::Enter)
	{
		if (!Event.IsRepeat())
		{
			Click(Actions[Selected]);
		}
		return true;
	}
	return false;
}

TSharedRef<SWidget> FPetMenu::Button(int32 Index)
{
	const EPetMenuAction Action = Actions[Index];
	const TCHAR* Text = Action == EPetMenuAction::Evolve ? TEXT("進化")
		: Action == EPetMenuAction::Devolve ? TEXT("退化") : TEXT("デスクトップに戻る");
	TSharedRef<STextBlock> Caption = SNew(STextBlock)
		.Text(FText::FromString(Text))
		.Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 23))
		.ColorAndOpacity(FLinearColor::White);
	return SNew(SBox).HeightOverride(68.f)
	[
		SNew(SButton)
		.IsFocusable(false)
		.HAlign(HAlign_Center)
		.VAlign(VAlign_Center)
		.ButtonColorAndOpacity_Lambda([Weak = AsWeak(), Index]()
		{
			const TSharedPtr<FPetMenu> Menu = Weak.Pin();
			return FSlateColor(Menu && Menu->Selected == Index
				? FLinearColor(0.015f, 0.52f, 0.78f) : FLinearColor(0.09f, 0.15f, 0.26f));
		})
		.OnHovered_Lambda([Weak = AsWeak(), Index]()
		{
			if (const TSharedPtr<FPetMenu> Menu = Weak.Pin())
			{
				Menu->Selected = Index;
			}
		})
		.OnClicked(AsShared(), &FPetMenu::Click, Action)
		[ Caption ]
	];
}

bool FPetMenu::Lock(bool bBattle)
{
	if (!UGameplayStatics::SetGamePaused(PC.Get(), true))
	{
		return false;
	}
	bLocked = true;
	bCursor = PC->bShowMouseCursor;
	PC->SetIgnoreMoveInput(true);
	PC->SetIgnoreLookInput(true);
	PC->FlushPressedKeys();
	PC->bShowMouseCursor = true;
	FInputModeUIOnly Mode;
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	if (bBattle && PC->GetWorld()->WorldType == EWorldType::PIE)
	{
		const TSharedPtr<SViewport> Viewport = PC->GetWorld()->GetGameViewport()->GetGameViewportWidget();
		if (Viewport && (Viewport->HasKeyboardFocus() || Viewport->HasFocusedDescendants()))
		{
			Mode.SetWidgetToFocus(Viewport);
		}
	}
	PC->SetInputMode(Mode);
	return true;
}

void FPetMenu::Open()
{
	if (!Lock()) return;
	Selected = 0;
	Actions.Reset();
	if (Pet->CanEvolve())
	{
		Actions.Add(EPetMenuAction::Evolve);
	}
	if (Pet->CanDevolve())
	{
		Actions.Add(EPetMenuAction::Devolve);
	}
	Actions.Add(EPetMenuAction::Quit);
	const TSharedRef<SVerticalBox> Buttons = SNew(SVerticalBox);
	for (int32 Index = 0; Index < Actions.Num(); ++Index)
	{
		Buttons->AddSlot().AutoHeight().Padding(0, Index ? 14 : 0, 0, 0)[ Button(Index) ];
	}
	const FSlateBrush* White = FCoreStyle::Get().GetBrush("WhiteBrush");
	Panel = SNew(SBorder)
		.BorderImage(White)
		.BorderBackgroundColor(FLinearColor(0.003f, 0.008f, 0.025f, 0.68f))
		.HAlign(HAlign_Center)
		.VAlign(VAlign_Center)
		[
			SNew(SBox).WidthOverride(440.f)
			[
				SNew(SBorder)
				.BorderImage(White)
				.BorderBackgroundColor(FLinearColor(0.04f, 0.63f, 0.9f))
				.Padding(2.f)
				[
					SNew(SBorder)
					.BorderImage(White)
					.BorderBackgroundColor(FLinearColor(0.012f, 0.026f, 0.065f))
					.Padding(24.f)
					[
						Buttons
					]
				]
			]
		];
	PC->GetWorld()->GetGameViewport()->AddViewportWidgetContent(Panel.ToSharedRef(), 1000);
}

void FPetMenu::RemovePanel()
{
	if (Panel && PC.IsValid() && PC->GetWorld()->GetGameViewport())
	{
		PC->GetWorld()->GetGameViewport()->RemoveViewportWidgetContent(Panel.ToSharedRef());
	}
	Panel.Reset();
}

void FPetMenu::Resume()
{
	RemovePanel();
	bPlaying = false;
	if (bLocked && PC.IsValid())
	{
		PC->bShowMouseCursor = bCursor;
		PC->SetInputMode(FInputModeGameOnly());
		PC->FlushPressedKeys();
		PC->SetIgnoreMoveInput(false);
		PC->SetIgnoreLookInput(false);
		UGameplayStatics::SetGamePaused(PC.Get(), false);
	}
	bLocked = false;
}

FReply FPetMenu::Click(EPetMenuAction Action)
{
	if (Action == EPetMenuAction::Quit)
	{
		UKismetSystemLibrary::QuitGame(PC.Get(), PC.Get(), EQuitPreference::Quit, false);
	}
	else if (Offers(Action) && PC.IsValid() && Pet.IsValid())
	{
		const int32 Step = Action == EPetMenuAction::Evolve ? 1 : -1;
		const EPetForm Target = static_cast<EPetForm>(static_cast<int32>(Pet->GetForm()) + Step);
		RemovePanel();
		PC->bShowMouseCursor = false;
		Stage = PC->GetWorld()->SpawnActor<APetEvolutionStage>(FVector(0, 0, 55000), FRotator::ZeroRotator);
		if (Stage.IsValid() && Stage->Start(PC.Get(), Pet.Get(), Target))
		{
			Time = 0.f;
			bPlaying = true;
		}
		else
		{
			Shutdown();
		}
	}
	return FReply::Handled();
}

void FPetMenu::Update(float Delta)
{
	if (Battle) Battle->Update(Delta);
	if (!bPlaying)
	{
		return;
	}
	Time += Delta;
	if (Stage.IsValid() && Time < 7.35f)
	{
		Stage->Advance(Time);
		return;
	}
	const bool bFinished = Stage.IsValid();
	if (bFinished && Pet.IsValid())
	{
		Pet->ReturnBesideTarget();
	}
	Shutdown();
	if (bFinished && PC.IsValid() && PC->PlayerCameraManager)
	{
		PC->PlayerCameraManager->StartCameraFade(1.f, 0.f, 0.4f, FLinearColor::Black, false, false);
	}
}

void FPetMenu::Shutdown()
{
	if (Battle && Battle->Active()) Battle->Stop();
	if (Stage.IsValid())
	{
		Stage->Destroy();
	}
	Stage.Reset();
	Resume();
}
