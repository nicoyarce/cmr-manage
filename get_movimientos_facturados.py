#!/usr/bin/env python3
"""
Descargador Automático de Excel - Banco Falabella
===============================================
Descargador directo optimizado para Shadow DOM:
- Ejecución automática inmediata (sin menús)
- Detección inteligente de selectores en Shadow DOM
- Navegación automática a movimientos facturados
- Descarga automática de múltiples meses
- Interfaz simplificada y directa
"""

import time
import os
import logging
from datetime import datetime
from selenium import webdriver
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains

# Importar módulo de autenticación compartido
from banco_falabella_auth import (
    cargar_credenciales,
    configurar_firefox as configurar_firefox_base,
    hacer_login as hacer_login_base,
    cerrar_todos_los_modales,
    pausa_inteligente,
    escribir_como_humano,
    verificar_conexion,
    verificar_y_extender_sesion,
)

# Configurar logging con soporte UTF-8 para emojis en Windows
import sys

# En Windows, asegurar UTF-8 en stdout
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore
    except (AttributeError, Exception):
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore
    except (AttributeError, Exception):
        pass

# Forzar unbuffered output para que se vea en tiempo real
sys.stdout = open(sys.stdout.fileno(), mode="w", encoding="utf-8", buffering=1)
sys.stderr = open(sys.stderr.fileno(), mode="w", encoding="utf-8", buffering=1)

# Configurar logging profesional con flush automático
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("descargador.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


# Agregar flush después de cada log
class FlushingStreamHandler(logging.StreamHandler):
    def emit(self, record):
        super().emit(record)
        self.flush()


# Reemplazar el StreamHandler con uno que hace flush
for handler in logger.handlers:
    if isinstance(handler, logging.StreamHandler) and not isinstance(
        handler, logging.FileHandler
    ):
        logger.removeHandler(handler)

logger.addHandler(FlushingStreamHandler(sys.stdout))

# Wrapper para print() que hace flush automático
_original_print = print


def print(*args, **kwargs):
    """Print con flush automático para que se vea en subprocess"""
    kwargs.setdefault("flush", True)
    _original_print(*args, **kwargs)


class DescargadorConfig:
    """Configuración para diferentes modos de descarga"""

    def __init__(self, modo="automatico"):
        self.modo = modo
        # Usar una única carpeta sin timestamp
        self.carpeta_descargas = "movimientos_facturados"
        self.credenciales = self._cargar_credenciales()
        self._crear_carpeta()

    def _crear_carpeta(self):
        """Crea carpeta para descargas si no existe"""
        if not os.path.exists(self.carpeta_descargas):
            os.makedirs(self.carpeta_descargas)
            logger.info(f"📁 Carpeta creada: {self.carpeta_descargas}")
        else:
            logger.info(f"📁 Usando carpeta existente: {self.carpeta_descargas}")
        
        self.ruta_descargas = os.path.abspath(self.carpeta_descargas)
        logger.info(f"� Ruta completa: {self.ruta_descargas}")

    def _cargar_credenciales(self):
        """Carga credenciales usando el módulo de autenticación"""
        return cargar_credenciales()


def configurar_firefox(config):
    """Configura Firefox usando el módulo de autenticación"""
    try:
        logger.info("🔧 Configurando Firefox...")
        
        # Obtener opciones base del módulo de autenticación
        options = configurar_firefox_base(
            modo=config.modo, carpeta_descargas=config.ruta_descargas
        )
        
        logger.info("📦 Instalando/verificando GeckoDriver...")
        service = Service(GeckoDriverManager().install())
        
        logger.info("🚀 Iniciando Firefox...")
        driver = webdriver.Firefox(service=service, options=options)
        
        logger.info("✅ Firefox iniciado correctamente")
        return driver
        
    except Exception as e:
        logger.error(f"❌ Error configurando Firefox: {e}")
        logger.error("💡 Posibles soluciones:")
        logger.error("   1. Verifica que Firefox esté instalado")
        logger.error("   2. Cierra todas las instancias de Firefox")
        logger.error("   3. Reinicia tu computadora")
        logger.error("   4. Actualiza Firefox a la última versión")
        raise


# ==================== FUNCIONES WRAPPER PARA COMPATIBILIDAD ====================
# Estas funciones adaptan la interfaz del módulo auth a cómo se usa en el descargador


def pausa_inteligente_config(config, min_seg=1.0, max_seg=3.0):
    """Wrapper para pausa_inteligente que usa config en lugar de modo"""
    pausa_inteligente(modo=config.modo, min_seg=min_seg, max_seg=max_seg)


def escribir_como_humano_config(elemento, texto, config):
    """Wrapper para escribir_como_humano que usa config en lugar de modo"""
    escribir_como_humano(elemento, texto, modo=config.modo)


# ==================== FUNCIÓN DE LOGIN ====================


def hacer_login(driver, config):
    """Login adaptativo usando el módulo de autenticación"""
    return hacer_login_base(driver, credenciales=config.credenciales, modo=config.modo)


def mantener_sesion_con_interacciones_reales(driver, config):
    """
    Mantiene la sesión activa mediante interacciones REALES con elementos de la página
    En lugar de simular movimientos, hace clics y acciones reales
    """
    try:
        print("🔄 Interactuando con la página para mantener sesión...")

        # 1. Hacer scroll real de la página
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 2);")
        time.sleep(0.5)
        driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(0.5)

        # 2. Intentar interactuar con el selector de fechas (sin cambiarlo)
        try:
            # Buscar el selector en Shadow DOM
            selector_fechas = driver.execute_script(
                """
                const hosts = document.querySelectorAll('*');
                for (let host of hosts) {
                    if (host.shadowRoot) {
                        const selector = host.shadowRoot.querySelector('select[name="dateOnChange"]');
                        if (selector) {
                            return selector;
                        }
                    }
                }
                return null;
            """
            )

            if selector_fechas:
                # Hacer focus en el selector (sin cambiar el valor)
                driver.execute_script("arguments[0].focus();", selector_fechas)
                time.sleep(0.3)
                driver.execute_script("arguments[0].blur();", selector_fechas)
                print("   ✅ Interacción con selector de fechas")
        except:
            pass

        # 3. Hacer clic en algún elemento de paginación si existe (pero no en botones de descarga)
        try:
            # Buscar botones de paginación en Shadow DOM
            boton_paginacion = driver.execute_script(
                """
                const hosts = document.querySelectorAll('*');
                for (let host of hosts) {
                    if (host.shadowRoot) {
                        const botones = host.shadowRoot.querySelectorAll('.btn-pagination');
                        if (botones.length > 0) {
                            return botones[0];
                        }
                    }
                }
                return null;
            """
            )

            if boton_paginacion:
                # Solo hacer hover, no clic
                ActionChains(driver).move_to_element(boton_paginacion).perform()
                time.sleep(0.3)
                print("   ✅ Hover sobre elemento de paginación")
        except:
            pass

        # 4. Verificar URL para asegurar que no fuimos redirigidos
        current_url = driver.current_url
        if "falabella" not in current_url.lower():
            print("⚠️ URL cambió, posible redirección")
            return False

        print("✅ Interacciones reales completadas")
        return True

    except Exception as e:
        print(f"⚠️ Error en interacciones: {e}")
        return False


def verificar_sesion_activa(driver):
    """
    Verifica de forma rápida si la sesión sigue activa
    Sin intentar reconectar, solo detecta el estado
    """
    try:
        # Verificación rápida: buscar elementos de logout
        try:
            login_elements = driver.find_elements(
                By.XPATH,
                "//*[contains(text(), 'Iniciar') or contains(text(), 'Login') or contains(@class, 'login')]",
            )

            # Filtrar solo elementos visibles
            login_visibles = [el for el in login_elements if el.is_displayed()]

            if login_visibles:
                # Verificar que no sean falsos positivos (botones de ayuda, etc)
                for el in login_visibles:
                    texto = el.text.lower()
                    if "sesión" in texto or "login" in texto or "ingresar" in texto:
                        return False  # Sesión cerrada
        except:
            pass

        # Verificar que estemos en URL correcta
        current_url = driver.current_url.lower()
        if "login" in current_url or "timeout" in current_url:
            return False

        # Verificar presencia de elementos de la página autenticada
        try:
            # Buscar elementos que solo existen cuando estás logueado
            driver.find_element(By.TAG_NAME, "credit-card-movements")
            return True  # Sesión activa
        except:
            pass

        # Si no encontramos el componente, asumir que aún está activa
        # (podría estar cargando)
        return True

    except Exception as e:
        print(f"⚠️ Error verificando sesión: {e}")
        return True  # Asumir activa en caso de error


# Nota: verificar_conexion ahora se importa desde banco_falabella_auth


def verificar_pestaña_movimientos_facturados(driver):
    """
    Verifica si estamos realmente en la pestaña 'Movimientos facturados'
    basándose en elementos únicos de esa pestaña
    """
    try:
        # Criterio principal: selector de fechas con dateOnChange
        selector_fechas = driver.find_element(
            By.CSS_SELECTOR, "select[name='dateOnChange']"
        )

        # Criterio secundario: texto específico de Movimientos Facturados
        try:
            driver.find_element(
                By.XPATH, "//*[contains(text(), 'Elige el mes de facturación')]"
            )
            criterio_texto = True
        except:
            criterio_texto = False

        # Criterio terciario: NO debe tener el texto de "Próxima facturación" (de Últimos movimientos)
        try:
            driver.find_element(
                By.XPATH, "//*[contains(text(), 'Próxima facturación')]"
            )
            es_ultimos_movimientos = True
        except:
            es_ultimos_movimientos = False

        if selector_fechas and not es_ultimos_movimientos:
            print("✅ CONFIRMADO: Estamos en 'Movimientos facturados'")
            if criterio_texto:
                print("   ✅ Texto confirmatorio también presente")
            return True
        else:
            print("❌ NO estamos en 'Movimientos facturados'")
            if es_ultimos_movimientos:
                print("   🔍 Detectado: Estamos en 'Últimos movimientos'")
            return False

    except:
        print(
            "❌ NO estamos en 'Movimientos facturados' - selector de fechas no encontrado"
        )
        return False


def esperar_carga_completa(driver, config, timeout=15):
    """Espera que terminen todos los overlays de carga"""
    print("⏳ Esperando que termine la carga...")

    selectores_carga = [
        ".loading",
        ".spinner",
        ".loading-overlay",
        ".loading-spinner",
        "[class*='loading']",
        "[class*='spinner']",
        "[id*='loading']",
        ".loader",
        ".progress",
        ".waiting",
    ]

    start_time = time.time()
    while time.time() - start_time < timeout:
        elementos_carga = []
        for selector in selectores_carga:
            try:
                elementos = driver.find_elements(By.CSS_SELECTOR, selector)
                elementos_visibles = [e for e in elementos if e.is_displayed()]
                elementos_carga.extend(elementos_visibles)
            except:
                continue

        if not elementos_carga:
            print("✅ Carga completada")
            return True

        print(f"   Esperando... ({len(elementos_carga)} elementos de carga activos)")
        pausa_inteligente(config, 0.5, 1)

    print("✅ Timeout de carga alcanzado, continuando...")
    return True


def navegar_a_detalle(driver, config):
    """Navega a la página de detalle de tarjeta"""
    try:
        # Cerrar todos los modales conocidos que puedan aparecer
        print("🔍 Verificando modales...")
        cerrar_todos_los_modales(driver, timeout=3)

        print("🔗 Navegando a detalle de tarjeta...")
        enlace_detalle = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.ID, "cardDetail0"))
        )

        if not verificar_conexion(driver):
            return False

        # Hacer scroll y clic
        driver.execute_script("arguments[0].scrollIntoView(true);", enlace_detalle)
        time.sleep(1)
        enlace_detalle.click()

        if not verificar_conexion(driver):
            return False

        esperar_carga_completa(driver, config, 15)

        print("✅ En página de detalle de tarjeta")
        return True

    except Exception as e:
        print(f"❌ Error navegando a detalle: {e}")
        return False


def navegar_a_movimientos_facturados(driver, config):
    """Navega a la sección de movimientos facturados - versión con Shadow DOM
    Retorna el contexto del Shadow DOM donde se hizo clic exitoso
    """
    logger.info("📋 Navegando a Movimientos Facturados...")

    # Debug completo incluyendo Shadow DOM
    debug_shadow_dom(driver)

    # Verificar estado actual de componentes
    logger.info("🔍 Verificando componentes activos...")
    verificar_componentes_activos(driver)

    # Búsqueda en Shadow DOM
    try:
        print("🎯 Buscando en Shadow DOM...")

        # Buscar label en Shadow DOM y retornar contexto
        contexto_shadow = buscar_en_shadow_dom_con_contexto(
            driver, 'label[for="invoicedMovements"]'
        )

        if contexto_shadow:
            print(f"✅ Encontrado label en Shadow DOM")
            resultado = hacer_clic_shadow_dom(driver, contexto_shadow["elemento"])
            if resultado:
                print("✅ Clic en Shadow DOM realizado")
                time.sleep(3)

                # Verificar que el componente cambió a app-invoiced-movements con reintentos
                for intento in range(5):  # Hasta 5 intentos
                    if verificar_componente_invoiced_movements(
                        driver, contexto_shadow["shadowRoot"]
                    ):
                        print(
                            f"✅ Confirmado (intento {intento + 1}): Componente cambió a app-invoiced-movements"
                        )

                        # Esperar un poco más para que se cargue completamente el contenido
                        pausa_inteligente(config, 2, 3)
                        esperar_carga_completa(driver, config, 10)

                        return contexto_shadow
                    else:
                        print(
                            f"⚠️ Intento {intento + 1}: Componente app-invoiced-movements aún no visible, esperando..."
                        )
                        time.sleep(1)  # Esperar 1 segundo entre intentos

                print(
                    "❌ El componente no cambió a app-invoiced-movements después de 5 intentos"
                )
            else:
                print("❌ Método 2 falló - No se pudo hacer clic")
        else:
            print("❌ Método 2 falló - No se encontró label en Shadow DOM")

    except Exception as e:
        print(f"❌ Método 2 falló: {e}")

    # Método 3: Búsqueda exhaustiva en Shadow DOM
    try:
        print("🎯 Método 3: Búsqueda exhaustiva en Shadow DOM...")

        # Buscar cualquier elemento con texto "facturados" y obtener contexto
        contextos_texto = buscar_por_texto_con_contexto(driver, "facturados")

        if contextos_texto:
            print(
                f"✅ Encontrados {len(contextos_texto)} elementos con 'facturados' en Shadow DOM"
            )

            # Intentar hacer clic en el primero que sea clickeable
            for contexto in contextos_texto:
                try:
                    resultado = hacer_clic_shadow_dom(driver, contexto["elemento"])
                    if resultado:
                        print("✅ Método 3 exitoso - Clic por texto realizado")
                        time.sleep(3)

                        # Verificar que el componente cambió a app-invoiced-movements
                        if contexto.get(
                            "shadowRoot"
                        ) and verificar_componente_invoiced_movements(
                            driver, contexto["shadowRoot"]
                        ):
                            print(
                                "✅ Confirmado: Componente cambió a app-invoiced-movements"
                            )
                            return contexto  # Retornar contexto en lugar de True
                        else:
                            print(
                                "⚠️ El componente no cambió, intentando siguiente elemento..."
                            )
                            continue
                except:
                    continue

        print("❌ Método 3 falló - No se pudo hacer clic en elementos encontrados")

    except Exception as e:
        print(f"❌ Método 3 falló: {e}")

    print("❌ TODOS LOS MÉTODOS FALLARON - incluyendo Shadow DOM")
    return None  # Retornar None en lugar de False


def verificar_componente_invoiced_movements(driver, shadow_root):
    """Verifica que el componente app-invoiced-movements esté presente y activo"""
    return driver.execute_script(
        """
        const shadowRoot = arguments[0];
        if (!shadowRoot) {
            console.log('❌ shadowRoot es null');
            return false;
        }
        
        // Buscar ambos componentes para debug
        const invoicedComponent = shadowRoot.querySelector('app-invoiced-movements');
        const lastComponent = shadowRoot.querySelector('app-last-movements');
        
        console.log('=== DEBUG COMPONENTES ===');
        console.log(`app-last-movements presente: ${!!lastComponent}`);
        console.log(`app-invoiced-movements presente: ${!!invoicedComponent}`);
        
        if (lastComponent) {
            const lastStyle = window.getComputedStyle(lastComponent);
            const lastVisible = lastStyle.display !== 'none' && lastStyle.visibility !== 'hidden';
            console.log(`app-last-movements visible: ${lastVisible}`);
        }
        
        if (!invoicedComponent) {
            console.log('❌ Componente app-invoiced-movements no encontrado');
            return false;
        }
        
        // Verificar que el componente esté visible/activo
        const style = window.getComputedStyle(invoicedComponent);
        const isVisible = style.display !== 'none' && style.visibility !== 'hidden';
        
        console.log(`app-invoiced-movements visible: ${isVisible}`);
        console.log(`display: ${style.display}, visibility: ${style.visibility}`);
        console.log('========================');
        
        return isVisible;
    """,
        shadow_root,
    )


def buscar_selector_fechas_shadow(driver, contexto_shadow=None):
    """Busca selectores de fechas usando el contexto del Shadow DOM donde se hizo clic anterior"""
    logger.info("🔍 Iniciando búsqueda de selectores de fechas...")

    # Si tenemos contexto del Shadow DOM, buscar primero ahí
    if contexto_shadow and contexto_shadow.get("shadowRoot"):
        print("🎯 Buscando en el Shadow DOM del contexto anterior...")

        # Verificar que el componente correcto esté activo con reintentos
        max_intentos = 3
        for intento in range(max_intentos):
            if verificar_componente_invoiced_movements(
                driver, contexto_shadow["shadowRoot"]
            ):
                print(
                    f"✅ Intento {intento + 1}: Componente app-invoiced-movements verificado como activo"
                )

                # Esperar un poco para que el contenido se cargue completamente
                if intento > 0:
                    time.sleep(2)

                selector_en_contexto = buscar_selectores_fechas_en_contexto(
                    driver, contexto_shadow["shadowRoot"]
                )

                if selector_en_contexto:
                    print(
                        f"✅ Selector de fechas encontrado en app-invoiced-movements (intento {intento + 1})"
                    )
                    return selector_en_contexto
                else:
                    print(
                        f"❌ Intento {intento + 1}: No se encontró selector en app-invoiced-movements"
                    )
            else:
                print(
                    f"⚠️ Intento {intento + 1}: Componente app-invoiced-movements no está activo"
                )

            if intento < max_intentos - 1:
                print(f"   Esperando 2 segundos antes del siguiente intento...")
                time.sleep(2)

        print("⚠️ Todos los intentos fallaron. Puede que aún esté en app-last-movements")

        print("🔄 Buscando globalmente como fallback...")

    try:
        # Usar la función agresiva para encontrar todos los selectores
        selectores_encontrados = buscar_selectores_fechas_agresivo(driver)

        if not selectores_encontrados:
            print("❌ No se encontraron selectores de fechas")
            return None

        # Mostrar resumen de lo encontrado
        print(f"✅ Encontrados {len(selectores_encontrados)} selectores potenciales")

        # Filtrar y priorizar
        # 1. Selectores con opciones de fechas
        selectores_con_fechas = [
            s for s in selectores_encontrados if s["hasDateOptions"]
        ]
        if selectores_con_fechas:
            mejor_selector = selectores_con_fechas[0]
            print(f"🎯 MEJOR OPCIÓN: Selector con opciones de fechas detectadas")
            print(f"   Pattern: {mejor_selector['pattern']}")
            print(f"   Name: '{mejor_selector['attributes']['name']}'")
            print(f"   ID: '{mejor_selector['attributes']['id']}'")
            print(f"   Class: '{mejor_selector['attributes']['className']}'")
            print(f"   Opciones: {mejor_selector['optionsCount']}")
            if mejor_selector["rootType"] == "shadowRoot":
                print(f"   🌑 En Shadow DOM (host: {mejor_selector['hostInfo']})")
            return mejor_selector["element"]

        # 2. Selectores específicos conocidos (dateOnChange, etc.)
        selectores_especificos = [
            s
            for s in selectores_encontrados
            if "dateOnChange" in s["pattern"]
            or "date" in s["attributes"]["name"].lower()
            or "fecha" in s["attributes"]["name"].lower()
        ]
        if selectores_especificos:
            mejor_selector = selectores_especificos[0]
            print(f"🎯 OPCIÓN ESPECÍFICA: Selector con patrón conocido")
            print(f"   Pattern: {mejor_selector['pattern']}")
            print(f"   Name: '{mejor_selector['attributes']['name']}'")
            if mejor_selector["rootType"] == "shadowRoot":
                print(f"   🌑 En Shadow DOM (host: {mejor_selector['hostInfo']})")
            return mejor_selector["element"]

        # 3. Cualquier select con opciones
        selectores_con_opciones = [
            s for s in selectores_encontrados if s["optionsCount"] > 1
        ]
        if selectores_con_opciones:
            mejor_selector = selectores_con_opciones[0]
            print(f"🎯 OPCIÓN GENÉRICA: Primer select con opciones")
            print(f"   Pattern: {mejor_selector['pattern']}")
            print(f"   Opciones: {mejor_selector['optionsCount']}")
            if mejor_selector["rootType"] == "shadowRoot":
                print(f"   🌑 En Shadow DOM (host: {mejor_selector['hostInfo']})")
            return mejor_selector["element"]

        # 4. Último recurso: cualquier select
        if selectores_encontrados:
            mejor_selector = selectores_encontrados[0]
            print(f"⚠️ ÚLTIMO RECURSO: Primer select encontrado")
            print(f"   Pattern: {mejor_selector['pattern']}")
            if mejor_selector["rootType"] == "shadowRoot":
                print(f"   🌑 En Shadow DOM (host: {mejor_selector['hostInfo']})")
            return mejor_selector["element"]

    except Exception as e:
        print(f"❌ Error en búsqueda agresiva: {e}")
        import traceback

        traceback.print_exc()

    logger.warning("❌ No se pudo encontrar ningún selector de fechas")
    return None


def buscar_selectores_fechas_en_contexto(driver, shadow_root):
    """Busca selectores de fechas específicamente en el componente app-invoiced-movements dentro del shadow root"""
    max_intentos = 3

    for intento in range(1, max_intentos + 1):
        try:
            logger.info(f"🔍 Intento {intento}: Buscando selectores en Shadow DOM...")

            # Verificar que el Shadow DOM sigue conectado
            shadow_conectado = driver.execute_script(
                """
                try {
                    const shadowRoot = arguments[0];
                    // Intentar acceder al Shadow DOM
                    const test = shadowRoot.querySelector('*');
                    return true;
                } catch (e) {
                    console.log('Shadow DOM desconectado:', e);
                    return false;
                }
            """,
                shadow_root,
            )

            if not shadow_conectado:
                logger.warning(
                    f"⚠️ Shadow DOM desconectado en intento {intento}, recuperando contexto..."
                )
                nuevo_shadow_root = recuperar_contexto_shadow_dom(driver)
                if nuevo_shadow_root:
                    shadow_root = nuevo_shadow_root
                    logger.info("✅ Contexto Shadow DOM recuperado")
                else:
                    logger.error("❌ No se pudo recuperar el contexto Shadow DOM")
                    if intento == max_intentos:
                        return None
                    continue

            # Buscar el selector de fechas en el Shadow DOM
            resultado = driver.execute_script(
                """
                const shadowRoot = arguments[0];
                if (!shadowRoot) return null;
                
                console.log('🔍 Buscando en Shadow Root para app-invoiced-movements...');
                
                // Primero buscar el componente app-invoiced-movements
                let invoicedComponent = shadowRoot.querySelector('app-invoiced-movements');
                
                if (!invoicedComponent) {
                    console.log('❌ No se encontró componente app-invoiced-movements, buscando en todo el shadow root');
                    // Fallback: buscar en todo el shadow root
                    invoicedComponent = shadowRoot;
                } else {
                    console.log('✅ Encontrado componente app-invoiced-movements');
                }
                
                const datePatterns = [
                    'select[name="dateOnChange"]',  // Patrón más específico primero
                    'select[name*="date"]',
                    'select[name*="fecha"]', 
                    'select[name*="month"]',
                    'select[name*="mes"]',
                    'select[id*="date"]',
                    'select[id*="fecha"]',
                    'select[class*="date"]',
                    'select[class*="fecha"]',
                    'select'  // Patrón más general al final
                ];
                
                function checkForDateOptions(selectElement) {
                    if (!selectElement.options) return false;
                    
                    const dateKeywords = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 
                                        'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
                                        'january', 'february', 'march', 'april', 'may', 'june',
                                        'july', 'august', 'september', 'october', 'november', 'december',
                                        '2023', '2024', '2025', 'mes', 'month', 'facturación', 'facturacion'];
                    
                    for (let option of selectElement.options) {
                        const text = option.textContent.toLowerCase();
                        for (let keyword of dateKeywords) {
                            if (text.includes(keyword)) {
                                return true;
                            }
                        }
                    }
                    return false;
                }
                
                // Buscar en el componente específico (o shadow root completo como fallback)
                for (let pattern of datePatterns) {
                    try {
                        const elements = invoicedComponent.querySelectorAll(pattern);
                        console.log(`Patrón '${pattern}': ${elements.length} elementos encontrados`);
                        
                        for (let element of elements) {
                            if (element.options && element.options.length > 1) {
                                console.log(`  - Select con ${element.options.length} opciones encontrado`);
                                
                                if (checkForDateOptions(element)) {
                                    console.log('✅ Selector de fechas encontrado en app-invoiced-movements:', pattern);
                                    return element;
                                } else {
                                    console.log('  - No contiene opciones de fechas válidas');
                                }
                            }
                        }
                    } catch(e) {
                        console.log('Error with pattern in context:', pattern, e);
                    }
                }
                
                console.log('❌ No se encontró selector de fechas en app-invoiced-movements');
                return null;
            """,
                shadow_root,
            )

            if resultado:
                logger.info(f"✅ Selector encontrado en intento {intento}")
                return resultado
            else:
                logger.warning(f"⚠️ No se encontró selector en intento {intento}")

        except Exception as e:
            logger.warning(f"⚠️ Error en intento {intento}: {str(e)}")
            # Si el error es DetachedShadowRootError, intentar recuperar
            if "detached" in str(e).lower() or "shadow root" in str(e).lower():
                logger.warning(
                    "🔄 Detectado Shadow DOM desconectado, intentando recuperar..."
                )
                shadow_root = recuperar_contexto_shadow_dom(driver)
                if not shadow_root:
                    logger.error("❌ No se pudo recuperar el contexto Shadow DOM")
                    if intento == max_intentos:
                        break

        if intento < max_intentos:
            logger.info(f"🔄 Reintentando en 2 segundos...")
            time.sleep(2)

    logger.warning("❌ Agotados todos los intentos con Shadow DOM")
    return None


def recuperar_contexto_shadow_dom(driver):
    """
    Recupera el contexto Shadow DOM - pero primero verifica si la sesión sigue activa
    """
    try:
        logger.info("🔄 Verificando estado de la sesión...")

        # Primero verificar si la sesión sigue activa
        if detectar_sesion_cerrada(driver):
            logger.warning("⚠️ Sesión cerrada detectada, intentando reconectar...")
            if reconectar_sesion(driver):
                logger.info(
                    "✅ Sesión recuperada, navegando de nuevo a movimientos facturados..."
                )
                # Regresar a la página de movimientos facturados
                from banco_falabella_auth import BancoFalabellaAuth

                auth = BancoFalabellaAuth(driver)
                auth.ir_a_detalle_tarjeta()
                contexto = navegar_a_movimientos_facturados(driver)
                if contexto and contexto.get("shadowRoot"):
                    return contexto["shadowRoot"]
                else:
                    logger.error(
                        "❌ No se pudo recuperar el contexto después de reconectar"
                    )
                    return None
            else:
                logger.error("❌ No se pudo reconectar la sesión")
                return None

        # Si la sesión está activa, buscar el Shadow DOM
        logger.info("🔄 Sesión activa, recuperando contexto Shadow DOM...")
        shadow_context = driver.execute_script(
            """
            const hosts = document.querySelectorAll('*');
            for (let host of hosts) {
                if (host.shadowRoot) {
                    const appInvoiced = host.shadowRoot.querySelector('app-invoiced-movements');
                    if (appInvoiced && appInvoiced.offsetParent !== null) {
                        console.log('✅ Shadow DOM recuperado con app-invoiced-movements activo');
                        return host.shadowRoot;
                    }
                }
            }
            
            // Fallback: buscar cualquier shadow root con el componente
            for (let host of hosts) {
                if (host.shadowRoot) {
                    const appInvoiced = host.shadowRoot.querySelector('app-invoiced-movements');
                    if (appInvoiced) {
                        console.log('✅ Shadow DOM recuperado con app-invoiced-movements (no necesariamente visible)');
                        return host.shadowRoot;
                    }
                }
            }
            
            console.log('❌ No se encontró Shadow DOM con app-invoiced-movements');
            return null;
        """
        )

        if shadow_context:
            logger.info("✅ Contexto Shadow DOM recuperado exitosamente")
            return shadow_context
        else:
            logger.error("❌ No se encontró Shadow DOM con app-invoiced-movements")
            return None

    except Exception as e:
        logger.error(f"❌ Error recuperando contexto Shadow DOM: {str(e)}")
        return None


def obtener_opciones_select_shadow(driver, elemento_select):
    """Obtiene las opciones de un select que puede estar en Shadow DOM"""
    try:
        # Si es un elemento normal de Selenium, usar Select estándar
        if hasattr(elemento_select, "tag_name"):
            select = Select(elemento_select)
            return [
                (opcion.get_attribute("value"), opcion.text.strip())
                for opcion in select.options
                if opcion.get_attribute("value") and opcion.get_attribute("value") != ""
            ]

        # Si es un elemento de Shadow DOM, usar JavaScript
        else:
            return driver.execute_script(
                """
                const select = arguments[0];
                const opciones = [];
                
                if (select && select.options) {
                    for (let i = 0; i < select.options.length; i++) {
                        const option = select.options[i];
                        const value = option.value;
                        const text = option.textContent.trim();
                        
                        if (value && value !== '') {
                            opciones.push([value, text]);
                        }
                    }
                }
                
                return opciones;
            """,
                elemento_select,
            )

    except Exception as e:
        print(f"❌ Error obteniendo opciones del select: {e}")
        return []


def obtener_fechas_disponibles(driver, contexto_shadow=None):
    """Obtiene todas las fechas disponibles del selector - versión mejorada con contexto Shadow DOM"""
    print("📅 Buscando fechas disponibles (DOM normal + Shadow DOM)...")

    # Buscar el selector de fechas usando el contexto del Shadow DOM
    elemento_select = buscar_selector_fechas_shadow(driver, contexto_shadow)

    if not elemento_select:
        print("❌ No se pudo encontrar selector de fechas")
        return []

    # Obtener las opciones del select
    fechas = obtener_opciones_select_shadow(driver, elemento_select)

    if fechas:
        print(f"✅ Encontradas {len(fechas)} fechas disponibles")
        for i, (value, texto) in enumerate(fechas[:3]):  # Mostrar solo las primeras 3
            print(f"   {i+1}. {texto} (value: {value})")
        if len(fechas) > 3:
            print(f"   ... y {len(fechas)-3} más")
    else:
        print("❌ No se encontraron fechas en el selector")

    return fechas


def seleccionar_fecha_shadow(driver, fecha_value, contexto_shadow=None):
    """Selecciona una fecha en el selector usando contexto Shadow DOM"""
    try:
        # Buscar el selector de fechas usando el contexto del Shadow DOM
        elemento_select = buscar_selector_fechas_shadow(driver, contexto_shadow)

        if not elemento_select:
            print("❌ No se pudo encontrar el selector de fechas")
            return False

        # Si es un elemento normal de Selenium
        if hasattr(elemento_select, "tag_name"):
            select = Select(elemento_select)
            select.select_by_value(fecha_value)

            # Pausa para que el frontend procese el cambio
            import time

            time.sleep(1)
            return True

        # Si es un elemento de Shadow DOM, usar JavaScript
        else:
            resultado = driver.execute_script(
                """
                const select = arguments[0];
                const value = arguments[1];
                
                if (select && select.options) {
                    for (let i = 0; i < select.options.length; i++) {
                        if (select.options[i].value === value) {
                            select.selectedIndex = i;
                            
                            // Disparar eventos de cambio
                            select.dispatchEvent(new Event('change', {bubbles: true}));
                            select.dispatchEvent(new Event('input', {bubbles: true}));
                            
                            return true;
                        }
                    }
                }
                return false;
            """,
                elemento_select,
                fecha_value,
            )

            # Pausa adicional para que el frontend procese el cambio en Shadow DOM
            if resultado:
                import time

                time.sleep(1)

            return resultado

    except Exception as e:
        print(f"❌ Error seleccionando fecha en Shadow DOM: {e}")
        return False


def buscar_boton_descarga_excel(driver, contexto_shadow=None):
    """Busca el botón de descarga Excel en Shadow DOM"""
    # Búsqueda en Shadow DOM usando contexto
    if contexto_shadow and contexto_shadow.get("shadowRoot"):
        print("🎯 Buscando botón en Shadow DOM...")

        boton_shadow = driver.execute_script(
            """
            const shadowRoot = arguments[0];
            if (!shadowRoot) return null;
            
            // Buscar en el componente app-invoiced-movements
            const invoicedComponent = shadowRoot.querySelector('app-invoiced-movements');
            const searchRoot = invoicedComponent || shadowRoot;
            
            const selectors = [
                'button.btn-doc-export',
                'button[class*="export"]',
                'button[class*="excel"]',
                'button[class*="download"]',
                'button[class*="descarga"]',
                '*[class*="btn-doc-export"]',
                'button'
            ];
            
            for (let selector of selectors) {
                try {
                    const buttons = searchRoot.querySelectorAll(selector);
                    for (let button of buttons) {
                        const text = button.textContent.toLowerCase();
                        const className = button.className.toLowerCase();
                        
                        if (text.includes('excel') || text.includes('exportar') || 
                            text.includes('descargar') || className.includes('export') ||
                            className.includes('excel') || className.includes('download')) {
                            console.log('Botón de descarga encontrado:', button);
                            return button;
                        }
                    }
                } catch(e) {
                    console.log('Error buscando botón:', e);
                }
            }
            
            return null;
        """,
            contexto_shadow["shadowRoot"],
        )

        if boton_shadow:
            print("✅ Botón encontrado en Shadow DOM")
            return boton_shadow

    # Método 3: Búsqueda exhaustiva en todos los Shadow DOM
    print("🔍 Búsqueda exhaustiva en Shadow DOM...")
    botones_shadow = buscar_en_shadow_dom(driver, "button")

    for boton in botones_shadow:
        try:
            texto = driver.execute_script("return arguments[0].textContent;", boton)
            clase = driver.execute_script("return arguments[0].className;", boton)

            if (
                texto and ("excel" in texto.lower() or "exportar" in texto.lower())
            ) or (clase and ("export" in clase.lower() or "excel" in clase.lower())):
                print(f"✅ Botón encontrado por búsqueda exhaustiva: '{texto}'")
                return boton
        except:
            continue

    print("❌ No se encontró botón de descarga en ningún método")
    return None


def hacer_clic_boton_descarga(driver, boton_elemento):
    """Hace clic en el botón de descarga, manejando tanto elementos normales como de Shadow DOM"""
    try:
        # Si es un elemento normal de Selenium
        if hasattr(boton_elemento, "tag_name"):
            driver.execute_script("arguments[0].scrollIntoView(true);", boton_elemento)
            time.sleep(1)
            boton_elemento.click()
            return True

        # Si es un elemento de Shadow DOM, usar JavaScript
        else:
            return driver.execute_script(
                """
                const button = arguments[0];
                if (button) {
                    // Hacer scroll al elemento
                    button.scrollIntoView({behavior: 'smooth', block: 'center'});
                    
                    // Esperar un poco
                    setTimeout(() => {
                        // Simular eventos completos
                        button.dispatchEvent(new MouseEvent('mousedown', {bubbles: true}));
                        button.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
                        button.dispatchEvent(new MouseEvent('click', {bubbles: true}));
                    }, 500);
                    
                    return true;
                }
                return false;
            """,
                boton_elemento,
            )

    except Exception as e:
        print(f"❌ Error haciendo clic en botón: {e}")
        return False


def limpiar_nombre_fecha(fecha_value, fecha_texto):
    """Convierte el valor y texto de fecha en un nombre de archivo válido y legible"""
    import re
    from datetime import datetime

    # Intentar parsear la fecha del value (formato ISO: 2025-09-19T00:00:00.000Z)
    try:
        if "T" in fecha_value:  # Formato ISO
            fecha_dt = datetime.fromisoformat(fecha_value.replace("Z", "+00:00"))
            # Formato: YYYY-MM-DD (ej: 2025-09-19)
            return fecha_dt.strftime("%Y-%m-%d")
    except:
        pass

    # Intentar parsear el texto de fecha (formato: DD/MM/YYYY o similar)
    try:
        # Remover cualquier texto extra y quedarse solo con la fecha
        fecha_limpia = re.sub(r"[^\d/\-]", "", fecha_texto)

        # Intentar diferentes formatos
        for fmt in ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"]:
            try:
                fecha_dt = datetime.strptime(fecha_limpia, fmt)
                # Formato: YYYY-MM-DD
                return fecha_dt.strftime("%Y-%m-%d")
            except:
                continue
    except:
        pass

    # Fallback: limpiar el texto directamente
    if fecha_texto:
        # Reemplazar / por - para formato de archivo
        nombre_limpio = fecha_texto.replace("/", "-")
        # Limpiar caracteres no válidos
        nombre_limpio = re.sub(r'[<>:"/\\|?*]', "_", nombre_limpio)
        nombre_limpio = re.sub(r"\s+", "_", nombre_limpio)
        nombre_limpio = re.sub(r"_+", "_", nombre_limpio)
        return nombre_limpio.strip("_")

    # Último recurso: usar el value tal cual
    return (
        fecha_value.replace("/", "-").replace(":", "-").replace("T", "_").split(".")[0]
    )


def obtener_archivo_mas_reciente(carpeta, extension=".xlsx"):
    """Obtiene el archivo más reciente con la extensión especificada"""
    import os
    import glob

    try:
        # Buscar archivos con la extensión especificada
        patron = os.path.join(carpeta, f"*{extension}")
        archivos = glob.glob(patron)

        if not archivos:
            # Intentar también con .xls si no encuentra .xlsx
            patron_xls = os.path.join(carpeta, "*.xls")
            archivos = glob.glob(patron_xls)

        if not archivos:
            return None

        # Filtrar archivos temporales
        archivos_validos = [
            a for a in archivos if not os.path.basename(a).startswith("~")
        ]

        if not archivos_validos:
            return None

        # Obtener el más reciente por fecha de modificación
        archivo_reciente = max(archivos_validos, key=os.path.getmtime)
        return archivo_reciente

    except Exception as e:
        print(f"⚠️ Error buscando archivo reciente: {e}")
        return None


def renombrar_archivo_con_fecha(config, fecha_value, fecha_texto, timeout=30):
    """Espera y renombra el archivo descargado con la fecha del selector"""
    import os
    import time
    from datetime import datetime

    print(f"📝 Esperando archivo para renombrar con fecha: {fecha_texto}")

    # Obtener el archivo más reciente antes de la descarga (para comparar)
    archivo_anterior = obtener_archivo_mas_reciente(config.ruta_descargas)
    tiempo_anterior = os.path.getmtime(archivo_anterior) if archivo_anterior else 0

    # Esperar que aparezca un nuevo archivo
    inicio = time.time()
    while time.time() - inicio < timeout:
        archivo_actual = obtener_archivo_mas_reciente(config.ruta_descargas)

        if archivo_actual:
            tiempo_actual = os.path.getmtime(archivo_actual)

            # Si es un archivo nuevo (modificado después del anterior)
            if tiempo_actual > tiempo_anterior + 1:  # +1 segundo de margen
                # Esperar que termine de descargarse completamente
                tamaño_anterior = 0
                intentos_estable = 0

                while intentos_estable < 3:  # Verificar que el tamaño se estabilice
                    try:
                        tamaño_actual = os.path.getsize(archivo_actual)
                        if tamaño_actual == tamaño_anterior and tamaño_actual > 0:
                            intentos_estable += 1
                        else:
                            intentos_estable = 0
                        tamaño_anterior = tamaño_actual
                        time.sleep(1)
                    except:
                        time.sleep(1)
                        continue

                # Proceder con el renombrado usando timestamp
                return renombrar_archivo_excel_con_timestamp(archivo_actual, fecha_value, fecha_texto)

        time.sleep(1)

    print(f"⚠️ Timeout esperando nuevo archivo para renombrar")
    return False


def renombrar_archivo_excel(ruta_archivo, fecha_value, fecha_texto):
    """Renombra un archivo Excel específico con la fecha"""
    import os
    from datetime import datetime

    try:
        directorio = os.path.dirname(ruta_archivo)
        nombre_actual = os.path.basename(ruta_archivo)
        extension = os.path.splitext(nombre_actual)[1]

        # Crear nuevo nombre con la fecha
        fecha_limpia = limpiar_nombre_fecha(fecha_value, fecha_texto)
        nuevo_nombre = f"movimientos_{fecha_limpia}{extension}"
        nueva_ruta = os.path.join(directorio, nuevo_nombre)

        # Si el archivo ya existe, agregar timestamp para evitar sobrescritura
        if os.path.exists(nueva_ruta):
            timestamp = datetime.now().strftime("%H%M%S")
            base_nombre = f"movimientos_{fecha_limpia}"
            nuevo_nombre = f"{base_nombre}_{timestamp}{extension}"
            nueva_ruta = os.path.join(directorio, nuevo_nombre)
            print(f"   ⚠️ Archivo existente detectado, agregando timestamp: {timestamp}")

        # Renombrar el archivo
        os.rename(ruta_archivo, nueva_ruta)

        print(f"✅ Archivo renombrado: {os.path.basename(nueva_ruta)}")
        return True

    except Exception as e:
        print(f"❌ Error renombrando archivo: {e}")
        return False


def renombrar_archivo_excel_con_timestamp(ruta_archivo, fecha_value, fecha_texto):
    """Renombra un archivo Excel con la fecha del periodo y timestamp de descarga"""
    import os
    from datetime import datetime

    try:
        directorio = os.path.dirname(ruta_archivo)
        nombre_actual = os.path.basename(ruta_archivo)
        extension = os.path.splitext(nombre_actual)[1]

        # Crear timestamp de descarga
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Crear nuevo nombre con la fecha del periodo y timestamp
        fecha_limpia = limpiar_nombre_fecha(fecha_value, fecha_texto)
        nuevo_nombre = f"movimientos_{fecha_limpia}_{timestamp}{extension}"
        nueva_ruta = os.path.join(directorio, nuevo_nombre)

        # Renombrar el archivo
        os.rename(ruta_archivo, nueva_ruta)

        print(f"✅ Archivo renombrado: {os.path.basename(nueva_ruta)}")
        return True

    except Exception as e:
        print(f"❌ Error renombrando archivo: {e}")
        return False


def verificar_descarga_iniciada(config):
    """Verifica si se inició una descarga verificando archivos temporales"""
    try:
        import os
        import time

        # Esperar un poco para que se inicie la descarga
        time.sleep(2)

        # Buscar archivos temporales de descarga
        archivos_temp = []
        try:
            archivos = os.listdir(config.ruta_descargas)
            archivos_temp = [
                f for f in archivos if f.endswith((".part", ".tmp", ".crdownload"))
            ]
        except:
            pass

        if archivos_temp:
            print(f"✅ Archivos de descarga detectados: {len(archivos_temp)}")
            return True

        # Verificar si hay archivos Excel recientes
        try:
            archivos_excel = [
                f
                for f in os.listdir(config.ruta_descargas)
                if f.endswith((".xlsx", ".xls")) and not f.startswith("~")
            ]
            if archivos_excel:
                # Verificar si algún archivo es muy reciente (último minuto)
                for archivo in archivos_excel:
                    ruta_archivo = os.path.join(config.ruta_descargas, archivo)
                    tiempo_archivo = os.path.getmtime(ruta_archivo)
                    tiempo_actual = time.time()

                    if (
                        tiempo_actual - tiempo_archivo < 60
                    ):  # Archivo creado en el último minuto
                        print(f"✅ Archivo Excel reciente detectado: {archivo}")
                        return True
        except:
            pass

        print("⚠️ No se detectaron archivos de descarga")
        return False

    except Exception as e:
        print(f"⚠️ Error verificando descarga: {e}")
        return False


def debug_pagina_completa(driver):
    """Debug completo de la página cuando no se encuentra el botón"""
    print("🔍 DEBUG COMPLETO: Analizando toda la página...")

    # Tomar screenshot para debug
    try:
        driver.save_screenshot("debug_no_boton.png")
        print("📸 Screenshot guardado como 'debug_no_boton.png'")
    except:
        pass

    # Buscar todos los elementos clickeables
    elementos_clickeables = driver.execute_script(
        """
        const clickables = [];
        const allElements = document.querySelectorAll('*');
        
        for (let element of allElements) {
            const style = window.getComputedStyle(element);
            const text = element.textContent.trim();
            
            if ((element.tagName === 'BUTTON' || 
                 element.tagName === 'A' || 
                 style.cursor === 'pointer') &&
                text.length > 0 && text.length < 100) {
                clickables.push({
                    tag: element.tagName,
                    text: text,
                    className: element.className
                });
            }
        }
        
        return clickables.slice(0, 10);  // Primeros 10
    """
    )

    print("   Elementos clickeables encontrados:")
    for elemento in elementos_clickeables:
        print(
            f"     {elemento['tag']}: '{elemento['text']}' (class: {elemento['className']})"
        )


def seleccionar_fecha_y_descargar(
    driver, config, fecha_value, fecha_texto, contexto_shadow=None
):
    """Selecciona una fecha específica y descarga el Excel - versión mejorada con contexto Shadow DOM"""
    import os
    import glob

    try:
        print(f"\n📅 Procesando fecha: {fecha_texto}")
        
        # NUEVA FUNCIONALIDAD: Verificar si ya existe un archivo para este período
        print("🔍 Verificando si ya existe un archivo para este período...")
        archivo_existente = verificar_archivo_existente(config.ruta_descargas, fecha_value, fecha_texto)
        
        if archivo_existente:
            print(f"✅ Archivo existente encontrado: {os.path.basename(archivo_existente)}")
            
            # Intentar validar e importar el archivo
            if intentar_importar_archivo(archivo_existente):
                print(f"✅ Archivo válido y utilizable, omitiendo descarga")
                print(f"📁 Usando: {os.path.basename(archivo_existente)}")
                return True
            else:
                print(f"⚠️ Archivo existente no es válido o está corrupto")
                print(f"🔄 Se procederá a descargar nuevamente...")
                # Opcional: renombrar el archivo corrupto para no perderlo
                try:
                    ruta_backup = archivo_existente + ".corrupto.bak"
                    os.rename(archivo_existente, ruta_backup)
                    print(f"📦 Archivo corrupto respaldado como: {os.path.basename(ruta_backup)}")
                except:
                    pass
        else:
            print("📥 No se encontró archivo existente, se procederá a descargar")
        
        print(f"📅 Seleccionando fecha: {fecha_texto}")

        # Método 1: Búsqueda normal
        try:
            select_fechas = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "select[name='dateOnChange']")
                )
            )

            # Crear objeto Select y seleccionar la fecha
            select = Select(select_fechas)
            select.select_by_value(fecha_value)
            print(f"✅ Fecha {fecha_texto} seleccionada (método normal)")

            # Pausa inmediata para que el frontend procese el cambio
            print("   ⏳ Esperando que el frontend procese el cambio de fecha...")
            pausa_inteligente_config(config, 1.5, 2.5)

        except Exception as e:
            print(f"❌ Método normal falló: {e}")
            print("🔄 Intentando con Shadow DOM usando contexto...")

            # Método 2: Shadow DOM con contexto
            if not seleccionar_fecha_shadow(driver, fecha_value, contexto_shadow):
                print(f"❌ No se pudo seleccionar la fecha {fecha_texto}")
                return False

            print(f"✅ Fecha {fecha_texto} seleccionada (Shadow DOM con contexto)")

            # Pausa inmediata para que el frontend procese el cambio
            print("   ⏳ Esperando que el frontend procese el cambio de fecha...")
            pausa_inteligente_config(config, 1.5, 2.5)

        # Pausa adicional para asegurar que todos los datos se hayan cargado completamente
        print("⏳ Esperando carga completa de datos y elementos de interfaz...")
        pausa_inteligente_config(config, 2, 4)
        esperar_carga_completa(driver, config, 15)  # Aumentar timeout ligeramente

        print("🔍 Buscando botón de descarga Excel...")

        # Buscar el botón de descarga Excel
        boton_excel = buscar_boton_descarga_excel(driver, contexto_shadow)

        if not boton_excel:
            print("❌ No se pudo encontrar el botón de descarga Excel")
            print("🔍 Ejecutando debug completo de la página...")
            debug_pagina_completa(driver)
            return False

        print("✅ Botón de descarga Excel encontrado")

        # IMPORTANTE: Capturar lista de archivos ANTES de hacer clic
        import glob

        archivos_antes = set(glob.glob(os.path.join(config.ruta_descargas, "*.xlsx")))
        archivos_antes.update(glob.glob(os.path.join(config.ruta_descargas, "*.xls")))

        # Hacer clic en el botón de descarga
        if hacer_clic_boton_descarga(driver, boton_excel):
            print("⬇️  Descarga de Excel iniciada")

            # Esperar que se complete la descarga
            pausa_inteligente_config(config, 3, 5)

            # Buscar el archivo NUEVO comparando con la lista anterior
            max_intentos = 10
            archivo_nuevo = None

            for intento in range(max_intentos):
                archivos_ahora = set(
                    glob.glob(os.path.join(config.ruta_descargas, "*.xlsx"))
                )
                archivos_ahora.update(
                    glob.glob(os.path.join(config.ruta_descargas, "*.xls"))
                )

                archivos_nuevos = archivos_ahora - archivos_antes

                if archivos_nuevos:
                    # Encontramos archivo(s) nuevo(s)
                    archivo_nuevo = max(
                        archivos_nuevos, key=os.path.getmtime
                    )  # El más reciente
                    print(
                        f"✅ Archivo nuevo detectado: {os.path.basename(archivo_nuevo)}"
                    )
                    break

                if intento < max_intentos - 1:
                    time.sleep(1)

            if archivo_nuevo:
                # Renombrar el archivo nuevo
                if renombrar_archivo_excel(archivo_nuevo, fecha_value, fecha_texto):
                    print(f"✅ Archivo bautizado exitosamente con fecha: {fecha_texto}")
                    return True
                else:
                    print(f"⚠️ Descarga exitosa, pero no se pudo renombrar el archivo")
                    return True
            else:
                print(
                    "⚠️ No se detectó archivo nuevo, pero la descarga podría haber funcionado"
                )
                return True
        else:
            print("❌ No se pudo hacer clic en el botón de descarga")
            return False

        return True

    except Exception as e:
        print(f"❌ Error descargando para fecha {fecha_texto}: {e}")
        import traceback

        traceback.print_exc()

        # Intentar tomar screenshot para debug
        try:
            driver.save_screenshot(f"error_descarga_{fecha_value}.png")
            print(
                f"📸 Screenshot de error guardado como 'error_descarga_{fecha_value}.png'"
            )
        except:
            pass

        return False


def verificar_archivo_existente(carpeta, fecha_value, fecha_texto):
    """Verifica si ya existe un archivo descargado para el período especificado"""
    try:
        fecha_limpia = limpiar_nombre_fecha(fecha_value, fecha_texto)
        patron_base = f"movimientos_{fecha_limpia}"
        
        archivos = [
            f
            for f in os.listdir(carpeta)
            if f.endswith((".xlsx", ".xls")) and not f.startswith("~")
        ]
        
        # Buscar archivos que coincidan con el patrón
        archivos_coincidentes = [
            f for f in archivos 
            if f.startswith(patron_base)
        ]
        
        if archivos_coincidentes:
            # Retornar el archivo más reciente si hay varios
            archivo_mas_reciente = max(
                archivos_coincidentes,
                key=lambda f: os.path.getmtime(os.path.join(carpeta, f))
            )
            ruta_completa = os.path.join(carpeta, archivo_mas_reciente)
            return ruta_completa
        
        return None
        
    except Exception as e:
        print(f"⚠️ Error verificando archivo existente: {e}")
        return None


def intentar_importar_archivo(ruta_archivo):
    """Intenta importar/validar un archivo Excel existente"""
    try:
        import openpyxl
        
        print(f"📖 Intentando leer archivo existente: {os.path.basename(ruta_archivo)}")
        
        # Intentar abrir el archivo con openpyxl
        try:
            workbook = openpyxl.load_workbook(ruta_archivo, read_only=True, data_only=True)
            
            # Verificar que tiene al menos una hoja
            if len(workbook.sheetnames) == 0:
                print("⚠️ El archivo no tiene hojas")
                return False
            
            # Verificar que tiene datos
            sheet = workbook.active
            if sheet.max_row <= 1:  # Solo encabezados o vacío
                print("⚠️ El archivo parece estar vacío o solo tiene encabezados")
                return False
            
            # El archivo es válido
            tamanio_kb = os.path.getsize(ruta_archivo) / 1024
            print(f"✅ Archivo válido encontrado: {sheet.max_row} filas, {tamanio_kb:.1f} KB")
            workbook.close()
            return True
            
        except Exception as e:
            print(f"❌ Error al leer el archivo Excel: {e}")
            # Si falla openpyxl, intentar con pandas
            try:
                import pandas as pd
                df = pd.read_excel(ruta_archivo)
                
                if len(df) == 0:
                    print("⚠️ El archivo está vacío según pandas")
                    return False
                
                tamanio_kb = os.path.getsize(ruta_archivo) / 1024
                print(f"✅ Archivo válido encontrado: {len(df)} filas, {tamanio_kb:.1f} KB")
                return True
                
            except Exception as e2:
                print(f"❌ Error al leer con pandas: {e2}")
                print(f"⚠️ No se pudo validar el archivo, se descargará nuevamente")
                return False
    
    except ImportError:
        print("⚠️ openpyxl no está instalado, no se puede validar el archivo")
        print("💡 Instalando openpyxl...")
        try:
            import subprocess
            subprocess.check_call(["pip", "install", "openpyxl", "-q"])
            print("✅ openpyxl instalado, reintentando...")
            return intentar_importar_archivo(ruta_archivo)
        except:
            print("⚠️ No se pudo instalar openpyxl automáticamente")
            # Asumir que el archivo es válido si existe
            tamanio_kb = os.path.getsize(ruta_archivo) / 1024
            if tamanio_kb > 5:  # Al menos 5KB
                print(f"✅ Archivo existente ({tamanio_kb:.1f} KB), se usará este")
                return True
            return False
    
    except Exception as e:
        print(f"❌ Error inesperado validando archivo: {e}")
        return False


def contar_archivos_renombrados(carpeta):
    """Cuenta cuántos archivos fueron renombrados correctamente"""
    try:
        archivos = [
            f
            for f in os.listdir(carpeta)
            if f.endswith((".xlsx", ".xls")) and not f.startswith("~")
        ]
        renombrados = [f for f in archivos if f.startswith("movimientos_")]
        return len(renombrados), len(archivos), renombrados
    except Exception as e:
        print(f"Error contando archivos renombrados: {e}")
        return 0, 0, []


def contar_archivos_descargados(carpeta):
    """Cuenta cuántos archivos Excel se descargaron"""
    try:
        archivos = [
            f
            for f in os.listdir(carpeta)
            if f.endswith((".xlsx", ".xls")) and not f.startswith("~")
        ]
        return len(archivos), archivos
    except Exception as e:
        logger.error(f"Error contando archivos: {e}")
        return 0, []


def verificar_descarga_completa(carpeta, timeout=30):
    """Verifica que las descargas se hayan completado (no hay archivos .part)"""
    print("🔍 Verificando que las descargas se completen...")
    start_time = time.time()

    while time.time() - start_time < timeout:
        try:
            archivos_temp = [
                f
                for f in os.listdir(carpeta)
                if f.endswith((".part", ".tmp", ".crdownload"))
            ]
            if not archivos_temp:
                print("✅ Todas las descargas completadas")
                return True
            print(
                f"   Esperando descarga... ({len(archivos_temp)} archivos pendientes)"
            )
            time.sleep(2)
        except Exception as e:
            logger.error(f"Error verificando descargas: {e}")
            return False

    print("⚠️  Timeout esperando descargas - algunas pueden estar incompletas")
    return False


def modo_automatico(config, meses_descargar):
    """Ejecuta el modo automático completo"""
    print(f"\n🤖 MODO AUTOMÁTICO ACTIVADO")
    print(f"📅 Descargando {meses_descargar} meses...")

    driver = configurar_firefox(config)

    try:
        # Proceso completo automatizado
        if not hacer_login(driver, config):
            print("❌ No se pudo hacer login")
            return

        if not navegar_a_detalle(driver, config):
            print("❌ No se pudo navegar a detalle")
            return

        contexto_shadow = navegar_a_movimientos_facturados(driver, config)
        if not contexto_shadow:
            print("\n❌ No se pudo acceder automáticamente a movimientos facturados")
            print("� Revisa que el sitio web no haya cambiado su estructura")
            print("🔍 Ejecutando debug completo...")

            print("\n❌ Abortando descarga automática...")
            return

        print(
            f"✅ Navegación exitosa - Contexto Shadow DOM disponible: {contexto_shadow is not None}"
        )

        # Obtener fechas disponibles usando el contexto del Shadow DOM
        print("📅 Obteniendo fechas disponibles usando contexto Shadow DOM...")
        fechas_disponibles = obtener_fechas_disponibles(driver, contexto_shadow)

        if not fechas_disponibles:
            print("❌ No se encontraron fechas disponibles")
            return

        print(f"✅ Encontradas {len(fechas_disponibles)} fechas disponibles")

        # Limitar al número de meses solicitado
        fechas_a_descargar = fechas_disponibles[:meses_descargar]

        print(f"📥 Iniciando descarga de {len(fechas_a_descargar)} períodos...")

        descargas_exitosas = 0

        for i, (fecha_value, fecha_texto) in enumerate(fechas_a_descargar, 1):
            print(f"\n📋 Descargando {i}/{len(fechas_a_descargar)}: {fecha_texto}")

            # Verificar y extender sesión cada 2 descargas (cada ~2-3 minutos)
            if i > 1 and i % 2 == 0:
                print("🔍 Verificando estado de sesión...")
                if not verificar_y_extender_sesion(driver):
                    print("\n❌ Sesión cerrada - no se pudo extender")
                    print(
                        f"✅ Descargas completadas antes del cierre: {i - 1}/{len(fechas_a_descargar)}"
                    )
                    break

            resultado_descarga = seleccionar_fecha_y_descargar(
                driver, config, fecha_value, fecha_texto, contexto_shadow
            )

            if resultado_descarga:
                descargas_exitosas += 1
                print(f"✅ Descarga {i} completada")
            else:
                print(f"❌ Error en descarga {i}")
                # Si falla, verificar sesión
                if not verificar_y_extender_sesion(driver):
                    print("🚫 Fallo por sesión cerrada.")
                    break

            # Pausa entre descargas con verificación de sesión
            if i < len(fechas_a_descargar):
                tiempo_pausa = 7 if i >= 4 else 4
                print(f"⏳ Esperando {tiempo_pausa}s antes de la siguiente descarga...")

                # Si la pausa es larga (>5s), verificar sesión a mitad de pausa
                if tiempo_pausa > 5:
                    time.sleep(tiempo_pausa // 2)
                    print("🔍 Verificación intermedia de sesión...")
                    if not verificar_y_extender_sesion(driver):
                        print("\n❌ Sesión cerrada durante pausa")
                        break
                    time.sleep(tiempo_pausa - (tiempo_pausa // 2))
                else:
                    time.sleep(tiempo_pausa)

        # Verificar que las descargas se completaron
        verificar_descarga_completa(config.ruta_descargas)

        # Mostrar resumen
        cantidad, archivos = contar_archivos_descargados(config.ruta_descargas)
        renombrados, total, archivos_renombrados = contar_archivos_renombrados(
            config.ruta_descargas
        )

        print("\n" + "=" * 70)
        print("📊 RESUMEN FINAL - MODO AUTOMÁTICO")
        print("=" * 70)
        print(f"🎯 Períodos procesados: {descargas_exitosas}/{len(fechas_a_descargar)}")
        print(f"✅ Archivos en carpeta: {cantidad}")
        print(f"🏷️  Archivos bautizados: {renombrados}/{cantidad}")
        print(f"📁 Carpeta: {config.ruta_descargas}")
        print(f"\n💡 Nota: Los archivos existentes fueron reutilizados cuando fue posible")

        # Información sobre estabilidad de la sesión
        if descargas_exitosas >= 5:
            print(
                f"🛡️  Sesión mantuvo estabilidad durante {descargas_exitosas} descargas"
            )
        elif descargas_exitosas < len(fechas_a_descargar):
            print(f"⚠️  Posibles interrupciones de sesión detectadas")

        # Información sobre estabilidad de la sesión
        if descargas_exitosas >= 5:
            print(
                f"🛡️  Sesión mantuvo estabilidad durante {descargas_exitosas} descargas"
            )
        elif descargas_exitosas < len(fechas_a_descargar):
            print(f"⚠️  Posibles interrupciones de sesión detectadas")

        # Validación
        if cantidad != descargas_exitosas:
            print(
                f"⚠️  ADVERTENCIA: Se esperaban {descargas_exitosas} archivos pero se encontraron {cantidad}"
            )
            logger.warning(
                f"Discrepancia en cantidad de archivos: esperados={descargas_exitosas}, encontrados={cantidad}"
            )

        if archivos:
            print("\n📄 Archivos Excel descargados y bautizados:")
            for archivo in sorted(archivos):
                tamanio = (
                    os.path.getsize(os.path.join(config.ruta_descargas, archivo)) / 1024
                )
                # Mostrar si el archivo fue renombrado (contiene "movimientos_")
                icono = "🏷️" if archivo.startswith("movimientos_") else "📄"
                print(f"   {icono} {archivo} ({tamanio:.1f} KB)")

    except KeyboardInterrupt:
        print("\n\n⏹️  Script interrumpido por el usuario")
    except Exception as e:
        print(f"\n❌ Error inesperado: {e}")
    finally:
        print("\n✅ Cerrando navegador...")
        driver.quit()
        print("🏁 Proceso finalizado")


def obtener_shadow_roots(driver):
    """Obtiene todos los shadow roots disponibles"""
    return driver.execute_script(
        """
        const shadowRoots = [];
        const allElements = document.querySelectorAll('*');
        
        for (let element of allElements) {
            if (element.shadowRoot) {
                shadowRoots.push({
                    host: element.tagName + (element.id ? '#' + element.id : '') + 
                          (element.className ? '.' + element.className.split(' ')[0] : ''),
                    root: element.shadowRoot
                });
            }
        }
        
        return shadowRoots.length;
    """
    )


def verificar_componentes_activos(driver):
    """Verifica qué componentes están activos en los Shadow DOM"""
    componentes = driver.execute_script(
        """
        const results = [];
        const allElements = document.querySelectorAll('*');
        
        for (let element of allElements) {
            if (element.shadowRoot) {
                const shadowRoot = element.shadowRoot;
                
                // Buscar componentes específicos
                const lastMovements = shadowRoot.querySelector('app-last-movements');
                const invoicedMovements = shadowRoot.querySelector('app-invoiced-movements');
                
                if (lastMovements || invoicedMovements) {
                    results.push({
                        host: element.tagName + (element.id ? '#' + element.id : ''),
                        hasLastMovements: !!lastMovements,
                        hasInvoicedMovements: !!invoicedMovements,
                        lastMovementsVisible: lastMovements ? (window.getComputedStyle(lastMovements).display !== 'none') : false,
                        invoicedMovementsVisible: invoicedMovements ? (window.getComputedStyle(invoicedMovements).display !== 'none') : false
                    });
                }
            }
        }
        
        return results;
    """
    )

    print(f"   🔍 Encontrados {len(componentes)} hosts con componentes de movimientos:")
    for comp in componentes:
        print(f"     Host: {comp['host']}")
        if comp["hasLastMovements"]:
            estado = "VISIBLE" if comp["lastMovementsVisible"] else "OCULTO"
            print(f"       - app-last-movements: {estado}")
        if comp["hasInvoicedMovements"]:
            estado = "VISIBLE" if comp["invoicedMovementsVisible"] else "OCULTO"
            print(f"       - app-invoiced-movements: {estado}")


def debug_shadow_dom(driver):
    """Debug específico para Shadow DOM"""
    print("🔍 DEBUG: Analizando Shadow DOM...")

    # Contar shadow roots
    shadow_count = obtener_shadow_roots(driver)
    print(f"   🌑 Shadow roots encontrados: {shadow_count}")

    # Buscar elementos específicos en Shadow DOM
    selectores = [
        'label[for="invoicedMovements"]',
        "label",
        'input[type="radio"]',
        'select[name="dateOnChange"]',
        '*[id*="invoiced"]',
        '*[class*="tab"]',
    ]

    for selector in selectores:
        try:
            elementos = buscar_en_shadow_dom(driver, selector)
            if elementos:
                print(f"   ✅ En Shadow DOM '{selector}': {len(elementos)} elementos")
            else:
                print(f"   ❌ En Shadow DOM '{selector}': 0 elementos")
        except Exception as e:
            print(f"   ⚠️ Error buscando '{selector}' en Shadow DOM: {e}")


def hacer_clic_shadow_dom(driver, elemento_js):
    """Hace clic en un elemento encontrado en Shadow DOM via JavaScript"""
    return driver.execute_script(
        """
        const elemento = arguments[0];
        if (elemento) {
            // Simular eventos completos
            elemento.dispatchEvent(new MouseEvent('mousedown', {bubbles: true}));
            elemento.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
            elemento.dispatchEvent(new MouseEvent('click', {bubbles: true}));
            
            // Si es input radio, cambiarlo
            if (elemento.type === 'radio') {
                elemento.checked = true;
                elemento.dispatchEvent(new Event('change', {bubbles: true}));
            }
            
            return true;
        }
        return false;
    """,
        elemento_js,
    )


def analizar_estructura_shadow_dom(driver):
    """Analiza profundamente toda la estructura de Shadow DOM"""
    return driver.execute_script(
        """
        function analyzeFullShadowStructure() {
            const analysis = {
                totalShadowRoots: 0,
                shadowHosts: [],
                allSelects: [],
                elementsWithDateText: [],
                depth: 0
            };
            
            function analyzeElement(element, depth = 0, path = '') {
                const currentPath = path + (element.tagName ? element.tagName.toLowerCase() : 'unknown');
                
                // Si tiene shadow root, analizarlo
                if (element.shadowRoot) {
                    analysis.totalShadowRoots++;
                    analysis.shadowHosts.push({
                        tagName: element.tagName,
                        id: element.id,
                        className: element.className,
                        path: currentPath,
                        depth: depth
                    });
                    
                    // Analizar contenido del shadow root
                    analyzeShadowRoot(element.shadowRoot, depth + 1, currentPath + '/shadow/');
                }
                
                // Buscar selects en este nivel
                if (element.tagName === 'SELECT') {
                    analysis.allSelects.push({
                        element: element,
                        attributes: {
                            name: element.name || '',
                            id: element.id || '',
                            className: element.className || '',
                            innerHTML: element.innerHTML || ''
                        },
                        path: currentPath,
                        depth: depth,
                        isShadow: path.includes('shadow')
                    });
                }
                
                // Buscar elementos con texto relacionado a fechas
                if (element.textContent) {
                    const dateKeywords = ['fecha', 'date', 'mes', 'month', 'año', 'year', 'período', 'periodo', 'facturación', 'facturacion'];
                    const text = element.textContent.toLowerCase();
                    
                    for (let keyword of dateKeywords) {
                        if (text.includes(keyword)) {
                            analysis.elementsWithDateText.push({
                                element: element,
                                tagName: element.tagName,
                                textContent: element.textContent.trim().substring(0, 100),
                                keyword: keyword,
                                path: currentPath,
                                depth: depth
                            });
                            break;
                        }
                    }
                }
            }
            
            function analyzeShadowRoot(shadowRoot, depth, path) {
                analysis.depth = Math.max(analysis.depth, depth);
                
                // Analizar todos los elementos en el shadow root
                const walker = document.createTreeWalker(
                    shadowRoot,
                    NodeFilter.SHOW_ELEMENT,
                    null,
                    false
                );
                
                let node;
                while (node = walker.nextNode()) {
                    analyzeElement(node, depth, path);
                }
            }
            
            // Empezar análisis desde document
            const walker = document.createTreeWalker(
                document.documentElement,
                NodeFilter.SHOW_ELEMENT,
                null,
                false
            );
            
            let node;
            while (node = walker.nextNode()) {
                analyzeElement(node, 0, '');
            }
            
            return analysis;
        }
        
        return analyzeFullShadowStructure();
    """
    )


def buscar_selectores_fechas_agresivo(driver):
    """Búsqueda agresiva de selectores de fechas en toda la página incluyendo Shadow DOM profundo"""
    return driver.execute_script(
        """
        function findDateSelectorsAggressive() {
            const results = [];
            const datePatterns = [
                // Patrones de name
                'select[name*="date"]',
                'select[name*="fecha"]', 
                'select[name*="month"]',
                'select[name*="mes"]',
                'select[name*="year"]',
                'select[name*="año"]',
                'select[name*="period"]',
                'select[name*="periodo"]',
                'select[name="dateOnChange"]',
                
                // Patrones de id
                'select[id*="date"]',
                'select[id*="fecha"]',
                'select[id*="month"]', 
                'select[id*="mes"]',
                'select[id*="year"]',
                'select[id*="año"]',
                
                // Patrones de class
                'select[class*="date"]',
                'select[class*="fecha"]',
                'select[class*="month"]',
                'select[class*="mes"]',
                'select[class*="calendar"]',
                'select[class*="periodo"]',
                
                // Patrones generales
                'select',
            ];
            
            function searchInRoot(root, rootType = 'document', hostInfo = '') {
                for (let pattern of datePatterns) {
                    try {
                        const elements = root.querySelectorAll(pattern);
                        
                        for (let element of elements) {
                            // Verificar si ya está en results
                            if (!results.find(r => r.element === element)) {
                                results.push({
                                    element: element,
                                    pattern: pattern,
                                    rootType: rootType,
                                    hostInfo: hostInfo,
                                    attributes: {
                                        name: element.name || '',
                                        id: element.id || '',
                                        className: element.className || '',
                                        tagName: element.tagName
                                    },
                                    optionsCount: element.options ? element.options.length : 0,
                                    hasDateOptions: checkForDateOptions(element)
                                });
                            }
                        }
                    } catch(e) {
                        console.log('Error with pattern:', pattern, e);
                    }
                }
                
                // Buscar en shadow roots recursivamente
                const allElements = root.querySelectorAll('*');
                for (let element of allElements) {
                    if (element.shadowRoot) {
                        const hostDescription = `${element.tagName}${element.id ? '#' + element.id : ''}${element.className ? '.' + element.className.split(' ')[0] : ''}`;
                        searchInRoot(element.shadowRoot, 'shadowRoot', hostDescription);
                    }
                }
            }
            
            function checkForDateOptions(selectElement) {
                if (!selectElement.options) return false;
                
                const dateKeywords = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 
                                    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
                                    'january', 'february', 'march', 'april', 'may', 'june',
                                    'july', 'august', 'september', 'october', 'november', 'december',
                                    '2023', '2024', '2025', 'mes', 'month'];
                
                for (let option of selectElement.options) {
                    const text = option.textContent.toLowerCase();
                    for (let keyword of dateKeywords) {
                        if (text.includes(keyword)) {
                            return true;
                        }
                    }
                }
                return false;
            }
            
            // Iniciar búsqueda
            searchInRoot(document, 'document');
            
            // Ordenar por relevancia (elementos con opciones de fecha primero)
            results.sort((a, b) => {
                if (a.hasDateOptions && !b.hasDateOptions) return -1;
                if (!a.hasDateOptions && b.hasDateOptions) return 1;
                if (a.optionsCount !== b.optionsCount) return b.optionsCount - a.optionsCount;
                return 0;
            });
            
            return results;
        }
        
        return findDateSelectorsAggressive();
    """
    )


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


def buscar_en_shadow_dom_con_contexto(driver, selector):
    """Busca elementos en Shadow DOM y retorna contexto del shadow root donde se encontró"""
    resultado = driver.execute_script(
        """
        function findInShadowDOMWithContext(selector) {
            const visited = new Set();
            
            function searchElement(root, shadowHost = null, depth = 0) {
                if (depth > 10) return null; // Prevenir recursión infinita
                
                try {
                    // Buscar en el root actual
                    const elements = root.querySelectorAll(selector);
                    if (elements.length > 0) {
                        return {
                            elemento: elements[0],
                            shadowRoot: root === document ? null : root,
                            shadowHost: shadowHost,
                            depth: depth
                        };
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
                            const resultado = searchElement(node.shadowRoot, node, depth + 1);
                            if (resultado) {
                                return resultado;
                            }
                        }
                    }
                } catch(e) {
                    console.log('Error walking tree:', e);
                }
                
                return null;
            }
            
            return searchElement(document);
        }
        
        return findInShadowDOMWithContext(arguments[0]);
    """,
        selector,
    )

    return resultado


def buscar_por_texto_con_contexto(driver, texto):
    """Busca elementos por texto en Shadow DOM y retorna contextos"""
    resultados = driver.execute_script(
        """
        function findByTextInShadowWithContext(text) {
            const results = [];
            const visited = new Set();
            
            function searchElement(root, shadowHost = null, depth = 0) {
                if (depth > 10) return; // Prevenir recursión infinita
                
                try {
                    const walker = document.createTreeWalker(
                        root,
                        NodeFilter.SHOW_ELEMENT,
                        null,
                        false
                    );
                    
                    let node;
                    while (node = walker.nextNode()) {
                        if (node.textContent && node.textContent.toLowerCase().includes(text.toLowerCase())) {
                            results.push({
                                elemento: node,
                                shadowRoot: root === document ? null : root,
                                shadowHost: shadowHost,
                                depth: depth,
                                texto: node.textContent.trim()
                            });
                        }
                        
                        if (node.shadowRoot && !visited.has(node.shadowRoot)) {
                            visited.add(node.shadowRoot);
                            searchElement(node.shadowRoot, node, depth + 1);
                        }
                    }
                } catch(e) {
                    console.log('Error walking tree:', e);
                }
            }
            
            searchElement(document);
            return results;
        }
        
        return findByTextInShadowWithContext(arguments[0]);
    """,
        texto,
    )

    return resultados


def main():
    """Función principal"""
    logger.info("=" * 70)
    logger.info("🏦 DESCARGADOR DE MOVIMIENTOS FACTURADOS - BANCO FALABELLA")
    logger.info("=" * 70)

    # Configuración directa para modo automático
    config = DescargadorConfig("automatico")

    # Determinar cantidad de meses según el modo de ejecución
    meses_descargar = 6  # Valor por defecto

    # Verificar si se pasó como argumento de línea de comandos
    if len(sys.argv) > 1:
        try:
            meses_descargar = int(sys.argv[1])
            if meses_descargar < 1 or meses_descargar > 12:
                logger.warning(
                    f"⚠️  Meses fuera de rango (1-12): {meses_descargar}, usando valor por defecto"
                )
                meses_descargar = 6
            else:
                logger.info(f"📋 Recibido parámetro: {meses_descargar} meses")
        except ValueError:
            logger.warning(
                f"⚠️  Argumento inválido: {sys.argv[1]}, usando valor por defecto"
            )
            meses_descargar = 6
    # Solo preguntar en modo interactivo (terminal directo) si no hay argumento
    elif sys.stdin.isatty():
        logger.info("🖥️  Modo interactivo detectado")
        try:
            meses_input = input(
                "\n¿Cuántos meses deseas descargar? (por defecto 6): "
            ).strip()
            meses_descargar = int(meses_input) if meses_input else 6
        except ValueError:
            logger.warning("⚠️  Entrada inválida, usando valor por defecto")
            meses_descargar = 6
        except (EOFError, KeyboardInterrupt):
            logger.info("📅 Usando valor por defecto")
            meses_descargar = 6
    else:
        # Modo no interactivo (ejecutado desde la web)
        logger.info(
            f"🤖 Modo automático detectado: descargando {meses_descargar} meses por defecto"
        )

    logger.info(f"📅 Configurado para descargar {meses_descargar} meses")
    logger.info("🚀 Iniciando proceso automático...")

    # Ejecutar modo automático directamente
    modo_automatico(config, meses_descargar)


if __name__ == "__main__":
    print("=" * 70, flush=True)
    print("🚀 INICIANDO SCRIPT get_movimientos_facturados.py", flush=True)
    print("=" * 70, flush=True)
    try:
        main()
        print("\n✅ Script finalizado exitosamente", flush=True)
    except KeyboardInterrupt:
        print("\n\n⚠️  Proceso interrumpido por el usuario", flush=True)
    except Exception as e:
        print(f"\n❌ Error crítico: {e}", flush=True)
        import traceback

        traceback.print_exc()
    finally:
        print("=" * 70, flush=True)
        print("🏁 FIN DE EJECUCIÓN", flush=True)
        print("=" * 70, flush=True)
