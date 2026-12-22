import csv
import math
import os
import statistics
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(BASE_DIR, "docs", "figuras")
CSV_PATH = os.path.join(BASE_DIR, "resultados_benchmark.csv")
os.makedirs(OUT_DIR, exist_ok=True)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.edgecolor"] = "#334155"
plt.rcParams["axes.linewidth"] = 0.9


def percentile(values, p):
    s = sorted(values)
    k = (len(s) - 1) * (p / 100.0)
    f, c = math.floor(k), math.ceil(k)
    return s[int(k)] if f == c else s[f] * (c - k) + s[c] * (k - f)


def generar_figura_02():
    fig, ax = plt.subplots(figsize=(14, 7.8), dpi=300)
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 7.8)
    ax.axis("off")
    fig.patch.set_facecolor("white")

    # Titulo principal
    ax.text(
        7.0, 7.42,
        "Arquitectura Física Distribuida Edge-to-ERP sobre Red Privada en Malla (Tailscale / WireGuard)",
        ha="center", va="center", fontsize=13.5, fontweight="bold", color="#0F172A"
    )
    ax.text(
        7.0, 7.08,
        "Procesamiento 100% On-Premise | Cumplimiento LOPDP & ISO/IEC 27001/27002 | $0.00 USD en APIs Cloud",
        ha="center", va="center", fontsize=9.5, color="#475569", style="italic"
    )

    # Perimetro de seguridad VPN Mesh
    outer = FancyBboxPatch(
        (0.25, 0.35), 13.5, 6.45,
        boxstyle="round,pad=0.08,rounding_size=0.18",
        linewidth=1.8, edgecolor="#1E40AF", facecolor="#F8FAFC", linestyle="--"
    )
    ax.add_patch(outer)
    ax.text(
        0.5, 6.58,
        "PERÍMETRO PRIVADO CIFRADO — VPN MESH TAILSCALE (PROTOCOLO WIREGUARD | SUBRED 100.x.y.z | CERO PUERTOS PÚBLICOS)",
        ha="left", va="center", fontsize=8.2, fontweight="bold", color="#1E40AF"
    )

    # ==========================================================
    # NODO 1 (IZQUIERDA): HP 14 — ERP + ORQUESTACION
    # ==========================================================
    nodo1 = FancyBboxPatch(
        (0.55, 0.65), 5.35, 5.65,
        boxstyle="round,pad=0.05,rounding_size=0.15",
        linewidth=1.5, edgecolor="#0F766E", facecolor="#F0FDFA"
    )
    ax.add_patch(nodo1)
    ax.text(3.22, 6.06, "NODO 1: SERVIDOR ERP Y ORQUESTACIÓN (HP 14 — x86_64)",
            ha="center", va="center", fontsize=9.2, fontweight="bold", color="#0F766E")
    ax.text(3.22, 5.82, "IP Privada Tailscale: 100.67.173.80 | Contenedores Docker (Bare-Metal)",
            ha="center", va="center", fontsize=8.0, color="#334155")

    # Caja 1A: Odoo 19 + PostgreSQL
    odoo_box = FancyBboxPatch(
        (0.82, 3.62), 4.82, 1.98,
        boxstyle="round,pad=0.04,rounding_size=0.12",
        linewidth=1.3, edgecolor="#6D28D9", facecolor="#FFFFFF"
    )
    ax.add_patch(odoo_box)
    ax.add_patch(FancyBboxPatch((0.82, 5.20), 4.82, 0.40, boxstyle="round,pad=0.02,rounding_size=0.08",
                                linewidth=0, facecolor="#6D28D9"))
    ax.text(3.23, 5.40, "Odoo 19 Community + PostgreSQL (:8069)",
            ha="center", va="center", fontsize=8.8, fontweight="bold", color="white")
    odoo_lines = [
        "• account.move: Compras (FACTU), Ventas (INV), NC (04)",
        "• Campos SRI: l10n_ec_sri_secuencial / access_key / payment",
        "• product.product: 50 ítems (es_EC) + Homologación ID 59",
        "• ir.attachment + res.partner + Chatter (mail.message)",
        "• base.automation (#1) & Acción contextual (#463)"
    ]
    for i, txt in enumerate(odoo_lines):
        ax.text(0.95, 4.98 - i * 0.28, txt, ha="left", va="center", fontsize=7.6, color="#1E293B")

    # Caja 1B: n8n (15 nodos)
    n8n_box = FancyBboxPatch(
        (0.82, 0.90), 4.82, 2.02,
        boxstyle="round,pad=0.04,rounding_size=0.12",
        linewidth=1.3, edgecolor="#EA580C", facecolor="#FFFFFF"
    )
    ax.add_patch(n8n_box)
    ax.add_patch(FancyBboxPatch((0.82, 2.52), 4.82, 0.40, boxstyle="round,pad=0.02,rounding_size=0.08",
                                linewidth=0, facecolor="#EA580C"))
    ax.text(3.23, 2.72, "Orquestador RPA n8n Self-Hosted — 15 Nodos (:5678)",
            ha="center", va="center", fontsize=8.8, fontweight="bold", color="white")
    n8n_lines = [
        "• Webhook + Descargar_Adjunto_Odoo + Preparar_Payload",
        "• Buscar_Producto_Odoo (es_EC) + Buscar/Registrar Proveedor",
        "• Normalizar_Esquema_SRI (JS): Capa Neuro-Simbólica,",
        "  reconciliación aritmética, IVA 15%/0% y plazos de crédito",
        "• ¿Producto_Valido? -> Asentar XML-RPC o Alerta Chatter"
    ]
    for i, txt in enumerate(n8n_lines):
        ax.text(0.95, 2.30 - i * 0.28, txt, ha="left", va="center", fontsize=7.6, color="#1E293B")

    # Flechas internas Odoo <-> n8n
    ax.annotate("", xy=(2.15, 2.94), xytext=(2.15, 3.60),
                arrowprops=dict(arrowstyle="-|>", color="#6D28D9", lw=1.6))
    ax.text(2.05, 3.27, "Webhook POST\n(_id, move_type)", ha="right", va="center", fontsize=7.2, color="#6D28D9", fontweight="bold")

    ax.annotate("", xy=(4.30, 3.60), xytext=(4.30, 2.94),
                arrowprops=dict(arrowstyle="-|>", color="#EA580C", lw=1.6))
    ax.text(4.40, 3.27, "XML-RPC ORM\n(read / create / write)", ha="left", va="center", fontsize=7.2, color="#EA580C", fontweight="bold")

    # ==========================================================
    # BANDA CENTRAL: TUNEL WIREGUARD / TAILSCALE
    # ==========================================================
    vpn_band = FancyBboxPatch(
        (6.22, 1.00), 0.90, 5.05,
        boxstyle="round,pad=0.04,rounding_size=0.14",
        linewidth=1.4, edgecolor="#1D4ED8", facecolor="#DBEAFE"
    )
    ax.add_patch(vpn_band)
    ax.text(6.67, 3.52, "TÚNEL CIFRADO\nWIREGUARD\n(Tailscale Mesh)\n\nHTTP REST\nJSON / Binario",
            ha="center", va="center", fontsize=7.6, fontweight="bold", color="#1E3A8A", rotation=90)

    # ==========================================================
    # NODO 2 (DERECHA SUPERIOR): LAPTOP — EXTRACCION & BENCHMARK
    # ==========================================================
    nodo2 = FancyBboxPatch(
        (8.30, 3.72), 5.20, 2.58,
        boxstyle="round,pad=0.05,rounding_size=0.15",
        linewidth=1.5, edgecolor="#0369A1", facecolor="#F0F9FF"
    )
    ax.add_patch(nodo2)
    ax.add_patch(FancyBboxPatch((8.30, 5.88), 5.20, 0.42, boxstyle="round,pad=0.02,rounding_size=0.10",
                                linewidth=0, facecolor="#0369A1"))
    ax.text(10.90, 6.09, "NODO 2: EXTRACCIÓN DOCUMENTAL Y BENCHMARK (Laptop)",
            ha="center", va="center", fontsize=8.3, fontweight="bold", color="white")
    ax.text(10.90, 5.66, "IP Privada Tailscale: 100.77.219.60 | Python 3.12 + Flask (:5000)",
            ha="center", va="center", fontsize=7.8, color="#0369A1", fontweight="bold")
    n2_lines = [
        "• Endpoint POST /ocr (Multiformato: PDF, JPG/PNG, DOCX, XML)",
        "• Nivel 1 (PDF Digital RIDE): PyMuPDF vectorial (<10 ms, 0% error)",
        "• Nivel 2 (Escaneos): Tesseract OCR + preprocesamiento contraste",
        "• Parser Nativo XML SRI (Facturas 01 y Notas de Crédito 04)",
        "• Motor Experimental: benchmark_50_facturas.py (Ground Truth CSV)"
    ]
    for i, txt in enumerate(n2_lines):
        ax.text(8.46, 5.34 - i * 0.32, txt, ha="left", va="center", fontsize=7.4, color="#0F172A")

    # ==========================================================
    # NODO 3 (DERECHA INFERIOR): S25 ULTRA — EDGE AI ARM64
    # ==========================================================
    nodo3 = FancyBboxPatch(
        (8.30, 0.65), 5.20, 2.75,
        boxstyle="round,pad=0.05,rounding_size=0.15",
        linewidth=1.5, edgecolor="#047857", facecolor="#ECFDF5"
    )
    ax.add_patch(nodo3)
    ax.add_patch(FancyBboxPatch((8.30, 2.98), 5.20, 0.42, boxstyle="round,pad=0.02,rounding_size=0.10",
                                linewidth=0, facecolor="#047857"))
    ax.text(10.90, 3.19, "NODO 3: INFERENCIA PERIMETRAL EDGE AI (S25 Ultra — ARM64)",
            ha="center", va="center", fontsize=8.2, fontweight="bold", color="white")
    ax.text(10.90, 2.75, "IP Privada Tailscale: 100.100.192.27 | Kotlin / Ktor (:8080)",
            ha="center", va="center", fontsize=7.8, color="#047857", fontweight="bold")
    n3_lines = [
        "• SoC Heterogéneo ARM64 Octa-Core con aceleración NPU / GPU",
        "• Motor Google AI Edge / MediaPipe LLM Inference Engine",
        "• Modelo Local Cuantizado: Gemma 3n (INT4, 0% consumo Cloud)",
        "• Endpoint POST /api/extract -> Respuesta JSON + latency_ms",
        "• Estabilidad: Cerrojo Mutex, temp=0.1f, purga session.close()"
    ]
    for i, txt in enumerate(n3_lines):
        ax.text(8.46, 2.42 - i * 0.34, txt, ha="left", va="center", fontsize=7.4, color="#0F172A")

    # ==========================================================
    # FLECHAS ENTRE N8N Y NODOS 2 & 3 A TRAVES DEL TUNEL WIREGUARD
    # ==========================================================
    # n8n <-> VPN <-> Nodo 2 (OCR)
    ax.annotate("", xy=(6.20, 4.75), xytext=(5.66, 2.40),
                arrowprops=dict(arrowstyle="<|-|>", color="#0369A1", lw=1.7, connectionstyle="arc3,rad=-0.10"))
    ax.annotate("", xy=(8.27, 4.95), xytext=(7.15, 4.95),
                arrowprops=dict(arrowstyle="<|-|>", color="#0369A1", lw=1.8))
    ax.text(7.71, 5.34, "① /ocr", ha="center", va="center", fontsize=7.8, fontweight="bold",
            color="#0369A1", bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#0369A1", lw=0.8))

    # n8n <-> VPN <-> Nodo 3 (Edge AI)
    ax.annotate("", xy=(6.20, 1.85), xytext=(5.66, 1.85),
                arrowprops=dict(arrowstyle="<|-|>", color="#047857", lw=1.8))
    ax.annotate("", xy=(8.27, 1.85), xytext=(7.15, 1.85),
                arrowprops=dict(arrowstyle="<|-|>", color="#047857", lw=1.8))
    ax.text(7.71, 2.26, "② /api/extract", ha="center", va="center", fontsize=7.5, fontweight="bold",
            color="#047857", bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#047857", lw=0.8))

    out_path = os.path.join(OUT_DIR, "Figura_02_Arquitectura_Distribuida.png")
    plt.tight_layout(pad=0.3)
    plt.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] Generada: {out_path}")


def generar_figura_11(rows):
    idxs = [int(r["idx"]) for r in rows]
    lats = [float(r["latencia_seg"]) for r in rows]
    types = [r["move_type"] for r in rows]

    mean_v = statistics.mean(lats)
    med_v = statistics.median(lats)
    p95_v = percentile(lats, 95)
    std_v = statistics.stdev(lats)
    ci95 = 1.96 * std_v / math.sqrt(len(lats))

    fig, ax = plt.subplots(figsize=(13.2, 6.2), dpi=300)
    fig.patch.set_facecolor("white")

    # Bandas de fondo por tipo de comprobante
    ax.axvspan(0.5, 25.5, color="#EFF6FF", alpha=0.85, zorder=0)
    ax.axvspan(25.5, 40.5, color="#ECFDF5", alpha=0.85, zorder=0)
    ax.axvspan(40.5, 46.5, color="#FFF7ED", alpha=0.90, zorder=0)
    ax.axvspan(46.5, 50.5, color="#FAF5FF", alpha=0.90, zorder=0)

    # Etiquetas superiores de zonas
    ax.text(13.0, 52.8, "Compras (in_invoice — FACTU)\nn = 25 | μ = 28.04 s",
            ha="center", va="center", fontsize=8.3, fontweight="bold", color="#1D4ED8")
    ax.text(33.0, 52.8, "Ventas (out_invoice — INV)\nn = 15 | μ = 28.20 s",
            ha="center", va="center", fontsize=8.3, fontweight="bold", color="#047857")
    ax.text(43.5, 52.8, "NC Compra\nn = 6 | 29.25 s",
            ha="center", va="center", fontsize=7.8, fontweight="bold", color="#C2410C")
    ax.text(48.5, 52.8, "NC Venta\nn = 4 | 24.28 s",
            ha="center", va="center", fontsize=7.8, fontweight="bold", color="#7E22CE")

    # Linea continua base
    ax.plot(idxs, lats, color="#64748B", linewidth=1.3, alpha=0.75, zorder=2)

    # Puntos coloreados por categoria
    color_map = {
        "in_invoice": ("#2563EB", "o", "Factura de Compra (in_invoice)"),
        "out_invoice": ("#059669", "s", "Factura de Venta (out_invoice)"),
        "in_refund": ("#EA580C", "^", "Nota de Crédito Compra (in_refund)"),
        "out_refund": ("#9333EA", "D", "Nota de Crédito Venta (out_refund)"),
    }
    for mtype, (col, mk, lbl) in color_map.items():
        xs = [i for i, t in zip(idxs, types) if t == mtype]
        ys = [l for l, t in zip(lats, types) if t == mtype]
        ax.scatter(xs, ys, color=col, marker=mk, s=46, edgecolors="white", linewidth=0.7, label=lbl, zorder=4)

    # Lineas de referencia estadistica
    ax.axhline(mean_v, color="#0F172A", linestyle="--", linewidth=1.5, zorder=3,
               label=f"Media global: {mean_v:.2f} s (IC 95%: ±{ci95:.2f} s)")
    ax.axhline(med_v, color="#0D9488", linestyle=":", linewidth=1.5, zorder=3,
               label=f"Mediana: {med_v:.2f} s")
    ax.axhline(p95_v, color="#DC2626", linestyle="-.", linewidth=1.4, zorder=3,
               label=f"Percentil 95 (P95): {p95_v:.2f} s")

    # Anotaciones clave (pico #11 y cierre #50)
    ax.annotate("Pico máximo (#11: 49.33 s)\nCarga de 4 ítems",
                xy=(11, 49.33), xytext=(15.5, 47.0),
                arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.2),
                fontsize=8.2, fontweight="bold", color="#991B1B",
                bbox=dict(boxstyle="round,pad=0.25", fc="#FEF2F2", ec="#DC2626", lw=0.8))

    ax.annotate("Cierre lote (#50: 21.51 s)\nSin degradación térmica",
                xy=(50, 21.51), xytext=(39.2, 16.5),
                arrowprops=dict(arrowstyle="->", color="#6B21A8", lw=1.2),
                fontsize=8.2, fontweight="bold", color="#581C87",
                bbox=dict(boxstyle="round,pad=0.25", fc="#FAF5FF", ec="#9333EA", lw=0.8))

    # Caja de resumen en esquina inferior izquierda
    summary_txt = (
        "Validación Experimental (n = 50)\n"
        "• Asentadas en Odoo: 50/50 (100.0%)\n"
        "• Clave SRI / Total / Productos: 100.0%\n"
        f"• Desviación estándar (s): {std_v:.2f} s"
    )
    ax.text(1.4, 15.2, summary_txt, fontsize=8.3, color="#0F172A",
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#334155", lw=1.0, alpha=0.96), zorder=5)

    ax.set_xlim(0.2, 51.0)
    ax.set_ylim(13.0, 56.0)
    ax.set_xticks([1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50])
    ax.set_xlabel("Número secuencial de comprobante procesado en lote continuo (1 al 50)", fontsize=10, fontweight="bold", color="#0F172A")
    ax.set_ylabel("Latencia total End-to-End (segundos)", fontsize=10, fontweight="bold", color="#0F172A")
    ax.set_title("Comportamiento de Latencia End-to-End y Estabilidad Térmica sobre 50 Comprobantes SRI (Gemma 3n Edge ARM64)",
                 fontsize=11.8, fontweight="bold", color="#0F172A", pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.35, color="#94A3B8")
    ax.legend(loc="upper right", bbox_to_anchor=(0.995, 0.87), fontsize=7.9, frameon=True, facecolor="white", edgecolor="#CBD5E1", ncol=2)

    out_path = os.path.join(OUT_DIR, "Figura_11_Latencia_50_Facturas.png")
    plt.tight_layout()
    plt.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] Generada: {out_path}")


def generar_figura_12(rows):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.6), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.0]})
    fig.patch.set_facecolor("white")

    # --- PANEL A: Manual vs Lotes 10, 25, 50 ---
    labels_a = ["Digitación\nManual\n(Línea Base)", "RPA + Edge AI\nLote n = 10\n(100% éxito)",
                "RPA + Edge AI\nLote n = 25\n(100% éxito)", "RPA + Edge AI\nLote n = 50\n(100% éxito)"]
    means_a = [180.0, 26.26, 27.44, 27.93]
    stds_a = [0.0, 3.21, 4.38, 4.58]
    colors_a = ["#94A3B8", "#3B82F6", "#0EA5E9", "#059669"]

    bars_a = ax1.bar(labels_a, means_a, yerr=stds_a, capsize=5, width=0.56,
                     color=colors_a, edgecolor="#1E293B", linewidth=0.9,
                     error_kw=dict(ecolor="#0F172A", lw=1.3), zorder=3)

    ax1.axhline(54.0, color="#DC2626", linestyle="--", linewidth=1.3, zorder=2,
                label="Meta de aceptación (≤ 54.0 s | -70% tiempo)")

    for i, (bar, val, sd) in enumerate(zip(bars_a, means_a, stds_a)):
        cx = bar.get_x() + bar.get_width() / 2.0
        if i == 0:
            ax1.text(cx, val + 4.5, f"{val:.1f} s\n(3.0 min)", ha="center", va="bottom",
                     fontsize=8.8, fontweight="bold", color="#334155")
        else:
            red = (1.0 - val / 180.0) * 100.0
            ax1.text(cx, val + sd + 4.5, f"{val:.2f} s (±{sd:.2f} s)\n-{red:.2f}%",
                     ha="center", va="bottom", fontsize=8.4, fontweight="bold", color="#0F172A",
                     bbox=dict(boxstyle="round,pad=0.22", fc="#F0FDF4", ec="#16A34A", lw=0.8))

    ax1.set_ylim(0, 210)
    ax1.set_ylabel("Tiempo promedio por documento (segundos)", fontsize=9.5, fontweight="bold", color="#0F172A")
    ax1.set_title("A) Eficiencia y Escalabilidad: Manual vs. Lotes RPA + Edge AI",
                  fontsize=10.5, fontweight="bold", color="#0F172A", pad=10)
    ax1.grid(axis="y", linestyle="--", alpha=0.35, color="#94A3B8")
    ax1.legend(loc="upper right", fontsize=8.2, frameon=True, facecolor="white")
    ax1.tick_params(axis="x", labelsize=8.6)

    # --- PANEL B: Desglose por tipo de comprobante en n = 50 ---
    by_type = {}
    for r in rows:
        by_type.setdefault(r["move_type"], []).append(float(r["latencia_seg"]))

    order = [
        ("in_invoice", "Compras\n(in_invoice / FACTU)\nn = 25", "#2563EB"),
        ("out_invoice", "Ventas\n(out_invoice / INV)\nn = 15", "#059669"),
        ("in_refund", "NC Compra\n(in_refund / SRI 04)\nn = 6", "#EA580C"),
        ("out_refund", "NC Venta\n(out_refund / SRI 04)\nn = 4", "#9333EA"),
    ]
    y_pos = np.arange(len(order))
    b_labels = [o[1] for o in order]
    b_means = [statistics.mean(by_type[o[0]]) for o in order]
    b_stds = [statistics.stdev(by_type[o[0]]) for o in order]
    b_mins = [min(by_type[o[0]]) for o in order]
    b_maxs = [max(by_type[o[0]]) for o in order]
    b_cols = [o[2] for o in order]

    bars_b = ax2.barh(y_pos, b_means, xerr=b_stds, capsize=4, height=0.52,
                      color=b_cols, edgecolor="#1E293B", linewidth=0.9,
                      error_kw=dict(ecolor="#0F172A", lw=1.3), zorder=3)
    ax2.axvline(27.93, color="#0F172A", linestyle="--", linewidth=1.3, zorder=2, label="Media global (27.93 s)")

    for i, (m, sd, mn, mx) in enumerate(zip(b_means, b_stds, b_mins, b_maxs)):
        ax2.text(m + sd + 0.9, i, f"{m:.2f} s\n(mín {mn:.1f} / máx {mx:.1f})",
                 va="center", ha="left", fontsize=8.1, fontweight="bold", color="#0F172A")

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(b_labels, fontsize=8.4)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 48.0)
    ax2.set_xlabel("Latencia media ± desv. estándar (segundos)", fontsize=9.5, fontweight="bold", color="#0F172A")
    ax2.set_title("B) Desglose por Tipo de Comprobante SRI (n = 50 | 100% Precisión)",
                  fontsize=10.5, fontweight="bold", color="#0F172A", pad=10)
    ax2.grid(axis="x", linestyle="--", alpha=0.35, color="#94A3B8")
    ax2.legend(loc="lower right", fontsize=8.2, frameon=True, facecolor="white")

    out_path = os.path.join(OUT_DIR, "Figura_12_Comparativa_Escalabilidad.png")
    plt.tight_layout(w_pad=2.2)
    plt.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] Generada: {out_path}")


def main():
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 50, f"Se esperaban 50 filas en CSV, encontradas {len(rows)}"
    generar_figura_02()
    generar_figura_11(rows)
    generar_figura_12(rows)


if __name__ == "__main__":
    main()
