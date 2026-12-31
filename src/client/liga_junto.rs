// Infosolut: a ligação direta e a pelo servidor de passagem (relay) juntas, e fica a que ligar primeiro. O RustDesk
// só pede a passagem depois que a direta esgota o prazo: 1 s parado em toda ligação para fora da rede (medido em 30/12/2026).

use hbb_common::{
    anyhow::anyhow,
    futures::future::{select, Either},
    tokio::time::{sleep, Duration},
    ResultType,
};
use std::{future::Future, pin::pin};

/// Quanto a direta corre sozinha antes de pedirmos a passagem. Na mesma rede ela liga em 1 a 25 ms; com folga, a
/// passagem nem é pedida. Para fora, 20 ms (decisão do Erick, 31/12/2026): a tela abre cerca de 30 ms antes, e quase
/// todo acesso vai pelo nosso servidor. Com ele fora do ar, a direta continua valendo.
pub fn dianteira(is_local: bool) -> Duration {
    Duration::from_millis(if is_local { 300 } else { 20 })
}

/// Devolve o resultado da direta e, se a passagem foi usada, o dela. Direta `Ok` = passagem abandonada; direta `Err` =
/// vale o resultado da passagem. Quem perde é largado antes de se identificar ao outro lado, que por isso não abre
/// sessão, não pede autorização e não avisa a Central (`identity_handshake`, em server.rs).
pub async fn direta_ou_passagem<D, P>(
    direta: impl Future<Output = ResultType<D>>,
    dianteira: Duration,
    passagem: impl Future<Output = ResultType<P>>,
) -> (ResultType<D>, Option<ResultType<P>>) {
    let passagem = async {
        sleep(dianteira).await;
        passagem.await
    };
    // `select` olha a direta primeiro: empate fica com ela.
    match select(pin!(direta), pin!(passagem)).await {
        Either::Left((Ok(d), _)) => (Ok(d), None),
        Either::Left((Err(e), passagem)) => (Err(e), Some(passagem.await)),
        Either::Right((Ok(p), _)) => (Err(anyhow!("relay connected first")), Some(Ok(p))),
        Either::Right((Err(e), direta)) => match direta.await {
            Ok(d) => (Ok(d), None),
            Err(d) => (Err(d), Some(Err(e))),
        },
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use hbb_common::tokio;
    use std::sync::atomic::{AtomicBool, Ordering::SeqCst};
    use std::time::Instant;

    async fn em<T>(ms: u64, r: ResultType<T>) -> ResultType<T> {
        sleep(Duration::from_millis(ms)).await;
        r
    }
    fn erro<T>(t: &'static str) -> ResultType<T> {
        Err(anyhow!(t))
    }
    const FORA: Duration = Duration::from_millis(20);

    // O caso do SRV-HOST2: a direta gasta 1 s para desistir e a passagem liga em 15 ms.
    #[tokio::test]
    async fn passagem_nao_espera_a_direta_desistir() {
        let t = Instant::now();
        let (d, p) = direta_ou_passagem(em(1000, erro::<()>("prazo")), FORA, em(15, Ok("passagem"))).await;
        assert!(d.is_err());
        assert_eq!(p.unwrap().unwrap(), "passagem");
        assert!(t.elapsed() < Duration::from_millis(500), "{:?}", t.elapsed());
    }

    // Na rede: a direta liga dentro da dianteira e a passagem nem chega a ser pedida.
    #[tokio::test]
    async fn direta_rapida_nem_pede_a_passagem() {
        let pediu = AtomicBool::new(false);
        let passagem = async {
            pediu.store(true, SeqCst);
            Ok(())
        };
        let (d, p) = direta_ou_passagem(em(5, Ok("direta")), dianteira(true), passagem).await;
        assert_eq!(d.unwrap(), "direta");
        assert!(p.is_none() && !pediu.load(SeqCst));
    }

    // A direta liga com a passagem já pedida: fica a direta e a passagem é largada, sem segunda ligação.
    #[tokio::test]
    async fn direta_ganha_da_passagem_em_andamento() {
        let passou = AtomicBool::new(false);
        let passagem = async {
            sleep(Duration::from_millis(400)).await;
            passou.store(true, SeqCst);
            Ok(())
        };
        let (d, p) = direta_ou_passagem(em(150, Ok("direta")), FORA, passagem).await;
        assert_eq!(d.unwrap(), "direta");
        assert!(p.is_none());
        sleep(Duration::from_millis(500)).await;
        assert!(!passou.load(SeqCst), "a passagem largada continuou");
    }

    #[tokio::test]
    async fn direta_que_falha_logo_usa_a_passagem() {
        let (d, p) = direta_ou_passagem(em(5, erro::<()>("recusada")), FORA, em(5, Ok("passagem"))).await;
        assert!(d.is_err());
        assert_eq!(p.unwrap().unwrap(), "passagem");
    }

    // Servidor de passagem fora do ar não derruba uma direta que ainda vai ligar.
    #[tokio::test]
    async fn passagem_recusada_espera_a_direta() {
        let (d, p) = direta_ou_passagem(em(300, Ok("direta")), FORA, em(5, erro::<()>("recusada"))).await;
        assert_eq!(d.unwrap(), "direta");
        assert!(p.is_none());
    }

    // As duas falham: o técnico vê o motivo da passagem, como antes.
    #[tokio::test]
    async fn as_duas_falham_mostra_o_erro_da_passagem() {
        let (d, p) = direta_ou_passagem(em(100, erro::<()>("prazo")), FORA, em(5, erro::<()>("sem licença"))).await;
        assert!(d.is_err());
        assert_eq!(p.unwrap().unwrap_err().to_string(), "sem licença");
    }
}
