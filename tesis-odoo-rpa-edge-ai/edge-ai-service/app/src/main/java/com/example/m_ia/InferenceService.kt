package com.example.m_ia

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.genai.llminference.GraphOptions
import com.google.mediapipe.tasks.genai.llminference.LlmInference
import com.google.mediapipe.tasks.genai.llminference.LlmInferenceSession
import io.ktor.http.ContentType
import io.ktor.http.HttpStatusCode
import io.ktor.http.content.*
import io.ktor.server.application.*
import io.ktor.server.cio.*
import io.ktor.server.engine.*
import io.ktor.server.request.*
import io.ktor.server.response.*
import io.ktor.server.routing.*
import io.ktor.utils.io.core.*
import io.ktor.util.toByteArray
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

class InferenceService : Service() {

    companion object {
        @Volatile
        var isServiceRunning = false
            private set

        // Límite seguro de caracteres del OCR para no desbordar el KV-Cache nativo de MediaPipe
        private const val MAX_OCR_CHARS = 2400
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val inferenceMutex = Mutex()
    private var server: ApplicationEngine? = null
    private var llmInference: LlmInference? = null
    private var modelPath: String? = null
    private val NOTIFICATION_ID = 1
    private val CHANNEL_ID = "MIA_SERVICE_CHANNEL"

    override fun onCreate() {
        super.onCreate()
        isServiceRunning = true
        crearCanalNotificaciones()
        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("MIA Servidor Backend (0.0.0.0:8080)")
            .setContentText("Procesando inferencia local Edge AI (SRI Ecuador)...")
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setOngoing(true)
            .build()
        startForeground(NOTIFICATION_ID, notification)

        scope.launch {
            initializeLlmInference()
            startServer()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // START_NOT_STICKY evita bucles infinitos de reinicio si el sistema mata el proceso
        return START_NOT_STICKY
    }

    private fun initializeLlmInference() {
        try {
            val privateDir = getExternalFilesDir(null)
            val downloadsDir = File("/storage/emulated/0/Download")

            val possibleFiles = listOf(
                File(privateDir, "model.task"),
                File(privateDir, "model.litertlm"),
                File(downloadsDir, "model.task"),
                File(downloadsDir, "model.litertlm")
            )

            var selectedFile: File? = null
            for (file in possibleFiles) {
                if (file.exists() && file.length() > 0L) {
                    selectedFile = file
                    break
                }
            }

            val modelFile = selectedFile ?: File(privateDir, "model.task")
            val resolvedModelPath = modelFile.absolutePath
            modelPath = resolvedModelPath
            Log.d("MIA_IA", "Intentando cargar modelo desde: $resolvedModelPath")

            if (!modelFile.exists() || modelFile.length() == 0L) {
                Log.e("MIA_IA", "❌ Error Crítico: El archivo del modelo NO existe o está vacío en: $resolvedModelPath.")
                llmInference = null
                return
            }

            val fileSizeMB = modelFile.length() / (1024 * 1024)
            Log.d("MIA_IA", "✅ Modelo detectado: $fileSizeMB MB ($resolvedModelPath)")

            llmInference = createLlmInference(resolvedModelPath)
        } catch (e: Throwable) {
            Log.e("MIA_IA", "Error al cargar el modelo MediaPipe", e)
            llmInference = null
        }
    }

    private fun createLlmInference(path: String): LlmInference {
        // Intentamos primero con ventana de 2048 tokens en GPU (evita crash nativo cuando el OCR + Prompt supera 1024 tokens)
        return try {
            Log.d("MIA_IA", "Inicializando LlmInference con GPU (maxTokens = 2048)...")
            val options = LlmInference.LlmInferenceOptions.builder()
                .setModelPath(path)
                .setPreferredBackend(LlmInference.Backend.GPU)
                .setMaxTokens(2048)
                .build()

            LlmInference.createFromOptions(this, options).also {
                Log.d("MIA_IA", "✅ LlmInference inicializado correctamente con GPU (2048 tokens)")
            }
        } catch (gpuEx: Throwable) {
            Log.w("MIA_IA", "Aviso en GPU 2048 tokens (${gpuEx.message}). Intentando GPU 1024 / CPU fallback...")
            try {
                val optionsGpu1024 = LlmInference.LlmInferenceOptions.builder()
                    .setModelPath(path)
                    .setPreferredBackend(LlmInference.Backend.GPU)
                    .setMaxTokens(1024)
                    .build()
                LlmInference.createFromOptions(this, optionsGpu1024).also {
                    Log.d("MIA_IA", "✅ LlmInference inicializado con GPU (1024 tokens)")
                }
            } catch (cpuFallbackEx: Throwable) {
                Log.e("MIA_IA", "Fallo en GPU. Inicializando en CPU...", cpuFallbackEx)
                val optionsCpu = LlmInference.LlmInferenceOptions.builder()
                    .setModelPath(path)
                    .setPreferredBackend(LlmInference.Backend.CPU)
                    .setMaxTokens(2048)
                    .build()

                LlmInference.createFromOptions(this, optionsCpu).also {
                    Log.d("MIA_IA", "✅ LlmInference inicializado correctamente con CPU (Fallback)")
                }
            }
        }
    }

    /**
     * Limpia el texto crudo del OCR y lo recorta a un tamaño seguro de tokens
     * para evitar que el motor C++ de MediaPipe sufra un crash nativo (SIGABRT) por superar maxTokens.
     */
    private fun preprocessOcrText(rawOcr: String): String {
        val normalized = rawOcr
            .replace("\r\n", "\n")
            .replace(Regex("[ \\t]+"), " ")
            .replace(Regex("\\n{3,}"), "\n\n")
            .trim()

        return if (normalized.length > MAX_OCR_CHARS) {
            Log.w("MIA_IA", "⚠️ Texto OCR muy largo (${normalized.length} chars). Recortando a $MAX_OCR_CHARS chars para proteger el buffer nativo.")
            normalized.substring(0, MAX_OCR_CHARS)
        } else {
            normalized
        }
    }

    /**
     * Construye un prompt compacto en tokens y estricto bajo la normativa tributaria del SRI (Ecuador).
     */
    private fun buildSriExtractionPrompt(textoDocumento: String): String {
        val cleanOcr = preprocessOcrText(textoDocumento)
        return """
Extrae los datos tributarios (SRI Ecuador) del texto y devuelve SOLO un JSON válido sin bloques markdown (prohibido usar ```json):
{
  "ruc_proveedor": "13 dígitos terminados en 001 o null",
  "razon_social_proveedor": "Nombre del emisor o null",
  "numero_factura_sri": "XXX-XXX-XXXXXXXXX o null",
  "clave_acceso": "49 dígitos numéricos o null",
  "fecha_emision": "YYYY-MM-DD o null",
  "items": [{"nombre": "Producto", "cantidad": 1.0, "precio_unitario": 0.0, "total": 0.0}],
  "subtotal": 0.0,
  "iva": 0.0,
  "total": 0.0,
  "es_factura_valida": true
}
REGLAS:
1. Si no tiene RUC de 13 dígitos ni formato de factura, devuelve "es_factura_valida": false y los demás campos en null, [] o 0.0.
2. "fecha_emision" siempre en formato ISO YYYY-MM-DD.
3. REGLA PARA ÍTEMS: En la tabla de productos, distingue estrictamente la columna de 'CÓDIGO' de la columna 'CANTIDAD'. Nunca tomes el código o número de ítem (ej. 1, 2, 901) como cantidad vendida. Extrae únicamente el valor que esté debajo del encabezado 'CANT.' o 'CANTIDAD' (verifica que cantidad * precio_unitario = total).
4. Responde ÚNICAMENTE con el JSON puro.

TEXTO OCR:
$cleanOcr
""".trimIndent()
    }

    /**
     * Ejecuta la inferencia creando una sesión limpia (LlmInferenceSession) protegida por Mutex.
     * Esto libera el KV-Cache al terminar cada petición y evita crashes nativos de concurrencia o memoria.
     */
    private suspend fun runSafeTextInference(fullPrompt: String): String = inferenceMutex.withLock {
        val engine = llmInference ?: throw IllegalStateException("LlmInference no inicializado")
        var session: LlmInferenceSession? = null
        try {
            val sessionOptions = LlmInferenceSession.LlmInferenceSessionOptions.builder()
                .setTopK(40)
                .setTemperature(0.1f) // Temperatura baja para JSON determinista
                .build()
            session = LlmInferenceSession.createFromOptions(engine, sessionOptions)
            session.addQueryChunk(fullPrompt)
            return session.generateResponse() ?: ""
        } finally {
            try {
                session?.close()
            } catch (e: Throwable) {
                Log.w("MIA_IA", "Error cerrando sesión de inferencia", e)
            }
        }
    }

    /**
     * Limpia cualquier bloque markdown residual (```json ... ```) y extrae el JSON puro.
     */
    private fun sanitizeJsonResponse(rawOutput: String): String {
        var cleaned = rawOutput.trim()
            .replace(Regex("^```(?:json)?\\s*", RegexOption.IGNORE_CASE), "")
            .replace(Regex("\\s*```$"), "")
            .trim()

        val firstBrace = cleaned.indexOf('{')
        val lastBrace = cleaned.lastIndexOf('}')
        if (firstBrace != -1 && lastBrace != -1 && lastBrace > firstBrace) {
            cleaned = cleaned.substring(firstBrace, lastBrace + 1)
        }
        return cleaned
    }

    /**
     * Genera el JSON por defecto cuando el documento no es una factura válida o ocurre un error de parseo.
     */
    private fun createInvalidInvoiceJson(): JSONObject {
        return JSONObject().apply {
            put("ruc_proveedor", JSONObject.NULL)
            put("razon_social_proveedor", JSONObject.NULL)
            put("numero_factura_sri", JSONObject.NULL)
            put("clave_acceso", JSONObject.NULL)
            put("fecha_emision", JSONObject.NULL)
            put("items", JSONArray())
            put("subtotal", 0.0)
            put("iva", 0.0)
            put("total", 0.0)
            put("es_factura_valida", false)
        }
    }

    /**
     * Verificación matemática post-inferencia para los ítems:
     * Si el modelo confundió el 'CÓDIGO' (ej. 901) con la 'CANTIDAD', pero extrajo precio_unitario y total,
     * corrige automáticamente cantidad = total / precio_unitario.
     */
    private fun validateAndFixItemsMath(sriJson: JSONObject): JSONObject {
        val itemsArray = sriJson.optJSONArray("items") ?: return sriJson
        for (i in 0 until itemsArray.length()) {
            val item = itemsArray.optJSONObject(i) ?: continue
            val cant = item.optDouble("cantidad", 0.0)
            val pUnit = item.optDouble("precio_unitario", 0.0)
            val totalItem = item.optDouble("total", 0.0)

            if (pUnit > 0.0 && totalItem > 0.0) {
                val expectedTotal = cant * pUnit
                if (kotlin.math.abs(expectedTotal - totalItem) > 0.05) {
                    val correctedCant = kotlin.math.round((totalItem / pUnit) * 1000.0) / 1000.0
                    if (correctedCant > 0.0) {
                        Log.d("MIA_IA", "🔧 Corrigiendo cantidad de ítem '${item.optString("nombre")}': $cant (posible código) -> $correctedCant")
                        item.put("cantidad", correctedCant)
                    }
                }
            }
        }
        return sriJson
    }

    private fun startServer() {
        server = embeddedServer(CIO, port = 8080, host = "0.0.0.0") {
            routing {

                // 1. ENDPOINT /chat (Extracción SRI en JSON limpio)
                post("/chat") {
                    try {
                        val rawInput = call.receiveText().ifBlank { "" }
                        Log.d("MIA_IA", "Prompt recibido en /chat (${rawInput.length} chars)")

                        if (llmInference == null) {
                            call.respondText(
                                createInvalidInvoiceJson().toString(),
                                contentType = ContentType.Application.Json,
                                status = HttpStatusCode.ServiceUnavailable
                            )
                            return@post
                        }

                        val fullPrompt = buildSriExtractionPrompt(rawInput)
                        val rawResponse = runSafeTextInference(fullPrompt).trim()
                        val cleanJson = sanitizeJsonResponse(rawResponse)
                        val verifiedJson = try {
                            validateAndFixItemsMath(JSONObject(cleanJson)).toString()
                        } catch (e: Exception) {
                            cleanJson
                        }

                        call.respondText(verifiedJson, contentType = ContentType.Application.Json)
                    } catch (e: Throwable) {
                        Log.e("MIA_IA", "Error en /chat", e)
                        call.respondText(
                            createInvalidInvoiceJson().toString(),
                            contentType = ContentType.Application.Json,
                            status = HttpStatusCode.InternalServerError
                        )
                    }
                }

                // 2. ENDPOINT /api/extract (Extracción tributaria SRI estructurada + latency_ms para n8n)
                post("/api/extract") {
                    val startTime = System.currentTimeMillis()
                    try {
                        val bodyText = call.receiveText().trim()
                        val inputDocument = if (bodyText.startsWith("{") && bodyText.endsWith("}")) {
                            try {
                                val json = JSONObject(bodyText)
                                when {
                                    json.has("text") -> json.optString("text", "")
                                    json.has("prompt") -> json.optString("prompt", "")
                                    json.has("ocr") -> json.optString("ocr", "")
                                    json.has("data") -> json.optString("data", "")
                                    else -> bodyText
                                }
                            } catch (e: Exception) {
                                bodyText
                            }
                        } else {
                            bodyText
                        }

                        Log.d("MIA_IA", "n8n /api/extract procesando documento SRI (${inputDocument.length} chars)")

                        if (llmInference == null) {
                            val errorJson = createInvalidInvoiceJson().apply {
                                put("status", "error")
                                put("error_message", "Modelo no cargado o archivo no encontrado")
                                put("latency_ms", System.currentTimeMillis() - startTime)
                            }
                            call.respondText(
                                errorJson.toString(),
                                contentType = ContentType.Application.Json,
                                status = HttpStatusCode.ServiceUnavailable
                            )
                            return@post
                        }

                        if (inputDocument.isBlank()) {
                            val invalidJson = createInvalidInvoiceJson().apply {
                                put("latency_ms", System.currentTimeMillis() - startTime)
                            }
                            call.respondText(invalidJson.toString(), contentType = ContentType.Application.Json)
                            return@post
                        }

                        val sriPrompt = buildSriExtractionPrompt(inputDocument)
                        val rawResponse = runSafeTextInference(sriPrompt).trim()
                        val cleanJsonString = sanitizeJsonResponse(rawResponse)
                        val latencyMs = System.currentTimeMillis() - startTime

                        val parsedSriJson = try {
                            validateAndFixItemsMath(JSONObject(cleanJsonString))
                        } catch (parseEx: Exception) {
                            Log.w("MIA_IA", "El modelo no devolvió un JSON parseable, devolviendo schema inválido por defecto: $cleanJsonString")
                            createInvalidInvoiceJson()
                        }

                        parsedSriJson.put("latency_ms", latencyMs)

                        Log.d("MIA_IA", "n8n /api/extract completado en ${latencyMs}ms | es_factura_valida=${parsedSriJson.optBoolean("es_factura_valida", false)}")
                        call.respondText(parsedSriJson.toString(), contentType = ContentType.Application.Json)
                    } catch (e: Throwable) {
                        val latencyMs = System.currentTimeMillis() - startTime
                        Log.e("MIA_IA", "Error en /api/extract", e)
                        val errorJson = createInvalidInvoiceJson().apply {
                            put("error_message", "Error procesando petición: ${e.message}")
                            put("latency_ms", latencyMs)
                        }
                        call.respondText(
                            errorJson.toString(),
                            contentType = ContentType.Application.Json,
                            status = HttpStatusCode.InternalServerError
                        )
                    }
                }

                // 3. ENDPOINT /vision
                post("/vision") {
                    try {
                        val promptHeader = call.request.headers["X-Prompt"] ?: ""
                        val prompt = if (promptHeader.isNotBlank()) {
                            try {
                                java.net.URLDecoder.decode(promptHeader, "UTF-8")
                            } catch (e: Exception) {
                                promptHeader
                            }
                        } else {
                            buildSriExtractionPrompt("Analiza la imagen de esta factura.")
                        }

                        val bytes = call.receiveChannel().toByteArray()
                        if (bytes.isEmpty()) {
                            call.respondText("Error: Cuerpo de imagen vacío", status = HttpStatusCode.BadRequest)
                            return@post
                        }

                        val receivedBitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
                        if (receivedBitmap == null) {
                            call.respondText("Error: No se pudo decodificar la imagen", status = HttpStatusCode.BadRequest)
                            return@post
                        }

                        Log.d("MIA_IA", "Prompt VISION listo")
                        call.streamModelResponse(
                            llm = llmInference,
                            prompt = prompt,
                            bitmap = receivedBitmap,
                            enableVision = true
                        )
                    } catch (e: Throwable) {
                        Log.e("MIA_IA", "Error en /vision", e)
                        call.respondText("Error procesando petición: ${e.message}", status = HttpStatusCode.InternalServerError)
                    }
                }
            }
        }.start(wait = false)
        Log.d("MIA_IA", "🌐 Ktor server iniciado exitosamente en 0.0.0.0:8080")
    }

    private suspend fun ApplicationCall.streamModelResponse(
        llm: LlmInference?,
        prompt: String,
        bitmap: Bitmap?,
        enableVision: Boolean
    ) {
        val channel = Channel<String>(capacity = Channel.UNLIMITED)
        if (llm != null) {
            var session: LlmInferenceSession? = null
            try {
                val sessionOptions = LlmInferenceSession.LlmInferenceSessionOptions.builder()
                    .setGraphOptions(
                        GraphOptions.builder()
                            .setEnableVisionModality(enableVision)
                            .build()
                    )
                    .build()
                session = LlmInferenceSession.createFromOptions(llm, sessionOptions)

                if (bitmap != null) {
                    val mpImage = BitmapImageBuilder(bitmap).build()
                    session.addImage(mpImage)
                }

                session.addQueryChunk(prompt)
                session.generateResponseAsync { partialResult, done ->
                    channel.trySend(partialResult)
                    if (done) {
                        channel.close()
                        session.close()
                    }
                }
            } catch (e: Throwable) {
                Log.e("MIA_IA", "Error generando respuesta de visión", e)
                session?.close()
                channel.trySend("Error generando respuesta: ${e.message}")
                channel.close()
            }
        } else {
            channel.trySend("Error: LlmInference no inicializado")
            channel.close()
        }

        respondTextWriter(contentType = ContentType.Text.Plain) {
            try {
                for (token in channel) {
                    write(token)
                    flush()
                }
            } catch (e: Exception) {
                Log.e("MIA_IA", "Error en el stream writer", e)
            }
        }
    }

    private fun crearCanalNotificaciones() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val serviceChannel = NotificationChannel(
                CHANNEL_ID,
                "MIA Inferencia Service",
                NotificationManager.IMPORTANCE_LOW
            )
            val manager = getSystemService(NotificationManager::class.java)
            manager?.createNotificationChannel(serviceChannel)
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        Log.d("MIA_IA", "🛑 Destruyendo InferenceService: Deteniendo Ktor y liberando VRAM de la GPU...")
        isServiceRunning = false
        try {
            server?.stop(1000, 2000)
            server = null
        } catch (e: Exception) {
            Log.e("MIA_IA", "Error al detener Ktor", e)
        }
        try {
            llmInference?.close()
            llmInference = null
            Log.d("MIA_IA", "✅ VRAM de la GPU y recursos de MediaPipe liberados exitosamente")
        } catch (e: Exception) {
            Log.e("MIA_IA", "Error al cerrar LlmInference", e)
        }
        scope.cancel()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
