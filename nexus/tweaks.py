"""Ajustes do Windows. Só mexem no usuário atual, guardam o valor de antes e voltam atrás.

Nada aqui desliga proteção (Defender, Firewall, UAC, SmartScreen ou Windows Update).
"""

from . import journal
from .winrun import ToolError

CV = r"Software\Microsoft\Windows\CurrentVersion"
ADV = CV + r"\Explorer\Advanced"
CDM = CV + r"\ContentDeliveryManager"

# id: (grupo, nome, explicação, [(chave, valor, dado)])
TWEAKS = {
    "extensoes": ("Explorador", "Mostrar a extensão dos arquivos", "Ajuda a reconhecer um .exe disfarçado de foto.", [(ADV, "HideFileExt", 0)]),
    "ocultos": ("Explorador", "Mostrar arquivos ocultos", "Para quem precisa mexer em pastas como AppData.", [(ADV, "Hidden", 1)]),
    "este-pc": ("Explorador", "Abrir o Explorador em Este Computador", "Em vez da tela de Início.", [(ADV, "LaunchTo", 1)]),
    "recentes": ("Explorador", "Não mostrar arquivos recentes", "O Início do Explorador deixa de listar o que você abriu.", [(CV + r"\Explorer", "ShowRecent", 0), (CV + r"\Explorer", "ShowFrequent", 0)]),
    "destaques-busca": ("Iniciar e barra", "Tirar os destaques da caixa de pesquisa", "Somem as figuras e novidades que a Microsoft coloca ali.", [(CV + r"\SearchSettings", "IsDynamicSearchBoxEnabled", 0)]),
    "esquerda": ("Iniciar e barra", "Barra de tarefas à esquerda", "Como no Windows 10.", [(ADV, "TaskbarAl", 0)]),
    "visao-tarefas": ("Iniciar e barra", "Esconder o botão Visão de Tarefas", "Win+Tab continua funcionando.", [(ADV, "ShowTaskViewButton", 0)]),
    "caixa-busca": ("Iniciar e barra", "Esconder a caixa de pesquisa", "Digitar com o Iniciar aberto continua pesquisando.", [(CV + r"\Search", "SearchboxTaskbarMode", 0)]),
    "segundos": ("Iniciar e barra", "Mostrar os segundos no relógio", "Gasta um pouco mais de bateria.", [(ADV, "ShowSecondsInSystemClock", 1)]),
    "finalizar": ("Iniciar e barra", "Finalizar tarefa no botão direito", "Fecha um programa travado sem abrir o Gerenciador.", [(ADV + r"\TaskbarDeveloperSettings", "TaskbarEndTask", 1)]),
    "sugestoes": ("Propaganda", "Desligar sugestões e anúncios", "Do Iniciar, das Configurações e das dicas do Windows.", [(CDM, "SubscribedContent-338388Enabled", 0), (CDM, "SubscribedContent-338389Enabled", 0), (CDM, "SubscribedContent-353694Enabled", 0), (CDM, "SubscribedContent-353696Enabled", 0), (CDM, "SystemPaneSuggestionsEnabled", 0)]),
    "apps-sozinhos": ("Propaganda", "Não instalar apps sugeridos sozinho", "O Windows para de colocar jogos e atalhos sem pedir.", [(CDM, "SilentInstalledAppsEnabled", 0)]),
    "id-anuncio": ("Privacidade", "Desligar o identificador de anúncios", "Aplicativos deixam de usar um código para anúncios personalizados.", [(CV + r"\AdvertisingInfo", "Enabled", 0)]),
    "experiencias": ("Privacidade", "Desligar experiências personalizadas", "A Microsoft não usa o diagnóstico para sugerir coisas.", [(CV + r"\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 0)]),
    "game-dvr": ("Jogos", "Desligar a gravação em segundo plano", "Libera processador e disco durante os jogos.", [(CV + r"\GameDVR", "AppCaptureEnabled", 0), (r"System\GameConfigStore", "GameDVR_Enabled", 0)]),
    "transparencia": ("Desempenho", "Desligar a transparência", "Ajuda placas de vídeo fracas.", [(CV + r"\Themes\Personalize", "EnableTransparency", 0)]),
}

EXPLORER = CV + r"\Explorer"
MORE = {
    "compacto": ("Explorador", "Modo compacto no Explorador", "Menos espaço entre os arquivos.", [(ADV, "UseCompactMode", 1)]),
    "caminho": ("Explorador", "Caminho completo no título", "Mostra onde a pasta aberta está.", [(EXPLORER + r"\CabinetState", "FullPath", 1)]),
    "caixas": ("Explorador", "Caixas de seleção nos arquivos", "Marcar vários sem segurar Ctrl.", [(ADV, "AutoCheckSelect", 1)]),
    "processo": ("Explorador", "Cada janela em um processo", "Uma janela travada não derruba as outras.", [(ADV, "SeparateProcess", 1)]),
    "aviso-nuvem": ("Explorador", "Tirar propaganda no Explorador", "Somem os avisos do OneDrive e de assinaturas.", [(ADV, "ShowSyncProviderNotifications", 0)]),
    "recomendados": ("Iniciar e barra", "Sem recomendações no Iniciar", "Tira as dicas de apps e sites.", [(ADV, "Start_IrisRecommendations", 0)]),
    "avisos-conta": ("Iniciar e barra", "Sem avisos da conta no Iniciar", "Some o lembrete de entrar ou assinar.", [(ADV, "Start_AccountNotifications", 0)]),
    "apps-usados": ("Iniciar e barra", "Não registrar os apps abertos", "O Iniciar deixa de montar a lista dos mais usados.", [(ADV, "Start_TrackProgs", 0)]),
    "chat": ("Iniciar e barra", "Esconder o botão de bate-papo", "Aparece em algumas versões do Windows 11.", [(ADV, "TaskbarMn", 0)]),
    "copilot": ("Inteligência artificial", "Esconder o botão do Copilot", "O Copilot continua instalado.", [(ADV, "ShowCopilotButton", 0)]),
    "tela-bloqueio": ("Propaganda", "Sem dicas na tela de bloqueio", "A imagem fica, o texto de propaganda sai.", [(CDM, "RotatingLockScreenOverlayEnabled", 0), (CDM, "SubscribedContent-338387Enabled", 0)]),
    "boas-vindas": ("Propaganda", "Sem tela de novidades após atualizar", "Não abre a apresentação de recursos.", [(CDM, "SubscribedContent-310093Enabled", 0)]),
    "terminar": ("Propaganda", "Sem pedido para terminar de configurar", "Some a tela que oferece Microsoft 365 e OneDrive.", [(CV + r"\UserProfileEngagement", "ScoobeSystemSettingEnabled", 0)]),
    "dicas": ("Propaganda", "Sem balões de dica", "O Windows para de sugerir como usar coisas.", [(CDM, "SoftLandingEnabled", 0)]),
    "digitacao": ("Privacidade", "Não enviar dados de digitação", "Melhorias de escrita deixam de usar o que você digita.", [(r"Software\Microsoft\Input\TIPC", "Enabled", 0)]),
    "tinta": ("Privacidade", "Não coletar escrita e tinta", "O dicionário pessoal deixa de ser montado.", [(r"Software\Microsoft\InputPersonalization", "RestrictImplicitInkCollection", 1), (r"Software\Microsoft\InputPersonalization", "RestrictImplicitTextCollection", 1)]),
    "voz": ("Privacidade", "Desligar o reconhecimento de voz online", "O ditado online deixa de funcionar.", [(r"Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy", "HasAccepted", 0)]),
    "idioma-sites": ("Privacidade", "Não entregar sua lista de idiomas", "Sites deixam de ler os idiomas do Windows.", [(r"Control Panel\International\User Profile", "HttpAcceptLanguageOptOut", 1)]),
    "feedback": ("Privacidade", "Não pedir opinião", "O Windows para de perguntar o que você achou.", [(r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 0)]),
    "modo-jogo": ("Jogos", "Ligar o Modo de Jogo", "Segura atualizações e tarefas durante o jogo.", [(r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1)]),
    "barra-jogo": ("Jogos", "Sem a tela inicial da barra de jogo", "Não abre sozinha ao entrar no jogo.", [(r"Software\Microsoft\GameBar", "ShowStartupPanel", 0)]),
    "mouse": ("Jogos", "Desligar a aceleração do mouse", "O ponteiro anda igual à mão. Vale depois de sair da conta.", [(r"Control Panel\Mouse", "MouseSpeed", "0"), (r"Control Panel\Mouse", "MouseThreshold1", "0"), (r"Control Panel\Mouse", "MouseThreshold2", "0")]),
    "atraso-inicio": ("Desempenho", "Abrir os programas sem atraso ao ligar", "Tira a pausa que o Windows dá após o login.", [(EXPLORER + r"\Serialize", "StartupDelayInMSec", 0)]),
    "menus": ("Desempenho", "Menus mais rápidos", "Abrem quase na hora.", [(r"Control Panel\Desktop", "MenuShowDelay", "100")]),
    "animacoes": ("Desempenho", "Desligar animações de janelas e da barra", "Parece mais rápido em computador fraco.", [(r"Control Panel\Desktop\WindowMetrics", "MinAnimate", "0"), (ADV, "TaskbarAnimations", 0)]),
    "segundo-plano": ("Desempenho", "Apps da Store sem rodar em segundo plano", "Gasta menos memória; notificações deles podem atrasar.", [(CV + r"\BackgroundAccessApplications", "GlobalUserDisabled", 1)]),
    "atalho-aderencia": ("Acessibilidade", "Sem a pergunta das teclas de aderência", "Apertar Shift cinco vezes deixa de abrir a janela.", [(r"Control Panel\Accessibility\StickyKeys", "Flags", "506")]),
    "tema-escuro": ("Aparência", "Tema escuro", "Nos aplicativos e na barra de tarefas.", [(CV + r"\Themes\Personalize", "AppsUseLightTheme", 0), (CV + r"\Themes\Personalize", "SystemUsesLightTheme", 0)]),
    "encaixe": ("Aparência", "Não sugerir janelas ao encaixar", "Encaixar de um lado não abre a lista do outro.", [(ADV, "SnapAssist", 0)]),
    "sacudir": ("Aparência", "Sacudir a janela não minimiza as outras", "Evita minimizar tudo sem querer.", [(ADV, "DisallowShaking", 1)]),
}
TWEAKS.update(MORE)

# Perfis prontos: só marcam; a pessoa confere e aplica.
LIGHT = ["extensoes", "sugestoes", "apps-sozinhos", "id-anuncio", "experiencias", "tela-bloqueio", "terminar", "aviso-nuvem", "recomendados"]
BALANCED = LIGHT + ["dicas", "boas-vindas", "avisos-conta", "digitacao", "feedback", "game-dvr", "modo-jogo", "atraso-inicio", "finalizar", "destaques-busca"]
PROFILES = {"Leve": LIGHT, "Equilibrado": BALANCED,
            "Extremo": BALANCED + ["tinta", "voz", "idioma-sites", "apps-usados", "segundo-plano", "menus", "animacoes", "transparencia", "copilot", "chat"]}


def _reg():
    try:
        import winreg
    except ImportError as error:  # pragma: no cover
        raise ToolError("os ajustes só existem no Windows") from error
    return winreg  # pragma: no cover


def read_value(reg, key: str, name: str):
    """(dado, tipo) ou None quando o valor não existe."""
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key) as handle:
            return reg.QueryValueEx(handle, name)
    except OSError:
        return None


def write_value(reg, key: str, name: str, value) -> None:
    """`value` None apaga; senão é (dado, tipo)."""
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, key, 0, reg.KEY_SET_VALUE) as handle:
        if value is None:
            try:
                reg.DeleteValue(handle, name)
            except FileNotFoundError:
                pass
        else:
            reg.SetValueEx(handle, name, 0, value[1], value[0])


def applied(tweak: str, reg=None) -> bool:
    reg = reg or _reg()
    return all((read_value(reg, key, name) or (None,))[0] == data for key, name, data in TWEAKS[tweak][3])


def apply(tweak: str, reg=None, log=None) -> None:
    reg = reg or _reg()
    _, label, _, values = TWEAKS[tweak]
    if applied(tweak, reg):
        return
    before = [[key, name, read_value(reg, key, name)] for key, name, _ in values]
    # Anota antes de mudar: se parar no meio, o desfazer ainda acerta.
    entry = journal.add("ajuste", label, {"before": before}, log)
    try:
        for key, name, data in values:
            write_value(reg, key, name, (data, reg.REG_SZ if isinstance(data, str) else reg.REG_DWORD))
    except OSError as error:
        try:
            restore(before, reg)
            journal.drop({entry}, log)
        except OSError:
            pass  # fica no diário para tentar de novo pela Central Desfazer
        raise ToolError(f"o Windows não deixou mudar: {label}") from error


def restore(before: list, reg=None) -> None:
    reg = reg or _reg()
    for key, name, value in before:
        write_value(reg, key, name, None if value is None else tuple(value))
