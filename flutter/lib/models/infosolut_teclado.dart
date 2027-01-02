import 'dart:math';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

// Infosolut: teclado da tela do Android no acesso remoto. O que chega no
// computador tem de ser igual ao que está no campo escondido. Ideias de
// rustdesk/rustdesk#17630 (diferença de verdade, por letra inteira) e
// rustdesk/rustdesk#14495 (o campo trata apagar e Enter do teclado da tela).

/// Texto que fica antes do que a pessoa digita, para o apagar funcionar sempre.
/// Só linhas vazias: o teclado da Samsung tomava o "1111..." do RustDesk por uma
/// palavra, mostrava nas sugestões e levava o cursor para o começo dela.
final inicioDoTeclado = '\n' * 1024;

/// O que mandar ao computador quando o campo muda.
/// [guarda]: quanto do [inicio] ainda estava no campo; [digitado]: o resto dele.
/// `repor` pede para o campo voltar a ser [inicio] + `digitado`, com o cursor no fim.
({int apaga, String escreve, int guarda, String digitado, bool repor})
    diferencaDoTeclado({
  required String inicio,
  required int guarda,
  required String digitado,
  required String campo,
}) {
  final antes = inicio.substring(0, guarda);
  var g = 0;
  while (g < guarda && g < campo.length && campo[g] == inicio[g]) {
    g++;
  }

  if (g < campo.length && g < guarda) {
    // O cursor estava no meio do início, e no computador ele está no fim.
    final cresceu = campo.length - guarda - digitado.length;
    if (cresceu > 0 && campo.endsWith(antes.substring(g) + digitado)) {
      final novo = campo.substring(g, g + cresceu);
      return (
        apaga: 0,
        escreve: novo,
        guarda: inicio.length,
        digitado: digitado + novo,
        repor: true
      );
    }
    if (cresceu < 0 && (antes + digitado).endsWith(campo.substring(g))) {
      return (
        apaga: 1,
        escreve: '',
        guarda: inicio.length,
        digitado: digitado.characters.skipLast(1).string,
        repor: true
      );
    }
  }

  // Colou por cima de tudo (painel de copiar e colar): só entra o texto novo.
  if (g == 0 && campo.isNotEmpty && guarda > 0) {
    return (
      apaga: 0,
      escreve: campo,
      guarda: inicio.length,
      digitado: campo,
      repor: true
    );
  }

  final novo = campo.substring(g);
  final linhas = novo.length - digitado.length;
  if (digitado.isNotEmpty && linhas > 0 && novo == '\n' * linhas + digitado) {
    // Enter com o cursor fora do fim: no início só há linhas, e não dá para ver onde entrou.
    return (
      apaga: 0,
      escreve: '\n' * linhas,
      guarda: inicio.length,
      digitado: digitado + '\n' * linhas,
      repor: true
    );
  }
  final a = digitado.characters.toList();
  final b = novo.characters.toList();
  var igual = 0;
  while (igual < a.length && igual < b.length && a[igual] == b[igual]) {
    igual++;
  }
  return (
    // Sem nada digitado, o que sumiu foi do início: um apagar no computador.
    apaga: g < guarda ? max(1, a.length - igual) : a.length - igual,
    escreve: b.skip(igual).join(),
    guarda: g,
    digitado: novo,
    repor: g < inicio.length ~/ 2 || (g < guarda && novo.isNotEmpty),
  );
}

/// O campo escondido que recebe o teclado da tela.
class TecladoDaTela {
  TecladoDaTela(this.manda) {
    campo.addListener(_cursorNoFim);
    comeca();
  }

  /// Quantas letras apagar no computador e o que escrever depois.
  final void Function(int apaga, String escreve) manda;
  final campo = TextEditingController();
  int _guarda = 0;
  String _digitado = '';

  void comeca() {
    _digitado = '';
    _repoe();
  }

  void mudou(String texto) {
    final d = diferencaDoTeclado(
        inicio: inicioDoTeclado,
        guarda: _guarda,
        digitado: _digitado,
        campo: texto);
    _guarda = d.guarda;
    _digitado = d.digitado;
    manda(d.apaga, d.escreve);
    if (d.repor) {
      _repoe();
    } else {
      _cursorNoFim();
    }
  }

  /// O teclado pode andar com o cursor deste campo (dedo na barra de espaço,
  /// defeito da Samsung) sem a pessoa ver; no computador ele está no fim, e é no
  /// fim que a próxima letra entra. Trecho selecionado fica: há teclado que apaga assim.
  void _cursorNoFim() {
    // Texto novo que `mudou` ainda não viu: mexer no cursor agora faria o Flutter
    // soltar a palavra que o teclado está montando.
    if (campo.text != inicioDoTeclado.substring(0, _guarda) + _digitado) return;
    final s = campo.selection;
    final fim = campo.text.length;
    if (s.isValid && s.isCollapsed && s.baseOffset != fim) {
      campo.value = campo.value
          .copyWith(selection: TextSelection.collapsed(offset: fim));
    }
  }

  void _repoe() {
    final v = campo.value;
    final texto = inicioDoTeclado + _digitado;
    final palavra = v.isComposingRangeValid ? v.composing.textInside(v.text) : '';
    _guarda = inicioDoTeclado.length;
    campo.value = TextEditingValue(
      text: texto,
      selection: TextSelection.collapsed(offset: texto.length),
      // A palavra que o teclado ainda monta continua sendo dele.
      composing: palavra.isNotEmpty && _digitado.endsWith(palavra)
          ? TextRange(start: texto.length - palavra.length, end: texto.length)
          : TextRange.empty,
    );
  }
}

/// Tecla do teclado da tela que mexe no texto: vem sem código físico
/// (flutter/flutter#157771) e quem trata é o campo. Setas, Esc e atalhos não.
bool teclaFicaComOCampo(KeyEvent e) {
  final h = HardwareKeyboard.instance;
  if ((e.physicalKey.usbHidUsage >> 20) == 0 ||
      h.isControlPressed ||
      h.isAltPressed ||
      h.isMetaPressed) {
    return false;
  }
  final k = e.logicalKey;
  return k == LogicalKeyboardKey.backspace ||
      k == LogicalKeyboardKey.enter ||
      k == LogicalKeyboardKey.numpadEnter ||
      (k.keyId & LogicalKeyboardKey.planeMask) ==
          LogicalKeyboardKey.unicodePlane;
}
