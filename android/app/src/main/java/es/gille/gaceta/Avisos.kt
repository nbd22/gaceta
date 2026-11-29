package es.gille.gaceta

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit

/**
 * Cada 30 minutos (solo con internet) descarga el archivo pequeño "urgente.json"
 * y avisa si hay una noticia de última hora nueva o si cambia una ley que sigues.
 * Se apaga desde Ajustes → "Avisos de última hora".
 */
object Avisos {
    const val PREFS = "gaceta"
    const val EXTRA_ID = "noticia"
    private const val CANAL_URGENTE = "ultima_hora"
    private const val CANAL_LEYES = "leyes"
    private const val TRABAJO = "revisar_ultima_hora"
    const val URL_POR_DEFECTO = "https://guille027.github.io/la-gaceta/noticias.json"

    fun programar(ctx: Context) {
        val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val wm = WorkManager.getInstance(ctx)
        if (!prefs.getBoolean("avisos", true)) {
            wm.cancelUniqueWork(TRABAJO); return
        }
        val req = PeriodicWorkRequestBuilder<Revisor>(30, TimeUnit.MINUTES)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .build()
        wm.enqueueUniquePeriodicWork(TRABAJO, ExistingPeriodicWorkPolicy.KEEP, req)
    }

    /** Lo que ya se ha visto en la app no se vuelve a avisar. */
    fun marcarVistas(ctx: Context, json: String) {
        try {
            val o = JSONObject(json)
            val prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val avisadas = prefs.getStringSet("avisadas", emptySet())!!.toMutableSet()
            val uh = o.optJSONArray("ultima_hora")
            if (uh != null) for (i in 0 until uh.length()) avisadas.add(uh.getJSONObject(i).getString("id"))
            val ed = prefs.edit().putStringSet("avisadas", avisadas.toList().takeLast(200).toSet())
            val leyes = o.optJSONArray("leyes")
            if (leyes != null) for (i in 0 until leyes.length()) {
                val l = leyes.getJSONObject(i)
                ed.putString("ley_" + l.getString("id"), l.optString("estado"))
            }
            ed.apply()
        } catch (_: Exception) {}
    }

    private fun canales(ctx: Context) {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = ctx.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(CANAL_URGENTE, "Última hora", NotificationManager.IMPORTANCE_HIGH))
            nm.createNotificationChannel(NotificationChannel(CANAL_LEYES, "Leyes que sigues", NotificationManager.IMPORTANCE_DEFAULT))
        }
    }

    fun notificar(ctx: Context, canal: String, idNoticia: String?, titulo: String, texto: String, num: Int) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        canales(ctx)
        val abrir = Intent(ctx, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
            if (idNoticia != null) putExtra(EXTRA_ID, idNoticia)
        }
        val pi = PendingIntent.getActivity(ctx, num, abrir, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(ctx, canal)
            .setSmallIcon(R.drawable.ic_aviso)
            .setContentTitle(titulo)
            .setContentText(texto)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texto))
            .setColor(0xFFB3261E.toInt())
            .setAutoCancel(true)
            .setContentIntent(pi)
            .build()
        NotificationManagerCompat.from(ctx).notify(num, n)
    }

    class Revisor(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
        override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
            val prefs = applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            if (!prefs.getBoolean("avisos", true)) return@withContext Result.success()
            val base = prefs.getString("url", null)?.takeIf { it.startsWith("http") } ?: URL_POR_DEFECTO
            val url = base.replace(Regex("noticias\\.json.*$"), "urgente.json") + "?t=" + System.currentTimeMillis()
            try {
                val con = URL(url).openConnection() as HttpURLConnection
                con.connectTimeout = 15000; con.readTimeout = 15000
                if (con.responseCode != 200) return@withContext Result.retry()
                val o = JSONObject(con.inputStream.bufferedReader().readText())
                val avisadas = prefs.getStringSet("avisadas", emptySet())!!.toMutableSet()
                val ed = prefs.edit()

                // Última hora
                val uh = o.optJSONArray("ultima_hora")
                if (uh != null) for (i in 0 until uh.length()) {
                    val x = uh.getJSONObject(i)
                    val id = x.getString("id")
                    if (id in avisadas) continue
                    avisadas.add(id)
                    notificar(applicationContext, CANAL_URGENTE, id, "Última hora",
                        x.getString("titulo") + " · " + x.optInt("n_medios") + " medios", id.hashCode())
                }
                ed.putStringSet("avisadas", avisadas.toList().takeLast(200).toSet())

                // Leyes que sigues
                val siguiendo = prefs.getStringSet("siguiendo", emptySet())!!
                val leyes = o.optJSONArray("leyes")
                if (leyes != null) for (i in 0 until leyes.length()) {
                    val l = leyes.getJSONObject(i)
                    val id = l.getString("id")
                    val estado = l.optString("estado")
                    val antes = prefs.getString("ley_$id", null)
                    if (id in siguiendo && antes != null && antes != estado) {
                        notificar(applicationContext, CANAL_LEYES, null, "Ley que sigues: $estado",
                            l.optString("titulo"), ("ley$id").hashCode())
                    }
                    ed.putString("ley_$id", estado)
                }
                ed.apply()
                Result.success()
            } catch (e: Exception) {
                Result.retry()
            }
        }
    }
}
