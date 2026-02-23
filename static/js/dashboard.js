/**
 * XAUUSD Trading Bot - Dashboard JavaScript
 * Maneja actualizaciones en tiempo real via SocketIO
 */

let tradingEnabled = false;
let lastPrice = 0;
let tickCount = 0;

// ─── Price Updates ───
socket.on('price_update', function(data) {
    const price = parseFloat(data.price);
    const status = data.status || {};
    tickCount++;

    // Actualizar precio principal
    const priceEl = document.getElementById('main-price');
    priceEl.textContent = price.toFixed(2);

    // Color segun movimiento
    if (lastPrice > 0) {
        priceEl.style.color = price > lastPrice ? '#3fb950' : price < lastPrice ? '#f85149' : '#f0b90b';
        setTimeout(() => { priceEl.style.color = '#f0b90b'; }, 300);
    }
    lastPrice = price;

    // Actualizar stats del motor
    updateEngineStatus(status);
});

// ─── Status Updates ───
socket.on('status_update', function(data) {
    updateEngineStatus(data);
});

function updateEngineStatus(status) {
    // Fase
    const phaseEl = document.getElementById('stat-phase');
    const phaseBadge = document.getElementById('phase-badge');
    if (phaseEl && status.phase) {
        phaseEl.textContent = status.phase;
        phaseBadge.textContent = status.phase;

        // Colores por fase
        const phaseColors = {
            'IDLE': 'bg-secondary',
            'BEARISH_DETECTION': 'bg-danger',
            'BULLISH_CONFIRMATION': 'bg-info',
            'READY_TO_BUY': 'bg-warning',
            'IN_TRADE': 'bg-success',
        };
        phaseBadge.className = 'badge fs-6 ' + (phaseColors[status.phase] || 'bg-secondary');
    }

    // RSI
    const rsiBadge = document.getElementById('rsi-badge');
    if (rsiBadge && status.current_rsi !== null && status.current_rsi !== undefined) {
        rsiBadge.textContent = 'RSI: ' + status.current_rsi;
        if (status.current_rsi <= 30) {
            rsiBadge.className = 'badge bg-danger fs-6';
        } else if (status.current_rsi >= 70) {
            rsiBadge.className = 'badge bg-success fs-6';
        } else {
            rsiBadge.className = 'badge bg-secondary fs-6';
        }
    }

    // Stats
    setElementText('stat-bearish-range', (status.bearish_range || 0).toFixed(2));
    setElementText('stat-minimum', status.phase_minimum ? status.phase_minimum.toFixed(2) : '--');
    setElementText('stat-rise', (status.rise_from_minimum || 0).toFixed(2));
    setElementText('stat-trades-today', status.trades_today || 0);
    setElementText('stat-ticks', tickCount);

    // Trading enabled
    tradingEnabled = status.trading_enabled || false;
    updateTradingButton();

    // Trade activo
    const tradeCard = document.getElementById('active-trade-card');
    if (status.active_trade) {
        tradeCard.style.display = 'block';
        setElementText('trade-entry', status.active_trade.entry_price?.toFixed(2) || '--');
        setElementText('trade-sl', status.active_trade.sl_price?.toFixed(2) || '--');
        setElementText('trade-tp1', status.active_trade.tp1_price?.toFixed(2) || '--');
        setElementText('trade-tp2', status.active_trade.tp2_price?.toFixed(2) || '--');
        setElementText('trade-tp3', status.active_trade.tp3_price?.toFixed(2) || '--');
    } else {
        tradeCard.style.display = 'none';
    }
}

// ─── WebSocket / Provider Status ───
function updateProviderDisplay(provider) {
    const nameEl = document.getElementById('provider-name');
    if (!nameEl) return;
    const names = { 'twelvedata': 'TwelveData', 'fcsapi': 'FCS API', 'proxy': 'Proxy Inteligente' };
    const colors = { 'twelvedata': 'text-primary fw-bold', 'fcsapi': 'text-warning fw-bold', 'proxy': 'text-success fw-bold' };
    nameEl.textContent = names[provider] || '--';
    nameEl.className = colors[provider] || 'text-muted';
}

socket.on('ws_status', function(data) {
    const wsDetail = document.getElementById('ws-status-detail');
    if (wsDetail) {
        if (data.connected) {
            wsDetail.className = 'badge bg-success';
            wsDetail.textContent = 'Conectado';
        } else {
            wsDetail.className = 'badge bg-danger';
            wsDetail.textContent = 'Desconectado';
        }
    }
    if (data.provider) updateProviderDisplay(data.provider);
});

socket.on('provider_changed', function(data) {
    updateProviderDisplay(data.provider);
});

// ─── Trade Signals ───
socket.on('trade_signal', function(data) {
    const type = data.type;
    const info = data.data;

    let logMsg = '';
    if (type === 'BUY') {
        logMsg = `BUY @ ${info.entry_price?.toFixed(2)} | SL: ${info.sl_price?.toFixed(2)} | TP1: ${info.tp1_price?.toFixed(2)}`;
        addTradeToList(info);
    } else if (type === 'CLOSE') {
        logMsg = `CLOSE (${info.reason}) @ ${info.price?.toFixed(2)} | P/L: ${info.profit?.toFixed(2)}`;
    } else if (type === 'PARTIAL_CLOSE') {
        logMsg = `PARTIAL CLOSE ${info.level} @ ${info.price?.toFixed(2)} (${info.percentage}%)`;
    }

    addLog(logMsg, type);
});

// ─── Bot Logs ───
socket.on('bot_log', function(data) {
    addLog(data.message, 'INFO');
});

// ─── Config Update (desde otra pestaña/Settings) ───
socket.on('params_updated', function(params) {
    updateDashboardConfig(params);
    addLog('Configuracion actualizada en tiempo real', 'CONFIG');
});

function updateDashboardConfig(params) {
    setElementText('dc-bearish', params.bearish_time_window + 's');
    setElementText('dc-drop', params.bearish_min_drop_points + ' pts');
    setElementText('dc-rise', params.min_rise_points + ' pts');
    setElementText('dc-zone', params.buy_zone_lower + '-' + params.buy_zone_upper);
    setElementText('dc-sl', params.sl_type);
    setElementText('dc-tp', params.tp1_rr + ':1 / ' + params.tp2_rr + ':1');
    setElementText('dc-lot', params.lot_size);

    let filters = [];
    if (params.rsi_enabled) filters.push('RSI');
    if (params.gap_detection_enabled) filters.push('Gap');
    if (params.liquidity_sweep_enabled) filters.push('Liq');
    setElementText('dc-filters', filters.length > 0 ? filters.join(', ') : 'Off');

    // Flash animation
    const card = document.getElementById('dash-config-card');
    if (card) {
        card.classList.add('config-flash');
        setTimeout(() => card.classList.remove('config-flash'), 1000);
    }
}

// ─── Trading Toggle ───
socket.on('trading_toggled', function(data) {
    tradingEnabled = data.enabled;
    updateTradingButton();
});

function toggleTrading() {
    fetch('/api/toggle_trading', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            tradingEnabled = data.trading_enabled;
            updateTradingButton();
        }
    });
}

function updateTradingButton() {
    const btn = document.getElementById('btn-toggle-trading');
    if (!btn) return;

    if (tradingEnabled) {
        btn.className = 'btn btn-lg w-100 fw-bold btn-danger';
        btn.innerHTML = '<i class="bi bi-stop-circle"></i> DESACTIVAR BOT';
    } else {
        btn.className = 'btn btn-lg w-100 fw-bold btn-success';
        btn.innerHTML = '<i class="bi bi-play-circle"></i> ACTIVAR BOT';
    }
}

function closeTrade() {
    if (!confirm('Cerrar el trade activo manualmente?')) return;

    fetch('/api/trades')
    .then(res => res.json())
    .then(trades => {
        const openTrade = trades.find(t => t.status === 'OPEN');
        if (openTrade) {
            fetch('/api/close_trade', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ trade_id: openTrade.id }),
            })
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    addLog('Trade cerrado manualmente', 'MANUAL');
                }
            });
        }
    });
}

// ─── UI Helpers ───
function addLog(message, type) {
    const container = document.getElementById('live-logs');
    if (!container) return;

    const entry = document.createElement('div');
    entry.className = 'log-entry';

    const time = new Date().toLocaleTimeString();
    const badgeClass = {
        'BUY': 'bg-success',
        'CLOSE': 'bg-danger',
        'PARTIAL_CLOSE': 'bg-warning',
        'INFO': 'bg-info',
        'MANUAL': 'bg-warning',
    }[type] || 'bg-secondary';

    entry.innerHTML = `
        <span class="text-muted small">${time}</span>
        <span class="badge ${badgeClass} ms-2">${type}</span>
        <span class="ms-2">${message}</span>
    `;

    // Remover placeholder
    const placeholder = container.querySelector('.text-muted');
    if (placeholder && placeholder.textContent === 'Esperando eventos...') {
        placeholder.remove();
    }

    container.insertBefore(entry, container.firstChild);

    // Limitar logs
    while (container.children.length > 100) {
        container.removeChild(container.lastChild);
    }
}

function addTradeToList(trade) {
    const container = document.getElementById('recent-trades');
    if (!container) return;

    const placeholder = container.querySelector('.text-muted');
    if (placeholder) placeholder.remove();

    const item = document.createElement('div');
    item.className = 'trade-item';
    item.innerHTML = `
        <div>
            <span class="badge bg-success">BUY</span>
            <span class="ms-2 fw-bold">${trade.entry_price?.toFixed(2)}</span>
        </div>
        <div class="small text-muted">${new Date().toLocaleTimeString()}</div>
    `;

    container.insertBefore(item, container.firstChild);
}

function clearLogs() {
    const container = document.getElementById('live-logs');
    if (container) {
        container.innerHTML = '<div class="log-entry text-muted">Logs limpiados</div>';
    }
}

function setElementText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

// ─── Initial Load ───
document.addEventListener('DOMContentLoaded', function() {
    // Cargar estado inicial
    fetch('/api/status')
    .then(res => res.json())
    .then(data => {
        if (data.strategy) updateEngineStatus(data.strategy);

        // MT5 status
        const mt5El = document.getElementById('mt5-status');
        if (mt5El && data.mt5) {
            if (data.mt5.connected && !data.mt5.simulation_mode) {
                mt5El.className = 'badge bg-success';
                mt5El.textContent = 'Conectado';
            } else if (data.mt5.simulation_mode) {
                mt5El.className = 'badge bg-secondary';
                mt5El.textContent = 'Sin MT5 (instalar en Windows)';
            } else {
                mt5El.className = 'badge bg-danger';
                mt5El.textContent = 'Desconectado';
            }

            // Account info
            if (data.mt5.account) {
                setElementText('acc-balance', '$' + (data.mt5.account.balance || 0).toFixed(2));
                setElementText('acc-equity', '$' + (data.mt5.account.equity || 0).toFixed(2));
                setElementText('acc-profit', '$' + (data.mt5.account.profit || 0).toFixed(2));
            }
        }

        // WebSocket/Provider status
        if (data.websocket) {
            const wsEl = document.getElementById('ws-status-detail');
            if (wsEl) {
                if (data.websocket.connected) {
                    wsEl.className = 'badge bg-success';
                    wsEl.textContent = 'Conectado';
                } else {
                    wsEl.className = 'badge bg-danger';
                    wsEl.textContent = 'Desconectado';
                }
            }
            if (data.websocket.active_provider) {
                updateProviderDisplay(data.websocket.active_provider);
            }
        }
    })
    .catch(err => console.error('Error cargando status:', err));

    // Cargar trades recientes
    fetch('/api/trades')
    .then(res => res.json())
    .then(trades => {
        trades.slice(0, 10).forEach(trade => {
            const container = document.getElementById('recent-trades');
            if (!container) return;

            const placeholder = container.querySelector('.text-muted');
            if (placeholder) placeholder.remove();

            const item = document.createElement('div');
            item.className = 'trade-item';

            const profitClass = trade.profit > 0 ? 'text-success' : trade.profit < 0 ? 'text-danger' : '';
            const statusBadge = trade.status === 'OPEN' ? 'bg-primary' : 'bg-secondary';

            item.innerHTML = `
                <div>
                    <span class="badge bg-success">BUY</span>
                    <span class="ms-2 fw-bold">${trade.entry_price.toFixed(2)}</span>
                    <span class="badge ${statusBadge} ms-1">${trade.status}</span>
                </div>
                <div>
                    <span class="${profitClass} fw-bold">${trade.profit ? trade.profit.toFixed(2) : '--'}</span>
                </div>
            `;
            container.appendChild(item);
        });
    })
    .catch(err => console.error('Error cargando trades:', err));

    // Cargar config activa
    fetch('/api/params')
    .then(res => res.json())
    .then(params => updateDashboardConfig(params))
    .catch(err => console.error('Error cargando config:', err));
});
