# CMR Manage - Control de Gastos Tarjeta Falabella

Automatización para scrapear los movimientos de tu tarjeta de crédito Banco Falabella, procesarlos y sincronizarlos con **Toshl Finance** para un control de gastos personal.

## 🎯 Objetivo

Ordenar y centralizar el seguimiento de gastos personales automatizando la extracción de movimientos de la tarjeta de crédito Banco Falabella y su exportación a Toshl Finance.

## 📋 Descripción

Esta aplicación se encarga de:

1. **Autenticarse** automáticamente en Banco Falabella (usando Firefox + Selenium).
2. **Descargar** los movimientos de la tarjeta en formato Excel (últimos movimientos o facturados por mes).
3. **Procesar** los archivos Excel y almacenarlos en una base de datos SQLite local (`transacciones_falabella.db`).
4. **Enviar** las transacciones a Toshl Finance para su categorización y seguimiento financiero.

## 🏗️ Estructura del Proyecto

```
cmr-manage/
├── banco_falabella_auth.py      # Autenticación compartida (login, Firefox, utilidades)
├── toshl_integration.py          # Integración con API de Toshl Finance
├── get_ultimos_movimientos.py    # Descarga de últimos movimientos en vivo
├── get_movimientos_facturados.py # Descarga masiva por meses (facturados)
├── procesar_excel_a_sqlite.py    # Convierte Excel → SQLite (evita duplicados)
├── enviar_a_toshl.py             # Envía transacciones a Toshl Finance
├── app_transacciones.py          # Interfaz web con NiceGUI
├── toshl_categorias.json         # Mapeo de categorías de Toshl
├── config.example.json           # Configuración de ejemplo
├── requirements.txt              # Dependencias
└── README.md
```

## 🚀 Instalación

### 1. Clonar el repositorio

```bash
git clone <repo-url>
cd cmr-manage
```

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 3. Configurar Firefox

Asegúrate de tener [Firefox instalado](https://www.mozilla.org/firefox/new/) en tu sistema. Selenium lo usará para la automatización del navegador.

### 4. Configurar credenciales

Copia el archivo de ejemplo y edítalo con tus datos:

```bash
cp config.example.json config.json
```

Edita `config.json`:

```json
{
    "credenciales": {
        "rut": "TU_RUT_AQUI",
        "clave": "TU_CLAVE_TARJETA_AQUI"
    },
    "toshl": {
        "api_token": "tu_token_de_toshl_aqui",
        "auto_enviar": false
    },
    "configuracion": {
        "meses_por_defecto": 6,
        "timeout_descarga": 30,
        "pausas_stealth": {
            "min": 15,
            "max": 30
        }
    }
}
```

> **Alternativa:** También puedes usar variables de entorno:
> - `BANCO_RUT` — Tu RUT de Banco Falabella
> - `BANCO_CLAVE` — Tu clave de tarjeta
> - `TOSHL_API_TOKEN` — Tu token de Toshl Finance

### 5. Obtener Token de Toshl Finance

1. Inicia sesión en [Toshl Finance](https://toshl.com/).
2. Ve a **Settings → API** y genera un token.
3. Pega el token en `config.json` o en la variable de entorno.

## 📖 Uso

### Descargar últimos movimientos (en vivo)

Descarga los movimientos más recientes de la tarjeta:

```bash
python get_ultimos_movimientos.py
```

Esto descarga un Excel con los últimos movimientos, lo procesa a SQLite y opcionalmente lo envía a Toshl.

### Descargar movimientos facturados por mes

Descarga movimientos históricos de varios meses:

```bash
python get_movimientos_facturados.py
```

### Procesar archivos Excel a SQLite

Procesa manualmente los archivos Excel descargados:

```bash
python procesar_excel_a_sqlite.py
```

### Enviar transacciones a Toshl Finance

Envía las transacciones pendientes desde SQLite a Toshl:

```bash
# Todas las pendientes
python enviar_a_toshl.py --todas

# Desde una fecha específica
python enviar_a_toshl.py --fecha-desde 2024-01-01
```

### Interfaz web (NiceGUI)

Ejecuta la interfaz web para gestionar transacciones:

```bash
python app_transacciones.py
```

## 🗄️ Base de Datos SQLite

Las transacciones se almacenan en `transacciones_falabella.db` con la siguiente estructura:

| Campo | Tipo | Descripción |
|-------|------|-------------|
| `fecha` | DATE | Fecha del movimiento |
| `descripcion` | TEXT | Descripción del gasto |
| `titular_adicional` | TEXT | Titular adicional (si aplica) |
| `monto` | INTEGER | Monto en centavos |
| `cuotas_pendientes` | INTEGER | Número de cuotas restantes |
| `valor_cuota` | INTEGER | Valor por cuota |
| `monto_total_cuotas` | INTEGER | Total en cuotas |
| `enviado_toshl` | BOOLEAN | Marcado como enviado a Toshl |
| `ignorar` | BOOLEAN | Marcado para ignorar |
| `es_facturado` | BOOLEAN | Si es un movimiento facturado |

> El sistema detecta automáticamente duplicados mediante hash único.

## ⚙️ Configuración

### Opciones de descarga

| Opción | Descripción | Valor por defecto |
|--------|-------------|-------------------|
| `meses_por_defecto` | Meses a descargar | 6 |
| `timeout_descarga` | Timeout en segundos | 30 |
| `pausas_stealth.min` | Pausa mínima (segundos) | 15 |
| `pausas_stealth.max` | Pausa máxima (segundos) | 30 |

### Categorías de Toshl

El archivo `toshl_categorias.json` contiene el mapeo de categorías disponibles en Toshl Finance. Las transacciones se categorizan automáticamente según palabras clave en su descripción.

## 🔒 Seguridad

- **Nunca** commitees `config.json` con tus credenciales reales.
- Usa variables de entorno para entornos de producción.
- El archivo `.gitignore` debe incluir `config.json`.

## 🛠️ Tecnologías

| Tecnología | Uso |
|------------|-----|
| Python 3.x | Lenguage principal |
| Selenium + Firefox | Automatización de navegador |
| pandas + openpyxl | Procesamiento de Excel |
| SQLite | Almacenamiento local |
| Toshl Finance API | Sincronización financiera |
| NiceGUI | Interfaz web (opcional) |

## 📝 Notas

- El sitio de Banco Falabella usa **Shadow DOM**, por lo que la autenticación y navegación incluyen manejo especial para elementos ocultos.
- Las pausas aleatorias entre acciones simulan comportamiento humano para evitar detección.
- Se recomienda ejecutar los scripts desde una terminal con soporte UTF-8 (Windows Terminal recomendado).

## 📄 Licencia

Este proyecto es de uso personal.
