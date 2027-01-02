import 'package:flutter_hbb/models/infosolut_teclado.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('o que apagar e o que escrever no computador', () {
    for (final (antes, depois, apaga, escreve) in [
      ('', 'a', 0, 'a'),
      ('bol', 'bola', 0, 'a'),
      ('bola', 'bol', 1, ''),
      (' ', '', 1, ''),
      ('a', 'á', 1, 'á'),
      ('voce', 'você ', 1, 'ê '),
      ('muitoo', 'muito', 1, ''),
      ('casa', '', 4, ''),
      ('aa', 'aaa', 0, 'a'),
      ('igual', 'igual', 0, ''),
      ('', 'a\nb', 0, 'a\nb'),
      ('oi 👍🏽', 'oi ', 1, ''),
      ('👨‍👩‍👧', '👨‍👩‍👧x', 0, 'x'),
    ]) {
      final d = diferencaDoTeclado(antes, depois);
      expect((d.apaga, d.escreve), (apaga, escreve), reason: '$antes > $depois');
    }
  });
}
