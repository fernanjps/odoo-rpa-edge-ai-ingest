import argparse
import base64
import csv
import math
import os
import statistics
import time
import xmlrpc.client

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ODOO_URL = os.getenv("ODOO_URL", "http://100.67.173.80:8069")
ODOO_DB = os.getenv("ODOO_DB", "tesis_db_final")
ODOO_USER = os.getenv("ODOO_USER", "admin@empresa.example.com")
ODOO_KEY = os.getenv("ODOO_API_KEY", "")  # Definir en variable de entorno ODOO_API_KEY

LOTE_DIR = os.path.join(BASE_DIR, "lote_50_facturas")
MANIFEST_PATH = os.path.join(LOTE_DIR, "manifest_50_facturas.csv")
RESULTS_PATH = os.path.join(BASE_DIR, "resultados_benchmark.csv")


def connect_odoo():
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_KEY, {})
    assert uid, "Fallo de autenticacion XML-RPC en Odoo"
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
    return uid, models


def percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def main():
    parser = argparse.ArgumentParser(description="Benchmark de latencia y precision RPA+IA (Odoo + n8n) sobre lote de 50 facturas")
    parser.add_argument("--start", type=int, default=1, help="Indice inicial 1-based en el manifiesto (default: 1)")
    parser.add_argument("--limit", type=int, default=50, help="Numero maximo de facturas a procesar (default: 50)")
    parser.add_argument("--delay", type=float, default=2.0, help="Pausa en segundos entre facturas (default: 2.0)")
    parser.add_argument("--timeout", type=float, default=90.0, help="Timeout maximo por factura en segundos (default: 90.0)")
    parser.add_argument("--dry-run", action="store_true", help="Valida manifiesto, PDFs y conexion Odoo sin crear registros")
    args = parser.parse_args()

    assert os.path.exists(MANIFEST_PATH), f"No se encuentra el manifiesto: {MANIFEST_PATH}"
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        all_rows = list(csv.DictReader(f))
    start_idx = max(0, args.start - 1)
    rows = all_rows[start_idx : start_idx + args.limit]

    uid, models = connect_odoo()
    print(f"[OK] Conectado a Odoo ({ODOO_DB}) como UID={uid}. Facturas en cola: {len(rows)}")

    if args.dry_run:
        missing = [r["archivo"] for r in rows if not os.path.exists(os.path.join(LOTE_DIR, r["archivo"]))]
        assert not missing, f"Faltan archivos PDF: {missing}"
        print(f"[DRY-RUN OK] {len(rows)} PDFs verificados en {LOTE_DIR}. Listo para ejecutar sin --dry-run.")
        return

    results = []
    latencies = []
    success_count = 0
    exact_prod_count = 0

    for idx, row in enumerate(rows, start=1):
        pdf_file = os.path.join(LOTE_DIR, row["archivo"])
        with open(pdf_file, "rb") as pf:
            b64_pdf = base64.b64encode(pf.read()).decode("ascii")

        expected_pids = sorted(int(x) for x in row["product_ids"].split(";") if x)
        expected_total = float(row["total"])
        expected_clave = row["clave_acceso"]

        # 1. Crear borrador account.move en Odoo
        move_id = models.execute_kw(
            ODOO_DB, uid, ODOO_KEY, "account.move", "create",
            [{"move_type": row["move_type"]}]
        )

        # 2. Adjuntar PDF (dispara base.automation ID 1 -> n8n) y medir tiempo
        t0 = time.perf_counter()
        models.execute_kw(
            ODOO_DB, uid, ODOO_KEY, "ir.attachment", "create",
            [{
                "name": row["archivo"],
                "type": "binary",
                "datas": b64_pdf,
                "res_model": "account.move",
                "res_id": move_id,
                "mimetype": "application/pdf",
            }]
        )

        status = "TIMEOUT"
        actual_total = 0.0
        actual_clave = ""
        actual_pids = []
        latency = args.timeout

        while (time.perf_counter() - t0) < args.timeout:
            rec = models.execute_kw(
                ODOO_DB, uid, ODOO_KEY, "account.move", "read",
                [[move_id]], {"fields": ["invoice_line_ids", "l10n_ec_sri_access_key", "amount_total"]}
            )[0]
            line_ids = rec.get("invoice_line_ids") or []
            clave = rec.get("l10n_ec_sri_access_key") or ""
            if line_ids and clave:
                latency = time.perf_counter() - t0
                actual_total = float(rec.get("amount_total") or 0.0)
                actual_clave = str(clave).strip()
                lines = models.execute_kw(
                    ODOO_DB, uid, ODOO_KEY, "account.move.line", "read",
                    [line_ids], {"fields": ["product_id"]}
                )
                actual_pids = sorted(
                    ln["product_id"][0] for ln in lines if ln.get("product_id")
                )
                status = "OK"
                break
            time.sleep(1.0)

        clave_match = (actual_clave == expected_clave)
        total_match = abs(actual_total - expected_total) <= 0.10
        expected_names = sorted(x.strip().lower() for x in row["productos"].split(";") if x.strip())
        actual_names = []
        if status == "OK" and actual_pids:
            prods_info = models.execute_kw(
                ODOO_DB, uid, ODOO_KEY, "product.product", "read",
                [actual_pids], {"fields": ["id", "name"], "context": {"lang": "es_EC"}}
            )
            name_by_id = {p["id"]: str(p["name"]).strip().lower() for p in prods_info}
            actual_names = sorted(name_by_id.get(pid, "") for pid in actual_pids)
        prod_match = (actual_names == expected_names) and (59 not in actual_pids) and len(actual_pids) > 0

        if status == "OK":
            latencies.append(latency)
            success_count += 1
            if prod_match:
                exact_prod_count += 1

        print(
            f"[{idx:02d}/{len(rows)}] {row['archivo']} | {status} | {latency:.2f}s | "
            f"ClaveOK={clave_match} | TotalOK={total_match} | ProdOK={prod_match}"
        )

        results.append({
            "idx": idx,
            "archivo": row["archivo"],
            "move_type": row["move_type"],
            "odoo_move_id": move_id,
            "status": status,
            "latencia_seg": f"{latency:.3f}",
            "clave_match": clave_match,
            "total_esperado": f"{expected_total:.2f}",
            "total_odoo": f"{actual_total:.2f}",
            "total_match": total_match,
            "pids_esperados": ";".join(map(str, expected_pids)),
            "pids_odoo": ";".join(map(str, actual_pids)),
            "prod_match": prod_match,
        })

        if idx < len(rows) and args.delay > 0:
            time.sleep(args.delay)

    with open(RESULTS_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    print("\n=== RESUMEN ESTADISTICO BENCHMARK ===")
    print(f"Total procesadas: {len(rows)}")
    print(f"Exito (asentadas en Odoo): {success_count}/{len(rows)} ({100.0 * success_count / len(rows):.1f}%)")
    print(f"Homologacion exacta de productos: {exact_prod_count}/{len(rows)} ({100.0 * exact_prod_count / len(rows):.1f}%)")
    if latencies:
        print(f"Latencia media:   {statistics.mean(latencies):.2f} s")
        print(f"Latencia mediana: {statistics.median(latencies):.2f} s")
        print(f"Latencia P95:     {percentile(latencies, 95):.2f} s")
        if len(latencies) > 1:
            print(f"Desv. estandar:   {statistics.stdev(latencies):.2f} s")
    print(f"Resultados guardados en: {RESULTS_PATH}")


if __name__ == "__main__":
    main()
