export const PIECE_TYPES = ["I", "O", "T", "S", "Z", "J", "L"] as const;

export type PieceType = (typeof PIECE_TYPES)[number];

export type Rotation = 0 | 1 | 2 | 3;

export type Cell = PieceType | null;

export type BoardGrid = Cell[][];

export interface ActivePiece {
  type: PieceType;
  rotation: Rotation;
  x: number;
  y: number;
}

export type GameStatus = "playing" | "paused" | "gameover";

export interface GameSnapshot {
  board: BoardGrid;
  active: ActivePiece | null;
  ghostY: number | null;
  hold: PieceType | null;
  canHold: boolean;
  next: PieceType[];
  score: number;
  level: number;
  lines: number;
  status: GameStatus;
}
