#pragma once
#include "CoreMinimal.h"

class AHoroDirector;
class FHoroAuto
{
public:
    FHoroAuto();
    void Start(AHoroDirector& D);
    bool Busy();
    void Tick(AHoroDirector& D);
    void Finish(bool Success,const FString& Reason);
    bool Enabled=false;
    float Speed=1;
    FString Shot;
private:
    void Capture(const FString& Name);
    bool LogLine(AHoroDirector& D);
    FString Dir, Pending;
    TSet<FString> Taken;
    int32 Last=-1, FirstLine=-1, LastLine=-1, Lines=0, Frames=0;
    FVector PreviousEye=FVector::ZeroVector;
    bool Rapid=false;
    float Hold=8;
    double Deadline=0;
    bool Done=false, Restarted=false, Logged=false, Probed=false, Holding=false;
};