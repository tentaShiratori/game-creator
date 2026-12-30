/**
 * Generate an original Hop Dash player sprite sheet.
 * Run from games/hopdash:
 *   node tools/generate_player_sprites.mjs
 *
 * Output: assets/player_sheet.png
 * Frame size 32x32. Rows: idle (4), run (6), jump/fall (2+2).
 */
import { deflateSync } from "node:zlib";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const FRAME = 32;
const COLS = 6;
const ROWS = 3;
const WIDTH = FRAME * COLS;
const HEIGHT = FRAME * ROWS;

const PALETTE = {
  ".": [0, 0, 0, 0],
  k: [28, 36, 48, 255],
  c: [255, 226, 176, 255],
  d: [232, 184, 122, 255],
  t: [46, 168, 154, 255],
  u: [28, 122, 118, 255],
  s: [242, 196, 72, 255],
  e: [36, 48, 72, 255],
  w: [255, 255, 255, 255],
  o: [232, 112, 64, 255],
  p: [196, 78, 48, 255],
  n: [58, 78, 112, 255],
};

function crc32(buf) {
  let crc = 0xffffffff;
  for (let i = 0; i < buf.length; i += 1) {
    crc ^= buf[i];
    for (let j = 0; j < 8; j += 1) {
      const mask = -(crc & 1);
      crc = (crc >>> 1) ^ (0xedb88320 & mask);
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function chunk(type, data) {
  const typeBuf = Buffer.from(type, "ascii");
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const body = Buffer.concat([typeBuf, data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body));
  return Buffer.concat([len, body, crc]);
}

function encodePng(width, height, rgba) {
  const raw = Buffer.alloc((width * 4 + 1) * height);
  for (let y = 0; y < height; y += 1) {
    const rowStart = y * (width * 4 + 1);
    raw[rowStart] = 0;
    rgba.copy(raw, rowStart + 1, y * width * 4, (y + 1) * width * 4);
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8;
  ihdr[9] = 6;
  const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  return Buffer.concat([
    signature,
    chunk("IHDR", ihdr),
    chunk("IDAT", deflateSync(raw)),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

function blankFrame() {
  return Array.from({ length: FRAME }, () => Array(FRAME).fill("."));
}

function stamp(frame, x, y, rows) {
  for (let j = 0; j < rows.length; j += 1) {
    const line = rows[j];
    for (let i = 0; i < line.length; i += 1) {
      const px = x + i;
      const py = y + j;
      if (px < 0 || py < 0 || px >= FRAME || py >= FRAME) {
        continue;
      }
      if (line[i] !== " ") {
        frame[py][px] = line[i];
      }
    }
  }
}

function drawHopper(options) {
  const {
    bob = 0,
    blink = false,
    leg = 0,
    arm = 0,
    scarf = 0,
    pose = "idle",
  } = options;
  const frame = blankFrame();
  const y = 4 + bob;

  stamp(frame, 10, y, [
    "....nnnn....",
    "...nttttn...",
    "..nttuuttn..",
    "..ttccccctt.",
    ".ttcwwcwwct.",
    ".ttccccccct.",
    "..tcccccct..",
    "...cccccc...",
  ]);

  if (blink) {
    stamp(frame, 13, y + 4, ["ee..ee"]);
  } else {
    stamp(frame, 13, y + 4, ["ew..we"]);
  }

  stamp(frame, 11, y + 8, [
    ".ssssss.",
    "s......s",
  ]);
  if (scarf === 1) {
    stamp(frame, 18, y + 9, ["ss.", ".ss"]);
  } else if (scarf === 2) {
    stamp(frame, 18, y + 8, [".ss", "ss."]);
  } else {
    stamp(frame, 18, y + 9, [".s", "ss"]);
  }

  if (pose === "jump") {
    stamp(frame, 8, y + 9, ["tt......tt"]);
    stamp(frame, 12, y + 11, [
      ".tttttt.",
      "ttuuuut.",
      ".t....t.",
      "oo....oo",
    ]);
  } else if (pose === "fall") {
    stamp(frame, 7, y + 10, ["tt......tt"]);
    stamp(frame, 12, y + 11, [
      ".tttttt.",
      ".tuuuut.",
      ".t....t.",
      "o......o",
      "oo....oo",
    ]);
  } else if (pose === "run") {
    const leftLeg = leg % 2 === 0 ? "oo...." : "..oo..";
    const rightLeg = leg % 2 === 0 ? "..oo.." : "....oo";
    stamp(frame, 9 + arm, y + 10, ["tt"]);
    stamp(frame, 21 - arm, y + 10, ["tt"]);
    stamp(frame, 12, y + 11, [
      ".tttttt.",
      ".tuuuut.",
    ]);
    stamp(frame, 11, y + 13, [leftLeg.padEnd(10, ".")]);
    stamp(frame, 11, y + 14, [rightLeg.padEnd(10, ".")]);
    stamp(frame, 11, y + 15, ["pp....pp.."]);
  } else {
    stamp(frame, 9, y + 10, ["tt......tt"]);
    stamp(frame, 12, y + 11, [
      ".tttttt.",
      ".tuuuut.",
      ".oo..oo.",
      ".pp..pp.",
    ]);
  }

  return frame;
}

function blit(sheet, frame, col, row) {
  for (let y = 0; y < FRAME; y += 1) {
    for (let x = 0; x < FRAME; x += 1) {
      const color = PALETTE[frame[y][x]] ?? PALETTE["."];
      const i = ((row * FRAME + y) * WIDTH + (col * FRAME + x)) * 4;
      sheet[i] = color[0];
      sheet[i + 1] = color[1];
      sheet[i + 2] = color[2];
      sheet[i + 3] = color[3];
    }
  }
}

const sheet = Buffer.alloc(WIDTH * HEIGHT * 4);
const idle = [
  drawHopper({ bob: 0, scarf: 0 }),
  drawHopper({ bob: 1, scarf: 1 }),
  drawHopper({ bob: 0, blink: true, scarf: 0 }),
  drawHopper({ bob: 1, scarf: 2 }),
];
const run = [0, 1, 2, 3, 4, 5].map((i) =>
  drawHopper({
    pose: "run",
    bob: i % 2,
    leg: i,
    arm: i % 2,
    scarf: i % 3,
  }),
);
const air = [
  drawHopper({ pose: "jump", bob: 0, scarf: 1 }),
  drawHopper({ pose: "jump", bob: 1, scarf: 2 }),
  drawHopper({ pose: "fall", bob: 0, scarf: 0 }),
  drawHopper({ pose: "fall", bob: 1, scarf: 1 }),
];

idle.forEach((frame, i) => blit(sheet, frame, i, 0));
run.forEach((frame, i) => blit(sheet, frame, i, 1));
air.forEach((frame, i) => blit(sheet, frame, i, 2));

const outPath = join(dirname(fileURLToPath(import.meta.url)), "..", "assets", "player_sheet.png");
mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, encodePng(WIDTH, HEIGHT, sheet));
console.log(`wrote ${outPath} (${WIDTH}x${HEIGHT})`);
