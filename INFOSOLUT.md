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
  - ícone próprio (monitor), gerado por `res/infosolut/gerar_icones.go` a partir de
    `res/infosolut/icone.svg`;
  - compilação para Windows x64 em `.github/workflows/infosolut-windows.yml` e para Linux x86_64
    (.deb e .rpm, pacote/serviço/executável `infosolutpeertopeer`, sem captura DRM) em
    `.github/workflows/infosolut-linux.yml` + `res/infosolut/linux/empacotar.sh`.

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
5. Trocar o número em quatro lugares: `VERSAO`, `version:` do `flutter/pubspec.yaml` e `VERSION` dos dois roteiros
   `infosolut-*.yml`. Copiar de `flutter-build.yml` as versões de Rust, Flutter, LLVM e vcpkg, se mudaram.
6. Conferir a lista de DLL em `flutter/windows/runner/CMakeLists.txt` com os plugins da versão nova.
7. `git submodule update --init --recursive`, compilar com os testes, testar num PC nosso e atualizar esta seção.
8. Só então: assinar, etiqueta `p2p-<número>`, publicar o código antes do instalador, agente novo e todos os links.

Teste mínimo: abrir, conectar direto e pelo relay, técnico em VPN, Ctrl+Alt+Del, Server Core, travar ao fechar e ao
cair a rede, copiar arquivo, dois monitores, som, atualizar por cima da versão anterior sem perder ID nem senha.

## Assinatura

Certificado próprio (autoassinado) da Infosolut, com a chave só no SRV-APP (Cert:\LocalMachine\My, não exportável, nunca
no GitHub). `infosolut/criar-certificado.ps1` cria uma vez; `infosolut/assinar.ps1` assina o que o
workflow gerou. O Agente Infosolut instala a parte pública nos clientes e só instala um MSI com essa
assinatura e a soma SHA-256 esperada.

Ordem: o executável fica dentro do MSI, então assinar só o MSI deixa o `.exe` instalado sem assinatura.
- Hoje: baixar o artefato `InfosolutPeerToPeer-windows-x64-msi`, rodar no SRV-APP (C:\Central\assinatura) `assinar.ps1 -Arquivo <msi>` e
  hospedar esse MSI. A cadeia de confiança é o MSI assinado + a soma conferida pelo agente.
- Depois (proposta): baixar o artefato `-pasta`, `assinar.ps1 -Pasta <pasta>`, e montar o MSI com os
  arquivos já assinados (um segundo workflow que só empacota, recebendo a pasta assinada, ou WiX e
  Visual Studio Build Tools no SRV-APP) e assinar o MSI no fim.
