#pragma once
#include "Farewell.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Layout/SlateRect.h"
#include "Fonts/CompositeFont.h"

class SFarewell : public SLeafWidget
{
public:
    SLATE_BEGIN_ARGS(SFarewell) {}
    SLATE_END_ARGS()
    void Construct(const FArguments&);
    void Show(const FFarewellStep& Step);
    void Type(float Delta);
    TFunction<void()> Confirm, Quit;
    TArray<FString> Words;
    TSet<FString> Used;
    FString Speaker, Body, Error;
    float Fade = 0, Reveal = 0;
    bool Ready = false;
    bool Full() const { return Body.Len() == Page.Text.Len(); }
    void Complete() { Body = Page.Text; }

    virtual bool SupportsKeyboardFocus() const override { return true; }
    virtual FReply OnKeyDown(const FGeometry&, const FKeyEvent&) override;
    virtual FReply OnMouseButtonDown(const FGeometry&, const FPointerEvent&) override;
    virtual FReply OnMouseButtonDoubleClick(const FGeometry& G, const FPointerEvent& E) override
    { return OnMouseButtonDown(G, E); }
    virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1280,720); }
    virtual int32 OnPaint(const FPaintArgs&, const FGeometry&, const FSlateRect&, FSlateWindowElementList&,
        int32, const FWidgetStyle&, bool) const override;
private:
    FFarewellStep Page;
    TSharedPtr<FStandaloneCompositeFont> Font;
    float Pause = 0;
    FSlateRect Region(int32 Index) const;
public:
    int32 Outside=0;
    bool Automated=false, Injecting=false;
    float Flash=0;
};