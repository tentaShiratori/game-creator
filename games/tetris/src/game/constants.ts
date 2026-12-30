import type { PieceType } from "./types";

export const COLS = 10;
export const VISIBLE_ROWS = 20;
export const HIDDEN_ROWS = 2;
export const ROWS = VISIBLE_ROWS + HIDDEN_ROWS;

export const NEXT_COUNT = 3;
export const LINES_PER_LEVEL = 10;
export const LOCK_DELAY_MS = 500;
export const MAX_LOCK_RESETS = 15;

export const PIECE_COLORS: Record<PieceType, number> = {
  I: 0x00e5ff,
  O: 0xffd54f,
  T: 0xce93d8,
  S: 0x66bb6a,
  Z: 0xef5350,
  J: 0x42a5f5,
  L: 0xffa726,
};

export const PIECE_COLOR_CSS: Record<PieceType, string> = {
  I: "#00e5ff",
  O: "#ffd54f",
  T: "#ce93d8",
  S: "#66bb6a",
  Z: "#ef5350",
  J: "#42a5f5",
  L: "#ffa726",
};
