import { describe, expect, it } from "vitest";
import {
  gravityIntervalMs,
  hardDropScore,
  levelFromLines,
  lineClearScore,
  softDropScore,
} from "../src/game/scoring";

describe("scoring", () => {
  it("uses guideline line-clear values multiplied by level", () => {
    expect(lineClearScore(1, 1)).toBe(100);
    expect(lineClearScore(2, 2)).toBe(600);
    expect(lineClearScore(3, 1)).toBe(500);
    expect(lineClearScore(4, 3)).toBe(2400);
    expect(lineClearScore(0, 5)).toBe(0);
  });

  it("raises the level every 10 lines", () => {
    expect(levelFromLines(0)).toBe(1);
    expect(levelFromLines(9)).toBe(1);
    expect(levelFromLines(10)).toBe(2);
    expect(levelFromLines(25)).toBe(3);
  });

  it("awards 1 point per soft-drop cell and 2 per hard-drop cell", () => {
    expect(softDropScore(3)).toBe(3);
    expect(hardDropScore(4)).toBe(8);
  });

  it("speeds up gravity as the level increases", () => {
    expect(gravityIntervalMs(1)).toBeGreaterThan(gravityIntervalMs(5));
    expect(gravityIntervalMs(5)).toBeGreaterThan(gravityIntervalMs(10));
    expect(gravityIntervalMs(20)).toBe(0);
  });
});
