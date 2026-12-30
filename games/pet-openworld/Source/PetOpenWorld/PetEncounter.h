#pragma once

#include "CoreMinimal.h"
#include "Input/Events.h"
#include "Input/Reply.h"
#include "PetBattle.h"

class APetBattleStage;
class APetSlime;
class FPetMenu;
class STextBlock;
class SButton;
class SProgressBar;
class UGameViewportClient;

class FPetEncounter : public TSharedFromThis<FPetEncounter>
{
public:
	FPetEncounter(FPetMenu& Owner, bool bVerify);
	void Update(float Delta);
	bool Active() const { return Phase != EPhase::Field; }
	bool KeyDown(const FKeyEvent& Event);
	void Stop();

private:
	enum class EPhase { Field, Intro, Select, Playback, Result, Fade };
	void Field(float Delta);
	void Start(APetSlime* Enemy);
	void Advance();
	void Play(int32 Index);
	void Refresh();
	void BuildPanel();
	TSharedRef<SWidget> Status(int32 Side);
	TSharedRef<SWidget> Button(int32 Index);
	FReply Click(int32 Index);
	void Verify(float Delta);
	void Capture(const FString& Name);
	void Finish(bool bSuccess, const FString& Reason);

	FPetMenu& Menu;
	TArray<TWeakObjectPtr<APetSlime>> Slimes;
	TWeakObjectPtr<APetSlime> Opponent;
	TWeakObjectPtr<APetBattleStage> Stage;
	TWeakObjectPtr<UGameViewportClient> Viewport;
	float Respawn = 0.f;
	TArray<float> VictoryDelays;
	float Cooldown = 0.f;
	bool bUnavailable = false;
	FRandomStream Random;
	EPhase Phase = EPhase::Field;
	float Time = 0.f;
	float Duration = 0.f;
	int32 Selected = 0;
	PetBattle::FState State;
	TArray<PetBattle::FEvent> Events;
	int32 Current = 0;
	FString Message;
	TSharedPtr<SWidget> Panel;
	TSharedPtr<STextBlock> Names[2], Values[2][2], Labels[4], Range, Caption;
	TSharedPtr<SProgressBar> Bars[2][2];
	TSharedPtr<SButton> Buttons[4];

	bool bVerifying;
	double Started;
	int32 Step = 0;
	float Wait = 0.f;
	int32 Turns = 0;
	FString PendingPNG, Facts;
	TWeakObjectPtr<APetSlime> Subject;
	FVector Frozen = FVector::ZeroVector;
	bool bHadHUD = false;
	bool bLossPass = false;
};
