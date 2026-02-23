"""
Trading Bot XAUUSD - Aplicacion principal Flask.
Dashboard de configuracion y monitoreo en tiempo real.
"""
import json
import logging
from datetime import datetime, timezone

from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_login import login_required, current_user
from flask_socketio import SocketIO, emit

from config import Config, DEFAULT_STRATEGY_PARAMS
from database.models import db, StrategyConfig, TradeHistory, BotLog, PriceCandle
from database.init_db import init_database
from auth.auth import auth_bp, init_auth
from strategy.engine import StrategyEngine
from websocket_client.twelvedata_ws import TwelveDataWebSocket
from websocket_client.fcsapi_ws import FCSAPIWebSocket
from websocket_client.proxy_smart import SmartProxy
from mt5.connector import MT5Connector

# ─── Logging ───
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
)
logger = logging.getLogger('app')

# ─── Flask App ───
app = Flask(__name__)
app.config.from_object(Config)

# ─── Extensions ───
db.init_app(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')
init_auth(app)
app.register_blueprint(auth_bp)

# ─── Componentes globales ───
ws_client = None          # Proveedor activo (TwelveData o FCS API)
active_provider = None    # 'twelvedata' | 'fcsapi'
mt5_connector = None
strategy_engine = None


def get_strategy_params():
    """Obtiene los parametros actuales de la estrategia desde la DB."""
    with app.app_context():
        params = StrategyConfig.get_all_params()
        # Merge con defaults para asegurar que todos los keys existen
        merged = dict(DEFAULT_STRATEGY_PARAMS)
        merged.update(params)
        return merged


def on_trading_signal(signal_type, data):
    """Callback cuando el motor de estrategia genera una señal."""
    logger.info(f"SIGNAL: {signal_type} - {data}")

    with app.app_context():
        if signal_type == 'BUY':
            # Ejecutar orden en MT5
            if mt5_connector and mt5_connector.connected:
                result = mt5_connector.send_buy_order(
                    symbol=data.get('symbol', 'XAUUSD'),
                    lot_size=data.get('lot_size', 0.01),
                    sl=data.get('sl_price', 0),
                    tp=data.get('tp1_price', 0),
                    comment="XAUUSD_BOT",
                )
                if result:
                    data['mt5_ticket'] = result.get('ticket')
                    if strategy_engine and strategy_engine.active_trade:
                        strategy_engine.active_trade['mt5_ticket'] = result.get('ticket')

            # Guardar en historial
            trade = TradeHistory(
                symbol=data.get('symbol', 'XAUUSD'),
                direction='BUY',
                entry_price=data['entry_price'],
                sl_price=data['sl_price'],
                tp1_price=data.get('tp1_price'),
                tp2_price=data.get('tp2_price'),
                tp3_price=data.get('tp3_price'),
                lot_size=data.get('lot_size', 0.01),
                mt5_ticket=data.get('mt5_ticket'),
                status='OPEN',
                phase_data=json.dumps(data.get('phase_data', {})),
            )
            db.session.add(trade)
            db.session.commit()
            BotLog.log(f"BUY ejecutado @ {data['entry_price']:.2f}", 'TRADE')

        elif signal_type == 'CLOSE':
            ticket = data.get('ticket')
            trade_data = data.get('trade', {})

            # Cerrar en MT5
            if mt5_connector and mt5_connector.connected and ticket:
                mt5_connector.close_position(
                    ticket=ticket,
                    symbol=trade_data.get('symbol', 'XAUUSD'),
                    lot_size=trade_data.get('lot_size', 0.01),
                )

            # Actualizar historial
            trade = TradeHistory.query.filter_by(mt5_ticket=ticket, status='OPEN').first()
            if trade:
                trade.status = 'CLOSED'
                trade.close_price = data.get('price')
                trade.close_reason = data.get('reason')
                trade.profit = data.get('profit', 0)
                trade.closed_at = datetime.now(timezone.utc)
                db.session.commit()

            BotLog.log(
                f"Trade cerrado ({data.get('reason')}) @ {data.get('price'):.2f} | "
                f"P/L: {data.get('profit', 0):+.2f}",
                'TRADE',
            )

        elif signal_type == 'PARTIAL_CLOSE':
            if mt5_connector and mt5_connector.connected:
                ticket = data.get('ticket')
                if ticket:
                    trade_lot = data.get('lot_size', params.get('lot_size', 0.01))
                    mt5_connector.partial_close(
                        ticket=ticket,
                        symbol=data.get('symbol', 'XAUUSD'),
                        lot_size=trade_lot,
                        percentage=data.get('percentage', 50),
                    )
            BotLog.log(
                f"Cierre parcial {data.get('level')} @ {data.get('price'):.2f}",
                'TRADE',
            )

    # Emitir evento a la interfaz web via SocketIO
    socketio.emit('trade_signal', {'type': signal_type, 'data': data})


def on_strategy_log(message):
    """Callback para logs del motor de estrategia."""
    with app.app_context():
        BotLog.log(message, 'STRATEGY')
    socketio.emit('bot_log', {'message': message, 'time': datetime.now(timezone.utc).isoformat()})


def on_price_update(price, timestamp):
    """Callback cuando llega un nuevo precio de TwelveData."""
    if strategy_engine:
        strategy_engine.on_price(price, timestamp)

    # Emitir precio a la interfaz web
    socketio.emit('price_update', {
        'price': price,
        'timestamp': timestamp,
        'status': strategy_engine.get_status() if strategy_engine else {},
    })


# ─── Inicializacion ───
def init_components():
    """Inicializa todos los componentes del bot."""
    global ws_client, mt5_connector, strategy_engine, active_provider

    params = get_strategy_params()

    # Motor de estrategia
    strategy_engine = StrategyEngine(
        params=params,
        on_signal=on_trading_signal,
        on_log=on_strategy_log,
    )
    logger.info("Motor de estrategia inicializado")

    # Conector MT5
    mt5_connector = MT5Connector(config={
        'MT5_PATH': Config.MT5_PATH,
        'MT5_LOGIN': Config.MT5_LOGIN,
        'MT5_PASSWORD': Config.MT5_PASSWORD,
        'MT5_SERVER': Config.MT5_SERVER,
    })
    mt5_connector.connect()
    logger.info("Conector MT5 inicializado")

    # Fuente de datos - prioridad: FCS API > TwelveData > Proxy Inteligente
    fcs_key = Config.FCSAPI_KEY
    td_key = Config.TWELVEDATA_API_KEY

    if fcs_key and fcs_key not in ('', 'tu_api_key_aqui'):
        ws_client = FCSAPIWebSocket(api_key=fcs_key, symbol='FX:XAUUSD')
        _wire_ws_callbacks(ws_client, 'fcsapi')
        ws_client.connect()
        active_provider = 'fcsapi'
        logger.info("FCS API conectado")
    elif td_key and td_key not in ('', 'tu_api_key_aqui'):
        ws_client = TwelveDataWebSocket(api_key=td_key, symbol='XAU/USD')
        _wire_ws_callbacks(ws_client, 'twelvedata')
        ws_client.connect()
        active_provider = 'twelvedata'
        logger.info("TwelveData conectado")
    else:
        # Proxy inteligente como default
        ws_client = SmartProxy(
            poll_interval=2,
            calibration_key=td_key if td_key else None,
        )
        _wire_ws_callbacks(ws_client, 'proxy')
        ws_client.connect()
        active_provider = 'proxy'
        logger.info("Proxy Inteligente activado")


# ─── Rutas ───

@app.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html')


@app.route('/settings')
@login_required
def settings():
    params = get_strategy_params()
    return render_template('settings.html', params=params)


@app.route('/trades')
@login_required
def trades():
    trade_list = TradeHistory.query.order_by(TradeHistory.opened_at.desc()).limit(100).all()
    return render_template('trades.html', trades=trade_list)


@app.route('/logs')
@login_required
def logs():
    log_list = BotLog.query.order_by(BotLog.created_at.desc()).limit(200).all()
    return render_template('logs.html', logs=log_list)


# ─── API Endpoints ───

@app.route('/api/params', methods=['GET'])
@login_required
def api_get_params():
    params = get_strategy_params()
    return jsonify(params)


@app.route('/api/params', methods=['POST'])
@login_required
def api_update_params():
    """Actualiza parametros de la estrategia en tiempo real."""
    data = request.json
    if not data:
        return jsonify({'error': 'No data'}), 400

    with app.app_context():
        for key, value in data.items():
            if key in DEFAULT_STRATEGY_PARAMS:
                # Convertir tipos
                default_val = DEFAULT_STRATEGY_PARAMS[key]
                if isinstance(default_val, bool):
                    value = bool(value)
                elif isinstance(default_val, int):
                    value = int(value)
                elif isinstance(default_val, float):
                    value = float(value)

                StrategyConfig.set_param(key, value)

    # Actualizar motor en tiempo real
    new_params = get_strategy_params()
    if strategy_engine:
        strategy_engine.update_params(new_params)

    BotLog.log(f"Parametros actualizados: {list(data.keys())}", 'CONFIG')
    socketio.emit('params_updated', new_params)

    return jsonify({'success': True, 'params': new_params})


@app.route('/api/toggle_trading', methods=['POST'])
@login_required
def api_toggle_trading():
    """Activa/desactiva el bot de trading."""
    params = get_strategy_params()
    new_state = not params.get('trading_enabled', False)
    StrategyConfig.set_param('trading_enabled', new_state)

    if strategy_engine:
        new_params = get_strategy_params()
        strategy_engine.update_params(new_params)

    status = 'ACTIVADO' if new_state else 'DESACTIVADO'
    BotLog.log(f"Trading {status}", 'SYSTEM')
    socketio.emit('trading_toggled', {'enabled': new_state})

    return jsonify({'success': True, 'trading_enabled': new_state})


@app.route('/api/status', methods=['GET'])
@login_required
def api_status():
    """Estado general del sistema."""
    ws_status = ws_client.get_status() if ws_client else {'connected': False}
    ws_status['active_provider'] = active_provider
    status = {
        'strategy': strategy_engine.get_status() if strategy_engine else {},
        'websocket': ws_status,
        'mt5': mt5_connector.get_status() if mt5_connector else {'connected': False},
    }
    return jsonify(status)


@app.route('/api/trades', methods=['GET'])
@login_required
def api_trades():
    """Historial de trades."""
    trade_list = TradeHistory.query.order_by(TradeHistory.opened_at.desc()).limit(50).all()
    return jsonify([t.to_dict() for t in trade_list])


@app.route('/api/logs', methods=['GET'])
@login_required
def api_logs():
    """Logs del bot."""
    log_list = BotLog.query.order_by(BotLog.created_at.desc()).limit(100).all()
    return jsonify([{
        'id': l.id,
        'level': l.level,
        'message': l.message,
        'time': l.created_at.isoformat(),
    } for l in log_list])


@app.route('/api/close_trade', methods=['POST'])
@login_required
def api_close_trade():
    """Cierre manual de trade."""
    data = request.json
    trade_id = data.get('trade_id')

    trade = TradeHistory.query.get(trade_id)
    if not trade or trade.status != 'OPEN':
        return jsonify({'error': 'Trade no encontrado o ya cerrado'}), 404

    # Cerrar en MT5
    if mt5_connector and mt5_connector.connected and trade.mt5_ticket:
        mt5_connector.close_position(
            ticket=trade.mt5_ticket,
            symbol=trade.symbol,
            lot_size=trade.lot_size,
        )

    trade.status = 'CLOSED'
    trade.close_reason = 'MANUAL'
    trade.closed_at = datetime.now(timezone.utc)
    if strategy_engine and strategy_engine.current_price:
        trade.close_price = strategy_engine.current_price
        trade.profit = trade.close_price - trade.entry_price
    db.session.commit()

    # Resetear motor
    if strategy_engine:
        strategy_engine._reset("Cierre manual")

    BotLog.log(f"Trade #{trade_id} cerrado manualmente", 'TRADE')
    return jsonify({'success': True})



def _wire_ws_callbacks(client, provider_name):
    """Conecta callbacks a un cliente WS (TwelveData o FCS)."""
    client.on_price = on_price_update
    client.on_connected = lambda: socketio.emit('ws_status', {
        'connected': True, 'provider': provider_name,
    })
    client.on_disconnected = lambda: socketio.emit('ws_status', {
        'connected': False, 'provider': provider_name,
    })


@app.route('/api/connect_ws', methods=['POST'])
@login_required
def api_connect_ws():
    """Conecta o reconecta el WebSocket de TwelveData."""
    global ws_client, active_provider
    data = request.json
    api_key = data.get('api_key', '').strip()
    symbol = data.get('symbol', 'XAU/USD').strip()

    if not api_key:
        return jsonify({'success': False, 'error': 'API key requerida'}), 400

    # Desconectar proveedor actual
    if ws_client:
        ws_client.disconnect()

    ws_client = TwelveDataWebSocket(api_key=api_key, symbol=symbol)
    _wire_ws_callbacks(ws_client, 'twelvedata')
    ws_client.connect()
    active_provider = 'twelvedata'

    BotLog.log(f"TwelveData conectado a {symbol}", 'SYSTEM')
    socketio.emit('provider_changed', {'provider': 'twelvedata'})
    return jsonify({'success': True, 'provider': 'twelvedata'})


@app.route('/api/connect_fcs', methods=['POST'])
@login_required
def api_connect_fcs():
    """Conecta o reconecta el WebSocket de FCS API."""
    global ws_client, active_provider
    data = request.json
    api_key = data.get('api_key', '').strip()
    symbol = data.get('symbol', 'FX:XAUUSD').strip()

    if not api_key:
        return jsonify({'success': False, 'error': 'API key requerida'}), 400

    # Desconectar proveedor actual
    if ws_client:
        ws_client.disconnect()

    ws_client = FCSAPIWebSocket(api_key=api_key, symbol=symbol)
    _wire_ws_callbacks(ws_client, 'fcsapi')
    ws_client.connect()
    active_provider = 'fcsapi'

    BotLog.log(f"FCS API conectado a {symbol}", 'SYSTEM')
    socketio.emit('provider_changed', {'provider': 'fcsapi'})
    return jsonify({'success': True, 'provider': 'fcsapi'})


@app.route('/api/connect_proxy', methods=['POST'])
@login_required
def api_connect_proxy():
    """Activa el Proxy Inteligente (sin API key, fuentes gratuitas)."""
    global ws_client, active_provider
    data = request.json or {}
    interval = int(data.get('interval', 2))

    # Desconectar proveedor actual
    if ws_client:
        ws_client.disconnect()

    ws_client = SmartProxy(
        poll_interval=interval,
        calibration_key=Config.TWELVEDATA_API_KEY or None,
    )
    _wire_ws_callbacks(ws_client, 'proxy')
    ws_client.connect()
    active_provider = 'proxy'

    BotLog.log(f"Proxy Inteligente activado (cada {interval}s, calibrado)", 'SYSTEM')
    socketio.emit('provider_changed', {'provider': 'proxy'})
    return jsonify({'success': True, 'provider': 'proxy'})


@app.route('/api/disconnect_ws', methods=['POST'])
@login_required
def api_disconnect_ws():
    """Desconecta el proveedor de datos activo."""
    global ws_client, active_provider
    provider = active_provider or 'unknown'
    if ws_client:
        ws_client.disconnect()
        ws_client = None
    active_provider = None
    BotLog.log(f"Proveedor {provider} desconectado", 'SYSTEM')
    socketio.emit('ws_status', {'connected': False, 'provider': None})
    socketio.emit('provider_changed', {'provider': None})
    return jsonify({'success': True})


@app.route('/api/connect_mt5', methods=['POST'])
@login_required
def api_connect_mt5():
    """Conecta o reconecta MetaTrader 5."""
    global mt5_connector
    data = request.json

    # Desconectar si ya hay uno
    if mt5_connector and mt5_connector.connected:
        mt5_connector.disconnect()

    mt5_connector = MT5Connector(config={
        'MT5_PATH': data.get('path', ''),
        'MT5_LOGIN': data.get('login', 0),
        'MT5_PASSWORD': data.get('password', ''),
        'MT5_SERVER': data.get('server', ''),
    })
    success = mt5_connector.connect()

    if success:
        BotLog.log(f"MT5 conectado (simulacion={mt5_connector.simulation_mode})", 'SYSTEM')

    return jsonify({
        'success': success,
        'simulation': mt5_connector.simulation_mode,
        'account': mt5_connector.get_account_info(),
    })


# ─── SocketIO Events ───

@socketio.on('connect')
def handle_connect():
    if strategy_engine:
        emit('status_update', strategy_engine.get_status())
    if ws_client:
        emit('ws_status', ws_client.get_status())


@socketio.on('request_status')
def handle_request_status():
    if strategy_engine:
        emit('status_update', strategy_engine.get_status())


# ─── Main ───

if __name__ == '__main__':
    init_database(app)

    with app.app_context():
        init_components()

    logger.info("=" * 60)
    logger.info("  XAUUSD Trading Bot - Iniciado")
    logger.info("  Dashboard: http://localhost:8080")
    logger.info("=" * 60)

    socketio.run(app, host='0.0.0.0', port=8080, debug=False, allow_unsafe_werkzeug=True)
