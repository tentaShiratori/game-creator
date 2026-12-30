import { COLS, HIDDEN_ROWS, ROWS } from "./constants";
import { occupiedCells } from "./tetromino";
import type { ActivePiece, BoardGrid, Cell, PieceType } from "./types";

export function createEmptyBoard(): BoardGrid {
  return Array.from({ length: ROWS }, () => Array<Cell>(COLS).fill(null));
}

export function cloneBoard(board: BoardGrid): BoardGrid {
  return board.map((row) => [...row]);
}

export function inBounds(x: number, y: number): boolean {
  return x >= 0 && x < COLS && y < ROWS;
}

export function collides(board: BoardGrid, piece: ActivePiece): boolean {
  for (const [x, y] of occupiedCells(piece)) {
    if (x < 0 || x >= COLS || y >= ROWS) {
      return true;
    }
    if (y >= 0 && board[y]![x] !== null) {
      return true;
    }
  }
  return false;
}

export function lockPiece(board: BoardGrid, piece: ActivePiece): BoardGrid {
  const next = cloneBoard(board);
  for (const [x, y] of occupiedCells(piece)) {
    if (y >= 0 && y < ROWS && x >= 0 && x < COLS) {
      next[y]![x] = piece.type;
    }
  }
  return next;
}

export function isLockOut(piece: ActivePiece): boolean {
  return occupiedCells(piece).every(([, y]) => y < HIDDEN_ROWS);
}

export function clearLines(board: BoardGrid): { board: BoardGrid; cleared: number } {
  const remaining = board.filter((row) => row.some((cell) => cell === null));
  const cleared = ROWS - remaining.length;
  const emptyRows = Array.from({ length: cleared }, () => Array<Cell>(COLS).fill(null));
  return { board: [...emptyRows, ...remaining], cleared };
}

export function dropDistance(board: BoardGrid, piece: ActivePiece): number {
  let distance = 0;
  while (!collides(board, { ...piece, y: piece.y + distance + 1 })) {
    distance += 1;
  }
  return distance;
}

export function fillRow(board: BoardGrid, y: number, type: PieceType = "I"): void {
  for (let x = 0; x < COLS; x += 1) {
    board[y]![x] = type;
  }
}
