//! Infosolut: na abertura do acesso, o codificador da primeira imagem abre em outra linha de execução enquanto a
//! captura abre e a tela é lida. O que não servir é descartado e vale o caminho de sempre.

use hbb_common::log;
use scrap::{
    codec::{Encoder, EncoderApi, EncoderCfg},
    vpxcodec::{VpxEncoder, VpxEncoderConfig, VpxVideoCodecId},
    CodecFormat, Frame, PixelBuffer, TraitCapturer, TraitPixelBuffer,
};
use std::{
    io::ErrorKind::WouldBlock,
    thread::{sleep, spawn, JoinHandle},
    time::{Duration, Instant},
};

pub struct CodificadorAdiantado {
    config: VpxEncoderConfig,
    i444: bool,
    linha: JoinHandle<Option<(VpxEncoder, Instant)>>,
}

impl CodificadorAdiantado {
    /// Só VP8 e VP9: os codificadores de vídeo da placa dependem da captura já aberta, e o AV1 só entra por escolha.
    pub fn abrir(width: usize, height: usize, quality: f32, gravando: bool) -> Option<Self> {
        let codec = match Encoder::negotiated_codec() {
            CodecFormat::VP8 => VpxVideoCodecId::VP8,
            CodecFormat::VP9 => VpxVideoCodecId::VP9,
            _ => return None,
        };
        let config = VpxEncoderConfig {
            width: width as _,
            height: height as _,
            quality,
            codec,
            keyframe_interval: super::video_service::keyframe_interval(gravando),
        };
        let i444 = Encoder::use_i444(&EncoderCfg::VPX(config));
        Some(Self {
            config,
            i444,
            linha: spawn(move || {
                VpxEncoder::new(EncoderCfg::VPX(config), i444)
                    .map_err(|e| log::warn!("Failed to open the encoder early: {e}"))
                    .ok()
                    .map(|encoder| (encoder, Instant::now()))
            }),
        })
    }

    /// Serve só se for igual ao que o caminho de sempre abriria agora.
    pub fn serve(&self, config: &EncoderCfg, i444: bool) -> bool {
        matches!(config, EncoderCfg::VPX(c) if *c == self.config) && self.i444 == i444
    }

    pub fn pronto(&self) -> bool {
        self.linha.is_finished()
    }

    pub fn pegar(self) -> Option<(Encoder, Instant)> {
        let (codec, quando) = self.linha.join().ok()??;
        Some((
            Encoder {
                codec: Box::new(codec),
            },
            quando,
        ))
    }
}

/// Tela lida enquanto o codificador abria. É cópia: a captura reaproveita a memória dela na leitura seguinte.
pub struct TelaAdiantada {
    dados: Vec<u8>,
    width: usize,
    height: usize,
    pub quando: Instant,
}

impl TelaAdiantada {
    /// Lê até sair uma tela ou até o codificador ficar pronto. Erro ou quadro vazio não vira tela: a leitura de sempre
    /// repete e trata. Devolve também quantas leituras vieram vazias.
    pub fn ler(
        c: &mut dyn TraitCapturer,
        espera: Duration,
        pronto: impl Fn() -> bool,
    ) -> (Option<Self>, usize) {
        let mut vazias = 0;
        loop {
            match c.frame(espera) {
                Ok(Frame::PixelBuffer(p)) if !p.data().is_empty() => {
                    let tela = Self {
                        dados: p.data().to_vec(),
                        width: p.width(),
                        height: p.height(),
                        quando: Instant::now(),
                    };
                    return (Some(tela), vazias);
                }
                Err(e) if e.kind() == WouldBlock => vazias += 1,
                _ => return (None, vazias),
            }
            if pronto() {
                return (None, vazias);
            }
            sleep(Duration::from_millis(5));
        }
    }

    pub fn frame(&self) -> Frame<'_> {
        Frame::PixelBuffer(PixelBuffer::with_BGRA(&self.dados, self.width, self.height))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io;

    /// Cada item é uma leitura: `Ok(vec![])` é quadro vazio.
    struct Captura(Vec<io::Result<Vec<u8>>>, Vec<u8>);

    impl TraitCapturer for Captura {
        fn frame<'a>(&'a mut self, _: Duration) -> io::Result<Frame<'a>> {
            self.1 = self.0.remove(0)?;
            Ok(Frame::PixelBuffer(PixelBuffer::with_BGRA(&self.1, 2, 1)))
        }
        fn is_gdi(&self) -> bool {
            false
        }
        fn set_gdi(&mut self) -> bool {
            false
        }
        #[cfg(feature = "vram")]
        fn device(&self) -> scrap::AdapterDevice {
            unreachable!()
        }
        #[cfg(feature = "vram")]
        fn set_output_texture(&mut self, _: bool) {}
    }

    fn ler(leituras: Vec<io::Result<Vec<u8>>>, pronto: bool) -> (Option<TelaAdiantada>, usize) {
        TelaAdiantada::ler(&mut Captura(leituras, vec![]), Duration::ZERO, || pronto)
    }

    #[test]
    fn copia_a_primeira_tela_cheia_e_conta_as_vazias() {
        let tela = vec![1, 2, 3, 4, 5, 6, 7, 8];
        let (lida, vazias) = ler(vec![Err(WouldBlock.into()), Ok(tela.clone())], false);
        let lida = lida.unwrap();
        assert_eq!(vazias, 1);
        match lida.frame() {
            Frame::PixelBuffer(p) => {
                assert_eq!((p.data(), p.width(), p.height()), (&tela[..], 2, 1));
                assert_eq!(p.stride(), vec![8]);
            }
            _ => panic!("texture"),
        }
    }

    /// Com o codificador de verdade: a primeira imagem sai com mais linhas, as seguintes voltam ao de sempre, e tudo
    /// decodifica igual ao que foi mandado. O codificador nasce em outra linha de execução, como na abertura.
    #[test]
    fn trocar_as_linhas_depois_da_primeira_nao_estraga_a_imagem() {
        use base::message_proto::video_frame::Union;
        use scrap::{
            vpxcodec::{VpxDecoder, VpxDecoderConfig},
            EncodeInput, GoogleImage,
        };

        const W: usize = 1920;
        const H: usize = 1080;
        for (primeira, sempre) in [(2, 1), (4, 2)] {
            let config = VpxEncoderConfig {
                width: W as _,
                height: H as _,
                quality: 1.0,
                codec: VpxVideoCodecId::VP9,
                keyframe_interval: None,
            };
            let mut encoder = spawn(move || VpxEncoder::new(EncoderCfg::VPX(config), false))
                .join()
                .unwrap()
                .unwrap();
            encoder.primeira_com(sempre);
            encoder.primeira_com(primeira);
            let mut decoder = VpxDecoder::new(VpxDecoderConfig {
                codec: VpxVideoCodecId::VP9,
            })
            .unwrap();
            let f = encoder.yuvfmt();
            let mut conferidas = 0;
            for n in 0..12usize {
                // Fundo em degradê com uma barra que anda: muda pouco, como uma tela.
                let mut yuv = vec![128u8; f.v + f.stride[2] * H / 2];
                for y in 0..H {
                    for x in 0..W {
                        let barra = y / 40 == n;
                        yuv[y * f.stride[0] + x] = if barra { 220 } else { (40 + x / 16) as u8 };
                    }
                }
                let saida = encoder.encode_to_message(EncodeInput::YUV(&yuv), n as i64 * 33);
                assert_eq!(encoder.linhas(), if n == 0 { primeira } else { sempre });
                let Ok(video) = saida else {
                    assert_ne!(n, 0, "sem a primeira imagem");
                    continue; // o controle de banda pode pular um quadro
                };
                let Some(Union::Vp9s(quadros)) = video.union else {
                    panic!("não é VP9");
                };
                for quadro in quadros.frames.iter() {
                    for imagem in decoder.decode(&quadro.data).unwrap() {
                        assert_eq!((imagem.width(), imagem.height()), (W, H));
                        let (y0, passo) = (imagem.planes()[0], imagem.stride()[0] as usize);
                        let mut erro = 0u64;
                        for y in 0..H {
                            let lida = unsafe { std::slice::from_raw_parts(y0.add(y * passo), W) };
                            let certa = &yuv[y * f.stride[0]..][..W];
                            erro += lida
                                .iter()
                                .zip(certa)
                                .map(|(a, b)| a.abs_diff(*b) as u64)
                                .sum::<u64>();
                        }
                        assert!(erro / ((W * H) as u64) < 8, "imagem {n} estragada");
                        conferidas += 1;
                    }
                }
            }
            assert!(conferidas >= 6, "só {conferidas} imagens");
        }
    }

    #[test]
    fn so_4_processadores_com_memoria_livre_ganham_2_linhas() {
        use scrap::codec::linhas_da_primeira_imagem as linhas;
        assert_eq!(linhas(4, 512, 1), 2);
        assert_eq!(linhas(3, 8192, 1), 1);
        assert_eq!(linhas(4, 511, 1), 1);
        assert_eq!(linhas(16, 8192, 4), 4);
    }

    #[test]
    fn erro_quadro_vazio_ou_codificador_pronto_voltam_ao_caminho_de_sempre() {
        let erro = || io::Error::from(io::ErrorKind::ConnectionReset);
        assert!(ler(vec![Err(erro())], false).0.is_none());
        assert!(ler(vec![Ok(vec![])], false).0.is_none());
        let (lida, vazias) = ler(vec![Err(WouldBlock.into())], true);
        assert!(lida.is_none());
        assert_eq!(vazias, 1);
    }
}
