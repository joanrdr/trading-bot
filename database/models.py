from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import json

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class StrategyConfig(db.Model):
    __tablename__ = 'strategy_config'

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False, index=True)
    value = db.Column(db.Text, nullable=False)
    value_type = db.Column(db.String(20), nullable=False, default='str')
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def get_value(self):
        if self.value_type == 'int':
            return int(self.value)
        elif self.value_type == 'float':
            return float(self.value)
        elif self.value_type == 'bool':
            return self.value.lower() in ('true', '1', 'yes')
        elif self.value_type == 'json':
            return json.loads(self.value)
        return self.value

    @staticmethod
    def set_param(key, value):
        config = StrategyConfig.query.filter_by(key=key).first()
        if config is None:
            config = StrategyConfig(key=key)
            db.session.add(config)

        if isinstance(value, bool):
            config.value = str(value)
            config.value_type = 'bool'
        elif isinstance(value, int):
            config.value = str(value)
            config.value_type = 'int'
        elif isinstance(value, float):
            config.value = str(value)
            config.value_type = 'float'
        elif isinstance(value, (dict, list)):
            config.value = json.dumps(value)
            config.value_type = 'json'
        else:
            config.value = str(value)
            config.value_type = 'str'

        config.updated_at = datetime.now(timezone.utc)
        db.session.commit()
        return config

    @staticmethod
    def get_param(key, default=None):
        config = StrategyConfig.query.filter_by(key=key).first()
        if config is None:
            return default
        return config.get_value()

    @staticmethod
    def get_all_params():
        configs = StrategyConfig.query.all()
        return {c.key: c.get_value() for c in configs}


class TradeHistory(db.Model):
    __tablename__ = 'trade_history'

    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(20), nullable=False, default='XAUUSD')
    direction = db.Column(db.String(10), nullable=False)  # BUY / SELL
    entry_price = db.Column(db.Float, nullable=False)
    sl_price = db.Column(db.Float)
    tp1_price = db.Column(db.Float)
    tp2_price = db.Column(db.Float)
    tp3_price = db.Column(db.Float)
    lot_size = db.Column(db.Float, nullable=False)
    mt5_ticket = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default='OPEN')  # OPEN / CLOSED / CANCELLED
    profit = db.Column(db.Float, default=0.0)
    close_price = db.Column(db.Float)
    close_reason = db.Column(db.String(50))  # TP1 / TP2 / TP3 / SL / MANUAL
    phase_data = db.Column(db.Text)  # JSON con datos de la fase de deteccion
    opened_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    closed_at = db.Column(db.DateTime)

    def to_dict(self):
        return {
            'id': self.id,
            'symbol': self.symbol,
            'direction': self.direction,
            'entry_price': self.entry_price,
            'sl_price': self.sl_price,
            'tp1_price': self.tp1_price,
            'tp2_price': self.tp2_price,
            'tp3_price': self.tp3_price,
            'lot_size': self.lot_size,
            'mt5_ticket': self.mt5_ticket,
            'status': self.status,
            'profit': self.profit,
            'close_price': self.close_price,
            'close_reason': self.close_reason,
            'opened_at': self.opened_at.isoformat() if self.opened_at else None,
            'closed_at': self.closed_at.isoformat() if self.closed_at else None,
        }


class PriceCandle(db.Model):
    __tablename__ = 'price_candles'

    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(20), nullable=False, index=True)
    timestamp = db.Column(db.DateTime, nullable=False, index=True)
    open = db.Column(db.Float, nullable=False)
    high = db.Column(db.Float, nullable=False)
    low = db.Column(db.Float, nullable=False)
    close = db.Column(db.Float, nullable=False)
    timeframe = db.Column(db.String(10), default='1m')  # 1m, 5m, 15m, etc.


class BotLog(db.Model):
    __tablename__ = 'bot_logs'

    id = db.Column(db.Integer, primary_key=True)
    level = db.Column(db.String(10), nullable=False, default='INFO')
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    @staticmethod
    def log(message, level='INFO'):
        entry = BotLog(message=message, level=level)
        db.session.add(entry)
        db.session.commit()
        return entry
