package com.smartorganizer.app;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.system.Os;
import android.util.TypedValue;
import android.view.Gravity;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.util.Locale;

/**
 * Smart Organizer for Android = the same Python engine + the same web UI as the desktop app.
 * 1) make sure we may touch files ("All files access"), 2) start Python (Chaquopy) which runs a tiny
 * server on 127.0.0.1, 3) show it in a WebView. Nothing leaves the phone.
 */
public class MainActivity extends Activity {
    private static final int REQ_STORAGE = 1;
    private WebView web;
    private boolean engineStarted = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        showLoading(tr("Starting…", "शुरू हो रहा है…"));
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!engineStarted) {
            proceed();   // also runs when the user comes back from the system settings page
        }
    }

    private void proceed() {
        if (hasStorageAccess()) {
            startEngine();
        } else {
            showPermissionScreen();
        }
    }

    // ---------------------------------------------------------------- permission
    private boolean hasStorageAccess() {
        if (Build.VERSION.SDK_INT >= 30) {
            return Environment.isExternalStorageManager();
        }
        return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
    }

    private void requestAccess() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + getPackageName())));
            } catch (ActivityNotFoundException e) {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            }
        } else {
            requestPermissions(new String[]{Manifest.permission.READ_EXTERNAL_STORAGE,
                    Manifest.permission.WRITE_EXTERNAL_STORAGE}, REQ_STORAGE);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (!engineStarted) {
            proceed();
        }
    }

    private void showPermissionScreen() {
        LinearLayout box = column();
        box.addView(text(tr("Allow access to your files", "अपनी फ़ाइलों तक पहुँच दें"), 22, true));
        box.addView(text(tr(
                "Smart Organizer moves files in folders like Download, DCIM and Documents, so Android needs your OK "
                        + "(\"All files access\").\n\nEverything stays on your phone. Nothing is uploaded, and every change can be undone.\n\n"
                        + "On the next screen, switch on \"Allow access to manage all files\", then come back.",
                "स्मार्ट ऑर्गनाइज़र Download, DCIM और Documents जैसे फ़ोल्डरों की फ़ाइलें व्यवस्थित करता है, इसलिए Android को आपकी "
                        + "अनुमति (\"सभी फ़ाइलों का एक्सेस\") चाहिए।\n\nसब कुछ आपके फ़ोन पर रहता है। कुछ भी अपलोड नहीं होता और हर बदलाव वापस हो सकता है।\n\n"
                        + "अगली स्क्रीन पर \"Allow access to manage all files\" ऑन करें, फिर वापस आएँ।"), 16, false));
        Button go = new Button(this);
        go.setText(tr("Open settings", "सेटिंग्स खोलें"));
        go.setOnClickListener(v -> requestAccess());
        box.addView(go);
        setContentView(box);
    }

    // ---------------------------------------------------------------- engine + web view
    private void startEngine() {
        engineStarted = true;
        showLoading(tr("Starting Smart Organizer…", "स्मार्ट ऑर्गनाइज़र शुरू हो रहा है…"));
        new Thread(() -> {
            try {
                File root = Environment.getExternalStorageDirectory();
                File shared = new File(root, "SmartOrganizer");   // history + App Trash live here (survive uninstall)
                if (!shared.exists()) {
                    shared.mkdirs();
                }
                File data = (shared.isDirectory() && shared.canWrite()) ? shared : new File(getFilesDir(), "data");
                Os.setenv("SO_ANDROID_APP", "1", true);
                Os.setenv("SMART_ORGANIZER_HOME", data.getAbsolutePath(), true);
                Os.setenv("SO_STORAGE_ROOT", root.getAbsolutePath(), true);
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(this));
                }
                PyObject module = Python.getInstance().getModule("android_entry");
                final String url = module.callAttr("start", this, data.getAbsolutePath(), root.getAbsolutePath()).toString();
                runOnUiThread(() -> showWeb(url));
            } catch (Throwable t) {
                final String msg = stackTrace(t);
                runOnUiThread(() -> showError(msg));
            }
        }).start();
    }

    private void showWeb(String url) {
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if ("127.0.0.1".equals(u.getHost())) {
                    return false;                       // our own app
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));   // anything else opens in the real browser
                } catch (Exception ignored) {
                }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient());
        setContentView(web);
        web.loadUrl(url);
    }

    private void showError(String message) {
        LinearLayout box = column();
        box.addView(text(tr("Could not start", "शुरू नहीं हो सका"), 20, true));
        TextView t = text(message, 11, false);
        t.setTypeface(android.graphics.Typeface.MONOSPACE);
        t.setGravity(Gravity.START);
        ScrollView sv = new ScrollView(this);
        sv.addView(t);
        box.addView(sv, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        Button retry = new Button(this);
        retry.setText(tr("Try again", "फिर कोशिश करें"));
        retry.setOnClickListener(v -> {
            engineStarted = false;
            proceed();
        });
        box.addView(retry);
        setContentView(box);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }

    // ---------------------------------------------------------------- tiny UI helpers (no layout files needed)
    private void showLoading(String message) {
        LinearLayout box = column();
        box.addView(new ProgressBar(this));
        box.addView(text(message, 16, false));
        setContentView(box);
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setPadding(dp(28), dp(28), dp(28), dp(28));
        return l;
    }

    private TextView text(String s, int sp, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, dp(12), 0, dp(12));
        if (bold) {
            t.setTypeface(null, android.graphics.Typeface.BOLD);
        }
        return t;
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    private String tr(String en, String hi) {
        return "hi".equals(Locale.getDefault().getLanguage()) ? hi : en;
    }

    private static String stackTrace(Throwable t) {
        StringWriter sw = new StringWriter();
        t.printStackTrace(new PrintWriter(sw));
        String s = sw.toString();
        return s.length() > 3000 ? s.substring(0, 3000) : s;
    }
}
