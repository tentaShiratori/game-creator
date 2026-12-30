import { describe, expect, it } from "vitest";
import { createEmptyBoard } from "../src/game/board";
import { TetrisGame } from "../src/game/tetris";
import { wallKicks } from "../src/game/srs";

describe("SRS rotation", () => {
  it("returns five JLSTZ kick offsets for a quarter turn", () => {
    expect(wallKicks("T", 0, 1)).toHaveLength(5);
    expect(wallKicks("I", 0, 1)).toHaveLength(5);
    expect(wallKicks("O", 0, 1)).toEqual([[0, 0]]);
  });

  it("kicks a T piece off the left wall", () => {
    const game = new TetrisGame({ rng: () => 0 });
    game.setBoard(createEmptyBoard());
    game.setActive({ type: "I", rotation: 1, x: -2, y: 5 });
    expect(game.rotateCw()).toBe(true);
    const active = game.snapshot().active;
    expect(active?.rotation).toBe(2);
    expect(active?.x).toBeGreaterThanOrEqual(-1);
  });

  it("rotates a piece in open space without moving the origin", () => {
    const game = new TetrisGame({ rng: () => 0 });
    game.setActive({ type: "T", rotation: 0, x: 3, y: 5 });
    expect(game.rotateCw()).toBe(true);
    expect(game.snapshot().active).toEqual({ type: "T", rotation: 1, x: 3, y: 5 });
    expect(game.rotateCcw()).toBe(true);
    expect(game.snapshot().active).toEqual({ type: "T", rotation: 0, x: 3, y: 5 });
  });

  it("fails rotation when every kick is blocked", () => {
    const game = new TetrisGame({ rng: () => 0 });
    const board = createEmptyBoard();
    for (let y = 0; y < board.length; y += 1) {
      for (let x = 0; x < board[0]!.length; x += 1) {
        board[y]![x] = "J";
      }
    }
    board[6]![4] = null;
    board[6]![5] = null;
    board[6]![6] = null;
    board[5]![5] = null;
    game.setBoard(board);
    game.setActive({ type: "T", rotation: 0, x: 4, y: 5 });
    expect(game.rotateCw()).toBe(false);
    expect(game.snapshot().active?.rotation).toBe(0);
  });
});
