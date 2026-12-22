// Uma tela para todas as ferramentas: lista, marcação e ações.
import { peripherals } from "./peripherals.js";
import { visual } from "./visual.js";
import { gpuBench } from "./bench.js";

const $ = (id) => document.getElementById(id);
const MANUAL = { novos: "Procurar no Windows Update", corrigir: "Analisar o computador", boot: "Ver os tempos (pede administrador)", duplicados: "Procurar duplicados", internet: "Testar a internet", benchmark: "Medir o desempenho", dns: "Testar os servidores", pontos: "Ver os pontos (pede administrador)" };
const ABOUT = {
  desligar: "Para deixar um download ou instalação terminando e o computador se desligar sozinho.",
  novos: "Drivers que o Windows Update oferece. Marque o que quer; antes de instalar o NEXUS garante um ponto de restauração.",
  corrigir: "Mostra só o que precisa de atenção. Você marca, o NEXUS cria um ponto de restauração e corrige.",
  restaurar: "Devolve drivers e redes Wi-Fi de um backup do NEXUS, em Documentos ou num pendrive. Use só backups que você mesmo fez.",
  sobras: "Pastas que ficaram de programas desinstalados pelo NEXUS. Podem guardar perfis e jogos salvos: confira cada uma. Nada vem marcado e tudo vai para a Lixeira.",
  boot: "Quanto o Windows demorou para ligar nas últimas vezes.",
  removidos: "Aplicativos do Windows que o NEXUS removeu.",
  ajustes: "Cada ajuste vale só para o seu usuário, guarda o valor de antes e volta atrás. Nada aqui desliga proteção.",
  duplicados: "Compara o conteúdo dos arquivos das suas pastas. Nada vem marcado, o que sair vai para a Lixeira e uma cópia sempre fica.",
  instalar: "Instala pelo winget, o instalador da Microsoft, direto do site de cada fabricante.",
  atualizar: "Programas com versão nova. Feche o programa antes de atualizar.",
  desinstalar: "Abre o desinstalador de cada programa marcado, um por vez.",
  ficha: "O que tem dentro do computador. Sem seu nome, nome do PC ou número de série.",
  saude: "Estado que o próprio disco informa. Temperatura e desgaste só aparecem quando o disco os entrega sem administrador.",
  otimizar: "O SSD recebe TRIM e o HD é desfragmentado. O Windows vai pedir permissão de administrador.",
  drivers: "Aparelhos que o Windows marcou com problema.",
  bateria: "Quanto a bateria ainda guarda comparado com quando era nova.",
  win11: "Requisitos do Windows 11, item por item.",
  internet: "Descobre se a demora é no roteador ou no provedor. Usa o servidor de teste da Cloudflare.",
  dns: "Um DNS mais rápido faz os sites começarem a abrir antes. A troca vale para o computador todo e tem volta.",
  benchmark: "Mede processador, memória, disco e placa de vídeo. 1000 pontos é a referência: acima é melhor, 500 é metade. Só se comparam com outros testes do NEXUS.",
  reparar: "Ferramentas oficiais do Windows. As marcadas como Administrador pedem permissão.",
  pontos: "Um ponto de restauração devolve o Windows a como estava antes. Crie um antes de instalar algo desconhecido.",
  desfazer: "O que o NEXUS mudou nos ajustes e na inicialização.",
  backup: "Guarde antes de formatar. Fica em Documentos; copie para um pendrive.",
  pos: "A ordem que evita retrabalho depois de formatar.",
  perifericos: "Testa teclado, mouse, controle, tela, som, microfone e câmera. Nada é gravado nem enviado.",
};
const EMPTY = {
  novos: "Nenhum driver novo no Windows Update.",
  corrigir: "Nada precisa de atenção.",
  restaurar: "Nenhum backup do NEXUS encontrado.",
  sobras: "Nenhuma sobra encontrada.",
  boot: "O Windows não registrou tempos de boot.",
  removidos: "O NEXUS não removeu nenhum aplicativo.",
  duplicados: "Nenhum arquivo repetido acima de 256 KB.",
  atualizar: "Tudo atualizado.",
  drivers: "Nenhum aparelho com problema.",
  bateria: "Este computador não tem bateria.",
  desfazer: "O NEXUS ainda não mudou nada.",
  pontos: "Nenhum ponto de restauração.",
  instalar: "Nada encontrado.",
};
const RELOAD = ["sobras", "ajustes", "duplicados", "atualizar", "desinstalar", "otimizar", "desfazer", "pontos"];
const STEPS = [
  ["Fez backup antes? Devolva drivers e Wi-Fi", "restaurar"],
  ["Crie um ponto de restauração", "pontos"],
  ["Rode o Windows Update e confira os drivers", "drivers"],
  ["Remova os apps de propaganda", "aplicativos"],
  ["Instale seus programas", "instalar"],
  ["Aplique os ajustes que quiser", "ajustes"],
  ["Confira a saúde dos discos", "discos"],
];

let tool = "";
let ctx = null;
let timer = 0;
let stop = null;
let term = "";

const size = (bytes) => bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(1).replace(".", ",")} GB` : bytes >= 1024 ** 2 ? `${Math.round(bytes / 1024 ** 2)} MB` : bytes ? `${Math.max(1, Math.round(bytes / 1024))} KB` : "";

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

async function call(name, body) {
  const response = await fetch(`api/tools/${name}`, {
    method: body ? "POST" : "GET",
    headers: { "x-nexus": "painel", "content-type": "application/json" },
    body: body && JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "o NEXUS não respondeu");
  return data;
}

const chosen = () => [...document.querySelectorAll("#tool-rows input:checked")].map((i) => i.value);

function draw(state, message) {
  const rows = state.rows;
  $("tool-status").className = state.error ? "bad" : "";
  $("tool-status").textContent = state.running ? `Trabalhando${state.step ? `: ${state.step}` : ""}...` : state.error ? `Não deu certo: ${state.error}.` : message || state.message || "";

  const selectable = state.actions.some((a) => a.select);
  const marked = new Set(chosen());
  $("tool-rows").replaceChildren(...(rows ?? []).map((r) => {
    const text = el("span", { className: "what" }, el("b", { textContent: r.label }));
    const detail = [r.detail, r.size ? size(r.size) : ""].filter(Boolean).join(" · ");
    if (detail) text.append(el("small", { textContent: detail }));
    const inner = [text];
    if (r.badge) inner.push(el("span", { className: `badge ${r.level}`, textContent: r.badge }));
    if (selectable && r.id !== undefined) inner.unshift(el("input", { type: "checkbox", value: r.id, checked: marked.has(String(r.id)), disabled: state.running }));
    return el("li", {}, el(selectable ? "label" : "div", {}, ...inner));
  }));
  if (tool === "benchmark" && rows?.length) $("tool-rows").prepend(el("li", {}, visual(tool, rows)));
  if (rows && !rows.length && !state.running && !state.error) $("tool-rows").append(el("li", { className: "muted", textContent: EMPTY[tool] ?? "Nada a mostrar." }));

  const buttons = state.actions.map((a) => {
    const button = el("button", { type: "button", textContent: a.label, disabled: state.running || (a.select && !rows?.length) });
    let armed = 0;
    button.onclick = async () => {
      const ids = a.select ? chosen() : [];
      if (a.select && !ids.length) return void ($("tool-status").textContent = "Marque pelo menos um item.");
      if (a.confirm && !armed) {
        button.textContent = `Clique de novo: ${a.label.toLowerCase()}${a.select ? ` (${ids.length})` : ""}`;
        armed = setTimeout(() => { armed = 0; button.textContent = a.label; }, 4000);
        return;
      }
      clearTimeout(armed);
      send({ action: a.id, ids });
    };
    return button;
  });
  if (MANUAL[tool]) buttons.unshift(el("button", { type: "button", className: "go", textContent: MANUAL[tool], disabled: state.running, onclick: () => send({}) }));
  else if (tool !== "instalar") buttons.push(el("button", { type: "button", textContent: "Atualizar a lista", disabled: state.running, onclick: () => send({}) }));
  if (tool === "ficha" && rows?.length) {
    const report = rows.map((r) => `${r.label}: ${r.detail}`).join("\n");
    buttons.unshift(el("button", { type: "button", textContent: "Copiar resumo", onclick: () => navigator.clipboard.writeText(report).then(() => ($("tool-status").textContent = "Resumo copiado.")) }));
  }
  if (tool === "ajustes" && rows?.length) {
    for (const profile of ["Leve", "Equilibrado", "Extremo"]) buttons.push(el("button", { type: "button", textContent: `Marcar ${profile}`, disabled: state.running, onclick: () => {
      const wanted = new Set(rows.filter((r) => r.profiles?.includes(profile)).map((r) => r.id));
      for (const box of document.querySelectorAll("#tool-rows input")) box.checked = wanted.has(box.value);
      $("tool-status").textContent = `${wanted.size} ajustes marcados. Confira e clique em Aplicar.`;
    } }));
  }
  $("tool-actions").replaceChildren(...buttons);
  if (tool === "benchmark") return; // a parte de cima é o teste da placa de vídeo
  const art = rows?.length && !state.running ? visual(tool, rows) : null;
  $("tool-extra").replaceChildren(...(art ? [art] : []));
}

/** Acompanha a tarefa até acabar; só a ferramenta aberta é desenhada. */
function follow(name, state, after) {
  if (name !== tool) return;
  draw(state, after?.message);
  if (!state.running) {
    if (after?.acted && !state.error && RELOAD.includes(name)) send({}, state.message);
    return;
  }
  timer = setTimeout(async () => {
    try {
      follow(name, await call(name), after);
    } catch (error) {
      $("tool-status").textContent = `Não deu certo: ${error.message}.`;
    }
  }, 900);
}

async function send(body, message) {
  clearTimeout(timer);
  const name = tool;
  try {
    follow(name, await call(name, { term, ...body }), { acted: Boolean(body.action), message });
  } catch (error) {
    if (name === tool) $("tool-status").textContent = `Não deu certo: ${error.message}.`;
  }
}

export function leaveTool() {
  clearTimeout(timer);
  stop?.();
  stop = null;
  tool = "";
}

export async function openTool(name, context) {
  tool = name;
  ctx = context;
  term = "";
  $("tool-title").textContent = context.name;
  $("tool-about").textContent = ABOUT[name] ?? "";
  $("tool-status").textContent = "";
  for (const id of ["tool-actions", "tool-rows", "tool-extra"]) $(id).replaceChildren();
  $("tool-search").hidden = name !== "instalar";
  $("tool-term").value = "";
  if (name === "pos") {
    $("tool-rows").append(...STEPS.map(([text, hash], i) => el("li", {}, el("div", {}, el("span", { className: "what" }, el("b", { textContent: `${i + 1}. ${text}` })),
      el("button", { type: "button", textContent: "Abrir", onclick: () => ctx.go(hash) })))));
    return;
  }
  if (name === "perifericos") return void (stop = peripherals($("tool-extra")));
  if (name === "benchmark") stop = gpuBench($("tool-extra"));
  if (context.demo) {
    $("tool-status").textContent = "Na demonstração não há computador para examinar. Baixe o NEXUS para usar.";
    return;
  }
  try {
    const state = await call(name);
    if (name !== tool) return;
    if (state.running || state.rows || MANUAL[name]) follow(name, state);
    else send({});
  } catch (error) {
    $("tool-status").textContent = `Não deu certo: ${error.message}.`;
  }
}

$("tool-search").onsubmit = (e) => {
  e.preventDefault();
  term = $("tool-term").value;
  send({});
};
