export interface GameEntry {
  id: string;
  title: string;
  description: string;
  command: string;
  port?: number;
  playHint?: string;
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
  {
    id: "hopdash",
    title: "ホップダッシュ",
    description: "Godot 4 のオリジナル横スクロールアクション。ジャンプ、敵踏み、コイン、ゴール。",
    command: "npm run dev:hopdash",
    playHint: "Godot 4 で起動します。ブラウザ用サーバーはありません。",
  },
];
