export interface GameEntry {
  id: string;
  title: string;
  description: string;
  command: string;
  port?: number;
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
    id: "pet-openworld",
    title: "ペットとオープンワールド",
    description:
      "Unreal Engine 5.9 の三人称ゲーム。広い地形をペットと一緒に走り回れます。",
    command: "games/pet-openworld/PetOpenWorld.uproject を Unreal Editor で開く",
  },
];
