#include "HoroActorVisual.h"
#include "Shapes.h"
#include "Components/PointLightComponent.h"
#include "Engine/Scene.h"

using namespace Shapes;

AHoroActorVisual::AHoroActorVisual()
{
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Origin")));
}

void AHoroProxy::Build()
{
    Torso = Attach<USceneComponent>(GetRootComponent());
    Head = Attach<USceneComponent>(Torso);
}

Mesh* AHoroProxy::Ball(USceneComponent* Parent, V Pos, V Size, uint32 RGB, float Rough)
{
    return Add(Parent,TEXT("Sphere"),Pos,Size,RGB,R::ZeroRotator,Rough);
}

void AHoroProxy::SetPose(const FHoroPose& P)
{
    Torso->SetRelativeLocation(V(0,0,.48*FMath::Sin(P.Time*1.6f)+P.Laugh));
    Torso->SetRelativeScale3D(V(1,1,1-.23*P.Sit));
}

V AHoroProxy::Hand() const
{
    return Palm ? Palm->GetComponentLocation() : GetActorLocation();
}

void AYuVisual::Build()
{
    Super::Build();
    constexpr uint32 Skin=0xffce9d, Hair=0x18181d, Shirt=0xf6f5ef, Denim=0x232f48;
    Head->SetRelativeLocation(V(0,0,97));
    Ball(Head,V(2,0,0),V(39,41,40),Skin);
    Ball(Head,V(-5,0,6),V(39,45,36),Hair);
    Ball(Head,V(-10,0,-3),V(28,42,34),Hair);
    Ball(Head,V(-9,0,-12),V(21,32,19),Hair);
    for (int I=-2; I<=2; ++I)
        Ball(Head,V(12-I*I,8*I,13-2*FMath::Abs(I)),V(17,14,16+2*I),Hair);
    Hat=Attach<USceneComponent>(Head);
    Hat->SetRelativeLocation(V(-2,0,15));
    Ball(Hat,V(-1,0,3),V(50,50,29),0xe8dc6a);
    Ball(Hat,V(1,0,0),V(65,65,3),0xe8dc6a);
    Ball(Torso,V(0,-19,52),V(24,11,26),Denim);
    for (int D : {-1,1})
    {
        const V Strap[]={V(0,16,82),V(7*D,15,78),V(12*D,9,72),V(14*D,1,66),
            V(12*D,-7,60),V(7*D,-16,56)};
        for (int J=1;J<6;++J)
            Span(Add(Torso,TEXT("Cylinder"),V(0),V(1),Denim),Strap[J-1],Strap[J],3);
    }
    Ball(Head,V(21,0,-3),V(3,3,3),Skin);
    Ball(Head,V(20,0,-8),V(1,4,.85),0x996252);
    Ball(Torso,V(0,0,65),V(27,32,44),Shirt);
    Ball(Torso,V(0,0,47),V(24,35,17),Denim);
    for (int Side : {-1,1})
        Ball(Torso,V(0,8*Side,46),V(21,18,16),Denim);
    for (int I=0; I<2; ++I)
    {
        int D=I*2-1;
        Ball(Head,V(1,20*D,-3),V(7,6,9),Skin);
        Ball(Head,V(20,7*D,-1),V(3,4,7),Hair,.25);
        Ball(Head,V(21.4,7*D,0),V(1,1.4,1.4),0xfff8eb);
        Ball(Torso,V(0,15*D,75),V(15,15,19),Shirt);
        Feet[I]=Attach<USceneComponent>(GetRootComponent());
        Shins[I]=Ball(Feet[I],V(0,0,21),V(11,12,38),Skin);
        Shorts[I]=Add(Feet[I],TEXT("Cylinder"),V(0,0,37),V(21,18,27),Denim);
        Ball(Feet[I],V(0,0,13),V(12,13,15),Shirt);
        Ball(Feet[I],V(3,0,6),V(21,14,12),Denim);
    }
    Span(Ball(Torso,V(0),V(1),Skin),V(2,-16,75),V(7,-25,49),10);
    Ball(Torso,V(7,-25,49),V(12,10,13),Skin);
    Arm=Ball(GetRootComponent(),V(0),V(1),Skin);
    Forearm=Ball(GetRootComponent(),V(0),V(1),Skin);
    Forearm->SetVisibility(false);
    Palm=Ball(GetRootComponent(),V(0),V(11,9,11),Skin);
    for (int I=0;I<5;++I) Fingers[I]=Ball(GetRootComponent(),V(0),V(3,3,8),Skin);
    Book=Attach<USceneComponent>(GetRootComponent());
    Add(Book,TEXT("Cube"),V(0),V(2,17,22),0x985736);
    Add(Book,TEXT("Cube"),V(1,0,0),V(.45,15,20),0xffdfac);
    Print=Attach<USceneComponent>(Book);
    Ball(Print,V(1.4,0,-2),V(.7,8,6),0x242026);
    for (int D=-1;D<=1;++D)
        Ball(Print,V(1.4,D*4,3-D*D),V(.7,2.7,3.6),0x242026);
    Net=Attach<USceneComponent>(Torso);
    auto* Pole=Add(Net,TEXT("Cylinder"),V(0),V(1),0xad7446);
    V Center(-19,-45,18);
    V Grip(7,-25,49);
    V Joint=Center+(Grip-Center).GetSafeNormal()*13;
    Span(Pole,Joint,Grip+(Grip-Joint)*.89,1.9f);
    V Up=(Joint-Center).GetSafeNormal();
    V Side=V::CrossProduct(Up,V(1,0,0)).GetSafeNormal();
    auto Ring=[&](int I,float T)
    {
        float A=I*PI/10;
        return Center+V(-21*T,0,-16*T)+(Up*FMath::Cos(A)+Side*FMath::Sin(A))*13*(1-.94*T);
    };
    for (int J=0;J<=7;++J)
    {
        float T=J/7.f;
        for (int I=0;I<20;++I)
        {
            auto Strand=[&](V A,V B,bool Hoop)
            {
                auto* Part=Add(Net,TEXT("Cylinder"),V(0),V(1),Hoop?0x977858:0xeae9df);
                Part->SetCastShadow(false);
                Span(Part,A,B,Hoop?1.2f:.26f);
            };
            Strand(Ring(I,T),Ring(I+1,T),J==0);
            if (J>0) Strand(Ring(I,T),Ring(I,T-1/7.f),false);
        }
    }
}

void AYuVisual::SetPose(const FHoroPose& P)
{
    Super::SetPose(P);
    Head->SetRelativeRotation(R(-22*P.Gaze,34*P.Gaze,-3));
    Hat->SetRelativeRotation(R(17*P.Gaze,0,2));
    for (int I=0; I<2; ++I)
    {
        float Stride=(2*I-1)*P.Walk*FMath::Sin(P.Time*9);
        Feet[I]->SetRelativeLocation(V(13*Stride,(2*I-1)*8,5*FMath::Max(0.f,Stride)));
    }
    V Target=GetActorTransform().InverseTransformPosition(P.Contact);
    V Tip=FMath::Lerp(V(5,18,49),Target+V(-2,-3,-P.Book*9),P.Grip);
    if (P.FollowPaw)
    {
        float Bend=P.Grip;
        Torso->SetRelativeRotation(R(-5*Bend,0,(11-5.5*P.Bond)*Bend));
        Torso->SetRelativeLocation(V(-3*Bend,-7*Bend,-8*Bend+.45*FMath::Sin(P.Time*1.6f)));
        V GripOffset=FMath::Lerp(V(1,-3,-6),V(-4,-4,-4),P.Bond);
        V ClosedTip=Target+FMath::Lerp(GripOffset,V(-3,-3,-8),P.Book);
        Tip=FMath::Lerp(V(6,19,40),ClosedTip,Bend);
    }
    Palm->SetRelativeLocation(Tip);
    float Curl=FMath::SmoothStep(.63f,1.f,P.Grip)*(1-P.Book);
    if (P.FollowPaw) Palm->SetRelativeScale3D(V(.11+.038*Curl,.09+.04*Curl,.11-.022*Curl));
    for (int I=0;I<5;++I)
    {
        bool Thumb=I==4;
        V Open=Tip+V(Thumb?4:-2,Thumb?-2:I*2-3,-5);
        V Closed=Tip+V(Thumb?5:-2,6,Thumb?4:I*2.6-4);
        if (P.FollowPaw)
        {
            Closed=Tip+V(Thumb?-6.8:6.4,Thumb?1:3*I-4,Thumb?4:4.6);
            V Wrap=Thumb?V(9,4,4):V(-2.6,6,3*I-.5);
            Closed=FMath::Lerp(Closed,Tip+Wrap,P.Bond);
            Fingers[I]->SetRelativeScale3D(V(.03+.005*Curl,.03,.08+.018*Curl));
        }
        R FingerAngle=P.FollowPaw?R((Thumb?-18:18)*Curl,0,0):R(0,0,82*Curl);
        if (P.FollowPaw)
            FingerAngle=R(FingerAngle.Pitch*(1-P.Bond),0,(Thumb?58:85)*P.Bond*Curl);
        Fingers[I]->SetRelativeLocationAndRotation(FMath::Lerp(Open,Closed,Curl),FingerAngle);
    }
    if (P.FollowPaw)
    {
        V Shoulder=Torso->GetRelativeTransform().TransformPosition(V(1,16,73));
        V Reach=Tip-Shoulder;
        if (Reach.Size()>35.9)
        {
            V Shift=Reach-Reach.GetClampedToMaxSize(35.9);
            Torso->AddRelativeLocation(Shift);
            Shoulder+=Shift;
        }
        // Pivot around the grip so the net clears the floor even at maximum reach.
        V Handle(7,-25,49);
        const FTransform Body=Torso->GetRelativeTransform();
        double Lift=FMath::Max(0.,49.-Body.TransformPosition(Handle).Z);
        FQuat Swing=Body.GetRotation().Inverse()*R(-1.2*Lift,0,0).Quaternion();
        Net->SetRelativeLocationAndRotation(Handle-Swing.RotateVector(Handle),Swing);
        for (int I=0;I<2;++I)
        {
            V Hip=Torso->GetRelativeTransform().TransformPosition(V(0,8*(2*I-1),46));
            V Knee=Feet[I]->GetRelativeLocation()+V(9*P.Grip,0,24-3*P.Grip);
            V Thigh=Hip-Knee;
            Shorts[I]->SetRelativeLocationAndRotation((Hip+Knee)*.5-Feet[I]->GetRelativeLocation(),
                FRotationMatrix::MakeFromZ(Thigh).Rotator());
            Shorts[I]->SetRelativeScale3D(V(.21,.18,(Thigh.Size()+1)*.01));
            V Ankle(0,0,10);
            V Shin=Knee-Feet[I]->GetRelativeLocation()-Ankle;
            Shins[I]->SetRelativeScale3D(V(.11,.12,(Shin.Size()+9)*.01));
            Shins[I]->SetRelativeRotation(FRotationMatrix::MakeFromZ(Shin).Rotator());
            Shins[I]->SetRelativeLocation(Ankle+Shin*.5);
        }
        V Axis=(Tip-Shoulder).GetSafeNormal();
        V Outside=V::VectorPlaneProject(V(-1,.25,0),Axis).GetSafeNormal();
        double Height=FMath::Sqrt(FMath::Max(0.,18.*18.-.25*(Tip-Shoulder).SizeSquared()));
        V Elbow=(Shoulder+Tip)*.5+Outside*Height;
        Forearm->SetVisibility(true);
        Span(Arm,Shoulder,Elbow,10);
        Span(Forearm,Elbow,Tip,9);
    }
    else Span(Arm,V(1,16,73),Tip,10);
    V Hip(13,-9,49);
    if (P.FollowPaw) Hip=Torso->GetRelativeTransform().TransformPosition(Hip);
    Book->SetRelativeLocationAndRotation(FMath::Lerp(Hip,Target,P.Book),R(0,0,10*(1-P.Book)));
    Print->SetVisibility(P.Printed,true);
}

void ADragonVisual::Build()
{
    Super::Build();
    constexpr uint32 Hide=0x10131c, Plate=0x30323e, Horn=0x242736;
    Ball(Torso,V(0,0,24),V(39,40,46),Hide,.58f);
    Head->SetRelativeLocation(V(6,0,50));
    Ball(Head,V(0),V(40,49,35),Hide,.58f);
    Ball(Head,V(16,0,-6),V(21,30,15),0x191c27,.6f);
    for (int D : {-1,1})
    {
        Ball(Head,V(25,D*6,-4),V(3,3,2),0x100f19);
        Ball(Head,V(16,D*13,2),V(8,10,13),0xffac36,.26f);
        Ball(Head,V(19.7,D*13,2),V(2,2.4,10),0x100d19);
        Ball(Head,V(20.3,D*13-1,5),V(1.5),0xffeca6);
        Ball(Torso,V(3,D*16,11),V(33,21,22),Hide,.58f);
        Add(Head,TEXT("Cone"),V(-6,D*20,6),V(12,10,19),Hide,R(14,0,48*D));
        Span(Add(Head,TEXT("Cylinder"),V(0),V(1),Horn),V(-6,D*12,11),V(-10,D*13,20),7);
    }
    const V Arc[]={V(-10,13,20),V(-12,15,33),V(-18,18,44),V(-28,21,51),V(-40,24,55)};
    for (int I=0;I<4;++I)
    {
        auto* Segment=Add(Head,I==3?TEXT("Cone"):TEXT("Cylinder"),V(0),V(1),Horn);
        Span(Segment,Arc[I],Arc[I+1],7-I*1.45f);
    }
    for (int I=0;I<5;++I)
        Add(Torso,TEXT("Cube"),V(-13-I*4,0,41-I*7),V(10,8,12),Plate,R(35,17*I,18));
    Span(Ball(Torso,V(0),V(1),Hide),V(-9,0,14),V(-41,15,6),15);
    Span(Ball(Torso,V(0),V(1),Hide),V(-39,14,6),V(-43,41,7),10);
    auto* TailBlade=Add(Torso,TEXT("Cone"),V(0),V(1),Plate);
    Span(TailBlade,V(-43,42,7),V(-40,68,25),17);
    TailBlade->SetRelativeScale3D(TailBlade->GetRelativeScale3D()*V(.22,1,1));
    Ball(Torso,V(16,14,18),V(16,14,29),Hide,.58f);
    Ball(Torso,V(20,14,8),V(22,18,16),Hide,.58f);
    Arm=Ball(GetRootComponent(),V(0),V(1),Hide,.58f);
    Palm=Ball(GetRootComponent(),V(0),V(17,15,15),0x191d29,.58f);
    for (int D=-1;D<=1;++D)
        Ball(Palm,V(34,D*27,-23),V(48,29,48),0x232734,.64f);
    Coal=Add(Torso,TEXT("Plane"),V(20.5,0,25),V(1),0xff8a35,R(90,0,0),0,0,TEXT("Ember"));
    Coal->SetCastShadow(false);
    Fire=Attach<UPointLightComponent>(Torso);
    Fire->SetRelativeLocation(V(27,0,26));
    Fire->SetIntensityUnits(ELightUnits::Candelas);
    Fire->SetLightColor(C(1,.24f,.05f));
    Fire->SetAttenuationRadius(58);
    Fire->SetCastShadows(false);
}

V ADragonVisual::Chest() const { return Coal->GetComponentLocation(); }

V ADragonVisual::Tear(float T) const
{
    // Follow the frontmost surface of the eye, cheek and muzzle in head space.
    float U=FMath::SmoothStep(0.f,1.f,T);
    double Y=13-9*U, Z=-3-9.6*U;
    auto Surface=[&](V Center,V Radius)
    {
        double Q=1-FMath::Square((Y-Center.Y)/Radius.Y)-FMath::Square((Z-Center.Z)/Radius.Z);
        return Q<0 ? 0. : Center.X+Radius.X*FMath::Sqrt(Q);
    };
    double X=FMath::Max3(Surface(V(16,13,2),V(4,5,6.5)),Surface(V(0),V(20,24.5,17.5)),
                         Surface(V(16,0,-6),V(10.5,15,7.5)));
    V Jaw=Head->GetComponentTransform().TransformPosition(V(X+.43,Y,Z));
    return Jaw;
}

void ADragonVisual::SetPose(const FHoroPose& P)
{
    Super::SetPose(P);
    Head->SetRelativeRotation(R(3+19*P.Gaze+16*P.Snort+8*P.Proud,(-34+59*P.Bond)*P.Gaze+P.Track,3));
    Head->SetRelativeLocation(V(6,0,50+4*P.Proud+2*P.Snort));
    float Lift=P.Book*(1-P.Press);
    V Target=GetActorTransform().InverseTransformPosition(P.Contact+V(4+P.Book*4+Lift*4,4+Lift*14,0));
    V Tip=FMath::Lerp(V(20,-14,8),Target,P.Grip);
    Palm->SetRelativeLocation(Tip);
    Span(Arm,V(7,-14,31+5*P.Bond),Tip,14-3*P.Bond);
    float Power=P.Ember*(1+.095f*FMath::Sin(P.Time*2.3f));
    float Width=.078f+.39f*Power;
    Coal->SetRelativeScale3D(V(Width*1.13,Width,1));
    Mat(Coal)->SetScalarParameterValue(TEXT("Strength"),2.9f+5*Power);
    Mat(Coal)->SetScalarParameterValue(TEXT("Haze"),.048f+.15f*Power);
    Fire->SetIntensity(.004f+.28f*Power*Power);
}
