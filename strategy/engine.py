"""
Motor principal de la estrategia XAUUSD.
Implementa las fases de deteccion bajista, confirmacion alcista y ejecucion.
"""
import time
import json
import logging
from datetime import datetime, timezone
from collections import deque
from threading import Lock

from strategy.indicators import RSICalculator, GapDetector, LiquiditySweepDetector
from strategy.risk_manager import RiskManager

logger = logging.getLogger('strategy')


class PhaseState:
    IDLE = 'IDLE'
    BEARISH_DETECTION = 'BEARISH_DETECTION'
    BULLISH_CONFIRMATION = 'BULLISH_CONFIRMATION'
    READY_TO_BUY = 'READY_TO_BUY'
    IN_TRADE = 'IN_TRADE'


class StrategyEngine:
    """
    Motor de la estrategia de trading XAUUSD.

    Fases:
    1. IDLE: Esperando condiciones iniciales
    2. BEARISH_DETECTION: Detectando movimiento bajista controlado
    3. BULLISH_CONFIRMATION: Confirmando subida minima
    4. READY_TO_BUY: Precio en zona de compra, esperando confirmacion temporal
    5. IN_TRADE: Trade activo, monitoreando SL/TP
    """

    def __init__(self, params, on_signal=None, on_log=None):
        self.params = params
        self.on_signal = on_signal  # Callback para señales de trading
        self.on_log = on_log        # Callback para logs

        # Estado
        self.phase = PhaseState.IDLE
        self.lock = Lock()

        # Datos de fase bajista
        self.bearish_start_time = None
        self.bearish_start_price = None
        self.phase_minimum = None
        self.phase_minimum_time = None
        self.bearish_range = 0.0

        # Datos de fase alcista
        self.bullish_start_time = None
        self.rise_from_minimum = 0.0
        self.buy_zone_entry_time = None

        # Trade activo
        self.active_trade = None

        # Indicadores
        self.rsi = RSICalculator(period=params.get('rsi_period', 14))
        self.gap_detector = GapDetector(min_gap_size=params.get('gap_min_size', 1.0))
        self.liquidity_detector = LiquiditySweepDetector(
            lookback=params.get('liquidity_lookback', 50)
        )
        self.risk_manager = RiskManager(params)

        # Precio actual y historial
        self.current_price = None
        self.price_history = deque(maxlen=1000)
        self.candle_history = deque(maxlen=100)

        # Contadores
        self.trades_today = 0
        self.last_trade_date = None

        # RSI actual
        self.current_rsi = None

    def update_params(self, params):
        """Actualiza parametros en tiempo real sin reiniciar el motor."""
        with self.lock:
            self.params = params
            self.rsi = RSICalculator(period=params.get('rsi_period', 14))
            self.gap_detector = GapDetector(min_gap_size=params.get('gap_min_size', 1.0))
            self.liquidity_detector = LiquiditySweepDetector(
                lookback=params.get('liquidity_lookback', 50)
            )
            self.risk_manager.update_params(params)
            self._log("Parametros actualizados en tiempo real.")

    def on_price(self, price, timestamp=None):
        """
        Procesa un nuevo tick de precio.
        Punto de entrada principal para cada actualizacion de precio.
        """
        if not self.params.get('trading_enabled', False):
            self.current_price = price
            return

        with self.lock:
            self.current_price = price
            ts = timestamp or time.time()
            self.price_history.append({'price': price, 'time': ts})

            # Actualizar RSI
            self.current_rsi = self.rsi.update(price)

            # Resetear contador diario
            today = datetime.now(timezone.utc).date()
            if self.last_trade_date != today:
                self.trades_today = 0
                self.last_trade_date = today

            # Verificar limite de trades diarios
            max_trades = self.params.get('max_trades_day', 5)
            if self.trades_today >= max_trades:
                return

            # Maquina de estados
            if self.phase == PhaseState.IDLE:
                self._phase_idle(price, ts)
            elif self.phase == PhaseState.BEARISH_DETECTION:
                self._phase_bearish(price, ts)
            elif self.phase == PhaseState.BULLISH_CONFIRMATION:
                self._phase_bullish(price, ts)
            elif self.phase == PhaseState.READY_TO_BUY:
                self._phase_ready_to_buy(price, ts)
            elif self.phase == PhaseState.IN_TRADE:
                self._phase_in_trade(price, ts)

    def on_candle(self, candle):
        """Procesa una nueva vela completada."""
        self.candle_history.append(candle)
        self.gap_detector.check(candle.get('open', 0), candle.get('close', 0))
        self.liquidity_detector.update(
            candle.get('high', 0),
            candle.get('low', 0),
            candle.get('close', 0),
        )

    def _phase_idle(self, price, ts):
        """Fase IDLE: Busca inicio de movimiento bajista."""
        # Empezar a monitorear si el precio comienza a bajar
        if len(self.price_history) >= 2:
            prev = self.price_history[-2]['price']
            if price < prev:
                self.bearish_start_time = ts
                self.bearish_start_price = price
                self.phase_minimum = price
                self.phase_minimum_time = ts
                self.phase = PhaseState.BEARISH_DETECTION
                self._log(f"Fase BAJISTA iniciada @ {price:.2f}")

    def _phase_bearish(self, price, ts):
        """Fase 1: Detectar movimiento bajista controlado."""
        time_window = self.params.get('bearish_time_window', 300)
        min_drop = self.params.get('bearish_min_drop_points', 2.0)

        # Actualizar minimo
        if price < self.phase_minimum:
            self.phase_minimum = price
            self.phase_minimum_time = ts

        # Calcular rango y tiempo transcurrido
        elapsed = ts - self.bearish_start_time
        self.bearish_range = self.bearish_start_price - self.phase_minimum

        # Verificar si el tiempo de bajada ha terminado
        if elapsed >= time_window:
            if self.bearish_range >= min_drop:
                # Verificar confirmaciones opcionales
                confirmations = self._check_bearish_confirmations()
                if confirmations:
                    self.phase = PhaseState.BULLISH_CONFIRMATION
                    self.bullish_start_time = ts
                    self._log(
                        f"Bajada CONFIRMADA: rango={self.bearish_range:.2f}, "
                        f"min={self.phase_minimum:.2f}, confirmaciones={confirmations}"
                    )
                else:
                    self._reset("Confirmaciones bajistas no cumplidas")
            else:
                self._reset(f"Bajada insuficiente: {self.bearish_range:.2f} < {min_drop}")

    def _phase_bullish(self, price, ts):
        """Fase 2: Confirmar subida minima post-bajada."""
        min_rise = self.params.get('min_rise_points', 3.0)
        buy_zone_lower = self.params.get('buy_zone_lower', 3.0)
        buy_zone_upper = self.params.get('buy_zone_upper', 5.0)

        self.rise_from_minimum = price - self.phase_minimum

        if self.rise_from_minimum >= min_rise:
            # Verificar si esta en la zona de compra
            if buy_zone_lower <= self.rise_from_minimum <= buy_zone_upper:
                if self.buy_zone_entry_time is None:
                    self.buy_zone_entry_time = ts
                    self._log(f"Precio en ZONA DE COMPRA @ {price:.2f} (subida: {self.rise_from_minimum:.2f})")

                self.phase = PhaseState.READY_TO_BUY
            elif self.rise_from_minimum > buy_zone_upper:
                self._reset(f"Precio supero zona de compra: {self.rise_from_minimum:.2f} > {buy_zone_upper}")
        elif price < self.phase_minimum:
            # El precio hizo un nuevo minimo, actualizar
            self.phase_minimum = price
            self.phase_minimum_time = ts
            self._log(f"Nuevo minimo durante confirmacion: {price:.2f}")

    def _phase_ready_to_buy(self, price, ts):
        """Fase: Precio en zona de compra, esperando tiempo de confirmacion."""
        min_rise = self.params.get('min_rise_points', 3.0)
        buy_zone_lower = self.params.get('buy_zone_lower', 3.0)
        buy_zone_upper = self.params.get('buy_zone_upper', 5.0)
        confirm_time = self.params.get('confirmation_time', 10)

        self.rise_from_minimum = price - self.phase_minimum

        # Verificar que sigue en zona de compra
        if buy_zone_lower <= self.rise_from_minimum <= buy_zone_upper:
            if self.rise_from_minimum >= min_rise:
                # Verificar tiempo de permanencia
                if self.buy_zone_entry_time and (ts - self.buy_zone_entry_time) >= confirm_time:
                    self._execute_buy_signal(price, ts)
                    return
        else:
            # Salio de la zona de compra
            if self.rise_from_minimum < buy_zone_lower:
                self.buy_zone_entry_time = None
                self.phase = PhaseState.BULLISH_CONFIRMATION
                self._log(f"Salio de zona de compra por abajo: {self.rise_from_minimum:.2f}")
            elif self.rise_from_minimum > buy_zone_upper:
                self._reset(f"Precio supero zona de compra: {self.rise_from_minimum:.2f}")

    def _phase_in_trade(self, price, ts):
        """Fase: Trade activo, monitorear SL/TP."""
        if self.active_trade is None:
            self.phase = PhaseState.IDLE
            return

        trade = self.active_trade

        # Verificar Stop Loss
        if price <= trade['sl_price']:
            self._close_trade('SL', price, ts)
            return

        # Verificar Take Profits
        if trade.get('tp3_price') and price >= trade['tp3_price']:
            self._close_trade('TP3', price, ts)
            return

        # Cierres parciales
        if self.params.get('partial_close_enabled', False):
            if not trade.get('tp1_hit') and trade.get('tp1_price') and price >= trade['tp1_price']:
                trade['tp1_hit'] = True
                self._signal('PARTIAL_CLOSE', {
                    'level': 'TP1',
                    'price': price,
                    'percentage': self.params.get('partial_close_pct_tp1', 50),
                    'ticket': trade.get('mt5_ticket'),
                })
                self._log(f"TP1 alcanzado @ {price:.2f} - Cierre parcial")

            if not trade.get('tp2_hit') and trade.get('tp2_price') and price >= trade['tp2_price']:
                trade['tp2_hit'] = True
                self._signal('PARTIAL_CLOSE', {
                    'level': 'TP2',
                    'price': price,
                    'percentage': self.params.get('partial_close_pct_tp2', 30),
                    'ticket': trade.get('mt5_ticket'),
                })
                self._log(f"TP2 alcanzado @ {price:.2f} - Cierre parcial")
        else:
            # Sin cierres parciales, cerrar en TP1
            if trade.get('tp1_price') and price >= trade['tp1_price']:
                self._close_trade('TP1', price, ts)
                return

    def _check_bearish_confirmations(self):
        """Verifica confirmaciones opcionales para la fase bajista."""
        confirmations = []

        # RSI
        if self.params.get('rsi_enabled', False):
            if self.current_rsi is not None:
                oversold = self.params.get('rsi_oversold', 30)
                if self.current_rsi <= oversold:
                    confirmations.append(f'RSI={self.current_rsi}')
                else:
                    self._log(f"RSI no confirma: {self.current_rsi} > {oversold}")
                    return None
            else:
                self._log("RSI no disponible aun")
                return None

        # Gap
        if self.params.get('gap_detection_enabled', False):
            if self.gap_detector.last_gap and self.gap_detector.last_gap['direction'] == 'DOWN':
                confirmations.append(f"GAP={self.gap_detector.last_gap['size']}")
            else:
                self._log("Gap bajista no detectado")
                return None

        # Barrido de liquidez
        if self.params.get('liquidity_sweep_enabled', False):
            if (self.liquidity_detector.last_sweep and
                    self.liquidity_detector.last_sweep['type'] == 'BULLISH_SWEEP'):
                confirmations.append("LIQUIDITY_SWEEP")
            else:
                self._log("Barrido de liquidez no detectado")
                return None

        # Si no hay confirmaciones activas, siempre pasar
        if not confirmations:
            confirmations.append('NO_FILTERS')

        return confirmations

    def _execute_buy_signal(self, price, ts):
        """Genera señal de compra."""
        # Obtener vela previa para TP de cuerpo de vela
        prev_candle = self.candle_history[-1] if self.candle_history else None

        # Calcular niveles
        levels = self.risk_manager.calculate_trade_levels(
            entry_price=price,
            phase_minimum=self.phase_minimum,
            prev_candle=prev_candle,
        )

        trade_data = {
            'action': 'BUY',
            'symbol': self.params.get('symbol', 'XAUUSD'),
            'entry_price': price,
            'sl_price': levels.sl_price,
            'tp1_price': levels.tp1_price,
            'tp2_price': levels.tp2_price,
            'tp3_price': levels.tp3_price,
            'lot_size': self.params.get('lot_size', 0.01),
            'sl_points': levels.sl_points,
            'rr1': levels.risk_reward_1,
            'rr2': levels.risk_reward_2,
            'rr3': levels.risk_reward_3,
            'phase_data': {
                'bearish_range': round(self.bearish_range, 2),
                'phase_minimum': round(self.phase_minimum, 2),
                'rise_from_minimum': round(self.rise_from_minimum, 2),
                'rsi': self.current_rsi,
            },
            'tp1_hit': False,
            'tp2_hit': False,
            'timestamp': ts,
        }

        self.active_trade = trade_data
        self.phase = PhaseState.IN_TRADE
        self.trades_today += 1

        self._log(
            f"SEÑAL BUY @ {price:.2f} | SL: {levels.sl_price:.2f} | "
            f"TP1: {levels.tp1_price:.2f} | TP2: {levels.tp2_price} | TP3: {levels.tp3_price}"
        )
        self._signal('BUY', trade_data)

    def _close_trade(self, reason, price, ts):
        """Cierra el trade activo."""
        if self.active_trade:
            profit = price - self.active_trade['entry_price']
            self.active_trade['close_price'] = price
            self.active_trade['close_reason'] = reason
            self.active_trade['profit'] = round(profit, 2)

            self._log(
                f"Trade CERRADO por {reason} @ {price:.2f} | "
                f"Profit: {profit:+.2f} puntos"
            )
            self._signal('CLOSE', {
                'reason': reason,
                'price': price,
                'profit': profit,
                'ticket': self.active_trade.get('mt5_ticket'),
                'trade': self.active_trade,
            })

        self._reset(f"Trade cerrado: {reason}")

    def _reset(self, reason=""):
        """Resetea el motor al estado IDLE."""
        if reason:
            self._log(f"Reset: {reason}")

        self.phase = PhaseState.IDLE
        self.bearish_start_time = None
        self.bearish_start_price = None
        self.phase_minimum = None
        self.phase_minimum_time = None
        self.bearish_range = 0.0
        self.bullish_start_time = None
        self.rise_from_minimum = 0.0
        self.buy_zone_entry_time = None
        self.active_trade = None

    def _signal(self, signal_type, data):
        """Emite una señal de trading."""
        if self.on_signal:
            self.on_signal(signal_type, data)

    def _log(self, message):
        """Registra un evento del motor."""
        logger.info(message)
        if self.on_log:
            self.on_log(message)

    def get_status(self):
        """Retorna el estado actual del motor para la interfaz."""
        return {
            'phase': self.phase,
            'current_price': self.current_price,
            'current_rsi': self.current_rsi,
            'trading_enabled': self.params.get('trading_enabled', False),
            'bearish_range': round(self.bearish_range, 2) if self.bearish_range else 0,
            'phase_minimum': round(self.phase_minimum, 2) if self.phase_minimum else None,
            'rise_from_minimum': round(self.rise_from_minimum, 2),
            'active_trade': self.active_trade,
            'trades_today': self.trades_today,
            'price_history_size': len(self.price_history),
        }
