"""
Módulo de Autenticación Compartido - Banco Falabella
=====================================================
Módulo que centraliza todas las funciones de autenticación, configuración
de Firefox y utilidades compartidas entre el descargador y el scrapper.

Funciones principales:
- cargar_credenciales(): Carga RUT y clave desde config.json/env/defaults
- configurar_firefox(): Configura Firefox con opciones anti-detección
- hacer_login(): Ejecuta el proceso completo de login
- Utilidades: pausas inteligentes, escritura humana, verificación de conexión
"""

import time
import os
import random
import logging
import json
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.firefox.options import Options
from selenium.common.exceptions import TimeoutException, WebDriverException

# ==================== CONFIGURACIÓN DE LOGGING ====================

# Configurar encoding UTF-8 para evitar errores con emojis en Windows
import sys

if sys.platform == "win32":
    # Forzar UTF-8 en stdout/stderr para Windows
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore
    except (AttributeError, Exception):
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore
    except (AttributeError, Exception):
        pass

logger = logging.getLogger(__name__)

# ==================== CARGA DE CREDENCIALES ====================


def cargar_credenciales():
    """
    Carga credenciales desde múltiples fuentes (prioridad):
    1. Archivo config.json
    2. Variables de entorno
    3. Valores por defecto (desarrollo)

    Returns:
        dict: {'rut': str, 'clave': str}
    """
    config_file = Path("config.json")

    # 1. Intentar cargar desde archivo config.json
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config = json.load(f)
                credenciales = config.get("credenciales", {})
                if credenciales.get("rut") and credenciales.get("clave"):
                    logger.info("✅ Credenciales cargadas desde config.json")
                    return credenciales
        except Exception as e:
            logger.warning(f"⚠️ Error leyendo config.json: {e}")

    # 2. Intentar desde variables de entorno
    rut = os.getenv("BANCO_RUT")
    clave = os.getenv("BANCO_CLAVE")

    if rut and clave:
        logger.info("✅ Credenciales cargadas desde variables de entorno")
        return {"rut": rut, "clave": clave}

    # 3. Valores por defecto (solo desarrollo - CAMBIAR EN PRODUCCIÓN)
    logger.warning(
        "⚠️ Usando credenciales por defecto - considera usar config.json o variables de entorno"
    )
    return {"rut": "19.090.216-1", "clave": "Lautaro2024*"}


# ==================== CONFIGURACIÓN DE FIREFOX ====================


def configurar_firefox(modo="normal", carpeta_descargas=None):
    """
    Configura Firefox con opciones según el modo especificado

    Args:
        modo (str): 'normal', 'stealth', 'headless'
        carpeta_descargas (str): Ruta absoluta para descargas (opcional)

    Returns:
        Options: Objeto de opciones configurado para Firefox
    """
    options = Options()
    
    # IMPORTANTE: Agregar preferencias para evitar problemas de inicio
    options.set_preference("browser.tabs.remote.autostart", False)
    options.set_preference("browser.tabs.remote.autostart.2", False)
    
    # Evitar problemas con extensiones
    options.set_preference("extensions.pocket.enabled", False)
    options.set_preference("extensions.screenshots.disabled", True)
    
    # Desactivar actualizaciones automáticas que pueden causar problemas
    options.set_preference("app.update.auto", False)
    options.set_preference("app.update.enabled", False)

    # Configuración básica de descargas
    if carpeta_descargas:
        options.set_preference("browser.download.folderList", 2)
        options.set_preference("browser.download.dir", carpeta_descargas)
        options.set_preference("browser.download.useDownloadDir", True)
        options.set_preference(
            "browser.helperApps.neverAsk.saveToDisk",
            "application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/octet-stream",
        )
        options.set_preference("browser.download.manager.showWhenStarting", False)
        options.set_preference("browser.download.manager.alertOnEXEOpen", False)

    # Configuración anti-detección básica
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    options.add_argument("--disable-blink-features=AutomationControlled")

    # Configuraciones específicas por modo
    if modo == "stealth":
        # User agent personalizado
        options.set_preference(
            "general.useragent.override",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/119.0",
        )
        # Desactivar indicadores de automatización
        options.set_preference("dom.webdriver.enabled", False)
        options.set_preference("useAutomationExtension", False)
        # Configurar tamaño de ventana normal
        options.set_preference("browser.startup.homepage", "about:blank")
        logger.info("🥷 Modo Stealth activado - anti-detección avanzada")

    elif modo == "headless":
        # Modo sin interfaz gráfica
        options.add_argument("--headless")
        logger.info("👻 Modo Headless activado - sin interfaz gráfica")

    else:
        # Modo normal
        logger.info("🤖 Modo Normal activado")

    return options


# ==================== UTILIDADES DE COMPORTAMIENTO HUMANO ====================


def pausa_inteligente(modo="normal", min_seg=1.0, max_seg=3.0):
    """
    Pausa con duración variable según el modo

    Args:
        modo (str): 'normal', 'stealth', 'rapido'
        min_seg (float): Tiempo mínimo de pausa
        max_seg (float): Tiempo máximo de pausa
    """
    if modo == "stealth":
        # Pausas más largas y aleatorias para parecer humano
        tiempo = random.uniform(min_seg * 1.5, max_seg * 2)
    elif modo == "rapido":
        # Pausas mínimas
        tiempo = random.uniform(min_seg * 0.5, max_seg * 0.5)
    else:
        # Pausas normales
        tiempo = random.uniform(min_seg, max_seg)

    # Mostrar progreso en modo stealth
    if modo == "stealth" and tiempo > 3:
        for i in range(int(tiempo)):
            print(f"⏳ Esperando... {i+1}/{int(tiempo)} segundos", end="\r")
            time.sleep(1)
        print(" " * 50, end="\r")  # Limpiar línea
    else:
        time.sleep(tiempo)


def escribir_como_humano(elemento, texto, modo="normal"):
    """
    Escribe texto simulando velocidad de escritura humana

    Args:
        elemento: WebElement donde escribir
        texto (str): Texto a escribir
        modo (str): 'normal', 'stealth', 'rapido'
    """
    if modo == "stealth":
        # Escribir caracter por caracter con pausas aleatorias
        for caracter in texto:
            elemento.send_keys(caracter)
            time.sleep(random.uniform(0.05, 0.15))
    else:
        # Escribir normalmente
        elemento.send_keys(texto)


def mover_mouse_aleatorio(driver, elemento=None):
    """
    Mueve el mouse de forma aleatoria para simular comportamiento humano

    Args:
        driver: WebDriver de Selenium
        elemento: WebElement opcional hacia donde mover el mouse
    """
    try:
        actions = ActionChains(driver)

        if elemento:
            # Mover hacia el elemento con offset aleatorio
            actions.move_to_element_with_offset(
                elemento, random.randint(-10, 10), random.randint(-10, 10)
            ).perform()
        else:
            # Mover a posición aleatoria en la pantalla
            # (No disponible directamente en Selenium, usar move_by_offset)
            actions.move_by_offset(
                random.randint(-100, 100), random.randint(-100, 100)
            ).perform()

    except Exception as e:
        logger.debug(f"No se pudo mover mouse: {e}")


def verificar_conexion(driver):
    """
    Verifica que el driver sigue activo y responde

    Args:
        driver: WebDriver de Selenium

    Returns:
        bool: True si la conexión está activa
    """
    try:
        _ = driver.current_url
        return True
    except WebDriverException:
        logger.error("❌ Conexión con el navegador perdida")
        return False


def esperar_y_cerrar_modal_promocional(driver, timeout=5, modo="normal"):
    """
    Espera específicamente a que aparezca el modal promocional después del login
    y lo cierra cuando aparece. Algunos modales promocionales tienen delay.

    Args:
        driver: WebDriver de Selenium
        timeout (int): Tiempo máximo de espera en segundos (default: 5)
        modo (str): Modo de operación para pausas inteligentes

    Returns:
        bool: True si se encontró y cerró el modal, False si no apareció
    """
    try:
        logger.info("⏳ Esperando modal promocional con delay...")

        # Esperar con polling cada 2 segundos para detectar el modal
        for intento in range(timeout // 2):
            try:
                # Buscar el modal promocional
                modal = driver.find_element(By.ID, "shadow-container")

                # Verificar que esté visible (no solo presente en DOM)
                if modal.is_displayed():
                    logger.info(
                        f"📢 Modal promocional detectado (intento {intento + 1})"
                    )

                    # Intentar cerrar con botón
                    try:
                        close_button = modal.find_element(By.CLASS_NAME, "close-button")
                        close_button.click()
                        logger.info("✅ Modal promocional cerrado con botón")
                    except:
                        # Si falla el botón, hacer clic fuera del modal
                        logger.info("🔘 Cerrando modal promocional haciendo clic fuera")
                        ActionChains(driver).move_by_offset(10, 10).click().perform()

                    # Esperar a que desaparezca
                    WebDriverWait(driver, 3).until(EC.invisibility_of_element(modal))
                    pausa_inteligente(modo, 1, 2)

                    return True

            except:
                # Modal no encontrado o no visible, continuar esperando
                pass

            # Pausa entre intentos
            logger.debug(f"   Modal no detectado, intento {intento + 1}/{timeout // 2}")
            time.sleep(2)

        logger.info("ℹ️  No apareció modal promocional en el tiempo esperado")
        return False

    except Exception as e:
        logger.warning(f"⚠️ Error esperando modal promocional: {e}")
        return False


# ==================== FUNCIÓN DE LOGIN ====================


def hacer_login(driver, credenciales=None, modo="normal"):
    """
    Realiza el proceso completo de login en Banco Falabella

    Args:
        driver: WebDriver de Selenium
        credenciales (dict): {'rut': str, 'clave': str} (opcional, se cargan automáticamente)
        modo (str): 'normal', 'stealth' - afecta velocidad y comportamiento

    Returns:
        bool: True si login exitoso, False en caso contrario
    """
    try:
        # Cargar credenciales si no se proporcionaron
        if not credenciales:
            credenciales = cargar_credenciales()

        logger.info("🌐 Abriendo Banco Falabella...")
        driver.get("https://www.bancofalabella.cl/")

        # Pausa después de cargar la página
        pausa_inteligente(modo, 2, 4)

        # Hacer clic en "Mi cuenta"
        logger.info("🔘 Haciendo clic en 'Mi cuenta'...")
        boton_mi_cuenta = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//button[@aria-label='Button' and contains(text(), 'Mi cuenta')]",
                )
            )
        )

        # Mover mouse al botón en modo stealth
        if modo == "stealth":
            mover_mouse_aleatorio(driver, boton_mi_cuenta)
            pausa_inteligente(modo, 0.5, 1)

        boton_mi_cuenta.click()
        pausa_inteligente(modo, 1, 2)

        # Llenar formulario de login
        logger.info("📝 Llenando formulario de login...")

        # Campo RUT
        campo_rut = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, "//input[@placeholder='RUT']"))
        )

        if modo == "stealth":
            mover_mouse_aleatorio(driver, campo_rut)
            pausa_inteligente(modo, 0.5, 1)

        escribir_como_humano(campo_rut, credenciales["rut"], modo)
        pausa_inteligente(modo, 0.5, 1)

        # Campo Clave
        campo_clave = WebDriverWait(driver, 10).until(
            EC.visibility_of_element_located(
                (By.XPATH, "//input[@placeholder='Clave Internet']")
            )
        )

        if modo == "stealth":
            mover_mouse_aleatorio(driver, campo_clave)
            pausa_inteligente(modo, 0.5, 1)

        escribir_como_humano(campo_clave, credenciales["clave"], modo)
        pausa_inteligente(modo, 1, 2)

        # Hacer clic en botón de login
        logger.info("🔐 Iniciando sesión...")
        boton_login = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.ID, "desktop-login"))
        )

        if modo == "stealth":
            mover_mouse_aleatorio(driver, boton_login)
            pausa_inteligente(modo, 0.5, 1)

        boton_login.click()

        # Esperar redirección
        logger.info("⏳ Esperando redirección...")
        WebDriverWait(driver, 20).until(EC.url_contains("web-clientes"))

        logger.info("✅ Login exitoso")
        pausa_inteligente(modo, 2, 3)

        # Esperar y cerrar modal promocional que puede aparecer con delay
        logger.info("🔍 Esperando posible modal promocional...")
        esperar_y_cerrar_modal_promocional(driver, timeout=5, modo=modo)

        return True

    except TimeoutException as e:
        logger.error(f"❌ Timeout en login: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ Error en login: {e}")
        return False


def cerrar_modal_promocional(driver, timeout=5):
    """
    Cierra el modal promocional si está presente

    Args:
        driver: WebDriver de Selenium
        timeout (int): Tiempo máximo de espera en segundos

    Returns:
        bool: True si se cerró el modal, False si no existía
    """
    try:
        logger.info("🔍 Buscando modal promocional...")

        # Buscar el container del modal promocional
        modal = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.ID, "shadow-container"))
        )

        # Verificar que el modal esté visible
        if not modal.is_displayed():
            logger.info("ℹ️  Modal promocional no visible")
            return False

        # Intentar cerrar haciendo clic en el botón cerrar
        try:
            close_button = modal.find_element(By.CLASS_NAME, "close-button")
            close_button.click()
            logger.info("✅ Modal promocional cerrado con botón")
        except:
            # Si no encuentra el botón, hacer clic fuera del modal
            logger.info("🔘 Cerrando modal promocional haciendo clic fuera")
            # Hacer clic en una esquina de la pantalla
            ActionChains(driver).move_by_offset(10, 10).click().perform()

        # Esperar a que desaparezca
        WebDriverWait(driver, timeout).until(EC.invisibility_of_element(modal))
        time.sleep(1)

        return True

    except TimeoutException:
        logger.info("ℹ️  No se encontró modal promocional")
        return False
    except Exception as e:
        logger.warning(f"⚠️ Error cerrando modal promocional: {e}")
        return False


def cerrar_modal_si_existe(driver, timeout=5):
    """
    Cierra el modal de bienvenida si está presente

    Args:
        driver: WebDriver de Selenium
        timeout (int): Tiempo máximo de espera en segundos

    Returns:
        bool: True si se cerró el modal, False si no existía
    """
    try:
        logger.info("🔍 Buscando modal de bienvenida...")
        modal = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.CLASS_NAME, "dy-modal-wrapper"))
        )

        close_button = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((By.CLASS_NAME, "dy-lb-close"))
        )

        close_button.click()
        logger.info("✅ Modal cerrado")

        # Esperar a que desaparezca
        WebDriverWait(driver, timeout).until(EC.invisibility_of_element(modal))
        time.sleep(1)

        return True

    except TimeoutException:
        logger.info("ℹ️  No se encontró modal")
        return False
    except Exception as e:
        logger.warning(f"⚠️ Error cerrando modal: {e}")
        return False


def cerrar_todos_los_modales(driver, timeout=5):
    """
    Cierra todos los modales conocidos (bienvenida y promocional)

    Args:
        driver: WebDriver de Selenium
        timeout (int): Tiempo máximo de espera en segundos

    Returns:
        bool: True si se cerró algún modal
    """
    modales_cerrados = False

    # Intentar cerrar modal promocional
    if cerrar_modal_promocional(driver, timeout):
        modales_cerrados = True
        pausa_inteligente("normal", 1, 2)

    # # Intentar cerrar modal de bienvenida
    # if cerrar_modal_si_existe(driver, timeout):
    #     modales_cerrados = True
    #     pausa_inteligente("normal", 1, 2)

    return modales_cerrados


def detectar_modal_expiracion_sesion(driver, timeout=2):
    """
    Detecta si apareció el modal de advertencia de expiración de sesión

    Args:
        driver: WebDriver de Selenium
        timeout (int): Tiempo máximo de espera en segundos

    Returns:
        bool: True si se detectó el modal
    """
    try:
        # Buscar el modal por texto característico
        modal_texto = driver.find_elements(
            By.XPATH,
            "//*[contains(text(), 'Tu sesión expirará') or contains(text(), '¿Necesitas más tiempo?')]",
        )

        if modal_texto and any(elem.is_displayed() for elem in modal_texto):
            logger.warning("⚠️ Modal de expiración de sesión detectado")
            return True

        return False

    except Exception as e:
        logger.debug(f"No se detectó modal de expiración: {e}")
        return False


def extender_sesion(driver, timeout=10):
    """
    Extiende la sesión haciendo clic en el botón del modal de expiración

    Args:
        driver: WebDriver de Selenium
        timeout (int): Tiempo máximo de espera en segundos

    Returns:
        bool: True si se extendió la sesión exitosamente
    """
    try:
        logger.info("🔄 Intentando extender sesión...")

        # Buscar botón que extiende la sesión (puede tener diferentes textos)
        botones_posibles = [
            "//button[contains(text(), 'Sí') or contains(text(), 'SI')]",
            "//button[contains(text(), 'Continuar')]",
            "//button[contains(text(), 'Extender')]",
            "//button[@class='btn-primary' or @class='btn btn-primary']",
            "//button[contains(@class, 'btn-opt-si')]",
        ]

        for xpath in botones_posibles:
            try:
                boton = WebDriverWait(driver, timeout).until(
                    EC.element_to_be_clickable((By.XPATH, xpath))
                )
                boton.click()
                logger.info("✅ Sesión extendida exitosamente")
                pausa_inteligente("normal", 1, 2)
                return True
            except:
                continue

        logger.warning("⚠️ No se encontró botón para extender sesión")
        return False

    except Exception as e:
        logger.error(f"❌ Error extendiendo sesión: {e}")
        return False


def verificar_y_extender_sesion(driver):
    """
    Verifica si hay modal de expiración y lo maneja automáticamente

    Args:
        driver: WebDriver de Selenium

    Returns:
        bool: True si la sesión sigue activa (con o sin extensión)
    """
    try:
        # Detectar modal de expiración
        if detectar_modal_expiracion_sesion(driver):
            # Intentar extender la sesión
            if extender_sesion(driver):
                return True
            else:
                logger.error("❌ No se pudo extender la sesión")
                return False

        # No hay modal, sesión activa normalmente
        return True

    except Exception as e:
        logger.error(f"❌ Error verificando sesión: {e}")
        return False


def navegar_a_detalle_tarjeta(driver, modo="normal"):
    """
    Navega a la página de detalle de tarjeta

    Args:
        driver: WebDriver de Selenium
        modo (str): 'normal', 'stealth'

    Returns:
        bool: True si navegación exitosa
    """
    try:
        logger.info("🔗 Navegando a detalle de tarjeta...")

        enlace_detalle = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.ID, "cardDetail0"))
        )

        if modo == "stealth":
            mover_mouse_aleatorio(driver, enlace_detalle)
            pausa_inteligente(modo, 1, 2)

        enlace_detalle.click()

        logger.info("⏳ Esperando que cargue la página...")
        pausa_inteligente(modo, 3, 5)

        return True

    except Exception as e:
        logger.error(f"❌ Error navegando a detalle: {e}")
        return False


# ==================== FUNCIÓN DE VALIDACIÓN ====================


def validar_sesion_activa(driver):
    """
    Valida que la sesión sigue activa verificando elementos clave

    Args:
        driver: WebDriver de Selenium

    Returns:
        bool: True si sesión activa, False si expiró o hay error
    """
    try:
        # Verificar que estamos en la página correcta
        url_actual = driver.current_url

        if "web-clientes" not in url_actual:
            logger.warning("⚠️ No estamos en la página de clientes")
            return False

        # Verificar que no aparezca mensaje de sesión expirada
        try:
            mensaje_error = driver.find_element(
                By.XPATH,
                "//*[contains(text(), 'sesión') and contains(text(), 'expirada')]",
            )
            if mensaje_error:
                logger.error("❌ Sesión expirada")
                return False
        except:
            pass  # No encontró mensaje de error, está bien

        logger.info("✅ Sesión activa")
        return True

    except Exception as e:
        logger.error(f"❌ Error validando sesión: {e}")
        return False


# ==================== EXPORTAR FUNCIONES PRINCIPALES ====================

__all__ = [
    "cargar_credenciales",
    "configurar_firefox",
    "hacer_login",
    "cerrar_modal_si_existe",
    "cerrar_modal_promocional",
    "cerrar_todos_los_modales",
    "esperar_y_cerrar_modal_promocional",
    "navegar_a_detalle_tarjeta",
    "pausa_inteligente",
    "escribir_como_humano",
    "mover_mouse_aleatorio",
    "verificar_conexion",
    "validar_sesion_activa",
    "detectar_modal_expiracion_sesion",
    "extender_sesion",
    "verificar_y_extender_sesion",
]

if __name__ == "__main__":
    # Test del módulo
    print("🧪 Probando módulo de autenticación...")
    print(f"\n📋 Funciones disponibles:")
    for func in __all__:
        print(f"  - {func}")

    print(f"\n🔑 Cargando credenciales...")
    creds = cargar_credenciales()
    print(f"  RUT: {creds['rut']}")
    print(f"  Clave: {'*' * len(creds['clave'])}")

    print(f"\n✅ Módulo funcionando correctamente")
