"""
Gestion de riesgo: Stop Loss y Take Profit.
Soporta multiples modalidades de SL/TP configurables.
"""
from dataclasses import dataclass


@dataclass
class TradeLevels:
    """Niveles calculados para una operacion."""
    entry_price: float
    sl_price: float
    tp1_price: float
    tp2_price: float = None
    tp3_price: float = None
    sl_points: float = 0.0
    risk_reward_1: float = 0.0
    risk_reward_2: float = 0.0
    risk_reward_3: float = 0.0


class RiskManager:
    """Calcula niveles de SL y TP segun la configuracion."""

    def __init__(self, params):
        self.params = params

    def update_params(self, params):
        self.params = params

    def calculate_stop_loss(self, entry_price, phase_minimum):
        """
        Calcula el Stop Loss segun el tipo configurado.

        Args:
            entry_price: Precio de entrada
            phase_minimum: Minimo detectado durante la fase bajista
        """
        sl_type = self.params.get('sl_type', 'exact')
        sl_min = self.params.get('sl_min', 1.0)
        sl_max = self.params.get('sl_max', 10.0)
        sl_margin = self.params.get('sl_margin', 1.0)

        if sl_type == 'exact':
            sl_price = phase_minimum
        elif sl_type == 'margin':
            sl_price = phase_minimum - sl_margin
        else:  # range
            sl_price = phase_minimum - sl_margin

        # Aplicar limites min/max
        sl_distance = entry_price - sl_price
        if sl_distance < sl_min:
            sl_price = entry_price - sl_min
        elif sl_distance > sl_max:
            sl_price = entry_price - sl_max

        return round(sl_price, 2)

    def calculate_take_profits(self, entry_price, sl_price, prev_candle=None):
        """
        Calcula los Take Profits segun el tipo configurado.

        Args:
            entry_price: Precio de entrada
            sl_price: Precio del Stop Loss
            prev_candle: Dict con datos de la vela previa {open, high, low, close}
        """
        tp_type = self.params.get('tp_type', 'rr')
        risk = entry_price - sl_price  # distancia del riesgo en puntos

        tp1 = tp2 = tp3 = None

        if tp_type == 'rr' or tp_type == 'mixed':
            # TP basado en ratio riesgo:beneficio
            tp1_rr = self.params.get('tp1_rr', 1.0)
            tp2_rr = self.params.get('tp2_rr', 2.0)
            tp3_rr = self.params.get('tp3_rr', 3.0)

            tp1 = round(entry_price + (risk * tp1_rr), 2)
            tp2 = round(entry_price + (risk * tp2_rr), 2)
            tp3 = round(entry_price + (risk * tp3_rr), 2)

        if tp_type == 'candle_body' or (
            tp_type == 'mixed' and self.params.get('candle_body_tp_enabled', False)
        ):
            # TP basado en el maximo del cuerpo de la vela previa
            if prev_candle:
                candle_body_max = max(prev_candle.get('open', 0), prev_candle.get('close', 0))
                if candle_body_max > entry_price:
                    if tp_type == 'candle_body':
                        tp1 = round(candle_body_max, 2)
                    elif tp_type == 'mixed':
                        # En modo mixto, usar el cuerpo de vela como TP1 si es mas conservador
                        if tp1 is None or candle_body_max < tp1:
                            tp1 = round(candle_body_max, 2)

        return tp1, tp2, tp3

    def calculate_trade_levels(self, entry_price, phase_minimum, prev_candle=None):
        """Calcula todos los niveles de una operacion."""
        sl_price = self.calculate_stop_loss(entry_price, phase_minimum)
        tp1, tp2, tp3 = self.calculate_take_profits(entry_price, sl_price, prev_candle)

        risk = entry_price - sl_price

        levels = TradeLevels(
            entry_price=entry_price,
            sl_price=sl_price,
            tp1_price=tp1,
            tp2_price=tp2,
            tp3_price=tp3,
            sl_points=round(risk, 2),
            risk_reward_1=round((tp1 - entry_price) / risk, 2) if tp1 and risk > 0 else 0,
            risk_reward_2=round((tp2 - entry_price) / risk, 2) if tp2 and risk > 0 else 0,
            risk_reward_3=round((tp3 - entry_price) / risk, 2) if tp3 and risk > 0 else 0,
        )

        return levels

    def check_partial_close(self, current_price, trade):
        """
        Verifica si se debe hacer cierre parcial.
        Retorna lista de acciones a ejecutar.
        """
        if not self.params.get('partial_close_enabled', False):
            return []

        actions = []

        if trade.get('tp1_hit') is False and current_price >= trade.get('tp1_price', float('inf')):
            pct = self.params.get('partial_close_pct_tp1', 50)
            actions.append({
                'action': 'partial_close',
                'level': 'TP1',
                'percentage': pct,
                'price': current_price,
            })

        if trade.get('tp2_hit') is False and current_price >= trade.get('tp2_price', float('inf')):
            pct = self.params.get('partial_close_pct_tp2', 30)
            actions.append({
                'action': 'partial_close',
                'level': 'TP2',
                'percentage': pct,
                'price': current_price,
            })

        return actions
