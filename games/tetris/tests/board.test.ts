import { describe, expect, it } from "vitest";
import {
  clearLines,
  collides,
  createEmptyBoard,
  dropDistance,
  fillRow,
  lockPiece,
} from "../src/game/board";
import { COLS, HIDDEN_ROWS, ROWS } from "../src/game/constants";
import { spawnPiece } from "../src/game/tetromino";

describe("board", () => {
  it("creates a 10x22 empty board including hidden rows", () => {
    const board = createEmptyBoard();
    expect(board).toHaveLength(ROWS);
    expect(board[0]).toHaveLength(COLS);
    expect(board.every((row) => row.every((cell) => cell === null))).toBe(true);
  });

  it("detects wall and floor collisions", () => {
    const board = createEmptyBoard();
    const piece = spawnPiece("T");
    expect(collides(board, piece)).toBe(false);
    expect(collides(board, { ...piece, x: -2 })).toBe(true);
    expect(collides(board, { ...piece, x: 9 })).toBe(true);
    expect(collides(board, { ...piece, y: ROWS })).toBe(true);
  });

  it("locks a piece onto the board", () => {
    const board = createEmptyBoard();
    const locked = lockPiece(board, { type: "O", rotation: 0, x: 4, y: 20 });
    expect(locked[20]![4]).toBe("O");
    expect(locked[20]![5]).toBe("O");
    expect(locked[21]![4]).toBe("O");
    expect(locked[21]![5]).toBe("O");
  });

  it("clears completed lines and keeps incomplete rows", () => {
    const board = createEmptyBoard();
    fillRow(board, ROWS - 1, "I");
    fillRow(board, ROWS - 2, "J");
    board[ROWS - 2]![0] = null;
    const result = clearLines(board);
    expect(result.cleared).toBe(1);
    expect(result.board[ROWS - 1]![0]).toBeNull();
    expect(result.board[ROWS - 1]![1]).toBe("J");
    expect(result.board[0]!.every((cell) => cell === null)).toBe(true);
  });

  it("clears four lines at once", () => {
    const board = createEmptyBoard();
    for (let y = ROWS - 4; y < ROWS; y += 1) {
      fillRow(board, y, "L");
    }
    const result = clearLines(board);
    expect(result.cleared).toBe(4);
    expect(result.board.every((row) => row.every((cell) => cell === null))).toBe(true);
  });

  it("computes ghost drop distance to the floor", () => {
    const board = createEmptyBoard();
    const piece = spawnPiece("O");
    expect(dropDistance(board, piece)).toBe(ROWS - 2 - piece.y);
    expect(HIDDEN_ROWS).toBe(2);
  });
});
