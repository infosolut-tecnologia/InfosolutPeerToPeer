import 'package:flutter/widgets.dart';

/// Infosolut: teclado da tela do Android no acesso remoto (TecladoRemoto.kt).
/// Do fim do texto como estava e como ficou, quantas letras apagar no
/// computador e o que escrever depois. Conta letra inteira: um emoji é uma.
({int apaga, String escreve}) diferencaDoTeclado(String antes, String depois) {
  final a = antes.characters.toList();
  final b = depois.characters.toList();
  var igual = 0;
  while (igual < a.length && igual < b.length && a[igual] == b[igual]) {
    igual++;
  }
  return (apaga: a.length - igual, escreve: b.skip(igual).join());
}
