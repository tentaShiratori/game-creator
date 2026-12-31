#include "HoroActorVisual.h"
#include "Shapes.h"

using namespace Shapes;

void ATurtleVisual::Build()
{
    Super::Build();
    Ball(Torso,V(0,0,59),V(148,137,109),0x62675a);
    Ball(Head,V(72,0,48),V(67,62,59),0x808375);
    for (int D : {-1,1})
    {
        Ball(Head,V(95,18*D,55),V(9,8,10),0x171c23);
        for (int J : {-1,1}) Ball(Torso,V(J*42,D*39,24),V(40,41,55),0x5c6355);
    }
    for (int I=-2;I<=2;++I)
        Add(Torso,TEXT("Cone"),V(-16,I*21,112-I*I*6),V(85,61,144-I*I*16),
            I%2?0x505943:0x65635e,R(6*I,23*I,4*I));
    for (int I=-2;I<=2;++I)
        Add(Torso,TEXT("Cube"),V(9,I*18,109-I*I*6),V(39,32,76-I*I*8),
            I%2?0x696963:0x525d42,R(27,21*I,13*I));
}

void AFoxVisual::Build()
{
    Super::Build();
    Ball(Torso,V(0,0,41),V(88,45,56),0xe2e6ea);
    Ball(Head,V(34,0,71),V(51,62,48),0xf9f1dd);
    Ball(Head,V(59,0,65),V(12,15,11),0x253045);
    for (int D : {-1,1})
    {
        Add(Head,TEXT("Cone"),V(29,D*24,99),V(24,27,52),0x90cbe4,R(7,0,21*D));
        Add(Head,TEXT("Cone"),V(34,D*24,98),V(20,21,46),0xe9edf2,R(7,0,21*D));
        Add(Head,TEXT("Cone"),V(41,D*24,98),V(9,15,35),0x76bfe5,R(7,0,21*D));
        for (int J=0;J<3;++J)
        {
            auto* Lock=Ball(Torso,V(29-J*7,D*(17+J*3),53+J*2),V(18,15,24-J*2),0xf7f7f3);
            Lock->SetRelativeRotation(R(18+J*10,0,22*D));
        }
        for (int J : {-1,1}) Ball(Torso,V(J*26,D*13,6),V(16,16,16),0x283554);
        Ball(Head,V(55,D*13,73),V(6,6,10),0x233049);
        for (int J : {-1,1}) Ball(Torso,V(J*26,D*13,21),V(16,15,45),0xeee9d9);
    }
    V Prev(-31,0,40);
    for (int I=0;I<18;++I)
    {
        float A=-1.4f-I*.39f, Radius=39-I*1.8f;
        V Next(-64+Radius*FMath::Cos(A),I*1.4,58+Radius*FMath::Sin(A));
        Span(Add(Torso,TEXT("Cone"),V(0),V(1),I%2?0xa8d6f3:0x5798ce),Prev,Next,32-I);
        Prev=Next;
    }
}

void AKnightVisual::Build()
{
    Super::Build();
    constexpr uint32 Silver=0x91969e, Lime=0xbadc66;
    Ball(Torso,V(0,0,54),V(43,51,65),0x374258);
    Ball(Head,V(0,0,94),V(43,47,41),Silver,.29f);
    Ball(Head,V(19,0,92),V(9,41,17),0x20313e);
    const V Horn[]={V(10,0,108),V(18,1,126),V(33,5,137),V(54,9,142),V(79,14,140)};
    for (int I=0;I<4;++I)
        Span(Add(Head,I==3?TEXT("Cone"):TEXT("Cylinder"),V(0),V(1),Silver),
            Horn[I],Horn[I+1],14-2.6f*I);
    Ball(Torso,V(18,38,44),V(15,48,83),0xaaa99d,.45f);
    auto* Gem=Ball(Torso,V(22,0,49),V(7,10,15),Lime);
    Mat(Gem)->SetVectorParameterValue(TEXT("EmissiveColor"),Paint(Lime));
    Mat(Gem)->SetScalarParameterValue(TEXT("EmissiveStrength"),.56f);
    for (int D : {-1,1})
    {
        Ball(Head,V(23,D*9,93),V(4,11,2),Lime);
        Ball(Torso,V(0,D*14,24),V(19,19,51),Silver);
        Ball(Torso,V(0,D*29,55),V(15,15,50),0x414656);
        Ball(Torso,V(0,D*28,73),V(32,31,25),Silver,.34f);
        Ball(Torso,V(-15,D*16,59),V(27,29,67),Silver,.4f);
    }
}
