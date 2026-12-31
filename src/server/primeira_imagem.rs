//! Infosolut: marcos da abertura do acesso no computador acessado, da ligação à primeira imagem.

use std::{
    sync::OnceLock,
    time::{Duration, Instant},
};

/// Tempo máximo que a janela de quem está conectado espera pela primeira imagem.
const JANELA_ESPERA_IMAGEM: Duration = Duration::from_millis(400);
/// Entrada que ainda não foi aceita (senha errada, aprovação por clique) ou que não é da tela não terá imagem.
const JANELA_ESPERA_ACEITE: Duration = Duration::from_millis(50);

pub struct PrimeiraImagem {
    ligada: Instant,
    pub pedido: OnceLock<Instant>,
    pub tela_autorizada: OnceLock<Instant>,
    pub resposta: OnceLock<Instant>,
    pub enviada: OnceLock<Instant>,
}

impl PrimeiraImagem {
    pub fn new() -> Self {
        Self {
            ligada: Instant::now(),
            pedido: OnceLock::new(),
            tela_autorizada: OnceLock::new(),
            resposta: OnceLock::new(),
            enviada: OnceLock::new(),
        }
    }

    /// Para o log: quando cada marco aconteceu, contado da ligação. "-" é marco que não houve.
    pub fn resumo(&self) -> String {
        let desde = |marco: &OnceLock<Instant>| match marco.get() {
            Some(t) => format!("{} ms", t.duration_since(self.ligada).as_millis()),
            None => "-".to_owned(),
        };
        format!(
            "login request {}, authorized {}, response sent {}, first image sent {}",
            desde(&self.pedido),
            desde(&self.tela_autorizada),
            desde(&self.resposta),
            desde(&self.enviada)
        )
    }

    /// Abrir a janela de quem está conectado sobe um Flutter inteiro e disputa o processador com a primeira imagem.
    pub fn janela_pode_abrir(&self, espera: Duration) -> bool {
        let limite = match self.tela_autorizada.get() {
            Some(_) => JANELA_ESPERA_IMAGEM,
            None => JANELA_ESPERA_ACEITE,
        };
        self.enviada.get().is_some() || espera >= limite
    }
}

/// O que decide se o vídeo já pode acordar, antes da resposta do acesso.
#[cfg(any(windows, test))]
pub struct Entrada {
    /// Senha certa ou o "sim" da pessoa, e o segundo fator, quando houver. Só `Connection::authorized` diz isso.
    pub aceita: bool,
    /// Acesso à tela; arquivos, terminal, câmera e túnel não têm vídeo.
    pub tela: bool,
    pub inscrita: bool,
    /// Modo de privacidade ligado ou pedido: a captura depende de como ele liga.
    pub privacidade: bool,
}

#[cfg(any(windows, test))]
impl Entrada {
    pub fn pode_adiantar_video(&self) -> bool {
        self.aceita && self.tela && !self.inscrita && !self.privacidade
    }
}

/// Logo depois de criada, a captura do Windows costuma devolver um quadro vazio e a tela de verdade em poucos
/// milissegundos. Diz se vale ler de novo já, em vez de esperar a próxima volta (66 ms). Passado esse tempo, segue
/// a contagem de sempre até a troca para GDI.
pub fn ler_de_novo_ja(
    primeiro_quadro: bool,
    gdi: bool,
    desde_o_inicio: Duration,
    volta: Duration,
) -> bool {
    primeiro_quadro && !gdi && desde_o_inicio < volta
}

#[cfg(test)]
mod tests {
    use super::*;

    const MS: fn(u64) -> Duration = Duration::from_millis;

    #[test]
    fn resumo_conta_da_ligacao_e_marca_o_que_faltou() {
        let p = PrimeiraImagem::new();
        p.pedido.set(p.ligada + MS(40)).unwrap();
        p.enviada.set(p.ligada + MS(300)).unwrap();
        assert_eq!(
            p.resumo(),
            "login request 40 ms, authorized -, response sent -, first image sent 300 ms"
        );
    }

    #[test]
    fn janela_espera_a_imagem_mas_nunca_deixa_de_abrir() {
        let p = PrimeiraImagem::new();
        p.tela_autorizada.set(Instant::now()).unwrap();
        assert!(!p.janela_pode_abrir(MS(399)));
        assert!(p.janela_pode_abrir(MS(400)));
        p.enviada.set(Instant::now()).unwrap();
        assert!(p.janela_pode_abrir(MS(0)));
    }

    #[test]
    fn so_o_comeco_da_captura_le_de_novo_sem_esperar() {
        assert!(ler_de_novo_ja(true, false, MS(3), MS(66)));
        assert!(!ler_de_novo_ja(true, false, MS(66), MS(66)));
        assert!(!ler_de_novo_ja(false, false, MS(3), MS(66)));
        assert!(!ler_de_novo_ja(true, true, MS(3), MS(66)));
    }

    #[test]
    fn video_so_adianta_com_o_acesso_aceito() {
        for caso in 0..16 {
            let [aceita, tela, inscrita, privacidade] = [1, 2, 4, 8].map(|bit| caso & bit != 0);
            let entrada = Entrada {
                aceita,
                tela,
                inscrita,
                privacidade,
            };
            assert_eq!(entrada.pode_adiantar_video(), caso == 3, "caso {caso}");
        }
    }

    /// Senha errada, espera do "sim" e segundo fator pendente saem antes de `authorized = true`; o vídeo só pode ser
    /// adiantado depois dessa linha. Quebra se uma atualização do programa oficial mudar essa ordem.
    #[test]
    fn video_so_e_chamado_depois_do_aceite() {
        let fonte = include_str!("connection.rs");
        let fonte = &fonte[..fonte.find("\nmod test {").unwrap()];
        let unica = |trecho: &str| {
            let achados: Vec<_> = fonte.match_indices(trecho).map(|(i, _)| i).collect();
            assert_eq!(achados.len(), 1, "{trecho}");
            achados[0]
        };
        let inicio = unica("async fn send_logon_response_and_keep_alive(");
        let segundo_fator = unica("self.awaiting_2fa = true;");
        let aceite = unica("authorized = true;");
        let adianta = unica("self.adiantar_video()");
        let fim = unica("fn try_sub_camera_displays(");
        assert!(inicio < segundo_fator && segundo_fator < aceite);
        assert!(aceite < adianta && adianta < fim);
        unica("self.inscrever_video(tela, true)");
        unica("aceita: self.authorized,");
    }

    #[test]
    fn sem_tela_autorizada_a_janela_quase_nao_espera() {
        let p = PrimeiraImagem::new();
        assert!(!p.janela_pode_abrir(MS(49)));
        assert!(p.janela_pode_abrir(MS(50)));
    }
}
