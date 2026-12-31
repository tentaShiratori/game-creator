#include "SFarewell.h"
#include "Fonts/CompositeFont.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/SlateRenderer.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Misc/Paths.h"
#include "InputCoreTypes.h"

void SFarewell::Construct(const FArguments&)
{
    Font = MakeShared<FStandaloneCompositeFont>(FName(TEXT("Regular")),
        FPaths::ProjectContentDir() / TEXT("UI/Fonts/KosugiMaru-Regular.ttf"),
        EFontHinting::Default, EFontLoadingPolicy::LazyLoad);
    ForceVolatile(true);
}

void SFarewell::Show(const FFarewellStep& Step)
{
    Page = Step;
    SetCursor(TOptional<EMouseCursor::Type>(Step.Word.IsEmpty()?EMouseCursor::None:EMouseCursor::Default));
    Speaker = Step.Speaker;
    Body.Reset();
    Pause = Reveal = 0;
    Ready = false;
    Outside=0;
    Flash=0;
    Invalidate(EInvalidateWidgetReason::Paint);
}

void SFarewell::Type(float Delta)
{
    Pause -= Delta;
    while (!Full() && Pause <= 0)
    {
        const TCHAR C = Page.Text[Body.Len()];
        Body.AppendChar(C);
        Pause += 1.f/30;
        if (FCString::Strchr(TEXT("…、。！？"), C)) Pause += .115f;
    }
}

FReply SFarewell::OnKeyDown(const FGeometry&, const FKeyEvent& E)
{
    if (E.GetKey() == EKeys::Escape)
    {
        if (Quit) Quit();
        return FReply::Handled();
    }
    if (E.GetKey() != EKeys::Enter && E.GetKey() != EKeys::SpaceBar) return FReply::Unhandled();
    if (E.IsAltDown() || E.IsControlDown() || E.IsShiftDown() || E.IsCommandDown()) return FReply::Unhandled();
    if ((!Automated || Injecting) && !E.IsRepeat() && Confirm) Confirm();
    return FReply::Handled();
}

FSlateRect SFarewell::Region(int32 Index) const
{
    if (Page.Type==TEXT("choice"))
        return FSlateRect(189+902.f*Index/3,555,189+902.f*(Index+1)/3,644);
    float Y=Page.Type==TEXT("end")?362:600;
    return FSlateRect(495,Y-40,785,Y+40);
}

FReply SFarewell::OnMouseButtonDown(const FGeometry& G, const FPointerEvent& E)
{
    if ((!Automated || Injecting) && E.GetEffectingButton()==EKeys::LeftMouseButton && Confirm)
    {
        FVector2D Size=G.GetLocalSize();
        double Scale=FMath::Min(Size.X/1280.,Size.Y/720.);
        if (Scale<=0) return FReply::Handled();
        FVector2D Local=G.AbsoluteToLocal(E.GetScreenSpacePosition());
        FVector2D Point=(Local-Size*.5)/Scale+FVector2D(640,360);
        int32 Active=Page.Type==TEXT("choice")?Words.IndexOfByKey(Page.Word):0;
        if (Page.Word.IsEmpty() || Region(Active).ContainsPoint(Point)) Confirm();
        else ++Outside;
    }
    return FReply::Handled().SetUserFocus(AsShared());
}

int32 SFarewell::OnPaint(const FPaintArgs&, const FGeometry& G, const FSlateRect&,
    FSlateWindowElementList& List, int32 Layer, const FWidgetStyle&, bool) const
{
    using C = FLinearColor;
    const FVector2D Size = G.GetLocalSize();
    const float K = FMath::Min(Size.X/1280., Size.Y/720.);
    if (K <= 0) return Layer;
    const FVector2f Origin((Size.X-1280*K)/2, (Size.Y-720*K)/2);
    auto Geo = [&](float X,float Y,float W,float H)
    {
        return G.ToPaintGeometry(FVector2f(W,H), FSlateLayoutTransform(K, Origin + FVector2f(X,Y)*K));
    };
    auto Box = [&](float X,float Y,float W,float H,C Tint)
    {
        FSlateDrawElement::MakeBox(List, ++Layer, Geo(X,Y,W,H), FCoreStyle::Get().GetBrush("WhiteBrush"),
            ESlateDrawEffect::None, Tint);
    };
    auto Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
    auto Write = [&](const FString& Str,float X,float Y,float Pt,C Tint,bool Center=false)
    {
        FSlateFontInfo Info(Font, Pt);
        const FVector2D Extent = Measure->Measure(FStringView(Str), Info);
        if (Center) X -= Extent.X*.5;
        FSlateDrawElement::MakeText(List, ++Layer, Geo(X,Y,Extent.X,Extent.Y), Str, Info, ESlateDrawEffect::None, Tint);
    };
    const C Ink(.012,.021,.039,.81), Warm(1,.66,.38), Paper(.94,.93,.88);
    if (Fade > 0 || !Error.IsEmpty())
        FSlateDrawElement::MakeBox(List, ++Layer,G.ToPaintGeometry(),FCoreStyle::Get().GetBrush("WhiteBrush"),
            ESlateDrawEffect::None,C(0,0,0,Error.IsEmpty()?Fade:1));
    if (!Error.IsEmpty())
    {
        Write(Error.Left(64), 640,330,13,Paper,true);
        return Layer;
    }
    if (!Body.IsEmpty())
    {
        Box(106,518,1068,177,Ink);
        if (!Speaker.IsEmpty())
        {
            Box(151,552,22,1,Warm);
            Write(Speaker,187,538,15,Warm);
        }
        int32 Start = 0;
        float Y = Speaker.IsEmpty() ? 562 : 574;
        while (Start < Body.Len())
        {
            int32 Stop = FMath::Min(Start+34, Page.Text.Len());
            if (Stop < Page.Text.Len())
            {
                for (int32 I=Stop-1; I>=Stop-10; --I)
                {
                    if (FCString::Strchr(TEXT("、。！？…"), Page.Text[I]))
                    {
                        Stop=I+1;
                        break;
                    }
                }
            }
            while (Stop < Page.Text.Len() && FCString::Strchr(TEXT("、。！？…」』）"), Page.Text[Stop])) ++Stop;
            Write(Body.Mid(Start,Stop-Start),151,Y,18,Speaker.IsEmpty()?C(.69,.73,.76):Paper);
            Start = Stop;
            Y += 34;
        }
        if (Full() && Ready)
            for (int32 I=0; I<5; ++I) Box(1120+I,660+I,10-2*I,1,Warm);
    }
    if (Page.Type == TEXT("choice"))
    {
        const auto First=Region(0), Last=Region(2);
        Box(First.Left,First.Top,Last.Right-First.Left,First.Bottom-First.Top,Ink);
        for (int32 I=0; I<Words.Num(); ++I)
        {
            bool Active = Words[I] == Page.Word;
            C Tint = Used.Contains(Words[I]) ? C(.27,.29,.32,.5) : C(.42,.44,.47);
            if (Active) Tint = Ready?C(1,.41+.17*Flash,.12):FMath::Lerp(Tint,C(.52,.28,.14),Reveal);
            const auto Area=Region(I);
            Write(Words[I],(Area.Left+Area.Right)*.5,Area.Top+26,20,Tint,true);
        }
    }
    else if (!Page.Word.IsEmpty())
    {
        const auto Area=Region(0);
        Box(Area.Left,Area.Top,Area.Right-Area.Left,Area.Bottom-Area.Top,C(.018,.023,.033,.79*Reveal));
        Write(Page.Word,640,Area.Top+21,20,Ready?C(1,.84+.15*Flash,.69+.2*Flash):C(.43,.39,.35,Reveal),true);
    }
    return Layer;
}