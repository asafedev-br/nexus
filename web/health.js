// Histórico de saúde: uma régua de tempo cruza todas as medidas. O resumo vem pronto do Python.
import { attr, changed } from "./hud.js";

const $ = (id) => document.getElementById(id);
const REFRESH = 60_000;
const ROWS = [
  { key: "cpu", name: "Processador", unit: "%" },
  { key: "memoria", name: "Memória", unit: "%" },
  { key: "disco", name: "Disco", unit: "%" },
  { key: "temperatura", name: "Temperatura", unit: "°C" },
  { key: "alertas", name: "Alertas", unit: "" },
];

const state = { data: null, range: "", selected: null, error: false, timer: 0, demo: false };

const write = (node, text) => node.textContent !== text && (node.textContent = text);
const number = (v) => v.toLocaleString("pt-BR", { maximumFractionDigits: 0 });

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const ready = (range) => Boolean(state.data?.[range].phrase);

function choose(key) {
  state.selected = key;
  draw();
}

/** Monta colunas e botões; só quando os dados ou a visão mudam. */
function build(points, rows) {
  const alerts = Math.max(1, ...points.map((p) => p.alertas));
  $("health-rows").replaceChildren(
    ...rows.map(({ key, name }) => {
      const row = el("section", undefined, `row ${key}`);
      const head = el("div", undefined, "row-head");
      head.append(el("h3", name), el("strong"), el("span"));
      const bars = el("div", undefined, "bars");
      bars.setAttribute("aria-hidden", "true");
      bars.append(
        ...points.map((p) => {
          const column = el("div");
          column.dataset.key = p.key;
          column.onclick = () => choose(p.key);
          const value = p[key];
          if (key === "alertas") {
            if (value) column.append(el("i", String(value)));
            column.style.setProperty("--value", `${(value / alerts) * 100}%`);
          } else if (value !== null) {
            column.style.setProperty("--value", `${Math.min(100, value)}%`);
            column.style.setProperty("--peak", `${Math.min(100, p[`${key}_max`])}%`);
            column.append(el("i"), el("u"));
          }
          return column;
        }),
      );
      row.append(head, bars);
      return row;
    }),
  );
  // Com muitas horas, um rótulo a cada quatro já localiza.
  const every = points.length > 12 ? 4 : 1;
  $("health-axis").replaceChildren(
    ...points.map((p, i) => {
      const button = el("button");
      button.type = "button";
      button.dataset.key = p.key;
      button.onclick = () => choose(p.key);
      button.setAttribute("aria-label", p.name);
      button.append(el("span", (points.length - 1 - i) % every ? "" : p.label));
      return button;
    }),
  );
}

function draw() {
  const { data, error } = state;
  const view = data?.[state.range || "dias"];
  const phrase = error ? "Não consegui ler o histórico" : !data ? "Lendo o histórico..." : view.phrase ?? "Ainda não há histórico para comparar";
  write($("health-phrase"), phrase);
  for (const button of $("health-range").children) attr(button, "aria-pressed", button.dataset.range === (state.range || "dias"));
  $("health-range").hidden = !data;
  const points = view?.points ?? [];
  const known = points.filter((p) => p.count);
  $("health-board").hidden = error || !known.length;
  const empty = $("health-empty");
  empty.hidden = !error && (!data || Boolean(view.phrase));
  write(empty, error
    ? "Confira se o NEXUS continua aberto. A tela tenta de novo sozinha."
    : state.range === "horas"
      ? "A comparação por hora precisa de leituras em 2 horas diferentes. Deixe o NEXUS aberto e volte depois."
      : ready("horas")
        ? "A comparação por dia precisa de leituras em 2 dias. Enquanto isso, veja Por hora."
        : "A comparação por dia precisa de leituras em 2 dias. Deixe o NEXUS aberto e volte depois.");
  if (error || !known.length) return;

  const rows = ROWS.filter((r) => r.key !== "temperatura" || known.some((p) => p.temperatura !== null));
  if (changed($("health-rows"), JSON.stringify([points, rows.length]))) build(points, rows);

  const selected = points.find((p) => p.key === state.selected) ?? known.at(-1);
  const previous = known.filter((p) => p.key < selected.key).at(-1);
  write($("health-when"), `${selected.name}${selected.count ? "" : ": sem leituras"}${selected.avisos.length ? `. Avisos: ${selected.avisos.join("; ")}.` : ""}`);
  for (const { key, unit } of rows) {
    const [, value, note] = $("health-rows").querySelector(`.${key} .row-head`).children;
    const current = selected[key];
    write(value, current === null ? "sem dado" : `${number(current)}${unit}`);
    if (key === "alertas") {
      write(note, `${number(points.reduce((sum, p) => sum + p.alertas, 0))} no total`);
      continue;
    }
    const diff = current === null || !previous || previous[key] === null ? null : Math.round(current) - Math.round(previous[key]);
    const size = Math.abs(diff);
    const measure = key === "temperatura" ? "°C" : size === 1 ? "ponto" : "pontos";
    const change = diff === null ? "" : diff === 0 ? " · igual ao anterior" : ` · ${number(size)} ${measure} ${diff > 0 ? "acima" : "abaixo"} do anterior`;
    write(note, current === null ? "" : `pico ${number(selected[`${key}_max`])}${unit}${change}`);
  }
  for (const node of document.querySelectorAll("#health-rows .bars > div, #health-axis button")) {
    node.classList.toggle("on", Number(node.dataset.key) === selected.key);
    if (node.tagName === "BUTTON") attr(node, "aria-pressed", Number(node.dataset.key) === selected.key);
  }
}

async function load() {
  clearTimeout(state.timer);
  try {
    if (!(state.demo && state.data)) {
      const response = await fetch(state.demo ? "health.json" : "api/health");
      if (!response.ok) throw new Error();
      state.data = await response.json();
    }
    state.error = false;
    // A primeira visão é a que já tem o que comparar.
    state.range ||= !ready("dias") && ready("horas") ? "horas" : "dias";
  } catch {
    state.error = true;
  }
  if ($("health").hidden) return;
  draw();
  if (!state.demo) state.timer = setTimeout(load, REFRESH);
}

export function setupHealth(isDemo) {
  state.demo = isDemo;
  $("health").querySelector(".example-note").hidden = !isDemo;
  for (const button of $("health-range").children) {
    button.onclick = () => {
      state.range = button.dataset.range;
      state.selected = null;
      draw();
    };
  }
  // O endereço #historico abre a tela antes de este módulo estar pronto.
  if (!$("health").hidden) {
    draw();
    load();
  }
}

document.addEventListener("nexus:view", (e) => {
  clearTimeout(state.timer);
  if (e.detail !== "health") return;
  draw();
  load();
});
