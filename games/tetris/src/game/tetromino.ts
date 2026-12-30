import { HIDDEN_ROWS } from "./constants";
import type { ActivePiece, PieceType, Rotation } from "./types";

export type Offset = readonly [number, number];

const SHAPES: Record<PieceType, Record<Rotation, readonly Offset[]>> = {
  I: {
    0: [
      [0, 1],
      [1, 1],
      [2, 1],
      [3, 1],
    ],
    1: [
      [2, 0],
      [2, 1],
      [2, 2],
      [2, 3],
    ],
    2: [
      [0, 2],
      [1, 2],
      [2, 2],
      [3, 2],
    ],
    3: [
      [1, 0],
      [1, 1],
      [1, 2],
      [1, 3],
    ],
  },
  O: {
    0: [
      [0, 0],
      [1, 0],
      [0, 1],
      [1, 1],
    ],
    1: [
      [0, 0],
      [1, 0],
      [0, 1],
      [1, 1],
    ],
    2: [
      [0, 0],
      [1, 0],
      [0, 1],
      [1, 1],
    ],
    3: [
      [0, 0],
      [1, 0],
      [0, 1],
      [1, 1],
    ],
  },
  T: {
    0: [
      [1, 0],
      [0, 1],
      [1, 1],
      [2, 1],
    ],
    1: [
      [1, 0],
      [1, 1],
      [2, 1],
      [1, 2],
    ],
    2: [
      [0, 1],
      [1, 1],
      [2, 1],
      [1, 2],
    ],
    3: [
      [1, 0],
      [0, 1],
      [1, 1],
      [1, 2],
    ],
  },
  S: {
    0: [
      [1, 0],
      [2, 0],
      [0, 1],
      [1, 1],
    ],
    1: [
      [1, 0],
      [1, 1],
      [2, 1],
      [2, 2],
    ],
    2: [
      [1, 1],
      [2, 1],
      [0, 2],
      [1, 2],
    ],
    3: [
      [0, 0],
      [0, 1],
      [1, 1],
      [1, 2],
    ],
  },
  Z: {
    0: [
      [0, 0],
      [1, 0],
      [1, 1],
      [2, 1],
    ],
    1: [
      [2, 0],
      [1, 1],
      [2, 1],
      [1, 2],
    ],
    2: [
      [0, 1],
      [1, 1],
      [1, 2],
      [2, 2],
    ],
    3: [
      [1, 0],
      [0, 1],
      [1, 1],
      [0, 2],
    ],
  },
  J: {
    0: [
      [0, 0],
      [0, 1],
      [1, 1],
      [2, 1],
    ],
    1: [
      [1, 0],
      [2, 0],
      [1, 1],
      [1, 2],
    ],
    2: [
      [0, 1],
      [1, 1],
      [2, 1],
      [2, 2],
    ],
    3: [
      [1, 0],
      [1, 1],
      [0, 2],
      [1, 2],
    ],
  },
  L: {
    0: [
      [2, 0],
      [0, 1],
      [1, 1],
      [2, 1],
    ],
    1: [
      [1, 0],
      [1, 1],
      [1, 2],
      [2, 2],
    ],
    2: [
      [0, 1],
      [1, 1],
      [2, 1],
      [0, 2],
    ],
    3: [
      [0, 0],
      [1, 0],
      [1, 1],
      [1, 2],
    ],
  },
};

export function cellsOf(type: PieceType, rotation: Rotation): readonly Offset[] {
  return SHAPES[type][rotation];
}

export function occupiedCells(piece: ActivePiece): Offset[] {
  return cellsOf(piece.type, piece.rotation).map(([dx, dy]) => [
    piece.x + dx,
    piece.y + dy,
  ]);
}

export function spawnPiece(type: PieceType): ActivePiece {
  if (type === "O") {
    return { type, rotation: 0, x: 4, y: HIDDEN_ROWS };
  }
  return { type, rotation: 0, x: 3, y: HIDDEN_ROWS };
}

export function rotateClockwise(rotation: Rotation): Rotation {
  return ((rotation + 1) % 4) as Rotation;
}

export function rotateCounterClockwise(rotation: Rotation): Rotation {
  return ((rotation + 3) % 4) as Rotation;
}

export function boundingSize(type: PieceType): number {
  if (type === "I") {
    return 4;
  }
  if (type === "O") {
    return 2;
  }
  return 3;
}
