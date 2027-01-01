// Infosolut: a janela que já tinha entrado volta sozinha quando o computador acessado reinicia ou alguém fica sem
// internet. O RustDesk desiste em uns 20 s; só insiste mais quando o reinício é pedido na própria janela.

use std::time::{Duration, Instant};

/// Até quando insistir depois de cada queda. Único lugar do prazo.
pub const PRAZO: Duration = Duration::from_secs(15 * 60);
/// Acesso mais curto que isto não renova o prazo: quem entra e cai sem parar também desiste.
const FIRME: Duration = Duration::from_secs(30);

/// Segundos sem chegar nada com o acesso aberto para dar a ligação como caída. O outro lado manda um aviso por segundo; a
/// folga é para imagem grande em internet lenta. O oficial espera 30 s com a imagem parada.
pub const SEM_DADOS: u32 = 15;

// Os mesmos textos do TI Flux, traduzidos por src/lang/pt_BR.rs.
const CAIU: &str = "Reset by the peer";
const DESISTIU: &str = "Failed to connect via relay server: Timeout: Please try later";

/// Nunca entrou, foi encerrado ou foi recusado: os dois campos vazios, e não se insiste.
#[derive(Default)]
pub struct Volta {
    entrou_em: Option<Instant>,
    caiu_em: Option<Instant>,
}

impl Volta {
    pub fn entrou(&mut self, agora: Instant) {
        self.entrou_em = Some(agora);
    }

    /// Alguém encerrou, ou o outro lado recusou.
    pub fn acabou(&mut self) {
        *self = Self::default();
    }

    pub fn dentro(&self) -> bool {
        self.entrou_em.is_some()
    }

    /// Chamar a cada queda ou tentativa que falhou: o texto do aviso e se tenta de novo. `None` = mostrar o próprio erro.
    pub fn aviso(&mut self, erro: &str, agora: Instant) -> Option<(&'static str, bool)> {
        if definitivo(erro) {
            self.acabou();
        }
        if let Some(entrou) = self.entrou_em.take() {
            if self.caiu_em.is_none() || agora.duration_since(entrou) >= FIRME {
                self.caiu_em = Some(agora);
            }
        }
        if agora.duration_since(self.caiu_em?) < PRAZO {
            return Some((CAIU, true));
        }
        self.acabou();
        Some((DESISTIU, false))
    }
}

/// Recusas e defeitos que esperar não resolve. Computador desligado ou sem rede não entra aqui.
fn definitivo(erro: &str) -> bool {
    let erro = erro.to_lowercase();
    [
        "manually",
        "not allowed",
        "not exist",
        "mismatch",
        "overuse",
        "restricted",
        "incoming only",
        "mitm",
        "could not be verified",
    ]
    .iter()
    .any(|t| erro.contains(t))
}

#[cfg(test)]
mod tests {
    use super::*;

    const SEM_RESPOSTA: &str = "Failed to connect via rendezvous server: Please try later";
    const TENTA: Option<(&str, bool)> = Some((CAIU, true));

    fn s(segundos: u64) -> Duration {
        Duration::from_secs(segundos)
    }

    /// Entrou há 1 minuto e caiu agora.
    fn caida() -> (Volta, Instant) {
        let inicio = Instant::now();
        let mut v = Volta::default();
        v.entrou(inicio);
        let queda = inicio + s(60);
        assert_eq!(v.aviso(CAIU, queda), TENTA);
        (v, queda)
    }

    #[test]
    fn quem_nunca_entrou_ve_o_proprio_erro() {
        assert_eq!(Volta::default().aviso(SEM_RESPOSTA, Instant::now()), None);
    }

    /// Com alguém logado o Windows derruba a ligação, aceita de novo por instantes e cai outra vez (TI Flux, 01/01/2027:
    /// quedas aos 1 e 13 s do comando). O oficial parava em uns 20 s, na primeira tentativa sem resposta.
    #[test]
    fn reinicio_com_alguem_logado_nao_desiste() {
        let (mut v, queda) = caida();
        v.entrou(queda + s(4));
        assert_eq!(v.aviso(CAIU, queda + s(12)), TENTA);
        for (depois, erro) in [
            (20, SEM_RESPOSTA),
            (61, "Failed to connect via relay server: Timeout: Please try later"),
            (120, "Remote desktop is offline"),
            (400, "Failed to resolve"),
            (899, "An existing connection was forcibly closed by the remote host. (os error 10054)"),
        ] {
            assert_eq!(v.aviso(erro, queda + s(depois)), TENTA, "{erro}");
        }
    }

    #[test]
    fn no_fim_do_prazo_mostra_a_desistencia_do_ti_flux() {
        let (mut v, queda) = caida();
        assert_eq!(v.aviso(SEM_RESPOSTA, queda + PRAZO - s(1)), TENTA);
        assert_eq!(v.aviso("Remote desktop is offline", queda + PRAZO), Some((DESISTIU, false)));
        assert_eq!(v.aviso(SEM_RESPOSTA, queda + PRAZO + s(60)), None);
    }

    #[test]
    fn textos_tem_traducao() {
        let pt = include_str!("../lang/pt_BR.rs");
        for (en, br) in [
            ("Connection Error", "Erro de conexão"),
            ("Reconnect", "Reconectar"),
            (CAIU, "Reiniciado pelo parceiro"),
        ] {
            assert!(pt.contains(&format!("(\"{en}\", \"{br}\")")), "{en}");
        }
        // A tela traduz cada pedaço separado por ": " (msgboxContent, em common.dart).
        let br = DESISTIU.split(": ").map(|en| {
            let resto = pt.split(&format!("(\"{en}\", \"")).nth(1).expect(en);
            resto.split('"').next().unwrap()
        });
        assert_eq!(
            br.collect::<Vec<_>>().join(": "),
            "Falha ao conectar através do servidor de relay: Tempo esgotado: Por favor tente mais tarde"
        );
    }

    #[test]
    fn encerrado_ou_recusado_nao_insiste() {
        let (mut v, queda) = caida();
        v.acabou();
        assert_eq!(v.aviso(CAIU, queda + s(1)), None);

        // Encerrado com o acesso aberto, antes de qualquer queda.
        let mut v = Volta::default();
        v.entrou(queda);
        v.acabou();
        assert_eq!(v.aviso("Closed manually by the peer", queda + s(60)), None);
    }

    #[test]
    fn recusa_do_servidor_para_de_vez() {
        for erro in [
            "Closed manually by the peer",
            "Connection not allowed",
            "ID does not exist",
            "Key mismatch",
            "Key overuse",
            "Incoming only mode",
            "WebRTC DTLS fingerprint not bound to peer identity (possible MITM)",
        ] {
            let (mut v, queda) = caida();
            assert_eq!(v.aviso(erro, queda + s(5)), None, "{erro}");
            assert_eq!(v.aviso(SEM_RESPOSTA, queda + s(6)), None, "{erro}");
        }
    }

    #[test]
    fn prazo_renova_so_depois_de_acesso_firme() {
        let (mut v, queda) = caida();
        v.entrou(queda + PRAZO - s(20));
        assert_eq!(v.aviso(CAIU, queda + PRAZO - s(10)), TENTA);
        assert_eq!(v.aviso(SEM_RESPOSTA, queda + PRAZO), Some((DESISTIU, false)));

        let (mut v, queda) = caida();
        v.entrou(queda + s(100));
        assert_eq!(v.aviso(CAIU, queda + s(100) + FIRME), TENTA);
        assert_eq!(v.aviso(SEM_RESPOSTA, queda + PRAZO + s(100)), TENTA);
    }
}
