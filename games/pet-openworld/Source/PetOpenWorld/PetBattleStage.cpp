#include "PetBattleStage.h"

#include "PetFollower.h"
#include "PetSlime.h"
#include "PetOpenWorld.h"
#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"

APetBattleStage::APetBattleStage()
{
	SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Origin")));
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(RootComponent);
	Camera->SetRelativeLocationAndRotation(FVector(620, 0, 96), FRotator(-8, 180, 0));
	Camera->SetFieldOfView(46.f);
	Camera->bConstrainAspectRatio = false;
	constexpr float BattleExposureBias = -0.6f;
	FPostProcessSettings& Post = Camera->PostProcessSettings;
	Post.bOverride_AutoExposureMethod = true;
	Post.AutoExposureMethod = AEM_Manual;
	Post.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
	Post.AutoExposureApplyPhysicalCameraExposure = false;
	Post.bOverride_AutoExposureBias = true;
	Post.AutoExposureBias = BattleExposureBias;
	Post.bOverride_MotionBlurAmount = true;
	Post.MotionBlurAmount = 0.f;

	PetModel = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Pet"));
	Weapon = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Weapon"));
	SlimeModel = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Slime"));
	Ground = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Meadow"));
	Hills = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Hills"));
	GrassBlades = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Grass"));
	Projectile = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Shot"));
	UMeshComponent* Parts[] = {PetModel.Get(), Weapon.Get(), SlimeModel.Get(), Ground.Get(), Hills.Get(), GrassBlades.Get(), Projectile.Get()};
	for (UMeshComponent* Part : Parts)
	{
		Part->SetupAttachment(RootComponent);
		Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->SetCanEverAffectNavigation(false);
	}
	Ground->SetRelativeScale3D(FVector(120, 120, 1));
	Projectile->SetCastShadow(false);
	UPointLightComponent* Fill = CreateDefaultSubobject<UPointLightComponent>(TEXT("Fill"));
	Fill->SetupAttachment(RootComponent);
	Fill->SetRelativeLocation(FVector(180, 0, 260));
	Fill->SetIntensityUnits(ELightUnits::Lumens);
	Fill->SetIntensity(100.f);
	Fill->SetCastShadows(false);
}

bool APetBattleStage::IsWeaponVisible() const
{
	return Weapon->IsVisible() && Weapon->GetStaticMesh();
}

bool APetBattleStage::Start(APlayerController* Controller, APetFollower* Follower, APetSlime* Enemy)
{
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	UStaticMesh* Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	UMaterialInterface* Spark = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Evolution/M_Spark.M_Spark"));
	if (!Plane || !Sphere || !Base || !Spark || !Follower->HasForms() || !Controller->PlayerCameraManager)
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Battle stage assets or camera unavailable"));
		return false;
	}

	Ground->SetStaticMesh(Plane);
	UMaterialInstanceDynamic* Grass = UMaterialInstanceDynamic::Create(Base, this);
	Grass->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.32f, 0.62f, 0.18f));
	Ground->SetMaterial(0, Grass);
	Hills->SetStaticMesh(Sphere);
	GrassBlades->SetStaticMesh(Sphere);
	UMaterialInstanceDynamic* Leaf = UMaterialInstanceDynamic::Create(Base, this);
	Leaf->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.2f, 0.48f, 0.13f));
	Hills->SetMaterial(0, Leaf);
	GrassBlades->SetMaterial(0, Leaf);
	GrassBlades->SetCastShadow(false);
	FRandomStream Landscape(813);
	for (int32 I = -3; I <= 3; ++I)
	{
		const float Height = Landscape.FRandRange(2.f, 4.5f);
		Hills->AddInstance(FTransform(FRotator::ZeroRotator, FVector(-1850, I * 510, -60), FVector(12, 14, Height)));
	}
	TArray<FTransform> Blades;
	for (int32 I = 0; I < 300; ++I)
	{
		const float X = Landscape.FRandRange(-850.f, 320.f);
		const float Y = Landscape.FRandRange(-480.f, 480.f);
		if (FMath::Abs(X) < 120 && FMath::Abs(Y) < 200) continue;
		for (int32 J = -1; J <= 1; ++J)
		{
			Blades.Emplace(FRotator(0, 0, 32 * J), FVector(X, Y + 2 * J, 0),
				FVector(0.018, 0.024, Landscape.FRandRange(0.08f, 0.19f)));
		}
	}
	GrassBlades->AddInstances(Blades, false, false, false);
	Projectile->SetStaticMesh(Sphere);
	Projectile->SetMaterial(0, Spark);
	const EPetForm Form = Follower->GetForm();
	PetModel->SetSkeletalMeshAsset(Follower->FormMesh(Form));
	PetModel->PlayAnimation(Follower->FormIdle(Form), true);
	Weapon->SetStaticMesh(Follower->GetWeapon()->GetStaticMesh());
	APetFollower::FitWeapon(Weapon, PetModel, Form);
	if (Form == EPetForm::Werewolf || Form == EPetForm::CyborgWerewolf)
	{
		// Leave the top and bottom quarters clear for status and move cards at 16:9.
		Camera->SetRelativeLocationAndRotation(FVector(950, 0, 175), FRotator(-5, 180, 0));
	}
	SlimeModel->SetSkeletalMeshAsset(Enemy->GetMesh()->GetSkeletalMeshAsset());

	PC = Controller;
	bStarted = true;
	Pet = Follower;
	Slime = Enemy;
	OldView = PC->GetViewTarget();
	bPetHidden = Pet->IsHidden();
	Pet->SetActorHiddenInGame(true);
	bMoveCamera = GetWorld()->bIsCameraMoveableWhenPaused;
	GetWorld()->bIsCameraMoveableWhenPaused = true;
	bDebug = GEngine->bEnableOnScreenDebugMessagesDisplay;
	GEngine->bEnableOnScreenDebugMessagesDisplay = false;
	if (AHUD* HUD = PC->GetHUD())
	{
		bShowHUD = HUD->bShowHUD;
		HUD->bShowHUD = false;
	}
	PC->SetViewTarget(this);
	PC->PlayerCameraManager->SetGameCameraCutThisFrame();
	Advance(nullptr, 0.f, 0.f);
	return true;
}

void APetBattleStage::Advance(const PetBattle::FEvent* Event, float Progress, float Delta)
{
	using namespace PetBattle;
	Clock += Delta;
	const float Pulse = FMath::Sin(PI * Progress);
	const bool bUse = Event && Event->Type == EEvent::Use;
	const bool bHit = Event && Event->Type == EEvent::Damage;
	const bool bFall = Event && Event->Type == EEvent::Faint;
	const int32 Side = Event ? Event->Side : INDEX_NONE;
	const bool bMelee = bUse && Move(Event->State.Side[Side].Species, Event->Index).bNear;
	if (bFall)
	{
		Fallen = Side;
	}
	if (Event)
	{
		const float Target = Event->State.bNear ? 100.f : 155.f;
		Distance = Event->Type == EEvent::Range
			? FMath::Lerp(255.f - Target, Target, FMath::SmoothStep(0.f, 1.f, Progress)) : Target;
	}

	const FVector Axis = FVector(0.48, 0.88, 0).GetSafeNormal();
	Projectile->SetVisibility(bUse && !bMelee);
	if (bUse && !bMelee)
	{
		const float Along = (Side ? -1.f : 1.f) * (1.f - 2.f * Progress);
		Projectile->SetRelativeLocation(Axis * (Distance - 32.f) * Along + FVector(0, 0, 40 + 22 * Pulse));
		Projectile->SetRelativeScale3D(FVector(0.18f * Pulse));
	}
	for (int32 I = 0; I < 2; ++I)
	{
		const FVector Out = I ? -Axis : Axis;
		FVector Pos = Out * Distance;
		FRotator Rot(0, (-Out).Rotation().Yaw - 90, 0);
		if (Side == I && bMelee)
		{
			Pos -= Out * ((2.f * Distance - 90.f) * Pulse);
			Pos.Z += 22.f * Pulse;
			Rot.Roll += 14.f * Pulse;
		}
		if (Side == I && bHit)
		{
			Pos += Out * (18.f * Pulse);
			Rot.Pitch += 12.f * FMath::Sin(Progress * 6.f * PI) * (1.f - Progress);
		}
		if (I == 0 && Fallen == 0)
		{
			const float Fall = bFall ? FMath::SmoothStep(0.f, 1.f, Progress) : 1.f;
			// The two-legged forms fall away from the spear hand so it stays above ground.
			Rot.Pitch += (Pet->GetForm() >= EPetForm::Werewolf ? -85.f : 85.f) * Fall;
			Pos.Z += 16.f * Fall;
		}
		(I ? SlimeModel : PetModel)->SetRelativeLocationAndRotation(Pos, Rot);
	}

	int32 Next = APetSlime::Idle;
	if (Fallen == 1) Next = APetSlime::Faint;
	else if (Side == 1 && bHit) Next = APetSlime::HitReact;
	else if (Side == 1 && bUse) Next = bMelee ? APetSlime::Attack : APetSlime::Spit;
	else if (Event && Event->Type == EEvent::Range) Next = APetSlime::Walk;
	const bool bLoop = Next == APetSlime::Idle || Next == APetSlime::Walk;
	UAnimSequence* Sequence = Slime->Clips[Next];
	if (Next != Clip)
	{
		SlimeModel->PlayAnimation(Sequence, bLoop);
		Clip = Next;
	}
	// World delta is zero during pause. Sample both poses from the real-time ticker.
	const float Length = Sequence->GetPlayLength();
	SlimeModel->SetPosition(bLoop ? FMath::Fmod(Clock, FMath::Max(Length, 0.001f))
		: Length * (Fallen == 1 && !bFall ? 1.f : Progress), false);
	PetModel->SetPosition(FMath::Fmod(Clock, FMath::Max(0.001f, Pet->FormIdle(Pet->GetForm())->GetPlayLength())), false);
	for (USkeletalMeshComponent* Model : {PetModel.Get(), SlimeModel.Get()})
	{
		Model->TickAnimation(0.f, false);
		Model->RefreshBoneTransforms();
	}
	PC->PlayerCameraManager->UpdateCamera(0.f);
}

void APetBattleStage::EndPlay(const EEndPlayReason::Type Reason)
{
	if (bStarted)
	{
		GetWorld()->bIsCameraMoveableWhenPaused = bMoveCamera;
		if (GEngine) GEngine->bEnableOnScreenDebugMessagesDisplay = bDebug;
		if (Pet.IsValid()) Pet->SetActorHiddenInGame(bPetHidden);
		if (PC.IsValid())
		{
			if (AHUD* HUD = PC->GetHUD()) HUD->bShowHUD = bShowHUD;
			PC->SetViewTarget(OldView.IsValid() ? OldView.Get() : PC->GetPawn());
			if (APlayerCameraManager* Manager = PC->PlayerCameraManager)
			{
				Manager->StopCameraFade();
				Manager->SetGameCameraCutThisFrame();
				Manager->UpdateCamera(0.f);
			}
		}
	}
	Super::EndPlay(Reason);
}
