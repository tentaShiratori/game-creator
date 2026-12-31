#include "HoroStage.h"
#include "Shapes.h"
#include "Misc/CommandLine.h"
#include "Camera/CameraComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/Scene.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/World.h"
#include "UObject/SoftObjectPath.h"

using namespace Shapes;

namespace
{
    float Ease(float A,float B,float T) { return FMath::SmoothStep(A,B,T); }
    float Pulse(float A,float B,float T)
    {
        float Mid=(A+B)*.5f;
        return Ease(A,Mid,T)*(1-Ease(Mid,B,T));
    }
    const V GatePos(450,0,0);
}

AHoroStage::AHoroStage()
{
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Set")));
    Lens=CreateDefaultSubobject<UCameraComponent>(TEXT("Lens"));
    Lens->SetupAttachment(GetRootComponent());
    Lens->SetConstraintAspectRatio(false);
}

bool AHoroStage::Build(const TArray<FSoftClassPath>& Classes)
{
    BondEye=V(-300,-110,58);
    BondTarget=V(90,0,42);
    BondFov=55;
    BondYaw=-135;
    FString Args;
    if (FParse::Value(FCommandLine::Get(),TEXT("HoroCam="),Args,false))
    {
        TArray<FString> Parts;
        Args.ParseIntoArray(Parts,TEXT(","),false);
        if (Parts.Num()==7 && !Parts.ContainsByPredicate([](const FString& Part){ return !Part.IsNumeric(); }))
        {
            auto N=[&](int I){ return FCString::Atof(*Parts[I]); };
            if (N(0)<0 && N(6)>1 && N(6)<170)
            {
                BondEye=V(N(0),N(1),N(2));
                BondTarget=V(N(3),N(4),N(5));
                BondFov=N(6);
            }
        }
    }
    // Bond only: Horo x,y and the held paw x,y,z.
    BondSpot=V(-5,46,0);
    BondPaw=V(-16,14,33);
    if (FParse::Value(FCommandLine::Get(),TEXT("HoroSpot="),Args,false))
    {
        TArray<FString> Parts;
        Args.ParseIntoArray(Parts,TEXT(","),false);
        if (Parts.Num()==5)
        {
            auto N=[&](int I){ return FCString::Atof(*Parts[I]); };
            BondSpot=V(N(0),N(1),0);
            BondPaw=V(N(2),N(3),N(4));
        }
    }
    for (const TCHAR* Name : {TEXT("Surface"),TEXT("Glow"),TEXT("Dawn"),TEXT("Rift"),TEXT("Ember"),TEXT("Spill")})
        if (!LoadObject<UMaterialInterface>(nullptr,*FString::Printf(TEXT("/Game/Horo/M_Horo%s.M_Horo%s"),Name,Name)))
            return false;
    for (const auto& Path : Classes)
    {
        auto* Cls=Path.TryLoadClass<AHoroActorVisual>();
        if (!Cls || Cls->HasAnyClassFlags(CLASS_Abstract)) return false;
        auto* Visual=GetWorld()->SpawnActor<AHoroActorVisual>(Cls);
        if (!Visual) return false;
        Visual->Build();
        if (!Visual->IsReady()) return false;
        CastList.Add(Visual);
    }
    if (CastList[1]->UsesPawContact())
    {
        BondYaw=-100;
        EdgeLight=Attach<UDirectionalLightComponent>(GetRootComponent());
        EdgeLight->SetLightingChannels(false,true,false);
        EdgeLight->SetRelativeRotation(R(-21,163,0));
        EdgeLight->SetCastShadows(false);
        EdgeLight->SetIntensity(.72f);
    }
    FParse::Value(FCommandLine::Get(),TEXT("HoroTurn="),BondYaw);
    Landscape();
    Portal();
    ResetScene();
    return true;
}

void AHoroStage::Landscape()
{
    auto* Root=GetRootComponent();
    auto Light=[&](R Rot,float Intensity,C Tint,bool Shadow)
    {
        auto* L=Attach<UDirectionalLightComponent>(Root);
        L->SetRelativeRotation(Rot);
        L->SetForwardShadingPriority(Shadow?2:0);
        L->SetLightSourceAngle(23);
        if (Shadow) L->SetShadowAmount(.48f);
        L->SetIntensity(Intensity);
        L->SetLightColor(Tint);
        L->SetCastShadows(Shadow);
    };
    Light(R(-50,145,0),.93f,C::White,true);
    Light(R(-32,10,0),.76f,C::White,false);
    Light(R(12,-85,0),.49f,C::White,false);
    Light(R(16,116,0),.36f,C::White,false);
    auto* Fog=Attach<UExponentialHeightFogComponent>(Root);
    Fog->SetFogDensity(.055f);
    Fog->SetFogHeightFalloff(.23f);
    Fog->SetFogInscatteringColor(C(.19f,.19f,.195f));
    Fog->SetStartDistance(470);
    Fog->SetFogMaxOpacity(.88f);
    Fog->SetFogCutoffDistance(4900);
    Sky=Add(Root,TEXT("Sphere"),V(0),V(12000),0,R::ZeroRotator,0,0,TEXT("Dawn"));
    Sky->SetCastShadow(false);
    Mat(Sky)->SetScalarParameterValue(TEXT("ScaleZ"),1.f/205);
    Mat(Sky)->SetVectorParameterValue(TEXT("Low"),C(.43f,.254f,.241f));
    Mat(Sky)->SetVectorParameterValue(TEXT("Middle"),Paint(0x7b7b7d));
    Mat(Sky)->SetVectorParameterValue(TEXT("High"),Paint(0x7b7b7d));
    Add(Root,TEXT("Cube"),V(0,0,-12),V(9800,9800,24),0x727276);
    auto* Ambient=Attach<USkyLightComponent>(Root);
    Ambient->SkyDistanceThreshold=3700;
    Ambient->SetLowerHemisphereColor(C(.095f,.095f,.1f));
    Ambient->SetIntensity(.86f);
    Ambient->RecaptureSky();

    FRandomStream Random(617);
    const uint32 Slate[]={0x68696c,0x757578,0x6d6d71,0x787879};
    for (int I=0;I<175;++I)
    {
        float X=Random.FRandRange(-2100,2100), Y=Random.FRandRange(-1700,1700);
        float W=Random.FRandRange(180,480), H=Random.FRandRange(90,265);
        float Radius=.5f*FMath::Sqrt(W*W+H*H);
        if (X>-880-Radius && X<540+Radius && FMath::Abs(Y)<(X<0?410:125)+Radius) continue;
        Add(Root,TEXT("Cube"),V(X,Y,-4),V(W,H,10),Slate[I%4],R(.69,Random.FRandRange(-45,45),-.61));
    }
    for (int D : {-1,1})
        Add(Root,TEXT("Cube"),V(292,223*D,-4),V(294,130,10),Slate[D+1],R(.9,10*D,.5));
    for (int D : {-1,1})
    {
        Add(Root,TEXT("Cube"),V(50,D*337,-4),V(198,104,10),Slate[D+1],R(.7,23*D,.53));
        Add(Root,TEXT("Cube"),V(-184,D*121,-4),V(155,92,10),Slate[D+2],R(.58,-16*D,.45));
    }
    for (int I=0;I<13;++I)
    {
        float A=Random.FRandRange(-PI,PI), D=Random.FRandRange(550,2350);
        V Pos(D*FMath::Cos(A),D*FMath::Sin(A),-6);
        if (FMath::Abs(Pos.Y)<240) continue;
        Add(Root,TEXT("Cube"),Pos,V(210,118,23),0x626265,R(2,A*80,4));
    }
    for (int I=0;I<2;++I)
        Add(Root,TEXT("Cube"),V(2100+800*I,-690+190*I,42),V(20,19,105),0x626264,R(6,18,4));
    Drop=Add(Root,TEXT("Sphere"),V(0),V(1.5,1.5,1.9),0xa5b5c2,R::ZeroRotator,0,0,TEXT("Glow"));
    Mat(Drop)->SetScalarParameterValue(TEXT("Opacity"),.42f);
    Mat(Drop)->SetScalarParameterValue(TEXT("Strength"),.71f);
    Mark=Add(Root,TEXT("Cylinder"),V(0),V(1),0x606064,R::ZeroRotator,1);
    Mark->SetCastShadow(false);
}

void AHoroStage::Portal()
{
    auto* Root=GetRootComponent();
    Thread=Add(Root,TEXT("Cylinder"),V(0),V(1),0xff8b32,R::ZeroRotator,0,0,TEXT("Glow"));
    Mat(Thread)->SetScalarParameterValue(TEXT("Strength"),4);
    Gate=Attach<USceneComponent>(Root);
    Gate->SetRelativeLocation(GatePos);
    Spill=Attach<UPointLightComponent>(Root);
    Rim=Attach<UPointLightComponent>(Root);
    for (auto* L : {Spill,Rim})
    {
        L->SetIntensityUnits(ELightUnits::Candelas);
        L->SetLightColor(C(1,.32f,.09f));
        L->SetCastShadows(false);
    }
    Spill->SetRelativeLocation(V(419,0,49));
    Spill->SetAttenuationRadius(180);
    Rim->SetRelativeLocation(V(99,0,61));
    Rim->SetAttenuationRadius(175);
    Forest=Add(Gate,TEXT("Plane"),V(0,0,85.5),V(155,40,100),0,R(90,0,0),0,0,TEXT("Rift"));
    Forest->SetCastShadow(false);
    Pool=Add(Root,TEXT("Plane"),V(353,0,.28),V(265,55,1),0xffb066,R::ZeroRotator,0,0,TEXT("Spill"));
    Pool->SetCastShadow(false);
}

void AHoroStage::ResetScene()
{
    Gather=Open=Walk=Turn=Enter=Tear=Black=ShotAge=0;
    Pose=FHoroPose();
    Aim=Pose.Ember;
    View=TEXT("wide");
    Fresh=true;
    Crossing=false;
    Solo=false;
    Curtain=0;
    Step=FFarewellStep();
    Place();
    Frame(0);
}

bool AHoroStage::IsInitial(float ExpectedBlack) const
{
    return !CastList[0]->IsHidden() && CastList[0]->GetActorLocation().Equals(V(0,-34,0))
        && !Gate->IsVisible() && !Mark->IsVisible() && !Pose.Printed && Pose.Grip==0
        && CastList[1]->IsReady() && Pose.Offer==0 && Pose.Lower==0 && Pose.Droop==0
        && Gather==0 && Black==ExpectedBlack && FMath::IsNearlyEqual(Pose.Ember,.5f);
}

void AHoroStage::BeginStep(const FFarewellStep& S)
{
    Step=S;
    if (!S.Camera.IsEmpty() && View!=S.Camera)
    {
        auto Behind=[](const FString& Name){ return Name==TEXT("rift") || Name==TEXT("bond"); };
        bool SoloCut=Gather>0 && (View==TEXT("horo") || S.Camera==TEXT("horo"));
        Crossing=Crossing || Behind(View)!=Behind(S.Camera) || SoloCut;
        View=S.Camera;
        ShotAge=0;
    }
    if (S.Ember>=0) Aim=S.Ember;
    Advance(0,0);
}

void AHoroStage::Advance(float Delta,float Age)
{
    bool FacingAway=Step.Cue==TEXT("OpenRift") || Step.Cue==TEXT("YuWalkToRift") || Walk>0;
    Pose.Gaze=FMath::Lerp(Pose.Gaze,FacingAway?0.f:1.f,1-FMath::Exp(-Delta*2.8f));
    Pose.Bond=FMath::Lerp(Pose.Bond,View==TEXT("bond")?1.f:0.f,1-FMath::Exp(-Delta*3.8f));
    Pose.Contact=V(17-18*Pose.Bond,0,40);
    Pose.Time+=Delta;
    if (Pose.Offer>=1) Pose.HoldTime+=Delta;
    Pose.SnortPhase=0;
    Pose.Ember=Aim+(Pose.Ember-Aim)*FMath::Exp(-Delta*1.08f);
    if (!Step.Cue.IsEmpty()) Perform(Step.Cue,FMath::Min(1.f,Age/(Step.Duration>0?Step.Duration:2.f)));
    Place();
    Frame(Delta);
}

void AHoroStage::Perform(const FString& Cue,float T)
{
    float U=Ease(0,1,T);
    if (Cue==TEXT("SceneStart")) Black=1-Ease(0,.72f,T);
    else if (Cue==TEXT("FriendsGather")) Gather=T;
    else if (Cue==TEXT("TakeHands"))
    {
        Pose.Offer=T>.9999f?1.f:T;
        Pose.Grip=U;
    }
    else if (Cue==TEXT("OpenRift")) Open=T;
    else if (Cue==TEXT("HoroSnort"))
    {
        Pose.Snort=Pulse(.17f,.86f,T);
        Pose.SnortPhase=Ease(.13f,.83f,T);
    }
    else if (Cue==TEXT("SmallLaugh")) Pose.Laugh=1.4f*Pulse(.04f,.96f,T)*FMath::Sin(T*31);
    else if (Cue==TEXT("PawPrint"))
    {
        Pose.Book=Ease(0,.26f,T)*(1-Ease(.79f,1,T));
        Pose.Press=Ease(.29f,.43f,T)*(1-Ease(.5,.63f,T));
        Pose.Printed=T>=.46f;
    }
    else if (Cue==TEXT("LetGo"))
    {
        Pose.Grip=1-Ease(.13f,.96f,T);
        Pose.Release=Ease(.44f,.94f,T);
    }
    else if (Cue==TEXT("YuWalkToRift"))
    {
        Walk=U;
        Pose.Lower=Ease(.38f,.45f,T);
    }
    else if (Cue==TEXT("YuLookBack")) Turn=Ease(.07f,.42f,T);
    else if (Cue==TEXT("HoroStandProud")) Pose.Proud=U;
    else if (Cue==TEXT("YuEnterRift"))
    {
        Turn=1-Ease(0,.28f,T);
        Enter=Ease(.22f,.96f,T);
    }
    else if (Cue==TEXT("CloseRift"))
    {
        Open=1-U;
        Pose.Droop=Ease(.37f,1,T);
        Pose.Proud=1-Pose.Droop;
    }
    else if (Cue==TEXT("TearDrop")) Tear=T;
    else if (Cue==TEXT("FriendsSitBeside")) Pose.Sit=U;
    else if (Cue==TEXT("FadeOut")) Black=U;
}

void AHoroStage::Place()
{
    float Motion=FMath::Min(1.f,12*(Walk*(1-Walk)+Enter*(1-Enter)));
    Pose.Walk=Motion;
    float Gone=Ease(.56f,.76f,Enter);
    CastList[0]->SetActorHiddenInGame(Gone>=1);
    CastList[0]->SetActorScale3D(V(1-.995*Gone));
    V Child(316*Walk+176*Enter,(-34-6*Pose.Bond)*(1-Walk)+52*Walk-68*Enter,
        10*Pulse(.33f,.97f,Enter)+45*Gone);
    Pose.FollowPaw=CastList[1]->UsesPawContact();
    V Dragon(0,34+8*Pose.Bond,0);
    if (Pose.FollowPaw)
    {
        Dragon=FMath::Lerp(V(0,28,0),BondSpot,Pose.Bond);
        Pose.Contact=FMath::Lerp(V(1,0,36),BondPaw,Pose.Bond);
        Child.Y+=5*Pose.Grip+9*Pose.Bond*(1-Walk);
    }
    float BackYaw=(Dragon-Child).Rotation().Yaw;
    float Heading=21*Pose.Gaze+15*Walk-36*Ease(0,.09f,Enter);
    Heading=FMath::Lerp(Heading,BackYaw<0?BackYaw+360:BackYaw,Turn);
    CastList[0]->SetActorLocationAndRotation(Child,R(0,Heading,0));
    float Watch=(Child-Dragon).Rotation().Yaw*(1-Gone)*(1-Pose.Proud)*Ease(0,.06f,Walk);
    Pose.Track=Watch*.64f;
    FHoroPose DragonPose=Pose;
    if (Solo && Pose.Sit>=1) DragonPose.Sit=0;
    float Facing=FMath::Lerp(-21*Pose.Gaze,BondYaw,Pose.Bond)+Watch*.36f;
    if (Pose.FollowPaw)
    {
        Facing=FMath::Lerp(-34*Pose.Gaze,BondYaw,Pose.Bond)+Watch*.36f;
        Facing-=19*Pose.Droop*(1-DragonPose.Sit);
        if (Step.Cue==TEXT("YuWalkToRift"))
            Facing=FMath::Lerp(BondYaw,Watch*.36f,Ease(.12f,.64f,Walk));
    }
    CastList[1]->SetActorLocationAndRotation(Dragon,R(0,Facing,0));
    CastList[1]->SetPose(DragonPose);
    FHoroPose ChildPose=Pose;
    if (Pose.FollowPaw)
    {
        ChildPose.Grip=Step.Cue==TEXT("TakeHands")?Ease(.29f,.94f,Pose.Offer):Pose.Grip;
        V Paw=CastList[1]->Hand();
        V Page=FMath::Lerp(Pose.Contact,Paw-CastList[0]->GetActorForwardVector()*5,Pose.Press);
        ChildPose.Contact=FMath::Lerp(Paw,Page,Pose.Book);
    }
    CastList[0]->SetPose(ChildPose);

    const V Back[]={V(-640,-320,0),V(-220,238,0),V(-300,386,0)};
    const V Beside[]={V(-260,-117,0),V(-52,204,0),V(-98,314,0)};
    const float Scales[]={2.3f,1.66f,1.55f};
    for (int I=0;I<3;++I)
    {
        auto* Friend=CastList[I+2];
        Friend->SetActorScale3D(V(Scales[I]));
        float In=Ease(.22f*I,.55f+.22f*I,Gather);
        V Pos=FMath::Lerp(Back[I]*V(2,3,1),Back[I],In);
        Friend->SetActorHiddenInGame(In<=0 || Solo);
        Friend->SetActorLocationAndRotation(FMath::Lerp(Pos,Beside[I],Pose.Sit),R(0,I==0?7:-22,0));
        FHoroPose FriendPose=Pose;
        FriendPose.Sit=Ease(.62f,1,Pose.Sit);
        FriendPose.Time+=I;
        FriendPose.Laugh=2*FMath::Sin(In*22)*FMath::Sin(PI*In);
        Friend->SetPose(FriendPose);
    }
    float Aperture=Ease(.32f,1,Open);
    Mat(Forest)->SetScalarParameterValue(TEXT("InvWidth"),.025f/FMath::Max(.002f,Aperture));
    Mat(Pool)->SetScalarParameterValue(TEXT("Strength"),.29f*Aperture);
    Spill->SetIntensity(.42f*Aperture);
    if (EdgeLight) EdgeLight->SetIntensity(.72f+Walk*(.36f+.82f*Aperture));
    Rim->SetIntensity(.23f*Aperture);
    Gate->SetVisibility(Aperture>0,true);
    Gate->SetRelativeScale3D(V(1,FMath::Max(.002f,Aperture),1));
    Thread->SetVisibility(Step.Cue==TEXT("OpenRift") && Open>.03 && Open<.68);
    V Start=CastList[1]->Chest();
    if (Thread->IsVisible()) Span(Thread,Start,FMath::Lerp(Start,GatePos+V(0,0,80),Ease(.02f,.36f,Open)),.85f);
    Drop->SetVisibility(Tear>.25 && Tear<.58);
    float Fall=FMath::Clamp((Tear-.25f)/.33f,0.f,1.f);
    if (Drop->IsVisible() || (Tear>=.58f && !Mark->IsVisible()))
    {
        V StartPoint=CastList[1]->Tear(FMath::Min(1.f,Fall/.62f));
        V Landing(StartPoint.X,StartPoint.Y,.015);
        float Air=FMath::Max(0.f,(Fall-.62f)/.38f);
        Drop->SetWorldLocation(FMath::Lerp(StartPoint,Landing,Air*Air));
        Mark->SetWorldLocation(Landing);
    }
    Mark->SetVisibility(Tear>=.58);
    float Radius=.09f*Ease(.57f,.74f,Tear);
    Mark->SetRelativeScale3D(V(Radius,Radius,.0006));
}

void AHoroStage::Frame(float Delta)
{
    ShotAge+=Delta;
    Curtain=FMath::Clamp(Curtain+(Crossing?Delta:-Delta)/.24f,0.f,1.f);
    Fade=FMath::Max(Black,Ease(0,1,Curtain));
    if (Crossing)
    {
        if (Curtain<1) return;
        Solo=View==TEXT("horo");
        for (int I=2;I<CastList.Num();++I)
            CastList[I]->SetActorHiddenInGame(Solo || Gather==0);
        Fresh=true;
        Crossing=false;
    }
    V Dest(358,64,127), Target(-20,14,59);
    float Fov=63;
    if (View==TEXT("wide"))
    {
        float Group=FMath::Max(Gather,Pose.Sit);
        Dest=FMath::Lerp(Dest,V(540,26,145),Group);
        Target=FMath::Lerp(Target,V(-40,45,69-22*Pose.Sit),Group);
    }
    if (View==TEXT("two")) { Dest=V(253,45,83); Target=V(0,0,47); Fov=62; }
    if (View==TEXT("horo"))
    {
        float Down=Step.Cue==TEXT("TearDrop") ? Ease(0,.43f,Tear) : 0;
        Dest=V(181,107,61);
        Target=V(8,34,37-10*Down);
        Fov=61;
    }
    if (View==TEXT("hands"))
    {
        Dest=V(258,49,83);
        Target=V(10,7,51);
        Fov=64;
    }
    if (Pose.FollowPaw)
    {
        if (View==TEXT("two")) { Dest=V(238,45,76); Target=V(0,0,47); Fov=64; }
        if (View==TEXT("hands")) { Dest=V(228,40,75); Target=V(4,2,50); Fov=65; }
        if (View==TEXT("horo")) {
            Dest=V(144,62,47-17*Pose.Droop);
            Target=V(0,28,28+5*Pose.Droop);
            Fov=56;
        }
    }
    if (View==TEXT("bond"))
    {
        Target=BondTarget;
        Dest=FMath::Lerp(BondEye,Target,.046f*Ease(0,35,ShotAge));
        Fov=BondFov;
    }
    if (View==TEXT("rift")) { Dest=V(-330,-165,115); Target=V(155,1,64); Fov=51-2*Walk; }
    Dest+=(Target-Dest)*(.022*Ease(0,12,ShotAge));
    Dest.Z+=.34*FMath::Sin(Pose.Time*.79);
    float A=Fresh?1.f:1-FMath::Exp(-Delta*6);
    Eye=Fresh?Dest:Eye+((Dest-Eye)*A).GetClampedToMaxSize(55);
    Focus=Fresh?Target:FMath::Lerp(Focus,Target,A);
    Field=FMath::Lerp(Field,Fov,A);
    Fresh=false;
    Lens->SetRelativeLocationAndRotation(Eye,(Focus-Eye).Rotation());
    Lens->SetFieldOfView(Field);
    float Horizon=View==TEXT("bond")?.38f:View==TEXT("rift")?.24f:0.f;
    Mat(Sky)->SetVectorParameterValue(TEXT("South"),C(Horizon*.00052f,-.00052f,0));
}
