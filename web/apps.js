// Aplicativos que vêm com o Windows: o que são, quando manter, e remoção um por vez com segundo clique.
import { drawSectors } from "./hud.js";

const $ = (id) => document.getElementById(id);

const EXAMPLES = [
  { id: "a", name: "Jogo de cartas de exemplo", about: "Jogos com anúncios.", keep: "Se você joga." },
  { id: "b", name: "Editor de vídeo de exemplo", about: "Edita vídeos curtos.", keep: "Se edita vídeos nele." },
  { id: "c", name: "Mapas de exemplo", about: "Mapas que funcionam sem internet.", keep: "Se usa mapas offline." },
];

let demo = false;
let busy = false;
let found = [];
let selected = 0;
let armed = 0;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function disarm() {
  clearTimeout(armed);
  armed = 0;
  const button = $("app-remove");
  button.textContent = "Remover";
  button.classList.remove("armed");
}

function pick(i) {
  if (busy) return;
  disarm();
  selected = i;
  draw();
}

/** Núcleo, lista e painel mostram o mesmo aplicativo escolhido. */
function draw(message) {
  selected = Math.max(0, Math.min(selected, found.length - 1));
  drawSectors($("app-ring"), found.map((a) => ({ title: a.name, level: "app" })), {
    count: found.length,
    caption: found.length === 1 ? "para avaliar" : "para avaliar",
    selected,
    onPick: pick,
  });
  const names = found.map((a, i) => {
    const item = el("li");
    const button = el("button");
    button.type = "button";
    button.setAttribute("aria-pressed", String(i === selected));
    button.append(el("b", String(i + 1)), el("span", a.name));
    button.onclick = () => pick(i);
    item.append(button);
    return item;
  });
  $("app-list").replaceChildren(...(names.length ? names : [el("li", message ?? "Nada da lista segura está instalado.", "empty")]));
  const app = found[selected];
  $("app-detail").hidden = !app;
  if (!app) return;
  $("app-name").textContent = app.name;
  $("app-about").textContent = app.about;
  $("app-keep").textContent = `Mantenha ${app.keep.charAt(0).toLowerCase()}${app.keep.slice(1)}`;
  $("app-remove").disabled = demo;
}

async function remove() {
  const app = found[selected];
  const button = $("app-remove");
  if (busy || !app) return;
  if (!armed) {
    button.textContent = "Clique de novo para remover";
    button.classList.add("armed");
    armed = setTimeout(disarm, 5000);
    return;
  }
  disarm();
  busy = true;
  button.textContent = "Removendo...";
  try {
    const response = await fetch("api/apps/remove", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Nexus": "painel" },
      body: JSON.stringify({ id: app.id }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail ?? `o servidor respondeu ${response.status}`);
    $("apps-done").textContent = `${result.removed} removido. Se precisar, instale de novo pela Microsoft Store.`;
    found = found.filter((a) => a !== app);
  } catch (error) {
    $("apps-done").textContent = `Não deu certo: ${error.message}`;
  }
  busy = false;
  button.textContent = "Remover";
  draw();
}

async function load() {
  if (demo) return draw();
  found = [];
  draw("Procurando aplicativos...");
  try {
    const response = await fetch("api/apps");
    if (!response.ok) throw new Error();
    found = await response.json();
    draw();
  } catch {
    draw("Não consegui listar. Confira se o NEXUS continua aberto.");
  }
}

export function setupApps(isDemo) {
  demo = isDemo;
  $("apps-note").hidden = !demo;
  if (demo) found = EXAMPLES;
  $("app-remove").onclick = remove;
  document.querySelector('#tabs [data-view="apps"]').addEventListener("click", () => !busy && load());
}
