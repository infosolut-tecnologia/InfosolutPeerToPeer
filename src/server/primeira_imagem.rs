//! Infosolut: marcos da abertura do acesso no computador acessado, do pedido de entrada à primeira imagem.

use std::{
    sync::OnceLock,
    time::{Duration, Instant},
};

/// Tempo máximo que a janela de quem está conectado espera pela primeira imagem.
const JANELA_ESPERA_IMAGEM: Duration = Duration::from_millis(400);
/// Entrada que ainda não foi aceita (senha errada, aprovação por clique) ou que não é da tela não terá imagem.
const JANELA_ESPERA_ACEITE: Duration = Duration::from_millis(50);

#[derive(Default)]
pub struct PrimeiraImagem {
    pub tela_autorizada: OnceLock<Instant>,
    pub enviada: OnceLock<Instant>,
}

impl PrimeiraImagem {
    /// Abrir a janela de quem está conectado sobe um Flutter inteiro e disputa o processador com a primeira imagem.
    pub fn janela_pode_abrir(&self, espera: Duration) -> bool {
        let limite = match self.tela_autorizada.get() {
            Some(_) => JANELA_ESPERA_IMAGEM,
            None => JANELA_ESPERA_ACEITE,
        };
        self.enviada.get().is_some() || espera >= limite
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const MS: fn(u64) -> Duration = Duration::from_millis;

    #[test]
    fn janela_espera_a_imagem_mas_nunca_deixa_de_abrir() {
        let p = PrimeiraImagem::default();
        p.tela_autorizada.set(Instant::now()).unwrap();
        assert!(!p.janela_pode_abrir(MS(399)));
        assert!(p.janela_pode_abrir(MS(400)));
        p.enviada.set(Instant::now()).unwrap();
        assert!(p.janela_pode_abrir(MS(0)));
    }

    #[test]
    fn sem_tela_autorizada_a_janela_quase_nao_espera() {
        let p = PrimeiraImagem::default();
        assert!(!p.janela_pode_abrir(MS(49)));
        assert!(p.janela_pode_abrir(MS(50)));
    }
}
