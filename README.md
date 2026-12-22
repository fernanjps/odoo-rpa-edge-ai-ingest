# Prototipo RPA Asistido por Edge AI para Integración Documental en Odoo 19 Community (SRI Ecuador)

Proyecto Integrador de Ingeniería en Tecnologías de la Información (**ULEAM — 2026**).  
**Autores:** Fernando Javier Piguave Sacido · Jimmy Santiago Alvarado Chávez  
**Tutor:** Ing. Willian Zamora Mero

---

## Arquitectura Física Distribuida (Edge-to-ERP sobre Tailscale / WireGuard)

El sistema automatiza la captura, extracción híbrida, inferencia semántica local, validación neuro-simbólica y asentamiento contable de **facturas de compra (`in_invoice`), facturas de venta (`out_invoice`) y notas de crédito (`in_refund` / `out_refund`, código SRI `04`)** en **Odoo 19 Community**, operando **100% on-premise** sobre **3 nodos físicos funcionales** interconectados por **Tailscale VPN Mesh (WireGuard)** — garantizando Soberanía del Dato (**LOPDP Ecuador**), controles alineados a **ISO/IEC 27001 / 27002** y **$0.00 USD** en APIs externas.

![Arquitectura Distribuida Edge-to-ERP](docs/figuras/Figura_02_Arquitectura_Distribuida.png)

### Componentes del Ecosistema
1. **Nodo 1 — Servidor ERP y Orquestación (HP 14, x86_64):** Odoo 19 Community + PostgreSQL (`account.move`, `product.product` en `es_EC`, producto de contingencia `ID 59`, `base.automation #1`, acción contextual `#463`) y orquestador **n8n Self-Hosted (15 nodos)**.
2. **Nodo 2 — Microservicio de Extracción Documental y Benchmark (Laptop, x86_64):** Servidor REST en `Python / Flask` con extracción híbrida de dos niveles (`PyMuPDF` vectorial para RIDE digitales `< 10 ms` + fallback `Tesseract OCR` para escaneos + parser nativo `XML SRI`) y suite experimental `benchmark_50_facturas.py`.
3. **Nodo 3 — Inferencia Perimetral Edge AI (Samsung S25 Ultra, ARM64 NPU/GPU):** Servidor nativo en `Kotlin / Ktor` ejecutando **Google AI Edge / MediaPipe** con el modelo cuantizado **Gemma 3n (INT4)**, control de concurrencia `Mutex`, temperatura `0.1f` y purga determinista de `KV-Cache` (`session.close()`).

---

## Resultados Experimentales (Lotes Escalonados n = 10, 25 y 50)

Validación automatizada de extremo a extremo contra manifiesto de verdad de referencia (*Ground Truth CSV*) en entorno Sandbox (25 Compras `FACTU`, 15 Ventas `INV`, 6 NC Compra y 4 NC Venta, con claves de acceso SRI de 49 dígitos Módulo 11, IVA 15% y 0%, y plazos de crédito 15/30/45 días):

| Lote de Prueba | Éxito en Odoo | Clave / Total / Productos | Media (s) | Mediana (s) | P95 (s) | Desv. Est. (s) | Ahorro vs. 180 s manual |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Lote 1 (n = 10)** | 10/10 (100%) | 100.0% | 26.26 | 24.71 | 31.29 | 3.21 | **85.41%** |
| **Lote 2 (n = 25)** | 25/25 (100%) | 100.0% | 27.44 | 25.71 | 35.00 | 4.38 | **84.76%** |
| **Lote 3 (n = 50)** | **50/50 (100%)** | **100.0%** | **27.93** | **27.23** | **34.47** | **4.58** | **84.48%** *(IC 95%: ±1.27 s)* |

![Latencia End-to-End 50 Comprobantes SRI](docs/figuras/Figura_11_Latencia_50_Facturas.png)

![Comparativa de Escalabilidad y Desglose SRI](docs/figuras/Figura_12_Comparativa_Escalabilidad.png)

---

## Estructura del Repositorio

```text
├── Flujo_Ingesta_Odoo_15_Nodos.json   # Flujo n8n completo de 15 nodos (con Capa Neuro-Simbólica SRI)
├── OCR_Server/
│   └── app.py                         # Microservicio Flask híbrido (PyMuPDF + Tesseract OCR + XML SRI)
├── edge-ai-service/                   # App Android Kotlin/Ktor + MediaPipe LLM Inference (ARM64)
├── dataset-samples/                   # Manifiesto Ground Truth y muestras sintéticas RIDE SRI (LOPDP)
├── docs/figuras/                      # Diagrama de arquitectura y gráficas experimentales (300 DPI)
├── generar_lote_50_facturas.py        # Generador sintético de 50 comprobantes RIDE SRI (Módulo 11)
├── benchmark_50_facturas.py           # Motor de pruebas automatizado y cálculo estadístico End-to-End
├── generar_figuras_tesis.py           # Reproductor de figuras académicas desde resultados_benchmark.csv
├── resultados_benchmark.csv           # Resultados reales verificados de la corrida completa (n = 50)
└── .env.example                       # Plantilla segura de variables de entorno (sin secretos)
```

---

## Guía Rápida de Reproducción

1. **Modelo Edge AI:** Colocar el modelo cuantizado **Gemma 3n** (`.task` o `.litertlm`) en el directorio `Download` o almacenamiento privado de la app Android (`edge-ai-service`) e iniciar el servicio Ktor en el puerto `8080`.
2. **Servidor de Extracción Documental (`OCR_Server`):**
   ```bash
   python OCR_Server/app.py
   ```
3. **Importar Flujo en n8n:** Importar `Flujo_Ingesta_Odoo_15_Nodos.json` en tu instancia local de n8n y configurar las credenciales XML-RPC de Odoo 19.
4. **Configurar Variables de Entorno y Ejecutar Benchmark:**
   ```bash
   # Copiar .env.example y definir ODOO_URL, ODOO_DB, ODOO_USER y ODOO_API_KEY
   python generar_lote_50_facturas.py
   python benchmark_50_facturas.py --limit 50 --delay 3
   ```
