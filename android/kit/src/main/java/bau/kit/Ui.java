package bau.kit;

import android.app.Activity;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.text.InputType;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/** The screens are built in code (no layouts): these keep them alike and readable. */
public final class Ui {
    public static final int BG = Color.rgb(8, 11, 18);
    public static final int CARD = Color.rgb(20, 27, 40);
    public static final int INK = Color.rgb(220, 231, 247);
    public static final int DIM = Color.rgb(135, 151, 174);
    public static final int ACCENT = Color.rgb(63, 214, 255);
    public static final int WARN = Color.rgb(255, 176, 64);
    public static final int BAD = Color.rgb(255, 99, 99);

    private Ui() {}

    public static int dp(Context c, int v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    public static TextView text(Context c, String s, int sp, int color) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setPadding(0, dp(c, 3), 0, dp(c, 3));
        t.setTextIsSelectable(false);
        return t;
    }

    public static TextView title(Context c, String s) {
        TextView t = text(c, s, 22, INK);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    public static TextView bold(Context c, String s, int sp, int color) {
        TextView t = text(c, s, sp, color);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    public static Button button(Context c, String s, View.OnClickListener on) {
        Button b = new Button(c);
        b.setText(s);
        b.setAllCaps(false);
        b.setOnClickListener(on);
        return b;
    }

    public static LinearLayout column(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    public static LinearLayout row(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.HORIZONTAL);
        return l;
    }

    /** A rounded panel; tappable when `on` is given. */
    public static LinearLayout card(Context c, View.OnClickListener on) {
        LinearLayout l = column(c);
        GradientDrawable g = new GradientDrawable();
        g.setColor(CARD);
        g.setCornerRadius(dp(c, 12));
        l.setBackground(g);
        int p = dp(c, 14);
        l.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, dp(c, 6), 0, dp(c, 6));
        l.setLayoutParams(lp);
        if (on != null) {
            l.setOnClickListener(on);
            l.setClickable(true);
        }
        return l;
    }

    public static EditText edit(Context c, String hint, String value, boolean multiline) {
        EditText e = new EditText(c);
        e.setHint(hint);
        e.setText(value);
        e.setTextColor(INK);
        e.setHintTextColor(DIM);
        if (multiline) {
            e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
                    | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
            e.setMinLines(2);
        } else {
            e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        }
        return e;
    }

    /** Android 15 draws apps edge to edge: keep the content clear of the bars and keyboard. */
    public static void insets(Activity a, View root) {
        if (Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((v, in) -> {
                Insets b = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
                v.setPadding(b.left, b.top, b.right, b.bottom);
                return WindowInsets.CONSUMED;
            });
        } else {
            root.setFitsSystemWindows(true);
        }
    }
}
