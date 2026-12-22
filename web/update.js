// Aviso de versão nova embaixo e a tela de novidades depois de atualizar.
const $ = (id) => document.getElementById(id);
const post = (url) => fetch(url, { method: "POST", headers: { "x-nexus": "painel" } });
let later = false;

const item = ({ title, text }) => {
  const li = document.createElement("li");
  const name = document.createElement("b");
  name.textContent = title;
  li.append(name, ` ${text}`);
  return li;
};

function about(state) {
  $("about-version").textContent = `Versão instalada: ${state.current}`;
  $("about-status").textContent = state.available
    ? `Versão ${state.available} pronta para instalar.`
    : state.checking ? "Procurando atualização..."
    : state.failed ? "Não deu para procurar. Confira a internet e tente de novo."
    : "Você está na versão mais nova que o NEXUS encontrou.";
  $("about-check").hidden = !!state.available;
  $("about-check").disabled = state.checking;
  $("about-update").hidden = !state.available || state.installing;
  $("about-dot").hidden = !state.available;
  $("about-news").replaceChildren(...state.notes.map(item));
}

let timer;
async function check() {
  clearTimeout(timer);
  const response = await fetch("api/update").catch(() => null);
  if (!response?.ok) return; // demonstração: não há o que atualizar
  const state = await response.json();
  about(state);
  if (state.news.items.length && !$("news").open && !$("news").dataset.done) {
    $("news-title").textContent = `Novidades do NEXUS ${state.news.version}`;
    $("news-list").replaceChildren(...state.news.items.map(item));
    $("news").showModal();
  }
  if (state.available && !later && !state.installing) {
    $("update-text").textContent = `Nova atualização: NEXUS ${state.available}. Quer atualizar?`;
    $("update-bar").hidden = false;
  }
  // A versão nova baixa em segundo plano; a pergunta é local, custa quase nada.
  timer = setTimeout(check, state.checking || performance.now() < 120000 ? 5000 : 60000);
}

$("about-check").onclick = async () => {
  const response = await post("api/update/check").catch(() => null);
  if (!response?.ok) {
    const data = await response?.json().catch(() => ({}));
    $("about-status").textContent = `Não deu: ${data?.detail ?? "o NEXUS não respondeu"}.`;
    return;
  }
  check();
};
$("about-update").onclick = () => {
  $("update-bar").hidden = false;
  $("update-now").click();
};

$("update-later").onclick = () => {
  later = true;
  $("update-bar").hidden = true;
};
$("update-now").onclick = async () => {
  const response = await post("api/update").catch(() => null);
  if (!response?.ok) {
    const data = await response?.json().catch(() => ({}));
    $("update-text").textContent = `Não deu certo: ${data?.detail ?? "o NEXUS não respondeu"}.`;
    return;
  }
  $("update-text").textContent = "Instalando. O NEXUS vai fechar e abrir de novo em alguns segundos.";
  $("update-now").hidden = $("update-later").hidden = true;
};
$("news").addEventListener("close", () => {
  $("news").dataset.done = "1";
  post("api/news/seen");
});
$("news-ok").onclick = () => $("news").close();

check();
