// Três telas só de leitura: por que travou, o que ocupa o disco e o que usa a rede.
import { attr, changed, drawSectors } from "./hud.js";

const $ = (id) => document.getElementById(id);
const GB = 1024 ** 3;
const MB = 1024 ** 2;
const DAY = 86_400;

const number = (v, digits = 1) => v.toLocaleString("pt-BR", { maximumFractionDigits: digits });
const size = (bytes) => (bytes >= GB ? `${number(bytes / GB)} GB` : bytes >= MB ? `${number(bytes / MB, 0)} MB` : `${number(bytes / 1024, 0)} KB`);
const speed = (bytes) => (bytes >= MB ? `${number(bytes / MB)} MB/s` : `${number(bytes / 1024, 0)} KB/s`);
const times = (n) => (n === 1 ? "1 vez" : `${n} vezes`);
const when = (seconds) => new Date(seconds * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const write = (node, text) => node.textContent !== text && (node.textContent = text);

/** Nomes e caminhos vêm do computador: sempre entram como texto. */
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

/** Lista lateral com linhas guia; o item escolhido é o mesmo do núcleo. */
function pickList(list, rows, selected, onPick, empty) {
  if (changed(list, JSON.stringify([rows, empty]))) {
    list.replaceChildren(
      ...rows.map((row, i) => {
        const item = el("li");
        const button = el("button", undefined, row.level ?? "");
        button.type = "button";
        button.onclick = () => onPick(i);
        const text = el("span", row.title);
        if (row.note) text.append(el("small", row.note));
        button.append(el("b", String(i + 1)), text);
        item.append(button);
        return item;
      }),
    );
    if (!rows.length && empty) list.append(el("li", empty, "empty"));
  }
  list.querySelectorAll("button").forEach((b, i) => attr(b, "aria-pressed", i === selected));
}

let demo = false;
let disks = [];
let view = "monitor";

/* ---------- Por que travou ---------- */

const hour = 3600;
function exampleIncidents() {
  const now = Math.floor(Date.now() / 1000);
  return {
    available: true,
    days: 7,
    items: [
      { level: "problema", title: "O PC desligou sem encerrar o Windows", advice: "Confira tomada e cabo de força. Se repetir, veja a temperatura e teste a fonte.", count: 2, last: now - 20 * hour },
      { level: "atencao", title: "A placa de vídeo parou e voltou", advice: "Atualize o driver da placa de vídeo.", count: 3, last: now - 52 * hour },
      { level: "atencao", title: "Um programa parou de responder: editor.exe", advice: "Atualize ou reinstale o programa.", count: 5, last: now - 110 * hour },
    ],
  };
}

const incidents = { data: null, selected: 0, loading: false, error: false };

function drawIncidents() {
  const { data, loading, error } = incidents;
  const items = data?.items ?? [];
  const days = data?.days ?? 7;
  const pick = (i) => {
    incidents.selected = i;
    drawIncidents();
  };
  const headline = loading ? "Lendo os registros do Windows..." : error ? "Não consegui ler os registros" : !data.available ? "Só funciona no Windows" : items.length ? "O que aconteceu neste computador" : `Nada registrado nos últimos ${days} dias`;
  write($("why-headline"), headline);
  write($("why-hint"), loading ? "Pode levar alguns segundos." : error ? "Confira se o NEXUS continua aberto." : !data.available ? "Esta tela usa o registro de eventos do Windows, que não respondeu aqui." : items.length ? `Registros dos últimos ${days} dias. O número no anel é o mesmo da lista.` : "O Windows não anotou travamentos nem erros conhecidos nesse período.");
  drawSectors($("why-ring"), items.map((i) => ({ title: `${i.title}, ${times(i.count)}`, level: i.level })), {
    count: loading || error || !data.available ? "..." : items.length || "ok",
    caption: loading ? "lendo" : error || !data.available ? "sem leitura" : items.length === 1 ? "tipo de falha" : items.length ? "tipos de falha" : "sem registros",
    selected: incidents.selected,
    onPick: pick,
  });
  pickList($("why-list"), items.map((i) => ({ title: i.title, note: `${when(i.last)} · ${times(i.count)}`, level: i.level })), incidents.selected, pick, loading ? "Lendo..." : "Nada para listar.");

  // Régua dos dias: onde caiu a última vez de cada falha.
  const line = $("why-line");
  line.hidden = !items.length;
  if (items.length && changed(line, JSON.stringify([items, days]))) {
    const now = Date.now() / 1000;
    const start = now - days * DAY;
    const track = el("div", undefined, "track");
    track.append(
      ...items.map((item, i) => {
        const mark = el("button", String(i + 1), item.level);
        mark.type = "button";
        mark.style.left = `${Math.max(0, Math.min(100, ((item.last - start) / (now - start)) * 100))}%`;
        mark.setAttribute("aria-label", `${item.title}, ${when(item.last)}`);
        mark.onclick = () => pick(i);
        return mark;
      }),
    );
    const ends = el("p", undefined, "ends");
    ends.append(el("span", `há ${days} dias`), el("span", "agora"));
    line.replaceChildren(el("p", "Última vez de cada falha", "muted"), track, ends);
  }

  const item = items[incidents.selected];
  $("why-detail").hidden = !item;
  if (!item) return;
  write($("why-title"), item.title);
  write($("why-level"), item.level === "problema" ? "Problema: cuide disso primeiro" : "Atenção: acompanhe se repetir");
  $("why-level").className = item.level;
  write($("why-when"), `Aconteceu ${times(item.count)}. A última em ${when(item.last)}.`);
  write($("why-advice"), item.advice);
}

async function loadIncidents() {
  if (incidents.loading) return;
  if (demo) {
    incidents.data ??= exampleIncidents();
    return drawIncidents();
  }
  incidents.loading = true;
  incidents.error = false;
  drawIncidents();
  try {
    const response = await fetch("api/incidents");
    if (!response.ok) throw new Error(String(response.status));
    incidents.data = await response.json();
    incidents.selected = 0;
  } catch {
    incidents.data = null;
    incidents.error = true;
  }
  incidents.loading = false;
  drawIncidents();
}

/* ---------- Disco ---------- */

function exampleStorage(root) {
  // O disco de exemplo tem 466 GB com 135 GB livres, os mesmos 71% do monitor.
  const list = root
    ? [["Users", 162], ["Arquivos de Programas", 88], ["Windows", 41], ["Jogos", 30], ["ProgramData", 10]]
    : [["Videos", 61], ["Downloads", 34], ["Imagens", 22], ["AppData", 19], ["Documentos", 8], ["Música", 4]];
  const folders = list.map(([name, gb]) => ({ name, bytes: gb * GB }));
  const base = root || "C:\\Users\\exemplo\\";
  return {
    root: base,
    partial: false,
    total: folders.reduce((sum, f) => sum + f.bytes, 0),
    folders,
    files: [["Videos\\aula-gravada.mp4", 6.4], ["Downloads\\instalador-exemplo.iso", 5.2], ["Videos\\viagem.mov", 3.1], ["Downloads\\fotos-antigas.zip", 2.3], ["Documentos\\projeto.psd", 0.9]]
      .map(([path, gb]) => ({ path: `${base}${path}`, bytes: gb * GB })),
  };
}

const storage = { root: "", data: null, selected: 0, loading: false, error: "" };

function drawStorage() {
  const { data, loading, error } = storage;
  const folders = data ? [...data.folders] : [];
  const rest = data ? data.total - folders.reduce((sum, f) => sum + f.bytes, 0) : 0;
  if (rest > 0) folders.push({ name: "Todo o resto", bytes: rest });
  const share = (f) => `${number((f.bytes / Math.max(1, data.total)) * 100, 0)}%`;
  const pick = (i) => {
    storage.selected = i;
    drawStorage();
  };

  const roots = [["", "Minha pasta"], ...disks.map((d) => [d.name, `Disco ${d.name}`])];
  if (changed($("disk-roots"), JSON.stringify([roots, storage.root, loading]))) {
    $("disk-roots").replaceChildren(
      ...roots.map(([root, label]) => {
        const button = el("button", label);
        button.type = "button";
        button.disabled = loading;
        button.setAttribute("aria-pressed", String(root === storage.root));
        button.onclick = () => {
          storage.root = root;
          storage.data = null;
          storage.error = "";
          if (demo) storage.data = exampleStorage(root);
          drawStorage();
        };
        return button;
      }),
    );
  }
  const button = $("disk-scan");
  button.disabled = loading || demo;
  write(button, loading ? "Examinando..." : data ? "Examinar de novo" : "Examinar");

  write($("disk-headline"), loading ? "Examinando. Pode levar até 20 segundos." : error ? "Não deu para examinar" : data ? "O que mais ocupa espaço" : "Escolha o que examinar");
  write($("disk-hint"), error || (data ? data.root : "Só leitura: o NEXUS soma os tamanhos e não apaga nada."));
  $("disk-partial").hidden = !data?.partial;

  drawSectors($("disk-ring"), folders.map((f) => ({ title: `${f.name}, ${size(f.bytes)}`, level: "app", weight: f.bytes })), {
    count: data ? size(data.total) : loading ? "..." : "?",
    caption: data ? (data.partial ? "somados até agora" : "somados") : loading ? "somando" : "nada examinado",
    selected: storage.selected,
    onPick: pick,
  });
  pickList($("disk-list"), folders.map((f) => ({ title: f.name, note: `${size(f.bytes)} · ${share(f)}` })), storage.selected, pick, data ? "Pasta vazia." : "Nada examinado ainda.");

  const files = $("disk-files");
  files.closest(".panel").hidden = !data;
  if (data && changed(files, JSON.stringify(data.files))) {
    files.replaceChildren(
      ...data.files.map((f) => {
        const item = el("li");
        const cut = Math.max(f.path.lastIndexOf("\\"), f.path.lastIndexOf("/"));
        const name = el("span", f.path.slice(cut + 1));
        name.append(el("small", f.path.slice(0, cut)));
        item.append(name, el("strong", size(f.bytes)));
        return item;
      }),
    );
  }
}

async function scan() {
  if (storage.loading || demo) return;
  storage.loading = true;
  storage.error = "";
  storage.data = null;
  storage.selected = 0;
  drawStorage();
  try {
    const response = await fetch(`api/storage?root=${encodeURIComponent(storage.root)}`, { headers: { "X-Nexus": "painel" } });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail ?? `o servidor respondeu ${response.status}`);
    storage.data = result;
  } catch (error) {
    storage.error = `${error.message}. Confira se o NEXUS continua aberto.`;
  }
  storage.loading = false;
  drawStorage();
}

/* ---------- Rede ---------- */

const EXAMPLE_NETWORK = {
  down: 2.4 * MB,
  up: 180 * 1024,
  programs: [{ name: "navegador.exe", connections: 14 }, { name: "sincronizador.exe", connections: 6 }, { name: "chat.exe", connections: 3 }, { name: "jogos.exe", connections: 2 }],
};
const network = { data: null, past: [], selected: 0, timer: 0, turn: 0, error: false };

function drawNetwork() {
  const { data, error, past } = network;
  const programs = data?.programs ?? [];
  const total = programs.reduce((sum, p) => sum + p.connections, 0);
  const links = (n) => (n === 1 ? "1 conexão" : `${n} conexões`);
  const pick = (i) => {
    network.selected = i;
    drawNetwork();
  };
  write($("net-headline"), error ? "Não consegui ler a rede" : data ? "Quem está usando a internet" : "Medindo...");
  write($("net-hint"), error ? "Confira se o NEXUS continua aberto." : "A velocidade é do computador inteiro. Por programa, o Windows informa só as conexões abertas.");
  drawSectors($("net-ring"), programs.map((p) => ({ title: `${p.name}, ${links(p.connections)}`, level: "app", weight: p.connections })), {
    count: data ? total : "...",
    caption: total === 1 ? "conexão aberta" : "conexões abertas",
    selected: network.selected,
    onPick: pick,
  });
  pickList($("net-list"), programs.map((p) => ({ title: p.name, note: links(p.connections) })), network.selected, pick, data ? "Nenhum programa conectado agora." : "Medindo...");
  const top = Math.max(1, ...past.flatMap((p) => [p.down, p.up]));
  for (const key of ["down", "up"]) {
    write($(`net-${key}`), data ? speed(data[key]) : "...");
    const line = past.map((p, i) => `${i ? "L" : "M"}${(past.length < 2 ? 0 : (i / (past.length - 1)) * 100).toFixed(1)} ${(96 - (p[key] / top) * 90).toFixed(1)}`).join("");
    attr($(`net-${key}-line`), "d", line);
  }
  write($("net-scale"), past.length > 1 ? `Desde que a tela foi aberta, pico de download de ${speed(Math.max(0, ...past.map((p) => p.down)))}.` : "O gráfico começa na segunda leitura.");
}

function record(data) {
  network.data = data;
  network.past.push(data);
  if (network.past.length > 40) network.past.shift();
}

function stopNetwork() {
  clearTimeout(network.timer);
  network.turn += 1; // a resposta que ainda estiver a caminho é descartada
}

async function watchNetwork() {
  stopNetwork();
  if (demo) {
    // Algumas leituras de exemplo, para o gráfico ter o que mostrar.
    if (!network.past.length) [0.3, 0.5, 0.45, 0.9, 0.7, 1.3, 0.8, 1].forEach((k) => record({ ...EXAMPLE_NETWORK, down: EXAMPLE_NETWORK.down * k, up: EXAMPLE_NETWORK.up * (1.4 - k / 2) }));
    return drawNetwork();
  }
  const turn = network.turn;
  const started = Date.now();
  // Com a aba do navegador escondida não há o que medir.
  if (!document.hidden) {
    try {
      const response = await fetch("api/network");
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (turn !== network.turn) return;
      network.error = false;
      record(data);
    } catch {
      if (turn !== network.turn) return;
      network.error = true;
    }
    drawNetwork();
  }
  network.timer = setTimeout(watchNetwork, Math.max(500, 3000 - (Date.now() - started)));
}

/* ---------- ligação ---------- */

export function setupViews(isDemo) {
  demo = isDemo;
  for (const node of document.querySelectorAll(".example-note")) node.hidden = !demo;
  $("disk-scan").onclick = scan;
  if (demo) storage.data = exampleStorage("");
}

document.addEventListener("nexus:info", (e) => {
  disks = e.detail.disks ?? [];
  if (view === "storage") drawStorage();
});

document.addEventListener("nexus:view", (e) => {
  view = e.detail;
  stopNetwork();
  if (view === "incidents") loadIncidents();
  if (view === "storage") drawStorage();
  if (view === "network") {
    network.past = [];
    network.data = null;
    drawNetwork();
    watchNetwork();
  }
});
