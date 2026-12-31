#pragma once

#include "CoreMinimal.h"
#include "Framework/Application/IInputProcessor.h"
#include "Input/Reply.h"

class APetEvolutionStage;
class FPetEncounter;
class APetFollower;
class APlayerController;

enum class EPetMenuAction : uint8 { Evolve, Devolve, Quit };

class FPetMenu : public IInputProcessor, public TSharedFromThis<FPetMenu>
{
public:
	FPetMenu(APlayerController* Controller, APetFollower* Follower);
	void EnableBattles(bool bVerify);
	void Shutdown();
	void Update(float Delta);
	virtual void Tick(float, FSlateApplication&, TSharedRef<ICursor>) override {}
	virtual bool HandleKeyDownEvent(FSlateApplication& App, const FKeyEvent& Event) override;
	FReply Click(EPetMenuAction Action);
	bool IsOpen() const { return Panel.IsValid(); }
	bool IsPlaying() const { return bPlaying; }
	float Elapsed() const { return Time; }
	bool Offers(EPetMenuAction Action) const { return IsOpen() && Actions.Contains(Action); }

private:
	friend class FPetEncounter;
	TSharedPtr<FPetEncounter> Battle;
	bool Lock(bool bBattle = false);
	void Open();
	void RemovePanel();
	void Resume();
	TSharedRef<SWidget> Button(int32 Index);

	TWeakObjectPtr<APlayerController> PC;
	TWeakObjectPtr<APetFollower> Pet;
	TWeakObjectPtr<APetEvolutionStage> Stage;
	TSharedPtr<SWidget> Panel;
	TArray<EPetMenuAction> Actions;
	int32 Selected = 0;
	bool bPlaying = false;
	bool bLocked = false;
	bool bCursor = false;
	float Time = 0.f;
};
