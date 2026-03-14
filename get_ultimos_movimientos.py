"""
Descargador de Últimos Movimientos - Banco Falabella
====================================================
Descarga automática de Excel con últimos movimientos en vivo.

Características:
- Descarga automática de Excel
- Procesamiento a SQLite
- Detección de movimientos por confirmar (con asterisco)
- Integración opcional con Toshl Finance
- Búsqueda en Shadow DOM para encontrar botones de descarga

IMPORTANTE: El sitio de Banco Falabella usa Shadow DOM, por lo que los botones
de descarga no están en el DOM normal. Este script incluye funciones especiales
para buscar y hacer clic en elementos dentro del Shadow DOM.
"""

import time
import os
from datetime import datetime
from selenium import webdriver
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException
import logging

# Importar módulos compartidos
from banco_falabella_auth import (
    configurar_firefox as configurar_firefox_base,
    hacer_login,
    cerrar_todos_los_modales,
    pausa_inteligente,
    verificar_y_extender_sesion,
)
from procesar_excel_a_sqlite import ProcesadorExcelSQLite
from toshl_integration import ToshlIntegration

# Configurar encoding UTF-8 para evitar errores con emojis en Windows
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore
    except (AttributeError, Exception):
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore
    except (AttributeError, Exception):
        pass

# Configurar logging profesional
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("ultimos_movimientos.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)


# ==================== CONFIGURACIÓN ====================


class ConfigDescargador:
    """Configuración para descarga de últimos movimientos"""

    def __init__(self):
        self.modo = "normal"
        # Usar una única carpeta sin timestamp
        self.carpeta_nombre = "ultimos_movimientos"
        self.ruta_descargas = os.path.abspath(self.carpeta_nombre)
        self._crear_carpeta()

    def _crear_carpeta(self):
        """Crea la carpeta de descargas si no existe"""
        if not os.path.exists(self.ruta_descargas):
            os.makedirs(self.ruta_descargas)
            logger.info(f"📁 Carpeta creada: {self.ruta_descargas}")
        else:
            logger.info(f"📁 Usando carpeta existente: {self.ruta_descargas}")


# ==================== FUNCIONES DE NAVEGACIÓN ====================


def configurar_firefox(config):
    """Configura Firefox usando el módulo de autenticación"""
    options = configurar_firefox_base(
        modo=config.modo, carpeta_descargas=config.ruta_descargas
    )
    service = Service(GeckoDriverManager().install())
    driver = webdriver.Firefox(service=service, options=options)
    return driver


def navegar_a_detalle(driver, config):
    """Navega a la página de detalle de tarjeta"""
    try:
        logger.info("🔗 Navegando a detalle de tarjeta...")
        enlace_detalle = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.ID, "cardDetail0"))
        )
        enlace_detalle.click()
        logger.info("⏳ Esperando que cargue la página...")
        pausa_inteligente(config.modo, 3, 5)
        return True
    except Exception as e:
        logger.error(f"❌ Error navegando a detalle: {e}")
        return False


def buscar_en_shadow_dom(driver, selector):
    """Versión mejorada - Busca elementos dentro de Shadow DOM recursivamente"""
    return driver.execute_script(
        """
        function findInShadowDOMRecursive(selector) {
            const results = [];
            const visited = new Set();
            
            function searchElement(root, depth = 0) {
                if (depth > 10) return; // Prevenir recursión infinita
                
                try {
                    // Buscar en el root actual
                    const elements = root.querySelectorAll(selector);
                    for (let element of elements) {
                        if (!visited.has(element)) {
                            visited.add(element);
                            results.push(element);
                        }
                    }
                } catch(e) {
                    console.log('Error querying selector:', e);
                }
                
                // Buscar recursivamente en shadow roots
                try {
                    const walker = document.createTreeWalker(
                        root,
                        NodeFilter.SHOW_ELEMENT,
                        null,
                        false
                    );
                    
                    let node;
                    while (node = walker.nextNode()) {
                        if (node.shadowRoot && !visited.has(node.shadowRoot)) {
                            visited.add(node.shadowRoot);
                            searchElement(node.shadowRoot, depth + 1);
                        }
                    }
                } catch(e) {
                    console.log('Error walking tree:', e);
                }
            }
            
            searchElement(document);
            return results;
        }
        
        return findInShadowDOMRecursive(arguments[0]);
    """,
        selector,
    )


def debug_shadow_dom_simple(driver):
    """Debug rápido de Shadow DOM para encontrar botones"""
    try:
        logger.info("🔍 Analizando Shadow DOM...")

        shadow_count = driver.execute_script(
            """
            let count = 0;
            document.querySelectorAll('*').forEach(el => {
                if (el.shadowRoot) count++;
            });
            return count;
        """
        )

        logger.info(f"   🌑 Shadow roots encontrados: {shadow_count}")

        # Buscar todos los botones en Shadow DOM
        botones_info = driver.execute_script(
            """
            const allButtons = [];
            const visited = new Set();
            
            function searchButtons(root, depth = 0) {
                if (depth > 10) return;
                
                const buttons = root.querySelectorAll('button');
                buttons.forEach(btn => {
                    if (!visited.has(btn)) {
                        visited.add(btn);
                        allButtons.push({
                            text: btn.textContent.trim().substring(0, 50),
                            ariaLabel: btn.getAttribute('aria-label') || '',
                            title: btn.getAttribute('title') || '',
                            className: btn.className,
                            visible: btn.offsetParent !== null
                        });
                    }
                });
                
                root.querySelectorAll('*').forEach(el => {
                    if (el.shadowRoot && !visited.has(el.shadowRoot)) {
                        visited.add(el.shadowRoot);
                        searchButtons(el.shadowRoot, depth + 1);
                    }
                });
            }
            
            searchButtons(document);
            return allButtons.filter(b => b.visible).slice(0, 10);
        """
        )

        if botones_info:
            logger.info(f"   🔘 Botones visibles encontrados: {len(botones_info)}")
            for i, btn in enumerate(botones_info, 1):
                logger.info(
                    f"      {i}. '{btn['text']}' | aria-label: '{btn['ariaLabel']}' | title: '{btn['title']}'"
                )
        else:
            logger.warning("   ⚠️ No se encontraron botones visibles")

    except Exception as e:
        logger.error(f"❌ Error en debug Shadow DOM: {e}")


def buscar_boton_descarga_excel(driver):
    """Busca el botón de descarga Excel en DOM normal y Shadow DOM"""

    # Método 1: Búsqueda normal en DOM
    try:
        boton = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "button[aria-label*='Descargar']")
            )
        )
        return boton
    except:
        pass

    # Método 3: Búsqueda exhaustiva en todos los Shadow DOM
    print("🔍 Búsqueda exhaustiva en Shadow DOM...")
    botones_shadow = buscar_en_shadow_dom(driver, "button")

    for boton in botones_shadow:
        try:
            texto = boton.text.lower() if boton.text else ""
            aria_label = boton.get_attribute("aria-label") or ""

            if (
                "excel" in texto
                or "descargar" in texto
                or "excel" in aria_label.lower()
                or "descargar" in aria_label.lower()
            ):
                print(f"✅ Botón encontrado en Shadow DOM: {texto or aria_label}")
                return boton
        except:
            continue

    print("❌ No se encontró botón de descarga en ningún método")
    return None


def hacer_clic_boton_descarga(driver, boton_elemento):
    """Hace clic en el botón de descarga, manejando tanto elementos normales como de Shadow DOM"""
    try:
        print("🖱️  Haciendo clic en botón de descarga...")

        # Método 1: Clic con ActionChains
        try:
            from selenium.webdriver.common.action_chains import ActionChains

            ActionChains(driver).move_to_element(boton_elemento).click().perform()
            print("   ✅ Clic exitoso (ActionChains)")
            return True
        except Exception as e:
            print(f"   ⚠️  ActionChains falló: {e}")

        # Método 2: Clic directo
        try:
            boton_elemento.click()
            print("   ✅ Clic exitoso (directo)")
            return True
        except Exception as e:
            print(f"   ⚠️  Clic directo falló: {e}")

        # Método 3: JavaScript
        try:
            driver.execute_script("arguments[0].click();", boton_elemento)
            print("   ✅ Clic exitoso (JavaScript)")
            return True
        except Exception as e:
            print(f"   ⚠️  JavaScript click falló: {e}")

        # Método 4: Eventos completos
        try:
            driver.execute_script(
                """
                const btn = arguments[0];
                btn.dispatchEvent(new MouseEvent('mousedown', {bubbles: true}));
                btn.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
                btn.dispatchEvent(new MouseEvent('click', {bubbles: true}));
            """,
                boton_elemento,
            )
            print("   ✅ Clic exitoso (eventos)")
            return True
        except Exception as e:
            print(f"   ❌ Todos los métodos fallaron: {e}")
            return False

    except Exception as e:
        print(f"❌ Error general haciendo clic: {e}")
        return False


def descargar_excel_ultimos_movimientos(driver, config):
    """Descarga el Excel de últimos movimientos"""
    try:
        print("📥 Iniciando descarga de Excel...")

        # Pausa para que el Shadow DOM se cargue completamente
        print("⏳ Esperando que el Shadow DOM se cargue completamente...")
        time.sleep(5)

        # Buscar botón de descarga
        print("\n🔍 Buscando botón de descarga...")
        boton = buscar_boton_descarga_excel(driver)

        if not boton:
            print("❌ No se encontró el botón de descarga")
            return False

        # Hacer clic en el botón
        if not hacer_clic_boton_descarga(driver, boton):
            print("❌ No se pudo hacer clic en el botón")
            return False

        # Esperar a que se descargue el archivo
        print("\n⏳ Esperando descarga del archivo...")
        if not esperar_descarga_completa(config.ruta_descargas, timeout=30):
            print("⚠️  Timeout esperando descarga")
            return False

        print("✅ Descarga completada exitosamente")
        return True

    except Exception as e:
        print(f"❌ Error descargando Excel: {e}")
        import traceback

        traceback.print_exc()
        return False


def esperar_descarga_completa(carpeta, timeout=30):
    """Espera a que se complete la descarga del archivo y lo renombra con timestamp"""
    print("🔍 Verificando que la descarga se complete...")
    start_time = time.time()

    while time.time() - start_time < timeout:
        try:
            # Buscar archivos .part (descarga en progreso)
            archivos_part = [f for f in os.listdir(carpeta) if f.endswith(".part")]

            if not archivos_part:
                # Verificar que hay archivos Excel
                archivos_excel = [
                    f for f in os.listdir(carpeta) if f.endswith((".xlsx", ".xls"))
                ]
                if archivos_excel:
                    archivo_original = archivos_excel[0]
                    ruta_original = os.path.join(carpeta, archivo_original)
                    
                    # Generar nuevo nombre con timestamp
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    extension = os.path.splitext(archivo_original)[1]
                    nuevo_nombre = f"ultimos_movimientos_{timestamp}{extension}"
                    ruta_nueva = os.path.join(carpeta, nuevo_nombre)
                    
                    # Renombrar archivo
                    os.rename(ruta_original, ruta_nueva)
                    print(f"✅ Descarga completa y renombrada: {nuevo_nombre}")
                    return True

            time.sleep(1)
        except Exception as e:
            print(f"⚠️  Error verificando archivos: {e}")
            time.sleep(1)

    print("⚠️  Timeout esperando descarga")
    return False


# ==================== FUNCIÓN PRINCIPAL ====================


def main():
    """
    Función principal que ejecuta la descarga de últimos movimientos
    """
    print("🏦 DESCARGADOR DE ULTIMOS MOVIMIENTOS - BANCO FALABELLA")

    # Crear configuración
    config = ConfigDescargador()

    # Configurar Firefox
    driver = configurar_firefox(config)

    try:
        # Hacer login
        if not hacer_login(driver, modo=config.modo):
            logger.error("❌ Login falló")
            return

        # Cerrar modales
        cerrar_todos_los_modales(driver)

        # Navegar a detalle de tarjeta
        if not navegar_a_detalle(driver, config):
            logger.error("❌ No se pudo navegar a detalle")
            return

        # Esperar a que el Shadow DOM se cargue completamente
        logger.info("⏳ Esperando que el Shadow DOM se cargue...")
        pausa_inteligente(config.modo, 3, 5)

        # Descargar Excel
        logger.info("\n=== DESCARGANDO EXCEL DE ÚLTIMOS MOVIMIENTOS ===")
        if descargar_excel_ultimos_movimientos(driver, config):
            logger.info("✅ Excel descargado exitosamente")

            # Procesar a SQLite
            logger.info("\n=== PROCESANDO EXCEL A SQLITE ===")
            procesador = ProcesadorExcelSQLite("transacciones_falabella.db")
            stats = procesador.procesar_carpeta(config.ruta_descargas)

            if stats["total_insertados"] > 0:
                logger.info(
                    f"✅ Se insertaron {stats['total_insertados']} transacciones nuevas"
                )
                logger.info(f"🔄 Se omitieron {stats['total_duplicados']} duplicados")

                # Mostrar estadísticas de la base de datos
                db_stats = procesador.obtener_estadisticas()
                if db_stats:
                    logger.info(
                        f"\n� Total en base de datos: {db_stats['total_transacciones']} transacciones"
                    )
                    logger.info(
                        f"� Rango: {db_stats['fecha_minima']} a {db_stats['fecha_maxima']}"
                    )
                    logger.info(f"💰 Total: ${db_stats['suma_total']:,}")
            else:
                logger.info("ℹ️  No hay transacciones nuevas para insertar")

            procesador.cerrar()

        else:
            logger.error("❌ No se pudo descargar el Excel")

    except Exception as e:
        logger.error(f"❌ Error durante la ejecución: {e}")
        import traceback

        traceback.print_exc()

    finally:
        logger.info("\n✅ Cerrando navegador...")
        driver.quit()
        logger.info("🏁 Proceso finalizado")


if __name__ == "__main__":
    main()
