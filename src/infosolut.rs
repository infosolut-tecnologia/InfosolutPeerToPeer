// InfosolutPeerToPeer: versão do RustDesk (AGPL-3.0, https://github.com/rustdesk/rustdesk) com o nome,
// o servidor e as restrições da Infosolut fixos no próprio programa, sem depender de custom.txt.
// O código-fonte completo desta versão fica público em
// https://github.com/infosolut-tecnologia/InfosolutPeerToPeer (exigência da licença AGPL).

use base::config::keys;
use hbb_common::config;

pub const APP_NAME: &str = "InfosolutPeerToPeer";
// Número do nosso pacote (instalador, link, agente e Central): o último número é o do RustDesk vezes 100 mais
// a nossa revisão, de 10 a 99. RustDesk 1.5.5 = 1.5.510, 1.5.511...; RustDesk 1.6.0 = 1.6.10. A regra está
// em INFOSOLUT.md. crate::VERSION (Cargo.toml) continua a oficial: é ela que o outro lado da conexão usa para
// saber o que este programa aceita.
pub const VERSAO: &str = "1.5.520";
// Servidor próprio. A chave é a PÚBLICA do servidor (não é segredo); a mesma do agente Infosolut.
pub const SERVIDOR: &str = "infosolut.dnsalias.com";
pub const CHAVE: &str = "C8aCnvIMNPwUzMT9+QtFzu1gaKsFN9ag8HvQA2XD2HU=";
// Avisos de conexão aberta/fechada (e sinal de vida) vão para a Central, que fecha a guia do P2P e guarda o
// histórico de acessos. Sem isto o RustDesk mandava para SERVIDOR:21114, que não tem essa API.
pub const API: &str = "https://portal.infosolut.com.br";

/// Aplica o nome e as opções fixas. Chamada antes de qualquer leitura da configuração (o nome define
/// as pastas, o serviço e os canais internos), em todo processo: serviço, janela e linha de comando.
pub fn aplicar() {
    *config::APP_NAME.write().unwrap() = APP_NAME.to_owned();

    // Fixas: o cliente não consegue trocar o servidor nem a chave (o valor salvo é ignorado).
    let mut fixas = config::OVERWRITE_SETTINGS.write().unwrap();
    fixas.insert(keys::OPTION_CUSTOM_RENDEZVOUS_SERVER.to_owned(), SERVIDOR.to_owned());
    fixas.insert(keys::OPTION_KEY.to_owned(), CHAVE.to_owned());
    fixas.insert(keys::OPTION_API_SERVER.to_owned(), API.to_owned());
    // Sinal de vida sem conexão aberta: o máximo que o programa aceita (5 min), para não pesar na Central.
    fixas.insert(keys::OPTION_API_IDLE_HEARTBEAT_INTERVAL_SECONDS.to_owned(), "300".to_owned());
    // Só a senha permanente que o agente define (e guarda no cofre da Central) abre a conexão.
    #[cfg(not(target_os = "android"))]
    fixas.insert(keys::OPTION_VERIFICATION_METHOD.to_owned(), "use-permanent-password".to_owned());
    // No celular, como no TI Flux: a senha de uso único que está na tela (muda a cada acesso) ou o aceite de quem está
    // com ele na mão. Não existe senha permanente.
    #[cfg(target_os = "android")]
    {
        fixas.insert(keys::OPTION_VERIFICATION_METHOD.to_owned(), "use-temporary-password".to_owned());
        fixas.insert(keys::OPTION_APPROVE_MODE.to_owned(), "password-click".to_owned());
    }
    drop(fixas);

    // Só o padrão: quem desligar continua desligado. A letra digitada por dentro de outro acesso remoto (TI Flux) ou por um
    // gerenciador de senhas chega como texto, não como tecla; sem isto o código dela era lido como posição no teclado e
    // saía outra letra no computador acessado (visto em 29/12/2026).
    config::DEFAULT_LOCAL_SETTINGS
        .write()
        .unwrap()
        .insert(keys::OPTION_ALLOW_UNICODE_INPUT.to_owned(), "Y".to_owned());

    let mut embutidas = config::BUILTIN_SETTINGS.write().unwrap();
    for k in [
        keys::OPTION_HIDE_TRAY, // sem ícone perto do relógio
        keys::OPTION_HIDE_SECURITY_SETTINGS,
        keys::OPTION_HIDE_NETWORK_SETTINGS,
        keys::OPTION_HIDE_SERVER_SETTINGS,
        keys::OPTION_HIDE_PROXY_SETTINGS,
        keys::OPTION_HIDE_WEBSOCKET_SETTINGS,
        keys::OPTION_HIDE_STOP_SERVICE,
        keys::OPTION_HIDE_HELP_CARDS,
        // O agente (SYSTEM) ainda grava a senha e confere opções pela linha de comando.
        keys::OPTION_ALLOW_COMMAND_LINE_SETTINGS_WHEN_SETTINGS_DISABLED,
    ] {
        embutidas.insert(k.to_owned(), "Y".to_owned());
    }
    #[cfg(target_os = "android")]
    {
        // Quem compartilha a tela do celular tem de conseguir parar.
        embutidas.remove(keys::OPTION_HIDE_STOP_SERVICE);
        // O crédito e a licença ficam em Configurações, Sobre.
        embutidas.insert(keys::OPTION_HIDE_POWERED_BY_ME.to_owned(), "Y".to_owned());
    }
    drop(embutidas);

    // Sem a tela de Configurações, sem conta e sem catálogo de endereços na janela.
    let mut rigidas = config::HARD_SETTINGS.write().unwrap();
    for k in ["disable-settings", "disable-account", "disable-ab"] {
        rigidas.insert(k.to_owned(), "Y".to_owned());
    }
}

/// Diz que foi o técnico quem pôs ou tirou a marca “Bloquear após o fim da sessão” deste computador.
const BLOQUEIO_ESCOLHIDO: &str = "infosolut-bloqueio-escolhido";

/// A marca fica guardada por computador, como no TI Flux. A 1.5.4 gravava a marca sozinha: essa não vale.
/// Devolve true quando desmarcou (falta gravar).
pub fn desmarca_bloqueio_antigo(c: &mut config::PeerConfig) -> bool {
    let antiga = c.lock_after_session_end.v && !c.options.contains_key(BLOQUEIO_ESCOLHIDO);
    if antiga {
        c.lock_after_session_end.v = false;
    }
    antiga
}

pub fn guarda_bloqueio(c: &mut config::PeerConfig) {
    c.options.insert(BLOQUEIO_ESCOLHIDO.to_owned(), "Y".to_owned());
}

/// Lê a senha permanente da entrada padrão (uma linha), para ela não aparecer na linha de comando do
/// processo (visível a outros programas e a ferramentas de inventário). Uso: `--password-stdin`.
pub fn ler_senha_stdin() -> Option<String> {
    let mut linha = String::new();
    std::io::stdin().read_line(&mut linha).ok()?;
    let senha = linha.trim_end_matches(['\r', '\n']).to_owned();
    (!senha.is_empty()).then_some(senha)
}

#[cfg(test)]
mod tests {
    #[test]
    fn numero_nosso_vem_da_versao_oficial() {
        let partes = |v: &str| v.split('.').map(|n| n.parse::<u32>().unwrap()).collect::<Vec<_>>();
        let (nossa, oficial) = (partes(super::VERSAO), partes(crate::VERSION));
        assert_eq!(nossa.len(), 3);
        assert_eq!(nossa[..2], oficial[..2]);
        assert_eq!(nossa[2] / 100, oficial[2], "a base mudou: troque VERSAO");
        assert!((10..100).contains(&(nossa[2] % 100)));
        // O .exe leva o número do pubspec. Menor que o do instalado, o Windows Installer pode tirar o velho e não pôr o novo.
        let pubspec = include_str!("../flutter/pubspec.yaml");
        assert!(pubspec.contains(&format!("\nversion: {}+", super::VERSAO)));
    }

    #[test]
    fn bloqueio_so_vale_quando_o_tecnico_marcou() {
        let mut c = hbb_common::config::PeerConfig::default();
        c.lock_after_session_end.v = true; // gravada pela 1.5.4
        assert!(super::desmarca_bloqueio_antigo(&mut c));
        assert!(!c.lock_after_session_end.v);
        c.lock_after_session_end.v = true; // marcada no menu
        super::guarda_bloqueio(&mut c);
        assert!(!super::desmarca_bloqueio_antigo(&mut c));
        assert!(c.lock_after_session_end.v);
    }

    #[test]
    fn aplicar_fixa_nome_servidor_e_bandeja() {
        super::aplicar();
        assert_eq!(crate::get_app_name(), super::APP_NAME);
        assert_eq!(crate::get_builtin_option(base::config::keys::OPTION_HIDE_TRAY), "Y");
        assert!(hbb_common::config::is_disable_settings());
        assert_eq!(
            hbb_common::config::Config::get_option(base::config::keys::OPTION_CUSTOM_RENDEZVOUS_SERVER),
            super::SERVIDOR
        );
    }
}
