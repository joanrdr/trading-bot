# XAUUSD Trading Bot

Sistema automatizado de trading para oro (XAU/USD) con dashboard web en tiempo real y conexion directa a MetaTrader 5.

Desarrollado por **Joan Rodriguez**

---

## Caracteristicas

- **Dashboard en tiempo real** - Precio, RSI, estado del motor, trades activos
- **Motor de estrategia configurable** - Deteccion bajista + confirmacion alcista + ejecucion automatica
- **3 fuentes de datos**:
  - **Proxy Inteligente** - Sin API key, precio spot calibrado cada 2s
  - **TwelveData** - WebSocket + REST fallback
  - **FCS API** - WebSocket real-time
- **MetaTrader 5** - Ejecucion de ordenes reales en tu broker
- **Configuracion en tiempo real** - Cambia parametros sin reiniciar el bot
- **Gestion de riesgo** - SL dinamico, TP por R:R o cuerpo de vela, cierre parcial
- **Autenticacion** - Login seguro para el dashboard

## Requisitos

- Python 3.10+
- MetaTrader 5 (Windows, opcional para modo real)

## Instalacion

```bash
# 1. Clonar el repositorio
git clone https://github.com/joanrdr/trading-bot.git
cd trading-bot

# 2. Crear entorno virtual
python -m venv venv
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. (Opcional, Windows) Instalar MetaTrader 5
pip install MetaTrader5

# 5. Configurar variables de entorno
cp .env.example .env
# Edita .env con tus credenciales

# 6. Ejecutar
python app.py
```

Abre http://localhost:8080 en tu navegador.

**Login por defecto:** `admin` / `admin123`

## Estructura del Proyecto

```
trading-bot/
├── app.py                          # Aplicacion principal Flask
├── config.py                       # Configuracion y parametros por defecto
├── requirements.txt                # Dependencias Python
├── .env.example                    # Plantilla de variables de entorno
│
├── strategy/
│   ├── engine.py                   # Motor de estrategia (5 fases)
│   ├── indicators.py               # RSI, Gap Detection, Liquidity Sweep
│   └── risk_manager.py             # Calculo de SL/TP
│
├── websocket_client/
│   ├── twelvedata_ws.py            # Cliente TwelveData (WS + REST)
│   ├── fcsapi_ws.py                # Cliente FCS API (WS + REST)
│   └── proxy_smart.py             # Proxy Inteligente (Yahoo Finance calibrado)
│
├── mt5/
│   └── connector.py                # Conector MetaTrader 5
│
├── database/
│   ├── models.py                   # Modelos SQLAlchemy
│   └── init_db.py                  # Inicializacion de la BD
│
├── auth/
│   └── auth.py                     # Autenticacion Flask-Login
│
├── templates/                      # HTML (Jinja2)
│   ├── base.html
│   ├── login.html
│   ├── dashboard.html
│   ├── settings.html
│   ├── trades.html
│   └── logs.html
│
└── static/
    ├── css/style.css               # Tema oscuro
    └── js/
        ├── dashboard.js            # Logica del dashboard
        └── onboarding.js           # Tutorial de bienvenida
```

## Estrategia de Trading

El bot opera con una estrategia de 5 fases:

| Fase | Descripcion |
|------|-------------|
| **IDLE** | Esperando condiciones iniciales |
| **BEARISH_DETECTION** | Detectando movimiento bajista controlado |
| **BULLISH_CONFIRMATION** | Confirmando subida minima post-bajada |
| **READY_TO_BUY** | Precio en zona de compra, esperando confirmacion |
| **IN_TRADE** | Trade activo, monitoreando SL/TP |

### Confirmaciones opcionales
- **RSI** - Nivel de sobreventa configurable
- **Gap Detection** - Detecta gaps bajistas
- **Liquidity Sweep** - Barrido de liquidez

### Gestion de Riesgo
- **Stop Loss**: Exacto al minimo / Con margen / Rango (con limites min/max)
- **Take Profit**: Ratio R:R / Cuerpo de vela previa / Mixto
- **Cierre parcial**: Configurable en TP1 y TP2

## Fuentes de Datos

| Proveedor | API Key | Velocidad | Notas |
|-----------|---------|-----------|-------|
| Proxy Inteligente | No | ~2s | Yahoo Finance + calibracion TwelveData |
| TwelveData | Si | ~8s (free) | WebSocket + REST fallback |
| FCS API | Si | Variable | WebSocket real-time |

El **Proxy Inteligente** es la opcion recomendada: no requiere API key, actualiza cada 2 segundos, y devuelve el precio spot exacto de XAU/USD calibrado automaticamente.

## MetaTrader 5

- **Windows**: Instala `pip install MetaTrader5` y el bot ejecuta ordenes reales
- **macOS/Linux**: El bot funciona en modo de desarrollo (sin ejecucion de ordenes)

Configura las credenciales de MT5 desde la pagina de **Configuracion** en el dashboard.

## Configuracion en Tiempo Real

Todos los parametros de la estrategia se pueden modificar desde el dashboard sin reiniciar el bot:

- Ventana de bajada, caida minima
- RSI, Gap, Liquidez (activar/desactivar)
- Zona de compra, tiempo de confirmacion
- Tipo de SL/TP, ratios R:R
- Cierre parcial, lote, max trades/dia

Los cambios se aplican al instante al motor de estrategia.

## Licencia

Uso privado. Desarrollado por Joan Rodriguez.
