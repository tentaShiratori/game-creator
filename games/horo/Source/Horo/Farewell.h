#pragma once
#include "CoreMinimal.h"

struct FFarewellStep
{
    FString Id, Type, Camera, Cue, Speaker, Text, Word;
    float Duration = 0, Delay = 0, Reveal = 0, Ember = -1;
    bool IsWait() const { return Type == TEXT("choice") || Type == TEXT("hold"); }
    bool IsLine() const { return Type == TEXT("line"); }
    bool IsCue() const { return Type == TEXT("cue"); }
};

struct FFarewell
{
    TArray<FString> Words;
    TArray<FFarewellStep> Steps;
    bool Load(FString& Error);
};