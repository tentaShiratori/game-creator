import { describe, expect, it } from "vitest";
import { SevenBag, shuffle } from "../src/game/bag";
import { PIECE_TYPES } from "../src/game/types";

describe("7-bag randomizer", () => {
  it("deals each of the 7 tetrominoes once per bag", () => {
    const bag = new SevenBag(() => 0.3);
    for (let n = 0; n < 20; n += 1) {
      const dealt = Array.from({ length: 7 }, () => bag.next());
      expect(new Set(dealt).size).toBe(7);
      expect([...dealt].sort()).toEqual([...PIECE_TYPES].sort());
    }
  });

  it("peek does not consume pieces", () => {
    const bag = new SevenBag(() => 0.1);
    const preview = bag.peek(3);
    expect(preview).toHaveLength(3);
    expect(bag.next()).toBe(preview[0]);
    expect(bag.peek(2)).toEqual(preview.slice(1));
  });

  it("shuffle keeps the same items", () => {
    const shuffled = shuffle(PIECE_TYPES, () => 0);
    expect([...shuffled].sort()).toEqual([...PIECE_TYPES].sort());
  });
});
