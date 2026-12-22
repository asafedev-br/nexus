// Áreas na barra de baixo, ferramentas nas abas de cima.
import { openTool, leaveTool } from "./tools.js";

const $ = (id) => document.getElementById(id);

// [endereço, nome, o que mostra, palavras da busca]. "t:" é uma ferramenta da tela única.
const AREAS = {
  monitor: [["", "Monitor", "monitor", "processador memória gráfico alerta"]],
  cuidar: [
    ["corrigir", "Corrigir tudo", "t:corrigir", "problemas atenção consertar automático"],
    ["cuidar", "Limpeza e nota", "care", "nota saúde limpar temporários organizar downloads inicialização pendrive falso ssd"],
    ["ajustes", "Ajustes do Windows", "t:ajustes", "otimizar propaganda privacidade barra explorador"],
    ["duplicados", "Arquivos duplicados", "t:duplicados", "repetidos cópias espaço"],
  ],
  programas: [
    ["instalar", "Instalar", "t:instalar", "programas winget baixar"],
    ["atualizar", "Atualizar", "t:atualizar", "programas versão nova"],
    ["desinstalar", "Desinstalar", "t:desinstalar", "remover programas lote"],
    ["aplicativos", "Apps do Windows", "apps", "bloatware propaganda"],
    ["removidos", "Removidos", "t:removidos", "reinstalar app store"],
    ["sobras", "Sobras", "t:sobras", "restos pastas desinstalado"],
    ["pos-formatacao", "Pós-formatação", "t:pos", "formatei computador novo passos"],
  ],
  meupc: [
    ["ficha", "Ficha do PC", "t:ficha", "especificações resumo processador placa relatório"],
    ["discos", "Saúde dos discos", "t:saude", "ssd hd temperatura desgaste smart"],
    ["otimizar", "Otimizar discos", "t:otimizar", "trim desfragmentar"],
    ["drivers", "Drivers", "t:drivers", "aparelho sem driver windows update"],
    ["drivers-novos", "Drivers novos", "t:novos", "windows update atualizar driver"],
    ["bateria", "Bateria", "t:bateria", "notebook ciclos capacidade"],
    ["desligar", "Desligar depois", "t:desligar", "agendar desligamento timer dormir"],
    ["boot", "Tempo de boot", "t:boot", "ligar lento inicialização demora"],
    ["windows11", "Windows 11", "t:win11", "requisitos tpm secure boot compatível"],
  ],
  diag: [
    ["travou", "Por que travou?", "incidents", "tela azul erro desligou"],
    ["internet", "Internet", "t:internet", "velocidade ping download wifi lenta"],
    ["dns", "DNS", "t:dns", "melhorar internet cloudflare google"],
    ["rede", "Tráfego", "network", "rede uso dados"],
    ["raio-x", "Mapa do disco", "storage", "pastas grandes espaço"],
    ["benchmark", "Benchmark", "t:benchmark", "velocidade pontos quanto vale desempenho"],
    ["perifericos", "Periféricos", "t:perifericos", "teclado mouse controle tela pixel som microfone câmera webcam"],
    ["historico", "Histórico", "health", "semana média"],
  ],
  sobre: [["sobre", "Sobre o app", "about", "versão atualização novidades atualizar"]],
  recuperar: [
    ["reparar", "Reparar o Windows", "t:reparar", "sfc dism chkdsk hora dns consertar"],
    ["pontos", "Pontos de restauração", "t:pontos", "voltar sistema"],
    ["desfazer", "Central Desfazer", "t:desfazer", "voltar como era mudanças"],
    ["backup", "Backup para formatar", "t:backup", "drivers wifi senha salvar"],
    ["restaurar", "Restaurar backup", "t:restaurar", "devolver drivers wifi depois de formatar"],
  ],
};

const ALL = Object.entries(AREAS).flatMap(([area, list]) => list.map(([hash, name, view, words]) => ({ area, hash, name, view, words })));
const VIEWS = ["monitor", "care", "apps", "incidents", "storage", "network", "health", "tool", "about"];
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

export function setupNav({ demo, onView }) {
  const last = {};
  let current;

  function go(item) {
    current = item;
    last[item.area] = item;
    const view = item.view.startsWith("t:") ? "tool" : item.view;
    for (const id of VIEWS) $(id).hidden = id !== view;
    for (const b of document.querySelectorAll("#tabs [data-area]")) b.setAttribute("aria-pressed", String(b.dataset.area === item.area));
    const siblings = AREAS[item.area];
    $("subtabs").hidden = siblings.length < 2;
    $("subtabs").replaceChildren(...siblings.map(([hash]) => {
      const entry = ALL.find((e) => e.hash === hash);
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = entry.name;
      button.setAttribute("aria-pressed", String(entry === item));
      button.onclick = () => go(entry);
      return button;
    }));
    $("scenarios").classList.toggle("away", view !== "monitor");
    history.replaceState(null, "", item.hash ? `#${item.hash}` : "#");
    window.scrollTo(0, 0);
    leaveTool();
    if (view === "tool") openTool(item.view.slice(2), { name: item.name, demo, go: (hash) => go(ALL.find((e) => e.hash === hash)) });
    onView(view);
    document.dispatchEvent(new CustomEvent("nexus:view", { detail: view }));
  }

  for (const button of document.querySelectorAll("#tabs [data-area]")) {
    button.onclick = () => {
      const area = button.dataset.area;
      go(current?.area === area ? ALL.find((e) => e.area === area) : last[area] ?? ALL.find((e) => e.area === area));
    };
  }

  const dialog = $("search");
  const found = () => {
    const words = plain($("search-term").value).split(/\s+/).filter(Boolean);
    return ALL.filter((e) => words.every((w) => plain(`${e.name} ${e.words}`).includes(w)));
  };
  const list = () => $("search-list").replaceChildren(...found().map((entry) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = entry.name;
    button.onclick = () => { dialog.close(); go(entry); };
    item.append(button);
    return item;
  }));
  const search = () => { $("search-term").value = ""; list(); dialog.showModal(); $("search-term").focus(); };
  $("find").onclick = search;
  $("search-term").oninput = list;
  $("search-term").onkeydown = (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const [first] = found();
    if (first) { dialog.close(); go(first); }
  };
  dialog.onclick = (e) => e.target === dialog && dialog.close();
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") { e.preventDefault(); if (!dialog.open) search(); }
  });

  const wanted = ALL.find((e) => e.hash && location.hash === `#${e.hash}`);
  if (wanted) go(wanted);
}
