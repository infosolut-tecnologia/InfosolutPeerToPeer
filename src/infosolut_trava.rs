// Infosolut: quando fechar uma conexão trava a sessão do Windows. Sem dependências, para o teste rodar sozinho:
// rustc --edition 2021 --test src/infosolut_trava.rs

/// Conexão autorizada aberta neste computador.
pub struct Aberta<'a, S> {
    pub id: i32,
    /// Acesso à tela que não está fechando. Arquivos, terminal, câmera e túnel (RDP) não contam.
    pub tela: bool,
    pub sessao: &'a S,
}

/// Só a última tela aberta trava: o primeiro técnico a sair não derruba o outro. A conexão antiga da mesma sessão, que
/// ficou para trás numa reconexão (número menor), não segura a trava da que tomou o lugar dela.
pub fn ultima_tela<'a, S: PartialEq + 'a>(eu: i32, sessao: &S, mut abertas: impl Iterator<Item = Aberta<'a, S>>) -> bool {
    !abertas.any(|c| c.id != eu && c.tela && (c.sessao != sessao || c.id > eu))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn trava(eu: i32, abertas: &[(i32, bool, &'static str)]) -> bool {
        let minha = abertas.iter().find(|c| c.0 == eu).unwrap().2;
        ultima_tela(eu, &minha, abertas.iter().map(|(id, tela, s)| Aberta { id: *id, tela: *tela, sessao: s }))
    }

    #[test]
    fn so_a_ultima_tela_trava() {
        assert!(trava(1, &[(1, true, "ana")]));
        // Dois técnicos: quem sai primeiro, seja qual for, não trava o outro.
        assert!(!trava(1, &[(1, true, "ana"), (2, true, "bia")]));
        assert!(!trava(2, &[(1, true, "ana"), (2, true, "bia")]));
        // Os dois caem juntos: quem já está fechando deixa de contar, então o segundo trava.
        assert!(trava(2, &[(1, false, "ana"), (2, true, "bia")]));
        // Transferência de arquivos, terminal ou túnel do outro não segura a trava.
        assert!(trava(1, &[(1, true, "ana"), (2, false, "bia")]));
    }

    #[test]
    fn reconexao() {
        // A antiga cai sozinha depois de a nova assumir: não trava. A nova fecha com a antiga ainda pendurada: trava.
        assert!(!trava(1, &[(1, true, "ana"), (2, true, "ana")]));
        assert!(trava(2, &[(1, true, "ana"), (2, true, "ana")]));
    }
}
