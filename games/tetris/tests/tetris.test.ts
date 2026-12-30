import { describe, expect, it } from "vitest";
import { createEmptyBoard, fillRow } from "../src/game/board";
import { HIDDEN_ROWS, ROWS } from "../src/game/constants";
import { TetrisGame } from "../src/game/tetris";

function sequenceRng(values: number[]): () => number {
  let index = 0;
  return () => {
    const value = values[index % values.length]!;
    index += 1;
    return value;
  };
}

describe("TetrisGame", () => {
  it("starts with an active piece, empty hold, and 3 next pieces", () => {
    const game = new TetrisGame({ rng: () => 0.2 });
    const snapshot = game.snapshot();
    expect(snapshot.active).not.toBeNull();
    expect(snapshot.hold).toBeNull();
    expect(snapshot.next).toHaveLength(3);
    expect(snapshot.score).toBe(0);
    expect(snapshot.level).toBe(1);
    expect(snapshot.lines).toBe(0);
    expect(snapshot.status).toBe("playing");
  });

  it("moves left and right within the walls", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    game.setActive({ type: "O", rotation: 0, x: 4, y: 4 });
    expect(game.moveLeft()).toBe(true);
    expect(game.snapshot().active?.x).toBe(3);
    game.setActive({ type: "O", rotation: 0, x: 0, y: 4 });
    expect(game.moveLeft()).toBe(false);
    game.setActive({ type: "O", rotation: 0, x: 8, y: 4 });
    expect(game.moveRight()).toBe(false);
  });

  it("soft drop moves down and adds score", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    game.setActive({ type: "O", rotation: 0, x: 4, y: 4 });
    expect(game.softDrop()).toBe(true);
    expect(game.snapshot().active?.y).toBe(5);
    expect(game.snapshot().score).toBe(1);
  });

  it("hard drop locks the piece and awards drop points", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    game.setActive({ type: "O", rotation: 0, x: 4, y: 0 });
    const ghostY = game.snapshot().ghostY!;
    const distance = ghostY - 0;
    expect(game.hardDrop()).toBe(true);
    const snapshot = game.snapshot();
    expect(snapshot.score).toBe(distance * 2);
    expect(snapshot.board[ROWS - 1]![4]).toBe("O");
    expect(snapshot.active).not.toBeNull();
  });

  it("holds a piece once until the next lock", () => {
    const game = new TetrisGame({ rng: sequenceRng([0.11, 0.22, 0.33, 0.44, 0.55]) });
    const first = game.snapshot().active!.type;
    const upcoming = game.snapshot().next[0]!;
    expect(game.hold()).toBe(true);
    expect(game.snapshot().hold).toBe(first);
    expect(game.snapshot().active?.type).toBe(upcoming);
    expect(game.hold()).toBe(false);
    game.hardDrop();
    expect(game.snapshot().canHold).toBe(true);
  });

  it("clears a line and updates score, lines, and level progress", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    const board = createEmptyBoard();
    fillRow(board, ROWS - 1, "J");
    board[ROWS - 1]![4] = null;
    board[ROWS - 1]![5] = null;
    game.setBoard(board);
    game.setActive({ type: "O", rotation: 0, x: 4, y: ROWS - 2 });
    game.hardDrop();
    const snapshot = game.snapshot();
    expect(snapshot.lines).toBe(1);
    expect(snapshot.score).toBeGreaterThanOrEqual(100);
    expect(snapshot.board[ROWS - 1]![4]).toBe("O");
    expect(snapshot.board[ROWS - 1]![5]).toBe("O");
    expect(snapshot.board[ROWS - 1]![0]).toBeNull();
  });

  it("pauses and ignores movement while paused", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    game.setActive({ type: "O", rotation: 0, x: 4, y: 4 });
    game.togglePause();
    expect(game.snapshot().status).toBe("paused");
    expect(game.moveLeft()).toBe(false);
    game.update(2000);
    expect(game.snapshot().active?.y).toBe(4);
    game.togglePause();
    expect(game.snapshot().status).toBe("playing");
  });

  it("ends the game when a new piece cannot spawn", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    const board = createEmptyBoard();
    for (let y = 0; y < 4; y += 1) {
      for (let x = 3; x < 7; x += 1) {
        board[y]![x] = "Z";
      }
    }
    game.setBoard(board);
    game.setActive({ type: "O", rotation: 0, x: 0, y: 10 });
    game.hardDrop();
    expect(game.snapshot().status).toBe("gameover");
  });

  it("restarts from a game over state", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    game.togglePause();
    game.restart();
    const snapshot = game.snapshot();
    expect(snapshot.status).toBe("playing");
    expect(snapshot.score).toBe(0);
    expect(snapshot.lines).toBe(0);
    expect(snapshot.hold).toBeNull();
    expect(snapshot.board[HIDDEN_ROWS]!.every((cell) => cell === null)).toBe(true);
  });

  it("applies gravity over time", () => {
    const game = new TetrisGame({ rng: () => 0.4 });
    game.setActive({ type: "O", rotation: 0, x: 4, y: 4 });
    game.update(1000);
    expect(game.snapshot().active?.y).toBeGreaterThan(4);
  });
});
