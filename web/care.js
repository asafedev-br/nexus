// Tela "Cuidar do PC": diagnóstico, limpeza e organização. Nada é alterado sem um clique.
const $ = (id) => document.getElementById(id);
const GB = 1024 ** 3;
const size = (bytes) => (bytes >= GB ? `${(bytes / GB).toFixed(1).replace(".", ",")} GB` : `${Math.round(bytes / 1024 ** 2)} MB`);

let data = null;
let demo = false;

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

/** Um arco por pendência; clicar leva até ela. Sem pendências, o anel fecha em ciano. */
function ring(pending) {
  const NS = "http://www.w3.org/2000/svg";
  const make = (name, attrs) => {
    const node = document.createElementNS(NS, name);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    return node;
  };
  const step = 360 / Math.max(1, pending.length);
  const gap = pending.length > 1 ? 6 : 0;
  const arcs = pending.map((check, i) => {
    const arc = make("circle", { r: 56, pathLength: 360, "stroke-dasharray": `${step - gap} ${360 - step + gap}`, transform: `rotate(${-90 + i * step})`, tabindex: 0, role: "button", "aria-label": check.title, class: check.level });
    const title = make("title", {});
    title.textContent = check.title;
    arc.append(title);
    const go = () => {
      const target = $("checks").children[i];
      target.scrollIntoView({ block: "center", behavior: "smooth" });
      target.classList.remove("flash");
      void target.offsetWidth; // reinicia a animação
      target.classList.add("flash");
    };
    arc.onclick = go;
    arc.onkeydown = (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), go());
    return arc;
  });
  const count = make("text", { y: 12 });
  count.textContent = pending.length || "ok";
  $("ring").replaceChildren(...(arcs.length ? arcs : [make("circle", { r: 56, class: "ok" })]), count);
}

function render() {
  const { info, checks, junk, moves } = data;
  const open = checks.filter((c) => c.level !== "ok"); // já vêm antes dos itens em ordem
  const pending = open.length;
  ring(open);
  $("care-headline").textContent = pending === 0 ? "Seu computador está em ordem" : pending === 1 ? "1 ponto pede atenção" : `${pending} pontos pedem atenção`;
  $("checks").replaceChildren(
    ...checks.map((c) => {
      const item = el("li", undefined, c.level);
      item.append(el("h3", c.title), el("p", c.detail));
      return item;
    }),
  );

  const specs = [
    ["Sistema", info.os],
    ["Processador", `${info.cpu} (${info.cores} núcleos, ${info.threads} linhas)`],
    ["Memória", `${info.memory_gb} GB`],
    ["Placa de vídeo", info.gpu ? `${info.gpu.name}, ${info.gpu.memory_gb} GB` : "não identificada"],
    ["Temperatura", info.gpu ? `${Math.round(info.gpu.temperature)} °C na placa de vídeo` : "sem sensor disponível"],
    ...info.disks.map((d) => [`Disco ${d.name}`, `${Math.round(d.free_gb)} GB livres de ${d.total_gb} GB`]),
    ["Ligado há", info.uptime_hours >= 48 ? `${Math.round(info.uptime_hours / 24)} dias` : `${Math.round(info.uptime_hours)} horas`],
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
      const head = el("summary", group);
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

  for (const tab of document.querySelectorAll("#tabs button")) {
    tab.onclick = () => {
      const care = tab.dataset.view === "care";
      $("care").hidden = !care;
      $("monitor").hidden = care;
      $("scenarios").classList.toggle("away", care);
      for (const other of document.querySelectorAll("#tabs button")) other.setAttribute("aria-pressed", String(other === tab));
      history.replaceState(null, "", care ? "#cuidar" : "#");
      if (care) load();
    };
  }
  if (location.hash === "#cuidar") document.querySelector('#tabs [data-view="care"]').click();
}
