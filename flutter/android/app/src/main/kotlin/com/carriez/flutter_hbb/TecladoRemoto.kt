package com.carriez.flutter_hbb

import android.content.ClipboardManager
import android.content.Context
import android.os.Bundle
import android.text.Editable
import android.text.InputType
import android.text.Selection
import android.text.SpannableStringBuilder
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.BaseInputConnection
import android.view.inputmethod.CorrectionInfo
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.ExtractedText
import android.view.inputmethod.ExtractedTextRequest
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputMethodManager
import android.view.inputmethod.TextAttribute
import java.text.BreakIterator

/**
 * Infosolut: recebe o teclado da tela no acesso remoto, no lugar de um campo de texto.
 *
 * O texto fica no computador, e lá o cursor está sempre depois da última letra. Com um campo de verdade, deslizar o dedo
 * na barra de espaço andava com um cursor que a pessoa não vê (ou mandava setas ao computador), e o que se digitava
 * depois caía no lugar errado. Aqui o teclado só enxerga a palavra que está montando, não há para onde andar, e cada
 * chamada dele é resolvida na hora, na ordem, sem ida e volta ao Flutter.
 *
 * [manda] recebe o fim do texto como estava e como ficou. Nada disso pode ir para registro: pode ser senha.
 */
class TecladoRemoto(
    context: Context,
    private val flutter: View,
    private val manda: (antes: String, depois: String) -> Unit
) : View(context) {
    private val imm = context.getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager

    /** O que já foi para o computador desde que o teclado abriu. */
    private val tudo = StringBuilder()

    /** A palavra que o teclado ainda monta, dentro de [tudo]. */
    private var monta: IntRange? = null
    private var lote = 0

    /** Onde o teclado acha que o cursor está, se ele andou e ainda não ouviu que aqui o cursor não sai do fim. */
    private var achaQueEsta = 0
    private var atual: Ligacao? = null

    init {
        isFocusable = true
        isFocusableInTouchMode = true
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
    }

    fun abre() {
        tudo.setLength(0)
        monta = null
        requestFocus()
        imm.restartInput(this)
        // A janela acabou de voltar a aceitar teclado, e o primeiro pedido pode chegar cedo demais.
        if (!imm.showSoftInput(this, 0)) postDelayed({ imm.showSoftInput(this, 0) }, 150)
    }

    fun fecha() {
        if (!isFocused) return
        imm.hideSoftInputFromWindow(windowToken, 0)
        flutter.requestFocus()
    }

    override fun onCheckIsTextEditor() = true

    override fun onCreateInputConnection(out: EditorInfo): InputConnection {
        // Não desligar sugestão nem correção: em alguns celulares isso abre o teclado de senha.
        out.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
        // O que se digita aqui pode ser a senha do Windows: o teclado não aprende.
        out.imeOptions = EditorInfo.IME_ACTION_NONE or EditorInfo.IME_FLAG_NO_ENTER_ACTION or
            EditorInfo.IME_FLAG_NO_FULLSCREEN or EditorInfo.IME_FLAG_NO_EXTRACT_UI or
            EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
        monta = null
        lote = 0
        achaQueEsta = tudo.length
        out.initialSelStart = tudo.length
        out.initialSelEnd = tudo.length
        return Ligacao().also { atual = it }
    }

    /** Teclado físico: o apagar segue o caminho das letras, para não passar na frente delas; o resto é do Flutter. */
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.keyCode == KeyEvent.KEYCODE_DEL && !comAtalho(event)) {
            if (event.action == KeyEvent.ACTION_DOWN) apagaUma()
            return true
        }
        return flutter.dispatchKeyEvent(event)
    }

    private fun comAtalho(e: KeyEvent) = e.isCtrlPressed || e.isAltPressed || e.isMetaPressed

    private fun troca(de: Int, ate: Int, novo: String, montando: IntRange?) {
        val antes = tudo.substring(de)
        tudo.replace(de, ate, novo)
        monta = montando
        achaQueEsta += novo.length - (ate - de)
        val depois = tudo.substring(de)
        if (antes != depois) manda(antes, depois)
        avisa()
    }

    private fun escreve(texto: String, montando: Boolean) {
        val m = monta
        val de = m?.first ?: tudo.length
        val ate = if (m == null) tudo.length else m.last + 1
        troca(de, ate, texto, if (montando && texto.isNotEmpty()) de until de + texto.length else null)
    }

    /** Letra que não faz parte da palavra em montagem: ela fica como está e a letra entra depois. */
    private fun acrescenta(texto: String) {
        monta = null
        escreve(texto, false)
    }

    private fun apaga(de: Int, ate: Int) {
        val m = monta
        val n = ate - de
        troca(de, ate, "", when {
            m == null || de <= m.first && ate > m.last -> null
            ate <= m.first -> m.first - n..m.last - n
            else -> m.first..m.last - n
        })
    }

    private fun apagaUma() {
        if (tudo.isEmpty()) return apagaAlem()
        val letras = BreakIterator.getCharacterInstance()
        letras.setText(tudo.toString())
        apaga(letras.preceding(tudo.length), tudo.length)
    }

    /** O que está no computador de antes de abrir o teclado: um apagar lá. */
    private fun apagaAlem() = manda(" ", "")

    /** O cursor está sempre no fim; é o que o teclado precisa ouvir, mesmo quando ele pede outra coisa. */
    private fun avisa() {
        if (lote > 0) return
        val m = monta
        imm.updateSelection(this, tudo.length, tudo.length, m?.first ?: -1, if (m == null) -1 else m.last + 1)
    }

    private inner class Ligacao : BaseInputConnection(this@TecladoRemoto, true) {
        private fun palavra() = monta?.let { tudo.substring(it.first, it.last + 1) } ?: ""

        /** As perguntas do teclado (texto antes, depois, em volta) são respondidas por cima disto: só a palavra em montagem. */
        override fun getEditable(): Editable =
            SpannableStringBuilder(palavra()).also { Selection.setSelection(it, it.length) }

        override fun getExtractedText(request: ExtractedTextRequest?, flags: Int) = ExtractedText().apply {
            text = palavra()
            startOffset = tudo.length - text.length
            partialStartOffset = -1
            partialEndOffset = -1
            selectionStart = text.length
            selectionEnd = text.length
        }

        override fun beginBatchEdit(): Boolean {
            lote++
            return true
        }

        override fun endBatchEdit(): Boolean {
            if (lote > 0 && --lote == 0) avisa()
            return lote > 0
        }

        override fun commitText(text: CharSequence?, newCursorPosition: Int): Boolean {
            escreve(text?.toString() ?: "", false)
            return true
        }

        override fun setComposingText(text: CharSequence?, newCursorPosition: Int): Boolean {
            escreve(text?.toString() ?: "", true)
            return true
        }

        override fun finishComposingText(): Boolean {
            // O Android fecha a ligação antiga depois de abrir a nova, e a palavra já é da nova.
            if (atual !== this) return true
            monta = null
            avisa()
            return true
        }

        override fun setComposingRegion(start: Int, end: Int): Boolean {
            val fim = maxOf(start, end)
            val desvio = if (fim != tudo.length && fim == achaQueEsta) tudo.length - fim else 0
            val de = (minOf(start, end) + desvio).coerceIn(0, tudo.length)
            val ate = (fim + desvio).coerceIn(0, tudo.length)
            monta = if (de == ate) null else de until ate
            avisa()
            return true
        }

        override fun setSelection(start: Int, end: Int): Boolean {
            achaQueEsta = end
            avisa()
            return true
        }

        override fun deleteSurroundingText(beforeLength: Int, afterLength: Int): Boolean {
            if (beforeLength <= 0) return true
            val ate = monta?.first ?: tudo.length
            var de = maxOf(0, ate - beforeLength)
            if (de > 0 && de < ate && Character.isLowSurrogate(tudo[de])) de--
            if (ate == 0) apagaAlem() else apaga(de, ate)
            return true
        }

        override fun deleteSurroundingTextInCodePoints(beforeLength: Int, afterLength: Int): Boolean {
            val ate = monta?.first ?: tudo.length
            val n = minOf(beforeLength, tudo.codePointCount(0, ate))
            return deleteSurroundingText(
                if (ate == 0) beforeLength else ate - tudo.offsetByCodePoints(ate, -maxOf(0, n)), 0)
        }

        override fun replaceText(
            start: Int, end: Int, text: CharSequence, newCursorPosition: Int, textAttribute: TextAttribute?
        ): Boolean {
            val de = minOf(start, end).coerceIn(0, tudo.length)
            troca(de, maxOf(start, end).coerceIn(de, tudo.length), text.toString(), null)
            return true
        }

        override fun commitCorrection(correctionInfo: CorrectionInfo?) = true

        override fun performEditorAction(actionCode: Int): Boolean {
            acrescenta("\n")
            return true
        }

        override fun performContextMenuAction(id: Int): Boolean {
            if (id != android.R.id.paste && id != android.R.id.pasteAsPlainText) return false
            val area = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            val texto = area.primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(context)
            if (!texto.isNullOrEmpty()) acrescenta(texto.toString())
            return true
        }

        override fun performPrivateCommand(action: String?, data: Bundle?) = false

        override fun sendKeyEvent(event: KeyEvent): Boolean {
            val desce = event.action == KeyEvent.ACTION_DOWN
            if (comAtalho(event)) return flutter.dispatchKeyEvent(event)
            when (event.keyCode) {
                // Há teclado que desliza na barra de espaço mandando setas: no computador elas tirariam o cursor do
                // lugar sem a pessoa pedir. Seta de propósito está na barra de teclas do aplicativo.
                KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_DPAD_RIGHT,
                KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN -> return true
                KeyEvent.KEYCODE_DEL -> if (desce) apagaUma()
                KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> if (desce) acrescenta("\n")
                else -> {
                    val c = event.unicodeChar
                    if (c <= 0) return flutter.dispatchKeyEvent(event)
                    if (desce) acrescenta(String(Character.toChars(c)))
                }
            }
            return true
        }
    }
}
