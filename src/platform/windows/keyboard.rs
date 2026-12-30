use crate::keyboard::UnicodePacket;
use rdev::{Event, EventType};
use winapi::um::winuser::VK_PACKET;

pub(crate) fn is_unicode_packet(event: &Event) -> bool {
    rdev::is_unicode_packet_enabled() && event.platform_code == VK_PACKET as u32
}

pub(crate) fn handle_unicode_packet(event: &Event, decoder: &mut UnicodePacket) -> bool {
    const ERROR_LOG_INTERVAL: std::time::Duration = std::time::Duration::from_secs(1);
    if !rdev::is_unicode_packet_enabled() {
        return false;
    }
    // Tab/Enter use the current session, which can change before the grab owner.
    // Use the same session snapshot for permissions and sending the packet text.
    #[cfg(feature = "flutter")]
    let Some(session) = crate::flutter::get_cur_session() else {
        *decoder = Default::default();
        return false;
    };
    #[cfg(feature = "flutter")]
    if !*session.server_keyboard_enabled.read().unwrap() || session.lc.read().unwrap().view_only.v {
        *decoder = Default::default();
        return false;
    }
    if matches!(event.event_type, EventType::KeyPress(_)) {
        match decoder.decode(event.position_code) {
            Ok(Some(key_event)) => {
                #[cfg(feature = "flutter")]
                session.send_key_event(&key_event);
                #[cfg(not(feature = "flutter"))]
                crate::keyboard::send_key_event(&key_event);
            }
            Ok(None) => {}
            Err(err) => {
                hbb_common::throttled_log!(ERROR_LOG_INTERVAL, warn, "{err}");
            }
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;
    use base::message_proto::{KeyEvent, KeyboardMode};
    use rdev::Key;

    fn tecla(platform_code: u32, position_code: u32) -> Event {
        Event {
            event_type: EventType::KeyPress(Key::Unknown(platform_code)),
            time: std::time::SystemTime::now(),
            unicode: None,
            platform_code: platform_code as _,
            position_code: position_code as _,
            usb_hid: 0,
            extra_data: 0,
        }
    }

    // Infosolut: a mesma leitura de start_grab_loop, sem nada gravado pelo usuário.
    #[test]
    fn letra_de_outro_acesso_vai_como_texto_e_tecla_fisica_continua_no_mapa() {
        crate::infosolut::aplicar();
        crate::keyboard::client::set_unicode_input_enabled(
            crate::get_local_option(base::config::keys::OPTION_ALLOW_UNICODE_INPUT) == "Y",
        );

        let mut decoder = UnicodePacket::default();
        let mut texto = String::new();
        for unidade in "aA1@ç;/?\"".encode_utf16() {
            let evento = tecla(VK_PACKET as u32, unidade as u32);
            assert!(is_unicode_packet(&evento));
            let enviado = decoder.decode(evento.position_code as u32).unwrap().unwrap();
            assert_eq!(enviado.mode.enum_value_or_default(), KeyboardMode::Legacy);
            texto.push_str(enviado.seq());
        }
        assert_eq!(texto, "aA1@ç;/?\"");

        // A, Tab, Enter, AltGr e a tecla de acento (posição 0x1A no ABNT2): vão pela posição, como antes.
        for (vk, posicao) in [(0x41, 0x1E), (0x09, 0x0F), (0x0D, 0x1C), (0xA5, 0xE038), (0xDB, 0x1A)] {
            let evento = tecla(vk, posicao);
            assert!(!is_unicode_packet(&evento));
            let mut base = KeyEvent::new();
            base.mode = KeyboardMode::Map.into();
            let enviados = crate::keyboard::map_keyboard_mode("windows", &evento, base);
            assert_eq!(enviados.len(), 1);
            assert_eq!(enviados[0].mode.enum_value_or_default(), KeyboardMode::Map);
            assert_eq!(enviados[0].chr(), posicao);
        }
    }
}
