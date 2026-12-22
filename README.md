# NEXUS

Monitor de computador que aprende o que é normal na sua máquina e avisa, em português, quando algo sai disso: o que aconteceu, qual programa está envolvido e o que fazer. O detector é escrito à mão, sem biblioteca de aprendizado de máquina.

**[Baixar para Windows](https://github.com/asafedev-br/nexus/releases/latest)** (instalador ou portátil)

![Painel com o processador fora do padrão e o aviso correspondente](docs/tela.png)

## O que faz

- Acompanha processador, memória e disco.
- Mostra a **faixa normal** de cada um e marca o que sai dela.
- Ignora picos curtos, que todo computador tem.
- Prevê quando memória ou disco vão encher.
- Aponta o programa responsável, e no caso de vazamento, o que mais cresceu.
- Guarda uma semana de histórico em SQLite e gera um resumo com `nexus relatorio`.
- Na demonstração, clicar num aviso leva ao momento no gráfico.
- Desenha o computador em um **gêmeo isométrico** que dá para abrir e desmontar, com a peça em alerta marcada.
- Três temas de cor: azul, ouro e verde.

## Histórico de saúde

A aba **Histórico** resume o que ficou gravado, por dia (a última semana) ou por hora (as últimas 24): processador, memória, disco, temperatura quando há sensor e a quantidade de alertas. No topo, uma frase diz o que mais mudou, por exemplo: "Em 12/03, a memória ficou mais ocupada: média de 55%, 15 pontos acima dos dias anteriores." Períodos sem leitura ficam em branco, e a comparação só aparece quando há pelo menos 2 dias (ou 2 horas) gravados. Um banco criado por uma versão anterior continua funcionando; a temperatura passa a ser gravada a partir da atualização.

O resumo é feito em `health.py`; a demonstração usa o mesmo código sobre uma semana fictícia.

## Investigar

- **Nota de saúde** de 0 a 100, com o motivo de cada ponto perdido.
- **Abrem com o Windows:** liga e desliga cada programa, do mesmo jeito que o Gerenciador de Tarefas.
- **Pendrive ou SSD é original?** Grava no espaço livre, confere e apaga. Copie os arquivos antes: aparelho falso pode corrompê-los.
- **Por que travou?** lê os registros do Windows dos últimos 7 dias (discos, desligamentos, driver de vídeo, programas que pararam) e diz o que fazer.
- **Disco** mostra o que mais ocupa espaço. Só leitura, com limite de 20 segundos.
- **Rede** mostra a velocidade agora e quais programas estão conectados.

## Aplicativos

Lista alguns aplicativos que vêm com o Windows e que dá para remover. Só entra na lista o que está em um catálogo fechado, um por vez, com confirmação e registro. Sistema, segurança, atualizações e drivers ficam de fora.

## Cuidar do PC

Uma segunda aba faz o diagnóstico geral e ajuda a arrumar a casa:

- **Diagnóstico:** espaço em disco, memória, temperatura da placa de vídeo (NVIDIA), tempo sem reiniciar, programas que abrem com o sistema, temporários acumulados e arquivos soltos em Downloads.
- **Limpeza:** mostra quanto há antes de apagar. Só mexe nas pastas de temporários listadas, só em arquivos parados há mais de um dia, não segue atalhos e pula o que estiver em uso.
- **Organização:** move os arquivos de Downloads para pastas por tipo. Não apaga, não sobrescreve e tem desfazer.

Nada é alterado sem dois cliques seus. `nexus checar` mostra o diagnóstico no terminal sem tocar em nada.

A temperatura do processador não aparece no Windows: o sistema não a expõe sem um driver de terceiros.

## Ferramentas

As ferramentas desenham o resultado em medidores e gráficos, e o Benchmark inclui um teste da placa de vídeo: uma cena 3D calculada na hora por 8 segundos, com nota.

Sete áreas na barra de baixo, com busca por Ctrl+F.

- **Cuidar:** corrigir tudo, nota de saúde e limpeza, mais de 40 ajustes do Windows com desfazer e perfis, arquivos duplicados.
- **Programas:** instalar, atualizar e desinstalar pelo winget e pelos desinstaladores oficiais, apps do Windows, sobras e pós-formatação.
- **Meu PC:** ficha, saúde e otimização dos discos, drivers, bateria, tempo de boot, Windows 11 e desligamento agendado.
- **Diagnóstico:** por que travou, teste de internet, DNS, tráfego, mapa do disco, benchmark, periféricos e histórico.
- **Recuperação:** reparar o Windows, pontos de restauração, Central Desfazer, backup e restauração de drivers e Wi-Fi.

Nada desliga o Defender, o Firewall, o UAC ou o Windows Update. O que pede administrador mostra o aviso do próprio Windows. O teste de internet usa o servidor da Cloudflare, e só quando você clica.

## Instalação

Precisa de Python 3.11 ou mais novo.

```bash
git clone https://github.com/asafedev-br/nexus
cd nexus
python -m venv .venv
.venv\Scripts\activate        # Linux e macOS: source .venv/bin/activate
pip install -e .
```

### Windows sem Python

Prontas para baixar na [página de releases](https://github.com/asafedev-br/nexus/releases/latest). Também podem ser geradas com `pwsh packaging/windows/build.ps1` (requer Python 3.11+ e Inno Setup 6):

- **Portátil** (`dist/NEXUS-<versão>-portatil.exe`): um arquivo, abre direto.
- **Instalador** (`dist/NEXUS-<versão>-instalador.exe`): instala para o usuário atual, cria atalho no Iniciar e pode ser desinstalado.

As duas abrem o NEXUS em uma janela própria, sem terminal nem navegador, e guardam o histórico em `~/.nexus`. Fechar a janela encerra o NEXUS. A janela usa o Microsoft Edge WebView2, que já vem no Windows 11. A versão instalada se atualiza sozinha: ao abrir, ela pergunta ao GitHub se há versão nova, confere o arquivo baixado e instala quando você fecha a janela. Se preferir na hora, o aviso embaixo do painel tem o botão **Atualizar agora**: o NEXUS fecha, instala, abre de novo e mostra o que mudou. Nada sobre o seu computador é enviado. A portátil não se atualiza. Como os executáveis não são assinados, o Windows pode avisar que o editor é desconhecido.

## Uso

```bash
nexus              # painel em http://127.0.0.1:8765
nexus terminal     # só os avisos, no terminal
nexus relatorio    # resumo das últimas 24 h (--horas 72 para mais)
nexus demo         # gera os dados da demonstração
```

Nos primeiros 40 segundos ele ainda está aprendendo o normal.

## Privacidade

Tudo fica no seu computador. O painel atende só em `127.0.0.1` e recusa pedidos vindos de outros endereços, porque a lista de programas abertos é informação privada.

## Como funciona por dentro

1. **Coleta** (`collector.py`): o `psutil` lê o sistema a cada 2 segundos.
2. **Normal** (`stats.py`): mediana das últimas 60 leituras e desvio absoluto mediano (MAD). Média e desvio padrão seriam puxados pelo próprio pico que se quer achar.
3. **Detecção** (`detector.py`): um episódio abre depois de 5 leituras seguidas fora da faixa e fecha depois de 5 dentro. Enquanto está aberto, o normal não aprende com ele; se durar demais, vira o novo costume.
4. **Tendência**: olha os últimos 15 minutos. Inclinação de Theil-Sen (mediana das inclinações entre pares de pontos), que um salto isolado não distorce.
5. **Diagnóstico** (`diagnose.py`): regras que viram o episódio em texto e próximo passo.

A demonstração não reimplementa nada em JavaScript: ela mostra a saída do próprio motor em Python, gerada na publicação.

## Testes

```bash
pip install -e ".[dev]"
pytest --cov
```

Os cenários são reproduzíveis: o teste exige que o uso normal não gere aviso nenhum e que o vazamento seja previsto antes de a memória encher.

## Limites

- Os limiares foram ajustados nos cenários simulados. No seu computador pode haver aviso a mais ou a menos.
- A previsão supõe que o ritmo continue; é uma estimativa grosseira.
- Só a temperatura da placa de vídeo NVIDIA aparece.
- Não encerra programas: só avisa.
- "Por que travou?" e a lista de aplicativos funcionam só no Windows.

## Licença

MIT
