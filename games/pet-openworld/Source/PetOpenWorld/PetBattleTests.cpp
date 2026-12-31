#include "PetBattle.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

namespace PetBattle
{
	IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDamageTest, "PetOpenWorld.Battle.DamageAndRange",
		EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

	bool FDamageTest::RunTest(const FString&)
	{
		FState State;
		TestEqual(TEXT("far bite"), Damage(State, 0, 0, 1.f), 9);
		TestEqual(TEXT("far roar"), Damage(State, 0, 2, 0.95f), 15);
		TestEqual(TEXT("pounce closes before hit"), Damage(State, 0, 1, 1.f), 11);
		FRandomStream Random(7);
		const auto Events = Turn(State, 1, 3, Random);
		if (!TestEqual(TEXT("two range changes"), Events.Num(), 6)) return false;
		TestTrue(TEXT("close first"), Events[1].Type == EEvent::Range && Events[1].State.bNear
			&& Events[1].State.Side[1].HP == 70 && Events[2].Amount >= 10);
		TestTrue(TEXT("retreat first"), Events[4].Type == EEvent::Range && !Events[4].State.bNear
			&& Events[5].Amount >= 8);
		return true;
	}

	IMPLEMENT_SIMPLE_AUTOMATION_TEST(FMentalTest, "PetOpenWorld.Battle.MPAndShaken",
		EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

	bool FMentalTest::RunTest(const FString&)
	{
		FState State;
		FRandomStream Random(5);
		State.Side[0].MP = 3;
		TestTrue(TEXT("one option"), !State.Side[0].CanUse(Rest) && State.Side[0].CanUse(3));
		TestTrue(TEXT("reject overspend"), Turn(State, 0, 2, Random).IsEmpty());
		Turn(State, 3, 2, Random);
		TestTrue(TEXT("spent last MP"), State.Side[0].Shaken() && Choose(State, 0, Random) == Rest);
		TestEqual(TEXT("shaken spit"), Damage(State, 1, 2, 1.f), 22);
		Turn(State, Rest, 2, Random);
		TestEqual(TEXT("recover 40%"), State.Side[0].MP, 16);
		TestEqual(TEXT("normal spit"), Damage(State, 1, 2, 1.f), 18);

		for (int32 MP : {8, 11})
		{
			FState Match;
			Match.Side[1].MP = MP;
			const auto Events = Turn(Match, 2, 1, Random);
			TestTrue(TEXT("recheck even with a cheaper move available"), !Events.IsEmpty()
				&& Events.Last().Type == EEvent::Rest && Match.Side[1].MP == MP - 8 + 12);
			TestEqual(TEXT("no counterattack"), Match.Side[0].HP, 60);
			TestEqual(TEXT("shaken event"), Events.ContainsByPredicate([](const FEvent& Event)
				{ return Event.Type == EEvent::Shaken && Event.State.Side[1].Shaken(); }), MP == 8);
		}
		return true;
	}

	IMPLEMENT_SIMPLE_AUTOMATION_TEST(FOrderTest, "PetOpenWorld.Battle.OrderAndKO",
		EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

	bool FOrderTest::RunTest(const FString&)
	{
		FRandomStream Random(31);
		FState Match;
		Match.Side[1].HP = 1;
		const auto Events = Turn(Match, 0, 0, Random);
		TestTrue(TEXT("KO cancels reply"), Events.Num() == 3 && Events.Last().Type == EEvent::Faint
			&& Match.Side[1].MP == 30 && Match.Side[0].HP == 60);
		int32 Mask = 0;
		for (int32 I = 0; I < 32; ++I)
		{
			FState Tie;
			Tie.Side[1] = FFighter(ESpecies::Dog);
			const auto Both = Turn(Tie, 0, 0, Random);
			if (Both.IsEmpty()) return false;
			Mask |= 1 << Both[0].Side;
		}
		TestEqual(TEXT("both tie orders"), Mask, 3);
		Match = FState();
		Match.Side[1] = FFighter(ESpecies::Wolf);
		const auto Reverse = Turn(Match, 0, 0, Random);
		return TestTrue(TEXT("faster opponent"), !Reverse.IsEmpty() && Reverse[0].Side == 1);
	}

	IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSimulationTest, "PetOpenWorld.Battle.Simulation",
		EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

	bool FSimulationTest::RunTest(const FString&)
	{
		for (ESpecies Species : {ESpecies::Dog, ESpecies::Wolf, ESpecies::Werewolf, ESpecies::CyborgWerewolf})
		{
			int32 Wins = 0;
			constexpr int32 Count = 4096;
			for (int32 Seed = 0; Seed < Count; ++Seed)
			{
				FRandomStream Random(Seed);
				FState Match;
				Match.Side[0] = FFighter(Species);
				for (int32 N = 0; N < 100 && !Match.Finished(); ++N)
				{
					const int32 Player = Choose(Match, 0, Random);
					const int32 Enemy = Choose(Match, 1, Random);
					Turn(Match, Player, Enemy, Random);
				}
				if (!Match.Finished())
				{
					AddError(FString::Printf(TEXT("%s seed=%d timeout"), Stats(Species).Name, Seed));
					return false;
				}
				Wins += Match.Side[0].HP > 0;
			}
			AddInfo(FString::Printf(TEXT("%s finished=%d wins=%d rate=%.2f%%"), Stats(Species).Name,
				Count, Wins, 100.0 * Wins / Count));
		}
		return true;
	}
}
#endif
