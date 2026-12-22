import csv
import os
import random
import xmlrpc.client
from datetime import date, timedelta
import pymupdf

# Configuracion Odoo
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ODOO_URL = os.getenv("ODOO_URL", "http://100.67.173.80:8069")
ODOO_DB = os.getenv("ODOO_DB", "tesis_db_final")
ODOO_USER = os.getenv("ODOO_USER", "admin@empresa.example.com")
ODOO_KEY = os.getenv("ODOO_API_KEY", "")  # Definir en variable de entorno ODOO_API_KEY

OUT_DIR = os.path.join(BASE_DIR, "lote_50_facturas")
MANIFEST_PATH = os.path.join(OUT_DIR, "manifest_50_facturas.csv")

# Emisores sinteticos de sandbox (cumplimiento LOPDP)
PROVEEDORES_SANDBOX = [
    {"name": "DISTRIBUIDORA MOBILIARIA PACIFICO S.A.", "ruc": "1391845210001", "dir": "Av. 4 de Noviembre y Calle 15 - Manta", "tel": "052990101", "email": "facturacion@pacificosandbox.ec"},
    {"name": "OFICINAS Y EQUIPOS ANDINOS CIA. LTDA.", "ruc": "1792341567001", "dir": "Av. Amazonas N34-120 - Quito", "tel": "022990202", "email": "ventas@andinosandbox.ec"},
    {"name": "COMERCIALIZADORA GUAYAS CORP S.A.", "ruc": "0993124589001", "dir": "Av. Francisco de Orellana Km 4 - Guayaquil", "tel": "042990303", "email": "sri@guayassandbox.ec"},
    {"name": "SOLUCIONES ERGONOMICAS MANABI S.A.", "ruc": "1390456712001", "dir": "Via Manta - Rocafuerte Km 2 - Manta", "tel": "052990404", "email": "contabilidad@manabisandbox.ec"},
    {"name": "IMPORTADORA TECH & DESK ECUADOR S.A.", "ruc": "1791987654001", "dir": "Av. 12 de Octubre N24-50 - Quito", "tel": "022990505", "email": "facturas@techdesksandbox.ec"},
]

CLIENTES_SANDBOX = [
    {"name": "CORPORACION COSTA AZUL S.A.", "ruc": "1391778899001", "dir": "Manta - Manabi", "tel": "0990001101", "email": "pagos@costaazulsandbox.ec"},
    {"name": "ESTUDIO ARQUITECTONICO SIERRA CIA. LTDA.", "ruc": "1792665544001", "dir": "Quito - Pichincha", "tel": "0990002202", "email": "admin@sierrasandbox.ec"},
    {"name": "SERVICIOS LOGISTICOS DEL LITORAL S.A.", "ruc": "0992887766001", "dir": "Guayaquil - Guayas", "tel": "0990003303", "email": "compras@litoralsandbox.ec"},
    {"name": "CONSULTORA DIGITAL PORTOVIEJO S.A.", "ruc": "1391554433001", "dir": "Portoviejo - Manabi", "tel": "0990004404", "email": "tesoreria@portoviejosandbox.ec"},
    {"name": "FERNANDEZ MENDOZA CARLOS ALBERTO (SANDBOX)", "ruc": "1310458921001", "dir": "Manta - Manabi", "tel": "0990005505", "email": "cfernandez@sandbox.ec"},
]

EMPRESA_PROPIA = {
    "name": "EC COMPANY S.A.",
    "ruc": "2222222222001",
    "dir": "Av. Malecon Escenico 105 - Manta, Ecuador",
    "tel": "052990999",
    "email": "facturacion@company.ecexample.com",
}

MOTIVOS_NC = [
    "Devolucion parcial de mercaderia por defecto de fabrica",
    "Descuento comercial aplicado posterior a la emision",
    "Ajuste por diferencia en cantidad entregada",
    "Anulacion parcial de items no despachados",
]


def modulo11_sri(digits48: str) -> str:
    """Calcula el digito verificador Modulo 11 oficial del SRI (49no digito)."""
    weights = [2, 3, 4, 5, 6, 7]
    total = sum(int(d) * weights[i % 6] for i, d in enumerate(reversed(digits48)))
    rem = 11 - (total % 11)
    if rem == 11:
        return "0"
    if rem == 10:
        return "1"
    return str(rem)


def generar_clave_acceso(fecha: date, tipo_sri: str, ruc_emisor: str, estab: str, pto: str, sec_num: int, idx: int) -> str:
    fecha_str = fecha.strftime("%d%m%Y")
    ruc13 = ruc_emisor.zfill(13)[:13]
    ambiente = "1"  # 1 = Pruebas (Sandbox)
    serie = f"{estab}{pto}"  # 6 digitos
    sec9 = f"{sec_num:09d}"
    cod_num = f"{(10000000 + idx * 7919) % 99999999:08d}"
    tipo_emision = "1"
    base48 = f"{fecha_str}{tipo_sri}{ruc13}{ambiente}{serie}{sec9}{cod_num}{tipo_emision}"
    assert len(base48) == 48, f"Base clave invalida: {len(base48)}"
    return base48 + modulo11_sri(base48)


def fetch_odoo_products():
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_KEY, {})
    assert uid, "No se pudo autenticar con Odoo"
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
    prods = models.execute_kw(
        ODOO_DB, uid, ODOO_KEY, "product.product", "search_read",
        [[["id", "!=", 59], ["list_price", ">", 0]]],
        {"fields": ["id", "name", "default_code", "list_price"], "context": {"lang": "es_EC"}}
    )
    # Filtrar productos con nombre y precio validos
    valid = [p for p in prods if p.get("name") and float(p.get("list_price", 0)) > 0]
    assert len(valid) >= 10, f"Pocos productos validos en Odoo: {len(valid)}"
    return valid


def draw_barcode(page, rect: pymupdf.Rect, seed_str: str):
    """Dibuja un codigo de barras vectorial nitido estilo RIDE SRI."""
    x = rect.x0 + 2
    max_x = rect.x1 - 2
    y0, y1 = rect.y0 + 2, rect.y1 - 2
    rng = random.Random(seed_str)
    while x < max_x - 3:
        w = rng.choice([1.0, 1.5, 2.2, 3.0])
        gap = rng.choice([1.0, 1.5, 2.0])
        if x + w > max_x:
            break
        page.draw_rect(pymupdf.Rect(x, y0, x + w, y1), color=(0, 0, 0), fill=(0, 0, 0), width=0)
        x += w + gap


def render_ride_pdf(data: dict, pdf_path: str):
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)  # A4

    black = (0, 0, 0)
    gray_header = (0.42, 0.42, 0.42)
    light_bg = (0.95, 0.95, 0.95)
    white = (1, 1, 1)

    # --- BLOQUE SUPERIOR IZQUIERDO: EMISOR ---
    page.draw_rect(pymupdf.Rect(30, 30, 305, 130), color=black, width=0.8)
    page.insert_text((38, 50), data["emisor_name"][:38], fontname="hebo", fontsize=10.5, color=black)
    page.insert_text((38, 66), data["emisor_dir"][:48], fontname="helv", fontsize=8, color=black)
    page.insert_text((38, 80), f"Telefonos: {data['emisor_tel']}   Email: {data['emisor_email'][:28]}", fontname="helv", fontsize=7.5, color=black)
    page.insert_text((38, 96), f"R.U.C. : {data['emisor_ruc']}", fontname="hebo", fontsize=9, color=black)
    page.insert_text((38, 114), "Obligado a llevar Contabilidad: SI", fontname="helv", fontsize=8, color=black)

    # --- BLOQUE SUPERIOR DERECHO: TIPO DOC + SRI + CLAVE ACCESO ---
    titulo_doc = "NOTA DE CREDITO" if data["tipo_sri"] == "04" else "FACTURA"
    page.insert_text((318, 46), f"{titulo_doc} No. {data['secuencial']}", fontname="hebo", fontsize=11, color=black)

    page.draw_rect(pymupdf.Rect(315, 54, 565, 178), color=black, width=0.8)
    page.insert_text((322, 68), "Ambiente: Pruebas (Sandbox)", fontname="helv", fontsize=8, color=black)
    page.insert_text((465, 68), "Emision: Normal", fontname="helv", fontsize=8, color=black)
    page.insert_text((322, 84), "Clave de Acceso", fontname="hebo", fontsize=8.5, color=black)

    draw_barcode(page, pymupdf.Rect(322, 90, 558, 132), data["clave_acceso"])
    page.insert_text((322, 146), data["clave_acceso"], fontname="cour", fontsize=7.6, color=black)
    page.insert_text((322, 164), f"Tipo Comprobante SRI: {data['tipo_sri']} ({data['move_type']})", fontname="helv", fontsize=7.5, color=black)

    # --- BLOQUE CLIENTE / TRANSACCION ---
    page.draw_rect(pymupdf.Rect(30, 188, 565, 255), color=black, width=0.8)
    convenio = "Contado" if data["plazo_dias"] == 0 else f"Credito {data['plazo_dias']} dias"
    page.insert_text((38, 204), f"Fecha de Emision : {data['fecha_emision']}", fontname="helv", fontsize=8.5, color=black)
    page.insert_text((320, 204), f"Convenio pago : {convenio}", fontname="hebo", fontsize=8.5, color=black)
    page.insert_text((38, 220), f"Cliente : {data['cliente_name'][:52]}", fontname="helv", fontsize=8.5, color=black)
    page.insert_text((38, 235), f"RUC/CI : {data['cliente_ruc']}", fontname="helv", fontsize=8.5, color=black)
    page.insert_text((260, 235), f"Fecha Vencimiento : {data['fecha_vencimiento']}", fontname="helv", fontsize=8.5, color=black)
    page.insert_text((38, 249), f"Direccion : {data['cliente_dir']}", fontname="helv", fontsize=8, color=black)

    # --- TABLA DE DETALLES ---
    y_tbl = 270
    col_x = [30, 105, 345, 405, 485, 565]
    headers = ["CODIGO", "DESCRIPCION", "CANT.", "PRECIO UNIT.", "TOTAL"]
    page.draw_rect(pymupdf.Rect(col_x[0], y_tbl, col_x[-1], y_tbl + 20), color=black, fill=gray_header, width=0.6)
    for i, h in enumerate(headers):
        page.insert_text((col_x[i] + 5, y_tbl + 13), h, fontname="hebo", fontsize=8, color=white)

    y_row = y_tbl + 20
    for item in data["items"]:
        row_h = 20
        page.draw_rect(pymupdf.Rect(col_x[0], y_row, col_x[-1], y_row + row_h), color=(0.75, 0.75, 0.75), width=0.4)
        page.insert_text((col_x[0] + 5, y_row + 13), str(item["codigo"])[:12], fontname="helv", fontsize=8, color=black)
        page.insert_text((col_x[1] + 5, y_row + 13), str(item["nombre"])[:42], fontname="helv", fontsize=8, color=black)
        page.insert_text((col_x[2] + 8, y_row + 13), f"{item['cantidad']:.2f}", fontname="helv", fontsize=8, color=black)
        page.insert_text((col_x[3] + 10, y_row + 13), f"{item['precio_unitario']:.2f}", fontname="helv", fontsize=8, color=black)
        page.insert_text((col_x[4] + 10, y_row + 13), f"{item['total_linea']:.2f}", fontname="helv", fontsize=8, color=black)
        y_row += row_h

    # --- BLOQUE INFERIOR IZQUIERDO: INFORMACION ADICIONAL Y FORMA DE PAGO ---
    y_bot = max(y_row + 30, 460)
    page.draw_rect(pymupdf.Rect(30, y_bot, 330, y_bot + 18), color=black, fill=gray_header, width=0.6)
    page.insert_text((115, y_bot + 12), "Informacion Adicional", fontname="hebo", fontsize=8.5, color=white)

    info_h = 105 if data["tipo_sri"] == "04" else 82
    page.draw_rect(pymupdf.Rect(30, y_bot + 18, 330, y_bot + 18 + info_h), color=black, width=0.7)
    page.insert_text((38, y_bot + 33), f"Codigo Cliente: {data['codigo_cliente']}", fontname="helv", fontsize=8, color=black)
    page.insert_text((38, y_bot + 47), f"Telefono: {data['cliente_tel']}", fontname="helv", fontsize=8, color=black)
    page.insert_text((38, y_bot + 61), f"Email: {data['cliente_email']}", fontname="helv", fontsize=8, color=black)
    page.insert_text((38, y_bot + 75), f"RUC Emisor: {data['emisor_ruc']}", fontname="helv", fontsize=8, color=black)
    if data["tipo_sri"] == "04":
        page.insert_text((38, y_bot + 90), f"Doc. Modificado: {data['doc_modificado']}", fontname="hebo", fontsize=7.8, color=black)
        page.insert_text((38, y_bot + 104), f"Motivo: {data['motivo'][:48]}", fontname="helv", fontsize=7.5, color=black)

    # Tabla Forma de Pago
    y_fp = y_bot + 18 + info_h + 10
    fp_cols = [30, 195, 245, 285, 330]
    fp_headers = ["Forma de Pago", "Valor", "Plazo", "Tiempo"]
    page.draw_rect(pymupdf.Rect(fp_cols[0], y_fp, fp_cols[-1], y_fp + 18), color=black, fill=light_bg, width=0.6)
    for i, fh in enumerate(fp_headers):
        page.insert_text((fp_cols[i] + 4, y_fp + 12), fh, fontname="hebo", fontsize=7.5, color=black)

    page.draw_rect(pymupdf.Rect(fp_cols[0], y_fp + 18, fp_cols[-1], y_fp + 44), color=black, width=0.6)
    page.insert_text((fp_cols[0] + 4, y_fp + 30), data["forma_pago_texto"][:30], fontname="helv", fontsize=7.3, color=black)
    page.insert_text((fp_cols[0] + 4, y_fp + 40), f"Codigo SRI: {data['forma_pago_codigo']}", fontname="helv", fontsize=7, color=black)
    page.insert_text((fp_cols[1] + 6, y_fp + 33), f"{data['total']:.2f}", fontname="helv", fontsize=8, color=black)
    page.insert_text((fp_cols[2] + 10, y_fp + 33), str(data["plazo_dias"]), fontname="helv", fontsize=8, color=black)
    page.insert_text((fp_cols[3] + 8, y_fp + 33), "Dias", fontname="helv", fontsize=8, color=black)

    # --- BLOQUE INFERIOR DERECHO: TOTALES ---
    y_tot = y_bot
    tot_rows = [
        ("SUBTOTAL :", f"{data['subtotal']:.2f}"),
        ("DESCUENTO :", "0.00"),
        ("TARIFA 0% :", f"{data['tarifa_0']:.2f}"),
        ("TARIFA 15% :", f"{data['tarifa_15']:.2f}"),
        ("ICE :", "0.00"),
        ("I.V.A. 15% :", f"{data['iva']:.2f}"),
    ]
    for idx_r, (lbl, val) in enumerate(tot_rows):
        ry = y_tot + idx_r * 19
        page.draw_rect(pymupdf.Rect(455, ry, 565, ry + 19), color=(0.85, 0.85, 0.85), fill=light_bg, width=0.4)
        page.insert_text((365, ry + 13), lbl, fontname="helv", fontsize=8.5, color=black)
        page.insert_text((485, ry + 13), val, fontname="helv", fontsize=8.5, color=black)

    y_final_tot = y_tot + len(tot_rows) * 19 + 4
    page.draw_line((365, y_final_tot - 2), (565, y_final_tot - 2), color=black, width=0.8)
    page.insert_text((365, y_final_tot + 14), "TOTAL :", fontname="hebo", fontsize=10, color=black)
    page.insert_text((485, y_final_tot + 14), f"{data['total']:.2f}", fontname="hebo", fontsize=10, color=black)

    doc.save(pdf_path)
    doc.close()


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    rng = random.Random(20261209)
    products = fetch_odoo_products()
    print(f"Productos reales cargados desde Odoo (es_EC): {len(products)}")

    # Planificacion exacta de 50 documentos:
    # 1..25: Compras (in_invoice) -> FACTU
    # 26..40: Ventas (out_invoice) -> INV
    # 41..46: Notas de Credito Compra (in_refund) -> FACTU
    # 47..50: Notas de Credito Venta (out_refund) -> INV
    specs = []
    for i in range(1, 26):
        specs.append(("in_invoice", "FACTU", "01", i))
    for i in range(26, 41):
        specs.append(("out_invoice", "INV", "01", i))
    for i in range(41, 47):
        specs.append(("in_refund", "FACTU", "04", i))
    for i in range(47, 51):
        specs.append(("out_refund", "INV", "04", i))

    base_date = date(2026, 11, 1)
    compras_sec = []
    ventas_sec = []
    manifest_rows = []

    for move_type, diario, tipo_sri, idx in specs:
        es_venta = move_type.startswith("out_")
        emisor = EMPRESA_PROPIA if es_venta else PROVEEDORES_SANDBOX[(idx - 1) % len(PROVEEDORES_SANDBOX)]
        cliente = CLIENTES_SANDBOX[(idx - 1) % len(CLIENTES_SANDBOX)] if es_venta else EMPRESA_PROPIA

        fecha_em = base_date + timedelta(days=(idx % 38))
        plazo = rng.choice([0, 0, 15, 30, 45]) if tipo_sri == "01" else 0
        fecha_venc = fecha_em + timedelta(days=plazo)
        tiene_iva = (idx % 5 != 0)  # 80% con IVA 15%, 20% tarifa 0%

        estab, pto = ("001", "001") if es_venta else ("001", "002")
        sec_num = 1000 + idx
        secuencial = f"{estab}-{pto}-{sec_num:09d}"
        if move_type == "in_invoice":
            compras_sec.append(secuencial)
        elif move_type == "out_invoice":
            ventas_sec.append(secuencial)

        clave = generar_clave_acceso(fecha_em, tipo_sri, emisor["ruc"], estab, pto, sec_num, idx)

        num_items = rng.randint(1, 4)
        chosen = rng.sample(products, num_items)
        items = []
        subtotal = 0.0
        for p in chosen:
            qty = rng.randint(1, 5)
            unit_p = round(float(p["list_price"]), 2)
            line_tot = round(qty * unit_p, 2)
            subtotal = round(subtotal + line_tot, 2)
            items.append({
                "id": p["id"],
                "codigo": p["default_code"] or str(p["id"]),
                "nombre": p["name"],
                "cantidad": qty,
                "precio_unitario": unit_p,
                "total_linea": line_tot,
            })

        iva = round(subtotal * 0.15, 2) if tiene_iva else 0.0
        total = round(subtotal + iva, 2)
        tarifa_15 = subtotal if tiene_iva else 0.0
        tarifa_0 = 0.0 if tiene_iva else subtotal

        if plazo > 0:
            fp_cod = "20"
            fp_txt = "Otros con util. sist. financiero"
        elif idx % 4 == 0:
            fp_cod = "19"
            fp_txt = "Tarjeta de credito"
        else:
            fp_cod = "01"
            fp_txt = "Sin util. sistema financiero"

        doc_mod = ""
        motivo = ""
        if tipo_sri == "04":
            doc_mod = ventas_sec[(idx - 47) % len(ventas_sec)] if es_venta else compras_sec[(idx - 41) % len(compras_sec)]
            motivo = MOTIVOS_NC[idx % len(MOTIVOS_NC)]

        prefijo = {
            "in_invoice": "COMPRA",
            "out_invoice": "VENTA",
            "in_refund": "NC_COMPRA",
            "out_refund": "NC_VENTA",
        }[move_type]
        filename = f"{idx:02d}_{prefijo}_{secuencial}.pdf"
        pdf_path = os.path.join(OUT_DIR, filename)

        render_data = {
            "move_type": move_type,
            "tipo_sri": tipo_sri,
            "secuencial": secuencial,
            "clave_acceso": clave,
            "emisor_name": emisor["name"],
            "emisor_ruc": emisor["ruc"],
            "emisor_dir": emisor["dir"],
            "emisor_tel": emisor["tel"],
            "emisor_email": emisor["email"],
            "cliente_name": cliente["name"],
            "cliente_ruc": cliente["ruc"],
            "cliente_dir": cliente["dir"],
            "cliente_tel": cliente["tel"],
            "cliente_email": cliente["email"],
            "codigo_cliente": f"CLI-{idx:05d}",
            "fecha_emision": fecha_em.strftime("%Y-%m-%d"),
            "fecha_vencimiento": fecha_venc.strftime("%Y-%m-%d"),
            "plazo_dias": plazo,
            "forma_pago_codigo": fp_cod,
            "forma_pago_texto": fp_txt,
            "items": items,
            "subtotal": subtotal,
            "tarifa_0": tarifa_0,
            "tarifa_15": tarifa_15,
            "iva": iva,
            "total": total,
            "doc_modificado": doc_mod,
            "motivo": motivo,
        }
        render_ride_pdf(render_data, pdf_path)

        manifest_rows.append({
            "archivo": filename,
            "move_type": move_type,
            "diario_esperado": diario,
            "tipo_sri": tipo_sri,
            "ruc_emisor": emisor["ruc"],
            "ruc_cliente": cliente["ruc"],
            "secuencial": secuencial,
            "clave_acceso": clave,
            "fecha_emision": fecha_em.strftime("%Y-%m-%d"),
            "plazo_dias": plazo,
            "subtotal": f"{subtotal:.2f}",
            "iva": f"{iva:.2f}",
            "total": f"{total:.2f}",
            "product_ids": ";".join(str(it["id"]) for it in items),
            "productos": ";".join(it["nombre"] for it in items),
        })

    with open(MANIFEST_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)

    print(f"[OK] Generadas {len(manifest_rows)} facturas PDF en {OUT_DIR}")
    print(f"[OK] Manifiesto guardado en {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
