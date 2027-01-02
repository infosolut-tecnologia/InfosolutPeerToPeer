# InfosolutPeerToPeer

Versão modificada do [RustDesk](https://github.com/rustdesk/rustdesk), distribuída pela Infosolut
junto com o Agente Infosolut para o acesso remoto aos computadores dos clientes.

- Licença: a mesma do RustDesk, **GNU AGPL-3.0** (arquivo `LICENCE`). Os avisos de autoria originais
  foram mantidos. O código-fonte completo de cada versão distribuída fica neste repositório público,
  branch `infosolut`.
- Modificado pela Infosolut a partir de dezembro de 2026. O que muda em relação ao RustDesk:
  - nome do programa `InfosolutPeerToPeer` (executável, serviço `InfosolutPeerToPeer`, pastas de
    configuração e instalador) e empresa Infosolut nas propriedades do arquivo (`src/infosolut.rs`,
    `Cargo.toml`, `flutter/windows/runner/Runner.rc`);
  - servidor e chave pública da Infosolut fixos; sem ícone na bandeja; tela de configurações, conta e
    catálogo de endereços desativados; só senha permanente (`src/infosolut.rs`);
  - opção `--password-stdin`, que lê a senha permanente da entrada padrão em vez da linha de comando
    (`src/core_main.rs`);
  - ligação direta e pelo servidor de passagem ao mesmo tempo, ficando a que ligar primeiro, em vez de esperar 1 s
    ou mais pela direta (`src/client/liga_junto.rs`, usado em `connect` de `src/client.rs`);
  - primeira imagem sem disputa nem espera fixa no computador acessado: a janela de quem está conectado abre depois
    dela, o serviço de vídeo acorda na hora e o log mostra o tempo de cada etapa (`src/server/primeira_imagem.rs`,
    `src/server/service.rs`, `src/server/connection.rs`, `src/server/video_service.rs`, `src/client.rs`);
  - primeira imagem adiantada no Windows: o vídeo acorda assim que o acesso é aceito, nunca antes; o codificador abre
    enquanto a tela é lida; com 4 processadores ou mais, a primeira imagem usa pelo menos 2 linhas de execução e as
    seguintes voltam ao número de sempre. O que falhar no adiantado cai no caminho oficial (`src/server/adiantado.rs`,
    `src/server/connection.rs`, `src/server/video_service.rs`, `libs/scrap/src/common/vpxcodec.rs`,
    `libs/scrap/src/common/codec.rs`);
  - com o programa já aberto, o clique do navegador é entregue antes de carregar a `librustdesk.dll`; opção
    `--escondido`, que deixa o programa carregado e sem janela (`flutter/windows/runner/main.cpp`,
    `flutter/lib/main.dart`, `flutter/lib/common.dart`, `src/core_main.rs`);
  - a janela de quem está conectado tem o título fixo `Infosolut - acesso remoto ativo` enquanto houver acesso
    autorizado; o agente o procura para avisar o fim do acesso (`flutter/lib/models/server_model.dart`);
  - ícone próprio (monitor), gerado por `res/infosolut/gerar_icones.go` a partir de
    `res/infosolut/icone.svg`;
  - registro no servidor a cada 7 s em vez de 16 s (modo UDP), para o roteador no caminho não esquecer a ligação
    parada e o primeiro acesso não esperar o registro seguinte (`src/rendezvous_mediator.rs`);
  - a janela que já tinha entrado volta sozinha quando o outro computador reinicia ou alguém fica sem internet, por
    até 15 minutos depois de cada queda, com os textos que o RustDesk já tinha; a queda sem aviso (computador
    desligado) é percebida em 15 s, não em 30 s; não insiste se o acesso foi encerrado ou recusado (`src/client/volta.rs`,
    usado em `src/ui_session_interface.rs` e `src/client/io_loop.rs`; espera em `flutter/lib/models/model.dart`);
  - no Windows acessado, a janela de quem está conectado fechada pelo desligamento não conta como encerrada pela pessoa
    (`src/flutter_ffi.rs`, `src/platform/windows.rs`);
  - título da janela de quem está conectado sem o ID de quem acessou (`flutter/lib/models/server_model.dart`);
  - compilação para Windows x64 em `.github/workflows/infosolut-windows.yml` e para Linux x86_64
    (.deb e .rpm, pacote/serviço/executável `infosolutpeertopeer`, sem captura DRM) em
    `.github/workflows/infosolut-linux.yml` + `res/infosolut/linux/empacotar.sh`;
  - aplicativo de Android (APK arm64 e armv7) em `.github/workflows/infosolut-android.yml`; o que muda nele está na
    seção Android.

## Base oficial

**RustDesk 1.5.5** (etiqueta `1.5.5`, commit `c8fcee54fa301850cbe22190e0c2dc38ba4f67bf`, 08/12/2026), com
`libs/hbb_common` em `4aa4ed2`. As nossas mudanças são os commits "Infosolut ..." em cima dessa etiqueta.

### Número da versão

- `Cargo.toml` fica com o número **oficial** (1.5.5). O outro lado da conexão usa esse número para saber o que o
  programa aceita; um número inventado ali faz os dois lados se entenderem errado.
- O nosso pacote usa `VERSAO` (`src/infosolut.rs`): último número oficial x 100 + nossa revisão, de 10 a 99.
  Base 1.5.5: 1.5.510, 1.5.511... Base 1.5.6: 1.5.610. Base 1.6.0: 1.6.10.
- Só três partes: o Windows Installer ignora a quarta e recusa instalar número menor que o instalado.
- Até a 1.5.7 o número era só nosso e parecia o oficial: a 1.5.7 usava o código de 01/12/2026, anterior à 1.5.4 oficial.

### Subir a base

Sempre de uma **etiqueta** oficial, nunca de um commit do `master`. Exemplo da 1.5.5 para a 1.5.6:

1. Buscar as etiquetas sem misturá-las às nossas:
   `git fetch --no-tags https://github.com/rustdesk/rustdesk +refs/tags/1.5.5:refs/upstream/1.5.5 +refs/tags/1.5.6:refs/upstream/1.5.6`
2. Ler o que mudou: `git log refs/upstream/1.5.5..refs/upstream/1.5.6` e as notas da versão no GitHub.
3. Ramo novo a partir do nosso e `git rebase --onto refs/upstream/1.5.6 refs/upstream/1.5.5`.
4. Conflitos esperados: ícones (ficam os nossos), roteiros do GitHub que apagamos (apagar de novo, e apagar os novos
   que publicam ou rodam sozinhos) e a versão no `pubspec.yaml` (fica a nossa). Em código, entender antes de escolher.
5. Trocar o número em cinco lugares: `VERSAO`, `version:` do `flutter/pubspec.yaml` e `VERSION` dos três roteiros
   `infosolut-*.yml`. Copiar de `flutter-build.yml` as versões de Rust, Flutter, LLVM e vcpkg, se mudaram.
6. Conferir a lista de DLL em `flutter/windows/runner/CMakeLists.txt` com os plugins da versão nova.
7. `git submodule update --init --recursive`, compilar com os testes, testar num PC nosso e atualizar esta seção.
8. Só então: assinar, etiqueta `p2p-<número>`, publicar o código antes do instalador, agente novo e todos os links.

Teste mínimo: abrir, conectar direto e pelo relay, técnico em VPN, Ctrl+Alt+Del, Server Core, fechar e cair a rede
sem travar o Windows (com “Bloquear após o fim da sessão” marcado, trava; a marca fica guardada por computador no PC do técnico, e senha errada ou recusa nunca travam), copiar arquivo, dois monitores, som, atualizar por cima da versão anterior sem perder ID nem senha.

## Assinatura

Certificado próprio (autoassinado) da Infosolut, com a chave só no SRV-APP (Cert:\LocalMachine\My, não exportável, nunca
no GitHub). `infosolut/criar-certificado.ps1` cria uma vez; `infosolut/assinar.ps1` assina o que o
workflow gerou. O Agente Infosolut instala a parte pública nos clientes e só instala um MSI com essa
assinatura e a soma SHA-256 esperada.

O executável fica dentro do MSI: assinar só o MSI deixa o `.exe` e as DLL instalados sem assinatura.
1. Baixar o artefato `InfosolutPeerToPeer-windows-x64-msi` e levar o MSI ao SRV-APP (C:\Central\assinatura), com
   `assinar.ps1` e `conteudo-msi.ps1` na mesma pasta.
2. `assinar.ps1 -Arquivo <msi> -ComConteudo`: assina os `.exe` e `.dll` sem assinatura dentro do MSI, refaz o cab
   e assina o MSI no fim. Não mexe no que o fabricante já assinou (monitor virtual). Só usa ferramenta do Windows.
3. A soma SHA-256 que ele mostra é a que vai no agente. Hospedar esse MSI.

`conteudo-msi.teste.ps1 -Msi <msi>` prova o passo 2 numa cópia, sem certificado e sem instalar.

## Android

O mesmo programa no celular, só para o técnico acessar computadores pela Central.

- Pacote `br.com.infosolut.peertopeer` e chave de assinatura são **definitivos**: trocar qualquer um obriga a
  desinstalar. O `namespace` e as pastas Kotlin continuam `com.carriez.flutter_hbb`, para a base nova entrar sem conflito.
- O link `infosolutpeertopeer://connection/new/<número>?password=...` (ou `file-transfer/<número>`) liga direto, com o
  aplicativo fechado, aberto em qualquer aba ou já em outro acesso (o celular tem um por vez: fecha o anterior). O link
  não vai para o log e não vale de novo quando o aplicativo é reaberto pelos Recentes. O link do computador que já está
  aberto volta a ele; se aquele acesso cair, religa com a senha do link novo.
- Do Android 15 em diante o sistema corta a rede de quem sai do aplicativo. Ao voltar, religa na hora, sem aviso de erro,
  até 3 vezes; depois segue o aviso comum. Encerrado ou recusado não religa.
- O aplicativo **nunca pede a senha do acesso** (desde a 1.5.522). Tocar num recente ou digitar o número abre
  `<Central>/app/acesso-remoto?p2p=<número>`: a Central confere a permissão e chama o aplicativo com a senha. Senha
  recusada ou vencida: abre esse endereço sozinho uma vez; recusada de novo, mostra o aviso com o botão Abrir a Central.
  O nome e a senha do Windows (terminal de administrador) continuam sendo pedidos.
- Teclado da tela (desde a 1.5.524): não há campo de texto. `TecladoRemoto.kt` recebe o teclado direto do Android, só
  mostra a ele a palavra em montagem e ignora cursor e setas, para o deslizar na barra de espaço não bagunçar o que vai
  ao computador. O teclado de teste de `infosolut/teclado-de-teste` confere isso. Não desligar sugestão nem correção:
  abre o teclado de senha da Samsung. Na queda do acesso o teclado fecha.
- A tela inicial abre a Central e diz por que o último acesso acabou; o número e os recentes ficam recolhidos.
- O celular **só acessa**: desde a 1.5.521 ninguém entra nele. `conn-type = outgoing` em `src/infosolut.rs` (o modo só de
  saída do RustDesk, ligado só no Android) tira a tela de compartilhar e impede o registro no servidor e a espera por
  conexão. O `AndroidManifest.xml` não declara os serviços de captura, acessibilidade e janela flutuante nem o início com o
  aparelho. O código deles continua na base, para a atualização do RustDesk entrar sem conflito.
- Permissões que ficaram: internet, estado da rede, microfone (chamada de voz dentro do acesso, pedida ao tocar nela) e
  câmera (da biblioteca que lê QR code; a tela dela está escondida). A geração falha se uma das retiradas voltar.
- Gerar: Actions › InfosolutPeerToPeer Android › Run workflow (o arquivo precisa existir também no ramo padrão). Sai um
  artefato por processador, já assinado, com a soma SHA-256. O número interno (`versionCode`) é o que vem depois do `+`
  no `pubspec.yaml`: tem de subir a cada versão.
- Testar: Actions › InfosolutPeerToPeer Android teste. Passa o APK já gerado por celulares virtuais (Android 14, 15 e 16),
  confere que ele não pede permissão a mais nem recebe conexão e guarda fotos e registros. O resultado é público: só
  número inventado. Roda ao mudar o teste: trocar antes `EXECUCAO` pela geração da versão nova.

Segredos do repositório (Settings › Secrets and variables › Actions). Sem eles a geração para no primeiro passo:

| Nome | O que é |
| --- | --- |
| `INFOSOLUT_ANDROID_KEYSTORE_BASE64` | o arquivo da chave (.p12 ou .jks) em base64, numa linha só |
| `INFOSOLUT_ANDROID_KEY_ALIAS` | o apelido da chave dentro do arquivo |
| `INFOSOLUT_ANDROID_KEYSTORE_PASSWORD` | a senha do arquivo |
| `INFOSOLUT_ANDROID_KEY_PASSWORD` | a senha da chave (em .p12 é a mesma do arquivo) |

Criar a chave uma vez, num PC da Infosolut, e guardar o arquivo e a senha em dois lugares fora do GitHub:
`keytool -genkeypair -storetype PKCS12 -keystore infosolut-android.p12 -alias infosolut -keyalg RSA -keysize 4096 -validity 10950 -dname "CN=Infosolut, C=BR"`

## Troca por número menor

O Windows Installer pula arquivo com número menor que o instalado e depois apaga o antigo, o que deixaria o PC
sem o programa. `REINSTALLMODE=amus` no `Package.wxs` manda gravar sempre. O workflow também barra `.exe` com
número diferente do pacote.
