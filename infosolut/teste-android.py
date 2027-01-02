"""Passa o APK do InfosolutPeerToPeer pelos passos do técnico num celular Android virtual (ver infosolut-android-teste.yml).

Uso: teste-android.py <apk> <pasta de saída>. Cada passo guarda foto, textos da tela e registro de erros.
"""
import json, os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

PACOTE = "br.com.infosolut.peertopeer"
# Seis algarismos: o programa só sorteia números de 9 ou mais, então não existe computador com estes.
INVENTADO, OUTRO = "100001", "100002"
INICIO = r"ID Remoto|Compartilhar Tela"
NAO_EXISTE = r"ID não existe"
SERVICO = "MainService"

apk, saida = sys.argv[1], sys.argv[2]
os.makedirs(saida, exist_ok=True)
resultados, n = [], 0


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


def foto(nome):
    with open(f"{saida}/{nome}.png", "wb") as f:
        f.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout)
    with open(f"{saida}/{nome}.txt", "w", encoding="utf-8") as f:
        f.write("\n---\n".join(no[0] for no in tela()))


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
            g.write("== QUEDAS\n" + queda + "\n== REGISTRO\n" + "\n".join(
                l for l in registro.splitlines() if re.search(r"[EF]/|flutter|peertopeer|AndroidRuntime|ffi|MainService", l)))
        if nossa:
            ok, obs = False, f"{obs}; O APLICATIVO CAIU"
    except Exception as e:
        obs = f"{obs}; sem foto: {e}"
    resultados.append({"passo": nome, "titulo": titulo, "ok": bool(ok), "obs": str(obs)})
    print("PASSOU" if ok else "FALHOU", nome, obs, flush=True)


def abre_link(numero):
    # Mesma forma que a Central usa no Android: intent:// com o nosso pacote.
    u = f"intent://connection/new/{numero}#Intent;scheme=infosolutpeertopeer;package={PACOTE};end"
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


def iniciar(pasta=False):
    """pasta: escolhe a pasta de registros que o programa pede; senão, volta. Vai tocando no que aparecer até o serviço ligar; a ordem dos avisos muda com a versão do Android."""
    sh(f"am start -n {PACOTE}/com.carriez.flutter_hbb.MainActivity")
    toca(r"^Compartilhar Tela", 30)
    caminho = []
    for i in range(25):
        if servico() and captura():
            return True, " > ".join(caminho)
        nos = tela()
        foto(f"{n:02d}-aviso-{i:02d}")
        textos = "\n".join(x[0] for x in nos)
        if "com.android.settings" in sh("dumpsys activity activities | grep -m1 topResumedActivity"):
            caminho.append("[Configurações do Android: " + textos.replace("\n", " ")[:80] + "] Voltar")
            sh("input keyevent 4")
            time.sleep(2)
            continue
        if not pasta and re.search(r"^Escolher pasta$", textos, re.M):
            caminho.append("[pede a pasta de registros] Voltar")
            sh("input keyevent 4")
            time.sleep(3)
            continue
        alvo = None
        for p in (r"^Escolher pasta$", r"(?i)^(usar esta pasta|use this folder)$", r"^(Eu concordo|I Agree)$", r"(?i)^(permitir|allow)$", r"^(Tela inteira|Compartilhar a tela inteira|Share entire screen|Entire screen)$",
                  r"^(Iniciar agora|Start now|Iniciar|Start|Compartilhar tela|Share screen|Próxima|Next)$", r"^OK$", r"^Iniciar Serviço$"):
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
    ligado = iniciar(pasta=True)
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


def principal():
    adb("root")
    time.sleep(3)
    sh("setprop persist.sys.locale pt-BR; settings put secure immersive_mode_confirmations confirmed; svc power stayon true")
    adb("reboot")
    time.sleep(10)
    espera_ligar()
    dados = {k: sh("getprop " + k) for k in ("ro.build.version.release", "ro.build.version.sdk", "ro.product.cpu.abilist", "persist.sys.locale")}
    print(dados, flush=True)
    passo("Instala", instala)
    passo("Abre", abre)
    passo("Link com o aplicativo fechado", link_fechado)
    passo("Voltar depois do erro", volta_ao_inicio)
    passo("Link com o aplicativo aberto", link_aberto)
    passo("Segundo link com o erro na tela", segundo_link)
    passo("Voltar de novo", volta_ao_inicio)
    passo("Voltar sai do aplicativo", voltar_sai)
    passo("Compartilhar tela: iniciar", iniciar)
    passo("Continua ligado depois de 20 s", continua_ligado)
    passo("Permissão e aviso na barra", avisos)
    passo("Girar a tela compartilhando", gira)
    passo("Parar", parar)
    passo("Reiniciar não religa", reinicia)
    passo("Instalar por cima", por_cima)
    with open(f"{saida}/resultado.json", "w", encoding="utf-8") as f:
        json.dump({"aparelho": dados, "passos": resultados}, f, ensure_ascii=False, indent=1)
    linhas = [f"### Android {dados['ro.build.version.release']}", "| Passo | Resultado | Observação |", "|---|---|---|"]
    linhas += ["| {} | {} | {} |".format(r["titulo"], "passou" if r["ok"] else "FALHOU", r["obs"].replace("|", "/").replace("\n", " ")[:300]) for r in resultados]
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    return 0 if all(r["ok"] for r in resultados) else 1


sys.exit(principal())
