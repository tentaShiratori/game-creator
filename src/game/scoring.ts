import { LINES_PER_LEVEL } from "./constants";

export function lineClearScore(cleared: number, level: number): number {
  switch (cleared) {
    case 1:
      return 100 * level;
    case 2:
      return 300 * level;
    case 3:
      return 500 * level;
    case 4:
      return 800 * level;
    default:
      return 0;
  }
}

export function levelFromLines(lines: number): number {
  return Math.floor(lines / LINES_PER_LEVEL) + 1;
}

/** Guideline gravity: seconds per cell. Level 20+ is treated as 20G. */
export function gravityIntervalMs(level: number): number {
  if (level >= 20) {
    return 0;
  }
  const seconds = (0.8 - (level - 1) * 0.007) ** (level - 1);
  return Math.max(16, seconds * 1000);
}

export function softDropScore(cells: number): number {
  return cells;
}

export function hardDropScore(cells: number): number {
  return cells * 2;
}
