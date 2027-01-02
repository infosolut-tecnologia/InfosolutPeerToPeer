package br.com.infosolut.tecladodeteste;

import android.app.Activity;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;

/** Campo de texto comum do Android, com o mesmo tipo do nosso: separa o que o teclado faz sozinho do que é defeito nosso. */
public class Campo extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        EditText campo = new EditText(this);
        campo.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        campo.setImeOptions(EditorInfo.IME_ACTION_NONE | EditorInfo.IME_FLAG_NO_ENTER_ACTION
                | EditorInfo.IME_FLAG_NO_FULLSCREEN | EditorInfo.IME_FLAG_NO_EXTRACT_UI
                | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        campo.setGravity(Gravity.TOP);
        campo.setPadding(40, 300, 40, 40);
        setContentView(campo);
        campo.requestFocus();
    }
}
