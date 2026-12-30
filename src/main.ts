import { GAMES } from "./games";
import "./style.css";

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) {
  throw new Error("#app が見つかりません");
}

const cards = GAMES.map((game) => {
  const href = `http://localhost:${game.port}/`;
  return `
    <article class="card">
      <h2>${game.title}</h2>
      <p>${game.description}</p>
      <p class="meta">起動: <code>${game.command}</code></p>
      <a class="play" href="${href}">プレイする</a>
    </article>
  `;
}).join("");

app.innerHTML = `
  <main>
    <h1>Game Creator</h1>
    <p class="lead">遊びたいゲームを起動してから「プレイする」を押してください。</p>
    <section class="grid">${cards}</section>
  </main>
`;
