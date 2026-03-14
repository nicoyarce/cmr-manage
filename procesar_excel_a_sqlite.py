#!/usr/bin/env python3
"""
Procesador de Archivos Excel a SQLite
=====================================
Lee los archivos Excel descargados de movimientos de Banco Falabella
y los inserta en una base de datos SQLite.

Características:
- Crea base de datos SQLite automáticamente
- Lee todos los archivos Excel de las carpetas de descarga
- Evita duplicados mediante hash único de transacciones
- Maneja correctamente las columnas con espacios
- Registro detallado del proceso
"""

import os
import sys
import sqlite3
import pandas as pd
import hashlib
import logging
from datetime import datetime
from pathlib import Path

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("procesar_excel.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


class ProcesadorExcelSQLite:
    """Procesa archivos Excel y los almacena en SQLite"""

    def __init__(self, db_path="transacciones_falabella.db"):
        """
        Inicializa el procesador

        Args:
            db_path: Ruta de la base de datos SQLite
        """
        self.db_path = db_path
        self.conn = None
        self.cursor = None
        self._conectar_db()
        self._crear_tablas()

    def _conectar_db(self):
        """Conecta a la base de datos SQLite"""
        try:
            self.conn = sqlite3.connect(self.db_path)
            self.cursor = self.conn.cursor()
            logger.info(f"✅ Conectado a base de datos: {self.db_path}")
        except Exception as e:
            logger.error(f"❌ Error conectando a base de datos: {e}")
            raise

    def _crear_tablas(self):
        """Crea las tablas necesarias si no existen"""
        try:
            # Tabla de transacciones
            self.cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS transacciones (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha DATE NOT NULL,
                    descripcion TEXT NOT NULL,
                    titular_adicional TEXT,
                    monto INTEGER NOT NULL,
                    cuotas_pendientes INTEGER DEFAULT 0,
                    valor_cuota INTEGER DEFAULT 0,
                    monto_total_cuotas INTEGER DEFAULT 0,
                    archivo_origen TEXT,
                    fecha_procesamiento TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    hash_unico TEXT UNIQUE NOT NULL,
                    hash_sin_fecha TEXT,
                    hash_compra_cuotas TEXT,
                    enviado_toshl BOOLEAN DEFAULT 0,
                    compra_confirmada BOOLEAN DEFAULT 0,
                    ignorar BOOLEAN DEFAULT 0,
                    es_facturado BOOLEAN DEFAULT 0
                )
            """
            )

            # Índices para mejorar rendimiento
            self.cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_fecha 
                ON transacciones(fecha)
            """
            )

            self.cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_hash 
                ON transacciones(hash_unico)
            """
            )

            self.cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_hash_sin_fecha 
                ON transacciones(hash_sin_fecha)
            """
            )

            self.cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_hash_compra_cuotas 
                ON transacciones(hash_compra_cuotas)
            """
            )

            self.cursor.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_es_facturado 
                ON transacciones(es_facturado)
            """
            )

            self.conn.commit()
            logger.info("✅ Tablas creadas/verificadas correctamente")

        except Exception as e:
            logger.error(f"❌ Error creando tablas: {e}")
            raise

    def _generar_hash_transaccion(self, row):
        """
        Genera un hash único para identificar transacciones duplicadas

        Args:
            row: Fila del DataFrame con los datos de la transacción

        Returns:
            str: Hash MD5 único de la transacción
        """
        # Concatenar campos clave para generar hash único
        datos_unicos = f"{row['FECHA']}|{row['DESCRIPCION']}|{row['TITULAR/ADICIONAL']}|{row[' MONTO']}|{row['CUOTAS PENDIENTES']}|{row['VALOR CUOTA']}"
        return hashlib.md5(datos_unicos.encode()).hexdigest()

    def _generar_hash_sin_fecha(self, row):
        """
        Genera un hash sin incluir la fecha para detectar duplicados
        cuando una transacción pendiente se confirma y cambia de fecha

        Args:
            row: Fila del DataFrame con los datos de la transacción

        Returns:
            str: Hash MD5 sin la fecha
        """
        # Eliminar asterisco de la descripción para comparación
        descripcion_limpia = row["DESCRIPCION"].rstrip("*").strip()
        # NO incluir cuotas_pendientes ya que cambia cada mes para la misma compra
        datos_unicos = f"{descripcion_limpia}|{row['TITULAR/ADICIONAL']}|{row[' MONTO']}|{row['VALOR CUOTA']}"
        return hashlib.md5(datos_unicos.encode()).hexdigest()

    def _generar_hash_compra_cuotas(self, row):
        """
        Genera un hash para identificar compras en cuotas únicas.
        Dos transacciones son la misma compra en cuotas si tienen:
        - Misma descripción
        - Mismo titular
        - Mismo valor de cuota

        NO incluimos cuotas_pendientes ya que este valor cambia cada mes.
        NO incluimos monto_total ya que puede variar en el cálculo entre tentativo y facturado.
        Solo usamos valor_cuota que es constante para la misma compra.

        Args:
            row: Fila del DataFrame con los datos de la transacción

        Returns:
            str: Hash MD5 para identificar la compra
        """
        descripcion_limpia = row["DESCRIPCION"].rstrip("*").strip()
        valor_cuota = int(row['VALOR CUOTA'])
        
        # Hash simplificado solo con datos constantes de la compra
        datos_unicos = f"{descripcion_limpia}|{row['TITULAR/ADICIONAL']}|{valor_cuota}"
        return hashlib.md5(datos_unicos.encode()).hexdigest()

    def _calcular_monto_total_cuotas(self, row):
        """
        Calcula el monto total de una compra en cuotas.
        
        Lógica:
        - Si valor_cuota == monto: compra al contado o última cuota
        - Si valor_cuota != monto: compra en cuotas, calcular total
        
        Args:
            row: Fila del DataFrame con los datos de la transacción
            
        Returns:
            int: Monto total de la compra
        """
        valor_cuota = int(row['VALOR CUOTA'])
        monto_cobrado = int(row[' MONTO'])
        cuotas_pendientes = int(row['CUOTAS PENDIENTES'])
        
        # Si valor_cuota == monto_cobrado, no es una compra en cuotas (o es la última)
        if valor_cuota == monto_cobrado or valor_cuota == 0:
            # Compra al contado o sin información de cuotas
            return monto_cobrado
        else:
            # Compra en cuotas: calcular cuota actual
            # cuotas_pendientes NO incluye la cuota actual que se está pagando
            cuota_actual = 1  # Siempre pagamos 1 cuota este mes
            total_cuotas = cuotas_pendientes + cuota_actual
            return valor_cuota * total_cuotas

    def _detectar_compra_confirmada(self, descripcion):
        """
        Detecta si una transacción está confirmada.
        Las transacciones CON asterisco (*) al final están PENDIENTES de confirmación.
        Las transacciones SIN asterisco están CONFIRMADAS.

        Args:
            descripcion: Descripción de la transacción

        Returns:
            bool: True si NO tiene asterisco (compra confirmada), False si tiene asterisco (pendiente)
        """
        return not descripcion.strip().endswith("*")

    def _es_movimiento_facturado(self, ruta_carpeta):
        """
        Detecta si el movimiento es facturado según el nombre de la carpeta.
        
        Soporta dos formatos:
        - Carpeta única: movimientos_facturados (sin timestamp)
        - Carpeta con timestamp: movimientos_facturados_YYYYMMDD_HHMMSS (legacy)
        
        Args:
            ruta_carpeta: Ruta de la carpeta que contiene el archivo
            
        Returns:
            bool: True si viene de movimientos_facturados*, False si viene de ultimos_movimientos*
        """
        nombre_carpeta = os.path.basename(ruta_carpeta)
        
        # Detectar movimientos facturados (con o sin timestamp)
        if nombre_carpeta == 'movimientos_facturados' or nombre_carpeta.startswith('movimientos_facturados_'):
            return True
        # Detectar últimos movimientos (con o sin timestamp)
        elif nombre_carpeta == 'ultimos_movimientos' or nombre_carpeta.startswith('ultimos_movimientos_'):
            return False
        
        return False  # Por defecto (tentativo)

    def _extraer_mes_anio_archivo(self, nombre_archivo):
        """
        Extrae el mes y año del nombre de archivo de movimientos facturados.
        Soporta múltiples formatos:
        - movimientos_YYYY-MM-DD.xlsx
        - movimientos_YYYY-MM.xlsx
        - movimientos_YYYYMM.xlsx
        - Cualquier archivo con un patrón de fecha YYYY-MM
        
        Args:
            nombre_archivo: Nombre del archivo Excel
            
        Returns:
            tuple: (año, mes) o (None, None) si no se puede extraer
        """
        import re
        
        # Limpiar extensión
        nombre_sin_ext = nombre_archivo.replace('.xlsx', '').replace('.xls', '')
        
        # Intentar múltiples patrones
        patrones = [
            r'(\d{4})-(\d{2})-\d{2}',  # YYYY-MM-DD
            r'(\d{4})-(\d{2})',         # YYYY-MM
            r'(\d{4})(\d{2})',          # YYYYMM
        ]
        
        for patron in patrones:
            match = re.search(patron, nombre_sin_ext)
            if match:
                anio = int(match.group(1))
                mes = int(match.group(2))
                
                # Validar que el mes sea válido (1-12)
                if 1 <= mes <= 12:
                    logger.debug(f"   📅 Fecha extraída del archivo '{nombre_archivo}': {mes:02d}/{anio}")
                    return (anio, mes)
                else:
                    logger.warning(f"   ⚠️ Mes inválido en archivo '{nombre_archivo}': {mes}")
        
        logger.warning(f"   ⚠️ No se pudo extraer fecha del archivo: {nombre_archivo}")
        return (None, None)

    def _eliminar_movimientos_tentativos_mes(self, anio, mes):
        """
        Elimina todos los movimientos tentativos (últimos movimientos) de un mes específico.
        Esto se hace cuando se procesan movimientos facturados de ese mes.
        
        IMPORTANTE: Solo elimina registros con es_facturado = 0 (transacciones tentativas
        que vinieron de carpetas ultimos_movimientos_*).
        
        Args:
            anio: Año del mes a limpiar
            mes: Mes a limpiar (1-12)
            
        Returns:
            int: Cantidad de registros eliminados
        """
        try:
            # Crear rango de fechas para el mes
            from calendar import monthrange
            ultimo_dia = monthrange(anio, mes)[1]
            fecha_inicio = f"{anio:04d}-{mes:02d}-01"
            fecha_fin = f"{anio:04d}-{mes:02d}-{ultimo_dia:02d}"
            
            # Verificar que existan registros tentativas en este mes
            self.cursor.execute(
                """
                SELECT COUNT(*) FROM transacciones 
                WHERE es_facturado = 0 
                AND fecha >= ? AND fecha <= ?
                """,
                (fecha_inicio, fecha_fin)
            )
            cantidad = self.cursor.fetchone()[0]
            
            if cantidad > 0:
                # Mostrar detalle de lo que se va a eliminar
                logger.info(f"   🔍 Encontrados {cantidad} movimientos TENTATIVOS en {mes:02d}/{anio}")
                
                # Opcional: Mostrar algunos ejemplos
                self.cursor.execute(
                    """
                    SELECT fecha, descripcion, monto 
                    FROM transacciones 
                    WHERE es_facturado = 0 
                    AND fecha >= ? AND fecha <= ?
                    LIMIT 5
                    """,
                    (fecha_inicio, fecha_fin)
                )
                ejemplos = self.cursor.fetchall()
                for fecha, desc, monto in ejemplos:
                    logger.debug(f"      - {fecha}: {desc[:40]}... ${monto:,}")
                
                if cantidad > 5:
                    logger.debug(f"      ... y {cantidad - 5} más")
                
                # Eliminar movimientos tentativos del mes
                self.cursor.execute(
                    """
                    DELETE FROM transacciones 
                    WHERE es_facturado = 0 
                    AND fecha >= ? AND fecha <= ?
                    """,
                    (fecha_inicio, fecha_fin)
                )
                
                logger.info(f"   🗑️  Eliminados {cantidad} movimientos TENTATIVOS de {mes:02d}/{anio}")
                logger.info(f"   ✅ Los movimientos FACTURADOS del mes se mantienen intactos")
            else:
                logger.info(f"   ℹ️  No hay movimientos tentativos para eliminar en {mes:02d}/{anio}")
            
            return cantidad
            
        except Exception as e:
            logger.error(f"❌ Error eliminando movimientos tentativos: {e}")
            return 0

    def procesar_excel(self, ruta_excel, carpeta_origen=None):
        """
        Procesa un archivo Excel e inserta sus registros en la base de datos

        Args:
            ruta_excel: Ruta del archivo Excel a procesar
            carpeta_origen: Ruta de la carpeta de origen (para detectar tipo de movimiento)

        Returns:
            tuple: (registros_insertados, registros_duplicados, registros_error, registros_eliminados)
        """
        logger.info(f"📄 Procesando archivo: {os.path.basename(ruta_excel)}")

        try:
            # Detectar si es movimiento facturado
            if carpeta_origen is None:
                carpeta_origen = os.path.dirname(ruta_excel)
            es_facturado = self._es_movimiento_facturado(carpeta_origen)
            
            # Contador de eliminados (ya no se usa eliminación masiva, sino actualización selectiva)
            eliminados = 0
            if es_facturado:
                nombre_archivo = os.path.basename(ruta_excel)
                anio, mes = self._extraer_mes_anio_archivo(nombre_archivo)
                
                if anio and mes:
                    logger.info(f"   📅 Archivo facturado detectado para {mes:02d}/{anio}")
                    logger.info(f"   🔄 Se actualizarán los movimientos tentativos correspondientes")
            
            # Leer archivo Excel
            df = pd.read_excel(ruta_excel)

            if df.empty:
                logger.warning(f"⚠️  Archivo vacío: {os.path.basename(ruta_excel)}")
                return (0, 0, 0, 0)

            # Mapeo de columnas esperadas (original -> normalizado)
            # Nota: La columna MONTO tiene un espacio al inicio en el Excel original
            mapeo_columnas = {
                "FECHA": "fecha",
                "DESCRIPCION": "descripcion",
                "TITULAR/ADICIONAL": "titular_adicional",
                " MONTO": "monto",  # Espacio al inicio
                "CUOTAS PENDIENTES": "cuotas_pendientes",
                "VALOR CUOTA": "valor_cuota",
            }

            # Verificar que existan las columnas necesarias
            columnas_faltantes = set(mapeo_columnas.keys()) - set(df.columns)
            if columnas_faltantes:
                logger.error(
                    f"❌ Columnas faltantes en {os.path.basename(ruta_excel)}: {columnas_faltantes}"
                )
                return (0, 0, len(df), 0)

            insertados = 0
            duplicados = 0
            errores = 0
            actualizados = 0

            # Procesar cada fila
            for idx, row in df.iterrows():
                try:
                    # Generar hashes
                    hash_unico = self._generar_hash_transaccion(row)
                    hash_sin_fecha = self._generar_hash_sin_fecha(row)
                    hash_compra_cuotas = self._generar_hash_compra_cuotas(row)
                    
                    # Calcular monto total de cuotas
                    monto_total_cuotas = self._calcular_monto_total_cuotas(row)

                    # Detectar si la compra está confirmada (tiene asterisco)
                    compra_confirmada = self._detectar_compra_confirmada(
                        row["DESCRIPCION"]
                    )

                    # Preparar datos (nota: ' MONTO' tiene un espacio al inicio)
                    # Convertir fecha a string para compatibilidad con SQLite
                    fecha_str = (
                        row["FECHA"].strftime("%Y-%m-%d")
                        if hasattr(row["FECHA"], "strftime")
                        else str(row["FECHA"])
                    )

                    # Verificar si existe un duplicado exacto (mismo hash completo)
                    self.cursor.execute(
                        "SELECT id FROM transacciones WHERE hash_unico = ?",
                        (hash_unico,),
                    )
                    existe_exacto = self.cursor.fetchone()

                    if existe_exacto:
                        duplicados += 1
                        continue

                    # Si este es un movimiento FACTURADO, buscar movimientos TENTATIVOS similares para actualizar
                    if es_facturado:
                        # Buscar transacciones tentativas (es_facturado = 0) con el mismo hash_sin_fecha
                        self.cursor.execute(
                            """
                            SELECT id, fecha, compra_confirmada, descripcion, es_facturado
                            FROM transacciones 
                            WHERE hash_sin_fecha = ? AND es_facturado = 0
                            ORDER BY fecha DESC
                            LIMIT 1
                            """,
                            (hash_sin_fecha,),
                        )
                        transaccion_tentativa = self.cursor.fetchone()

                        if transaccion_tentativa:
                            # Encontramos un movimiento tentativo que coincide - actualizarlo
                            id_anterior = transaccion_tentativa[0]
                            fecha_anterior = transaccion_tentativa[1]

                            logger.info(
                                f"   🔄 Actualizando movimiento TENTATIVO a FACTURADO: {row['DESCRIPCION'][:50]} "
                                f"(fecha: {fecha_anterior} → {fecha_str})"
                            )

                            # Actualizar el movimiento tentativo con los datos facturados
                            self.cursor.execute(
                                """
                                UPDATE transacciones 
                                SET fecha = ?, 
                                    descripcion = ?,
                                    monto = ?,
                                    cuotas_pendientes = ?,
                                    valor_cuota = ?,
                                    monto_total_cuotas = ?,
                                    hash_unico = ?,
                                    hash_compra_cuotas = ?,
                                    compra_confirmada = ?,
                                    es_facturado = 1,
                                    archivo_origen = ?
                                WHERE id = ?
                                """,
                                (
                                    fecha_str,
                                    row["DESCRIPCION"],
                                    int(row[" MONTO"]),
                                    int(row["CUOTAS PENDIENTES"]),
                                    int(row["VALOR CUOTA"]),
                                    monto_total_cuotas,
                                    hash_unico,
                                    hash_compra_cuotas,
                                    1 if compra_confirmada else 0,
                                    os.path.basename(ruta_excel),
                                    id_anterior,
                                ),
                            )
                            actualizados += 1
                            continue

                        # Buscar si es una compra en cuotas que ya existe como tentativa
                        if int(row["CUOTAS PENDIENTES"]) > 0 or int(row["VALOR CUOTA"]) != int(row[" MONTO"]):
                            # Extraer año-mes de la fecha actual
                            fecha_obj = datetime.strptime(fecha_str, "%Y-%m-%d")
                            anio_mes = fecha_obj.strftime("%Y-%m")
                            
                            self.cursor.execute(
                                """
                                SELECT id, fecha, cuotas_pendientes
                                FROM transacciones 
                                WHERE hash_compra_cuotas = ? 
                                  AND es_facturado = 0
                                  AND strftime('%Y-%m', fecha) = ?
                                LIMIT 1
                                """,
                                (hash_compra_cuotas, anio_mes),
                            )
                            compra_tentativa = self.cursor.fetchone()

                            if compra_tentativa:
                                # Actualizar la compra tentativa a facturada
                                id_anterior = compra_tentativa[0]
                                fecha_anterior = compra_tentativa[1]

                                logger.info(
                                    f"   🔄 Actualizando COMPRA EN CUOTAS tentativa a facturada: {row['DESCRIPCION'][:50]} "
                                    f"(cuotas: {compra_tentativa[2]} → {int(row['CUOTAS PENDIENTES'])})"
                                )

                                self.cursor.execute(
                                    """
                                    UPDATE transacciones 
                                    SET fecha = ?, 
                                        descripcion = ?,
                                        monto = ?,
                                        cuotas_pendientes = ?,
                                        valor_cuota = ?,
                                        monto_total_cuotas = ?,
                                        hash_unico = ?,
                                        hash_sin_fecha = ?,
                                        compra_confirmada = ?,
                                        es_facturado = 1,
                                        archivo_origen = ?
                                    WHERE id = ?
                                    """,
                                    (
                                        fecha_str,
                                        row["DESCRIPCION"],
                                        int(row[" MONTO"]),
                                        int(row["CUOTAS PENDIENTES"]),
                                        int(row["VALOR CUOTA"]),
                                        monto_total_cuotas,
                                        hash_unico,
                                        hash_sin_fecha,
                                        1 if compra_confirmada else 0,
                                        os.path.basename(ruta_excel),
                                        id_anterior,
                                    ),
                                )
                                actualizados += 1
                                continue

                    # Verificar duplicados de compras en cuotas para el mismo mes (solo si no es facturado o no encontró tentativo)
                    if int(row["CUOTAS PENDIENTES"]) > 0 or int(row["VALOR CUOTA"]) != int(row[" MONTO"]):
                        # Extraer año-mes de la fecha
                        fecha_obj = datetime.strptime(fecha_str, "%Y-%m-%d")
                        anio_mes = fecha_obj.strftime("%Y-%m")
                        
                        self.cursor.execute(
                            """
                            SELECT id, cuotas_pendientes, es_facturado
                            FROM transacciones 
                            WHERE hash_compra_cuotas = ? 
                              AND strftime('%Y-%m', fecha) = ?
                            LIMIT 1
                            """,
                            (hash_compra_cuotas, anio_mes),
                        )
                        compra_mismo_mes = self.cursor.fetchone()

                        if compra_mismo_mes:
                            # Ya existe esta compra en este mes - es duplicado
                            duplicados += 1
                            logger.debug(
                                f"   🔄 Omitiendo duplicado de compra en cuotas del mismo mes: {row['DESCRIPCION'][:40]}"
                            )
                            continue

                    # Verificar si existe una transacción similar (mismo hash sin fecha)
                    # que NO esté confirmada (pendiente) y esta nueva SÍ lo esté
                    # (solo para movimientos NO facturados, ya que los facturados se procesaron arriba)
                    if not es_facturado:
                        self.cursor.execute(
                            """
                            SELECT id, fecha, compra_confirmada, descripcion 
                            FROM transacciones 
                            WHERE hash_sin_fecha = ? AND compra_confirmada = 0
                            """,
                            (hash_sin_fecha,),
                        )
                        transaccion_pendiente = self.cursor.fetchone()

                        if transaccion_pendiente and compra_confirmada:
                            # Esta transacción confirma una pendiente anterior
                            id_anterior = transaccion_pendiente[0]
                            fecha_anterior = transaccion_pendiente[1]

                            logger.info(
                                f"   ✅ Actualizando transacción pendiente a confirmada: {row['DESCRIPCION'][:50]} "
                                f"(fecha cambió de {fecha_anterior} a {fecha_str})"
                            )

                            # Detectar si debe ser ignorada automáticamente
                            descripcion_update = row["DESCRIPCION"]
                            debe_ignorar_update = "PAGO TARJETA CMR" in descripcion_update.upper()

                            # Actualizar la transacción existente
                            self.cursor.execute(
                                """
                                UPDATE transacciones 
                                SET fecha = ?, 
                                    descripcion = ?,
                                    hash_unico = ?,
                                    compra_confirmada = 1,
                                    ignorar = ?,
                                    archivo_origen = ?
                                WHERE id = ?
                                """,
                                (
                                    fecha_str,
                                    descripcion_update,
                                    hash_unico,
                                    1 if debe_ignorar_update else 0,
                                    os.path.basename(ruta_excel),
                                    id_anterior,
                                ),
                            )
                            actualizados += 1
                            
                            # Log si se marcó como ignorada automáticamente
                            if debe_ignorar_update:
                                logger.info(f"   🚫 Marcada como ignorada automáticamente: {descripcion_update[:50]}")
                            
                            continue

                    # Si no es duplicado ni actualización, insertar nueva transacción
                    
                    # Detectar si debe ser ignorada automáticamente
                    descripcion = row["DESCRIPCION"]
                    debe_ignorar = "PAGO TARJETA CMR" in descripcion.upper()
                    
                    datos = (
                        fecha_str,
                        descripcion,
                        row["TITULAR/ADICIONAL"],
                        int(row[" MONTO"]),  # Nota el espacio al inicio
                        int(row["CUOTAS PENDIENTES"]),
                        int(row["VALOR CUOTA"]),
                        monto_total_cuotas,  # Nuevo campo
                        os.path.basename(ruta_excel),
                        hash_unico,
                        hash_sin_fecha,
                        hash_compra_cuotas,
                        0,  # enviado_toshl (por defecto False)
                        (
                            1 if compra_confirmada else 0
                        ),  # compra_confirmada (1 si NO tiene asterisco)
                        (
                            1 if debe_ignorar else 0
                        ),  # ignorar (1 si contiene "PAGO TARJETA CMR")
                        (
                            1 if es_facturado else 0
                        ),  # es_facturado (1 si es oficial, 0 si es tentativo)
                    )

                    # Intentar insertar
                    self.cursor.execute(
                        """
                        INSERT INTO transacciones 
                        (fecha, descripcion, titular_adicional, monto, 
                         cuotas_pendientes, valor_cuota, monto_total_cuotas, archivo_origen, hash_unico,
                         hash_sin_fecha, hash_compra_cuotas, enviado_toshl, compra_confirmada,
                         ignorar, es_facturado)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                        datos,
                    )

                    insertados += 1
                    
                    # Log si se marcó como ignorada automáticamente
                    if debe_ignorar:
                        logger.info(f"   🚫 Marcada como ignorada automáticamente: {descripcion[:50]}")

                except sqlite3.IntegrityError as e:
                    # Duplicado (hash_unico ya existe) - no debería pasar por el chequeo previo
                    duplicados += 1
                    logger.debug(f"Duplicado detectado por IntegrityError: {e}")

                except Exception as e:
                    logger.error(f"❌ Error en fila {idx}: {e}")
                    errores += 1

            # Confirmar transacciones
            self.conn.commit()

            log_msg = f"   ✅ Insertados: {insertados}"
            if actualizados > 0:
                log_msg += f" | 🔄 Actualizados: {actualizados}"
            log_msg += f" | 🔄 Duplicados: {duplicados}"
            if eliminados > 0:
                log_msg += f" | 🗑️ Eliminados: {eliminados}"
            log_msg += f" | ❌ Errores: {errores}"
            tipo = "FACTURADO" if es_facturado else "TENTATIVO"
            log_msg += f" | 📍 Tipo: {tipo}"
            logger.info(log_msg)

            return (insertados, duplicados, errores, eliminados)

        except Exception as e:
            logger.error(f"❌ Error procesando archivo {ruta_excel}: {e}")
            return (0, 0, 0, 0)

    def procesar_carpeta(self, carpeta):
        """
        Procesa todos los archivos Excel de una carpeta

        Args:
            carpeta: Ruta de la carpeta a procesar

        Returns:
            dict: Estadísticas del procesamiento
        """
        stats = {
            "archivos_procesados": 0,
            "total_insertados": 0,
            "total_duplicados": 0,
            "total_errores": 0,
            "total_eliminados": 0,
        }

        if not os.path.exists(carpeta):
            logger.warning(f"⚠️  Carpeta no encontrada: {carpeta}")
            return stats

        # Buscar archivos Excel
        archivos_excel = list(Path(carpeta).glob("*.xlsx")) + list(
            Path(carpeta).glob("*.xls")
        )

        # Filtrar archivos temporales
        archivos_excel = [f for f in archivos_excel if not f.name.startswith("~")]

        if not archivos_excel:
            logger.warning(f"⚠️  No se encontraron archivos Excel en: {carpeta}")
            return stats

        logger.info(f"📂 Encontrados {len(archivos_excel)} archivos en {carpeta}")

        # Procesar cada archivo
        for archivo in archivos_excel:
            insertados, duplicados, errores, eliminados = self.procesar_excel(str(archivo), carpeta)

            stats["archivos_procesados"] += 1
            stats["total_insertados"] += insertados
            stats["total_duplicados"] += duplicados
            stats["total_errores"] += errores
            stats["total_eliminados"] += eliminados

        return stats

    def procesar_todas_las_carpetas(self, directorio_base="."):
        """
        Busca y procesa todas las carpetas de movimientos
        
        Soporta dos formatos:
        - Carpetas únicas: movimientos_facturados, ultimos_movimientos
        - Carpetas con timestamp: movimientos_facturados_*, ultimos_movimientos_* (legacy)

        Args:
            directorio_base: Directorio donde buscar las carpetas

        Returns:
            dict: Estadísticas totales
        """
        logger.info("🔍 Buscando carpetas de movimientos...")

        # Buscar carpetas que sean exactamente o empiecen con los nombres esperados
        carpetas = [
            d
            for d in Path(directorio_base).iterdir()
            if d.is_dir()
            and (
                d.name == "movimientos_facturados"
                or d.name.startswith("movimientos_facturados_")
                or d.name == "ultimos_movimientos"
                or d.name.startswith("ultimos_movimientos_")
            )
        ]

        if not carpetas:
            logger.warning("⚠️  No se encontraron carpetas de movimientos")
            return None

        logger.info(f"📁 Encontradas {len(carpetas)} carpetas de descargas")

        stats_totales = {
            "carpetas_procesadas": 0,
            "archivos_procesados": 0,
            "total_insertados": 0,
            "total_duplicados": 0,
            "total_errores": 0,
            "total_eliminados": 0,
        }

        # Procesar cada carpeta
        for carpeta in sorted(carpetas):
            logger.info(f"\n📂 Procesando carpeta: {carpeta.name}")
            stats = self.procesar_carpeta(str(carpeta))

            stats_totales["carpetas_procesadas"] += 1
            stats_totales["archivos_procesados"] += stats["archivos_procesados"]
            stats_totales["total_insertados"] += stats["total_insertados"]
            stats_totales["total_duplicados"] += stats["total_duplicados"]
            stats_totales["total_errores"] += stats["total_errores"]
            stats_totales["total_eliminados"] += stats["total_eliminados"]

        return stats_totales

    def obtener_estadisticas(self):
        """Obtiene estadísticas de la base de datos"""
        try:
            # Total de transacciones
            self.cursor.execute("SELECT COUNT(*) FROM transacciones")
            total = self.cursor.fetchone()[0]

            # Rango de fechas
            self.cursor.execute("SELECT MIN(fecha), MAX(fecha) FROM transacciones")
            min_fecha, max_fecha = self.cursor.fetchone()

            # Total por archivo origen
            self.cursor.execute(
                """
                SELECT archivo_origen, COUNT(*) 
                FROM transacciones 
                GROUP BY archivo_origen 
                ORDER BY archivo_origen
            """
            )
            por_archivo = self.cursor.fetchall()

            # Suma total de montos
            self.cursor.execute("SELECT SUM(monto) FROM transacciones")
            suma_total = self.cursor.fetchone()[0] or 0

            return {
                "total_transacciones": total,
                "fecha_minima": min_fecha,
                "fecha_maxima": max_fecha,
                "por_archivo": por_archivo,
                "suma_total": suma_total,
            }

        except Exception as e:
            logger.error(f"❌ Error obteniendo estadísticas: {e}")
            return None

    def cerrar(self):
        """Cierra la conexión a la base de datos"""
        if self.conn:
            self.conn.close()
            logger.info("✅ Conexión a base de datos cerrada")


def main():
    """Función principal"""
    print("=" * 70)
    print("🏦 PROCESADOR DE EXCEL A SQLite - Banco Falabella")
    print("=" * 70)

    try:
        # Crear procesador
        procesador = ProcesadorExcelSQLite("transacciones_falabella.db")

        # Procesar todas las carpetas
        print("\n🚀 Iniciando procesamiento de archivos Excel...\n")
        stats = procesador.procesar_todas_las_carpetas()

        if stats:
            # Mostrar resumen
            print("\n" + "=" * 70)
            print("📊 RESUMEN DEL PROCESAMIENTO")
            print("=" * 70)
            print(f"📁 Carpetas procesadas: {stats['carpetas_procesadas']}")
            print(f"📄 Archivos procesados: {stats['archivos_procesados']}")
            print(f"✅ Registros insertados: {stats['total_insertados']}")
            print(f"🔄 Registros duplicados (omitidos): {stats['total_duplicados']}")
            if stats['total_eliminados'] > 0:
                print(f"🗑️  Movimientos tentativos eliminados: {stats['total_eliminados']}")
            print(f"❌ Registros con error: {stats['total_errores']}")

            # Obtener y mostrar estadísticas de la base de datos
            print("\n" + "=" * 70)
            print("📈 ESTADÍSTICAS DE LA BASE DE DATOS")
            print("=" * 70)

            db_stats = procesador.obtener_estadisticas()
            if db_stats:
                print(
                    f"📊 Total de transacciones en DB: {db_stats['total_transacciones']}"
                )
                print(
                    f"📅 Rango de fechas: {db_stats['fecha_minima']} a {db_stats['fecha_maxima']}"
                )
                print(f"💰 Suma total de montos: ${db_stats['suma_total']:,}")

                print("\n📑 Transacciones por archivo:")
                for archivo, count in db_stats["por_archivo"]:
                    print(f"   • {archivo}: {count} transacciones")

        # Cerrar conexión
        procesador.cerrar()

        print("\n✅ Proceso completado exitosamente")
        print(f"💾 Base de datos: transacciones_falabella.db")

    except KeyboardInterrupt:
        print("\n\n⏹️  Proceso interrumpido por el usuario")
    except Exception as e:
        print(f"\n❌ Error inesperado: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
