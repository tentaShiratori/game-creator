#include "PetEvolutionStage.h"

#include "PetFollower.h"
#include "PetOpenWorld.h"
#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace
{
	/** How each form is framed on the stage. */
	struct FStageForm
	{
		/** Body height relative to the wolf, used to blend sizes while morphing. */
		float Size;
		float Focus;
		float Distance;
	};

	FStageForm StageForm(EPetForm Form)
	{
		switch (Form)
		{
		case EPetForm::Dog: return { 0.74f, 37.f, 355.f };
		case EPetForm::Wolf: return { 1.f, 52.f, 398.f };
		case EPetForm::Werewolf: return { 1.61f, 96.f, 600.f };
		default: return { 1.61f, 120.f, 750.f };  // Leaves room for the spear.
		}
	}

	const FVector KeyPlace(150, -90, 195);
	const FVector RimPlace(-105, 70, 135);
	constexpr float KeyLumens = 350.f;
	constexpr float RimLumens = 460.f;
}

APetEvolutionStage::APetEvolutionStage()
	: From(EPetForm::Dog), To(EPetForm::Dog)
{
	SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Origin")));
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(RootComponent);
	Camera->bConstrainAspectRatio = false;
	Camera->SetFieldOfView(44.f);
	FPostProcessSettings& Post = Camera->PostProcessSettings;
	Post.bOverride_AutoExposureMethod = true;
	Post.AutoExposureMethod = AEM_Manual;
	Post.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
	Post.AutoExposureApplyPhysicalCameraExposure = false;
	Post.bOverride_AutoExposureBias = true;
	Post.AutoExposureBias = -1.f;
	Post.bOverride_MotionBlurAmount = true;
	Post.MotionBlurAmount = 0.f;
	Post.bOverride_BloomIntensity = true;
	Post.BloomIntensity = 0.65f;

	Display = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Form"));
	Weapon = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Weapon"));
	Shell = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Void"));
	Rings = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Circuit"));
	Sparks = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Sparks"));
	UMeshComponent* Parts[] = { Display.Get(), Weapon.Get(), Shell.Get(), Rings.Get(), Sparks.Get() };
	for (UMeshComponent* Part : Parts)
	{
		Part->SetupAttachment(RootComponent);
		Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->SetCastShadow(false);
		Part->SetCanEverAffectNavigation(false);
	}
	Weapon->SetVisibility(false);
	Display->SetTickableWhenPaused(true);

	Key = CreateDefaultSubobject<UPointLightComponent>(TEXT("Key"));
	Key->SetupAttachment(RootComponent);
	Key->SetMobility(EComponentMobility::Movable);
	Key->SetIntensityUnits(ELightUnits::Lumens);
	Key->SetCastShadows(false);
	Rim = CreateDefaultSubobject<UPointLightComponent>(TEXT("Rim"));
	Rim->SetupAttachment(RootComponent);
	Rim->SetLightColor(FLinearColor(0.2f, 0.65f, 1.f));
	Rim->SetMobility(EComponentMobility::Movable);
	Rim->SetIntensityUnits(ELightUnits::Lumens);
	Rim->SetCastShadows(false);
}

bool APetEvolutionStage::Start(APlayerController* Controller, APetFollower* Follower, EPetForm Target)
{
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* Back = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Evolution/M_Void.M_Void"));
	UMaterialInterface* Lines = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Evolution/M_Circuit.M_Circuit"));
	UMaterialInterface* Stars = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Evolution/M_Spark.M_Spark"));
	UMaterialInterface* Glow = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Evolution/M_Aura.M_Aura"));
	if (!Cube || !Back || !Lines || !Stars || !Glow || !Follower || !Follower->HasForms()
		|| !Controller || !Controller->PlayerCameraManager)
	{
		UE_LOG(LogPetOpenWorld, Error, TEXT("Evolution unavailable. Check the pet and evolution assets."));
		return false;
	}

	PC = Controller;
	Pet = Follower;
	From = Pet->GetForm();
	To = Target;
	Weapon->SetStaticMesh(Pet->GetWeapon()->GetStaticMesh());
	bPetHidden = Pet->IsHidden();
	OldView = PC->GetViewTarget();
	bMoveCamera = GetWorld()->bIsCameraMoveableWhenPaused;
	GetWorld()->bIsCameraMoveableWhenPaused = true;
	bDebug = GEngine->bEnableOnScreenDebugMessagesDisplay;
	GEngine->bEnableOnScreenDebugMessagesDisplay = false;
	if (AHUD* HUD = PC->GetHUD())
	{
		bShowHUD = HUD->bShowHUD;
		HUD->bShowHUD = false;
	}
	Pet->SetActorHiddenInGame(true);
	Shell->SetStaticMesh(Cube);
	Rings->SetStaticMesh(Cube);
	Sparks->SetStaticMesh(Cube);
	Sky = UMaterialInstanceDynamic::Create(Back, this);
	Aura = UMaterialInstanceDynamic::Create(Glow, this);
	Shell->SetMaterial(0, Sky);
	Rings->SetMaterial(0, Lines);
	Sparks->SetMaterial(0, Stars);
	ShowForm(From);
	bStarted = true;
	PC->SetViewTarget(this);
	PC->PlayerCameraManager->SetGameCameraCutThisFrame();
	Advance(0.f);
	return true;
}

void APetEvolutionStage::ShowForm(EPetForm Form)
{
	Display->SetSkeletalMeshAsset(Pet->FormMesh(Form));
	Display->PlayAnimation(Pet->FormIdle(Form), true);
	Display->SetOverlayMaterial(Aura);
	Weapon->SetOverlayMaterial(Aura);
	APetFollower::FitWeapon(Weapon, Display, Form);
}

void APetEvolutionStage::DrawEnergy(float Time, float Charge, float Burst)
{
	TArray<FTransform> Lines;
	TArray<FTransform> Dust;
	for (int32 Band = 0; Band < 5; ++Band)
	{
		const float Lift = Band < 2 ? 0.f : FMath::Frac(Time * 0.36f + Band / 3.f);
		const float Radius = Band == 0 ? 82.f : Band == 1 ? 99.f : 89.f + 100.f * Burst;
		const float Z = Band < 2 ? -1.f : 172.f * Lift;
		for (int32 I = 0; I < 72; ++I)
		{
			const float Angle = I * 5.f + Time * (Band % 2 ? -42.f : 32.f) * (1.f + Band);
			const FRotator Rot(0, Angle, 0);
			const float Width = Band < 2 ? (Band == 1 && I % 3 == 0 ? 6.f : 1.3f)
				: (0.05f + Charge) * FMath::Sin(PI * Lift);
			Lines.Emplace(Rot, Rot.Vector() * Radius + FVector(0, 0, Z),
				FVector(Width, Band == 1 ? 1.2f : I % 9 == 0 ? 2.f : 7.f, Band < 2 ? 0.6f : Width) / 100.f);
		}
	}

	FRandomStream Random(97);
	for (int32 I = 0; I < 185; ++I)
	{
		const float Phase = Random.FRand();
		const float Height = FMath::Frac(Phase + Time * Random.FRandRange(0.12f, 0.42f) + Charge * 0.3f);
		const float Angle = I * 137.5f + Time * 19.f;
		const float Radius = Random.FRandRange(87.f, 255.f) + Burst * 145.f;
		const FVector Position = FRotator(0, Angle, 0).Vector() * Radius + FVector(0, 0, Height * 300.f - 70.f);
		// Camera looks down -X. Fade foreground streaks out before they cross the silhouette.
		const float Clearance = Position.X <= 0.0 ? 1.f
			: FMath::SmoothStep(65.f, 85.f, static_cast<float>(FMath::Abs(Position.Y)));
		const float Size = (0.35f + Phase) * (0.6f + Charge) * Clearance;
		Dust.Emplace(FRotator(0, Angle, 0), Position,
			FVector(Size, Size, Size * (I % 4 ? 1.f : 5.f + 20.f * Charge)) / 100.f);
	}

	auto Update = [](UInstancedStaticMeshComponent* Part, const TArray<FTransform>& Transforms)
	{
		if (Part->GetInstanceCount() == 0)
		{
			Part->AddInstances(Transforms, false, false, false);
		}
		else
		{
			Part->BatchUpdateInstancesTransforms(0, Transforms, false, true, true);
		}
	};
	Update(Rings, Lines);
	Update(Sparks, Dust);
}

void APetEvolutionStage::Advance(float Seconds)
{
	if (!Pet.IsValid() || !PC.IsValid())
	{
		Destroy();
		return;
	}

	if (!bSwapped && Seconds >= 3.75f)
	{
		bSwapped = Pet->SetForm(To);
		ShowForm(Pet->GetForm());
	}

	auto Ease = [Seconds](float From, float To) { return FMath::SmoothStep(From, To, Seconds); };
	const float Charge = Ease(0.4f, 3.7f) - Ease(4.1f, 5.9f);
	const float Burst = Ease(4.65f, 5.45f);
	const float Glow = Ease(1.45f, 3.25f) - Ease(4.65f, 5.55f);
	const float Flash = Ease(3.57f, 3.78f) - Ease(3.78f, 4.18f) + 0.58f * (Ease(4.75f, 4.9f) - Ease(4.9f, 5.3f));
	const float Morph = Ease(3.05f, 4.55f);
	const FStageForm A = StageForm(From);
	const FStageForm B = StageForm(To);
	const float Scale = FMath::Lerp(A.Size, B.Size, Morph) / StageForm(Pet->GetForm()).Size;
	Display->SetRelativeScale3D(FVector(Scale));
	Display->SetRelativeLocation(FVector(0, 0, Charge * 18.f));
	const float Turns = Ease(0.25f, 6.05f);
	Display->SetRelativeRotation(FRotator(0, -90.f + 2520.f * Turns + 17.f * (1.f - Ease(0.f, 1.f)), 0));
	Aura->SetScalarParameterValue(TEXT("Glow"), Glow * Glow);
	Sky->SetVectorParameterValue(TEXT("Tint"), FLinearColor(0.04f + Charge, 0.32f + 0.65f * Charge, 1.2f + Charge * 3.f));
	DrawEnergy(Seconds, Charge, Burst);

	// Grow the set with the camera distance so tall forms get the same composition as the wolf.
	const float BaseDistance = FMath::Lerp(A.Distance, B.Distance, Morph);
	const float Room = FMath::Max(1.f, BaseDistance / StageForm(EPetForm::Wolf).Distance);
	Shell->SetRelativeScale3D(FVector(13.f * Room));
	Rings->SetRelativeScale3D(FVector(Room));
	Sparks->SetRelativeScale3D(FVector(Room));
	Key->SetRelativeLocation(KeyPlace * Room);
	Rim->SetRelativeLocation(RimPlace * Room);
	Key->SetIntensity(KeyLumens * Room * Room);
	Rim->SetIntensity(RimLumens * Room * Room);

	const float Focus = FMath::Lerp(A.Focus, B.Focus, Morph) + Charge * 15.f;
	const float Distance = BaseDistance - 45.f * Room * Ease(0.f, 5.85f);
	Camera->SetRelativeLocation(FVector(Distance, 0, Focus + 58.f));
	Camera->SetRelativeRotation(FVector(-Distance, 0, -58.f).Rotation());
	APlayerCameraManager* Manager = PC->PlayerCameraManager;
	Manager->SetManualCameraFade(Seconds < 6.f ? Flash : Ease(6.85f, 7.35f),
		Seconds < 6.f ? FLinearColor::White : FLinearColor::Black, false);
	// The normal camera manager update is skipped by UWorld during pause.
	Manager->UpdateCamera(0.f);
}

void APetEvolutionStage::EndPlay(const EEndPlayReason::Type Reason)
{
	if (bStarted)
	{
		GetWorld()->bIsCameraMoveableWhenPaused = bMoveCamera;
		if (GEngine)
		{
			GEngine->bEnableOnScreenDebugMessagesDisplay = bDebug;
		}
		if (Pet.IsValid())
		{
			Pet->SetActorHiddenInGame(bPetHidden);
		}
		if (PC.IsValid())
		{
			if (AHUD* HUD = PC->GetHUD())
			{
				HUD->bShowHUD = bShowHUD;
			}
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
