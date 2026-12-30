#include "PlayerBoyAnimInstance.h"

#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AnimSequence.h"
#include "AnimationRuntime.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Misc/PackageName.h"
#include "PetOpenWorld.h"

namespace
{
	enum class EBoyMotion : uint8 { Idle, Walk, Jog, Jump, Fall, Land, Count };

	const TCHAR* const ClipNames[] = {
		TEXT("MM_Idle"), TEXT("MF_Unarmed_Walk_Fwd"), TEXT("MF_Unarmed_Jog_Fwd"),
		TEXT("MM_Jump"), TEXT("MM_Fall_Loop"), TEXT("MM_Land")
	};
	static_assert(UE_ARRAY_COUNT(ClipNames) == static_cast<int32>(EBoyMotion::Count));

	struct FBoySample
	{
		const UAnimSequence* Clip = nullptr;
		float Time = 0.f;
		bool bLoop = false;

		void Advance(float Delta)
		{
			if (Clip && Clip->GetPlayLength() > 0.f)
			{
				const float Length = Clip->GetPlayLength();
				Time = bLoop ? FMath::Fmod(Time + Delta, Length) : FMath::Min(Time + Delta, Length);
			}
		}

		void Sample(FAnimationPoseData& Pose) const
		{
			Clip->GetAnimationPose(Pose, FAnimExtractContext(Time, false, {}, bLoop));
		}
	};
}

struct FPlayerBoyAnimProxy final : public FAnimInstanceProxy
{
	explicit FPlayerBoyAnimProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	virtual void PreUpdate(UAnimInstance* Instance, float DeltaSeconds) override
	{
		FAnimInstanceProxy::PreUpdate(Instance, DeltaSeconds);
		const ACharacter* Character = Cast<ACharacter>(Instance->TryGetPawnOwner());
		const FVector Velocity = Character ? Character->GetVelocity() : FVector::ZeroVector;
		const float Speed = Velocity.Size2D();
		const bool bAirborne = Character && Character->GetCharacterMovement()->IsFalling();
		EBoyMotion Next = EBoyMotion::Idle;
		if (bAirborne)
		{
			Next = Velocity.Z > 0.f ? EBoyMotion::Jump : EBoyMotion::Fall;
		}
		else if (bWasAirborne || (Motion == EBoyMotion::Land && Current.Time < 0.14f && Current.Clip
			&& Current.Time < Current.Clip->GetPlayLength()))
		{
			Next = EBoyMotion::Land;
		}
		else if (Speed > 5.f)
		{
			Next = Speed > (Motion == EBoyMotion::Jog ? 185.f : 225.f) ? EBoyMotion::Jog : EBoyMotion::Walk;
		}
		bWasAirborne = bAirborne;

		if (!Current.Clip || Next != Motion)
		{
			Previous = Current;
			Motion = Next;
			const auto& Clips = GetDefault<UPlayerBoyAnimInstance>()->Clips;
			Current = { Clips[static_cast<int32>(Motion)].Get(), 0.f,
				Motion != EBoyMotion::Jump && Motion != EBoyMotion::Land };
			Blend = Previous.Clip ? 0.f : 1.f;
		}
		float Rate = 1.f;
		if (Motion == EBoyMotion::Walk)
		{
			Rate = FMath::Clamp(Speed / 125.f, 0.65f, 1.5f);
		}
		else if (Motion == EBoyMotion::Jog)
		{
			Rate = FMath::Clamp(Speed / 370.f, 0.8f, 1.75f);
		}
		Current.Advance(DeltaSeconds * Rate);
		Previous.Advance(DeltaSeconds);
		Blend = FMath::Min(1.f, Blend + DeltaSeconds / 0.1f);
	}

	virtual bool Evaluate(FPoseContext& Output) override
	{
		Output.ResetToRefPose();
		if (Current.Clip)
		{
			FAnimationPoseData Pose(Output);
			Current.Sample(Pose);
			if (Blend < 1.f && Previous.Clip)
			{
				FPoseContext OldOutput(Output);
				OldOutput.ResetToRefPose();
				FAnimationPoseData OldPose(OldOutput);
				Previous.Sample(OldPose);
				FAnimationRuntime::BlendTwoPosesTogetherInPlace(Pose, OldPose, Blend);
			}
		}
		return true;
	}

	FBoySample Previous;
	FBoySample Current;
	EBoyMotion Motion = EBoyMotion::Idle;
	float Blend = 1.f;
	bool bWasAirborne = false;
};

UPlayerBoyAnimInstance::UPlayerBoyAnimInstance(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	// The editor loads the native class before the first batch retarget has run.
	if (HasAnyFlags(RF_ClassDefaultObject))
	{
		for (const TCHAR* Name : ClipNames)
		{
			const FString Package = FString(TEXT("/Game/Characters/Boy/Anims/")) + Name;
			UAnimSequence* Clip = FPackageName::DoesPackageExist(Package)
				? LoadObject<UAnimSequence>(nullptr, *(Package + TEXT(".") + Name)) : nullptr;
			Clips.Add(Clip);
			if (!Clip && !IsRunningCommandlet())
			{
				UE_LOG(LogPetOpenWorld, Warning, TEXT("Missing boy animation %s"), *Package);
			}
		}
	}
}

FString UPlayerBoyAnimInstance::MissingClipName()
{
	const auto& Loaded = GetDefault<UPlayerBoyAnimInstance>()->Clips;
	for (int32 Index = 0; Index < static_cast<int32>(EBoyMotion::Count); ++Index)
	{
		if (!Loaded.IsValidIndex(Index) || !IsValid(Loaded[Index].Get()) || Loaded[Index]->GetPlayLength() <= 0.f)
		{
			return ClipNames[Index];
		}
	}
	return FString();
}

FAnimInstanceProxy* UPlayerBoyAnimInstance::CreateAnimInstanceProxy()
{
	return new FPlayerBoyAnimProxy(this);
}

void UPlayerBoyAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete InProxy;
}
