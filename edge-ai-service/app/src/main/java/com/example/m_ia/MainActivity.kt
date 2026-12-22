package com.example.m_ia

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.Settings
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

class MainActivity : AppCompatActivity() {

    private lateinit var btnServiceToggle: Button
    private lateinit var btnMic: Button
    private lateinit var btnAutoListen: Button
    private lateinit var etServerIp: EditText
    private lateinit var tvLogs: TextView
    private var speechRecognizer: SpeechRecognizer? = null

    private var isListening = false
    private var isAutoListening = false

    private val requestNotificationPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { isGranted ->
        if (isGranted) {
            verificarYPedirMicrofono()
        } else {
            Toast.makeText(this, "Permiso de notificaciones denegado.", Toast.LENGTH_SHORT).show()
            verificarYPedirMicrofono()
        }
    }

    private val requestMicPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { isGranted ->
        if (isGranted) {
            verificarYPedirAlmacenamiento()
        } else {
            Toast.makeText(this, "Se requiere micrófono para MIA.", Toast.LENGTH_SHORT).show()
            verificarYPedirAlmacenamiento()
        }
    }

    private val requestStoragePermissionLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { _ ->
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            if (Environment.isExternalStorageManager() || existeModeloEnRutasPrivadas()) {
                arrancarServicioInferencia()
            }
        }
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        btnServiceToggle = findViewById(R.id.btnServiceToggle)
        btnMic = findViewById(R.id.btnMic)
        btnAutoListen = findViewById(R.id.btnAutoListen)
        etServerIp = findViewById(R.id.etServerIp)
        tvLogs = findViewById(R.id.tvLogs)

        setupSpeechRecognizer()

        // BOTÓN TOGGLE PARA ENCENDER / APAGAR INFERENCESERVICE Y LIBERAR VRAM
        btnServiceToggle.setOnClickListener {
            if (InferenceService.isServiceRunning) {
                detenerServicioInferencia()
            } else {
                verificarYPedirNotificaciones()
            }
        }

        btnMic.setOnClickListener {
            btnMic.text = "🔴\nHABLANDO"
            btnMic.setBackgroundColor(android.graphics.Color.RED)
            isListening = true
            iniciarDialogoDeVozConLauncher()
        }

        btnAutoListen.setOnClickListener {
            if (isAutoListening) {
                isAutoListening = false
                btnAutoListen.text = "🤖 Auto Listen"
                btnAutoListen.setBackgroundColor(android.graphics.Color.parseColor("#4CAF50"))
                speechRecognizer?.stopListening()
                logMessage("🛑 Auto Listen detenido.")
            } else {
                isAutoListening = true
                btnAutoListen.text = "🤖 ESCUCHANDO..."
                btnAutoListen.setBackgroundColor(android.graphics.Color.parseColor("#FF9800"))
                reiniciarEscuchaContinua()
                logMessage("▶️ Auto Listen iniciado.")
            }
        }

        verificarYPedirNotificaciones()
    }

    override fun onResume() {
        super.onResume()
        actualizarEstadoBotonServicio()
    }

    private fun actualizarEstadoBotonServicio() {
        runOnUiThread {
            if (InferenceService.isServiceRunning) {
                btnServiceToggle.text = "⚡ SERVICIO IA: ACTIVO (0.0.0.0:8080)"
                btnServiceToggle.setBackgroundColor(android.graphics.Color.parseColor("#4CAF50"))
            } else {
                btnServiceToggle.text = "⚡ SERVICIO IA: DETENIDO (VRAM libre)"
                btnServiceToggle.setBackgroundColor(android.graphics.Color.parseColor("#F44336"))
            }
        }
    }

    private fun arrancarServicioInferencia() {
        if (InferenceService.isServiceRunning) {
            logMessage("ℹ️ InferenceService ya se encuentra activo.")
            actualizarEstadoBotonServicio()
            return
        }

        logMessage("▶️ Iniciando InferenceService (Ktor en 0.0.0.0:8080)...")
        val intent = Intent(this, InferenceService::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent)
        } else {
            startService(intent)
        }
        
        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
            actualizarEstadoBotonServicio()
        }, 1000)
    }

    private fun detenerServicioInferencia() {
        logMessage("🛑 Deteniendo InferenceService e invocando onDestroy() para liberar VRAM...")
        val intent = Intent(this, InferenceService::class.java)
        stopService(intent)
        
        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
            actualizarEstadoBotonServicio()
        }, 500)
    }

    private val speechResultLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK) {
            val matches = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
            if (!matches.isNullOrEmpty()) {
                val text = matches[0]
                logMessage("🗣️ Detectado: $text")
                enviarComandoAlServidor(text)
            }
        } else {
            logMessage("❌ Reconocimiento cancelado o sin resultado.")
        }
        resetUI()
    }

    private fun resetUI() {
        runOnUiThread {
            btnMic.text = "🎤\nPTT (Manual)"
            btnMic.setBackgroundColor(android.graphics.Color.parseColor("#2196F3"))
            isListening = false
        }
    }

    private fun setupSpeechRecognizer() {
        if (SpeechRecognizer.isRecognitionAvailable(this)) {
            speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this)
            speechRecognizer?.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() {}

                override fun onError(error: Int) {
                    if (isAutoListening) {
                        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
                            reiniciarEscuchaContinua()
                        }, 200)
                    }
                }

                override fun onResults(results: Bundle?) {
                    val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                    if (!matches.isNullOrEmpty()) {
                        val text = matches[0].lowercase()

                        val hasWakeWord = text.contains("hey mia") || text.contains("hey mía") ||
                                          text.contains("oye mia") || text.contains("oye mía") ||
                                          text.contains("hola mia") || text.contains("hola mía") ||
                                          text.contains("y mira") || text.contains("y mía")

                        if (isAutoListening) {
                            if (hasWakeWord) {
                                logMessage("🗣️ Detectado Wake Word: $text")
                                var cleanText = text.replace("hey mia", "").replace("hey mía", "")
                                                    .replace("oye mia", "").replace("oye mía", "")
                                                    .replace("hola mia", "").replace("hola mía", "")
                                                    .replace("y mira", "").replace("y mía", "").trim()
                                if (cleanText.isNotEmpty()) {
                                    enviarComandoAlServidor(cleanText)
                                } else {
                                    enviarComandoAlServidor("hola")
                                }
                            }
                        } else {
                            logMessage("🗣️ Detectado (Manual): $text")
                            if (text.isNotEmpty()) {
                                enviarComandoAlServidor(text)
                            }
                        }
                    }
                    if (isAutoListening) {
                        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
                            reiniciarEscuchaContinua()
                        }, 200)
                    } else {
                        resetUI()
                    }
                }

                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
        } else {
            logMessage("❌ Google SpeechRecognizer no disponible.")
        }
    }

    private fun reiniciarEscuchaContinua() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "es-ES")
            putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName)
            putExtra("android.speech.extra.EXTRA_ADDITIONAL_LANGUAGES", arrayOf("es-ES"))
        }
        speechRecognizer?.startListening(intent)
    }

    private fun iniciarDialogoDeVozConLauncher() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "es-ES")
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Habla con MIA...")
        }
        try {
            speechResultLauncher.launch(intent)
        } catch (e: Exception) {
            logMessage("❌ Google App no disponible: ${e.message}")
            resetUI()
        }
    }

    private fun enviarComandoAlServidor(comando: String) {
        val ip = etServerIp.text.toString().trim()
        val urlString = "http://$ip:5000/api/command"
        logMessage("🌐 Enviando a $urlString...")

        CoroutineScope(Dispatchers.IO).launch {
            try {
                val url = URL(urlString)
                val conn = url.openConnection() as HttpURLConnection
                conn.requestMethod = "POST"
                conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                conn.doOutput = true
                conn.connectTimeout = 3000
                conn.readTimeout = 3000

                val jsonParam = JSONObject()
                jsonParam.put("text", comando)

                val os = conn.outputStream
                val writer = OutputStreamWriter(os, "UTF-8")
                writer.write(jsonParam.toString())
                writer.flush()
                writer.close()
                os.close()

                val responseCode = conn.responseCode
                withContext(Dispatchers.Main) {
                    if (responseCode == 200) {
                        logMessage("✅ Enviado con éxito.")
                    } else {
                        logMessage("⚠️ Error del servidor: $responseCode")
                    }
                }
            } catch (e: Exception) {
                withContext(Dispatchers.Main) {
                    logMessage("❌ Error de red: ${e.message}")
                }
            }
        }
    }

    private fun logMessage(msg: String) {
        val current = tvLogs.text.toString()
        val newText = "$msg\n$current"
        tvLogs.text = if (newText.length > 1000) newText.substring(0, 1000) else newText
    }

    private fun verificarYPedirNotificaciones() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestNotificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            } else {
                verificarYPedirMicrofono()
            }
        } else {
            verificarYPedirMicrofono()
        }
    }

    private fun verificarYPedirMicrofono() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestMicPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        } else {
            verificarYPedirAlmacenamiento()
        }
    }

    private fun verificarYPedirAlmacenamiento() {
        if (existeModeloEnRutasPrivadas()) {
            arrancarServicioInferencia()
            return
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            if (!Environment.isExternalStorageManager()) {
                try {
                    val intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION).apply {
                        addCategory(Intent.CATEGORY_DEFAULT)
                        data = Uri.parse("package:${packageName}")
                    }
                    requestStoragePermissionLauncher.launch(intent)
                } catch (e: Exception) {
                    val intent = Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION)
                    requestStoragePermissionLauncher.launch(intent)
                }
            } else {
                arrancarServicioInferencia()
            }
        } else {
            arrancarServicioInferencia()
        }
    }

    private fun existeModeloEnRutasPrivadas(): Boolean {
        val privateExternalFileTask = File(getExternalFilesDir(null), "model.task")
        val privateExternalFileLite = File(getExternalFilesDir(null), "model.litertlm")
        val privateInternalFileTask = File(filesDir, "model.task")
        val privateInternalFileLite = File(filesDir, "model.litertlm")
        return privateExternalFileTask.exists() || privateExternalFileLite.exists() ||
               privateInternalFileTask.exists() || privateInternalFileLite.exists()
    }

    override fun onDestroy() {
        super.onDestroy()
        speechRecognizer?.destroy()
    }
}