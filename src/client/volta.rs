// Infosolut: a janela que já tinha entrado volta sozinha quando o computador acessado reinicia ou alguém fica sem
// internet. O RustDesk desiste em uns 20 s; só insiste mais quando o reinício é pedido na própria janela.

use std::time::{Duration, Instant};

/// Até quando insistir depois de cada queda. Único lugar do prazo.
pub const PRAZO: Duration = Duration::from_secs(15 * 60);
/// Acesso mais curto que isto não renova o prazo: quem entra e cai sem parar também desiste.
const FIRME: Duration = Duration::from_secs(30);

pub const TEXTO: &str =
    "O computador está reiniciando ou sem internet. Tentando conectar de novo…";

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

    /// Chamar a cada queda ou tentativa que falhou: quanto esperar antes da próxima, ou `None` para mostrar o erro.
    pub fn espera(&mut self, erro: &str, agora: Instant) -> Option<Duration> {
        if definitivo(erro) {
            self.acabou();
        }
        if let Some(entrou) = self.entrou_em.take() {
            if self.caiu_em.is_none() || agora.duration_since(entrou) >= FIRME {
                self.caiu_em = Some(agora);
            }
        }
        // Nunca menos de 1 s: a tentativa anterior precisa terminar, senão o novo pedido é ignorado.
        let segundos = match agora.duration_since(self.caiu_em?) {
            d if d >= PRAZO => return None,
            d if d < Duration::from_secs(30) => 1,
            d if d < Duration::from_secs(2 * 60) => 3,
            d if d < Duration::from_secs(5 * 60) => 5,
            _ => 10,
        };
        Some(Duration::from_secs(segundos))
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

    const CAIU: &str = "Reset by the peer";
    const SEM_RESPOSTA: &str = "Failed to connect via rendezvous server";

    fn s(segundos: u64) -> Duration {
        Duration::from_secs(segundos)
    }

    /// Entrou há 1 minuto e caiu agora.
    fn caida() -> (Volta, Instant) {
        let inicio = Instant::now();
        let mut v = Volta::default();
        v.entrou(inicio);
        let queda = inicio + s(60);
        assert_eq!(v.espera(CAIU, queda), Some(s(1)));
        (v, queda)
    }

    #[test]
    fn quem_nunca_entrou_nao_insiste() {
        assert_eq!(Volta::default().espera(SEM_RESPOSTA, Instant::now()), None);
    }

    #[test]
    fn insiste_enquanto_o_computador_reinicia() {
        let (mut v, queda) = caida();
        // Os erros que hoje param a janela em uns 20 s.
        for erro in [
            SEM_RESPOSTA,
            "Remote desktop is offline",
            "Failed to resolve",
            "Timeout",
            "An existing connection was forcibly closed by the remote host. (os error 10054)",
        ] {
            assert!(v.espera(erro, queda + s(20)).is_some(), "{erro}");
        }
    }

    #[test]
    fn espera_cresce_e_o_prazo_acaba() {
        let (mut v, queda) = caida();
        for (depois, espera) in [(0, 1), (29, 1), (30, 3), (120, 5), (300, 10)] {
            assert_eq!(v.espera(SEM_RESPOSTA, queda + s(depois)), Some(s(espera)));
        }
        assert!(v.espera(SEM_RESPOSTA, queda + PRAZO - s(1)).is_some());
        assert_eq!(v.espera(SEM_RESPOSTA, queda + PRAZO), None);
        assert_eq!(v.espera(SEM_RESPOSTA, queda + PRAZO + s(60)), None);
    }

    #[test]
    fn encerrado_ou_recusado_nao_insiste() {
        let (mut v, queda) = caida();
        v.acabou();
        assert_eq!(v.espera(CAIU, queda + s(1)), None);

        // Encerrado com o acesso aberto, antes de qualquer queda.
        let mut v = Volta::default();
        v.entrou(queda);
        v.acabou();
        assert_eq!(v.espera(CAIU, queda + s(60)), None);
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
            assert_eq!(v.espera(erro, queda + s(5)), None, "{erro}");
            assert_eq!(v.espera(SEM_RESPOSTA, queda + s(6)), None, "{erro}");
        }
    }

    #[test]
    fn prazo_renova_so_depois_de_acesso_firme() {
        // O Windows às vezes aceita por instantes antes de reiniciar: o prazo segue o da primeira queda.
        let (mut v, queda) = caida();
        v.entrou(queda + PRAZO - s(20));
        assert!(v.espera(CAIU, queda + PRAZO - s(10)).is_some());
        assert_eq!(v.espera(SEM_RESPOSTA, queda + PRAZO), None);

        let (mut v, queda) = caida();
        v.entrou(queda + s(100));
        assert_eq!(v.espera(CAIU, queda + s(100) + FIRME), Some(s(1)));
        assert!(v.espera(SEM_RESPOSTA, queda + PRAZO + s(100)).is_some());
    }
}
