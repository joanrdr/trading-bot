"""
Indicadores tecnicos para la estrategia XAUUSD.
RSI, deteccion de Gap, barrido de liquidez.
"""
import numpy as np
from collections import deque


class RSICalculator:
    """Calcula el RSI (Relative Strength Index) en tiempo real."""

    def __init__(self, period=14):
        self.period = period
        self.prices = deque(maxlen=period + 1)
        self.avg_gain = 0.0
        self.avg_loss = 0.0
        self._initialized = False

    def update(self, price):
        """Agrega un nuevo precio y recalcula el RSI."""
        self.prices.append(price)

        if len(self.prices) < self.period + 1:
            return None

        if not self._initialized:
            # Calculo inicial con SMA
            changes = [self.prices[i] - self.prices[i - 1] for i in range(1, len(self.prices))]
            gains = [c if c > 0 else 0 for c in changes]
            losses = [abs(c) if c < 0 else 0 for c in changes]
            self.avg_gain = sum(gains) / self.period
            self.avg_loss = sum(losses) / self.period
            self._initialized = True
        else:
            # Calculo con EMA (Wilder's smoothing)
            change = self.prices[-1] - self.prices[-2]
            gain = change if change > 0 else 0
            loss = abs(change) if change < 0 else 0
            self.avg_gain = (self.avg_gain * (self.period - 1) + gain) / self.period
            self.avg_loss = (self.avg_loss * (self.period - 1) + loss) / self.period

        if self.avg_loss == 0:
            return 100.0
        rs = self.avg_gain / self.avg_loss
        rsi = 100 - (100 / (1 + rs))
        return round(rsi, 2)

    def reset(self):
        self.prices.clear()
        self.avg_gain = 0.0
        self.avg_loss = 0.0
        self._initialized = False


class GapDetector:
    """Detecta gaps en el precio (saltos significativos entre velas)."""

    def __init__(self, min_gap_size=1.0):
        self.min_gap_size = min_gap_size
        self.last_close = None
        self.last_gap = None

    def check(self, open_price, close_price=None):
        """
        Verifica si hay un gap entre el cierre anterior y la apertura actual.
        Retorna dict con info del gap o None.
        """
        if self.last_close is None:
            if close_price is not None:
                self.last_close = close_price
            return None

        gap = open_price - self.last_close
        gap_abs = abs(gap)

        if close_price is not None:
            self.last_close = close_price

        if gap_abs >= self.min_gap_size:
            self.last_gap = {
                'direction': 'UP' if gap > 0 else 'DOWN',
                'size': round(gap_abs, 4),
                'from_price': self.last_close,
                'to_price': open_price,
            }
            return self.last_gap

        return None

    def update_close(self, close_price):
        self.last_close = close_price


class LiquiditySweepDetector:
    """
    Detecta barridos de liquidez: el precio rompe brevemente un nivel
    de soporte/resistencia clave y luego revierte.
    """

    def __init__(self, lookback=50):
        self.lookback = lookback
        self.highs = deque(maxlen=lookback)
        self.lows = deque(maxlen=lookback)
        self.last_sweep = None

    def update(self, high, low, close):
        """Actualiza con datos de vela y verifica barrido."""
        sweep = None

        if len(self.lows) >= 3:
            # Buscar barrido bajista: el low actual rompe el minimo previo
            # pero el cierre vuelve por encima
            prev_min = min(list(self.lows)[-self.lookback:])
            if low < prev_min and close > prev_min:
                sweep = {
                    'type': 'BULLISH_SWEEP',
                    'level': prev_min,
                    'sweep_low': low,
                    'close': close,
                    'depth': round(prev_min - low, 4),
                }

        if len(self.highs) >= 3:
            # Buscar barrido alcista
            prev_max = max(list(self.highs)[-self.lookback:])
            if high > prev_max and close < prev_max:
                sweep = {
                    'type': 'BEARISH_SWEEP',
                    'level': prev_max,
                    'sweep_high': high,
                    'close': close,
                    'depth': round(high - prev_max, 4),
                }

        self.highs.append(high)
        self.lows.append(low)

        if sweep:
            self.last_sweep = sweep

        return sweep
