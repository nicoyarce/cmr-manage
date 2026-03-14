#!/usr/bin/env python3
"""
Script para Enviar Transacciones a Toshl Finance
================================================
Lee transacciones de SQLite y las envía a Toshl Finance.
Marca las transacciones enviadas en la base de datos.

Uso:
    python enviar_a_toshl.py [--todas] [--fecha-desde YYYY-MM-DD]
"""

import sqlite3
import argparse
import logging
from datetime import datetime
from toshl_integration import ToshlIntegration

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class EnviadorToshl:
    """Envía transacciones de SQLite a Toshl Finance"""

    def __init__(self, db_path="transacciones_falabella.db"):
        self.db_path = db_path
        self.toshl = ToshlIntegration()

    def obtener_transacciones_pendientes(
        self, fecha_desde=None, incluir_enviadas=False
    ):
        """
        Obtiene transacciones que no han sido enviadas a Toshl (excluyendo ignoradas)

        Args:
            fecha_desde: Fecha mínima (YYYY-MM-DD) opcional
            incluir_enviadas: Si True, incluye también las ya enviadas

        Returns:
            list: Lista de transacciones
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        query = """
            SELECT id, fecha, descripcion, valor_cuota, pendiente_confirmacion
            FROM transacciones
            WHERE (ignorar = 0 OR ignorar IS NULL)
        """
        params = []

        if not incluir_enviadas:
            query += " AND enviado_toshl = 0"

        if fecha_desde:
            query += " AND fecha >= ?"
            params.append(fecha_desde)

        query += " ORDER BY fecha DESC"

        cursor.execute(query, params)
        resultados = cursor.fetchall()
        conn.close()

        return [
            {
                "id": id,
                "fecha": fecha,
                "descripcion": descripcion,
                "valor_cuota": valor_cuota,
                "pendiente_confirmacion": bool(pendiente_confirmacion),
            }
            for id, fecha, descripcion, valor_cuota, pendiente_confirmacion in resultados
        ]

    def marcar_como_enviado(self, transaccion_id):
        """
        Marca una transacción como enviada a Toshl

        Args:
            transaccion_id: ID de la transacción
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE transacciones
            SET enviado_toshl = 1
            WHERE id = ?
        """,
            (transaccion_id,),
        )

        conn.commit()
        conn.close()

    def enviar_transacciones(self, transacciones):
        """
        Envía transacciones a Toshl y las marca como enviadas

        Args:
            transacciones: Lista de transacciones

        Returns:
            dict: Estadísticas del envío
        """
        stats = {
            "total": len(transacciones),
            "exitosos": 0,
            "fallidos": 0,
            "omitidos": 0,
        }

        logger.info(f"📤 Procesando {len(transacciones)} transacciones...")

        for i, trans in enumerate(transacciones, 1):
            logger.info(
                f"\n[{i}/{len(transacciones)}] Procesando: {trans['descripcion'][:50]}"
            )

            # Omitir transacciones pendientes de confirmación si se desea
            if trans["pendiente_confirmacion"]:
                logger.info("   ⏭️  Omitida (pendiente de confirmación)")
                stats["omitidos"] += 1
                continue

            # Enviar a Toshl
            if self.toshl.enviar_a_toshl(trans):
                # Marcar como enviada en SQLite
                self.marcar_como_enviado(trans["id"])
                stats["exitosos"] += 1
                logger.info("   ✅ Enviada y marcada")
            else:
                stats["fallidos"] += 1
                logger.info("   ❌ Falló el envío")

        return stats

    def mostrar_resumen(self, stats):
        """Muestra resumen de envío"""
        print("\n" + "=" * 60)
        print("📊 RESUMEN DE ENVÍO A TOSHL")
        print("=" * 60)
        print(f"Total procesadas: {stats['total']}")
        print(f"✅ Enviadas exitosamente: {stats['exitosos']}")
        print(f"⏭️  Omitidas (pendientes de confirmación): {stats['omitidos']}")
        print(f"❌ Fallidas: {stats['fallidos']}")
        print("=" * 60)


def main():
    """Función principal"""
    parser = argparse.ArgumentParser(
        description="Envía transacciones de SQLite a Toshl Finance"
    )
    parser.add_argument(
        "--todas",
        action="store_true",
        help="Incluir también transacciones ya enviadas",
    )
    parser.add_argument(
        "--fecha-desde",
        type=str,
        help="Fecha mínima (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--incluir-por-confirmar",
        action="store_true",
        help="Incluir transacciones por confirmar (con *)",
    )

    args = parser.parse_args()

    print("=" * 60)
    print("📤 ENVIADOR DE TRANSACCIONES A TOSHL FINANCE")
    print("=" * 60)

    # Crear enviador
    enviador = EnviadorToshl()

    # Verificar conexión con Toshl
    print("\n🔍 Verificando conexión con Toshl...")
    if not enviador.toshl.verificar_conexion():
        print("❌ No se pudo conectar con Toshl - verifica tu token en config.json")
        return

    # Obtener transacciones pendientes
    print(f"\n📋 Obteniendo transacciones...")
    transacciones = enviador.obtener_transacciones_pendientes(
        fecha_desde=args.fecha_desde,
        incluir_enviadas=args.todas,
    )

    if not transacciones:
        print("ℹ️  No hay transacciones pendientes de enviar")
        return

    print(f"   Encontradas: {len(transacciones)} transacciones")

    # Confirmar envío
    if not args.todas:
        respuesta = input(
            f"\n¿Enviar {len(transacciones)} transacciones a Toshl? (s/n): "
        )
        if respuesta.lower() != "s":
            print("❌ Operación cancelada")
            return

    # Enviar transacciones
    stats = enviador.enviar_transacciones(transacciones)

    # Mostrar resumen
    enviador.mostrar_resumen(stats)


if __name__ == "__main__":
    main()
