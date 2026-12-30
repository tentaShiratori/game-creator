import { PIECE_TYPES, type PieceType } from "./types";

export type Rng = () => number;

export function shuffle<T>(items: readonly T[], rng: Rng): T[] {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i -= 1) {
    const j = Math.floor(rng() * (i + 1));
    const current = result[i]!;
    result[i] = result[j]!;
    result[j] = current;
  }
  return result;
}

export class SevenBag {
  private queue: PieceType[] = [];
  private readonly rng: Rng;

  constructor(rng: Rng = Math.random) {
    this.rng = rng;
  }

  peek(count: number): PieceType[] {
    this.ensure(count);
    return this.queue.slice(0, count);
  }

  next(): PieceType {
    this.ensure(1);
    return this.queue.shift()!;
  }

  reset(): void {
    this.queue = [];
  }

  private ensure(count: number): void {
    while (this.queue.length < count) {
      this.queue.push(...shuffle(PIECE_TYPES, this.rng));
    }
  }
}
