"""
Cliente WebSocket para FCS API.
Recibe precios en tiempo real de XAU/USD.
Usa REST polling como fallback si el WS no manda ticks.
"""
import json
import time
import logging
import threading
import websocket
import requests

logger = logging.getLogger('fcsapi_ws')

WS_URL = 'wss://ws-v4.fcsapi.com/ws'
REST_URL = 'https://api-v4.fcsapi.com/forex/latest'


class FCSAPIWebSocket:
    """
    Cliente WebSocket + REST fallback para FCS API.
    """

    def __init__(self, api_key, symbol='FX:XAUUSD'):
        self.api_key = api_key
        self.symbol = symbol
        # Symbol for REST API (without exchange prefix)
        self.rest_symbol = symbol.replace('FX:', '') if ':' in symbol else symbol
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

        logger.info(f"FCS API conectado para {self.symbol} (WS + REST fallback)")

    def disconnect(self):
        self.running = False
        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
        self.connected = False
        logger.info("FCS API desconectado")

    # ─── WebSocket ───

    def _run_ws(self):
        delay = self.reconnect_delay

        while self.running:
            try:
                url = f"{WS_URL}?access_key={self.api_key}"
                self.ws = websocket.WebSocketApp(
                    url,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close,
                )
                self.ws.run_forever(ping_interval=30, ping_timeout=10)
            except Exception as e:
                logger.error(f"FCS WS error: {e}")

            if self.running:
                logger.info(f"FCS WS reconectando en {delay}s...")
                time.sleep(delay)
                delay = min(delay * 2, self.max_reconnect_delay)

    def _on_open(self, ws):
        logger.info("FCS WebSocket conectado")
        self.connected = True
        self.reconnect_delay = 5

        # Suscribirse al simbolo
        subscribe_msg = json.dumps({
            "action": "join",
            "symbol": self.symbol,
            "timeframe": "1",
        })
        ws.send(subscribe_msg)
        logger.info(f"FCS suscrito a {self.symbol}")

        if self.on_connected:
            self.on_connected()

    def _on_message(self, ws, message):
        try:
            data = json.loads(message)
            msg_type = data.get('type', '')

            if msg_type == 'price':
                prices = data.get('prices', {})
                price = float(prices.get('c', 0))
                timestamp = float(prices.get('t', time.time()))

                if price > 0:
                    self.last_price = price
                    self.last_timestamp = timestamp
                    self.message_count += 1
                    self._last_ws_tick_time = time.time()
                    self.ws_receiving = True

                    if self.on_price:
                        self.on_price(price, timestamp)

            elif msg_type == 'error':
                error_msg = data.get('message', 'Unknown error')
                logger.error(f"FCS error: {error_msg}")

            elif msg_type == 'connected':
                logger.info(f"FCS connection confirmed: {data}")

            else:
                logger.debug(f"FCS mensaje: {data}")

        except json.JSONDecodeError:
            logger.error(f"FCS mensaje no JSON: {message}")
        except Exception as e:
            logger.error(f"Error procesando mensaje FCS: {e}")

    def _on_error(self, ws, error):
        logger.error(f"FCS WS error: {error}")
        self.connected = False
        self.ws_receiving = False
        if self.on_error:
            self.on_error(str(error))

    def _on_close(self, ws, close_status_code, close_msg):
        logger.info(f"FCS WS cerrado: {close_status_code} - {close_msg}")
        self.connected = False
        self.ws_receiving = False
        if self.on_disconnected:
            self.on_disconnected()

    # ─── REST Polling Fallback ───

    def _run_poll(self):
        """Polling REST cada 10s como fallback."""
        logger.info("FCS REST polling iniciado (cada 10s)")
        time.sleep(5)  # Espera inicial para dar chance al WS

        while self.running:
            # Solo hacer REST si el WS no esta mandando datos
            if self.ws_receiving and (time.time() - self._last_ws_tick_time) < 15:
                time.sleep(10)
                continue

            try:
                resp = requests.get(REST_URL, params={
                    'symbol': self.rest_symbol,
                    'access_key': self.api_key,
                }, timeout=5)

                if resp.status_code == 200:
                    data = resp.json()
                    response_data = data.get('response', [])

                    if response_data and len(response_data) > 0:
                        item = response_data[0]
                        price = float(item.get('c', 0) or item.get('price', 0))
                        now = time.time()

                        if price > 0:
                            self.last_price = price
                            self.last_timestamp = now
                            self.message_count += 1

                            if not self.connected:
                                self.connected = True
                                if self.on_connected:
                                    self.on_connected()

                            if self.on_price:
                                self.on_price(price, now)
                else:
                    logger.warning(f"FCS REST status {resp.status_code}: {resp.text[:200]}")

            except Exception as e:
                logger.error(f"FCS REST poll error: {e}")

            time.sleep(10)

    def get_status(self):
        return {
            'connected': self.connected,
            'symbol': self.symbol,
            'last_price': self.last_price,
            'last_timestamp': self.last_timestamp,
            'message_count': self.message_count,
            'ws_receiving': self.ws_receiving,
            'provider': 'fcsapi',
        }
