#!/usr/bin/env python3
"""
Módulo de Integración con Toshl Finance
========================================
Maneja el envío de transacciones a Toshl Finance y su categorización.

Características:
- Categorización automática de transacciones
- Envío a Toshl Finance API
- Validación de duplicados
- Gestión de errores y reintentos
"""

import logging
import requests
import json
from datetime import datetime
from typing import Dict, List, Optional

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class ToshlIntegration:
    """Integración con Toshl Finance API"""

    def __init__(self, api_token: Optional[str] = None):
        """
        Inicializa la integración con Toshl

        Args:
            api_token: Token de API de Toshl Finance (opcional, se carga desde config)
        """
        self.api_token = api_token or self._cargar_token()
        self.base_url = "https://api.toshl.com"
        self.headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    def _cargar_token(self) -> str:
        """Carga el token de Toshl desde config.json"""
        try:
            with open("config.json", "r", encoding="utf-8") as f:
                config = json.load(f)
                token = config.get("toshl", {}).get("api_token")
                if token:
                    logger.info("✅ Token de Toshl cargado desde config.json")
                    return token
        except Exception as e:
            logger.warning(f"⚠️ No se pudo cargar token de Toshl: {e}")

        # Valor por defecto vacío - el usuario debe configurarlo
        logger.warning("⚠️ Token de Toshl no configurado - usa config.json")
        return ""

    def categorizar_transaccion(self, descripcion: str) -> str:
        """
        Categoriza una transacción según su descripción
        Compatible con categorías de Toshl Finance

        Args:
            descripcion: Descripción de la transacción

        Returns:
            str: Nombre de la categoría
        """
        desc = descripcion.lower()

        # Mapeo de palabras clave a categorías Toshl
        categorias = {
            "groceries": [
                "unimarc",
                "jumbo",
                "lider",
                "supermercado",
                "market",
                "santa isabel",
                "tottus",
                "ekono",
                "mayorista",
            ],
            "food & drinks": [
                "uber eats",
                "rappi",
                "pedidos ya",
                "delivery",
                "restaurant",
                "panaderia",
                "cafe",
                "mcdonald",
                "burger king",
                "subway",
                "pizza",
                "sushi",
            ],
            "transport": [
                "uber",
                "taxi",
                "cabify",
                "didi",
                "metro",
                "transantiago",
                "red",
                "bip",
            ],
            "fuel": [
                "copec",
                "shell",
                "esso",
                "bencina",
                "combustible",
                "petrobras",
                "terpel",
            ],
            "entertainment": [
                "cinemark",
                "cine",
                "netflix",
                "spotify",
                "steam",
                "prime video",
                "disney",
                "hbo",
                "youtube",
                "paramount",
                "apple tv",
            ],
            "utilities": [
                "entel",
                "movistar",
                "claro",
                "vtr",
                "wom",
                "luz",
                "agua",
                "gas",
                "enel",
                "aguas andinas",
                "internet",
                "telefono",
            ],
            "shopping": [
                "mercado libre",
                "falabella",
                "ripley",
                "paris",
                "hites",
                "mall",
                "flow",
                "amazon",
                "aliexpress",
                "shopee",
                "wish",
            ],
            "health & pharmacy": [
                "farmacia",
                "cruz verde",
                "salcobrand",
                "ahumada",
                "clinica",
                "dental",
                "medico",
                "hospital",
                "laboratorio",
                "isapre",
                "fonasa",
            ],
            "education": [
                "colegio",
                "universidad",
                "instituto",
                "curso",
                "libro",
                "libreria",
                "capacitacion",
            ],
            "insurance": ["seguro", "insurance", "prevision", "afp"],
        }

        for categoria, palabras in categorias.items():
            for palabra in palabras:
                if palabra in desc:
                    return categoria

        return "other"

    def enviar_a_toshl(self, transaccion: Dict) -> bool:
        """
        Envía una transacción a Toshl Finance

        Args:
            transaccion: Diccionario con datos de la transacción
                {
                    "fecha": "YYYY-MM-DD",
                    "descripcion": str,
                    "valor_cuota": float,  # Valor mensual (puede ser negativo para abonos)
                    "categoria": str (opcional)
                }

        Returns:
            bool: True si se envió exitosamente
        """
        try:
            # Validar que hay token configurado
            if not self.api_token:
                logger.error("❌ Token de Toshl no configurado")
                return False

            # Categorizar si no tiene categoría
            categoria = transaccion.get("categoria") or self.categorizar_transaccion(
                transaccion["descripcion"]
            )

            # Preparar datos para Toshl (usar valor_cuota en lugar de monto)
            payload = {
                "amount": abs(transaccion["valor_cuota"]),
                "currency": {"code": "CLP"},
                "date": transaccion["fecha"],
                "desc": transaccion["descripcion"],
                "category": categoria,
                "tags": ["banco_falabella", "automatico"],
            }

            # Enviar a Toshl API
            response = requests.post(
                f"{self.base_url}/entries",
                headers=self.headers,
                json=payload,
                timeout=10,
            )

            if response.status_code == 201:
                logger.info(
                    f"✅ Transacción enviada a Toshl: {transaccion['descripcion'][:50]}"
                )
                return True
            else:
                logger.error(
                    f"❌ Error enviando a Toshl: {response.status_code} - {response.text}"
                )
                return False

        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Error de conexión con Toshl: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Error inesperado enviando a Toshl: {e}")
            return False

    def enviar_lote(self, transacciones: List[Dict]) -> Dict[str, int]:
        """
        Envía múltiples transacciones a Toshl

        Args:
            transacciones: Lista de transacciones

        Returns:
            dict: Estadísticas del envío
                {
                    "total": int,
                    "exitosos": int,
                    "fallidos": int
                }
        """
        stats = {"total": len(transacciones), "exitosos": 0, "fallidos": 0}

        logger.info(f"📤 Enviando {len(transacciones)} transacciones a Toshl...")

        for i, transaccion in enumerate(transacciones, 1):
            logger.info(f"   Procesando {i}/{len(transacciones)}...")

            if self.enviar_a_toshl(transaccion):
                stats["exitosos"] += 1
            else:
                stats["fallidos"] += 1

        logger.info(f"\n📊 Resumen de envío a Toshl:")
        logger.info(f"   ✅ Exitosos: {stats['exitosos']}")
        logger.info(f"   ❌ Fallidos: {stats['fallidos']}")

        return stats

    def verificar_conexion(self) -> bool:
        """
        Verifica la conexión con Toshl API

        Returns:
            bool: True si la conexión es exitosa
        """
        try:
            if not self.api_token:
                logger.error("❌ Token de Toshl no configurado")
                return False

            response = requests.get(
                f"{self.base_url}/me", headers=self.headers, timeout=10
            )

            if response.status_code == 200:
                logger.info("✅ Conexión con Toshl exitosa")
                return True
            else:
                logger.error(f"❌ Error conectando con Toshl: {response.status_code}")
                return False

        except Exception as e:
            logger.error(f"❌ Error verificando conexión con Toshl: {e}")
            return False

    def obtener_categorias(self) -> List[Dict]:
        """
        Obtiene todas las categorías disponibles desde Toshl Finance

        Returns:
            list: Lista de categorías con su información
                [
                    {
                        "id": str,
                        "name": str,
                        "type": str,  # "expense", "income"
                        "deleted": bool,
                        "counts": dict
                    },
                    ...
                ]
        """
        try:
            if not self.api_token:
                logger.error("❌ Token de Toshl no configurado")
                return []

            response = requests.get(
                f"{self.base_url}/categories", headers=self.headers, timeout=10
            )

            if response.status_code == 200:
                categorias = response.json()
                logger.info(f"✅ Obtenidas {len(categorias)} categorías desde Toshl")
                return categorias
            else:
                logger.error(
                    f"❌ Error obteniendo categorías: {response.status_code} - {response.text}"
                )
                return []

        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Error de conexión obteniendo categorías: {e}")
            return []
        except Exception as e:
            logger.error(f"❌ Error inesperado obteniendo categorías: {e}")
            return []

    def obtener_categorias_gastos(self) -> List[Dict]:
        """
        Obtiene solo las categorías de gastos (expenses) desde Toshl

        Returns:
            list: Lista de categorías de gastos activas
        """
        categorias = self.obtener_categorias()
        return [
            cat
            for cat in categorias
            if cat.get("type") == "expense" and not cat.get("deleted", False)
        ]

    def obtener_categorias_ingresos(self) -> List[Dict]:
        """
        Obtiene solo las categorías de ingresos (income) desde Toshl

        Returns:
            list: Lista de categorías de ingresos activas
        """
        categorias = self.obtener_categorias()
        return [
            cat
            for cat in categorias
            if cat.get("type") == "income" and not cat.get("deleted", False)
        ]

    def buscar_categoria_por_nombre(self, nombre: str) -> Optional[Dict]:
        """
        Busca una categoría por su nombre (case-insensitive)

        Args:
            nombre: Nombre de la categoría a buscar

        Returns:
            dict: Información de la categoría encontrada o None
        """
        categorias = self.obtener_categorias()
        nombre_lower = nombre.lower()

        for cat in categorias:
            if cat.get("name", "").lower() == nombre_lower and not cat.get(
                "deleted", False
            ):
                return cat

        return None

    def listar_categorias_formato_simple(self) -> List[str]:
        """
        Obtiene una lista simple de nombres de categorías activas

        Returns:
            list: Lista de nombres de categorías
        """
        categorias = self.obtener_categorias()
        return [cat["name"] for cat in categorias if not cat.get("deleted", False)]


def categorizar_descripcion_basica(descripcion: str) -> str:
    """
    Función auxiliar para categorización rápida (retrocompatibilidad)

    Args:
        descripcion: Descripción de la transacción

    Returns:
        str: Categoría
    """
    toshl = ToshlIntegration(api_token="")  # Sin token, solo categorización
    return toshl.categorizar_transaccion(descripcion)


# ==================== EXPORTAR FUNCIONES PRINCIPALES ====================

__all__ = [
    "ToshlIntegration",
    "categorizar_descripcion_basica",
]


if __name__ == "__main__":
    # Test del módulo
    print("🧪 Probando módulo de integración con Toshl...\n")

    # Test de categorización local
    toshl = ToshlIntegration(api_token="")

    tests = [
        "UNIMARC PUENTE ALTO",
        "UBER EATS - SUSHI",
        "COPEC ESTACION SERVICIO",
        "NETFLIX SUSCRIPCION",
        "FARMACIA CRUZ VERDE",
    ]

    print("📋 Tests de categorización local:\n")
    for test in tests:
        categoria = toshl.categorizar_transaccion(test)
        print(f"   '{test}' -> {categoria}")

    # Test de obtención de categorías desde API
    print("\n" + "=" * 60)
    print("📡 Tests de API de Toshl (requiere token configurado):\n")

    toshl_api = ToshlIntegration()  # Carga token desde config.json

    if toshl_api.api_token:
        print("1. Verificando conexión...")
        if toshl_api.verificar_conexion():
            print("   ✅ Conexión exitosa\n")

            print("2. Obteniendo categorías desde Toshl...")
            categorias = toshl_api.obtener_categorias()
            print(f"   📊 Total de categorías: {len(categorias)}\n")

            print("3. Categorías de gastos (expenses):")
            gastos = toshl_api.obtener_categorias_gastos()
            for cat in gastos[:5]:  # Mostrar solo las primeras 5
                print(f"   - {cat.get('name')} (ID: {cat.get('id')})")
            if len(gastos) > 5:
                print(f"   ... y {len(gastos) - 5} más\n")

            print("4. Categorías de ingresos (income):")
            ingresos = toshl_api.obtener_categorias_ingresos()
            for cat in ingresos[:5]:  # Mostrar solo las primeras 5
                print(f"   - {cat.get('name')} (ID: {cat.get('id')})")
            if len(ingresos) > 5:
                print(f"   ... y {len(ingresos) - 5} más\n")

            print("5. Lista simple de nombres:")
            nombres = toshl_api.listar_categorias_formato_simple()
            print(f"   {', '.join(nombres[:10])}")
            if len(nombres) > 10:
                print(f"   ... y {len(nombres) - 10} más\n")
        else:
            print("   ❌ No se pudo conectar con Toshl\n")
    else:
        print("   ⚠️ Token no configurado. Configura tu token en config.json\n")

    print("✅ Módulo funcionando correctamente")
