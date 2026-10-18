from flask import Flask, request, jsonify
import pytesseract
from PIL import Image
import os
import tempfile
import logging
from pathlib import Path
from pdf2image import convert_from_bytes
from docx import Document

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

# Tipos de archivo soportados
TIPOS_SOPORTADOS = {
    'image': ['.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff'],
    'pdf': ['.pdf'],
    'docx': ['.docx', '.doc']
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

from PIL import ImageOps
import re

def procesar_imagen(ruta_imagen):
    """Extrae texto de una imagen enderezándola automáticamente"""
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

        # 3. Extracción de texto
        texto = pytesseract.image_to_string(imagen, lang='spa+eng')
        return texto
    except Exception as e:
        logger.error(f"Error procesando imagen: {str(e)}")
        raise

def procesar_pdf(contenido_bytes):
    """Convierte PDF a imágenes y aplica OCR"""
    try:
        logger.info("Convirtiendo PDF a imágenes...")
        imagenes = convert_from_bytes(contenido_bytes, dpi=150)
        
        texto_total = ""
        for idx, imagen in enumerate(imagenes):
            logger.info(f"Procesando página {idx + 1}/{len(imagenes)}")
            
            # 1. Crear y escribir el archivo (se cierra al salir del with)
            tmp_path = ""
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                tmp_path = tmp.name
                imagen.save(tmp_path)
            
            # 2. Leer y borrar el archivo (fuera del bloque with)
            texto = procesar_imagen(tmp_path)
            texto_total += f"\n--- PÁGINA {idx + 1} ---\n{texto}"
            os.remove(tmp_path)
            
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

@app.route('/ocr', methods=['POST'])
def leer_documento():
    """Endpoint principal - lee cualquier tipo de documento"""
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
        
        # Procesar según tipo (con corrección de bloqueo de archivos)
        if tipo_archivo == 'image':
            tmp_path = ""
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as tmp:
                archivo.save(tmp.name)
                tmp_path = tmp.name
            texto = procesar_imagen(tmp_path)
            os.remove(tmp_path)
            
        elif tipo_archivo == 'pdf':
            contenido = archivo.read()
            texto = procesar_pdf(contenido)
            
        elif tipo_archivo == 'docx':
            tmp_path = ""
            with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as tmp:
                archivo.save(tmp.name)
                tmp_path = tmp.name
            texto = procesar_docx(tmp_path)
            os.remove(tmp_path)
            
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
        "extensiones": sorted(TIPOS_VALIDOS)
    }), 200

if __name__ == '__main__':
    logger.info("=" * 50)
    logger.info("🚀 Servidor OCR Multi-Formato Listo")
    logger.info("Soporta: Imágenes, PDF, DOCX")
    logger.info("http://0.0.0.0:5000")
    logger.info("=" * 50)
    app.run(host='0.0.0.0', port=5000, debug=False)