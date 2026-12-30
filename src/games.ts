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
    description: "Godot 4 のオリジナル横スクロールアクション。ジャンプ、敵踏み、コイン、ゴール。ブラウザでも遊べます。",
    port: 5175,
    command: "npm run dev:hopdash",
  },
  {
    id: "pet-openworld",
    title: "ペットとオープンワールド",
    description:
      "Unreal Engine 5.9 の三人称ゲーム。犬のペットと一緒に広い地形を走り回れます。",
    command: "games/pet-openworld/PetOpenWorld.uproject を Unreal Editor で開く",
    playHint: "ブラウザでは起動しません。README の手順で Unreal Editor から開いてください。",
  },
];
