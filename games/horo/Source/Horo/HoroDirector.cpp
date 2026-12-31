#include "HoroDirector.h"
#include "HoroStage.h"
#include "SFarewell.h"
#include "HoroAuto.h"
#include "Components/AudioComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Sound/SoundBase.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"

AHoroDirector::AHoroDirector()
{
    DefaultPawnClass=nullptr;
    HUDClass=nullptr;
    PrimaryActorTick.bCanEverTick=true;
    PrimaryActorTick.bStartWithTickEnabled=true;
}

void AHoroDirector::BeginPlay()
{
    Super::BeginPlay();
    UKismetSystemLibrary::ExecuteConsoleCommand(this,TEXT("DisableAllScreenMessages"));
    Test=MakeShared<FHoroAuto>();
    UI=SNew(SFarewell);
    UI->Quit=[this] { UKismetSystemLibrary::QuitGame(this,nullptr,EQuitPreference::Quit,false); };
    UI->Automated=Test->Enabled;
    UI->Confirm=[this] { Confirm(); };
    auto* PC=GetWorld()->GetFirstPlayerController();
    auto* VP=GetWorld()->GetGameViewport();
    if (!PC || !VP) { Fail(TEXT("No local viewport")); return; }
    VP->AddViewportWidgetContent(UI.ToSharedRef(),100);
    PC->bAutoManageActiveCameraTarget=false;
    PC->SetInputMode(FInputModeGameAndUI().SetWidgetToFocus(UI).SetHideCursorDuringCapture(false)
        .SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock));
    FString Error;
    if (!Story.Load(Error)) { Fail(Error); return; }
    UI->Words=Story.Words;
    Stage=GetWorld()->SpawnActor<AHoroStage>();
    if (!Stage || !Stage->Build({YuClass,DragonClass,TurtleClass,FoxClass,KnightClass}))
    {
        Fail(TEXT("Missing Horo materials or visual classes. Check create_assets.py and DefaultGame.ini"));
        return;
    }
    PC->SetViewTarget(Stage);
    auto AddTrack=[&](USoundBase* Sound, float Volume)
    {
        if (Sound)
            if (auto* Track=UGameplayStatics::CreateSound2D(this,Sound,Volume,1,0,nullptr,false,false))
                Audio.Add(Track);
    };
    AddTrack(LoadObject<USoundBase>(nullptr,TEXT("/Game/Horo/Wind.Wind")),.47f);
    if (!MusicSound.IsNull()) AddTrack(Cast<USoundBase>(MusicSound.TryLoad()),.45f);
    Running=true;
    Restart();
    Test->Start(*this);
}

void AHoroDirector::EndPlay(const EEndPlayReason::Type Reason)
{
    Running=false;
    for (const auto& Track : Audio) Track->Stop();
    if (UI)
    {
        UI->Confirm=nullptr;
        UI->Quit=nullptr;
        if (auto* VP=GetWorld()->GetGameViewport()) VP->RemoveViewportWidgetContent(UI.ToSharedRef());
        UI.Reset();
    }
    Super::EndPlay(Reason);
}

void AHoroDirector::Fail(const FString& Message)
{
    Running=false;
    UI->Error=Message;
    UI->Invalidate(EInvalidateWidgetReason::Paint);
    UE_LOG(LogTemp,Error,TEXT("HORO_ERROR %s"),*Message);
    if (Test->Enabled) Test->Finish(false,Message);
}

void AHoroDirector::Restart()
{
    Stage->ResetScene();
    UI->Used.Reset();
    for (const auto& Track : Audio) { Track->Stop(); Track->Play(); }
    Go(0);
}

void AHoroDirector::Go(int32 Next)
{
    Index=Next;
    Age=0;
    ReadyTime=ShownTime=0;
    Early=0;
    LastPress=-10;
    const auto& S=Story.Steps[Index];
    UI->Show(S);
    UI->Ready=S.IsLine();
    GetWorld()->GetFirstPlayerController()->SetShowMouseCursor(!S.Word.IsEmpty());
    Stage->BeginStep(S);
    UI->Fade=Stage->Fade;
}

void AHoroDirector::Update(float Delta)
{
    const auto& S=Story.Steps[Index];
    Age+=Delta;
    Stage->Advance(Delta,Age);
    UI->Fade=Stage->Fade;
    if (S.IsWait() || S.Type==TEXT("end"))
    {
        float T=S.IsWait() ? (Age-S.Delay)/S.Reveal : Age/.95f;
        UI->Reveal=FMath::SmoothStep(0.f,1.f,T);
        // 台詞送りの連打のまま言葉を決めてしまわないよう、少し手が止まってから受け付ける。
        const float Quiet=S.Type==TEXT("hold")?1.f:.6f;
        if (T>=0 && ShownTime==0) ShownTime=FPlatformTime::Seconds();
        float EndOfReveal=S.IsWait()?S.Delay+S.Reveal:.95f;
        UI->Flash=FMath::Max(0.f,UI->Flash-Delta*4);
        float QuietFrom=S.IsWait()?LastPress:FMath::Max(LastPress,EndOfReveal);
        if (!UI->Ready && Age>=EndOfReveal && (Age-QuietFrom>=Quiet || Age>=EndOfReveal+2))
        {
            UI->Flash=1;
            ReadyTime=FPlatformTime::Seconds();
            UI->Ready=true;
        }
    }
    else if (!S.IsCue() || Age>=S.Duration)
    {
        UI->Ready=true;
        UI->Type(Delta*(Test->Enabled?8:1));
    }
}

void AHoroDirector::Tick(float Delta)
{
    Super::Tick(Delta);
    if (!Running || Test->Busy()) return;
    if (!Test->Shot.IsEmpty()) { Test->Tick(*this); return; }
    const auto& S=Story.Steps[Index];
    if (S.IsCue() && Age>=S.Duration && S.Text.IsEmpty())
        Go(Index+1);
    Update(Test->Enabled?FMath::Min(Delta*Test->Speed,.12f):Delta);
    if (Test->Enabled) Test->Tick(*this);
}

void AHoroDirector::Confirm()
{
    if (!Running) return;
    const auto& S=Story.Steps[Index];
    if (!UI->Ready)
    {
        if (!S.Word.IsEmpty()) { LastPress=Age; ++Early; }
        return;
    }
    if (!UI->Full()) { UI->Complete(); return; }
    if (S.Type==TEXT("end")) { Restart(); return; }
    if (S.IsCue() && S.Text.IsEmpty()) return;
    if (S.IsWait())
    {
        Record(S);
        if (S.Type==TEXT("choice")) UI->Used.Add(S.Word);
    }
    Go(Index+1);
}

void AHoroDirector::Record(const FFarewellStep& S)
{
    double Now=FPlatformTime::Seconds();
    FString Date=FDateTime::UtcNow().ToIso8601();
    UE_LOG(LogTemp,Display,TEXT("HORO_WAIT id=%s datetime=%s word=%s seconds_since_shown=%.3f seconds_since_ready=%.3f early_presses=%d outside_clicks=%d"),
        *S.Id,*Date,*S.Word,Now-ShownTime,Now-ReadyTime,Early,UI->Outside);
    if (Test->Enabled) return;
    FString Dir=FPaths::ProjectSavedDir()/TEXT("Playtest");
    IFileManager::Get().MakeDirectory(*Dir,true);
    FString Path=Dir/TEXT("farewell_waits.csv");
    FString Header=TEXT("datetime,id,word,seconds_since_shown,seconds_since_ready,early_presses,outside_clicks\n");
    FString Previous;
    if (FPaths::FileExists(Path))
    {
        if (!FFileHelper::LoadFileToString(Previous,*Path)) { UE_LOG(LogTemp,Warning,TEXT("Cannot read %s"),*Path); return; }
        if (!Previous.IsEmpty() && !Previous.StartsWith(Header.TrimEnd()))
        {
            FString Backup=Dir/(TEXT("farewell_waits_old_")+FDateTime::UtcNow().ToString(TEXT("%Y%m%d_%H%M%S_%s"))+TEXT(".csv"));
            if (!IFileManager::Get().Move(*Backup,*Path,false)) { UE_LOG(LogTemp,Warning,TEXT("Cannot archive %s"),*Path); return; }
            Previous.Reset();
        }
    }
    FString Row=Previous.IsEmpty()?Header:FString();
    auto Escape=[](const FString& Value) { return Value.Replace(TEXT("\""),TEXT("\"\"")); };
    Row+=FString::Printf(TEXT("%s,\"%s\",\"%s\",%.3f,%.3f,%d,%d\n"),*Date,*Escape(S.Id),*Escape(S.Word),Now-ShownTime,Now-ReadyTime,Early,UI->Outside);
    if (!FFileHelper::SaveStringToFile(Row,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
        &IFileManager::Get(),FILEWRITE_Append))
        UE_LOG(LogTemp,Warning,TEXT("Cannot append %s"),*Path);
}