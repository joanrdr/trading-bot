import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv('FLASK_SECRET_KEY', 'dev-secret-key')
    SQLALCHEMY_DATABASE_URI = 'sqlite:///trading_bot.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # TwelveData
    TWELVEDATA_API_KEY = os.getenv('TWELVEDATA_API_KEY', '')
    TWELVEDATA_WS_URL = 'wss://ws.twelvedata.com/v1/quotes/price'

    # FCS API
    FCSAPI_KEY = os.getenv('FCSAPI_KEY', '')

    # MetaTrader 5
    MT5_PATH = os.getenv('MT5_PATH', '')
    _mt5_login = os.getenv('MT5_LOGIN', '0')
    MT5_LOGIN = int(_mt5_login) if _mt5_login.isdigit() else 0
    MT5_PASSWORD = os.getenv('MT5_PASSWORD', '')
    MT5_SERVER = os.getenv('MT5_SERVER', '')

    # Trading defaults
    SYMBOL = os.getenv('SYMBOL', 'XAUUSD')
    LOT_SIZE = float(os.getenv('LOT_SIZE', '0.01'))

    # Admin
    ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
    ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'admin123')


# Default strategy parameters
DEFAULT_STRATEGY_PARAMS = {
    # Fase 1: Movimiento Bajista
    'bearish_time_window': 300,          # segundos de ventana bajista
    'bearish_min_drop_points': 2.0,      # caida minima en puntos para validar

    # Indicadores opcionales
    'rsi_enabled': True,
    'rsi_period': 14,
    'rsi_oversold': 30,
    'rsi_overbought': 70,
    'gap_detection_enabled': False,
    'gap_min_size': 1.0,                 # tamaño minimo del gap en puntos
    'liquidity_sweep_enabled': False,
    'liquidity_lookback': 50,            # velas para buscar niveles de liquidez

    # Fase 2: Confirmacion de Subida
    'min_rise_points': 3.0,              # subida minima requerida en puntos
    'buy_zone_lower': 3.0,              # limite inferior zona de compra (puntos desde minimo)
    'buy_zone_upper': 5.0,              # limite superior zona de compra (puntos desde minimo)
    'confirmation_time': 10,             # segundos que debe mantenerse en zona

    # Stop Loss
    'sl_type': 'exact',                  # exact | margin | range
    'sl_margin': 1.0,                    # margen adicional en puntos (si tipo=margin)
    'sl_min': 1.0,                       # SL minimo permitido en puntos
    'sl_max': 10.0,                      # SL maximo permitido en puntos

    # Take Profit
    'tp_type': 'rr',                     # rr | candle_body | mixed
    'tp1_rr': 1.0,                       # ratio riesgo:beneficio TP1
    'tp2_rr': 2.0,                       # ratio riesgo:beneficio TP2
    'tp3_rr': 3.0,                       # ratio riesgo:beneficio TP3
    'candle_body_tp_enabled': False,     # TP basado en cuerpo de vela previa
    'partial_close_enabled': False,      # cierre parcial
    'partial_close_pct_tp1': 50,         # % a cerrar en TP1
    'partial_close_pct_tp2': 30,         # % a cerrar en TP2

    # General
    'lot_size': 0.01,
    'max_trades_day': 5,
    'trading_enabled': False,            # bot activo/inactivo
}
