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
  const { info, checks, junk, moves, autostart = [], score } = data;
  tellTwin();
  const pending = checks.filter((c) => c.level !== "ok").length;
  const summary = pending === 0 ? "tudo em ordem" : pending === 1 ? "1 ponto pede atenção" : `${pending} pontos pedem atenção`;
  $("care-headline").textContent = score === undefined ? summary : `Nota ${score} de 100: ${summary}`;
  $("care-headline").title = "Começa em 100. Cada problema tira 15 pontos e cada ponto de atenção tira 7.";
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
  $("startup").replaceChildren(
    ...autostart.map((entry) => {
      const row = el("label", undefined, "toggle");
      const box = el("input");
      box.type = "checkbox";
      box.checked = entry.enabled;
      box.disabled = demo || !entry.editable;
      box.onchange = async () => {
        try {
          await post("api/startup", { id: entry.id, enabled: box.checked });
          $("done").textContent = `${entry.name}: ${box.checked ? "volta a abrir" : "não abre mais"} com o Windows.`;
        } catch (error) {
          $("done").textContent = `Não deu certo: ${error.message}.`;
        }
        await load();
      };
      const text = el("span", entry.name);
      if (!entry.editable) text.append(el("small", "vale para o computador todo: mude no Gerenciador de Tarefas"));
      row.append(box, text);
      return row;
    }),
  );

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

const DRIVE_GB = (bytes) => `${(bytes / GB).toFixed(1).replace(".", ",")} GB`;
let driveTimer = 0;
let shown = "";

function verdict({ drive: name, result: r, error }) {
  if (error) return `${name} Não deu certo: ${error}.`;
  if (!r) return "";
  const left = r.leftover ? ` Sobrou a pasta ${r.leftover}: pode apagar.` : " Os arquivos de teste foram apagados.";
  if (r.cancelled) return `${name} Teste interrompido.${left}`;
  if (r.ok === false) return `${name} Suspeito: o que foi gravado voltou diferente, depois de ${DRIVE_GB(r.tested)} dos ${DRIVE_GB(r.planned)} livres. Não guarde nada importante nele.${left}`;
  if (r.ok === null) return `${name} Sem conclusão: o disco parou de responder. Confira a conexão e teste de novo.${left}`;
  return r.tested ? `${name} Passou: ${DRIVE_GB(r.tested)} gravados e conferidos.${left}` : `${name} Sem espaço livre para testar.`;
}

async function drive() {
  clearTimeout(driveTimer);
  if ($("care").hidden) return;
  const response = await fetch("api/drive").catch(() => null);
  if (!response?.ok) return;
  const state = await response.json();
  const select = $("drive");
  const current = [...select.options].map((o) => o.value);
  // Só troca a lista quando muda, para não fechar o menu aberto.
  if (current.join() !== state.drives.join()) {
    const chosen = state.running ? state.drive : select.value;
    select.replaceChildren(...state.drives.map((name) => new Option(name, name, false, name === chosen)));
  }
  select.disabled = state.running;
  $("drive-test").hidden = state.running;
  $("drive-test").disabled = !state.drives.length;
  $("drive-cancel").hidden = !state.running;
  $("drive-progress").hidden = !state.running;
  const out = $("drive-result");
  if (state.running) {
    $("drive-progress").value = state.total ? state.done / state.total : 0;
    out.textContent = `${state.drive} ${state.phase === "gravando" ? "Gravando" : "Conferindo"} ${DRIVE_GB(state.done)} de ${DRIVE_GB(state.total)}`;
    shown = "";
  } else {
    // Escreve só quando muda: um aviso de erro do botão continua na tela.
    const text = verdict(state) || (state.drives.length ? "" : "Conecte um pendrive ou outro disco. O disco do Windows fica de fora.");
    if (text !== shown) out.textContent = shown = text;
  }
  // Parado, continua olhando: um pendrive pode ser conectado a qualquer momento.
  driveTimer = setTimeout(drive, state.running ? 1000 : 4000);
}

/** `example` vem da demonstração; sem ele, lê o computador de verdade. */
export function setupCare(example) {
  demo = Boolean(example);
  if (demo) data = example;
  if (demo) tellTwin();
  $("demo-note").hidden = !demo;

  $("drive-test").onclick = async () => {
    try {
      await post("api/drive/test", { drive: $("drive").value });
    } catch (error) {
      $("drive-result").textContent = `Não deu certo: ${error.message}.`;
      return;
    }
    await drive();
  };
  $("drive-cancel").onclick = () => post("api/drive/cancel").then(drive);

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
      if (view === "care") {
        load();
        if (!demo) drive();
      }
      document.dispatchEvent(new CustomEvent("nexus:view", { detail: view }));
    };
  }
  const wanted = Object.keys(hashes).find((view) => location.hash === `#${hashes[view]}`);
  if (wanted) document.querySelector(`#tabs [data-view="${wanted}"]`).click();
}
