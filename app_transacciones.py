#!/usr/bin/env python3
"""
Aplicación Web de Transacciones - Banco Falabella
================================================
Interfaz web moderna con NiceGUI para consultar y analizar transacciones.
"""

import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from nicegui import ui, app
import pandas as pd
from toshl_integration import ToshlIntegration


def formatear_monto(valor):
    """Formatea un monto con separador de miles (punto) y decimales (coma)"""
    return f"${valor:,.0f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatear_decimal(valor):
    """Formatea un decimal con separador de miles (punto) y decimales (coma)"""
    return f"${valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


class GestorTransacciones:
    """Gestor de transacciones con base de datos SQLite"""

    def __init__(self, db_path="transacciones_falabella.db"):
        self.db_path = db_path
        self._inicializar_db()

    def _inicializar_db(self):
        """Inicializa la base de datos y crea las tablas si no existen"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # Crear tabla de transacciones si no existe
        cursor.execute(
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
        
        # Crear índices para mejorar rendimiento
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_fecha 
            ON transacciones(fecha)
        """
        )
        
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_hash 
            ON transacciones(hash_unico)
        """
        )
        
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_hash_sin_fecha 
            ON transacciones(hash_sin_fecha)
        """
        )
        
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_hash_compra_cuotas 
            ON transacciones(hash_compra_cuotas)
        """
        )
        
        conn.commit()
        conn.close()

    def _get_connection(self):
        """Obtiene una conexión a la base de datos"""
        return sqlite3.connect(self.db_path)

    def tiene_datos(self):
        """Verifica si la base de datos tiene transacciones"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM transacciones")
            total = cursor.fetchone()[0]
            conn.close()
            return total > 0
        except Exception:
            return False

    def get_resumen_general(self):
        """Obtiene resumen general de transacciones (excluyendo ignoradas)"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Total de transacciones no ignoradas
        cursor.execute(
            "SELECT COUNT(*) FROM transacciones WHERE (ignorar = 0 OR ignorar IS NULL)"
        )
        total = cursor.fetchone()[0]

        # Rango de fechas
        cursor.execute(
            "SELECT MIN(fecha), MAX(fecha) FROM transacciones WHERE (ignorar = 0 OR ignorar IS NULL)"
        )
        min_fecha, max_fecha = cursor.fetchone()

        # Suma total (usando valor_cuota para cálculo mensual correcto)
        cursor.execute(
            "SELECT SUM(valor_cuota) FROM transacciones WHERE (ignorar = 0 OR ignorar IS NULL)"
        )
        suma_total = cursor.fetchone()[0] or 0

        # Promedio (usando valor_cuota)
        cursor.execute(
            "SELECT AVG(valor_cuota) FROM transacciones WHERE (ignorar = 0 OR ignorar IS NULL)"
        )
        promedio = cursor.fetchone()[0] or 0

        conn.close()

        return {
            "total": total,
            "min_fecha": min_fecha,
            "max_fecha": max_fecha,
            "suma_total": suma_total,
            "promedio": promedio,
        }

    def get_transacciones_por_mes(self):
        """Obtiene transacciones agrupadas por mes (excluyendo ignoradas)"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT 
                strftime('%Y-%m', fecha) as mes,
                COUNT(*) as cantidad,
                SUM(valor_cuota) as total
            FROM transacciones
            WHERE (ignorar = 0 OR ignorar IS NULL)
            GROUP BY mes
            ORDER BY mes DESC
        """
        )

        resultados = cursor.fetchall()
        conn.close()

        return [
            {"mes": mes, "cantidad": cantidad, "total": total}
            for mes, cantidad, total in resultados
        ]

    def get_top_transacciones(self, limite=10):
        """Obtiene las transacciones más grandes (por valor_cuota mensual, excluyendo ignoradas)"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT fecha, descripcion, monto, valor_cuota, titular_adicional, enviado_toshl, compra_confirmada, es_facturado
            FROM transacciones
            WHERE (ignorar = 0 OR ignorar IS NULL)
            ORDER BY ABS(valor_cuota) DESC
            LIMIT ?
        """,
            (limite,),
        )

        resultados = cursor.fetchall()
        conn.close()

        return [
            {
                "fecha": fecha,
                "descripcion": desc,
                "monto": monto,
                "valor_cuota": valor_cuota,
                "titular": titular,
                "enviado_toshl": bool(enviado_toshl),
                "compra_confirmada": bool(compra_confirmada),
                "es_facturado": bool(es_facturado),
            }
            for fecha, desc, monto, valor_cuota, titular, enviado_toshl, compra_confirmada, es_facturado in resultados
        ]

    def buscar_transacciones(
        self, termino="", fecha_inicio=None, fecha_fin=None, incluir_ignoradas=False
    ):
        """Busca transacciones con filtros"""
        conn = self._get_connection()
        cursor = conn.cursor()

        query = """
            SELECT id, fecha, descripcion, titular_adicional, monto, 
                   cuotas_pendientes, valor_cuota, enviado_toshl, compra_confirmada, 
                   COALESCE(ignorar, 0) as ignorar, es_facturado
            FROM transacciones
            WHERE 1=1
        """
        params = []

        # Por defecto, excluir transacciones ignoradas
        if not incluir_ignoradas:
            query += " AND (ignorar = 0 OR ignorar IS NULL)"

        if termino:
            query += " AND descripcion LIKE ?"
            params.append(f"%{termino}%")

        if fecha_inicio:
            query += " AND fecha >= ?"
            params.append(fecha_inicio)

        if fecha_fin:
            query += " AND fecha <= ?"
            params.append(fecha_fin)

        query += " ORDER BY fecha DESC LIMIT 100"

        cursor.execute(query, params)
        resultados = cursor.fetchall()
        conn.close()

        return [
            {
                "id": id,
                "fecha": fecha,
                "descripcion": desc,
                "titular": titular,
                "monto": monto,
                "cuotas": cuotas,
                "valor_cuota": valor_cuota,
                "enviado_toshl": bool(enviado_toshl),
                "compra_confirmada": bool(compra_confirmada),
                "ignorar": bool(ignorar),
                "es_facturado": bool(es_facturado),
            }
            for id, fecha, desc, titular, monto, cuotas, valor_cuota, enviado_toshl, compra_confirmada, ignorar, es_facturado in resultados
        ]

    def toggle_ignorar(self, transaccion_id):
        """Alterna el estado de ignorar de una transacción"""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Obtener estado actual
        cursor.execute(
            "SELECT COALESCE(ignorar, 0) FROM transacciones WHERE id = ?",
            (transaccion_id,),
        )
        resultado = cursor.fetchone()

        if resultado is None:
            conn.close()
            return False

        estado_actual = bool(resultado[0])
        nuevo_estado = 0 if estado_actual else 1

        # Actualizar
        cursor.execute(
            "UPDATE transacciones SET ignorar = ? WHERE id = ?",
            (nuevo_estado, transaccion_id),
        )
        conn.commit()
        conn.close()

        return not estado_actual

    def get_transaccion_por_id(self, transaccion_id):
        """Obtiene una transacción específica por su ID"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT id, fecha, descripcion, titular_adicional, monto, 
                   cuotas_pendientes, valor_cuota, enviado_toshl
            FROM transacciones
            WHERE id = ?
        """,
            (transaccion_id,),
        )

        resultado = cursor.fetchone()
        conn.close()

        if resultado:
            return {
                "id": resultado[0],
                "fecha": resultado[1],
                "descripcion": resultado[2],
                "titular_adicional": resultado[3],
                "monto": resultado[4],
                "cuotas_pendientes": resultado[5],
                "valor_cuota": resultado[6],
                "enviado_toshl": bool(resultado[7]),
            }
        return None

    def marcar_enviado_toshl(self, transaccion_id):
        """Marca una transacción como enviada a Toshl"""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE transacciones SET enviado_toshl = 1 WHERE id = ?",
            (transaccion_id,),
        )
        conn.commit()
        conn.close()

        return True

    def enviar_transaccion_a_toshl(self, transaccion_id):
        """Envía una transacción específica a Toshl"""
        # Obtener datos de la transacción
        transaccion = self.get_transaccion_por_id(transaccion_id)

        if not transaccion:
            return {"success": False, "mensaje": "Transacción no encontrada"}

        if transaccion["enviado_toshl"]:
            return {
                "success": False,
                "mensaje": "Esta transacción ya fue enviada a Toshl",
            }

        # Preparar datos para Toshl
        datos_toshl = {
            "fecha": transaccion["fecha"],
            "descripcion": transaccion["descripcion"],
            "valor_cuota": transaccion["valor_cuota"],
        }

        # Inicializar integración con Toshl
        toshl = ToshlIntegration()

        # Enviar a Toshl
        if toshl.enviar_a_toshl(datos_toshl):
            # Marcar como enviado en la BD
            self.marcar_enviado_toshl(transaccion_id)
            return {
                "success": True,
                "mensaje": f"Transacción enviada exitosamente a Toshl: {transaccion['descripcion'][:50]}",
            }
        else:
            return {
                "success": False,
                "mensaje": "Error al enviar a Toshl. Verifica tu token de API.",
            }


# Instancia global del gestor
gestor = GestorTransacciones()


def crear_dashboard():
    """Crea el dashboard principal"""

    @ui.page("/descargas")
    def pagina_descargas():
        """Página dedicada de descargas (puede accederse sin datos)"""
        # Verificar si necesitamos redirigir
        if not gestor.tiene_datos() and not app.storage.user.get("skip_redirect"):
            ui.navigate.to("/bienvenida")
            return
        
        # Limpiar flag de skip
        if "skip_redirect" in app.storage.user:
            del app.storage.user["skip_redirect"]
        
        ui.colors(primary="#1976D2")

        # Header
        with ui.header().classes("items-center justify-between"):
            ui.label("🏦 Transacciones Banco Falabella").classes("text-h4")
            with ui.row().classes("gap-4"):
                if gestor.tiene_datos():
                    ui.button("← Volver al Dashboard", on_click=lambda: ui.navigate.to("/"), icon="arrow_back").props("flat")
                ui.label(f"📅 {datetime.now().strftime('%d/%m/%Y')}").classes("text-subtitle1")

        crear_seccion_descargas()

    @ui.page("/bienvenida")
    def pagina_bienvenida():
        """Pantalla de bienvenida cuando no hay datos"""
        ui.colors(primary="#1976D2")

        with ui.column().classes("w-full h-screen items-center justify-center bg-gradient-to-br from-blue-50 to-blue-100"):
            with ui.card().classes("w-full max-w-4xl p-12 text-center"):
                ui.label("🏦").classes("text-9xl mb-4")
                ui.label("Bienvenido a Transacciones Banco Falabella").classes("text-h3 mb-4 text-primary")
                ui.label("No se encontraron transacciones en la base de datos").classes("text-h6 text-grey-7 mb-8")

                ui.separator().classes("my-6")

                ui.label("Para comenzar, necesitas cargar datos de transacciones:").classes("text-body1 mb-6")

                with ui.grid(columns=2).classes("w-full gap-6 mb-8"):
                    # Opción 1: Procesar archivos existentes
                    with ui.card().classes("p-6 cursor-pointer hover:shadow-lg transition-shadow"):
                        ui.label("📂").classes("text-6xl mb-3")
                        ui.label("Procesar Archivos Existentes").classes("text-h6 mb-2")
                        ui.label(
                            "Si ya tienes archivos Excel en las carpetas 'ultimos_movimientos' o 'movimientos_facturados'"
                        ).classes("text-caption text-grey-7 mb-4")

                        async def procesar_existentes_bienvenida():
                            """Procesa archivos existentes desde la bienvenida"""
                            try:
                                from procesar_excel_a_sqlite import ProcesadorExcelSQLite

                                procesador = ProcesadorExcelSQLite("transacciones_falabella.db")
                                carpetas = [
                                    Path(__file__).parent / "ultimos_movimientos",
                                    Path(__file__).parent / "movimientos_facturados"
                                ]

                                total_insertados = 0
                                archivos_procesados = 0

                                for carpeta in carpetas:
                                    if not carpeta.exists():
                                        continue

                                    archivos_excel = list(carpeta.glob("*.xlsx")) + list(carpeta.glob("*.xls"))

                                    for archivo in archivos_excel:
                                        try:
                                            insertados, _, _, _ = procesador.procesar_excel(
                                                str(archivo),
                                                carpeta_origen=str(carpeta)
                                            )
                                            archivos_procesados += 1
                                            total_insertados += insertados
                                        except Exception:
                                            pass

                                procesador.cerrar()

                                if total_insertados > 0:
                                    ui.notify(
                                        f"✅ {total_insertados} transacciones cargadas desde {archivos_procesados} archivo(s)",
                                        type="positive"
                                    )
                                    ui.navigate.to("/")
                                elif archivos_procesados == 0:
                                    ui.notify(
                                        "⚠️ No se encontraron archivos Excel en las carpetas",
                                        type="warning"
                                    )
                                else:
                                    ui.notify(
                                        "⚠️ Archivos procesados pero todos eran duplicados",
                                        type="warning"
                                    )

                            except Exception as e:
                                ui.notify(f"Error: {str(e)}", type="negative")

                        ui.button(
                            "🔄 Procesar Archivos",
                            on_click=procesar_existentes_bienvenida,
                            icon="folder_open"
                        ).props("color=positive size=lg").classes("w-full")

                    # Opción 2: Ir a descargas
                    with ui.card().classes("p-6 cursor-pointer hover:shadow-lg transition-shadow"):
                        ui.label("⬇️").classes("text-6xl mb-3")
                        ui.label("Descargar Datos").classes("text-h6 mb-2")
                        ui.label(
                            "Descarga datos directamente desde el Banco Falabella o importa archivos manualmente"
                        ).classes("text-caption text-grey-7 mb-4")

                        def ir_a_descargas():
                            # Forzar creación de ruta sin redirección
                            app.storage.user["skip_redirect"] = True
                            ui.navigate.to("/descargas")

                        ui.button(
                            "📥 Ir a Descargas",
                            on_click=ir_a_descargas,
                            icon="download"
                        ).props("color=primary size=lg").classes("w-full")

                ui.separator().classes("my-6")

                with ui.card().classes("w-full p-4 bg-blue-1"):
                    ui.label("💡 Consejo").classes("text-subtitle1 mb-2 text-blue-9")
                    ui.label(
                        "Si es tu primera vez, te recomendamos usar 'Ir a Descargas' para obtener tus transacciones más recientes."
                    ).classes("text-caption text-grey-8")

    @ui.page("/")
    def pagina_principal():
        # Verificar si hay datos
        if not gestor.tiene_datos():
            ui.navigate.to("/bienvenida")
            return
        
        ui.colors(primary="#1976D2")
        
        # Estilos personalizados para mejorar la visibilidad del sorting
        ui.add_head_html('''
            <style>
                /* Hacer las columnas ordenables más visibles */
                .q-table th.sortable {
                    cursor: pointer;
                    user-select: none;
                    background-color: #f5f5f5 !important;
                    font-weight: 600 !important;
                    transition: background-color 0.2s;
                }
                
                .q-table th.sortable:hover {
                    background-color: #e3f2fd !important;
                }
                
                /* Indicadores de ordenamiento más grandes y visibles */
                .q-table th.sortable .q-table__sort-icon {
                    font-size: 18px !important;
                    opacity: 0.4;
                }
                
                .q-table th.sortable:hover .q-table__sort-icon {
                    opacity: 0.7;
                }
                
                /* Columna activamente ordenada */
                .q-table th.sortable.sorted {
                    background-color: #bbdefb !important;
                }
                
                .q-table th.sortable.sorted .q-table__sort-icon {
                    opacity: 1 !important;
                    color: #1976D2 !important;
                    font-size: 20px !important;
                }
                
                /* Animación suave al cambiar orden */
                .q-table tbody {
                    transition: opacity 0.2s;
                }
            </style>
        ''')

        # Header
        with ui.header().classes("items-center justify-between"):
            ui.label("🏦 Transacciones Banco Falabella").classes("text-h4")
            with ui.row().classes("gap-4"):
                ui.button("⬇️ Descargas", on_click=lambda: ui.navigate.to("/descargas"), icon="download").props("flat color=white")
                ui.label(f"📅 {datetime.now().strftime('%d/%m/%Y')}").classes(
                    "text-subtitle1"
                )

        # Tabs
        with ui.tabs().classes("w-full") as tabs:
            tab_resumen = ui.tab("📊 Resumen")
            tab_buscar = ui.tab("🔍 Buscar")
            tab_top = ui.tab("💎 Top Transacciones")
            tab_graficos = ui.tab("📈 Gráficos")

        with ui.tab_panels(tabs, value=tab_resumen).classes("w-full"):
            # TAB: Resumen General
            with ui.tab_panel(tab_resumen):
                ui.label("Resumen General").classes("text-h5 mb-4")

                resumen = gestor.get_resumen_general()

                with ui.grid(columns=4).classes("w-full gap-4"):
                    with ui.card().classes("p-4"):
                        ui.label("Total Transacciones").classes(
                            "text-caption text-grey-7"
                        )
                        ui.label(f"{resumen['total']:,}".replace(",", ".")).classes(
                            "text-h4 text-primary"
                        )

                    with ui.card().classes("p-4"):
                        ui.label("Suma Total").classes("text-caption text-grey-7")
                        ui.label(formatear_monto(resumen["suma_total"])).classes(
                            "text-h4 text-green"
                        )

                    with ui.card().classes("p-4"):
                        ui.label("Promedio").classes("text-caption text-grey-7")
                        ui.label(formatear_decimal(resumen["promedio"])).classes(
                            "text-h4 text-orange"
                        )

                    with ui.card().classes("p-4"):
                        ui.label("Período").classes("text-caption text-grey-7")
                        ui.label(f"{resumen['min_fecha']}").classes("text-body2")
                        ui.label(f"a {resumen['max_fecha']}").classes("text-body2")

                # Transacciones por mes
                ui.separator().classes("my-4")
                ui.label("Transacciones por Mes").classes("text-h6 mb-4")
                ui.label(
                    "💡 Haz clic en una fila para ver las transacciones de ese mes"
                ).classes("text-caption text-grey-7 mb-2")

                por_mes = gestor.get_transacciones_por_mes()

                columns = [
                    {"name": "mes", "label": "Mes", "field": "mes", "align": "left", "sortable": True},
                    {
                        "name": "cantidad",
                        "label": "Cantidad",
                        "field": "cantidad",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "total",
                        "label": "Total ($)",
                        "field": "total",
                        "align": "right",
                        "sortable": True,
                        ":sort": "(a, b, rowA, rowB) => rowA.total_raw - rowB.total_raw",
                    },
                ]

                # Formatear los montos en los datos
                por_mes_formateado = [
                    {
                        "mes": item["mes"],
                        "cantidad": item["cantidad"],
                        "total": formatear_monto(item["total"]),
                        "total_raw": item["total"],
                    }
                    for item in por_mes
                ]

                tabla_mes = ui.table(
                    columns=columns, 
                    rows=por_mes_formateado, 
                    row_key="mes",
                    pagination={'rowsPerPage': 0}  # 0 = mostrar todas las filas sin paginación
                ).classes("w-full cursor-pointer")

            # TAB: Buscar Transacciones
            with ui.tab_panel(tab_buscar):
                ui.label("Buscar Transacciones").classes("text-h5 mb-4")

                with ui.card().classes("w-full p-4 mb-4"):
                    termino_busqueda = ui.input(
                        label="Buscar por descripción",
                        placeholder="Ej: CINEMARK, UBER, etc.",
                    ).classes("w-full")

                    with ui.row().classes("w-full gap-4"):
                        fecha_inicio_input = ui.input(
                            label="Fecha inicio", placeholder="YYYY-MM-DD"
                        ).classes("flex-1")
                        fecha_fin_input = ui.input(
                            label="Fecha fin", placeholder="YYYY-MM-DD"
                        ).classes("flex-1")

                    incluir_ignoradas_check = ui.checkbox(
                        "Incluir transacciones ignoradas"
                    ).classes("mt-2")

                    # Contenedor para el badge de resumen
                    badge_resumen = ui.label().classes("mt-2")

                    def buscar():
                        resultados = gestor.buscar_transacciones(
                            termino=termino_busqueda.value,
                            fecha_inicio=fecha_inicio_input.value or None,
                            fecha_fin=fecha_fin_input.value or None,
                            incluir_ignoradas=incluir_ignoradas_check.value,
                        )

                        # Contar ignoradas y calcular totales
                        total = len(resultados)
                        ignoradas = sum(1 for r in resultados if r["ignorar"])
                        activas = total - ignoradas
                        
                        # Calcular total del valor mensual (solo transacciones activas)
                        total_valor_mensual = sum(r["valor_cuota"] for r in resultados if not r["ignorar"])

                        # Formatear montos y valores booleanos
                        resultados_formateados = [
                            {
                                "id": r["id"],  # Asegurar que el ID se mantenga
                                "fecha": r["fecha"],
                                "descripcion": r["descripcion"],
                                "titular": r["titular"],
                                "monto": formatear_monto(r["monto"]),
                                "monto_raw": r["monto"],  # Mantener valor original
                                "cuotas": r["cuotas"],
                                "valor_cuota": formatear_monto(r["valor_cuota"]),
                                "valor_cuota_raw": r["valor_cuota"],  # Mantener valor original
                                "compra_confirmada": r["compra_confirmada"],
                                "compra_confirmada_display": (
                                    "✔️" if r["compra_confirmada"] else "⏳"
                                ),
                                "enviado_toshl": r["enviado_toshl"],
                                "enviado_toshl_display": (
                                    "✅" if r["enviado_toshl"] else "❌"
                                ),
                                "es_facturado": r["es_facturado"],
                                "es_facturado_display": (
                                    "✅" if r["es_facturado"] else "❌"
                                ),
                                "ignorar": r["ignorar"],
                                "ignorar_display": "🚫" if r["ignorar"] else "",
                            }
                            for r in resultados
                        ]

                        tabla_resultados.rows = resultados_formateados
                        
                        # Actualizar badge de resumen - versión compacta con total mensual
                        if ignoradas > 0:
                            badge_resumen.set_text(
                                f"Total: {total} | Activas: {activas} | Ignoradas: {ignoradas} | Valor Mensual Total: {formatear_monto(total_valor_mensual)}"
                            )
                            badge_resumen.classes("text-caption text-orange-9 bg-orange-1 px-3 py-1 rounded", remove="text-green-9 bg-green-1")
                        else:
                            badge_resumen.set_text(
                                f"Total: {total} transacciones (todas activas) | Valor Mensual Total: {formatear_monto(total_valor_mensual)}"
                            )
                            badge_resumen.classes("text-caption text-green-9 bg-green-1 px-3 py-1 rounded", remove="text-orange-9 bg-orange-1")
                        
                        ui.notify(
                            f"Encontradas {total} transacciones",
                            type="positive",
                        )

                    ui.button("Buscar", on_click=buscar, icon="search").props(
                        "color=primary"
                    )

                # Tabla de resultados (definir antes de configurar el evento de clic)
                columns_busqueda = [
                    {
                        "name": "fecha",
                        "label": "Fecha",
                        "field": "fecha",
                        "align": "left",
                        "sortable": True,
                    },
                    {
                        "name": "descripcion",
                        "label": "Descripción",
                        "field": "descripcion",
                        "align": "left",
                        "sortable": True,
                    },
                    {
                        "name": "monto",
                        "label": "Monto Total ($)",
                        "field": "monto",
                        "align": "right",
                        "sortable": True,
                        ":sort": "(a, b, rowA, rowB) => rowA.monto_raw - rowB.monto_raw",
                    },
                    {
                        "name": "valor_cuota",
                        "label": "Valor Mensual ($)",
                        "field": "valor_cuota",
                        "align": "right",
                        "sortable": True,
                        ":sort": "(a, b, rowA, rowB) => rowA.valor_cuota_raw - rowB.valor_cuota_raw",
                    },
                    {
                        "name": "cuotas",
                        "label": "Cuotas",
                        "field": "cuotas",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "compra_confirmada_display",
                        "label": "Compra Confirmada",
                        "field": "compra_confirmada_display",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "es_facturado_display",
                        "label": "Facturado",
                        "field": "es_facturado_display",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "ignorar_display",
                        "label": "Visibilidad",
                        "field": "ignorar_display",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "enviado_toshl_display",
                        "label": "Enviado Toshl",
                        "field": "enviado_toshl_display",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "acciones",
                        "label": "Enviar Toshl",
                        "field": "acciones",
                        "align": "center",
                    },
                ]

                tabla_resultados = ui.table(
                    columns=columns_busqueda, 
                    rows=[], 
                    row_key="id",
                    pagination={'rowsPerPage': 0}
                ).classes("w-full")

                # Agregar slot para botón de ignorar - versión compacta
                tabla_resultados.add_slot(
                    "body-cell-ignorar_display",
                    r"""
                    <q-td :props="props" @click.stop="$parent.$emit('toggle_ignorar', props.row)">
                        <q-badge 
                            :color="props.row.ignorar ? 'orange' : 'green'"
                            :label="props.row.ignorar ? 'Ignorada' : 'Activa'"
                            class="cursor-pointer"
                        >
                            <q-tooltip>{{ props.row.ignorar ? 'Click para incluir' : 'Click para ignorar' }}</q-tooltip>
                        </q-badge>
                    </q-td>
                """,
                )

                # Agregar slot para botón de enviar a Toshl
                tabla_resultados.add_slot(
                    "body-cell-acciones",
                    """
                    <q-td :props="props">
                        <q-btn 
                            icon="send"
                            :color="props.row.enviado_toshl ? 'green' : 'primary'"
                            :disable="props.row.enviado_toshl || props.row.ignorar"
                            size="sm"
                            flat
                            round
                            @click="$parent.$emit('enviar_toshl', props.row)"
                        >
                            <q-tooltip>{{ props.row.enviado_toshl ? 'Ya enviado a Toshl' : (props.row.ignorar ? 'Transacción ignorada' : 'Enviar a Toshl') }}</q-tooltip>
                        </q-btn>
                    </q-td>
                """,
                )

                def on_toggle_ignorar(e):
                    row = e.args
                    transaccion_id = row["id"]
                    nuevo_estado = gestor.toggle_ignorar(transaccion_id)

                    # Actualizar la fila
                    for i, r in enumerate(tabla_resultados.rows):
                        if r["id"] == transaccion_id:
                            tabla_resultados.rows[i]["ignorar"] = nuevo_estado
                            tabla_resultados.rows[i]["ignorar_display"] = (
                                "🚫" if nuevo_estado else ""
                            )
                            break

                    tabla_resultados.update()

                    if nuevo_estado:
                        ui.notify(
                            "Transacción ignorada",
                            type="warning",
                            icon="block",
                        )
                    else:
                        ui.notify(
                            "Transacción activada",
                            type="positive",
                            icon="check_circle",
                        )

                tabla_resultados.on("toggle_ignorar", on_toggle_ignorar)

                def on_enviar_toshl(e):
                    row = e.args
                    transaccion_id = row["id"]

                    # Verificar que no esté enviada ni ignorada
                    if row["enviado_toshl"]:
                        ui.notify(
                            "Esta transacción ya fue enviada a Toshl",
                            type="warning",
                            icon="info",
                        )
                        return

                    if row["ignorar"]:
                        ui.notify(
                            "No se puede enviar una transacción ignorada",
                            type="warning",
                            icon="block",
                        )
                        return

                    # Enviar a Toshl
                    resultado = gestor.enviar_transaccion_a_toshl(transaccion_id)

                    if resultado["success"]:
                        # Actualizar la fila
                        for i, r in enumerate(tabla_resultados.rows):
                            if r["id"] == transaccion_id:
                                tabla_resultados.rows[i]["enviado_toshl"] = True
                                tabla_resultados.rows[i]["enviado_toshl_display"] = "✅"
                                break

                        tabla_resultados.update()
                        ui.notify(resultado["mensaje"], type="positive", icon="send")
                    else:
                        ui.notify(resultado["mensaje"], type="negative", icon="error")

                tabla_resultados.on("enviar_toshl", on_enviar_toshl)

                # Función para manejar clic en fila de tabla de meses
                def on_row_click_mes(mes_seleccionado):
                    from datetime import datetime, timedelta

                    # Calcular primer y último día del mes
                    fecha_inicio_input.value = f"{mes_seleccionado}-01"

                    # Calcular último día del mes
                    año, mes = mes_seleccionado.split("-")
                    if mes == "12":
                        siguiente_mes = f"{int(año)+1}-01-01"
                    else:
                        siguiente_mes = f"{año}-{int(mes)+1:02d}-01"

                    ultimo_dia = datetime.strptime(
                        siguiente_mes, "%Y-%m-%d"
                    ) - timedelta(days=1)
                    fecha_fin_input.value = ultimo_dia.strftime("%Y-%m-%d")

                    # Cambiar a la pestaña de búsqueda
                    tabs.set_value(tab_buscar)

                    # Ejecutar búsqueda automáticamente
                    buscar()

                    ui.notify(
                        f"Mostrando transacciones de {mes_seleccionado}", type="info"
                    )

                # Configurar el handler en la tabla de meses
                tabla_mes.on("rowClick", lambda e: on_row_click_mes(e.args[1]["mes"]))

            # TAB: Top Transacciones
            with ui.tab_panel(tab_top):
                ui.label("Top Transacciones Más Grandes").classes("text-h5 mb-4")

                limite = ui.slider(min=5, max=50, value=10, step=5).props(
                    "label-always"
                )
                ui.label().bind_text_from(
                    limite, "value", lambda v: f"Mostrando top {v}"
                )

                def actualizar_top():
                    top = gestor.get_top_transacciones(limite=int(limite.value))
                    # Formatear montos y valores booleanos
                    top_formateado = [
                        {
                            **t,
                            "monto": formatear_monto(t["monto"]),
                            "monto_raw": t["monto"],
                            "valor_cuota": formatear_monto(t["valor_cuota"]),
                            "valor_cuota_raw": t["valor_cuota"],
                            "compra_confirmada": (
                                "✔️" if t["compra_confirmada"] else "⏳"
                            ),
                            "enviado_toshl": "✅" if t["enviado_toshl"] else "❌",
                            "es_facturado_display": (
                                "✅" if t["es_facturado"] else "❌"
                            ),
                        }
                        for t in top
                    ]
                    tabla_top.rows = top_formateado

                limite.on("update:model-value", actualizar_top)

                columns_top = [
                    {
                        "name": "fecha",
                        "label": "Fecha",
                        "field": "fecha",
                        "align": "left",
                        "sortable": True,
                    },
                    {
                        "name": "descripcion",
                        "label": "Descripción",
                        "field": "descripcion",
                        "align": "left",
                        "sortable": True,
                    },
                    {
                        "name": "titular",
                        "label": "Titular",
                        "field": "titular",
                        "align": "left",
                        "sortable": True,
                    },
                    {
                        "name": "monto",
                        "label": "Monto Total ($)",
                        "field": "monto",
                        "align": "right",
                        "sortable": True,
                        ":sort": "(a, b, rowA, rowB) => rowA.monto_raw - rowB.monto_raw",
                    },
                    {
                        "name": "valor_cuota",
                        "label": "Valor Mensual ($)",
                        "field": "valor_cuota",
                        "align": "right",
                        "sortable": True,
                        ":sort": "(a, b, rowA, rowB) => rowA.valor_cuota_raw - rowB.valor_cuota_raw",
                    },
                    {
                        "name": "compra_confirmada",
                        "label": "Compra Confirmada",
                        "field": "compra_confirmada",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "enviado_toshl",
                        "label": "Enviado Toshl",
                        "field": "enviado_toshl",
                        "align": "center",
                        "sortable": True,
                    },
                    {
                        "name": "es_facturado_display",
                        "label": "Facturado",
                        "field": "es_facturado_display",
                        "align": "center",
                        "sortable": True,
                    },
                ]

                top_inicial = gestor.get_top_transacciones(limite=10)
                top_inicial_formateado = [
                    {
                        **t,
                        "monto": formatear_monto(t["monto"]),
                        "monto_raw": t["monto"],
                        "valor_cuota": formatear_monto(t["valor_cuota"]),
                        "valor_cuota_raw": t["valor_cuota"],
                        "compra_confirmada": ("✔️" if t["compra_confirmada"] else "⏳"),
                        "enviado_toshl": "✅" if t["enviado_toshl"] else "❌",
                        "es_facturado_display": (
                            "✅" if t["es_facturado"] else "❌"
                        ),
                    }
                    for t in top_inicial
                ]
                tabla_top = ui.table(
                    columns=columns_top, 
                    rows=top_inicial_formateado, 
                    row_key="fecha",
                    pagination={'rowsPerPage': 0}
                ).classes("w-full")

            # TAB: Gráficos
            with ui.tab_panel(tab_graficos):
                ui.label("Análisis Gráfico").classes("text-h5 mb-4")

                por_mes = gestor.get_transacciones_por_mes()

                # Gráfico de transacciones por mes
                with ui.card().classes("w-full p-4 mb-4"):
                    ui.label("Transacciones por Mes").classes("text-h6 mb-2")

                    ui.echart(
                        {
                            "xAxis": {
                                "type": "category",
                                "data": [item["mes"] for item in por_mes],
                            },
                            "yAxis": {"type": "value"},
                            "series": [
                                {
                                    "data": [item["cantidad"] for item in por_mes],
                                    "type": "bar",
                                    "itemStyle": {"color": "#1976D2"},
                                }
                            ],
                            "tooltip": {"trigger": "axis"},
                        }
                    ).classes("w-full h-64")

                # Gráfico de montos por mes
                with ui.card().classes("w-full p-4"):
                    ui.label("Montos Totales por Mes ($)").classes("text-h6 mb-2")

                    ui.echart(
                        {
                            "xAxis": {
                                "type": "category",
                                "data": [item["mes"] for item in por_mes],
                            },
                            "yAxis": {"type": "value"},
                            "series": [
                                {
                                    "data": [item["total"] for item in por_mes],
                                    "type": "line",
                                    "smooth": True,
                                    "areaStyle": {},
                                    "itemStyle": {"color": "#4CAF50"},
                                }
                            ],
                            "tooltip": {"trigger": "axis"},
                        }
                    ).classes("w-full h-64")

        # Footer
        with ui.footer().classes("bg-grey-2"):
            ui.label("💾 Base de datos: transacciones_falabella.db").classes(
                "text-caption"
            )


def crear_seccion_descargas():
    """Crea la sección de descargas (reutilizable)"""
    with ui.column().classes("w-full p-8"):
        with ui.card().classes("w-full p-6 mb-4"):
            ui.label("⬇️ Descargar Transacciones").classes("text-h5 mb-2")
            ui.label(
                "Descarga datos desde el Banco Falabella, importa archivos o procesa archivos existentes"
            ).classes("text-caption text-grey-7")

        # Log de salida
        log_output = ui.log(max_lines=100).classes("w-full h-96 mb-4")
        log_output.push("Sistema listo. Selecciona una opción de descarga.")

        with ui.row().classes("w-full gap-4"):
            # Card para Últimos Movimientos
            with ui.card().classes("flex-1 p-6"):
                ui.label("📥 Últimos Movimientos").classes("text-h6 mb-2")
                ui.label(
                    "Descarga los movimientos más recientes del mes actual"
                ).classes("text-caption text-grey-7 mb-4")

                ejecutando_ultimos = {"value": False}

                async def ejecutar_ultimos_movimientos():
                    if ejecutando_ultimos["value"]:
                        ui.notify(
                            "Ya hay una descarga en proceso", type="warning"
                        )
                        return

                    ejecutando_ultimos["value"] = True
                    boton_ultimos.disable()
                    boton_ultimos.props("loading")

                    try:
                        import asyncio
                        import subprocess
                        from concurrent.futures import ThreadPoolExecutor
                        import queue
                        import threading

                        log_output.clear()
                        log_output.push(
                            "🚀 Iniciando descarga de últimos movimientos..."
                        )

                        # Ejecutar el script en un thread separado
                        script_path = (
                            Path(__file__).parent / "get_ultimos_movimientos.py"
                        )

                        # Cola para comunicación entre threads
                        output_queue = queue.Queue()

                        def ejecutar_script():
                            try:
                                proceso = subprocess.Popen(
                                    [sys.executable, str(script_path)],
                                    stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT,
                                    cwd=str(Path(__file__).parent),
                                    text=True,
                                    encoding="utf-8",
                                    errors="replace",
                                    bufsize=1,
                                    universal_newlines=True,
                                )

                                # Leer output línea por línea
                                if proceso.stdout:
                                    for line in proceso.stdout:
                                        output_queue.put(
                                            ("line", line.rstrip())
                                        )

                                proceso.wait()
                                output_queue.put(("done", proceso.returncode))
                                return proceso.returncode
                            except Exception as e:
                                output_queue.put(("error", str(e)))
                                return -1

                        # Iniciar el proceso en un thread
                        loop = asyncio.get_event_loop()
                        executor = ThreadPoolExecutor()
                        future = loop.run_in_executor(executor, ejecutar_script)

                        # Leer output de la cola mientras el proceso corre
                        returncode = None
                        while returncode is None:
                            try:
                                # Esperar un poco para no bloquear
                                await asyncio.sleep(0.1)

                                # Procesar todos los mensajes en la cola
                                while not output_queue.empty():
                                    msg_type, msg_data = (
                                        output_queue.get_nowait()
                                    )

                                    if msg_type == "line":
                                        if msg_data:
                                            try:
                                                log_output.push(msg_data)
                                            except RuntimeError:
                                                pass
                                    elif msg_type == "done":
                                        returncode = msg_data
                                    elif msg_type == "error":
                                        try:
                                            log_output.push(
                                                f"❌ Error: {msg_data}"
                                            )
                                        except RuntimeError:
                                            pass
                                        returncode = -1
                            except queue.Empty:
                                pass
                            except Exception:
                                pass

                        # Esperar a que termine el future
                        try:
                            await future
                        except Exception:
                            pass
                        finally:
                            executor.shutdown(wait=False)

                        if returncode == 0:
                            try:
                                log_output.push(
                                    "\n✅ Descarga completada exitosamente"
                                )
                                ui.notify(
                                    "Últimos movimientos descargados",
                                    type="positive",
                                )
                            except RuntimeError:
                                pass
                        else:
                            try:
                                log_output.push(
                                    f"\n❌ Error: código de salida {returncode}"
                                )
                                ui.notify(
                                    "Error en la descarga", type="negative"
                                )
                            except RuntimeError:
                                pass

                    except Exception as e:
                        try:
                            import traceback

                            error_detalle = traceback.format_exc()
                            log_output.push(f"\n❌ Error: {str(e)}")
                            log_output.push(f"Detalle:\n{error_detalle}")
                            ui.notify(f"Error: {str(e)}", type="negative")
                        except RuntimeError:
                            pass

                    finally:
                        ejecutando_ultimos["value"] = False
                        boton_ultimos.enable()
                        boton_ultimos.props(remove="loading")

                boton_ultimos = ui.button(
                    "Descargar Últimos Movimientos",
                    on_click=ejecutar_ultimos_movimientos,
                    icon="download",
                ).props("color=primary")

                ui.separator().classes("my-3")
                ui.label("O importar archivo manualmente:").classes("text-caption text-grey-7 mb-2")

                async def importar_archivo_ultimos(e):
                    """Importa un archivo Excel manualmente para últimos movimientos"""
                    try:
                        log_output.clear()
                        log_output.push("📂 Importando archivo de últimos movimientos...")

                        # En NiceGUI, los archivos vienen en e.files
                        if not e.files:
                            ui.notify("No se seleccionó ningún archivo", type="warning")
                            return

                        # Tomar el primer archivo
                        archivo = e.files[0]
                        archivo_nombre = archivo.name if hasattr(archivo, 'name') else "archivo_subido.xlsx"
                        
                        log_output.push(f"📄 Archivo: {archivo_nombre}")

                        # Crear carpeta de destino si no existe
                        carpeta_destino = Path(__file__).parent / "ultimos_movimientos"
                        carpeta_destino.mkdir(exist_ok=True)

                        # Guardar archivo con timestamp
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        nombre_con_timestamp = f"movimientos_manual_{timestamp}.xlsx"
                        ruta_destino = carpeta_destino / nombre_con_timestamp

                        # Leer y guardar el archivo (await porque read() es async)
                        contenido = await archivo.read()
                        with open(ruta_destino, "wb") as f:
                            f.write(contenido)

                        log_output.push(f"✅ Archivo guardado: {nombre_con_timestamp}")

                        # Procesar el archivo directamente con la lógica de procesamiento
                        log_output.push("⚙️ Procesando archivo a base de datos...")

                        try:
                            from procesar_excel_a_sqlite import ProcesadorExcelSQLite

                            # Crear procesador
                            procesador = ProcesadorExcelSQLite("transacciones_falabella.db")

                            # Procesar el archivo
                            insertados, duplicados, errores, eliminados = procesador.procesar_excel(
                                str(ruta_destino),
                                carpeta_origen=str(carpeta_destino)
                            )

                            # Cerrar procesador
                            procesador.cerrar()

                            # Mostrar resultados
                            log_output.push(f"✅ Procesamiento completado:")
                            log_output.push(f"   • Insertados: {insertados}")
                            log_output.push(f"   • Duplicados (omitidos): {duplicados}")
                            if eliminados > 0:
                                log_output.push(f"   • Eliminados: {eliminados}")
                            if errores > 0:
                                log_output.push(f"   • Errores: {errores}")

                            if insertados > 0:
                                ui.notify(
                                    f"✅ {insertados} transacciones importadas",
                                    type="positive"
                                )
                            elif duplicados > 0:
                                ui.notify(
                                    f"⚠️ Todas las transacciones ya existían ({duplicados} duplicados)",
                                    type="warning"
                                )
                            else:
                                ui.notify(
                                    "⚠️ No se procesaron transacciones",
                                    type="warning"
                                )

                        except Exception as e:
                            log_output.push(f"❌ Error procesando: {str(e)}")
                            import traceback
                            error_detalle = traceback.format_exc()
                            log_output.push(f"Detalle:\n{error_detalle}")
                            ui.notify(f"Error procesando: {str(e)}", type="negative")

                    except Exception as e:
                        import traceback
                        error_detalle = traceback.format_exc()
                        log_output.push(f"❌ Error: {str(e)}")
                        log_output.push(f"Detalle:\n{error_detalle}")
                        ui.notify(f"Error: {str(e)}", type="negative")

                ui.upload(
                    label="Subir archivo Excel",
                    on_multi_upload=importar_archivo_ultimos,
                    auto_upload=True,
                ).props("accept=.xlsx,.xls color=teal icon=upload_file").classes("w-full")

            # Card para Movimientos Facturados
            with ui.card().classes("flex-1 p-6"):
                        ui.label("📥 Movimientos Facturados").classes("text-h6 mb-2")
                        ui.label(
                            "Descarga el historial completo de movimientos facturados"
                        ).classes("text-caption text-grey-7 mb-4")

                        # Selector de meses
                        with ui.row().classes("items-center gap-2 mb-4"):
                            ui.label("Meses a descargar:").classes("text-body2")
                            selector_meses = (
                                ui.select(
                                    options=list(range(1, 13)),
                                    value=6,
                                    label="Selecciona cantidad",
                                )
                                .classes("w-32")
                                .props("dense outlined")
                            )

                        ejecutando_facturados = {"value": False}

                        async def ejecutar_movimientos_facturados():
                            if ejecutando_facturados["value"]:
                                ui.notify(
                                    "Ya hay una descarga en proceso", type="warning"
                                )
                                return

                            ejecutando_facturados["value"] = True
                            boton_facturados.disable()
                            boton_facturados.props("loading")

                            try:
                                import asyncio
                                import subprocess
                                from concurrent.futures import ThreadPoolExecutor
                                import queue
                                import threading

                                log_output.clear()
                                meses = selector_meses.value
                                log_output.push(
                                    f"🚀 Iniciando descarga de movimientos facturados ({meses} meses)..."
                                )

                                # Ejecutar el script en un thread separado
                                script_path = (
                                    Path(__file__).parent
                                    / "get_movimientos_facturados.py"
                                )

                                # Cola para comunicación entre threads
                                output_queue = queue.Queue()

                                def ejecutar_script():
                                    try:
                                        proceso = subprocess.Popen(
                                            [
                                                sys.executable,
                                                str(script_path),
                                                str(meses),
                                            ],
                                            stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT,
                                            cwd=str(Path(__file__).parent),
                                            text=True,
                                            encoding="utf-8",
                                            errors="replace",
                                            bufsize=1,
                                            universal_newlines=True,
                                        )

                                        # Leer output línea por línea
                                        if proceso.stdout:
                                            for line in proceso.stdout:
                                                output_queue.put(
                                                    ("line", line.rstrip())
                                                )

                                        proceso.wait()
                                        output_queue.put(("done", proceso.returncode))
                                        return proceso.returncode
                                    except Exception as e:
                                        output_queue.put(("error", str(e)))
                                        return -1

                                # Iniciar el proceso en un thread
                                loop = asyncio.get_event_loop()
                                executor = ThreadPoolExecutor()
                                future = loop.run_in_executor(executor, ejecutar_script)

                                # Leer output de la cola mientras el proceso corre
                                returncode = None
                                while returncode is None:
                                    try:
                                        # Esperar un poco para no bloquear
                                        await asyncio.sleep(0.1)

                                        # Procesar todos los mensajes en la cola
                                        while not output_queue.empty():
                                            msg_type, msg_data = (
                                                output_queue.get_nowait()
                                            )

                                            if msg_type == "line":
                                                if msg_data:
                                                    try:
                                                        log_output.push(msg_data)
                                                    except RuntimeError:
                                                        pass
                                            elif msg_type == "done":
                                                returncode = msg_data
                                            elif msg_type == "error":
                                                try:
                                                    log_output.push(
                                                        f"❌ Error: {msg_data}"
                                                    )
                                                except RuntimeError:
                                                    pass
                                                returncode = -1
                                    except queue.Empty:
                                        pass
                                    except Exception:
                                        pass

                                # Esperar a que termine el future
                                try:
                                    await future
                                except Exception:
                                    pass
                                finally:
                                    executor.shutdown(wait=False)

                                if returncode == 0:
                                    try:
                                        log_output.push(
                                            "\n✅ Descarga completada exitosamente"
                                        )
                                        ui.notify(
                                            "Movimientos facturados descargados",
                                            type="positive",
                                        )
                                    except RuntimeError:
                                        pass
                                else:
                                    try:
                                        log_output.push(
                                            f"\n❌ Error: código de salida {returncode}"
                                        )
                                        ui.notify(
                                            "Error en la descarga", type="negative"
                                        )
                                    except RuntimeError:
                                        pass

                            except Exception as e:
                                try:
                                    import traceback

                                    error_detalle = traceback.format_exc()
                                    log_output.push(f"\n❌ Error: {str(e)}")
                                    log_output.push(f"Detalle:\n{error_detalle}")
                                    ui.notify(f"Error: {str(e)}", type="negative")
                                except RuntimeError:
                                    pass

                            finally:
                                ejecutando_facturados["value"] = False
                                boton_facturados.enable()
                                boton_facturados.props(remove="loading")

                        boton_facturados = ui.button(
                            "Descargar Movimientos Facturados",
                            on_click=ejecutar_movimientos_facturados,
                            icon="download",
                        ).props("color=secondary")

                        ui.separator().classes("my-3")
                        ui.label("O importar archivo manualmente:").classes("text-caption text-grey-7 mb-2")

                        async def importar_archivo_facturados(e):
                            """Importa un archivo Excel manualmente para movimientos facturados"""
                            try:
                                log_output.clear()
                                log_output.push("📂 Importando archivo de movimientos facturados...")

                                # En NiceGUI, los archivos vienen en e.files
                                if not e.files:
                                    ui.notify("No se seleccionó ningún archivo", type="warning")
                                    return

                                # Tomar el primer archivo
                                archivo = e.files[0]
                                archivo_nombre = archivo.name if hasattr(archivo, 'name') else "archivo_subido.xlsx"
                                
                                log_output.push(f"📄 Archivo: {archivo_nombre}")

                                # Crear carpeta de destino si no existe
                                carpeta_destino = Path(__file__).parent / "movimientos_facturados"
                                carpeta_destino.mkdir(exist_ok=True)

                                # Guardar archivo con timestamp
                                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                                nombre_con_timestamp = f"movimientos_manual_{timestamp}.xlsx"
                                ruta_destino = carpeta_destino / nombre_con_timestamp

                                # Leer y guardar el archivo (await porque read() es async)
                                contenido = await archivo.read()
                                with open(ruta_destino, "wb") as f:
                                    f.write(contenido)

                                log_output.push(f"✅ Archivo guardado: {nombre_con_timestamp}")

                                # Procesar el archivo directamente con la lógica de procesamiento
                                log_output.push("⚙️ Procesando archivo a base de datos...")

                                try:
                                    from procesar_excel_a_sqlite import ProcesadorExcelSQLite

                                    # Crear procesador
                                    procesador = ProcesadorExcelSQLite("transacciones_falabella.db")

                                    # Procesar el archivo
                                    insertados, duplicados, errores, eliminados = procesador.procesar_excel(
                                        str(ruta_destino),
                                        carpeta_origen=str(carpeta_destino)
                                    )

                                    # Cerrar procesador
                                    procesador.cerrar()

                                    # Mostrar resultados
                                    log_output.push(f"✅ Procesamiento completado:")
                                    log_output.push(f"   • Insertados: {insertados}")
                                    log_output.push(f"   • Duplicados (omitidos): {duplicados}")
                                    if eliminados > 0:
                                        log_output.push(f"   • Eliminados: {eliminados}")
                                    if errores > 0:
                                        log_output.push(f"   • Errores: {errores}")

                                    if insertados > 0:
                                        ui.notify(
                                            f"✅ {insertados} transacciones importadas",
                                            type="positive"
                                        )
                                    elif duplicados > 0:
                                        ui.notify(
                                            f"⚠️ Todas las transacciones ya existían ({duplicados} duplicados)",
                                            type="warning"
                                        )
                                    else:
                                        ui.notify(
                                            "⚠️ No se procesaron transacciones",
                                            type="warning"
                                        )

                                except Exception as e:
                                    log_output.push(f"❌ Error procesando: {str(e)}")
                                    import traceback
                                    error_detalle = traceback.format_exc()
                                    log_output.push(f"Detalle:\n{error_detalle}")
                                    ui.notify(f"Error procesando: {str(e)}", type="negative")

                            except Exception as e:
                                import traceback
                                error_detalle = traceback.format_exc()
                                log_output.push(f"❌ Error: {str(e)}")
                                log_output.push(f"Detalle:\n{error_detalle}")
                                ui.notify(f"Error: {str(e)}", type="negative")

                        ui.upload(
                            label="Subir archivo Excel",
                            on_multi_upload=importar_archivo_facturados,
                            auto_upload=True,
                        ).props("accept=.xlsx,.xls color=teal icon=upload_file").classes("w-full")

            ui.separator().classes("my-4")

        # Card para Procesar Archivos Existentes
        with ui.card().classes("w-full p-6 bg-green-1"):
            ui.label("📂 Procesar Archivos Existentes").classes("text-h6 mb-2")
            ui.label(
                "Procesa todos los archivos Excel que ya están en las carpetas sin necesidad de descargarlos nuevamente"
            ).classes("text-caption text-grey-8 mb-4")

            async def procesar_archivos_existentes():
                """Procesa todos los archivos Excel existentes en ambas carpetas"""
                try:
                    log_output.clear()
                    log_output.push("🔍 Buscando archivos Excel en carpetas...")

                    from procesar_excel_a_sqlite import ProcesadorExcelSQLite

                    # Crear procesador
                    procesador = ProcesadorExcelSQLite("transacciones_falabella.db")

                    # Definir carpetas a procesar
                    carpetas = [
                        Path(__file__).parent / "ultimos_movimientos",
                        Path(__file__).parent / "movimientos_facturados"
                    ]

                    total_insertados = 0
                    total_duplicados = 0
                    total_errores = 0
                    total_eliminados = 0
                    archivos_procesados = 0

                    for carpeta in carpetas:
                        if not carpeta.exists():
                            log_output.push(f"⚠️ Carpeta no existe: {carpeta.name}")
                            continue

                        log_output.push(f"\n📁 Procesando carpeta: {carpeta.name}")

                        # Buscar archivos Excel
                        archivos_excel = list(carpeta.glob("*.xlsx")) + list(carpeta.glob("*.xls"))

                        if not archivos_excel:
                            log_output.push(f"   ℹ️ No se encontraron archivos Excel")
                            continue

                        log_output.push(f"   📄 Encontrados {len(archivos_excel)} archivo(s)")

                        # Procesar cada archivo
                        for archivo in archivos_excel:
                            try:
                                log_output.push(f"   ⚙️ Procesando: {archivo.name}")
                                
                                insertados, duplicados, errores, eliminados = procesador.procesar_excel(
                                    str(archivo),
                                    carpeta_origen=str(carpeta)
                                )

                                archivos_procesados += 1
                                total_insertados += insertados
                                total_duplicados += duplicados
                                total_errores += errores
                                total_eliminados += eliminados

                                log_output.push(f"      ✓ Insertados: {insertados} | Duplicados: {duplicados} | Errores: {errores}")

                            except Exception as e:
                                log_output.push(f"      ❌ Error en {archivo.name}: {str(e)}")
                                total_errores += 1

                    # Cerrar procesador
                    procesador.cerrar()

                    # Mostrar resumen final
                    log_output.push(f"\n{'='*60}")
                    log_output.push(f"📊 RESUMEN FINAL")
                    log_output.push(f"{'='*60}")
                    log_output.push(f"Archivos procesados: {archivos_procesados}")
                    log_output.push(f"Transacciones insertadas: {total_insertados}")
                    log_output.push(f"Duplicados (omitidos): {total_duplicados}")
                    if total_eliminados > 0:
                        log_output.push(f"Eliminados: {total_eliminados}")
                    if total_errores > 0:
                        log_output.push(f"Errores: {total_errores}")
                    log_output.push(f"{'='*60}")

                    if total_insertados > 0:
                        ui.notify(
                            f"✅ {total_insertados} transacciones procesadas desde {archivos_procesados} archivo(s)",
                            type="positive"
                        )
                    elif total_duplicados > 0:
                        ui.notify(
                            f"⚠️ Archivos procesados pero todo era duplicado ({total_duplicados} duplicados)",
                            type="warning"
                        )
                    elif archivos_procesados == 0:
                        ui.notify(
                            "ℹ️ No se encontraron archivos Excel para procesar",
                            type="info"
                        )
                    else:
                        ui.notify(
                            "⚠️ Archivos procesados sin cambios",
                            type="warning"
                        )

                except Exception as e:
                    import traceback
                    error_detalle = traceback.format_exc()
                    log_output.push(f"\n❌ Error: {str(e)}")
                    log_output.push(f"Detalle:\n{error_detalle}")
                    ui.notify(f"Error: {str(e)}", type="negative")

            ui.button(
                "🔄 Procesar Todos los Archivos Existentes",
                on_click=procesar_archivos_existentes,
                icon="folder_open",
            ).props("color=positive size=lg").classes("w-full")

            ui.label("Este botón procesará todos los archivos .xlsx y .xls encontrados en:").classes("text-caption text-grey-7 mt-3")
            ui.label("  • ultimos_movimientos/").classes("text-caption text-grey-7")
            ui.label("  • movimientos_facturados/").classes("text-caption text-grey-7")

        ui.separator().classes("my-4")

        # Información adicional
        with ui.card().classes("w-full p-4 bg-blue-1"):
            ui.label("ℹ️ Información").classes("text-subtitle1 mb-2")
            ui.label(
                "• Los scripts de descarga se ejecutan con el navegador visible"
            ).classes("text-caption")
            ui.label(
                "• Puedes ver el progreso en tiempo real en el log"
            ).classes("text-caption")
            ui.label(
                "• Los archivos se guardarán en carpetas específicas con timestamp"
            ).classes("text-caption")
            ui.label(
                "• Las transacciones se procesarán automáticamente a la base de datos"
            ).classes("text-caption")
            ui.label(
                "• Usa la opción de importación manual si ya tienes archivos Excel descargados"
            ).classes("text-caption text-teal-9 font-bold")
            ui.label(
                "• O usa el botón verde para procesar todos los archivos existentes de una vez"
            ).classes("text-caption text-green-9 font-bold")


def main():
    """Función principal"""
    crear_dashboard()

    ui.run(
        title="🏦 Transacciones Banco Falabella",
        favicon="💳",
        dark=False,
        reload=True,
        port=8080,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
