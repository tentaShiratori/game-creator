import Phaser from "phaser";
import { COLS, HIDDEN_ROWS, PIECE_COLORS, VISIBLE_ROWS } from "../game/constants";
import { TetrisGame } from "../game/tetris";
import { boundingSize, cellsOf, occupiedCells } from "../game/tetromino";
import type { PieceType } from "../game/types";

const CELL = 28;
const BOARD_X = 250;
const BOARD_Y = 48;
const DAS_MS = 160;
const ARR_MS = 40;
const SOFT_DROP_MS = 40;

export class GameScene extends Phaser.Scene {
  private gameState!: TetrisGame;
  private boardGraphics!: Phaser.GameObjects.Graphics;
  private hudText!: Phaser.GameObjects.Text;
  private overlayText!: Phaser.GameObjects.Text;
  private keys!: {
    left: Phaser.Input.Keyboard.Key;
    right: Phaser.Input.Keyboard.Key;
    down: Phaser.Input.Keyboard.Key;
    up: Phaser.Input.Keyboard.Key;
    z: Phaser.Input.Keyboard.Key;
    x: Phaser.Input.Keyboard.Key;
    space: Phaser.Input.Keyboard.Key;
    c: Phaser.Input.Keyboard.Key;
    shift: Phaser.Input.Keyboard.Key;
    p: Phaser.Input.Keyboard.Key;
    esc: Phaser.Input.Keyboard.Key;
    r: Phaser.Input.Keyboard.Key;
    enter: Phaser.Input.Keyboard.Key;
  };

  private leftHoldMs = 0;
  private rightHoldMs = 0;
  private leftArrMs = 0;
  private rightArrMs = 0;
  private softDropMs = 0;
  private leftWasDown = false;
  private rightWasDown = false;

  constructor() {
    super("game");
  }

  create(): void {
    this.gameState = new TetrisGame();
    this.drawFrame();
    this.boardGraphics = this.add.graphics().setDepth(1);
    this.hudText = this.add
      .text(24, 24, "", {
        fontFamily: "Segoe UI, sans-serif",
        fontSize: "18px",
        color: "#e8eaf6",
        lineSpacing: 6,
      })
      .setDepth(2);
    this.overlayText = this.add
      .text(BOARD_X + (COLS * CELL) / 2, BOARD_Y + (VISIBLE_ROWS * CELL) / 2, "", {
        fontFamily: "Segoe UI, sans-serif",
        fontSize: "28px",
        color: "#ffffff",
        align: "center",
        backgroundColor: "#000000aa",
        padding: { x: 16, y: 12 },
      })
      .setOrigin(0.5)
      .setDepth(10);

    const keyboard = this.input.keyboard;
    if (!keyboard) {
      throw new Error("Keyboard input is required");
    }

    this.keys = {
      left: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.LEFT),
      right: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.RIGHT),
      down: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.DOWN),
      up: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.UP),
      z: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.Z),
      x: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.X),
      space: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.SPACE),
      c: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.C),
      shift: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.SHIFT),
      p: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.P),
      esc: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.ESC),
      r: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.R),
      enter: keyboard.addKey(Phaser.Input.Keyboard.KeyCodes.ENTER),
    };

    keyboard.addCapture([
      Phaser.Input.Keyboard.KeyCodes.LEFT,
      Phaser.Input.Keyboard.KeyCodes.RIGHT,
      Phaser.Input.Keyboard.KeyCodes.DOWN,
      Phaser.Input.Keyboard.KeyCodes.UP,
      Phaser.Input.Keyboard.KeyCodes.SPACE,
    ]);

    this.add
      .text(584, 36, "NEXT", {
        fontFamily: "Segoe UI, sans-serif",
        fontSize: "20px",
        color: "#e8eaf6",
      })
      .setDepth(2);
  }

  update(_time: number, delta: number): void {
    this.handleInput(delta);
    this.gameState.update(delta);
    this.draw();
  }

  private handleInput(delta: number): void {
    const snapshot = this.gameState.snapshot();

    if (Phaser.Input.Keyboard.JustDown(this.keys.p) || Phaser.Input.Keyboard.JustDown(this.keys.esc)) {
      this.gameState.togglePause();
    }

    if (
      snapshot.status === "gameover" &&
      (Phaser.Input.Keyboard.JustDown(this.keys.r) || Phaser.Input.Keyboard.JustDown(this.keys.enter))
    ) {
      this.gameState.restart();
      this.resetRepeat();
      return;
    }

    if (this.gameState.snapshot().status !== "playing") {
      this.resetRepeat();
      return;
    }

    if (Phaser.Input.Keyboard.JustDown(this.keys.z)) {
      this.gameState.rotateCcw();
    }
    if (Phaser.Input.Keyboard.JustDown(this.keys.x) || Phaser.Input.Keyboard.JustDown(this.keys.up)) {
      this.gameState.rotateCw();
    }
    if (Phaser.Input.Keyboard.JustDown(this.keys.space)) {
      this.gameState.hardDrop();
    }
    if (Phaser.Input.Keyboard.JustDown(this.keys.c) || Phaser.Input.Keyboard.JustDown(this.keys.shift)) {
      this.gameState.hold();
    }

    this.handleHorizontal(delta);
    this.handleSoftDrop(delta);
  }

  private handleHorizontal(delta: number): void {
    const leftDown = this.keys.left.isDown;
    const rightDown = this.keys.right.isDown;

    if (leftDown && !this.leftWasDown) {
      this.gameState.moveLeft();
      this.leftHoldMs = 0;
      this.leftArrMs = 0;
    } else if (leftDown) {
      this.leftHoldMs += delta;
      if (this.leftHoldMs >= DAS_MS) {
        this.leftArrMs += delta;
        while (this.leftArrMs >= ARR_MS) {
          this.leftArrMs -= ARR_MS;
          this.gameState.moveLeft();
        }
      }
    } else {
      this.leftHoldMs = 0;
      this.leftArrMs = 0;
    }

    if (rightDown && !this.rightWasDown) {
      this.gameState.moveRight();
      this.rightHoldMs = 0;
      this.rightArrMs = 0;
    } else if (rightDown) {
      this.rightHoldMs += delta;
      if (this.rightHoldMs >= DAS_MS) {
        this.rightArrMs += delta;
        while (this.rightArrMs >= ARR_MS) {
          this.rightArrMs -= ARR_MS;
          this.gameState.moveRight();
        }
      }
    } else {
      this.rightHoldMs = 0;
      this.rightArrMs = 0;
    }

    this.leftWasDown = leftDown;
    this.rightWasDown = rightDown;
  }

  private handleSoftDrop(delta: number): void {
    if (!this.keys.down.isDown) {
      this.softDropMs = 0;
      return;
    }
    this.softDropMs += delta;
    if (Phaser.Input.Keyboard.JustDown(this.keys.down)) {
      this.gameState.softDrop();
      this.softDropMs = 0;
      return;
    }
    while (this.softDropMs >= SOFT_DROP_MS) {
      this.softDropMs -= SOFT_DROP_MS;
      this.gameState.softDrop();
    }
  }

  private resetRepeat(): void {
    this.leftHoldMs = 0;
    this.rightHoldMs = 0;
    this.leftArrMs = 0;
    this.rightArrMs = 0;
    this.softDropMs = 0;
    this.leftWasDown = false;
    this.rightWasDown = false;
  }

  private drawFrame(): void {
    const g = this.add.graphics().setDepth(0);
    g.fillStyle(0x171b2e, 1);
    g.fillRoundedRect(16, 16, 200, 688, 12);
    g.fillRoundedRect(BOARD_X - 12, BOARD_Y - 12, COLS * CELL + 24, VISIBLE_ROWS * CELL + 24, 12);
    g.fillRoundedRect(560, 16, 224, 688, 12);
  }

  private draw(): void {
    const snapshot = this.gameState.snapshot();
    const g = this.boardGraphics;
    g.clear();

    g.fillStyle(0x0b0e1a, 1);
    g.fillRect(BOARD_X, BOARD_Y, COLS * CELL, VISIBLE_ROWS * CELL);

    for (let y = 0; y < VISIBLE_ROWS; y += 1) {
      for (let x = 0; x < COLS; x += 1) {
        const cell = snapshot.board[y + HIDDEN_ROWS]![x];
        this.drawCell(g, BOARD_X + x * CELL, BOARD_Y + y * CELL, cell, 1);
        g.lineStyle(1, 0x22283d, 1);
        g.strokeRect(BOARD_X + x * CELL, BOARD_Y + y * CELL, CELL, CELL);
      }
    }

    if (snapshot.active && snapshot.ghostY !== null) {
      const ghost = { ...snapshot.active, y: snapshot.ghostY };
      for (const [x, y] of occupiedCells(ghost)) {
        const visibleY = y - HIDDEN_ROWS;
        if (visibleY >= 0) {
          this.drawCell(
            g,
            BOARD_X + x * CELL,
            BOARD_Y + visibleY * CELL,
            snapshot.active.type,
            0.28,
          );
        }
      }
    }

    if (snapshot.active) {
      for (const [x, y] of occupiedCells(snapshot.active)) {
        const visibleY = y - HIDDEN_ROWS;
        if (visibleY >= 0) {
          this.drawCell(
            g,
            BOARD_X + x * CELL,
            BOARD_Y + visibleY * CELL,
            snapshot.active.type,
            1,
          );
        }
      }
    }

    this.drawMiniPiece(g, 56, 88, snapshot.hold, snapshot.canHold ? 1 : 0.4);
    snapshot.next.forEach((type, index) => {
      this.drawMiniPiece(g, 612, 88 + index * 110, type, 1);
    });

    this.hudText.setText(
      [
        "HOLD",
        "",
        "",
        "",
        "",
        "",
        `SCORE  ${snapshot.score}`,
        `LEVEL  ${snapshot.level}`,
        `LINES  ${snapshot.lines}`,
        "",
        "操作",
        "左右キー  移動",
        "下キー  ソフトドロップ",
        "Space  ハードドロップ",
        "Z  左回転",
        "X / 上キー  右回転",
        "C / Shift  ホールド",
        "P / Esc  一時停止",
        "R / Enter  リスタート",
      ].join("\n"),
    );

    if (snapshot.status === "paused") {
      this.overlayText.setText("PAUSE\nP / Esc で再開").setVisible(true);
    } else if (snapshot.status === "gameover") {
      this.overlayText.setText("GAME OVER\nR / Enter でリスタート").setVisible(true);
    } else {
      this.overlayText.setVisible(false);
    }
  }

  private drawMiniPiece(
    g: Phaser.GameObjects.Graphics,
    originX: number,
    originY: number,
    type: PieceType | null,
    alpha: number,
  ): void {
    const mini = 18;
    const box = 4 * mini;
    g.fillStyle(0x0b0e1a, 1);
    g.fillRoundedRect(originX, originY, box + 16, box + 16, 8);
    if (!type) {
      return;
    }
    const size = boundingSize(type);
    const offsetX = originX + 8 + ((4 - size) * mini) / 2;
    const offsetY = originY + 8 + ((4 - size) * mini) / 2;
    for (const [x, y] of cellsOf(type, 0)) {
      this.drawCell(g, offsetX + x * mini, offsetY + y * mini, type, alpha, mini);
    }
  }

  private drawCell(
    g: Phaser.GameObjects.Graphics,
    x: number,
    y: number,
    type: PieceType | null,
    alpha: number,
    size = CELL,
  ): void {
    if (!type) {
      return;
    }
    const color = PIECE_COLORS[type];
    g.fillStyle(color, alpha);
    g.fillRoundedRect(x + 1, y + 1, size - 2, size - 2, 4);
    g.fillStyle(0xffffff, alpha * 0.22);
    g.fillRect(x + 4, y + 4, size - 10, 4);
  }
}
