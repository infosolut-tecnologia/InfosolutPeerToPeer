"""Passa o APK do InfosolutPeerToPeer pelos passos do técnico num celular Android virtual (ver infosolut-android-teste.yml).

Uso: teste-android.py <apk> <pasta de saída> [sessao] [teclado]. Com "sessao" ou "teclado", a própria máquina vira o computador acessado
(precisa do pacote Linux instalado), com senha sorteada na hora. Cada passo guarda foto, textos da tela e registro de erros.
"""
import http.server, json, os, re, secrets, ssl, struct, subprocess, sys, threading, time
import urllib.parse
import xml.etree.ElementTree as ET

PACOTE = "br.com.infosolut.peertopeer"
# Seis algarismos: o programa só sorteia números de 9 ou mais, então não existe computador com estes.
INVENTADO, OUTRO = "100001", "100002"
INICIO = r"Abrir a Central"
# Na volta ao acesso só vale "Conectando...": nada disto pode aparecer, nem de passagem.
ERRO = r"Erro de|Reiniciado pelo parceiro|Reconectar|Abra de novo|Tempo esgotado|conectar novamente"
NUMERO = r"(?<![\w.])(\d{9,10}|\d{1,3}( \d{3}){2,3})(?![\w.])"
NAO_EXISTE = r"ID não existe"
# Tudo o que o aplicativo pode pedir ao Android; a câmera vem da biblioteca que lê QR code.
PERMISSOES = {"android.permission." + p for p in ("INTERNET", "ACCESS_NETWORK_STATE", "RECORD_AUDIO")} | {PACOTE + ".DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION"}

apk, saida = sys.argv[1], sys.argv[2]
os.makedirs(saida, exist_ok=True)
resultados, n = [], 0
segredos = []  # o resultado é público: nada disto vai para arquivo nem para o registro


def limpa(t):
    for s in segredos:
        t = t.replace(s, "***")
    t = re.sub(NUMERO, "***", t)
    return re.sub(r"\d{1,3}(\.\d{1,3}){3}(:\d+)?|[0-9a-fA-F]{0,4}(:[0-9a-fA-F]{0,4}){3,}", "IP", t)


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
                l for l in registro.splitlines() if re.search(r"[EF]/|flutter|peertopeer|AndroidRuntime|ffi", l))))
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


# ---- A Central de mentira: esta máquina responde no lugar dela e chama o aplicativo como o site faz (p2p.ts, enderecoAndroid).
CHROME = "com.android.chrome"
central = {"pedidos": [], "recusa": False}


class Central(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path.startswith("/favicon") or u.path.startswith("/apple"):
            return self.send_error(404)
        central["pedidos"].append(self.path)
        numero = urllib.parse.parse_qs(u.query).get("p2p", [""])[0]
        senha = "senha-recusada" if central["recusa"] else pc["senha"] if numero == pc["id"] else ""
        link = (f"intent://connection/new/{numero}{'?password=' + senha if senha else ''}#Intent;scheme=infosolutpeertopeer;package={PACOTE};"
                f"S.browser_fallback_url={urllib.parse.quote('https://' + self.headers['Host'] + self.path + '#baixar', safe='')};end")
        corpo = "<meta charset=utf-8><meta name=viewport content='width=device-width'><h1>Central de mentira</h1>"
        if numero:
            # O site confere a permissão e pede a senha antes de abrir: por isso a demora.
            corpo += f"<button onclick='abrir()' style='font-size:2em'>Abrir o aplicativo</button><script>const abrir=()=>{{location.href={json.dumps(link)}}};setTimeout(abrir,2500)</script>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo.encode())


def central_no_ar():
    subprocess.run("openssl req -x509 -newkey rsa:2048 -nodes -keyout c.key -out c.crt -days 2 -subj /CN=central-de-mentira", shell=True, check=True, capture_output=True)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 8443), Central)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    c.load_cert_chain("c.crt", "c.key")
    s.socket = c.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with open("chrome-command-line", "w") as f:
        f.write('chrome --disable-fre --no-first-run --no-default-browser-check --ignore-certificate-errors --host-resolver-rules="MAP portal.infosolut.com.br:443 10.0.2.2:8443"')
    adb("push", "chrome-command-line", "/data/local/tmp/chrome-command-line")
    sh(f"chmod 644 /data/local/tmp/chrome-command-line; am set-debug-app --persistent {CHROME}; pm grant {CHROME} android.permission.POST_NOTIFICATIONS; am force-stop {CHROME}")
    sh("am start -a android.intent.action.VIEW -d https://portal.infosolut.com.br/")
    no = acha("Central de mentira", 90)
    versao = re.search(r"versionName=(\S+)", sh(f"dumpsys package {CHROME}"))
    sh("input keyevent 3")
    return bool(no and central["pedidos"]), f"Chrome {versao and versao[1]}; {texto()[:100] if not no else 'página aberta'}"


def na_frente():
    return PACOTE in sh("dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'")


def volta_da_central(numero, t=30):
    """Espera o aplicativo pedir o computador à Central e ela chamar de volta. Devolve (pediu o certo, como abriu)."""
    fim = time.time() + t
    while not central["pedidos"] and time.time() < fim:
        time.sleep(0.5)
    certo = central["pedidos"] == ["/app/acesso-remoto?p2p=" + numero]
    fim = time.time() + 12
    while time.time() < fim:
        if na_frente():
            return certo, "abriu sozinho"
        time.sleep(1)
    foto(f"{n:02d}-central")
    b = toca(r"^Abrir o aplicativo$", 20)
    for _ in range(10):
        if na_frente():
            return certo, "abriu com 1 toque"
        time.sleep(1)
    return False, f"não abriu (botão: {bool(b)}; pedidos: {central['pedidos']})"


def digita_o_numero():
    """A seta ao lado do número; se ela não responder, a tecla Ir do teclado, que faz o mesmo."""
    abre()
    central["pedidos"].clear()
    toca(r"^Controle um Computador Remoto$")
    tela()
    campo = re.findall(r'<node [^>]*EditText[^>]*bounds="([^"]+)"', adb("exec-out", "cat", "/sdcard/t.xml"))
    if not campo:
        return False, "não achei o campo do número: " + texto()[:200]
    b = list(map(int, re.findall(r"\d+", campo[0])))
    alto = (b[1] + b[3]) // 2
    sh(f"input tap {(b[0] + b[2]) // 2} {alto}")
    time.sleep(1)
    sh(f"input text {INVENTADO}")
    time.sleep(1)
    foto(f"{n:02d}-digitado")
    sh(f"input tap {b[2] + 78} {alto}")
    time.sleep(6)
    seta = bool(central["pedidos"])
    if not seta:
        sh("input keyevent 66")
    certo, como = volta_da_central(INVENTADO)
    no = acha(NAO_EXISTE, 60)
    time.sleep(8)
    return certo and bool(no) and len(central["pedidos"]) == 1, f"pela seta: {seta}; pediu o número certo à Central: {certo}; {como}; {no and no[0]}; pedidos: {len(central['pedidos'])}"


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


def so_acessa():
    """Não pede nada do compartilhamento, e os serviços dele não existem no aplicativo."""
    d = sh(f"dumpsys package {PACOTE}")
    pedidas = set(re.findall(r"^ +([\w.]+)", d.split("requested permissions:")[1].split("install permissions:")[0], re.M))
    ligou = [s for s in ("MainService", "InputService", "FloatingWindowService")
             if "not found" not in sh(f"am startservice -n {PACOTE}/com.carriez.flutter_hbb.{s}").lower()]
    return pedidas == PERMISSOES and not ligou, f"a mais: {sorted(pedidas - PERMISSOES)}; a menos: {sorted(PERMISSOES - pedidas)}; serviços que existem: {ligou}"


def sem_compartilhar():
    t = texto()
    return "Abrir a Central" in t and not re.search(r"(?i)compartilhar|iniciar serviço|uso único|bate-papo", t), t[:200]


def nao_recebe():
    """Ninguém entra: nenhuma porta aberta e nenhum registro no servidor. Um pacote UDP nosso e o link provam que a contagem funciona."""
    # Contador e portas só o root vê, e o root pedido em principal() se perde ao reiniciar: sem ele, tudo daria zero.
    adb("root")
    time.sleep(3)
    adb("wait-for-device")
    for c in ("iptables", "ip6tables"):
        for p in ("udp", "tcp"):
            sh(f"{c} -w -I OUTPUT -p {p} --dport 21116")

    def pacotes(p):
        regras = re.findall(rf"^\s*(\d+) .*{p} dpt:21116", sh("iptables -w -nvxL OUTPUT; ip6tables -w -nvxL OUTPUT"), re.M)
        assert len(regras) == 2, f"sem contador: {sh('id; iptables -w -nvxL OUTPUT')[:300]}"
        return sum(map(int, regras))

    def portas(tipo):
        linhas = [x.split() for x in sh(f"cat /proc/net/{tipo} /proc/net/{tipo}6").splitlines()]
        assert sum("local_address" in x for x in linhas) == 2, f"sem a lista de portas {tipo}"
        return [(int(x[1].split(":")[1], 16), x[3]) for x in linhas if len(x) > 7 and x[7] == dono]
    sh("echo x | timeout 3 nc -u 127.0.0.1 21116")
    udp = pacotes("udp")
    time.sleep(20)  # a medição da rede que o programa faz ao abrir
    antes = pacotes("udp"), pacotes("tcp")
    time.sleep(45)  # quem espera conexão se registra a cada 15 s
    parado = pacotes("udp") - antes[0], pacotes("tcp") - antes[1]
    dono = sh(f"stat -c %u /data/data/{PACOTE}")
    assert dono.isdigit(), dono
    abertas = [p for p, estado in portas("tcp") if estado == "0A"] + [p for p, _ in portas("udp") if p in range(21115, 21120)]
    abre_link(INVENTADO)
    saida_tcp = pacotes("tcp") - antes[1] if acha(NAO_EXISTE, 60) else 0
    return udp and saida_tcp and parado == (0, 0) and not abertas, (
        f"pacotes em 45 s parado (UDP, TCP): {parado}; portas abertas: {abertas}; prova do contador: UDP nosso {udp}, TCP do link {saida_tcp}")


def por_cima():
    r = adb("install", "-r", apk, t=240)
    a = abre()
    return "Success" in r and a[0], f"{r[-60:]}; {a[1]}"


# ---- Com um computador do outro lado: esta máquina, numa tela virtual toda roxa.
LINUX = "infosolutpeertopeer"
pc = {"id": "", "senha": ""}


def pc_liga(espera=15, *ambiente):
    subprocess.Popen(["sudo", "env", "DISPLAY=:99", "HOME=/root", *ambiente, LINUX, "--server"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(espera)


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
    # Letra que o teclado do Linux não tem é trocada às pressas a cada toque e às vezes se perde ali, não no celular.
    subprocess.run(["xmodmap", "-e", "keycode 248 = ecircumflex"], env={**os.environ, "DISPLAY": ":99"})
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
    """Ou o acesso não caiu, ou o aplicativo busca a senha nova na Central, uma vez, sem pedir senha."""
    central["pedidos"].clear()
    antes = pc_saidas()
    sh("input keyevent 3")
    time.sleep(60)
    pc_senha()
    caiu = pc_saidas() > antes
    recentes()
    certo, como = volta_da_central(pc["id"]) if caiu else (True, "não precisou da Central")
    v = ve_o_pc()
    return certo and v[0] and len(central["pedidos"]) == int(caiu), f"caiu: {caiu}; {como}; viu o computador: {v[0]}; {v[2]}"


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
    """Link com a senha vencida: busca a nova na Central sozinho e entra."""
    velha = pc["senha"]
    pc_senha()
    central["pedidos"].clear()
    sh(f"am force-stop {PACOTE}")  # com o acesso ligado, o link do mesmo computador só volta a ele
    time.sleep(2)
    abre_link(pc["id"], velha)
    certo, como = volta_da_central(pc["id"], 60)
    v = ve_o_pc()
    time.sleep(8)
    return certo and v[0] and len(central["pedidos"]) == 1, f"foi à Central sozinho: {certo}; {como}; viu o computador: {v[0]}; pedidos: {len(central['pedidos'])}; {v[2]}"


def recusada_duas_vezes():
    """A senha que a Central manda também não serve: para no aviso, sem laço e sem pedir senha. Só o toque abre a Central de novo."""
    central["pedidos"].clear()
    central["recusa"] = True
    sh(f"am force-stop {PACOTE}")
    time.sleep(2)
    abre_link(pc["id"], "senha-vencida")
    certo, como = volta_da_central(pc["id"], 60)
    no = acha(r"Abra de novo pela Central", 60)
    time.sleep(20)
    pediu = re.search(r"(?i)lembrar|digite|insira", texto())
    sozinho = len(central["pedidos"])
    foto(f"{n:02d}-aviso")
    central["recusa"] = False
    central["pedidos"].clear()
    toca(r"^Abrir a Central$", 5)
    certo2, como2 = volta_da_central(pc["id"])
    v = ve_o_pc()
    return certo and bool(no) and not pediu and sozinho == 1 and certo2 and v[0], (
        f"vezes que abriu a Central sozinho: {sozinho}; {como}; aviso: {bool(no)}; pediu senha: {bool(pediu)}; depois do toque: {certo2}, {como2}, viu o computador: {v[0]}")


def no_recente(acao):
    """Da tela inicial, acha o computador nos recentes, faz a ação nele e espera entrar pela Central."""
    central["pedidos"].clear()
    sh(f"am force-stop {PACOTE}")
    sh(f"am start -n {PACOTE}/com.carriez.flutter_hbb.MainActivity")
    toca(r"^Controle um Computador Remoto$", 60)
    numero = f"{int(pc['id']):,}".replace(",", " ")
    no = acha(f"{pc['id']}|{numero}|runner@|root@", 20)
    if not no:
        return False, "não achei o recente: " + " / ".join(x[0] for x in tela())[:250]
    extra = acao(no)
    certo, como = volta_da_central(pc["id"])
    v = ve_o_pc()
    time.sleep(8)
    return certo and v[0] and len(central["pedidos"]) == 1 and extra is not False, f"pediu à Central: {certo}; {como}; viu o computador: {v[0]}; pedidos: {len(central['pedidos'])}; {extra}"


def toque_no_recente():
    return no_recente(lambda no: sh(f"input tap {no[1]} {no[2]}"))


def menu_do_recente():
    """O menu do recente só tem Conectar, que também passa pela Central."""
    def acao(no):
        sh(f"input tap 1010 {no[2]}")  # os três pontos, na ponta do cartão
        time.sleep(2)
        t = texto()
        foto(f"{n:02d}-menu")
        toca(r"^Conectar", 5)
        return False if re.search(r"Transferir|Terminal|aprova", t) or "Conectar" not in t else "menu certo"
    return no_recente(acao)


def computador_caiu():
    pc_desliga()
    time.sleep(25)
    foto(f"{n:02d}-caido")
    caido = " / ".join(x[0] for x in tela())[:150]
    pc_liga()
    pc_senha()
    v = liga()
    return v[0], f"na queda: {caido}; depois do link: {v[1]}"


def caminho(t, chega=True):
    """O que a pessoa vê sem tocar em nada, com o segundo em que apareceu. Para quando a tela do computador volta."""
    ini, vistos, ultimo = time.time(), [], None
    while time.time() - ini < t:
        x = " / ".join(k[0] for k in tela())
        aviso = re.search(r"Conectando|Reiniciado|Erro|Senha|Conectado|ID Remoto|Central|Falha|inativ", x)
        agora = re.sub(r"\(\d+s\)", "", x)[:90] if aviso else "sem aviso"
        if agora != ultimo:
            vistos.append(f"{time.time() - ini:.0f}s {agora}")
            ultimo = agora
        if chega and not aviso and vistos[1:] and roxo() > 0.05:
            return True, " | ".join(vistos)[:700]
        time.sleep(0.5)
    return False, " | ".join(vistos)[:700]


def queda(*fora, teclado=False):
    """O computador derruba quem está dentro e volta, como o Windows ao trocar de sessão (ele fecha e abre o programa)."""
    def f():
        pc_senha()
        v = liga()
        if teclado:
            sh("input tap 315 2337")
            time.sleep(3)
            sh("input keyevent 66")
        notas, todos = [f"antes: {v[0]}; teclado aberto: {teclado_na_tela()}"], v[0]
        for s in fora:
            pc_desliga()
            time.sleep(max(0, s - 3))
            pc_liga(0)
            ok, visto = caminho(75)
            foto(f"{n:02d}-volta-{s}")
            notas.append(f"fora por {s} s, voltou: {ok}; {visto}")
            todos = todos and ok
            time.sleep(4)
        if teclado:
            # Na volta o teclado está fechado e abre de novo ligado ao campo.
            fechou = not teclado_na_tela()
            sh("input tap 315 2337")
            time.sleep(4)
            campo = sh("dumpsys input_method | grep -o 'inputType=0x[0-9a-f]*' | sort -u").split()
            foto(f"{n:02d}-teclado-de-novo")
            sh("input keyevent 4")
            time.sleep(3)
            sumiu = not teclado_na_tela()
            sh("input keyevent 4")
            perguntou = bool(acha("Tem certeza", 8))
            sh("input keyevent 4")
            todos = todos and fechou and any(c != "inputType=0x0" for c in campo) and sumiu and perguntou
            notas.append(f"teclado fechou na queda: {fechou}; reaberto com {campo}; o Voltar fecha: {sumiu}; outro Voltar pergunta: {perguntou}")
        return todos, "; ".join(notas)
    return f


# Faz o papel da janela de acesso do computador: quem está lá toca em Desconectar quando o arquivo aparece.
JANELA_DO_ACESSO = """
import os, socket, sys, threading, time
def atende(c):
    threading.Thread(target=lambda: [None for _ in iter(lambda: c.recv(65536), b"")], daemon=True).start()
    while not os.path.exists("desconecta"):
        time.sleep(0.2)
    m = b'{"t":"Close"}'
    c.sendall(bytes([len(m) << 2]) + m)
s = socket.socket(socket.AF_UNIX)
s.bind(sys.argv[1]); s.listen()
while True:
    c = s.accept()[0]; print("o acesso achou a janela", flush=True)
    threading.Thread(target=atende, args=(c,), daemon=True).start()
"""


def encerrado_de_proposito():
    """Quem está no computador toca em Desconectar: o celular mostra o motivo e não volta."""
    # A sessão do passo anterior voltaria sozinha antes de a janela de acesso existir, e o link aproveitaria essa sessão.
    sh(f"am force-stop {PACOTE}")
    pc_desliga()
    # Sem ninguém na tela, este computador parece estar na tela de entrada e nunca procura a janela de acesso.
    os.makedirs("sem-getent", exist_ok=True)
    with open("sem-getent/getent", "w") as f:
        f.write(f"#!/bin/sh\necho x >> {os.getcwd()}/getent-chamado\n")
    os.chmod("sem-getent/getent", 0o755)
    pc_liga(15, f"PATH={os.getcwd()}/sem-getent:/usr/sbin:/usr/bin:/sbin:/bin")
    canal = subprocess.run("sudo find /tmp /run -type s -name ipc -path '*nfosolut*' 2>/dev/null | head -1", shell=True, capture_output=True, text=True).stdout.strip()
    with open("janela-do-acesso.py", "w") as f:
        f.write(JANELA_DO_ACESSO)
    subprocess.Popen(["sudo", "python3", "janela-do-acesso.py", canal + "_cm"])
    time.sleep(1)
    try:
        v = liga()
        time.sleep(5)
        antes = pc_saidas()
        open("desconecta", "w").close()
        viu = acha("manual|encerrad|[Ff]echad", 20)
        time.sleep(1)
        saiu = pc_saidas()
        foto(f"{n:02d}-encerrado")
        _, visto = caminho(60, chega=False)
        depois = pc_saidas()
        if not viu:
            registro = subprocess.run("sudo sh -c 'cat $(ls -t $(find /root/.local/share/logs -name \"*.log\") | head -2)' | grep -vE 'HTTP|Audit|audit|TCP proxy|eartbeat|reqwest|audio|hwcodec|scrap' | tail -80; wc -l getent-chamado; ps axo pid,args | grep '[i]nfosolutpeertopeer' | cut -c1-120; sudo ls -la \"$(dirname '" + canal + "')\"; PATH=$PWD/sem-getent:$PATH sh -c 'getent passwd | wc -l'", shell=True, capture_output=True, text=True)
            print(limpa(re.sub(r"\d{6,}", "#", registro.stdout + registro.stderr)), flush=True)
    finally:
        subprocess.run(f"sudo pkill -f '[j]anela-do-acesso.py'; sudo rm -f '{canal}_cm'", shell=True)
        pc_desliga()
        pc_liga()
    return v[0] and bool(viu) and saiu == antes + 1 and depois == saiu and not re.search("Reconectar|Conectando", visto), (
        f"canal: {bool(canal)}; antes: {v[0]}; aviso: {viu and viu[0]}; conexões encerradas: {antes} > {saiu} > {depois}; nos 60 s seguintes: {visto}")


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
    perguntou = "Tem certeza" in texto()
    sh("input keyevent 4")
    time.sleep(3)
    frente = sh("dumpsys activity activities | grep -m1 topResumedActivity")
    return perguntou and PACOTE in frente, f"perguntou: {perguntou}; " + " / ".join(x[0] for x in tela())[:200]


# ---- Teclado: o que se digita no Gboard em português tem de chegar igual a uma janela de texto do computador.
JANELA = """
import gi, os
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk
j = Gtk.Window(); j.set_title("janela-de-teste"); j.set_default_size(1280, 720); j.move(0, 0)
t = Gtk.TextView(); j.add(t); b = t.get_buffer()
def grava(*_):
    open("recebido.tmp", "w", encoding="utf-8").write(b.get_text(b.get_start_iter(), b.get_end_iter(), True)); os.replace("recebido.tmp", "recebido.txt")
def olha():
    if os.path.exists("comeca.txt"):
        b.set_text(open("comeca.txt", encoding="utf-8").read()); os.remove("comeca.txt"); b.place_cursor(b.get_end_iter()); t.grab_focus(); grava()
    return True
teclas = []
def tecla(_, e):
    teclas.append(f"{Gdk.keyval_name(e.keyval)}:{e.hardware_keycode}"); open("teclas-do-pc.txt", "w").write(" ".join(teclas[-25:]))
t.connect("key-press-event", tecla); b.connect("changed", grava); GLib.timeout_add(100, olha); j.show_all(); t.grab_focus(); grava(); Gtk.main()
"""
teclas = {}


def chegou():
    with open("recebido.txt", encoding="utf-8") as f:
        return f.read()


def teclas_do_pc():
    """O que o X entregou à janela: separa letra que não saiu do celular de letra que o computador de teste perdeu."""
    if not os.path.exists("teclas-do-pc.txt"):
        return "a janela de texto ainda não abriu"
    with open("teclas-do-pc.txt", encoding="utf-8") as f:
        return f.read()


def vezes(quantas, f):
    """Repete o passo: letra perdida de vez em quando não aparece numa tentativa só."""
    def g():
        notas, certas = [], 0
        for _ in range(quantas):
            ok, nota = f()
            certas += ok
            if not ok or nota not in notas:
                notas.append(nota if ok else f"{nota}; o computador recebeu: {teclas_do_pc()}")
        return certas == quantas, f"{certas} de {quantas}; " + "; ".join(notas)
    return g


def espera_chegar(certo, t=12):
    """Espera o texto parar de mudar e compara. `certo` é o texto ou uma função que diz se serve."""
    fim, antes, igual = time.time() + t, None, 0
    while time.time() < fim and igual < 4:
        agora = chegou()
        igual = igual + 1 if agora == antes else 0
        antes = agora
        time.sleep(0.5)
    return (certo(antes) if callable(certo) else antes == certo), antes


def le_teclas():
    """Onde está cada tecla, pelo nome que o Gboard dá a ela na acessibilidade."""
    sh("uiautomator dump --windows /sdcard/k.xml >/dev/null 2>&1")
    teclas.clear()
    for no in ET.fromstring(adb("exec-out", "cat", "/sdcard/k.xml")).iter("node"):
        d = no.get("content-desc") or no.get("text")
        if d and "inputmethod" in no.get("package", ""):
            b = list(map(int, re.findall(r"\d+", no.get("bounds"))))
            teclas.setdefault(d, ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2))
    return teclas


def tecla(padrao):
    for d, p in teclas.items():
        if re.fullmatch(padrao, d, re.I):
            return p
    raise AssertionError(f"tecla {padrao} não achada em {list(teclas)[:60]}")


ESPACO, APAGAR, ENTRA = r"espaço", r"excluir|tecla delete", r"tecla enter"


def toca_tecla(padrao):
    x, y = tecla(padrao)
    sh(f"input tap {x} {y}")


def digita(t, pausa=0.15):
    for c in t:
        toca_tecla(ESPACO if c == " " else ENTRA if c == "\n" else re.escape(c))
        time.sleep(pausa)


def segura(p, ms):
    sh(f"input swipe {p[0]} {p[1]} {p[0]} {p[1]} {ms}")


def teclado_na_tela():
    return "mInputShown=true" in sh("dumpsys input_method")


def fecha_teclado():
    sh("input keyevent 4")
    time.sleep(2)
    # Com teclado físico, o da tela vira uma barrinha e o Voltar pode já perguntar se quer fechar o acesso.
    # Outro Voltar não fecha a pergunta: as teclas seguintes caíam nela e o espaço apertava OK.
    if "Tem certeza" in texto():
        toca("^Cancelar$")


def abre_teclado(comeca=""):
    """Fecha e abre o teclado, com a janela do computador já com este texto."""
    if teclado_na_tela():
        fecha_teclado()
    with open("comeca.txt", "w", encoding="utf-8") as f:
        f.write(comeca)
    time.sleep(1)
    sh("input tap 315 2337")
    time.sleep(3)
    return teclado_na_tela()


def prepara_teclado():
    liga()
    tela_do_pc = {**os.environ, "DISPLAY": ":99", "GTK_IM_MODULE": "gtk-im-context-simple"}
    with open("janela.py", "w", encoding="utf-8") as f:
        f.write(JANELA)
    subprocess.Popen(["/usr/bin/python3", "janela.py"], env=tela_do_pc)
    fim = time.time() + 40
    while not os.path.exists("recebido.txt") and time.time() < fim:
        time.sleep(1)
    time.sleep(2)
    subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "janela-de-teste", "windowfocus"], env=tela_do_pc)
    subprocess.run(["xdotool", "type", "ok"], env=tela_do_pc)
    janela = espera_chegar("ok")
    sh("settings put secure show_ime_with_hard_keyboard 1")
    abriu = abre_teclado()
    le_teclas()
    foto(f"{n:02d}-teclado")
    gboard = re.search(r"versionName=(\S+)", sh("dumpsys package com.google.android.inputmethod.latin"))
    return janela[0] and abriu and len(teclas) > 20, f"janela: {janela}; teclado aberto: {abriu}; Gboard {gboard and gboard[1]}; teclas: {list(teclas)}"


def confere(certo):
    """Passo simples: abre o teclado, digita e compara."""
    def f():
        abre_teclado()
        digita(certo)
        ok, veio = espera_chegar(certo)
        return ok, f"esperado {certo!r}, chegou {veio!r}"
    return f


def acentos():
    """Segurar a letra mostra as outras; andar com o dedo escolhe. "e" e "o" abrem no número: anda até sair acento."""
    abre_teclado()
    certo = ""
    for c, serve, andar in (("a", "áàâãä", (0,)), ("c", "ç", (0,)), ("e", "éèêëę", (105, -105, 210)), ("o", "óòôõö", (-105, 105, -210))):
        x, y = tecla(c)
        for dx in andar:
            sh(f"input motionevent DOWN {x} {y}; sleep 1; input motionevent MOVE {x + dx} {y}; sleep 0.3; input motionevent UP {x + dx} {y}")
            time.sleep(0.6)
            _, veio = espera_chegar("")
            if veio[:-1] == certo and veio[-1:] in serve:
                break
            if veio != certo:
                toca_tecla(APAGAR)
        else:
            return False, f"sem acento em {c!r}: chegou {veio!r}"
        certo = veio
    foto(f"{n:02d}-acentos")
    toca_tecla(APAGAR)
    digita("x")
    ok, veio = espera_chegar(certo[:-1] + "x")
    return ok, f"acentos {certo!r}; depois de apagar o último: {veio!r}"


def sugestao():
    abre_teclado()
    letras = dict(teclas)
    digita("voce")
    time.sleep(1)
    le_teclas()
    foto(f"{n:02d}-sugestao")
    if "você" not in teclas:
        teclas.clear()
        teclas.update(letras)
        return espera_chegar("voce")[0], "o Gboard não oferece sugestão neste campo"
    try:
        toca_tecla("você.*")
    finally:
        ok, veio = espera_chegar(lambda v: v in ("você", "você "))
        teclas.clear()
        teclas.update(letras)
    digita("nao")
    ok2, veio2 = espera_chegar(lambda v: v.startswith("você ") and v[5:] in ("nao", "não"))
    return ok and ok2, f"chegou {veio!r} e depois {veio2!r}"


def apaga_ao_abrir():
    abre_teclado("xyz")
    toca_tecla(APAGAR)
    digita("abc")
    ok, veio = espera_chegar("xyabc")
    return ok, f"esperado 'xyabc', chegou {veio!r}"


def segura_apagar():
    abre_teclado()
    digita("casa bola")
    segura(tecla(APAGAR), 4000)
    meio = espera_chegar("")
    digita("ok")
    ok, veio = espera_chegar("ok")
    return meio[0] and ok, f"depois de segurar: {meio[1]!r}; depois de digitar ok: {veio!r}"


def apaga_e_segue():
    abre_teclado()
    digita("bolas")
    for _ in range(2):
        toca_tecla(APAGAR)
    digita("o a")
    ok, veio = espera_chegar("bolo a")
    return ok, f"esperado 'bolo a', chegou {veio!r}" + ("" if ok else f"; no celular: {texto()[:60]!r}")


def acento_apagado():
    """Letra com acento, um apagar e outra letra: de vez em quando o apagar some no Android 16."""
    abre_teclado()
    digita("bol")
    x, y = tecla("a")
    segura((x, y), 1000)
    _, antes = espera_chegar("")
    toca_tecla(APAGAR)
    digita("x")
    ok, veio = espera_chegar("bolx")
    return ok and len(antes) == 4, f"antes de apagar {antes!r}, esperado 'bolx', chegou {veio!r}" + ("" if ok else f"; no celular: {texto()[:60]!r}")


def cursor_na_barra():
    """Deslizar o dedo na barra de espaço anda com o cursor do campo escondido: acontece sem querer ao bater o espaço."""
    notas, todos = [], True
    for andou in (110, 250, 400):
        abre_teclado()
        digita("oi ")
        x, y = tecla(ESPACO)
        sh(f"input swipe {x} {y} {x - andou} {y} 500")
        time.sleep(0.5)
        digita("bom")
        ok, veio = espera_chegar("oi bom")
        notas.append(f"{andou}: {veio!r}")
        todos = todos and ok
    return todos, "; ".join(notas)


def emoji():
    abre_teclado()
    letras = dict(teclas)
    toca_tecla(r".*emoji.*")
    time.sleep(2)
    le_teclas()
    foto(f"{n:02d}-emoji")
    try:
        alvo = [d for d in teclas if re.match("[\U0001F300-\U0001FAFF]", d)] or [d for d in teclas if re.search(r"(?i)rosto|sorri|face", d)]
        assert alvo, f"nenhum emoji em {list(teclas)[:60]}"
        sh("input tap {} {}".format(*teclas[alvo[0]]))
        ok, veio = espera_chegar(lambda v: len(v) >= 1)
        toca_tecla(APAGAR)
        ok2, veio2 = espera_chegar("")
    finally:
        teclas.clear()
        teclas.update(letras)
    return ok and ok2, f"emoji {alvo[0]!r}: chegou {veio!r}; depois de apagar {veio2!r}"


def simbolos():
    abre_teclado()
    letras = dict(teclas)
    digita("a")
    toca_tecla("teclado de símbolos")
    time.sleep(1)
    le_teclas()
    foto(f"{n:02d}-simbolos")
    try:
        for nome in ("1", "1", "2", "@", APAGAR, "5"):
            toca_tecla(nome)
        if "Teclado de letras" in teclas:
            toca_tecla("teclado de letras")
    finally:
        teclas.clear()
        teclas.update(letras)
    ok, veio = espera_chegar("a1125")
    return ok, f"esperado 'a1125', chegou {veio!r}"


def dedos(t, baixo=35, pausa=70):
    """Toques no ritmo de quem digita rápido, num programa só do Android: o comando input demora demais entre um e outro."""
    linhas = ["type= raw events", f"count= {2 * len(t)}", "speed= 1.0", "start data >>"]
    for c in t:
        x, y = tecla(ESPACO if c == " " else re.escape(c))
        linhas += [f"Tap({x},{y},{baixo})", f"UserWait({pausa})"]
    with open("dedos.txt", "w", newline="\n") as f:
        f.write("\n".join(linhas) + "\n")
    adb("push", "dedos.txt", "/data/local/tmp/dedos.txt")
    ini = time.time()
    sh("monkey -f /data/local/tmp/dedos.txt 1")
    return round(len(t) / (time.time() - ini), 1)


def rapida():
    frase = "o rato roeu a roupa do rei de roma"
    notas, certas = [], 0
    for i in range(3):
        abriu = abre_teclado()
        foto(f"{n:02d}-antes-{i}")
        v = dedos(frase)
        foto(f"{n:02d}-depois-{i}")
        ok, veio = espera_chegar(frase, 20)
        certas += ok
        notas.append(f"{v} teclas/s: {veio!r}; teclado antes: {abriu}, depois: {teclado_na_tela()}")
    return certas == 3, "; ".join(notas)


def bate(*codigos):
    """Teclas de um teclado ligado no celular."""
    adb("root")
    time.sleep(2)
    adb("wait-for-device")
    aparelho = next(b.split()[1] for b in sh("getevent -pl").split("add device")[1:] if "KEY_A " in b and "KEY_SPACE" in b)
    os.makedirs("fisico", exist_ok=True)
    for k in codigos:
        for lado in (1, 0):
            with open("fisico/t", "wb") as f:
                f.write(b"".join(struct.pack("<qqHHi", 0, 0, *e) for e in ((1, k, lado), (0, 0, 0))))
            adb("push", "fisico/t", "/data/local/tmp/t")
            sh(f"cat /data/local/tmp/t > {aparelho}")
        time.sleep(0.15)


FISICO = (30, 48, 46, 14, 57, 32, 105, 18)  # A B C apaga espaço D seta-esquerda E: "ab ed"


def fisico_em_outro_programa():
    """A mesma sequência na busca das Configurações, só para comparar: erro aqui não é do nosso aplicativo."""
    sh("am start -a android.settings.APP_SEARCH_SETTINGS")
    time.sleep(5)
    bate(*FISICO)
    time.sleep(3)
    foto(f"{n:02d}-busca")
    visto = [x[0] for x in tela()][:3]
    liga()  # o resultado não serve aqui: a janela de texto cobre a cor que liga() procura
    return "ab ed" in visto, f"na busca das Configurações, esperado 'ab ed': {visto}"


def teclado_fisico():
    """Teclado ligado no celular, com o da tela aberto e fechado: letra, apagar, espaço e seta."""
    notas, todos = [], True
    for aberto in (True, False):
        abre_teclado()
        if not aberto:
            fecha_teclado()
        bate(*FISICO)
        ok, veio = espera_chegar("ab ed")
        notas.append(f"da tela {'aberto' if aberto else 'fechado'}: {veio!r}")
        todos = todos and ok
    return todos, "esperado 'ab ed'; " + "; ".join(notas)


def arrasta(palavra):
    """Digita passando o dedo de letra em letra, sem levantar."""
    p = [tecla(re.escape(c)) for c in palavra]
    meio = [(a[0] + (b[0] - a[0]) * i // 5, a[1] + (b[1] - a[1]) * i // 5) for a, b in zip(p, p[1:]) for i in range(1, 6)]
    sh(f"input motionevent DOWN {p[0][0]} {p[0][1]}; " + "".join(f"input motionevent MOVE {x} {y}; " for x, y in meio) + f"input motionevent UP {p[-1][0]} {p[-1][1]}", t=90)
    time.sleep(1.5)


def nos_dois(faz, quantas=20):
    """O mesmo gesto num campo comum do Android e no acesso: o que aparece nos dois na mesma medida é do teclado, não nosso."""
    assert "Success" in adb("install", "-r", "teclado-de-teste.apk", t=240)
    comum, nosso = [], []
    for _ in range(quantas):
        sh("am start -S -W -n br.com.infosolut.tecladodeteste/.Campo")
        time.sleep(3)
        if not comum:
            le_teclas()
            foto(f"{n:02d}-campo-comum")
        faz()
        time.sleep(1.5)
        sh("uiautomator dump /sdcard/c.xml >/dev/null 2>&1")
        nos = ET.fromstring(adb("exec-out", "cat", "/sdcard/c.xml")).iter("node")
        comum.append(next(no.get("text") for no in nos if no.get("class") == "android.widget.EditText"))
    liga()
    for _ in range(quantas):
        abre_teclado()
        if not nosso:
            le_teclas()
        faz()
        nosso.append(espera_chegar("")[1])
    conta = lambda l: ", ".join(f"{v!r} {l.count(v)}" for v in sorted(set(l), key=l.count, reverse=True))
    return comum, nosso, f"campo comum: {conta(comum)}; no acesso: {conta(nosso)}"


def desliza_curto():
    """Deslizar só um pouco: o teclado pode entender outro espaço (e dois espaços viram ponto), mas não mais que num campo comum."""
    def faz():
        digita("oi ")
        x, y = tecla(ESPACO)
        sh(f"input swipe {x} {y} {x - 60} {y} 500")
        time.sleep(0.5)
        digita("bom")
    comum, nosso, nota = nos_dois(faz)
    outro_espaco = lambda l: sum("." in v or "  " in v for v in l)
    return set(nosso) <= {"oi bom", "oi. bom", "oi  bom"} and outro_espaco(nosso) <= outro_espaco(comum) + 2, \
        f"viraram outro espaço: {outro_espaco(comum)} no comum, {outro_espaco(nosso)} no acesso; {nota}"


def correcao():
    comum, nosso, nota = nos_dois(lambda: digita("nao voce "))
    certas = lambda l: l.count("não você ")
    return certas(nosso) >= certas(comum), f"certas: {certas(comum)} no comum, {certas(nosso)} no acesso; {nota}"


def compara():
    """Não há certo fixo: o que o Gboard faz sozinho, para comparar uma versão do aplicativo com a outra."""
    def caso(nome, f):
        abre_teclado()
        try:
            f()
        except AssertionError as e:
            return notas.append(f"{nome}: {str(e)[:60]}")
        _, veio = espera_chegar("")
        notas.append(f"{nome}: {veio!r}")
        print(f"  COMPARA {notas[-1]}", flush=True)
    notas = []
    for _ in range(3):
        caso("arrasta ola e mundo", lambda: (arrasta("ola"), arrasta("mundo")))
    caso("arrasta casa e digita bom", lambda: (arrasta("casa"), digita("bom")))
    caso("digita oi, espaço e arrasta mundo", lambda: (digita("oi "), arrasta("mundo")))
    caso("correção de nao e voce", lambda: digita("nao voce "))
    caso("correção de tecla errada", lambda: digita("computadpr bom "))
    caso("dois espaços", lambda: digita("oi  bom"))
    caso("sugestão e ponto", lambda: (digita("computado"), le_teclas(), toca_tecla("computador"), time.sleep(1), digita(". a")))
    le_teclas()
    return bool(tecla(ESPACO)), "; ".join(notas)


# O que o teclado de teste faz e o que tem de chegar. Deslizar na barra de espaço não muda o que se digita depois.
DESLIZES = {
    "só digita": ("t:oi bom dia", "oi bom dia"),
    "sem montar palavra": ("c:oi bom dia", "oi bom dia"),
    "cursor anda depois do espaço": ("t:oi bom |s:-4|w:400|t:dia a", "oi bom dia a"),
    "cursor anda depois da letra": ("t:oi bom|f|s:-2|w:400|t:ba x", "oi bomba x"),
    "cursor anda e a palavra volta a ser montada": ("t:oi bom |s:-3|r|t:dia a", "oi bom dia a"),
    "o mesmo, sem pausa": ("t:oi bom |p:0|s:-3|r|t:dia a", "oi bom dia a"),
    "cursor anda com a palavra aberta": ("t:oi bom|s:-2|t:ba x", "oi bomba x"),
    "cursor vai e volta": ("t:oi bom |s:-5|s:3|t:dia a", "oi bom dia a"),
    "setas depois do espaço": ("t:oi bom |d:-4|w:400|t:dia a", "oi bom dia a"),
    "setas depois da letra": ("t:oi bom|f|d:-2|w:400|t:ba x", "oi bomba x"),
    "setas sem pausa": ("t:oi bom |p:0|d:-4|t:dia a", "oi bom dia a"),
    "setas e correção": ("t:oi bom |d:-3|t:dai|u:dia |t:a", "oi bom dia a"),
    "apaga depois do cursor andar": ("t:oi bom |s:-4|w:400|b:2|t:a x", "oi boa x"),
    "apaga com a tecla depois das setas": ("t:oi bom |d:-4|w:400|k:2|t:a x", "oi boa x"),
    "Enter depois do cursor andar": ("t:oi|f|s:-1|e|t:bom", "oi\nbom"),
    "troca a palavra inteira": ("t:voce|u:você |t:sim", "você sim"),
    "letra a letra depois de deslizar": ("c:teste teste. |s:-3|w:400|c:teste.|s:-2|w:400|c:yt a", "teste teste. teste.yt a"),
    "palavra inteira a cada letra": ("z:teste teste. |s:-3|w:400|z:teste yt", "teste teste. teste yt"),
    "palavra inteira a cada letra, sem pausa": ("p:0|z:teste teste. |s:-3|z:teste yt", "teste teste. teste yt"),
    "remonta o que já foi enviado": ("c:oi |w:300|m:bom dia", "oi bom dia"),
    "remonta onde acha que o cursor está": ("c:oi bom |w:300|s:-3|w:400|m:teste yt", "oi bom teste yt"),
    "remonta onde acha que está, sem pausa": ("c:oi bom |w:300|p:0|s:-3|m:teste yt", "oi bom teste yt"),
    "volta à palavra antiga": ("t:oi |s:-1|g:oi|t:bom a", "oi bom a"),
    "volta à palavra antiga, sem pausa": ("p:0|t:oi |s:-1|g:oi|t:bom a", "oi bom a"),
    "volta à palavra antiga e apaga": ("t:oi |s:-1|g:oi|a|t:bom", "oibom"),
    "volta à palavra antiga depois de digitar": ("c:oi |w:300|s:-1|m:b|g:oib|t:om a", "oi bom a"),
    "volta à palavra antiga e troca": ("t:oi |s:-1|g:oi|t:bon|u:oibom |t:x", "oi bom x"),
    "dois espaços viram ponto": ("t:oi |q|t:bom", "oi. bom"),
    "dois espaços viram ponto, remontando": ("t:oi |w:300|Q|t:bom", "oi. bom"),
    "dois espaços viram ponto depois de deslizar": ("t:oi bom|f|s:-3|w:400|t: |q|t:dia", "oi bom. dia"),
}
TECLADO_DE_TESTE = "br.com.infosolut.tecladodeteste/.Teclado"


def deslizes():
    """Teclados que o Android virtual não tem, como o da Samsung: as chamadas que eles podem fazer ao deslizar no espaço."""
    notas, certos = [], 0
    instalou = "Success" in adb("install", "-r", "teclado-de-teste.apk", t=240)
    # Logo depois de instalar, o Android pode ainda não conhecer o teclado.
    for _ in range(20):
        sh(f"ime enable {TECLADO_DE_TESTE}; ime set {TECLADO_DE_TESTE}")
        time.sleep(2)
        if TECLADO_DE_TESTE in sh("settings get secure default_input_method"):
            break
    else:
        return False, "o Android não aceitou o teclado de teste"
    for nome, (passos, certo) in DESLIZES.items():
        aberto = abre_teclado()
        adb("logcat", "-c", "-b", "main")
        sh(f"am broadcast -a br.com.infosolut.tecladodeteste.FAZ --es passos '{passos}'")
        fim = time.time() + 20
        while "terminou" not in sh("logcat -d -s TecladoDeTeste") and time.time() < fim:
            time.sleep(0.5)
        ok, veio = espera_chegar(certo)
        certos += ok
        print(f"  {'certo ' if ok else 'ERRADO'} {nome}: esperado {certo!r}, chegou {veio!r}" + ("" if ok and aberto else f"; teclado aberto: {aberto}; teclas: {teclas_do_pc()}"), flush=True)
        if not ok:
            notas.append(f"{nome}: {veio!r}")
    sh("ime reset")
    time.sleep(2)
    return instalou and certos == len(DESLIZES), f"{certos} de {len(DESLIZES)} certos; " + "; ".join(notas)


QUEDAS = [
    ("Troca de sessão no computador", queda(3, 12)), ("Troca de sessão com o teclado aberto", vezes(4, queda(3, teclado=True))),
    ("Encerrado de propósito não volta", encerrado_de_proposito),
]
TECLADO = [
    ("Prepara o teclado", prepara_teclado), ("Letras e espaço", confere("ola mundo")), ("Acentos", acentos), ("Sugestão tocada", vezes(4, sugestao)),
    ("Apaga logo ao abrir", apaga_ao_abrir), ("Segura apagar", segura_apagar), ("Apaga e segue", vezes(6, apaga_e_segue)),
    ("Cursor pela barra de espaço", cursor_na_barra), ("Emoji", emoji), ("Espaço e Enter", confere("a b\nc")), ("Números e símbolos", simbolos),
    ("Digitação rápida", rapida), ("O que o Gboard faz sozinho", compara), ("Outro teclado, deslizando no espaço", deslizes), ("Teclado físico em outro programa", fisico_em_outro_programa), ("Teclado físico", vezes(4, teclado_fisico)),
]
REPETE = [("Apagar depois do acento", vezes(30, acento_apagado)), ("Apaga e segue", vezes(30, apaga_e_segue))]
DESLIZA = [("Cursor pela barra de espaço", cursor_na_barra), ("Deslize curto na barra de espaço", desliza_curto), ("Correção automática", correcao), ("O que o Gboard faz sozinho", compara), ("Outro teclado, deslizando no espaço", deslizes), ("Teclado físico", vezes(8, teclado_fisico))]
BASICO = [
    ("Instala", instala), ("Abre", abre), ("Só pede o que precisa para acessar", so_acessa),
    ("Não mostra a tela de compartilhar", sem_compartilhar), ("Não recebe conexão", nao_recebe), ("Voltar ao início", volta_ao_inicio),
    ("Link com o aplicativo fechado", link_fechado), ("Voltar depois do erro", volta_ao_inicio),
    ("Link com o aplicativo aberto", link_aberto), ("Segundo link com o erro na tela", segundo_link), ("Voltar de novo", volta_ao_inicio),
    ("Voltar sai do aplicativo", voltar_sai), ("Instalar por cima", por_cima),
    ("Central de mentira no ar", central_no_ar), ("Número digitado abre a Central", digita_o_numero),
]
SESSAO = [
    ("Instala", instala), ("Central de mentira no ar", central_no_ar), ("Computador de teste no ar", prepara_pc), ("Link repetido com o aplicativo fechado", link_frio_repetido),
    ("Link enquanto o aplicativo abre", link_enquanto_abre), ("Link abre o computador", link_frio), ("Sai e volta pelos Recentes", sai_e_volta),
    ("Sai e volta pelo ícone", sai_e_volta_pelo_icone), ("Fora por 60 s", sai_60),
    ("Fora por 20 s, a senha muda e volta pelo link", senha_muda_e_volta_pelo_link), ("A senha muda e volta sozinho", senha_muda_e_volta_sozinho),
    ("Link novo depois disso", liga), ("Mesmo link com a sessão viva", mesmo_link_com_sessao_viva), ("Mesmo link e depois a ligação cai", link_repetido_e_depois_cai),
    ("Outro número com a sessão viva", outro_numero_com_sessao_viva), ("Volta ao primeiro", liga), ("Senha trocada, link novo", senha_trocada),
    ("Senha vencida busca outra na Central", senha_antiga), ("Recusada duas vezes", recusada_duas_vezes), ("Link certo depois da senha errada", liga), ("Computador caiu e voltou com outra senha", computador_caiu),
    *QUEDAS,
    ("Link antes de o Android encerrar", liga), ("Encerrado pelo Android e reaberto", encerrado_pelo_android), ("Link depois de encerrado", liga), ("Voltar com a pergunta aberta", voltar_na_pergunta), ("Link antes de sair", liga), ("Sair da sessão", sair_da_sessao),
    ("Toque no recente", toque_no_recente), ("Menu do recente", menu_do_recente),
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
    modos = sys.argv[3:]
    for titulo, f in SESSAO[:3] + TECLADO[:1] + (REPETE if "repete" in modos else DESLIZA) if {"repete", "desliza"} & set(modos) else (SESSAO if "sessao" in modos else SESSAO[:3] + QUEDAS if "teclado" in modos else BASICO) + (TECLADO if "teclado" in modos else []):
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
