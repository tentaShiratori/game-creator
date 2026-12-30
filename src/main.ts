import { GAMES } from "./games";
import "./style.css";

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) {
  throw new Error("#app が見つかりません");
}

const cards = GAMES.map((game) => {
  const play =
    game.port != null
      ? `<a class="play" href="http://localhost:${game.port}/">${game.title}をプレイ</a>`
      : `<p class="hint">${game.playHint ?? "このゲームは専用の起動コマンドで遊びます。"}</p>`;
  return `
    <article class="card">
      <h2>${game.title}</h2>
      <p>${game.description}</p>
      <p class="meta">起動: <code>${game.command}</code></p>
      ${play}
    </article>
  `;
}).join("");

app.innerHTML = `
  <main>
    <h1>Game Creator</h1>
    <p class="lead">遊びたいゲームを起動してから遊んでください。ブラウザゲームは各カードのプレイボタンを押します。</p>
    <section class="grid">${cards}</section>
  </main>
`;
