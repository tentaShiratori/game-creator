#pragma once

#include "CoreMinimal.h"

namespace PetBattle
{
	enum class ESpecies { Dog, Wolf, Werewolf, CyborgWerewolf, Slime, Count };
	enum class EEffect { None, Close, Retreat, Drain };
	enum class EEvent { Use, Range, Damage, Drain, Shaken, Rest, Faint };

	struct FStats
	{
		const TCHAR* Name;
		int32 H, M, A, B, C, D, S;
	};

	struct FMove
	{
		const TCHAR* Name;
		bool bNear;
		int32 Power, Cost;
		EEffect Effect = EEffect::None;
	};

	const FStats& Stats(ESpecies Species);
	const FMove& Move(ESpecies Species, int32 Index);
	constexpr int32 Rest = INDEX_NONE;

	struct FFighter
	{
		explicit FFighter(ESpecies InSpecies)
			: Species(InSpecies), HP(Stats(Species).H), MP(Stats(Species).M) {}

		ESpecies Species;
		int32 HP, MP;
		bool CanUse(int32 Index) const;
		bool Shaken() const { return MP == 0; }
	};

	struct FState
	{
		FFighter Side[2] = { FFighter(ESpecies::Dog), FFighter(ESpecies::Slime) };
		bool bNear = false;
		bool Finished() const { return !Side[0].HP || !Side[1].HP; }
	};

	struct FEvent
	{
		EEvent Type;
		int32 Side, Index, Amount;
		FState State;
	};

	bool HasAdvantage(const FMove& Skill, bool bNear);
	int32 Damage(const FState& State, int32 Side, int32 Index, float Roll);
	int32 Choose(const FState& State, int32 Side, FRandomStream& Random);
	TArray<FEvent> Turn(FState& State, int32 PlayerMove, int32 EnemyMove, FRandomStream& Random);
}
