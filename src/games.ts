export interface GameEntry {
  id: string;
  title: string;
  description: string;
  port: number;
  command: string;
}

/** 新しいゲームを足したら、ここに1件追加する。 */
export const GAMES: GameEntry[] = [
  {
    id: "tetris",
    title: "テトリス",
    description: "10×20 の標準的なテトリス。ホールド、NEXT、ゴーストピース付き。",
    port: 5174,
    command: "npm run dev:tetris",
  },
];
