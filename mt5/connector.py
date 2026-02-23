"""
Conector MetaTrader 5.
Ejecuta ordenes de compra/venta y gestiona posiciones.

En Windows con MetaTrader5 instalado: modo REAL (ejecuta ordenes reales).
En macOS/Linux sin MetaTrader5: modo SIMULADO (solo logs, sin ejecucion).
"""
import logging
import platform
from datetime import datetime, timezone

logger = logging.getLogger('mt5')

# Intentar importar MT5 (solo disponible en Windows con MT5 instalado)
MT5_AVAILABLE = False
try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
    logger.info("MetaTrader5 disponible - modo REAL activado")
except ImportError:
    logger.info(
        f"MetaTrader5 no instalado (OS: {platform.system()}). "
        "En Windows instala: pip install MetaTrader5"
    )


class MT5Connector:
    """
    Conector para MetaTrader 5.

    Modo REAL: Cuando MetaTrader5 esta instalado (Windows).
               Ejecuta ordenes reales en el broker.
    Modo SIMULADO: Cuando MetaTrader5 no esta disponible (macOS/Linux).
                   Solo loguea operaciones sin ejecutar nada.
    """

    def __init__(self, config=None):
        self.config = config or {}
        self.connected = False
        self.simulation_mode = not MT5_AVAILABLE
        self._sim_ticket_counter = 1000

    def connect(self):
        """Conecta con MetaTrader 5."""
        if self.simulation_mode:
            self.connected = True
            logger.info("MT5 SIMULACION activa (instalar MetaTrader5 en Windows para modo real)")
            return True

        path = self.config.get('MT5_PATH', '')
        login = self.config.get('MT5_LOGIN', 0)
        password = self.config.get('MT5_PASSWORD', '')
        server = self.config.get('MT5_SERVER', '')

        if not mt5.initialize(path=path if path else None):
            logger.error(f"MT5 initialize() fallo: {mt5.last_error()}")
            return False

        if login and password and server:
            authorized = mt5.login(login=int(login), password=password, server=server)
            if not authorized:
                logger.error(f"MT5 login() fallo: {mt5.last_error()}")
                mt5.shutdown()
                return False

        self.connected = True
        info = mt5.account_info()
        logger.info(f"MT5 REAL conectado: cuenta={info.login} servidor={info.server} balance={info.balance}")
        return True

    def disconnect(self):
        """Desconecta de MetaTrader 5."""
        if not self.simulation_mode and MT5_AVAILABLE:
            mt5.shutdown()
        self.connected = False
        logger.info("MT5 desconectado")

    def send_buy_order(self, symbol, lot_size, sl, tp, comment="BOT_XAUUSD"):
        """
        Envia una orden de compra a mercado.

        Returns:
            dict con ticket y resultado, o None si falla.
        """
        if self.simulation_mode:
            self._sim_ticket_counter += 1
            ticket = self._sim_ticket_counter
            logger.info(
                f"[SIM] BUY {symbol} {lot_size} lots | SL: {sl} | TP: {tp} | Ticket: {ticket}"
            )
            return {
                'ticket': ticket,
                'success': True,
                'price': 0,  # En simulacion no tenemos precio real de MT5
                'comment': comment,
            }

        # Orden real MT5
        symbol_info = mt5.symbol_info(symbol)
        if symbol_info is None:
            logger.error(f"Simbolo {symbol} no encontrado")
            return None

        if not symbol_info.visible:
            if not mt5.symbol_select(symbol, True):
                logger.error(f"No se pudo seleccionar {symbol}")
                return None

        price = mt5.symbol_info_tick(symbol).ask

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": lot_size,
            "type": mt5.ORDER_TYPE_BUY,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 20,
            "magic": 123456,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"Orden rechazada: {result.retcode} - {result.comment}")
            return None

        logger.info(f"BUY ejecutado: ticket={result.order}, precio={result.price}")
        return {
            'ticket': result.order,
            'success': True,
            'price': result.price,
            'comment': comment,
        }

    def close_position(self, ticket, symbol, lot_size, comment="CLOSE_BOT"):
        """Cierra una posicion por ticket."""
        if self.simulation_mode:
            logger.info(f"[SIM] Cierre posicion ticket={ticket}")
            return {'success': True, 'ticket': ticket}

        price = mt5.symbol_info_tick(symbol).bid

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": lot_size,
            "type": mt5.ORDER_TYPE_SELL,
            "position": ticket,
            "price": price,
            "deviation": 20,
            "magic": 123456,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            logger.error(f"Cierre rechazado: {result.retcode} - {result.comment}")
            return None

        logger.info(f"Posicion cerrada: ticket={ticket}, precio={result.price}")
        return {'success': True, 'ticket': ticket, 'price': result.price}

    def partial_close(self, ticket, symbol, lot_size, percentage, comment="PARTIAL_CLOSE"):
        """Cierre parcial de una posicion."""
        close_lots = round(lot_size * (percentage / 100), 2)
        if close_lots < 0.01:
            close_lots = 0.01

        return self.close_position(ticket, symbol, close_lots, comment)

    def get_account_info(self):
        """Obtiene informacion de la cuenta."""
        if self.simulation_mode:
            return {
                'login': 0,
                'balance': 0,
                'equity': 0,
                'profit': 0,
                'margin': 0,
                'free_margin': 0,
                'server': 'Sin conexion MT5',
                'simulation': True,
            }

        info = mt5.account_info()
        if info is None:
            return None

        return {
            'login': info.login,
            'balance': info.balance,
            'equity': info.equity,
            'profit': info.profit,
            'margin': info.margin,
            'free_margin': info.margin_free,
            'server': info.server,
            'simulation': False,
        }

    def get_open_positions(self, symbol=None):
        """Obtiene posiciones abiertas."""
        if self.simulation_mode:
            return []

        if symbol:
            positions = mt5.positions_get(symbol=symbol)
        else:
            positions = mt5.positions_get()

        if positions is None:
            return []

        return [
            {
                'ticket': p.ticket,
                'symbol': p.symbol,
                'type': 'BUY' if p.type == 0 else 'SELL',
                'volume': p.volume,
                'price_open': p.price_open,
                'sl': p.sl,
                'tp': p.tp,
                'profit': p.profit,
                'comment': p.comment,
            }
            for p in positions
        ]

    def get_status(self):
        """Retorna el estado del conector MT5."""
        return {
            'connected': self.connected,
            'simulation_mode': self.simulation_mode,
            'account': self.get_account_info() if self.connected else None,
        }
