"""
Cliente WebSocket + REST polling para TwelveData.
Recibe precios en tiempo real de XAU/USD.
Si el WebSocket no manda ticks, usa REST polling como fallback.
"""
import json
import time
import logging
import threading
import websocket
import requests

logger = logging.getLogger('twelvedata_ws')

REST_URL = 'https://api.twelvedata.com/price'


class TwelveDataWebSocket:
    """
    Cliente WebSocket + REST fallback para TwelveData.
    """

    def __init__(self, api_key, symbol='XAU/USD'):
        self.api_key = api_key
        self.symbol = symbol
        self.ws = None
        self.ws_thread = None
        self.poll_thread = None
        self.running = False
        self.reconnect_delay = 5
        self.max_reconnect_delay = 60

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
        self._last_ws_tick_time = 0

    def connect(self):
        """Inicia WebSocket + REST polling fallback."""
        if self.running:
            logger.warning("Ya esta conectado")
            return

        self.running = True

        # Thread del WebSocket
        self.ws_thread = threading.Thread(target=self._run_ws, daemon=True)
        self.ws_thread.start()

        # Thread de REST polling (fallback)
        self.poll_thread = threading.Thread(target=self._run_poll, daemon=True)
        self.poll_thread.start()

        logger.info(f"Conectado para {self.symbol} (WS + REST fallback)")

    def disconnect(self):
        self.running = False
        if self.ws:
            self.ws.close()
        self.connected = False
        logger.info("Desconectado")

    # ─── WebSocket ───

    def _run_ws(self):
        delay = self.reconnect_delay

        while self.running:
            try:
                url = f"wss://ws.twelvedata.com/v1/quotes/price?apikey={self.api_key}"
                self.ws = websocket.WebSocketApp(
                    url,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )
                self.ws.run_forever(ping_interval=30, ping_timeout=10)
            except Exception as e:
                logger.error(f"WS error: {e}")

            if self.running:
                logger.info(f"WS reconectando en {delay}s...")
                time.sleep(delay)
                delay = min(delay * 2, self.max_reconnect_delay)

    def _on_open(self, ws):
        logger.info("WebSocket conectado a TwelveData")
        self.connected = True
        self.reconnect_delay = 5

        subscribe_msg = {
            "action": "subscribe",
            "params": {"symbols": self.symbol}
        }
        ws.send(json.dumps(subscribe_msg))
        logger.info(f"Suscrito a {self.symbol}")

        if self.on_connected:
            self.on_connected()

    def _on_message(self, ws, message):
        try:
            data = json.loads(message)
            event = data.get('event')

            if event == 'price':
                price = float(data.get('price', 0))
                timestamp = float(data.get('timestamp', time.time()))

                self.last_price = price
                self.last_timestamp = timestamp
                self.message_count += 1
                self._last_ws_tick_time = time.time()
                self.ws_receiving = True

                if self.on_price:
                    self.on_price(price, timestamp)

            elif event == 'subscribe-status':
                status = data.get('status')
                if status == 'ok':
                    logger.info(f"Suscripcion OK: {data}")
                else:
                    logger.error(f"Suscripcion fallo: {data}")

            elif event == 'heartbeat':
                pass

        except json.JSONDecodeError:
            logger.error(f"Mensaje no JSON: {message}")
        except Exception as e:
            logger.error(f"Error procesando mensaje WS: {e}")

    def _on_error(self, ws, error):
        logger.error(f"WS error: {error}")
        self.connected = False
        self.ws_receiving = False
        if self.on_error:
            self.on_error(str(error))

    def _on_close(self, ws, close_status_code, close_msg):
        logger.info(f"WS cerrado: {close_status_code} - {close_msg}")
        self.connected = False
        self.ws_receiving = False
        if self.on_disconnected:
            self.on_disconnected()

    # ─── REST Polling Fallback ───

    def _run_poll(self):
        """Polling REST cada 8s (limite free plan: 8 req/min)."""
        logger.info("REST polling iniciado (cada 8s)")
        # Espera inicial para dar chance al WS
        time.sleep(3)

        while self.running:
            try:
                resp = requests.get(REST_URL, params={
                    'symbol': self.symbol,
                    'apikey': self.api_key,
                }, timeout=5)

                data = resp.json()

                if resp.status_code == 200:
                    price_str = data.get('price')
                    if price_str:
                        price = float(price_str)
                        now = time.time()

                        self.last_price = price
                        self.last_timestamp = now
                        self.message_count += 1

                        if not self.connected:
                            self.connected = True
                            if self.on_connected:
                                self.on_connected()

                        if self.on_price:
                            self.on_price(price, now)

            except Exception as e:
                logger.error(f"REST poll error: {e}")

            time.sleep(8)

    def get_status(self):
        return {
            'connected': self.connected,
            'symbol': self.symbol,
            'last_price': self.last_price,
            'last_timestamp': self.last_timestamp,
            'message_count': self.message_count,
            'ws_receiving': self.ws_receiving,
            'provider': 'twelvedata',
        }
