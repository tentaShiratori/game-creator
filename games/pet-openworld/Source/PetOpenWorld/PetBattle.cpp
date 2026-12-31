#include "PetBattle.h"

namespace PetBattle
{
	const FStats& Stats(ESpecies Species)
	{
		static const FStats Table[] = {
			{TEXT("犬"), 60,40,55,45,45,45,55},
			{TEXT("オオカミ"), 80,50,75,60,60,55,70},
			{TEXT("人狼"), 100,60,95,75,75,70,80},
			{TEXT("サイボーグ人狼"), 120,70,115,95,95,85,90},
			{TEXT("スライム"), 70,30,45,60,50,35,35}
		};
		static_assert(UE_ARRAY_COUNT(Table) == static_cast<int32>(ESpecies::Count));
		return Table[static_cast<int32>(Species)];
	}

	const FMove& Move(ESpecies Species, int32 Index)
	{
		static const FMove Pet[] = {
			{TEXT("かみつく"), true, 60, 6},
			{TEXT("とびかかる"), true, 40, 4, EEffect::Close},
			{TEXT("ほえる"), false, 40, 5, EEffect::Drain},
			{TEXT("すなかけ"), false, 30, 3, EEffect::Retreat}
		};
		static const FMove Slime[] = {
			{TEXT("たいあたり"), true, 40, 4, EEffect::Close},
			{TEXT("のしかかり"), true, 60, 7},
			{TEXT("酸とばし"), false, 50, 5},
			{TEXT("はねてさがる"), false, 25, 3, EEffect::Retreat}
		};
		check(Index >= 0 && Index < 4);
		return Species == ESpecies::Slime ? Slime[Index] : Pet[Index];
	}

	bool FFighter::CanUse(int32 Index) const
	{
		if (Index == Rest)
		{
			return !CanUse(0) && !CanUse(1) && !CanUse(2) && !CanUse(3);
		}
		return Index >= 0 && Index < 4 && MP >= Move(Species, Index).Cost;
	}

	static bool NextRange(bool bNear, EEffect Effect)
	{
		return Effect == EEffect::Close || (bNear && Effect != EEffect::Retreat);
	}

	bool HasAdvantage(const FMove& Skill, bool bNear)
	{
		return Skill.bNear == NextRange(bNear, Skill.Effect);
	}

	static double Power(const FState& State, int32 Side, int32 Index)
	{
		const FStats& Attacker = Stats(State.Side[Side].Species);
		const FFighter& Target = State.Side[1 - Side];
		const FStats& Defender = Stats(Target.Species);
		const FMove& Skill = Move(State.Side[Side].Species, Index);
		const double Ratio = Skill.bNear ? double(Attacker.A) / Defender.B : double(Attacker.C) / Defender.D;
		const bool bMatch = HasAdvantage(Skill, State.bNear);
		return Skill.Power * Ratio * 0.25 * (bMatch ? 1.3 : 0.7) * (Target.Shaken() ? 1.25 : 1.0);
	}

	int32 Damage(const FState& State, int32 Side, int32 Index, float Roll)
	{
		return FMath::Max(1, FMath::FloorToInt32(Power(State, Side, Index) * Roll));
	}

	int32 Choose(const FState& State, int32 Side, FRandomStream& Random)
	{
		double Weights[4] = {};
		double Total = 0;
		int32 Last = Rest;
		for (int32 I = 0; I < 4; ++I)
		{
			if (!State.Side[Side].CanUse(I))
			{
				continue;
			}
			Last = I;
			// E[damage] = sum of P(damage >= n), including rounding and the minimum.
			const double Max = Power(State, Side, I);
			Weights[I] = 1;
			for (int32 N = 2; N <= Max; ++N)
			{
				Weights[I] += FMath::Min(1.0, (Max - N) / (0.1 * Max));
			}
			Total += Weights[I];
		}
		double Pick = Random.FRand() * Total;
		for (int32 I = 0; I < 4; ++I)
		{
			Pick -= Weights[I];
			if (Pick < 0)
			{
				return I;
			}
		}
		return Last;
	}

	TArray<FEvent> Turn(FState& State, int32 PlayerMove, int32 EnemyMove, FRandomStream& Random)
	{
		TArray<FEvent> Events;
		if (State.Finished() || !State.Side[0].CanUse(PlayerMove) || !State.Side[1].CanUse(EnemyMove))
		{
			return Events;
		}
		const int32 Speed = Stats(State.Side[0].Species).S - Stats(State.Side[1].Species).S;
		const int32 First = Speed == 0 ? Random.RandRange(0, 1) : (Speed > 0 ? 0 : 1);
		for (int32 Side : {First, 1 - First})
		{
			FFighter& User = State.Side[Side];
			FFighter& Target = State.Side[1 - Side];
			const int32 Index = Side == 0 ? PlayerMove : EnemyMove;
			auto Emit = [&](EEvent Type, int32 Who, int32 Amount = 0)
			{
				Events.Add(FEvent{Type, Who, Index, Amount, State});
			};
			if (Index == Rest || !User.CanUse(Index))
			{
				const int32 Gain = FMath::Min(Stats(User.Species).M * 2 / 5, Stats(User.Species).M - User.MP);
				User.MP += Gain;
				Emit(EEvent::Rest, Side, Gain);
				continue;
			}
			const FMove& Skill = Move(User.Species, Index);
			User.MP -= Skill.Cost;
			Emit(EEvent::Use, Side, Skill.Cost);
			if (User.Shaken())
			{
				Emit(EEvent::Shaken, Side);
			}
			if (State.bNear != NextRange(State.bNear, Skill.Effect))
			{
				State.bNear = !State.bNear;
				Emit(EEvent::Range, Side);
			}
			const int32 Loss = FMath::Min(Target.HP, Damage(State, Side, Index, Random.FRandRange(0.9f, 1.f)));
			Target.HP -= Loss;
			Emit(EEvent::Damage, 1 - Side, Loss);
			if (!Target.HP)
			{
				Emit(EEvent::Faint, 1 - Side);
				break;
			}
			if (Skill.Effect == EEffect::Drain && Target.MP > 0)
			{
				const int32 Drain = FMath::Min(8, Target.MP);
				Target.MP -= Drain;
				Emit(EEvent::Drain, 1 - Side, Drain);
				if (Target.Shaken())
				{
					Emit(EEvent::Shaken, 1 - Side);
				}
			}
		}
		return Events;
	}
}
