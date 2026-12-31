#include "HoroAuto.h"
#include "HoroDirector.h"
#include "HoroStage.h"
#include "SFarewell.h"
#include "HAL/FileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonSerializer.h"
#include "Policies/CondensedJsonPrintPolicy.h"
#include "UnrealClient.h"
#include "InputCoreTypes.h"

namespace
{
    bool WriteFile(const FString& Path,const FString& Data,bool Append=false)
    {
        return FFileHelper::SaveStringToFile(Data,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM,
            &IFileManager::Get(),Append?FILEWRITE_Append:0);
    }

    float Moment(const FFarewellStep& S)
    {
        if (S.Cue==TEXT("PawPrint")) return .72f;
        if (S.Cue==TEXT("TearDrop")) return .48f;
        if (S.Cue==TEXT("HoroSnort") || S.Cue==TEXT("SmallLaugh")) return .5f;
        if (S.Cue==TEXT("YuLookBack")) return .67f;
        return .96f;
    }
}

FHoroAuto::FHoroAuto()
{
    auto* Cmd=FCommandLine::Get();
    FParse::Value(Cmd,TEXT("HoroShot="),Shot);
    Enabled=!Shot.IsEmpty() || FParse::Param(Cmd,TEXT("HoroAuto"));
    if (!Enabled) return;
    Speed=2;
    FParse::Value(Cmd,TEXT("HoroAutoSpeed="),Speed);
    FParse::Value(Cmd,TEXT("HoroAutoHold="),Hold);
    Speed=FMath::Clamp(Speed,.1f,20.f);
    Hold=FMath::Max(0.f,Hold);
    Deadline=FPlatformTime::Seconds()+180+180/Speed+Hold;
    Dir=FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()/TEXT("HoroAuto"));
    IFileManager::Get().MakeDirectory(*Dir,true);
    WriteFile(Dir/TEXT("result.txt"),TEXT("success=false\nreason=incomplete\n"));
}

void FHoroAuto::Start(AHoroDirector& D)
{
    if (!Enabled) return;
    if (Shot.IsEmpty() && !WriteFile(Dir/TEXT("transcript.jsonl"),TEXT("")))
    {
        Finish(false,TEXT("Cannot initialize transcript"));
        return;
    }
    auto Seek=[&](float Duration)
    {
        for (int N=0;N<60;++N) D.Update(Duration/60);
    };
    for (int32 I=0;I<D.Story.Steps.Num();++I)
    {
        const auto& S=D.Story.Steps[I];
        if (S.IsLine())
        {
            if (FirstLine<0) FirstLine=I;
            LastLine=I;
        }
        if (Shot.IsEmpty()) continue;
        D.Go(I);
        if (Shot==S.Id)
        {
            Seek(S.IsCue()?Moment(S)*S.Duration:S.IsWait()?S.Delay+S.Reveal+.3f:2.5f);
            if (!S.IsCue()) D.UI->Complete();
            return;
        }
        Seek(S.IsCue()?S.Duration:S.IsWait()?S.Delay+S.Reveal+1:2.5f);
        if (S.Type==TEXT("choice")) D.UI->Used.Add(S.Word);
    }
    if (!Shot.IsEmpty() || FirstLine<0) Finish(false,TEXT("Step or first line missing"));
}

void FHoroAuto::Finish(bool Success,const FString& Reason)
{
    if (Done) return;
    Done=true;
    FString Result=FString::Printf(TEXT("success=%s\nreason=%s\n"),Success?TEXT("true"):TEXT("false"),*Reason);
    WriteFile(Dir/TEXT("result.txt"),Result);
    UE_LOG(LogTemp,Display,TEXT("HORO_RESULT %s"),*Result);
    FPlatformMisc::RequestExit(false);
}

bool FHoroAuto::Busy()
{
    if (!Enabled) return false;
    if (FPlatformTime::Seconds()>Deadline) Finish(false,TEXT("Timeout"));
    if (Done) return true;
    if (Pending.IsEmpty()) return false;
    if (FScreenshotRequest::IsScreenshotRequested()) return true;
    if (IFileManager::Get().FileSize(*Pending)<=0) Finish(false,TEXT("Missing PNG: ")+Pending);
    else if (!Shot.IsEmpty()) Finish(true,Shot);
    Pending.Reset();
    return true;
}

void FHoroAuto::Capture(const FString& Name)
{
    Taken.Add(Name);
    Pending=Dir/(FPaths::MakeValidFileName(Name)+TEXT(".png"));
    if (FPaths::FileExists(Pending)) IFileManager::Get().Delete(*Pending);
    FScreenshotRequest::RequestScreenshot(Pending,true,false);
}

bool FHoroAuto::LogLine(AHoroDirector& D)
{
    const auto& S=D.Story.Steps[D.Index];
    auto Obj=MakeShared<FJsonObject>();
    Obj->SetStringField(TEXT("id"),S.Id);
    Obj->SetStringField(TEXT("speaker"),D.UI->Speaker);
    Obj->SetStringField(TEXT("text"),D.UI->Body);
    FString Out;
    auto Writer=TJsonWriterFactory<TCHAR,TCondensedJsonPrintPolicy<TCHAR>>::Create(&Out);
    FJsonSerializer::Serialize(Obj,Writer);
    UE_LOG(LogTemp,Display,TEXT("HORO_LINE index=%d id=%s speaker=%s text=%s"),Lines,*S.Id,*D.UI->Speaker,*D.UI->Body);
    ++Lines;
    return WriteFile(Dir/TEXT("transcript.jsonl"),Out+TEXT("\n"),true);
}

void FHoroAuto::Tick(AHoroDirector& D)
{
    const auto& S=D.Story.Steps[D.Index];
    auto& W=*D.UI;
    if (!Shot.IsEmpty())
    {
        if (++Frames>=8) Capture(Shot);
        return;
    }
    TGuardValue<bool> Guard(W.Injecting,true);
    const FGeometry G=W.GetCachedGeometry();
    auto Key=[&](bool Alt=false,bool Repeat=false)
    {
        FModifierKeysState Mods(false,false,false,false,Alt,false,false,false,false);
        return W.OnKeyDown(G,FKeyEvent(EKeys::Enter,Mods,0,Repeat,0,0)).IsEventHandled();
    };
    auto Click=[&](double X,double Y)
    {
        FVector2D Size=G.GetLocalSize();
        double K=FMath::Min(Size.X/1280.,Size.Y/720.);
        FVector2D Screen=G.LocalToAbsolute(Size*.5+FVector2D(X-640,Y-360)*K);
        TSet<FKey> Buttons;
        Buttons.Add(EKeys::LeftMouseButton);
        W.OnMouseButtonDown(G,FPointerEvent(0,Screen,Screen,Buttons,EKeys::LeftMouseButton,0,FModifierKeysState()));
    };
    FVector Eye=D.Stage->CameraEye();
    if (!PreviousEye.IsZero() && W.Fade<.9f &&
        (Eye.X*PreviousEye.X<0 || FVector::Dist(Eye,PreviousEye)>=60))
    {
        Finish(false,FString::Printf(TEXT("Visible camera jump %s: %s -> %s fade %.3f"),*S.Id,*PreviousEye.ToString(),*Eye.ToString(),W.Fade));
        return;
    }
    PreviousEye=Eye;
    if (Last!=D.Index)
    {
        if (Holding) { Finish(false,TEXT("Hold advanced automatically")); return; }
        Last=D.Index;
        Probed=Logged=false;
    }
    if (Rapid && S.IsLine() && !W.Full()) { Finish(false,TEXT("Rapid reveal failed: ")+S.Id); return; }
    if (S.IsLine() && W.Full() && !Logged)
    {
        if (Restarted)
        {
            bool OK=D.Index==FirstLine && W.Body==S.Text && W.Speaker==S.Speaker && W.Used.IsEmpty()
                && D.ReadyTime==0 && D.Stage->IsInitial() && W.Fade==0;
            Finish(OK,OK?TEXT("Transcript, input gates, hold and restart checked"):TEXT("Restart failed"));
            return;
        }
        if (!LogLine(D)) { Finish(false,TEXT("Transcript write failed")); return; }
        Logged=true;
        if (Rapid) { Rapid=false; Key(); return; }
    }
    if (S.IsWait() && !Probed)
    {
        Probed=true;
        Holding=S.Type==TEXT("hold");
        Key();
        Click(20,20);
        if (D.Early!=1 || W.Outside!=1) { Finish(false,TEXT("Early/outside counters: ")+S.Id); return; }
        if (Last!=D.Index || W.Ready) { Finish(false,TEXT("Early confirm: ")+S.Id); return; }
    }
    if (S.IsCue())
    {
        FString ViewName=TEXT("camera_")+D.Stage->View;
        if (D.Age>=S.Duration*.8f && !Taken.Contains(ViewName)) { Capture(ViewName); return; }
        if (D.Age>=S.Duration*Moment(S) && !Taken.Contains(S.Cue)) { Capture(S.Cue); return; }
        if (S.Cue==TEXT("TearDrop") && D.Age>=S.Duration*.86f && !Taken.Contains(TEXT("TearMark")))
        {
            Capture(TEXT("TearMark"));
            return;
        }
        if (!W.Ready || !W.Full() || S.Text.IsEmpty()) return;
    }
    if (S.IsWait() && !W.Ready)
    {
        if (S.Id==TEXT("choice_19"))
        {
            if (D.Age>=S.Delay+S.Reveal+2) { Finish(false,TEXT("choice_19 still locked after 2s")); return; }
            int32 Before=D.Early;
            Key();
            if (Last!=D.Index || D.Early!=Before+1) { Finish(false,TEXT("choice_19 early key mismatch")); return; }
        }
        FString Grey=S.Id+TEXT("_gray");
        if (!Holding && D.Age>=S.Delay*.7 && W.Reveal==0 && !Taken.Contains(Grey)) Capture(Grey);
        return;
    }
    if (S.Id==TEXT("choice_19") && W.Ready && D.Age<S.Delay+S.Reveal+1.99f)
    { Finish(false,TEXT("choice_19 accepted during rapid input before cap")); return; }
    if (!W.Full() || !W.Ready || D.Age<.94f) return;
    FString Camera=TEXT("camera_")+D.Stage->View;
    if (!Taken.Contains(Camera)) { Capture(Camera); return; }
    FString Name;
    if (D.Index==FirstLine) Name=TEXT("first_line");
    else if (D.Index==LastLine) Name=TEXT("last_line");
    else if (S.IsWait()) Name=S.Id+TEXT("_ready");
    else if (S.Type==TEXT("end")) Name=TEXT("end");
    if (!Name.IsEmpty() && !Taken.Contains(Name)) { Capture(Name); return; }
    if (Holding && FPlatformTime::Seconds()-D.ReadyTime<Hold) return;
    Holding=false;
    if (S.Type==TEXT("end")) Restarted=true;
    if (Key(true) || Last!=D.Index) { Finish(false,TEXT("Alt+Enter consumed: ")+S.Id); return; }
    Key(false,true);
    if (Last!=D.Index) { Finish(false,TEXT("Repeat advanced: ")+S.Id); return; }
    if (S.Word.IsEmpty()) Key();
    else
    {
        bool Choice=S.Type==TEXT("choice");
        int32 Slot=Choice?W.Words.IndexOfByKey(S.Word):0;
        int32 Before=W.Outside;
        Click(20,20);
        if (Last!=D.Index || W.Outside!=Before+1) { Finish(false,TEXT("Outside click mismatch: ")+S.Id); return; }
        if (Choice)
        {
            for (int I=0;I<3;++I) if (I!=Slot) Click(193+902.*I/3,559);
            if (Last!=D.Index) { Finish(false,TEXT("Inactive choice accepted: ")+S.Id); return; }
            Rapid=true;
            Click(193+902.*Slot/3,559);
            if (D.Index!=Last && D.Story.Steps[D.Index].IsLine()) Key();
        }
        else Click(499,Restarted?326:564);
    }
    if (Restarted) PreviousEye=FVector::ZeroVector;
    if (D.Index==Last) Finish(false,TEXT("Confirm ignored: ")+S.Id);
    else if (Restarted && D.Index==0 && (!D.Stage->IsInitial(1) || W.Fade!=1 || !W.Body.IsEmpty() || D.Age!=0))
        Finish(false,TEXT("Scene reset failed"));
}