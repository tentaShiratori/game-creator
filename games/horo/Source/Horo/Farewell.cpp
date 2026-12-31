#include "Farewell.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

bool FFarewell::Load(FString& Error)
{
    Error = TEXT("farewell.json : ファイルを読めません");
    FString Source;
    if (!FFileHelper::LoadFileToString(Source, *(FPaths::ProjectContentDir() / TEXT("Story/farewell.json"))))
        return false;
    auto Reader = TJsonReaderFactory<>::Create(Source);
    TSharedPtr<FJsonObject> Root;
    if (Source.Contains(TEXT("\uFFFD")) || !FJsonSerializer::Deserialize(Reader, Root) || !Root)
    {
        Error = TEXT("farewell.json : UTF-8 / JSON ") + Reader->GetErrorMessage();
        return false;
    }

    Error = TEXT("farewell.json : words / steps が不正です");
    const TArray<TSharedPtr<FJsonValue>> *Options, *Rows;
    if (!Root->TryGetArrayField(TEXT("words"), Options) || Options->Num() != 3 ||
        !Root->TryGetArrayField(TEXT("steps"), Rows) || Rows->IsEmpty()) return false;
    for (const auto& V : *Options)
    {
        FString W;
        if (V->Type != EJson::String || !V->TryGetString(W) || W.IsEmpty() || Words.Contains(W)) return false;
        Words.Add(W);
    }
    const TArray<FString> Cameras = {TEXT("wide"), TEXT("two"), TEXT("horo"), TEXT("hands"), TEXT("bond"), TEXT("rift")};
    const TArray<FString> Cues = {
        TEXT("SceneStart"), TEXT("FriendsGather"), TEXT("TakeHands"), TEXT("OpenRift"),
        TEXT("HoroSnort"), TEXT("SmallLaugh"), TEXT("PawPrint"), TEXT("LetGo"),
        TEXT("YuWalkToRift"), TEXT("YuLookBack"), TEXT("HoroStandProud"), TEXT("YuEnterRift"),
        TEXT("CloseRift"), TEXT("TearDrop"), TEXT("FriendsSitBeside"), TEXT("FadeOut")
    };
    TSet<FString> Ids;
    for (const auto& V : *Rows)
    {
        Error = FString::Printf(TEXT("farewell.json : steps[%d] の項目または値が不正です"), Steps.Num());
        const TSharedPtr<FJsonObject>* Obj;
        if (!V->TryGetObject(Obj)) return false;
        const auto& O = **Obj;
        FFarewellStep& S = Steps.AddDefaulted_GetRef();
        auto Read = [&](const TCHAR* Key, FString& Out)
        {
            return O.HasTypedField<EJson::String>(Key) && O.TryGetStringField(Key, Out) && !Out.IsEmpty();
        };
        auto Number = [&](const TCHAR* Key, float& Out)
        {
            return O.HasTypedField<EJson::Number>(Key) && O.TryGetNumberField(Key, Out) && FMath::IsFinite(Out) && Out >= 0;
        };
        if (!Read(TEXT("id"), S.Id) || Ids.Contains(S.Id) || !Read(TEXT("type"), S.Type)) return false;
        Ids.Add(S.Id);
        if (O.HasField(TEXT("camera")) && (!Read(TEXT("camera"), S.Camera) || !Cameras.Contains(S.Camera))) return false;
        if (O.HasField(TEXT("ember")) && (!Number(TEXT("ember"), S.Ember) || S.Ember > 1)) return false;
        if ((S.IsCue() || O.HasField(TEXT("cue"))) && (!Read(TEXT("cue"), S.Cue) || !Cues.Contains(S.Cue))) return false;
        if (S.IsLine())
        {
            if (!Read(TEXT("speaker"), S.Speaker) || !Read(TEXT("text"), S.Text)) return false;
        }
        else if (S.IsCue())
        {
            if (!Number(TEXT("duration"), S.Duration) || S.Duration <= 0) return false;
            bool Show = false;
            if (O.HasField(TEXT("showNarration")) &&
                (!O.HasTypedField<EJson::Boolean>(TEXT("showNarration")) || !O.TryGetBoolField(TEXT("showNarration"), Show)))
                return false;
            if (Show)
            {
                if (!Read(TEXT("narration"), S.Text)) return false;
                if (S.Text.StartsWith(TEXT("（")) && S.Text.EndsWith(TEXT("）")))
                    S.Text = S.Text.Mid(1, S.Text.Len()-2);
            }
        }
        else if (S.IsWait())
        {
            if (!Read(TEXT("word"), S.Word) || (S.Type == TEXT("choice") && !Words.Contains(S.Word)) ||
                !Number(TEXT("revealDelay"), S.Delay) || !Number(TEXT("revealDuration"), S.Reveal) || S.Reveal <= 0)
                return false;
        }
        else if (S.Type != TEXT("end") || Steps.Num() != Rows->Num() || !Read(TEXT("label"), S.Word)) return false;
    }
    if (Steps.Last().Type != TEXT("end")) return false;
    Error.Reset();
    return true;
}