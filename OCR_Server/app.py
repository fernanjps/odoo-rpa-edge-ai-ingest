from flask import Flask, request, jsonify
import pytesseract
from PIL import Image, ImageOps, ImageEnhance
import os
import tempfile
import logging
from pathlib import Path
from pdf2image import convert_from_bytes
from docx import Document
import xml.etree.ElementTree as ET
import re
try:
    import pymupdf
except ImportError:
    pymupdf = None

# Configurar Poppler (Obligatorio para PDFs)
poppler_path = r'C:\poppler\Library\bin'
if os.path.exists(poppler_path):
    os.environ['PATH'] += f';{poppler_path}'
else:
    print("⚠️ ADVERTENCIA: Poppler no encontrado en C:\\poppler\\Library\\bin")
    print("Los PDFs no funcionarán. Descarga desde: https://github.com/oschwartz10612/poppler-windows/releases")

# CONFIGURACIÓN: Ruta de Tesseract
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Tipos de archivo soportados (incluyendo XML oficial del SRI Ecuador)
TIPOS_SOPORTADOS = {
    'image': ['.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff'],
    'pdf': ['.pdf'],
    'docx': ['.docx', '.doc'],
    'xml': ['.xml']
}

TIPOS_VALIDOS = set()
for tipos in TIPOS_SOPORTADOS.values():
    TIPOS_VALIDOS.update(tipos)

def obtener_tipo_archivo(filename):
    """Determina el tipo de archivo por extensión"""
    extension = Path(filename).suffix.lower()
    for tipo, extensiones in TIPOS_SOPORTADOS.items():
        if extension in extensiones:
            return tipo, extension
    return None, extension

def procesar_imagen(ruta_imagen):
    """Extrae texto de una imagen enderezándola y mejorando el contraste para OCR de alta fidelidad"""
    try:
        imagen = Image.open(ruta_imagen)
        
        # 1. Corrige orientación basada en metadatos EXIF del archivo
        imagen = ImageOps.exif_transpose(imagen)
        
        # 2. Detecta rotación real del texto mediante Tesseract OSD
        try:
            osd = pytesseract.image_to_osd(imagen)
            angulo = int(re.search(r'(?<=Rotate: )\d+', osd).group(0))
            if angulo != 0:
                logger.info(f"Rotación detectada: {angulo}°. Enderezando imagen...")
                imagen = imagen.rotate(360 - angulo, expand=True)
        except Exception as e_osd:
            logger.warning(f"No se pudo determinar OSD (se procesará directo): {e_osd}")

        # 3. Mejora de contraste para lectura óptima de OCR
        imagen_gris = imagen.convert('L')
        enhancer = ImageEnhance.Contrast(imagen_gris)
        imagen_optimizada = enhancer.enhance(1.4)

        # 4. Extracción de texto
        texto = pytesseract.image_to_string(imagen_optimizada, lang='spa+eng', config='--psm 3')
        if not texto.strip():
            # Fallback a la imagen original si el filtrado no produjo caracteres
            texto = pytesseract.image_to_string(imagen, lang='spa+eng')

        return texto
    except Exception as e:
        logger.error(f"Error procesando imagen: {str(e)}")
        raise

def procesar_pdf(contenido_bytes):
    """Extrae texto nativo de PDFs digitales (PyMuPDF) y usa OCR (Tesseract) como fallback para escaneos"""
    try:
        # 1. Nivel nativo digital (RIDE SRI / PDFs con texto vectorial: 0% error OCR, < 10 ms)
        if pymupdf is not None:
            doc = pymupdf.open(stream=contenido_bytes, filetype="pdf")
            paginas = []
            for idx, page in enumerate(doc):
                txt = (page.get_text("text") or "").strip()
                if txt:
                    paginas.append(f"--- PÁGINA {idx + 1} ---\n{txt}")
            doc.close()
            texto_nativo = "\n".join(paginas).strip()
            if len(texto_nativo) >= 30:
                logger.info(f"✓ PDF digital extraído nativamente con PyMuPDF ({len(texto_nativo)} caracteres)")
                return texto_nativo

        # 2. Fallback OCR para PDFs escaneados (imagen pura sin capa de texto)
        logger.info("PDF sin capa de texto nativa. Convirtiendo a imágenes (200 DPI) para OCR...")
        imagenes = convert_from_bytes(contenido_bytes, dpi=200)
        
        texto_total = ""
        for idx, imagen in enumerate(imagenes):
            logger.info(f"Procesando página {idx + 1}/{len(imagenes)}")
            
            tmp_path = ""
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                tmp_path = tmp.name
                imagen.save(tmp_path)
            
            texto = procesar_imagen(tmp_path)
            texto_total += f"\n--- PÁGINA {idx + 1} ---\n{texto}"
            try:
                os.remove(tmp_path)
            except Exception:
                pass
            
        return texto_total.strip()
    except Exception as e:
        logger.error(f"Error procesando PDF: {str(e)}")
        raise

def procesar_docx(ruta_archivo):
    """Extrae texto de archivos DOCX/DOC"""
    try:
        logger.info("Extrayendo texto de documento...")
        doc = Document(ruta_archivo)
        
        texto = ""
        for parrafo in doc.paragraphs:
            if parrafo.text.strip():
                texto += parrafo.text + "\n"
        
        # Extraer Tablas
        for tabla in doc.tables:
            for fila in tabla.rows:
                for celda in fila.cells:
                    if celda.text.strip():
                        texto += celda.text + " | "
                texto += "\n"
        
        return texto.strip()
    except Exception as e:
        logger.error(f"Error procesando DOCX: {str(e)}")
        raise

def procesar_xml_sri(contenido_bytes):
    """
    Parser nativo de comprobantes electrónicos del SRI (Ecuador).
    Garantiza 100% de precisión y 0% de error OCR cuando se dispone del XML digital.
    Soporta: Facturas (01) y Notas de Crédito (04).
    """
    try:
        raw_text = contenido_bytes.decode('utf-8', errors='ignore')
        
        # Si el XML viene envuelto en <autorizacion><comprobante><![CDATA[...]]></comprobante></autorizacion>
        if "<comprobante>" in raw_text:
            match = re.search(r'<comprobante><!\[CDATA\[(.*?)\]\]></comprobante>', raw_text, re.DOTALL)
            if match:
                raw_text = match.group(1).strip()
            else:
                match_tag = re.search(r'<comprobante>(.*?)</comprobante>', raw_text, re.DOTALL)
                if match_tag:
                    raw_text = match_tag.group(1).strip()

        root = ET.fromstring(raw_text)

        # 1. infoTributaria
        info_trib = root.find('.//infoTributaria')
        razon_social_emisor = info_trib.findtext('razonSocial', default='').strip() if info_trib is not None else ''
        nombre_comercial = info_trib.findtext('nombreComercial', default='').strip() if info_trib is not None else ''
        ruc_emisor = info_trib.findtext('ruc', default='').strip() if info_trib is not None else ''
        clave_acceso = info_trib.findtext('claveAcceso', default='').strip() if info_trib is not None else ''
        cod_doc = info_trib.findtext('codDoc', default='01').strip() if info_trib is not None else '01'
        estab = info_trib.findtext('estab', default='001').strip() if info_trib is not None else '001'
        pto_emi = info_trib.findtext('ptoEmi', default='001').strip() if info_trib is not None else '001'
        secuencial = info_trib.findtext('secuencial', default='').strip() if info_trib is not None else ''
        secuencial_completo = f"{estab}-{pto_emi}-{secuencial}"

        tipo_doc_nombre = "Factura" if cod_doc == "01" else ("Nota de Crédito" if cod_doc == "04" else f"Comprobante SRI ({cod_doc})")

        # 2. infoFactura o infoNotaCredito
        info_fact = root.find('.//infoFactura')
        info_nc = root.find('.//infoNotaCredito')

        fecha_emision = ""
        comprador_nombre = ""
        comprador_identificacion = ""
        total_sin_impuestos = "0.00"
        importe_total = "0.00"
        pagos_info = []
        doc_modificado = ""
        motivo_nc = ""

        if info_fact is not None:
            fecha_emision = info_fact.findtext('fechaEmision', default='').strip()
            comprador_nombre = info_fact.findtext('razonSocialComprador', default='').strip()
            comprador_identificacion = info_fact.findtext('identificacionComprador', default='').strip()
            total_sin_impuestos = info_fact.findtext('totalSinImpuestos', default='0.00').strip()
            importe_total = info_fact.findtext('importeTotal', default='0.00').strip()

            # Pagos
            for pago in root.findall('.//pagos/pago'):
                fp = pago.findtext('formaPago', default='').strip()
                tot = pago.findtext('total', default='0.00').strip()
                plazo = pago.findtext('plazo', default='0').strip()
                unidad = pago.findtext('unidadTiempo', default='dias').strip()
                condicion = "Crédito" if (int(plazo) if plazo.isdigit() else 0) > 0 or fp == "20" else "Contado"
                pagos_info.append(f"FormaPago: {fp} | Condición: {condicion} | Plazo: {plazo} {unidad} | Total: ${tot}")

        elif info_nc is not None:
            fecha_emision = info_nc.findtext('fechaEmision', default='').strip()
            comprador_nombre = info_nc.findtext('razonSocialComprador', default='').strip()
            comprador_identificacion = info_nc.findtext('identificacionComprador', default='').strip()
            total_sin_impuestos = info_nc.findtext('totalSinImpuestos', default='0.00').strip()
            importe_total = info_nc.findtext('valorModificacion', default='0.00').strip()
            doc_modificado = info_nc.findtext('numDocModificado', default='').strip()
            motivo_nc = info_nc.findtext('motivo', default='').strip()

        # 3. Detalles de Productos
        items_texto = []
        for det in root.findall('.//detalles/detalle'):
            desc = det.findtext('descripcion', default='').strip()
            cant = det.findtext('cantidad', default='1').strip()
            pu = det.findtext('precioUnitario', default='0.00').strip()
            sub = det.findtext('precioTotalSinImpuesto', default='0.00').strip()
            items_texto.append(f"- Producto: {desc} | Cantidad: {cant} | Precio Unitario: {pu} | Subtotal: {sub}")

        # Componer texto estructurado para el pipeline de IA
        lineas = [
            f"=== COMPROBANTE TRIBUTARIO SRI ELECTRÓNICO ===",
            f"Tipo Comprobante: {tipo_doc_nombre} (Código SRI: {cod_doc})",
            f"Secuencial SRI: {secuencial_completo}",
            f"Clave de Acceso: {clave_acceso}",
            f"Fecha Emisión: {fecha_emision}",
            f"Emisor: {razon_social_emisor or nombre_comercial}",
            f"RUC Emisor: {ruc_emisor}",
            f"Comprador: {comprador_nombre}",
            f"RUC / Identificación Comprador: {comprador_identificacion}",
            f"Subtotal: {total_sin_impuestos}",
            f"Total: {importe_total}"
        ]

        if doc_modificado:
            lineas.append(f"Documento Modificado: {doc_modificado}")
        if motivo_nc:
            lineas.append(f"Motivo Nota de Crédito: {motivo_nc}")

        if pagos_info:
            lineas.append("Condiciones de Pago:")
            for p in pagos_info:
                lineas.append(f"  * {p}")

        if items_texto:
            lineas.append("Detalle de Items / Productos:")
            for it in items_texto:
                lineas.append(f"  {it}")

        return "\n".join(lineas)

    except Exception as e:
        logger.error(f"Error procesando XML SRI: {str(e)}")
        # Si falla el parseo XML estructurado, devolver el texto plano
        return contenido_bytes.decode('utf-8', errors='ignore')

@app.route('/ocr', methods=['POST'])
def leer_documento():
    """Endpoint principal - lee cualquier tipo de documento tributario (PDF, Imagen, DOCX, XML)"""
    try:
        if 'file' not in request.files:
            return jsonify({"error": "No enviaste ningún archivo"}), 400
        
        archivo = request.files['file']
        if archivo.filename == '':
            return jsonify({"error": "Nombre de archivo vacío"}), 400
        
        tipo_archivo, extension = obtener_tipo_archivo(archivo.filename)
        if extension not in TIPOS_VALIDOS:
            return jsonify({
                "error": f"Tipo de archivo no soportado: {extension}",
                "soportados": ', '.join(sorted(TIPOS_VALIDOS))
            }), 400
        
        logger.info(f"📄 Recibiendo: {archivo.filename} ({tipo_archivo})")
        texto = ""
        
        # Procesar según tipo de documento
        if tipo_archivo == 'image':
            tmp_path = ""
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as tmp:
                archivo.save(tmp.name)
                tmp_path = tmp.name
            texto = procesar_imagen(tmp_path)
            try:
                os.remove(tmp_path)
            except Exception:
                pass
            
        elif tipo_archivo == 'pdf':
            contenido = archivo.read()
            texto = procesar_pdf(contenido)
            
        elif tipo_archivo == 'docx':
            tmp_path = ""
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as tmp:
                archivo.save(tmp.name)
                tmp_path = tmp.name
            texto = procesar_docx(tmp_path)
            try:
                os.remove(tmp_path)
            except Exception:
                pass

        elif tipo_archivo == 'xml':
            contenido = archivo.read()
            texto = procesar_xml_sri(contenido)
            
        logger.info(f"✓ Lectura completada ({len(texto)} caracteres)")
        
        return jsonify({
            "exito": True,
            "texto": texto,
            "tipo_archivo": tipo_archivo,
            "caracteres": len(texto),
            "archivo": archivo.filename
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route('/health', methods=['GET'])
def health():
    """Verifica que el servidor está vivo"""
    return jsonify({
        "estado": "OK",
        "tipos_soportados": list(TIPOS_SOPORTADOS.keys()),
        "extensiones": sorted(TIPOS_VALIDOS),
        "motor": "PyMuPDF Native PDF + Tesseract OCR + SRI Native XML Parser"
    }), 200

if __name__ == '__main__':
    logger.info("=" * 60)
    logger.info("🚀 Servidor OCR Multi-Formato Listo (Tesis RPA + Odoo ERP)")
    logger.info("Soporta: Imágenes, PDF, DOCX, XML Electrónico SRI Ecuador")
    logger.info("http://0.0.0.0:5000")
    logger.info("=" * 60)
    app.run(host='0.0.0.0', port=5000, debug=False)
