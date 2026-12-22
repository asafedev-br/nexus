// Tela "Cuidar do PC": diagnóstico, limpeza e organização. Nada é alterado sem um clique.
import { drawSectors } from "./hud.js";

const $ = (id) => document.getElementById(id);
const GB = 1024 ** 3;
const size = (bytes) => (bytes >= GB ? `${(bytes / GB).toFixed(1).replace(".", ",")} GB` : `${Math.round(bytes / 1024 ** 2)} MB`);

let data = null;
let demo = false;
let selected = -1;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function post(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Nexus": "painel" },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`o servidor respondeu ${response.status}`);
  return response.json();
}

/** Botão que pede um segundo clique antes de mexer em arquivos. */
function confirmable(button, question, action) {
  const label = button.textContent;
  let armed = false;
  button.onclick = async () => {
    if (!armed) {
      armed = true;
      button.textContent = question;
      setTimeout(() => ((armed = false), (button.textContent = label)), 5000);
      return;
    }
    armed = false;
    button.textContent = "Trabalhando...";
    button.disabled = true;
    try {
      $("done").textContent = await action();
    } catch (error) {
      $("done").textContent = `Não deu certo: ${error.message}. Confira se o NEXUS continua aberto.`;
    }
    button.textContent = label;
    button.disabled = false;
    await load();
  };
}

/** Destaca o ponto escolhido no núcleo e na lista. */
function pick(i) {
  selected = i;
  draw();
  const target = $("checks").children[i];
  target.scrollIntoView({ block: "nearest" });
  target.classList.remove("flash");
  void target.offsetWidth; // reinicia a animação
  target.classList.add("flash");
}

function draw() {
  const pending = data.checks.filter((c) => c.level !== "ok").length;
  drawSectors($("ring"), data.checks.map((c) => ({ title: c.title, level: c.level })), {
    count: pending || "ok",
    caption: pending === 1 ? "pede atenção" : pending ? "pedem atenção" : "tudo em ordem",
    selected,
    onPick: pick,
  });
  [...$("checks").children].forEach((item, i) => item.classList.toggle("sel", i === selected));
}

const tellTwin = () => document.dispatchEvent(new CustomEvent("nexus:info", { detail: data.info }));

function render() {
  const { info, checks, junk, moves } = data;
  tellTwin();
  const pending = checks.filter((c) => c.level !== "ok").length;
  $("care-headline").textContent = pending === 0 ? "Seu computador está em ordem" : pending === 1 ? "1 ponto pede atenção" : `${pending} pontos pedem atenção`;
  $("checks").replaceChildren(
    ...checks.map((c, i) => {
      const item = el("li", undefined, c.level);
      const head = el("h3");
      const number = el("button", String(i + 1), "number");
      number.type = "button";
      number.setAttribute("aria-label", `Destacar: ${c.title}`);
      number.onclick = () => pick(i);
      head.append(number, el("span", c.title));
      item.append(head, el("p", matchMedia("(min-width: 701px)").matches ? c.detail.replace("abaixo", "ao lado") : c.detail));
      return item;
    }),
  );
  draw();

  // Disco, temperatura e tempo ligado já são pontos da lista: aqui ficam só as peças.
  const specs = [
    ["Sistema", info.os],
    ["Processador", `${info.cpu} (${info.cores} núcleos, ${info.threads} linhas)`],
    ["Memória", `${info.memory_gb} GB`],
    ["Placa de vídeo", info.gpu ? `${info.gpu.name}, ${info.gpu.memory_gb} GB` : "não identificada"],
  ];
  $("specs").replaceChildren(...specs.flatMap(([k, v]) => [el("dt", k), el("dd", v)]));
  $("startup").replaceChildren(...info.startup.map((name) => el("li", name)));

  $("junk").replaceChildren(
    ...junk.map((j) => {
      const row = el("label", undefined, "junk");
      const box = el("input");
      box.type = "checkbox";
      box.value = j.id;
      box.checked = j.bytes > 0;
      box.disabled = j.bytes === 0;
      const text = el("span", j.label);
      text.append(el("small", `${j.files} arquivos em ${j.path}`));
      row.append(box, text, el("strong", size(j.bytes)));
      return row;
    }),
  );
  $("clean").disabled = demo || !junk.some((j) => j.bytes);

  const groups = new Map();
  for (const move of moves) groups.set(move.group, [...(groups.get(move.group) ?? []), move.name]);
  $("moves").replaceChildren(
    ...[...groups].map(([group, names]) => {
      const box = el("details");
      const head = el("summary", group === "Videos" ? "Vídeos" : group);
      head.append(el("strong", String(names.length)));
      const list = el("ul");
      list.append(...names.slice(0, 40).map((n) => el("li", n)));
      if (names.length > 40) list.append(el("li", `e mais ${names.length - 40}`));
      box.append(head, list);
      return box;
    }),
  );
  if (!groups.size) $("moves").append(el("p", "Nada solto há mais de um dia.", "muted"));
  $("organize").disabled = demo || !moves.length;
  $("undo").hidden = !data.undo;
}

export async function load() {
  if (demo) return render();
  $("care-headline").textContent = "Examinando o computador...";
  $("care").classList.add("scanning");
  try {
    const response = await fetch("api/care");
    if (!response.ok) throw new Error(String(response.status));
    data = await response.json();
    render();
  } catch {
    $("care-headline").textContent = "Não consegui examinar. Confira se o NEXUS continua aberto.";
  }
  $("care").classList.remove("scanning");
}

/** `example` vem da demonstração; sem ele, lê o computador de verdade. */
export function setupCare(example) {
  demo = Boolean(example);
  if (demo) data = example;
  if (demo) tellTwin();
  $("demo-note").hidden = !demo;

  confirmable($("clean"), "Clique de novo para apagar", async () => {
    const ids = [...document.querySelectorAll("#junk input:checked")].map((i) => i.value);
    const r = await post("api/cleanup", { ids });
    return `${r.removed} arquivos apagados, ${size(r.bytes)} liberados. ${r.kept} estavam em uso e ficaram.`;
  });
  confirmable($("organize"), "Clique de novo para mover", async () => `${(await post("api/organize")).moved} arquivos organizados em pastas. Dá para desfazer.`);
  $("undo").onclick = async () => {
    $("done").textContent = `${(await post("api/organize/undo")).restored} arquivos voltaram para o lugar.`;
    await load();
  };

  // Ao vivo, lê uma vez o que este computador tem, para o HUD mostrar discos e tempo ligado.
  if (!demo) fetch("api/info").then((r) => (r.ok ? r.json() : null)).then((info) => {
    if (!info || data) return;
    data = { info };
    tellTwin();
  }).catch(() => {});

  const tabs = document.querySelectorAll("#tabs [data-view]");
  // Cada tela tem um endereço; "disco" sozinho já é o nome de um cenário da demonstração.
  const hashes = { care: "cuidar", incidents: "travou", storage: "raio-x", network: "rede", apps: "aplicativos", health: "historico" };
  for (const tab of tabs) {
    tab.onclick = () => {
      const view = tab.dataset.view;
      for (const other of tabs) {
        $(other.dataset.view).hidden = other !== tab;
        other.setAttribute("aria-pressed", String(other === tab));
      }
      $("scenarios").classList.toggle("away", view !== "monitor");
      history.replaceState(null, "", hashes[view] ? `#${hashes[view]}` : "#");
      window.scrollTo(0, 0);
      if (view === "care") load();
      document.dispatchEvent(new CustomEvent("nexus:view", { detail: view }));
    };
  }
  const wanted = Object.keys(hashes).find((view) => location.hash === `#${hashes[view]}`);
  if (wanted) document.querySelector(`#tabs [data-view="${wanted}"]`).click();
}
