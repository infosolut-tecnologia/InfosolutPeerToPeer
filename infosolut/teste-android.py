"""Passa o APK do InfosolutPeerToPeer pelos passos do técnico num celular Android virtual (ver infosolut-android-teste.yml).

Uso: teste-android.py <apk> <pasta de saída> [sessao|celular]. Com "sessao", a própria máquina vira o computador acessado
(precisa do pacote Linux instalado), com senha sorteada na hora; "celular" faz só a parte em que ela acessa o celular. Cada passo guarda foto, textos da tela e registro de erros.
"""
import json, os, re, secrets, struct, subprocess, sys, time
import xml.etree.ElementTree as ET

PACOTE = "br.com.infosolut.peertopeer"
# Seis algarismos: o programa só sorteia números de 9 ou mais, então não existe computador com estes.
INVENTADO, OUTRO = "100001", "100002"
INICIO = r"Abrir a Central|Compartilhar Tela"
# Na volta ao acesso só vale "Conectando...": nada disto pode aparecer, nem de passagem.
ERRO = r"Erro de|Reiniciado pelo parceiro|Reconectar|Abra de novo|Tempo esgotado|conectar novamente"
NUMERO = r"(?<![\w.])(\d{9,10}|\d{1,3}( \d{3}){2,3})(?![\w.])"
NAO_EXISTE = r"ID não existe"
SERVICO = "MainService"

apk, saida = sys.argv[1], sys.argv[2]
os.makedirs(saida, exist_ok=True)
resultados, n = [], 0
segredos = []  # o resultado é público: nada disto vai para arquivo nem para o registro


def limpa(t):
    for s in segredos:
        t = t.replace(s, "***")
    t = re.sub(NUMERO, "***", t)
    t = re.sub(r"\d{1,3}(\.\d{1,3}){3}(:\d+)?|[0-9a-fA-F]{0,4}(:[0-9a-fA-F]{0,4}){3,}", "IP", t)
    return re.sub(r"(Senha de uso único\n)\S+", r"\1***", t)


def adb(*a, t=60):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=t)
    return (r.stdout + r.stderr).decode("utf-8", "replace").strip()


def sh(c, t=60):
    return adb("shell", c, t=t)


def tela():
    """Textos visíveis: lista de (texto, centro x, centro y, marcado)."""
    for _ in range(4):
        sh("rm -f /sdcard/t.xml; uiautomator dump /sdcard/t.xml >/dev/null 2>&1")
        x = adb("exec-out", "cat", "/sdcard/t.xml")
        try:
            nos = []
            for e in ET.fromstring(x[x.index("<?xml"):]).iter("node"):
                t = (e.get("text") or "") + "\n" + (e.get("content-desc") or "")
                b = list(map(int, re.findall(r"\d+", e.get("bounds"))))
                if t.strip():
                    nos.append((t.strip(), (b[0] + b[2]) // 2, (b[1] + b[3]) // 2, e.get("checked") == "true"))
            return nos
        except (ValueError, ET.ParseError):
            time.sleep(1)
    return []


def acha(padrao, t=20):
    fim = time.time() + t
    while True:
        for no in tela():
            if re.search(padrao, no[0]):
                return no
        if time.time() > fim:
            return None
        time.sleep(1)


def toca(padrao, t=20):
    no = acha(padrao, t)
    if no:
        sh(f"input tap {no[1]} {no[2]}")
        time.sleep(2)
    return no


def vivo():
    return sh(f"pidof {PACOTE}")


def servico():
    d = sh(f"dumpsys activity services {PACOTE}")
    return SERVICO in d and "isForeground=true" in d


def captura():
    return PACOTE in sh("dumpsys media_projection")


def texto():
    return "\n".join(no[0] for no in tela())


def foto(nome):
    """Guarda os textos já limpos. Com número ou senha na tela, não guarda a imagem."""
    antes = texto()
    img = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
    depois = texto()
    if limpa(antes) == antes and limpa(depois) == depois:
        with open(f"{saida}/{nome}.png", "wb") as f:
            f.write(img)
    with open(f"{saida}/{nome}.txt", "w", encoding="utf-8") as f:
        f.write(limpa(depois))


def passo(titulo, f):
    """f devolve (passou, observação). O erro de um passo não impede os seguintes."""
    global n
    n += 1
    nome = f"{n:02d}-" + re.sub(r"[^a-z0-9]+", "-", titulo.lower().translate(str.maketrans("áâãçéêíóôõú", "aaaceeiooou"))).strip("-")
    adb("logcat", "-c")
    adb("logcat", "-b", "crash", "-c")
    try:
        ok, obs = f()
    except Exception as e:
        ok, obs = False, f"{type(e).__name__}: {e}"
    try:
        foto(nome)
        queda = adb("logcat", "-b", "crash", "-d")
        nossa = PACOTE in queda
        registro = adb("logcat", "-d", "-v", "time")
        with open(f"{saida}/{nome}.log", "w", encoding="utf-8") as g:
            g.write(limpa("== QUEDAS\n" + queda + "\n== REGISTRO\n" + "\n".join(
                l for l in registro.splitlines() if re.search(r"[EF]/|flutter|peertopeer|AndroidRuntime|ffi|MainService", l))))
        if nossa:
            ok, obs = False, f"{obs}; O APLICATIVO CAIU"
    except Exception as e:
        obs = f"{obs}; sem foto: {e}"
    obs = limpa(str(obs))
    resultados.append({"passo": nome, "titulo": titulo, "ok": bool(ok), "obs": obs})
    print("PASSOU" if ok else "FALHOU", nome, obs, flush=True)


def abre_link(numero, senha=""):
    # Mesma forma que a Central usa no Android: intent:// com o nosso pacote.
    u = f"intent://connection/new/{numero}{"?password=" + senha if senha else ""}#Intent;scheme=infosolutpeertopeer;package={PACOTE};end"
    return sh(f"am start -a android.intent.action.VIEW -c android.intent.category.BROWSABLE '{u}'")


def espera_ligar():
    adb("wait-for-device", t=240)
    for _ in range(120):
        if sh("getprop sys.boot_completed") == "1":
            break
        time.sleep(2)
    time.sleep(15)
    sh("input keyevent 82; wm dismiss-keyguard")


def instala():
    r = adb("install", apk, t=240)
    return "Success" in r, r[-300:]


def abre():
    sh(f"am start -n {PACOTE}/com.carriez.flutter_hbb.MainActivity")
    no = acha(INICIO, 60)
    return bool(no and vivo()), no and no[0]


def link_fechado():
    sh(f"am force-stop {PACOTE}")
    time.sleep(2)
    r = abre_link(INVENTADO)
    no = acha(NAO_EXISTE, 60)
    return bool(no), no[0] if no else r[-200:]


def volta_ao_inicio():
    vistos = []
    for _ in range(5):
        if acha(INICIO, 3):
            return True, f"{len(vistos)} toque(s)"
        b = toca(r"^(OK|Fechar|Cancelar)$", 2)
        vistos.append(b[0] if b else "Voltar")
        if not b:
            sh("input keyevent 4")
            time.sleep(2)
    return False, vistos


def link_aberto():
    sh("input keyevent 3")
    time.sleep(2)
    r = abre_link(INVENTADO)
    no = acha(NAO_EXISTE, 60)
    return bool(no), no[0] if no else r[-200:]


def segundo_link():
    r = abre_link(OUTRO)
    time.sleep(6)
    no = acha(NAO_EXISTE, 60)
    return bool(no and vivo()), no[0] if no else r[-200:]


def voltar_sai():
    sh("input keyevent 4")
    time.sleep(3)
    f = sh("dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'")
    return PACOTE not in f, f


def iniciar():
    """Vai tocando no que aparecer até o serviço ligar; a ordem dos avisos muda com a versão do Android."""
    sh(f"am start -n {PACOTE}/com.carriez.flutter_hbb.MainActivity")
    toca(r"^Compartilhar Tela", 30)
    caminho = []
    for i in range(25):
        if caminho and servico() and captura():
            return True, " > ".join(caminho)
        nos = tela()
        foto(f"{n:02d}-aviso-{i:02d}")
        textos = "\n".join(x[0] for x in nos)
        if "com.android.settings" in sh("dumpsys activity activities | grep -m1 topResumedActivity"):
            caminho.append("[Configurações do Android: " + textos.replace("\n", " ")[:80] + "] Voltar")
            sh("input keyevent 4")
            time.sleep(2)
            continue
        if re.search(r"(?i)escolher pasta|usar esta pasta|use this folder", textos):
            return False, " > ".join(caminho) + " > PERGUNTOU A PASTA DE REGISTROS"
        alvo = None
        for p in (r"^(Eu concordo|I Agree)$", r"(?i)^(permitir|allow)$",
                  r"^(Iniciar agora|Start now|Iniciar|Início|Start|Compartilhar tela|Share screen|Próxima|Next)$",
                  r"^(Tela inteira|Compartilhar a tela inteira|Share entire screen|Entire screen)$", r"^OK$", r"^Iniciar Serviço$"):
            alvo = next((x for x in nos if re.search(p, x[0])), None)
            if alvo:
                break
        if not alvo:
            caminho.append("(nada para tocar)")
            time.sleep(3)
            continue
        caminho.append(alvo[0])
        sh(f"input tap {alvo[1]} {alvo[2]}")
        time.sleep(3)
    return False, f"serviço={servico()} captura={captura()} " + " > ".join(caminho)


def continua_ligado():
    time.sleep(20)
    return bool(vivo() and servico() and captura()), f"processo={vivo()} serviço={servico()} captura={captura()}"


def avisos():
    d = sh(f"dumpsys package {PACOTE} | grep -m1 'POST_NOTIFICATIONS: granted'")
    sh("cmd statusbar expand-notifications")
    time.sleep(3)
    foto(f"{n:02d}-aviso-aberto")
    tem = f"pkg={PACOTE}" in sh("dumpsys notification --noredact | grep NotificationRecord")
    sh("cmd statusbar collapse")
    return "granted=true" in d and tem, f"{d.strip()}; aviso na barra: {tem}"


def gira():
    sh("settings put system accelerometer_rotation 0; settings put system user_rotation 1")
    time.sleep(5)
    foto(f"{n:02d}-deitado")
    a = (vivo(), servico(), captura())
    sh("settings put system user_rotation 0")
    time.sleep(4)
    return all(a) and bool(vivo()), f"deitado: processo, serviço e captura = {a}"


def parar():
    antes = servico() and captura()
    toca(r"^Parar serviço$", 10)
    foto(f"{n:02d}-pergunta")
    toca(r"^OK$", 10)
    time.sleep(4)
    return antes and bool(vivo()) and not servico() and not captura(), f"antes: ligado={antes}; processo={vivo()} serviço={servico()} captura={captura()}"


def reinicia():
    ligado = iniciar()
    sh("sync")
    adb("reboot")
    time.sleep(10)
    espera_ligar()
    time.sleep(30)
    return ligado[0] and not servico() and not captura(), f"antes: ligado={ligado[0]} ({ligado[1]}); depois: processo={vivo() or 'nenhum'} serviço={servico()} captura={captura()}"


def por_cima():
    r = adb("install", "-r", apk, t=240)
    a = abre()
    return "Success" in r and a[0], f"{r[-60:]}; {a[1]}"


# ---- Com um computador do outro lado: esta máquina, numa tela virtual toda roxa.
LINUX = "infosolutpeertopeer"
pc = {"id": "", "senha": ""}


def pc_liga():
    subprocess.Popen(["sudo", "env", "DISPLAY=:99", "HOME=/root", LINUX, "--server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(15)


def pc_desliga():
    # Os colchetes evitam que o comando ache a si mesmo.
    subprocess.run(["sudo", "pkill", "-9", "-f", "[i]nfosolutpeertopeer.*--"])
    time.sleep(3)


def pc_senha():
    pc["senha"] = secrets.token_hex(8)
    segredos.append(pc["senha"])
    print("::add-mask::" + pc["senha"], flush=True)
    r = subprocess.run(["sudo", LINUX, "--password-stdin"], input=pc["senha"] + "\n", capture_output=True, text=True, timeout=60)
    return limpa(r.stdout + r.stderr).strip()


def pc_saidas():
    """Quantas conexões o computador já viu terminar: diz se a sessão caiu ou foi aproveitada."""
    r = subprocess.run("sudo grep -rhc 'Connection closed' /root/.local/share/logs | paste -sd+ | bc", shell=True, capture_output=True, text=True)
    return int(r.stdout.strip() or 0)


def roxo():
    d = subprocess.run(["adb", "exec-out", "screencap"], capture_output=True, timeout=60).stdout
    w, h = struct.unpack_from("<II", d)
    ini = len(d) - w * h * 4
    pontos = [d[ini + 4 * (y * w + x):][:3] for y in range(0, h, h // 60) for x in range(0, w, w // 30)]
    return sum(abs(r - 0xC0) < 50 and g < 60 and abs(b - 0xC0) < 50 for r, g, b in pontos) / len(pontos)


def ve_o_pc(t=45):
    """Espera a tela do computador, sem janela nenhuma por cima. Devolve (viu, segundos, o que apareceu no caminho)."""
    ini, vistos = time.time(), []
    while time.time() - ini < t:
        textos = re.sub(r"\(\d+s\)", "", " / ".join(x[0] for x in tela()))[:120]
        if textos and textos not in vistos:
            vistos.append(textos)
            foto(f"{n:02d}-no-caminho-{len(vistos)}")
        if not textos and roxo() > 0.08:
            return True, round(time.time() - ini, 1), " | ".join(vistos)
        time.sleep(0.5)
    return False, t, " | ".join(vistos)[:400]


def liga(senha=None, numero=None):
    antes = pc_saidas()
    abre_link(numero or pc["id"], senha or pc["senha"])
    v = ve_o_pc()
    return v[0], f"{v[1]} s; conexões encerradas no computador: {antes} > {pc_saidas()}; {v[2]}"


def recentes():
    sh("input keyevent KEYCODE_APP_SWITCH")
    time.sleep(3)
    sh("input tap 540 1100")
    time.sleep(3)


def prepara_pc():
    subprocess.run("sudo systemctl disable --now infosolutpeertopeer; sudo pkill -9 -f '[i]nfosolutpeertopeer.*--'", shell=True)
    subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1280x720x24", "-noreset"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    subprocess.run(["xsetroot", "-solid", "#C000C0"], env={**os.environ, "DISPLAY": ":99"})
    pc_liga()
    r = pc_senha()
    i = subprocess.run(["sudo", LINUX, "--get-id"], capture_output=True, text=True, timeout=60).stdout
    achado = re.findall(r"^\d{6,}$", i, re.M)
    if achado:
        pc["id"] = achado[-1]
        segredos.extend([pc["id"], f"{int(pc['id']):,}".replace(",", " ")])  # o aplicativo mostra o número com espaços
        print("::add-mask::" + pc["id"], flush=True)
    return bool(pc["id"]), r


def link_frio():
    sh(f"am force-stop {PACOTE}")
    time.sleep(2)
    return liga()


def sai_e_volta(segundos=20, volta=recentes):
    antes = pc_saidas()
    adb("logcat", "-b", "events", "-c")
    sh("input keyevent 3")
    time.sleep(segundos)
    durante = pc_saidas()
    motivo = subprocess.run("sudo grep -rhoE 'Connection closed: .*' /root/.local/share/logs | tail -1", shell=True, capture_output=True, text=True).stdout.strip() if durante > antes else ""
    gelo = " ".join(re.findall(r"am_(?:un)?freeze", "\n".join(l for l in adb("logcat", "-b", "events", "-d").splitlines() if PACOTE in l)))
    volta()
    v = ve_o_pc()
    return v[0] and not re.search(ERRO, v[2]), f"fora por {segundos} s; caiu enquanto estava fora: {durante > antes} {motivo} [{gelo}]; voltou em {v[1]} s; encerradas: {antes} > {pc_saidas()}; {v[2]}"


def sai_60():
    return sai_e_volta(60)


def senha_muda_e_volta_pelo_link():
    def volta():
        pc_senha()
        abre_link(pc["id"], pc["senha"])
    return sai_e_volta(20, volta)


def senha_muda_e_volta_sozinho():
    """Sem link não existe senha nova: ou o acesso não caiu, ou o aviso manda abrir de novo pela Central, sem pedir senha."""
    antes = pc_saidas()
    sh("input keyevent 3")
    time.sleep(60)
    pc_senha()
    caiu = pc_saidas() > antes
    recentes()
    v = ve_o_pc(25)
    certo = re.search(r"Abra de novo pela Central", v[2]) and not re.search(r"Reiniciado|conectar novamente", v[2]) if caiu else v[0]
    return bool(certo), f"caiu: {caiu}; viu o computador: {v[0]}; {v[2]}"


def sai_e_volta_pelo_icone():
    antes = pc_saidas()
    sh("input keyevent 3")
    time.sleep(5)
    sh(f"monkey -p {PACOTE} -c android.intent.category.LAUNCHER 1")
    v = ve_o_pc()
    return v[0] and pc_saidas() == antes, f"{v[1]} s; encerradas: {antes} > {pc_saidas()}; {v[2]}"


def mesmo_link_com_sessao_viva():
    antes = pc_saidas()
    sh("input keyevent 3")
    time.sleep(3)
    v = liga()
    time.sleep(5)
    return v[0] and pc_saidas() == antes, v[1]


def link_repetido_e_depois_cai():
    """O link novo chega com o acesso ligado, e a ligação cai depois: tem de religar com a senha dele."""
    pc_senha()
    antes = pc_saidas()
    v = liga()
    time.sleep(5)
    ficou = v[0] and pc_saidas() == antes
    sh("input keyevent 3")
    sh("cmd connectivity airplane-mode enable")
    time.sleep(5)
    sh("cmd connectivity airplane-mode disable")
    time.sleep(15)
    recentes()
    w = ve_o_pc()
    for _ in range(45):
        if pc_saidas() > antes:
            break
        time.sleep(1)
    caiu = pc_saidas() > antes
    return ficou and caiu and w[0] and not re.search(ERRO, w[2]), f"ficou na mesma ligação: {ficou}; caiu: {caiu}; voltou: {w}"


def outro_numero_com_sessao_viva():
    abre_link(INVENTADO)
    no = acha(NAO_EXISTE, 60)
    return bool(no), no and no[0]


def senha_trocada():
    velha = pc["senha"]
    r = pc_senha()
    v = link_frio()
    return v[0], f"{r}; {v[1]}; a antiga era outra: {velha != pc['senha']}"


def senha_antiga():
    velha = pc["senha"]
    pc_senha()
    sh(f"am force-stop {PACOTE}")  # com o acesso ligado, o link do mesmo computador só volta a ele
    time.sleep(2)
    abre_link(pc["id"], velha)
    no = acha(r"Abra de novo pela Central", 60)  # o título "Senha incorreta" só aparece na foto
    return bool(no and acha(r"^Abrir a Central$", 5)), no[0] if no else " / ".join(x[0] for x in tela())[:250]


def computador_caiu():
    pc_desliga()
    time.sleep(25)
    foto(f"{n:02d}-caido")
    caido = " / ".join(x[0] for x in tela())[:150]
    pc_liga()
    pc_senha()
    v = liga()
    return v[0], f"na queda: {caido}; depois do link: {v[1]}"


def encerrado_pelo_android():
    sh("input keyevent 3")
    time.sleep(5)
    sh(f"am kill {PACOTE}")
    time.sleep(3)
    morto = not vivo()
    recentes()
    time.sleep(8)
    t = texto()
    certo = "Abrir a Central" in t and "fechado com o acesso aberto" in t and "ID Remoto" not in t and limpa(t) == t
    return morto and certo, f"processo encerrado: {morto}; ao voltar pelos Recentes: {t[:250]}"


def link_enquanto_abre():
    certos, notas = 0, []
    for espera in (0, 0.3, 0.7, 1.2, 2, 3):
        sh(f"am force-stop {PACOTE}")
        time.sleep(1)
        sh(f"am start -n {PACOTE}/com.carriez.flutter_hbb.MainActivity")
        time.sleep(espera)
        abre_link(INVENTADO)
        ok = bool(acha(NAO_EXISTE, 25))
        if not ok:
            foto(f"{n:02d}-perdido-{espera}")
        certos += ok
        notas.append(f"{espera}s={'sim' if ok else 'NÃO'}")
    return certos == 6, " ".join(notas)


def link_frio_repetido():
    certos = 0
    for _ in range(8):
        sh(f"am force-stop {PACOTE}")
        time.sleep(1)
        abre_link(INVENTADO)
        certos += bool(acha(NAO_EXISTE, 25))
    return certos == 8, f"{certos} de 8"


def sair_da_sessao():
    sh("input keyevent 4")
    time.sleep(3)
    foto(f"{n:02d}-pergunta")
    toca(r"^OK$", 5)
    time.sleep(12)
    t = texto()
    return bool(vivo()) and "Abrir a Central" in t and "Último acesso" not in t and limpa(t) == t, "tela depois de sair: " + t[:250]


def voltar_na_pergunta():
    """Com a janela "deseja fechar" na frente, o Voltar não pode tirar a pessoa do aplicativo."""
    liga()
    sh("input keyevent 4")
    time.sleep(3)
    foto(f"{n:02d}-pergunta")
    sh("input keyevent 4")
    time.sleep(3)
    frente = sh("dumpsys activity activities | grep -m1 topResumedActivity")
    return PACOTE in frente, " / ".join(x[0] for x in tela())[:200]


def pc_diz(saida_do_programa):
    """O que o computador mostrou e registrou. A imagem da tela dele tem o número do celular: fica só o texto lido dela, sem algarismos."""
    img = "/tmp/pc.png"
    lido = subprocess.run(f"import -display :99 -window root {img} && convert {img} -resize 200% {img} && tesseract {img} - 2>/dev/null | tr '0-9' '#' | grep -v '^ *$'",
                          shell=True, capture_output=True, text=True).stdout
    janelas = subprocess.run("DISPLAY=:99 xwininfo -root -tree | grep -i peertopeer; pgrep -af '[i]nfosolutpeertopeer'", shell=True, capture_output=True, text=True).stdout
    registro = subprocess.run("sudo find /root/.local/share/logs -name '*.log' -mmin -2 | while read f; do echo \"-- $f\"; sudo tail -n 60 \"$f\"; done", shell=True, capture_output=True, text=True).stdout
    with open(saida_do_programa, encoding="utf-8", errors="replace") as f:
        programa = f.read()[-6000:]
    with open(f"{saida}/{n:02d}-computador.txt", "w", encoding="utf-8") as f:
        f.write(limpa(f"== TELA\n{lido}\n== JANELAS\n{janelas}\n== PROGRAMA\n{programa}\n== REGISTRO\n{registro}"))


def celular_compartilha():
    sh(f"am force-stop {PACOTE}")
    ligou = iniciar()
    return ligou[0] and bool(acha(r"^Parar serviço$", 20)), ligou[1]


def pc_entra_no_celular(com_senha=False, botao=None):
    """O outro sentido: o computador pede para entrar no celular. Devolve (entrou, perguntou, a senha mudou)."""
    def dado(padrao):
        v = re.search(padrao, texto(), re.M)[1].replace(" ", "")
        segredos.append(v)
        print("::add-mask::" + v, flush=True)
        return v
    SENHA = r"Senha de uso único\n(\S+)$"
    numero, senha = dado(r"ID\n(\d[\d ]{6,})$"), dado(SENHA)
    with open("/tmp/pc.log", "w") as f:
        subprocess.Popen(["sudo", "env", "DISPLAY=:99", "HOME=/root", LINUX, "--connect", numero, *(["--password", senha] if com_senha else [])], stdout=f, stderr=f)
    no = acha(r"^Desconectar$" if com_senha else botao, 60)
    perguntou = not com_senha and bool(no)
    foto(f"{n:02d}-pedido")
    pc_diz("/tmp/pc.log")
    if perguntou:
        sh(f"input tap {no[1]} {no[2]}")
    entrou = bool(acha(r"^Desconectar$", 15))
    foto(f"{n:02d}-depois")
    subprocess.run(["sudo", "pkill", "-9", "-f", "[i]nfosolutpeertopeer.*--connect"])
    time.sleep(40)  # quem entrou com a senha volta sem perguntar por 30 segundos
    return entrou, perguntou, dado(SENHA) != senha


def celular_recusa():
    r = pc_entra_no_celular(botao=r"^Dispensar$")
    return r[:2] == (False, True), f"entrou, perguntou, a senha mudou: {r}"


def celular_aceita():
    r = pc_entra_no_celular(botao=r"^Aceitar$")
    return r[:2] == (True, True), f"entrou, perguntou, a senha mudou: {r}"


def celular_pela_senha():
    r = pc_entra_no_celular(com_senha=True)
    return r[0] and r[2], f"entrou, perguntou, a senha mudou: {r}"


BASICO = [
    ("Instala", instala), ("Abre", abre), ("Link com o aplicativo fechado", link_fechado), ("Voltar depois do erro", volta_ao_inicio),
    ("Link com o aplicativo aberto", link_aberto), ("Segundo link com o erro na tela", segundo_link), ("Voltar de novo", volta_ao_inicio),
    ("Voltar sai do aplicativo", voltar_sai), ("Compartilhar tela: iniciar", iniciar), ("Continua ligado depois de 20 s", continua_ligado),
    ("Permissão e aviso na barra", avisos), ("Girar a tela compartilhando", gira), ("Parar", parar), ("Reiniciar não religa", reinicia),
    ("Instalar por cima", por_cima),
]
SESSAO = [
    ("Instala", instala), ("Computador de teste no ar", prepara_pc), ("Link repetido com o aplicativo fechado", link_frio_repetido),
    ("Link enquanto o aplicativo abre", link_enquanto_abre), ("Link abre o computador", link_frio), ("Sai e volta pelos Recentes", sai_e_volta),
    ("Sai e volta pelo ícone", sai_e_volta_pelo_icone), ("Fora por 60 s", sai_60),
    ("Fora por 20 s, a senha muda e volta pelo link", senha_muda_e_volta_pelo_link), ("A senha muda e volta sozinho", senha_muda_e_volta_sozinho),
    ("Link novo depois disso", liga), ("Mesmo link com a sessão viva", mesmo_link_com_sessao_viva), ("Mesmo link e depois a ligação cai", link_repetido_e_depois_cai),
    ("Outro número com a sessão viva", outro_numero_com_sessao_viva), ("Volta ao primeiro", liga), ("Senha trocada, link novo", senha_trocada),
    ("Link com a senha antiga", senha_antiga), ("Link certo depois da senha errada", liga), ("Computador caiu e voltou com outra senha", computador_caiu),
    ("Encerrado pelo Android e reaberto", encerrado_pelo_android), ("Link depois de encerrado", liga), ("Voltar com a pergunta aberta", voltar_na_pergunta), ("Link antes de sair", liga), ("Sair da sessão", sair_da_sessao),
]
CELULAR = [
    ("Celular compartilha a tela", celular_compartilha), ("Celular recusa", celular_recusa), ("Celular aceita", celular_aceita),
    ("Celular pela senha de uso único", celular_pela_senha),
]


def principal():
    adb("root")
    time.sleep(3)
    sh("setprop persist.sys.locale pt-BR; settings put secure immersive_mode_confirmations confirmed; svc power stayon true")
    adb("reboot")
    time.sleep(10)
    espera_ligar()
    dados = {k: sh("getprop " + k) for k in ("ro.build.version.release", "ro.build.version.sdk", "ro.product.cpu.abilist", "persist.sys.locale")}
    print(dados, flush=True)
    for titulo, f in {"sessao": SESSAO + CELULAR, "celular": SESSAO[:2] + CELULAR}.get((sys.argv[3:] or [""])[0], BASICO):
        passo(titulo, f)
    # Sem isto os programas do computador de teste seguram o roteiro até o limite de tempo.
    subprocess.run("sudo pkill -9 -f '[i]nfosolutpeertopeer.*--'; pkill -9 Xvfb", shell=True)
    with open(f"{saida}/resultado.json", "w", encoding="utf-8") as f:
        json.dump({"aparelho": dados, "passos": resultados}, f, ensure_ascii=False, indent=1)
    linhas = [f"### Android {dados['ro.build.version.release']}", "| Passo | Resultado | Observação |", "|---|---|---|"]
    linhas += ["| {} | {} | {} |".format(r["titulo"], "passou" if r["ok"] else "FALHOU", r["obs"].replace("|", "/").replace("\n", " ")[:300]) for r in resultados]
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    return 0 if all(r["ok"] for r in resultados) else 1


sys.exit(principal())
