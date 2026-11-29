package es.gille.gaceta

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject
import java.io.File

class MainActivity : ComponentActivity() {

    private lateinit var web: WebView
    private var idPendiente: String? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = Color.parseColor("#1D1A16")

        val cargador = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        web = WebView(this)
        web.setBackgroundColor(Color.parseColor("#EBE3D2"))
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            mediaPlaybackRequiresUserGesture = true
            textZoom = 100
        }
        web.addJavascriptInterface(Puente(), "GacetaNativo")
        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                cargador.shouldInterceptRequest(request.url)

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val u = request.url
                if (u.host == "appassets.androidplatform.net") return false
                abrirFuera(u.toString()); return true
            }

            override fun onPageFinished(view: WebView, url: String) {
                idPendiente?.let { abrirNoticiaEnWeb(it); idPendiente = null }
            }
        }
        // Android 15 dibuja la app detrás de la barra de estado: dejamos ese hueco en negro tinta
        val marco = FrameLayout(this).apply { setBackgroundColor(Color.parseColor("#1D1A16")) }
        marco.addView(web, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        ViewCompat.setOnApplyWindowInsetsListener(marco) { v, insets ->
            val b = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())
            v.setPadding(b.left, b.top, b.right, b.bottom)
            WindowInsetsCompat.CONSUMED
        }
        setContentView(marco)
        web.loadUrl("https://appassets.androidplatform.net/assets/web/index.html")

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (web.canGoBack()) web.goBack() else finish()
            }
        })

        idPendiente = intent.getStringExtra(Avisos.EXTRA_ID)
        pedirPermisoAvisos()
        Avisos.programar(this)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.getStringExtra(Avisos.EXTRA_ID)?.let { id ->
            web.evaluateJavascript("window.recargar && window.recargar()", null)
            abrirNoticiaEnWeb(id)
        }
    }

    override fun onResume() {
        super.onResume()
        // Al volver a la app, trae la edición más reciente sin que haya que pedirlo
        if (::web.isInitialized) web.evaluateJavascript("window.recargar && window.recargar()", null)
    }

    private fun abrirNoticiaEnWeb(id: String) {
        val seguro = id.replace(Regex("[^a-zA-Z0-9]"), "")
        web.evaluateJavascript("window.abrirNoticia && window.abrirNoticia('$seguro')", null)
    }

    private fun abrirFuera(url: String) {
        try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) } catch (_: Exception) {}
    }

    private fun pedirPermisoAvisos() {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 7)
        }
    }

    /** Lo que la interfaz web puede pedirle al móvil. */
    inner class Puente {
        private val cache get() = File(filesDir, "edicion.json")

        @JavascriptInterface
        fun cache(): String? = if (cache.exists()) cache.readText() else null

        @JavascriptInterface
        fun guardarCache(json: String) {
            cache.writeText(json)
            Avisos.marcarVistas(this@MainActivity, json)
        }

        @JavascriptInterface
        fun abrirEnlace(url: String) = runOnUiThread { abrirFuera(url) }

        @JavascriptInterface
        fun ajustes(json: String) {
            val o = JSONObject(json)
            val prefs = getSharedPreferences(Avisos.PREFS, MODE_PRIVATE).edit()
            prefs.putBoolean("avisos", o.optBoolean("avisos", true))
            prefs.putString("url", o.optString("url"))
            val seg = o.optJSONArray("siguiendo")
            val set = mutableSetOf<String>()
            if (seg != null) for (i in 0 until seg.length()) set.add(seg.getString(i))
            prefs.putStringSet("siguiendo", set)
            prefs.apply()
            Avisos.programar(this@MainActivity)
        }
    }
}
