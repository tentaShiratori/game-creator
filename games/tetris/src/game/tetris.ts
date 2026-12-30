import { SevenBag, type Rng } from "./bag";
import {
  clearLines,
  collides,
  createEmptyBoard,
  dropDistance,
  isLockOut,
  lockPiece,
} from "./board";
import { LOCK_DELAY_MS, MAX_LOCK_RESETS, NEXT_COUNT } from "./constants";
import {
  hardDropScore,
  gravityIntervalMs,
  levelFromLines,
  lineClearScore,
  softDropScore,
} from "./scoring";
import { wallKicks } from "./srs";
import {
  rotateClockwise,
  rotateCounterClockwise,
  spawnPiece,
} from "./tetromino";
import type {
  ActivePiece,
  BoardGrid,
  GameSnapshot,
  GameStatus,
  PieceType,
} from "./types";

export interface TetrisOptions {
  rng?: Rng;
}

export class TetrisGame {
  private board: BoardGrid = createEmptyBoard();
  private bag: SevenBag;
  private active: ActivePiece | null = null;
  private holdPiece: PieceType | null = null;
  private canHold = true;
  private score = 0;
  private lines = 0;
  private status: GameStatus = "playing";
  private gravityMs = 0;
  private lockMs = 0;
  private lockResets = 0;
  private readonly rng: Rng;

  constructor(options: TetrisOptions = {}) {
    this.rng = options.rng ?? Math.random;
    this.bag = new SevenBag(this.rng);
    this.spawnNext();
  }

  snapshot(): GameSnapshot {
    return {
      board: this.board.map((row) => [...row]),
      active: this.active ? { ...this.active } : null,
      ghostY: this.active ? this.active.y + dropDistance(this.board, this.active) : null,
      hold: this.holdPiece,
      canHold: this.canHold,
      next: this.bag.peek(NEXT_COUNT),
      score: this.score,
      level: this.level,
      lines: this.lines,
      status: this.status,
    };
  }

  get level(): number {
    return levelFromLines(this.lines);
  }

  update(deltaMs: number): void {
    if (this.status !== "playing" || !this.active) {
      return;
    }

    const grounded = this.isGrounded();
    if (grounded) {
      this.lockMs += deltaMs;
      if (this.lockMs >= LOCK_DELAY_MS) {
        this.lockActive();
      }
      return;
    }

    this.lockMs = 0;
    const interval = gravityIntervalMs(this.level);
    if (interval === 0) {
      this.hardDropInternal(false);
      return;
    }

    this.gravityMs += deltaMs;
    while (this.gravityMs >= interval && this.active && !this.isGrounded()) {
      this.gravityMs -= interval;
      this.active = { ...this.active, y: this.active.y + 1 };
    }
  }

  moveLeft(): boolean {
    return this.tryShift(-1, 0);
  }

  moveRight(): boolean {
    return this.tryShift(1, 0);
  }

  softDrop(): boolean {
    if (!this.canAct() || !this.active) {
      return false;
    }
    const next = { ...this.active, y: this.active.y + 1 };
    if (collides(this.board, next)) {
      return false;
    }
    this.active = next;
    this.score += softDropScore(1);
    this.gravityMs = 0;
    this.onSuccessfulMove();
    return true;
  }

  hardDrop(): boolean {
    if (!this.canAct() || !this.active) {
      return false;
    }
    this.hardDropInternal(true);
    return true;
  }

  rotateCw(): boolean {
    return this.tryRotate(rotateClockwise);
  }

  rotateCcw(): boolean {
    return this.tryRotate(rotateCounterClockwise);
  }

  hold(): boolean {
    if (!this.canAct() || !this.active || !this.canHold) {
      return false;
    }

    const current = this.active.type;
    this.canHold = false;
    this.gravityMs = 0;
    this.lockMs = 0;
    this.lockResets = 0;

    if (this.holdPiece === null) {
      this.holdPiece = current;
      this.spawnNext();
    } else {
      const swapped = this.holdPiece;
      this.holdPiece = current;
      this.spawnSpecific(swapped);
    }
    return this.status === "playing";
  }

  togglePause(): void {
    if (this.status === "playing") {
      this.status = "paused";
    } else if (this.status === "paused") {
      this.status = "playing";
    }
  }

  restart(): void {
    this.board = createEmptyBoard();
    this.bag = new SevenBag(this.rng);
    this.active = null;
    this.holdPiece = null;
    this.canHold = true;
    this.score = 0;
    this.lines = 0;
    this.status = "playing";
    this.gravityMs = 0;
    this.lockMs = 0;
    this.lockResets = 0;
    this.spawnNext();
  }

  /** Test helper: replace the locked board. */
  setBoard(board: BoardGrid): void {
    this.board = board.map((row) => [...row]);
  }

  /** Test helper: replace the active piece. */
  setActive(piece: ActivePiece | null): void {
    this.active = piece ? { ...piece } : null;
  }

  private canAct(): boolean {
    return this.status === "playing";
  }

  private isGrounded(): boolean {
    if (!this.active) {
      return false;
    }
    return collides(this.board, { ...this.active, y: this.active.y + 1 });
  }

  private tryShift(dx: number, dy: number): boolean {
    if (!this.canAct() || !this.active) {
      return false;
    }
    const next = { ...this.active, x: this.active.x + dx, y: this.active.y + dy };
    if (collides(this.board, next)) {
      return false;
    }
    this.active = next;
    this.onSuccessfulMove();
    return true;
  }

  private tryRotate(rotate: (rotation: ActivePiece["rotation"]) => ActivePiece["rotation"]): boolean {
    if (!this.canAct() || !this.active) {
      return false;
    }
    const from = this.active.rotation;
    const to = rotate(from);
    for (const [kx, ky] of wallKicks(this.active.type, from, to)) {
      const next: ActivePiece = {
        ...this.active,
        rotation: to,
        x: this.active.x + kx,
        y: this.active.y + ky,
      };
      if (!collides(this.board, next)) {
        this.active = next;
        this.onSuccessfulMove();
        return true;
      }
    }
    return false;
  }

  private onSuccessfulMove(): void {
    if (this.isGrounded() && this.lockResets < MAX_LOCK_RESETS) {
      this.lockMs = 0;
      this.lockResets += 1;
    }
  }

  private hardDropInternal(addScore: boolean): void {
    if (!this.active) {
      return;
    }
    const distance = dropDistance(this.board, this.active);
    if (addScore) {
      this.score += hardDropScore(distance);
    }
    this.active = { ...this.active, y: this.active.y + distance };
    this.lockActive();
  }

  private lockActive(): void {
    if (!this.active) {
      return;
    }
    if (isLockOut(this.active)) {
      this.active = null;
      this.status = "gameover";
      return;
    }

    this.board = lockPiece(this.board, this.active);
    const result = clearLines(this.board);
    this.board = result.board;
    if (result.cleared > 0) {
      this.score += lineClearScore(result.cleared, this.level);
      this.lines += result.cleared;
    }

    this.active = null;
    this.canHold = true;
    this.gravityMs = 0;
    this.lockMs = 0;
    this.lockResets = 0;
    this.spawnNext();
  }

  private spawnNext(): void {
    this.spawnSpecific(this.bag.next());
  }

  private spawnSpecific(type: PieceType): void {
    const piece = spawnPiece(type);
    if (collides(this.board, piece)) {
      this.active = piece;
      this.status = "gameover";
      return;
    }
    this.active = piece;
  }
}
