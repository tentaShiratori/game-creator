#include "PetEncounter.h"

#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Notifications/SProgressBar.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"

namespace
{
	const FLinearColor BattleInk(0.009f, 0.022f, 0.052f, 0.93f);
	const FLinearColor BattleGold(1.f, 0.78f, 0.28f);

	TSharedRef<SBorder> BattleCard()
	{
		return SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
			.BorderBackgroundColor(BattleInk).Padding(FMargin(16, 9));
	}
}

TSharedRef<SWidget> FPetEncounter::Status(int32 Side)
{
	auto Card = BattleCard();
	auto Stack = SNew(SVerticalBox);
	Stack->AddSlot().AutoHeight()
	[
		SAssignNew(Names[Side], STextBlock)
		.Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 18))
	];
	for (int32 I = 0; I < 2; ++I)
	{
		Stack->AddSlot().AutoHeight().Padding(0, 2)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().VAlign(VAlign_Center)
			[
				SNew(SBox).HeightOverride(12)
				[
					SAssignNew(Bars[Side][I], SProgressBar)
					.FillImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
				]
			]
			+ SHorizontalBox::Slot().AutoWidth().Padding(10, 0)
			[
				SNew(SBox).WidthOverride(106)
				[
					SAssignNew(Values[Side][I], STextBlock)
					.Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 14))
					.ColorAndOpacity(FLinearColor::White)
				]
			]
		];
	}
	Card->SetContent(Stack);
	return Card;
}

TSharedRef<SWidget> FPetEncounter::Button(int32 Index)
{
	const FSlateBrush& White = *FCoreStyle::Get().GetBrush("WhiteBrush");
	static const FButtonStyle Style = FButtonStyle().SetNormal(White).SetHovered(White).SetPressed(White).SetDisabled(White);
	return SNew(SBox).HeightOverride(46)
	[
		SAssignNew(Buttons[Index], SButton)
		.ButtonStyle(&Style)
		.IsFocusable(false)
		.HAlign(HAlign_Center).VAlign(VAlign_Center)
		.OnHovered_Lambda([Weak = AsWeak(), Index]()
		{
			if (auto Self = Weak.Pin())
			{
				if (Self->Phase == EPhase::Select && Self->State.Side[0].CanUse(Index))
				{
					Self->Selected = Index;
					Self->Refresh();
				}
			}
		})
		.OnClicked(AsShared(), &FPetEncounter::Click, Index)
		[
			SAssignNew(Labels[Index], STextBlock)
			.Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 16))
			.ColorAndOpacity(FLinearColor::White)
		]
	];
}

void FPetEncounter::BuildPanel()
{
	auto Commands = BattleCard();
	Commands->SetContent(
		SNew(SVerticalBox)
		+ SVerticalBox::Slot().AutoHeight().Padding(0, 0, 0, 6)
		[
			SNew(SButton).IsFocusable(false).HAlign(HAlign_Center)
			.ButtonStyle(&FCoreStyle::Get().GetWidgetStyle<FButtonStyle>("NoBorder"))
			.OnClicked(AsShared(), &FPetEncounter::Click, int32(INDEX_NONE))
			[
				SAssignNew(Caption, STextBlock)
				.Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 20))
				.ColorAndOpacity(FLinearColor::White)
			]
		]
		+ SVerticalBox::Slot().AutoHeight()
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().Padding(2)[ Button(0) ]
			+ SHorizontalBox::Slot().Padding(2)[ Button(1) ]
		]
		+ SVerticalBox::Slot().AutoHeight()
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot().Padding(2)[ Button(2) ]
			+ SHorizontalBox::Slot().Padding(2)[ Button(3) ]
		]);
	auto Badge = BattleCard();
	Badge->SetContent(SAssignNew(Range, STextBlock)
		.Font(FCoreStyle::GetDefaultFontStyle(TEXT("Bold"), 18)).ColorAndOpacity(BattleGold));
	Panel = SNew(SVerticalBox)
		+ SVerticalBox::Slot().AutoHeight().Padding(24, 18)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()[ Status(0) ]
			+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Top).Padding(16, 0)[ Badge ]
			+ SHorizontalBox::Slot()[ Status(1) ]
		]
		+ SVerticalBox::Slot().VAlign(VAlign_Bottom).HAlign(HAlign_Center).Padding(12)
		[
			SNew(SBox).WidthOverride(860)[ Commands ]
		];
}

void FPetEncounter::Refresh()
{
	const bool bChoosing = Phase == EPhase::Select;
	const auto& View = Phase == EPhase::Playback ? Events[Current].State : State;
	Caption->SetText(FText::FromString(bChoosing ? Message : Message + TEXT("   ▼")));
	Range->SetText(FText::FromString(View.bNear ? TEXT("間合い　近い") : TEXT("間合い　遠い")));
	for (int32 Side = 0; Side < 2; ++Side)
	{
		const auto& Fighter = View.Side[Side];
		const auto& Max = PetBattle::Stats(Fighter.Species);
		Names[Side]->SetText(FText::FromString(FString(Max.Name) + (Fighter.Shaken() ? TEXT("　動揺") : TEXT(""))));
		Names[Side]->SetColorAndOpacity(Fighter.Shaken() ? BattleGold : FLinearColor::White);
		for (int32 I = 0; I < 2; ++I)
		{
			const int32 Value = I ? Fighter.MP : Fighter.HP;
			const int32 Limit = I ? Max.M : Max.H;
			const float Fraction = float(Value) / Limit;
			Bars[Side][I]->SetPercent(Fraction);
			const FLinearColor Fill = I ? FLinearColor(0.04f, 0.32f, 1.f)
				: Fraction <= 0.2f ? FLinearColor(1.f, 0.04f, 0.03f)
				: Fraction <= 0.5f ? FLinearColor(1.f, 0.75f, 0.02f)
				: FLinearColor(0.04f, 0.85f, 0.16f);
			Bars[Side][I]->SetFillColorAndOpacity(FSlateColor(Fill));
			Values[Side][I]->SetText(FText::FromString(FString::Printf(TEXT("%s %d / %d"), I ? TEXT("MP") : TEXT("HP"), Value, Limit)));
		}
	}
	const auto& Pet = View.Side[0];
	const bool bRest = Pet.CanUse(PetBattle::Rest);
	for (int32 I = 0; I < 4; ++I)
	{
		const auto& Skill = PetBattle::Move(Pet.Species, I);
		const bool bEnabled = bChoosing && (bRest ? I == 0 : Pet.CanUse(I));
		Buttons[I]->SetEnabled(bEnabled);
		const bool bSelected = bEnabled && I == Selected;
		Labels[I]->SetColorAndOpacity(bSelected ? BattleInk : FLinearColor::White);
		Buttons[I]->SetBorderBackgroundColor(bSelected ? BattleGold
			: FLinearColor(0.065f, 0.14f, 0.23f));
		FString Label = FString::Printf(TEXT("%d  %s　%s  MP %d　%s"), I + 1, Skill.Name,
			Skill.bNear ? TEXT("近") : TEXT("遠"), Skill.Cost, PetBattle::HasAdvantage(Skill, View.bNear) ? TEXT("有利") : TEXT("不利"));
		if (bRest && I == 0) Label = TEXT("1  息をととのえる　MP 40% 回復");
		Labels[I]->SetText(FText::FromString(Label));
	}
}

FReply FPetEncounter::Click(int32 Index)
{
	if (Phase == EPhase::Select && Index >= 0)
	{
		if (Index == 0 && State.Side[0].CanUse(PetBattle::Rest)) Index = PetBattle::Rest;
		if (State.Side[0].CanUse(Index))
		{
			const int32 Enemy = PetBattle::Choose(State, 1, Random);
			Events = PetBattle::Turn(State, Index, Enemy, Random);
			if (!Events.IsEmpty()) Play(0);
		}
	}
	else if (Active() && Phase != EPhase::Fade && Phase != EPhase::Select)
	{
		Time = Duration;
	}
	return FReply::Handled();
}

bool FPetEncounter::KeyDown(const FKeyEvent& Event)
{
	if (Event.IsControlDown() || Event.IsAltDown() || Event.IsCommandDown()) return false;
	const FKey Key = Event.GetKey();
	if (Key == EKeys::Tab || Event.IsRepeat()) return true;
	const bool bHorizontal = Key == EKeys::Left || Key == EKeys::Right || Key == EKeys::A || Key == EKeys::D;
	const bool bVertical = Key == EKeys::Up || Key == EKeys::Down || Key == EKeys::W || Key == EKeys::S;
	if (Phase == EPhase::Select && (bHorizontal || bVertical))
	{
		// Try the other cell on this axis, then the diagonal if that cell is disabled.
		for (int32 Mask : {bHorizontal ? 1 : 2, 3, bHorizontal ? 2 : 1})
		{
			if (State.Side[0].CanUse(Selected ^ Mask))
			{
				Selected ^= Mask;
				Refresh();
				break;
			}
		}
		return true;
	}
	const FKey Numbers[] = {EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four};
	for (int32 I = 0; I < 4; ++I)
	{
		if (Key == Numbers[I])
		{
			Click(I);
			return true;
		}
	}
	if (Key == EKeys::Enter || Key == EKeys::SpaceBar || bHorizontal || bVertical)
	{
		Click(Selected);
		return true;
	}
	return false;
}
