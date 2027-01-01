import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:flutter_hbb/common.dart';
import 'package:flutter_hbb/desktop/pages/server_page.dart';
import 'package:flutter_hbb/generated_bridge.dart';
import 'package:flutter_hbb/models/platform_model.dart';
import 'package:flutter_hbb/models/server_model.dart';
import 'package:flutter_test/flutter_test.dart';

class _Binding extends Fake implements RustdeskImpl {
  @override
  String translate(
          {required String name, required String locale, dynamic hint}) =>
      name;

  @override
  String mainGetBuildinOption({required String key, dynamic hint}) => '';

  @override
  String mainGetLocalOption({required String key, dynamic hint}) => '';

  @override
  String getLocalFlutterOption({required String k, dynamic hint}) => '';

  @override
  String mainGetAppNameSync({dynamic hint}) => 'InfosolutPeerToPeer';

  @override
  String mainGetPeerOptionSync(
          {required String id, required String key, dynamic hint}) =>
      '';

  @override
  String mainGetPeerSync({required String id, dynamic hint}) => '{}';

  @override
  bool isIncomingOnly({dynamic hint}) => false;

  @override
  bool isOutgoingOnly({dynamic hint}) => false;

  @override
  bool isDisableAb({dynamic hint}) => false;

  @override
  bool isDisableAccount({dynamic hint}) => false;

  @override
  bool isDisableGroupPanel({dynamic hint}) => false;
}

/// O mesmo aviso que o Rust manda à janela de quem está conectado (Client em src/ui_cm_interface.rs).
void entra(int id, {required bool autorizado, bool arquivos = false}) =>
    gFFI.serverModel.addConnection({
      'client': jsonEncode({
        'id': id,
        'authorized': autorizado,
        'disconnected': false,
        'is_file_transfer': arquivos,
        'is_view_camera': false,
        'is_terminal': false,
        'port_forward': '',
        'name': 'nome$id',
        'avatar': '',
        'peer_id': 'peer$id',
        'keyboard': true,
        'clipboard': true,
        'audio': true,
        'file': true,
        'restart': true,
        'recording': true,
        'block_input': true,
        'privacy_mode': false,
        'from_switch': false,
        'in_voice_call': false,
        'incoming_voice_call': false,
      })
    });

void sai(int id, {bool fecha = true}) =>
    gFFI.serverModel.onClientRemove({'id': '$id', 'close': '$fecha'});

void trocaAba(int id) => gFFI.serverModel.tabController.onSelected!('$id');

void main() {
  final messenger =
      TestWidgetsFlutterBinding.ensureInitialized().defaultBinaryMessenger;
  String? titulo;
  Future<String?> tituloAgora() async {
    await Future<void>.delayed(Duration.zero);
    return titulo;
  }

  setUp(() async {
    isTest = true;
    desktopType = DesktopType.cm;
    platformFFI.setBindingForTesting(_Binding());
    titulo = null;
    messenger.setMockMethodCallHandler(const MethodChannel('window_manager'),
        (call) async {
      if (call.method == 'setTitle') titulo = call.arguments['title'];
      return null;
    });
    await initGlobalFFI();
    gFFI.serverModel.hideCm = true; // sem mexer na janela
    ConnectionManagerState(); // liga a troca de aba, como na janela de verdade
  });

  test('senha errada não muda o título; acertar na mesma conexão muda', () async {
    entra(1, autorizado: false);
    expect(await tituloAgora(), 'InfosolutPeerToPeer - Connection Manager');
    trocaAba(1);
    expect(await tituloAgora(), 'InfosolutPeerToPeer - Connection Manager');
    entra(1, autorizado: true);
    expect(await tituloAgora(), kTituloAcessoAtivo);
  });

  test('recusado sai sem o título ter mudado', () async {
    entra(1, autorizado: false);
    trocaAba(1);
    sai(1);
    expect(await tituloAgora(), 'InfosolutPeerToPeer - Connection Manager');
  });

  for (final arquivos in [false, true]) {
    test('dois autorizados: sai um, continua; sai o último, volta (arquivos: $arquivos)',
        () async {
      entra(1, autorizado: true, arquivos: arquivos);
      trocaAba(1);
      expect(await tituloAgora(), kTituloAcessoAtivo);
      entra(2, autorizado: true, arquivos: arquivos);
      trocaAba(2);
      expect(await tituloAgora(), kTituloAcessoAtivo);
      sai(1);
      expect(await tituloAgora(), kTituloAcessoAtivo);
      sai(2);
      expect(await tituloAgora(), 'InfosolutPeerToPeer - Connection Manager');
    });
  }

  test('desconectado que fica na lista não segura o título', () async {
    entra(1, autorizado: true);
    trocaAba(1);
    sai(1, fecha: false);
    expect(gFFI.serverModel.clients.length, 1);
    expect(await tituloAgora(), 'InfosolutPeerToPeer - Connection Manager');
  });

  test('autorizado sai e fica só um pedido sem autorização: volta', () async {
    entra(1, autorizado: true);
    entra(2, autorizado: false);
    trocaAba(2);
    expect(await tituloAgora(), kTituloAcessoAtivo);
    sai(1);
    expect(await tituloAgora(), 'InfosolutPeerToPeer - Connection Manager');
  });

  test('fora da janela de quem está conectado o título não é tocado', () async {
    desktopType = DesktopType.main;
    entra(1, autorizado: true);
    expect(await tituloAgora(), isNull);
  });
}
