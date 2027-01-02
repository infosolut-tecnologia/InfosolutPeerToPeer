package br.com.infosolut.tecladodeteste;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.inputmethodservice.InputMethodService;
import android.util.Log;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.ExtractedText;
import android.view.inputmethod.ExtractedTextRequest;
import android.view.inputmethod.InputConnection;
import android.widget.TextView;

/**
 * Teclado só do roteiro de teste (nunca vai no aplicativo). Faz, na ordem e no ritmo pedidos, as chamadas que um
 * teclado de celular pode fazer, para cobrir teclados que o Android virtual não tem, como o da Samsung.
 *
 * Passos separados por "|":
 *   t:abc   letra por letra numa palavra em montagem; o espaço e o sinal fecham a palavra
 *   c:abc   letra por letra, sem montar palavra
 *   s:-3    desliza na barra de espaço andando com o cursor (setSelection)
 *   d:-3    desliza mandando setas
 *   f       fecha a palavra em montagem        r   volta a montar a palavra onde está o cursor
 *   b:2     apaga com deleteSurroundingText    k:2 apaga com a tecla
 *   e       Enter                              u:x troca a palavra em montagem por x (correção automática)
 *   g:oi    sem ouvir que o cursor voltou ao fim, volta a montar a palavra antiga onde acha que está
 *   a       apaga a última letra da palavra em montagem
 *   z:abc   a cada letra apaga a palavra já enviada e envia ela inteira de novo
 *   m:abc   a cada letra volta a montar a palavra já enviada, no lugar onde o teclado acha que o cursor está
 *   q       segundo espaço vira ". " apagando o primeiro        Q   o mesmo, remontando o primeiro
 *   p:60    pausa entre as chamadas, em ms     w:500 espera
 */
public class Teclado extends InputMethodService {
    private String montando = "";
    private int noMeio; // onde o cursor está dentro da palavra em montagem
    private volatile int cursor; // o que o aplicativo avisou por último
    private int achaQueEsta = -1; // depois de deslizar, o teclado teimoso não ouve o aviso do aplicativo
    private int pausa = 60;

    @Override
    public void onCreate() {
        super.onCreate();
        BroadcastReceiver ouve = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) {
                final String passos = i.getStringExtra("passos");
                new Thread(() -> faz(passos)).start();
            }
        };
        registerReceiver(ouve, new IntentFilter("br.com.infosolut.tecladodeteste.FAZ"), Context.RECEIVER_EXPORTED);
    }

    @Override
    public View onCreateInputView() {
        TextView v = new TextView(this);
        v.setText("teclado de teste");
        v.setLayoutParams(new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 600));
        v.setMinHeight(600);
        v.setBackgroundColor(0xFFDDDDDD);
        return v;
    }

    @Override
    public boolean onEvaluateFullscreenMode() {
        return false;
    }

    @Override
    public void onStartInput(EditorInfo e, boolean reinicio) {
        super.onStartInput(e, reinicio);
        cursor = e.initialSelEnd;
        achaQueEsta = -1;
        montando = "";
        noMeio = 0;
    }

    @Override
    public void onUpdateSelection(int a, int b, int s, int f, int ci, int cf) {
        super.onUpdateSelection(a, b, s, f, ci, cf);
        cursor = f;
    }

    private void dorme(int ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    private void tecla(InputConnection ic, int codigo) {
        long t = android.os.SystemClock.uptimeMillis();
        for (int acao : new int[] {KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP}) {
            ic.sendKeyEvent(new KeyEvent(t, t, acao, codigo, 0, 0, -1, 0,
                    KeyEvent.FLAG_SOFT_KEYBOARD | KeyEvent.FLAG_KEEP_TOUCH_MODE));
        }
    }

    private void fecha(InputConnection ic) {
        ic.finishComposingText();
        montando = "";
        noMeio = 0;
    }

    private void letra(InputConnection ic, char c) {
        if (!Character.isLetter(c)) {
            if (montando.isEmpty() || noMeio < montando.length()) {
                fecha(ic);
                ic.commitText(String.valueOf(c), 1);
            } else {
                ic.commitText(montando + c, 1);
                montando = "";
                noMeio = 0;
            }
            return;
        }
        montando = montando.substring(0, noMeio) + c + montando.substring(noMeio);
        noMeio++;
        ic.setComposingText(montando, 1);
    }

    /** Como os teclados fazem ao parar o cursor dentro de uma palavra: ela volta a ser montada. */
    private void remonta(InputConnection ic) {
        String antes = String.valueOf(ic.getTextBeforeCursor(50, 0));
        String depois = String.valueOf(ic.getTextAfterCursor(50, 0));
        ExtractedText e = ic.getExtractedText(new ExtractedTextRequest(), 0);
        int i = antes.length();
        while (i > 0 && Character.isLetterOrDigit(antes.charAt(i - 1))) i--;
        int f = 0;
        while (f < depois.length() && Character.isLetterOrDigit(depois.charAt(f))) f++;
        montando = antes.substring(i) + depois.substring(0, f);
        noMeio = antes.length() - i;
        Log.i("TecladoDeTeste", "remonta " + montando.length() + " letras, cursor em " + noMeio);
        if (montando.isEmpty() || e == null) return;
        int onde = e.startOffset + e.selectionEnd;
        ic.setComposingRegion(onde - noMeio, onde - noMeio + montando.length());
    }

    private void faz(String passos) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) {
            Log.i("TecladoDeTeste", "sem campo");
            return;
        }
        for (String p : passos.split("\\|")) {
            String valor = p.length() > 2 ? p.substring(2) : "";
            switch (p.charAt(0)) {
                case 't':
                    for (char c : valor.toCharArray()) {
                        letra(ic, c);
                        dorme(pausa);
                    }
                    break;
                case 'c':
                    for (char c : valor.toCharArray()) {
                        ic.commitText(String.valueOf(c), 1);
                        dorme(pausa);
                    }
                    break;
                case 's': {
                    int n = Integer.parseInt(valor);
                    int onde = cursor;
                    for (int i = 0; i < Math.abs(n); i++) {
                        onde = Math.max(0, onde + Integer.signum(n));
                        ic.setSelection(onde, onde);
                        dorme(pausa);
                    }
                    achaQueEsta = onde;
                    break;
                }
                case 'z':
                case 'm': {
                    String inteira = "";
                    int onde = achaQueEsta >= 0 ? achaQueEsta : cursor;
                    for (char c : valor.toCharArray()) {
                        ic.beginBatchEdit();
                        if (!Character.isLetter(c)) {
                            inteira = "";
                            ic.commitText(String.valueOf(c), 1);
                        } else {
                            if (!inteira.isEmpty() && p.charAt(0) == 'z') ic.deleteSurroundingText(inteira.length(), 0);
                            if (!inteira.isEmpty() && p.charAt(0) == 'm') ic.setComposingRegion(onde - inteira.length(), onde);
                            inteira += c;
                            ic.commitText(inteira, 1);
                        }
                        ic.endBatchEdit();
                        onde++;
                        dorme(pausa);
                    }
                    if (achaQueEsta >= 0) achaQueEsta = onde;
                    break;
                }
                case 'g':
                    ic.setComposingRegion(achaQueEsta - valor.length(), achaQueEsta);
                    montando = valor;
                    noMeio = valor.length();
                    break;
                case 'a':
                    montando = montando.substring(0, --noMeio);
                    ic.setComposingText(montando, 1);
                    dorme(pausa);
                    break;
                case 'q':
                    ic.beginBatchEdit();
                    ic.deleteSurroundingText(1, 0);
                    ic.commitText(". ", 1);
                    ic.endBatchEdit();
                    break;
                case 'Q':
                    ic.setComposingRegion(cursor - 1, cursor);
                    ic.setComposingText(". ", 1);
                    ic.finishComposingText();
                    break;
                case 'd': {
                    int n = Integer.parseInt(valor);
                    for (int i = 0; i < Math.abs(n); i++) {
                        tecla(ic, n < 0 ? KeyEvent.KEYCODE_DPAD_LEFT : KeyEvent.KEYCODE_DPAD_RIGHT);
                        dorme(pausa);
                    }
                    break;
                }
                case 'f':
                    fecha(ic);
                    break;
                case 'r':
                    remonta(ic);
                    break;
                case 'b':
                    for (int i = Integer.parseInt(valor); i > 0; i--) {
                        ic.deleteSurroundingText(1, 0);
                        dorme(pausa);
                    }
                    break;
                case 'k':
                    for (int i = Integer.parseInt(valor); i > 0; i--) {
                        tecla(ic, KeyEvent.KEYCODE_DEL);
                        dorme(pausa);
                    }
                    break;
                case 'e':
                    tecla(ic, KeyEvent.KEYCODE_ENTER);
                    break;
                case 'u':
                    ic.commitText(valor, 1);
                    montando = "";
                    noMeio = 0;
                    break;
                case 'p':
                    pausa = Integer.parseInt(valor);
                    break;
                case 'w':
                    dorme(Integer.parseInt(valor));
                    break;
                default:
                    Log.i("TecladoDeTeste", "passo desconhecido");
            }
        }
        Log.i("TecladoDeTeste", "terminou");
    }
}
