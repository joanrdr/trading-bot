"""
Proxy Inteligente - Fuente de datos con precio spot XAU/USD preciso.
Usa Yahoo Finance (GC=F Gold Futures) como fuente rapida y calibra
automaticamente con TwelveData para convertir futures -> spot.
Sin limites de API, ~2s de actualizacion.
"""
import time
import logging
import threading
import requests

logger = logging.getLogger('proxy_smart')

YAHOO_URL = 'https://query1.finance.yahoo.com/v8/finance/chart/GC=F'
YAHOO_PARAMS = {'interval': '1m', 'range': '1d'}
YAHOO_HEADERS = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)'}

CALIBRATION_URL = 'https://api.twelvedata.com/price'

# Recalibrar cada 5 minutos
RECALIBRATE_INTERVAL = 300


class SmartProxy:
    """
    Proxy inteligente que obtiene precios de oro spot XAU/USD en tiempo real.

    Estrategia:
    1. Calibra el ratio spot/futures usando TwelveData (1 request)
    2. Usa Yahoo Finance GC=F cada ~2s (sin limites) y aplica el ratio
    3. Recalibra automaticamente cada 5 minutos
    4. Resultado: precio spot preciso con actualizacion rapida
    """

    def __init__(self, poll_interval=2, calibration_key=None):
        self.poll_interval = max(1, poll_interval)
        self.calibration_key = calibration_key
        self.poll_thread = None
        self.running = False

        # Callbacks
        self.on_price = None
        self.on_connected = None
        self.on_disconnected = None
        self.on_error = None

        # Estado
        self.last_price = None
        self.last_timestamp = None
        self.connected = False
        self.ws_receiving = False
        self.message_count = 0
        self._consecutive_errors = 0

        # Calibracion futures -> spot
        self._spot_ratio = None       # ratio = spot / futures
        self._last_calibration = 0
        self._calibrated = False

    def connect(self):
        """Inicia el polling de precios."""
        if self.running:
            logger.warning("Proxy ya esta corriendo")
            return

        self.running = True
        self.poll_thread = threading.Thread(target=self._run_poll, daemon=True)
        self.poll_thread.start()
        logger.info(f"Proxy Inteligente iniciado (cada {self.poll_interval}s)")

    def disconnect(self):
        self.running = False
        self.connected = False
        logger.info("Proxy Inteligente detenido")
        if self.on_disconnected:
            self.on_disconnected()

    def _run_poll(self):
        """Loop principal: calibra y luego hace polling rapido."""
        # Calibrar antes de empezar
        self._calibrate()

        while self.running:
            # Recalibrar periodicamente
            if time.time() - self._last_calibration > RECALIBRATE_INTERVAL:
                self._calibrate()

            price = self._fetch_spot_price()

            if price is not None:
                now = time.time()
                self.last_price = price
                self.last_timestamp = now
                self.message_count += 1
                self._consecutive_errors = 0

                if not self.connected:
                    self.connected = True
                    self.ws_receiving = True
                    if self.on_connected:
                        self.on_connected()

                if self.on_price:
                    self.on_price(price, now)
            else:
                self._consecutive_errors += 1
                if self._consecutive_errors >= 5 and self.connected:
                    self.connected = False
                    self.ws_receiving = False
                    if self.on_disconnected:
                        self.on_disconnected()

            time.sleep(self.poll_interval)

    def _calibrate(self):
        """Calibra el ratio spot/futures usando TwelveData."""
        if not self.calibration_key:
            # Sin key de calibracion, intentar detectar del .env
            try:
                from config import Config
                self.calibration_key = Config.TWELVEDATA_API_KEY
            except Exception:
                pass

        if not self.calibration_key:
            logger.warning("Sin API key para calibracion, usando ratio estimado")
            self._spot_ratio = 0.9965  # ratio tipico ~0.3% descuento
            self._calibrated = False
            self._last_calibration = time.time()
            return

        try:
            # Obtener spot de TwelveData
            r_spot = requests.get(CALIBRATION_URL, params={
                'symbol': 'XAU/USD',
                'apikey': self.calibration_key,
            }, timeout=5)

            if r_spot.status_code != 200:
                logger.warning(f"Calibracion: TwelveData respondio {r_spot.status_code}")
                if not self._spot_ratio:
                    self._spot_ratio = 0.9965
                self._last_calibration = time.time()
                return

            spot_data = r_spot.json()
            spot_price = float(spot_data.get('price', 0))

            if spot_price <= 0:
                logger.warning("Calibracion: precio spot invalido")
                if not self._spot_ratio:
                    self._spot_ratio = 0.9965
                self._last_calibration = time.time()
                return

            # Obtener futures de Yahoo
            futures_price = self._fetch_futures_raw()
            if not futures_price or futures_price <= 0:
                logger.warning("Calibracion: precio futures no disponible")
                if not self._spot_ratio:
                    self._spot_ratio = 0.9965
                self._last_calibration = time.time()
                return

            # Calcular ratio
            self._spot_ratio = spot_price / futures_price
            self._calibrated = True
            self._last_calibration = time.time()

            offset = futures_price - spot_price
            logger.info(
                f"Calibracion OK: spot={spot_price:.2f}, futures={futures_price:.2f}, "
                f"offset={offset:.2f}, ratio={self._spot_ratio:.6f}"
            )

        except Exception as e:
            logger.error(f"Error calibrando: {e}")
            if not self._spot_ratio:
                self._spot_ratio = 0.9965
            self._last_calibration = time.time()

    def _fetch_futures_raw(self):
        """Obtiene precio raw de Gold Futures desde Yahoo."""
        try:
            resp = requests.get(
                YAHOO_URL,
                params=YAHOO_PARAMS,
                headers=YAHOO_HEADERS,
                timeout=5,
            )
            if resp.status_code == 200:
                data = resp.json()
                result = data.get('chart', {}).get('result', [])
                if result:
                    return float(result[0].get('meta', {}).get('regularMarketPrice', 0))
        except Exception as e:
            logger.error(f"Error Yahoo: {e}")
        return None

    def _fetch_spot_price(self):
        """Obtiene precio spot estimado: futures * ratio."""
        futures = self._fetch_futures_raw()
        if futures and futures > 0 and self._spot_ratio:
            return round(futures * self._spot_ratio, 2)
        return None

    def get_status(self):
        return {
            'connected': self.connected,
            'symbol': 'XAU/USD',
            'last_price': self.last_price,
            'last_timestamp': self.last_timestamp,
            'message_count': self.message_count,
            'ws_receiving': self.ws_receiving,
            'provider': 'proxy',
            'calibrated': self._calibrated,
            'spot_ratio': round(self._spot_ratio, 6) if self._spot_ratio else None,
            'poll_interval': self.poll_interval,
        }
