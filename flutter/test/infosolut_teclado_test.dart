import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_hbb/models/infosolut_teclado.dart';
import 'package:flutter_test/flutter_test.dart';

/// O campo escondido e o computador do outro lado, que só conhece "apaga" e "escreve".
class _Mesa {
  _Mesa([this.computador = '']);
  String computador;
  String digitado = '';
  int guarda = inicioDoTeclado.length;
  late String campo = inicioDoTeclado;

  void muda(String novo) {
    final d = diferencaDoTeclado(
        inicio: inicioDoTeclado,
        guarda: guarda,
        digitado: digitado,
        campo: novo);
    computador = computador.characters.skipLast(d.apaga).string + d.escreve;
    guarda = d.guarda;
    digitado = d.digitado;
    campo = d.repor ? inicioDoTeclado + digitado : novo;
    if (d.repor) guarda = inicioDoTeclado.length;
    expect(campo, inicioDoTeclado.substring(0, guarda) + digitado);
  }

  void digita(String t) => t.characters.forEach((c) => muda(campo + c));
  void apaga() => muda(campo.characters.skipLast(1).string);

  /// Troca o fim do campo, como faz o teclado com acento, correção e sugestão.
  void troca(String antigo, String novo) {
    expect(campo.endsWith(antigo), true);
    muda(campo.substring(0, campo.length - antigo.length) + novo);
  }

  void poeEm(int onde, String t) =>
      muda(campo.substring(0, onde) + t + campo.substring(onde));
}

void main() {
  test('letras, espaço, Enter, número e símbolo', () {
    final m = _Mesa()..digita('a b\nc 11@1');
    expect(m.computador, 'a b\nc 11@1');
  });

  test('acento no lugar da letra', () {
    final m = _Mesa()..digita('a');
    for (final (de, para) in [('a', 'á'), ('á', 'ã'), ('ã', 'ê'), ('ê', 'ç')]) {
      m.troca(de, para);
      expect(m.computador, para);
    }
  });

  test('correção e sugestão de mesmo tamanho, maior e menor', () {
    final m = _Mesa()..digita('ola voce');
    m.troca('voce', 'você ');
    expect(m.computador, 'ola você ');
    m.digita('tbm');
    m.troca('tbm', 'também ');
    expect(m.computador, 'ola você também ');
    m.digita('muitoo');
    m.troca('muitoo', 'muito');
    expect(m.computador, 'ola você também muito');
    m.troca('muito', '');
    expect(m.computador, 'ola você também ');
  });

  test('apaga logo ao abrir, uma letra por vez', () {
    final m = _Mesa('xyz')..apaga();
    expect(m.computador, 'xy');
    m.apaga();
    m.digita('1a');
    expect(m.computador, 'x1a');
  });

  test('segura o apagar: palavra por palavra e além do digitado', () {
    final m = _Mesa('antes ')..digita('casa bola');
    m.troca('bola', '');
    m.troca('casa ', '');
    expect(m.computador, 'antes ');
    for (var i = 0; i < 2000; i++) {
      m.apaga();
    }
    expect(m.computador, '');
    m.digita('ok');
    expect(m.computador, 'ok');
  });

  test('o campo esvaziado de uma vez apaga só o digitado', () {
    final m = _Mesa('antes ')..digita('oi');
    m.muda('');
    expect(m.computador, 'antes ');
    m.digita('ok');
    expect(m.computador, 'antes ok');
  });

  test('emoji é uma letra só', () {
    final m = _Mesa()..digita('a👍🏽');
    m.troca('👍🏽', '👨‍👩‍👧');
    expect(m.computador, 'a👨‍👩‍👧');
    m.apaga();
    expect(m.computador, 'a');
  });

  test('cursor fora do fim: entra a tecla tocada, não a última letra', () {
    for (final escrito in ['oi ', 'oi']) {
      final n = escrito.length;
      final fim = inicioDoTeclado.length + n;
      for (final onde in [0, 1, 500, for (var i = fim - 8; i <= fim; i++) i]) {
        for (final t in ['x', ' ', '1', '\n', 'bom']) {
          final m = _Mesa()..digita(escrito);
          m.poeEm(onde, t);
          final i = onde - inicioDoTeclado.length;
          expect(
              m.computador,
              i < 0 || (i == 0 && t == '\n')
                  ? escrito + t
                  : escrito.substring(0, i) + t + escrito.substring(i),
              reason: 'cursor em $onde, tecla "$t"');
        }
      }
    }
  });

  test('apagar com o cursor dentro do início apaga a última letra', () {
    final m = _Mesa()..digita('oi');
    m.muda(m.campo.replaceRange(700, 701, ''));
    expect(m.computador, 'o');
    m.digita('k');
    expect(m.computador, 'ok');
  });

  test('par de pontuação com o cursor no meio', () {
    final m = _Mesa()..digita('f');
    m.muda('${m.campo}()');
    m.poeEm(m.campo.length - 1, 'a');
    expect(m.computador, 'f(a)');
  });

  test('colar por cima de tudo só acrescenta', () {
    final m = _Mesa('antes ')..muda('texto colado');
    expect(m.computador, 'antes texto colado');
    m.digita('!');
    expect(m.computador, 'antes texto colado!');
  });

  group('campo de verdade, com o teclado movendo o cursor', () {
    late String computador;
    late TecladoDaTela teclado;

    Future<void> abre(WidgetTester tester, [String comeca = '']) async {
      computador = comeca;
      teclado = TecladoDaTela((apaga, escreve) => computador =
          computador.characters.skipLast(apaga).string + escreve);
      await tester.pumpWidget(MaterialApp(
          home: Material(
              child: TextField(
                  controller: teclado.campo,
                  maxLines: null,
                  autocorrect: false,
                  onChanged: teclado.mudou))));
      await tester.showKeyboard(find.byType(TextField));
    }

    /// O que o teclado do celular faz: mexe no texto que ele vê, no cursor dele.
    TextEditingValue poe(TextEditingValue v, String t) => TextEditingValue(
        text: v.text.replaceRange(v.selection.start, v.selection.end, t),
        selection:
            TextSelection.collapsed(offset: v.selection.start + t.length));
    TextEditingValue tira(TextEditingValue v) => TextEditingValue(
        text: v.text.replaceRange(v.selection.start - 1, v.selection.end, ''),
        selection: TextSelection.collapsed(offset: v.selection.start - 1));
    TextEditingValue cursorEm(TextEditingValue v, int i) =>
        v.copyWith(selection: TextSelection.collapsed(offset: i));

    Future<void> manda(WidgetTester tester, TextEditingValue v) async {
      tester.testTextInput.updateEditingValue(v);
      await tester.pump();
      expect(teclado.campo.selection.baseOffset, teclado.campo.text.length);
    }

    Future<void> digita(WidgetTester tester, String t) async {
      for (final c in t.characters) {
        await manda(tester, poe(teclado.campo.value, c));
      }
    }

    Future<void> apaga(WidgetTester tester, int vezes) async {
      for (var i = 0; i < vezes; i++) {
        await manda(tester, tira(teclado.campo.value));
      }
    }

    // O vídeo do defeito: digita, apaga várias vezes, o cursor vai para o começo e a digitação segue.
    for (final ultimo in ['outros ', 'outros']) {
      testWidgets('o vídeo, parando em "$ultimo"', (tester) async {
        await abre(tester, 'faça ');
        await digita(tester, 'outros tes');
        await apaga(tester, 1);
        await digita(tester, ' ');
        await apaga(tester, 1);
        await digita(tester, 'ste');
        await apaga(tester, 'outros teste'.length - ultimo.length);
        expect(computador, 'faça $ultimo');
        await manda(tester, cursorEm(teclado.campo.value, 0));
        await digita(tester, 'de nele outros teste');
        expect(computador, 'faça ${ultimo}de nele outros teste');
      });

      testWidgets('a tecla chega junto com o cursor no começo, "$ultimo"',
          (tester) async {
        await abre(tester);
        await digita(tester, ultimo);
        // Sem esperar o aplicativo devolver o cursor ao fim.
        final noComeco = cursorEm(teclado.campo.value, 0);
        tester.testTextInput.updateEditingValue(noComeco);
        await manda(tester, poe(noComeco, 'd'));
        expect(computador, '${ultimo}d');
        await digita(tester, 'e\n');
        expect(computador, '${ultimo}de\n');
      });
    }

    testWidgets('apagar além do digitado e depois escrever', (tester) async {
      await abre(tester, 'xyz');
      await digita(tester, 'a');
      await apaga(tester, 3);
      await manda(tester, cursorEm(teclado.campo.value, 0));
      await digita(tester, 'ok');
      expect(computador, 'xok');
    });

    testWidgets('a palavra que o teclado ainda monta não repete', (tester) async {
      await abre(tester);
      await digita(tester, 'oi ');
      final v = cursorEm(teclado.campo.value, 0);
      tester.testTextInput.updateEditingValue(v);
      await manda(
          tester,
          poe(v, 'd').copyWith(composing: const TextRange(start: 0, end: 1)));
      final c = teclado.campo.value;
      expect(c.composing.textInside(c.text), 'd');
      await manda(
          tester,
          TextEditingValue(
              text: c.composing.textBefore(c.text) + 'de',
              selection: TextSelection.collapsed(offset: c.text.length + 1),
              composing: TextRange(
                  start: c.composing.start, end: c.composing.end + 1)));
      expect(computador, 'oi de');
    });
  });

  test('só as teclas da tela que mexem no texto ficam com o campo', () {
    KeyEvent e(int fisica, LogicalKeyboardKey logica) => KeyDownEvent(
        physicalKey: PhysicalKeyboardKey(fisica),
        logicalKey: logica,
        timeStamp: Duration.zero);
    TestWidgetsFlutterBinding.ensureInitialized();
    const daTela = 0x1100000043;
    expect(teclaFicaComOCampo(e(daTela, LogicalKeyboardKey.backspace)), true);
    expect(teclaFicaComOCampo(e(daTela, LogicalKeyboardKey.enter)), true);
    expect(teclaFicaComOCampo(e(daTela, LogicalKeyboardKey.keyA)), true);
    expect(teclaFicaComOCampo(e(daTela, LogicalKeyboardKey.arrowLeft)), false);
    expect(
        teclaFicaComOCampo(e(0x0007002a, LogicalKeyboardKey.backspace)), false);
    expect(teclaFicaComOCampo(e(0x00070004, LogicalKeyboardKey.keyA)), false);
  });
}
