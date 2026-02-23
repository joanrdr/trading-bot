/**
 * XAUUSD Trading Bot - Onboarding Tutorial
 * By Joan Rodriguez
 */

const onboardingSteps = [
    {
        icon: 'bi-graph-up-arrow',
        iconBg: 'linear-gradient(135deg, #f0b90b, #c89a09)',
        iconColor: '#0d1117',
        title: 'Bienvenido al XAUUSD Bot',
        subtitle: 'Sistema de Trading Automatizado',
        body: `
            <p class="text-muted mb-3">Tu plataforma profesional para operar oro (XAU/USD) de forma automatizada con estrategia inteligente.</p>
            <ul class="onb-feature-list">
                <li><i class="bi bi-broadcast text-info"></i> Precio en tiempo real via WebSocket</li>
                <li><i class="bi bi-cpu text-warning"></i> Motor de estrategia configurable</li>
                <li><i class="bi bi-display text-success"></i> Conexion directa con MetaTrader 5</li>
                <li><i class="bi bi-sliders text-primary"></i> Parametros editables sin reiniciar</li>
            </ul>
        `,
    },
    {
        icon: 'bi-broadcast',
        iconBg: 'linear-gradient(135deg, #58a6ff, #1f6feb)',
        iconColor: '#fff',
        title: 'Conecta tus Datos',
        subtitle: 'Paso 1 de 3',
        body: `
            <p class="text-muted mb-3">Primero necesitas conectar la fuente de precios y tu broker.</p>
            <ul class="onb-feature-list">
                <li>
                    <i class="bi bi-key text-warning"></i>
                    <div>
                        <strong>API Key de TwelveData</strong><br>
                        <span class="text-muted small">Registrate gratis en twelvedata.com para obtener tu key</span>
                    </div>
                </li>
                <li>
                    <i class="bi bi-display text-success"></i>
                    <div>
                        <strong>MetaTrader 5</strong> (opcional)<br>
                        <span class="text-muted small">Configura servidor, login y password para operar en real</span>
                    </div>
                </li>
            </ul>
            <div class="alert alert-dark border-secondary small mt-3 mb-0 py-2">
                <i class="bi bi-info-circle text-info"></i> Todo se configura en <strong>Configuracion</strong>, sin tocar archivos.
            </div>
        `,
    },
    {
        icon: 'bi-gear-wide-connected',
        iconBg: 'linear-gradient(135deg, #f0b90b, #da8b13)',
        iconColor: '#0d1117',
        title: 'Configura tu Estrategia',
        subtitle: 'Paso 2 de 3',
        body: `
            <p class="text-muted mb-3">La estrategia tiene dos fases que puedes ajustar en tiempo real:</p>
            <ul class="onb-feature-list">
                <li>
                    <i class="bi bi-arrow-down-circle text-danger"></i>
                    <div>
                        <strong>Fase 1: Movimiento Bajista</strong><br>
                        <span class="text-muted small">Detecta caidas controladas con RSI, Gap y Liquidez</span>
                    </div>
                </li>
                <li>
                    <i class="bi bi-arrow-up-circle text-success"></i>
                    <div>
                        <strong>Fase 2: Confirmacion Alcista</strong><br>
                        <span class="text-muted small">Valida la subida y define zona de compra</span>
                    </div>
                </li>
                <li>
                    <i class="bi bi-shield-check text-primary"></i>
                    <div>
                        <strong>Gestion de Riesgo</strong><br>
                        <span class="text-muted small">SL dinamico, TP por R:R o cuerpo de vela, cierre parcial</span>
                    </div>
                </li>
            </ul>
            <div class="alert alert-dark border-secondary small mt-3 mb-0 py-2">
                <i class="bi bi-lightning-charge text-warning"></i> Los cambios se aplican <strong>al instante</strong> sin reiniciar el bot.
            </div>
        `,
    },
    {
        icon: 'bi-rocket-takeoff',
        iconBg: 'linear-gradient(135deg, #3fb950, #238636)',
        iconColor: '#fff',
        title: 'Listo para Operar',
        subtitle: 'Paso 3 de 3',
        body: `
            <p class="text-muted mb-3">Tu sistema esta preparado. Estos son los pasos finales:</p>
            <ul class="onb-feature-list">
                <li>
                    <i class="bi bi-1-circle text-warning"></i>
                    <span>Ve a <strong>Configuracion</strong> y conecta tu API key</span>
                </li>
                <li>
                    <i class="bi bi-2-circle text-warning"></i>
                    <span>Ajusta los parametros de la estrategia</span>
                </li>
                <li>
                    <i class="bi bi-3-circle text-warning"></i>
                    <span>Pulsa <strong>ACTIVAR BOT</strong> en el Dashboard</span>
                </li>
                <li>
                    <i class="bi bi-4-circle text-warning"></i>
                    <span>Monitorea trades y logs en tiempo real</span>
                </li>
            </ul>
            <div class="alert alert-dark border-warning small mt-3 mb-0 py-2">
                <i class="bi bi-question-circle text-warning"></i> Puedes ver este tutorial de nuevo con el boton <strong>?</strong> en la barra superior.
            </div>
        `,
    },
];

let currentStep = 0;

function showOnboarding() {
    currentStep = 0;
    document.getElementById('onboarding-overlay').style.display = 'flex';
    renderStep();
}

function closeOnboarding() {
    const overlay = document.getElementById('onboarding-overlay');
    overlay.style.animation = 'none';
    overlay.style.opacity = '1';
    overlay.style.transition = 'opacity 0.3s ease';
    overlay.style.opacity = '0';
    setTimeout(() => {
        overlay.style.display = 'none';
        overlay.style.transition = '';
        overlay.style.animation = '';
        overlay.style.opacity = '';
    }, 300);
    localStorage.setItem('xauusd_onboarding_done', 'true');
}

function nextOnboardingStep() {
    if (currentStep < onboardingSteps.length - 1) {
        currentStep++;
        renderStep();
    } else {
        closeOnboarding();
    }
}

function renderStep() {
    const step = onboardingSteps[currentStep];
    const isLast = currentStep === onboardingSteps.length - 1;

    // Header
    document.getElementById('onb-header').innerHTML = `
        <div class="onboarding-icon" style="background: ${step.iconBg}; color: ${step.iconColor};">
            <i class="bi ${step.icon}"></i>
        </div>
        <h4 class="fw-bold mb-1">${step.title}</h4>
        <p class="text-muted small mb-0">${step.subtitle}</p>
    `;

    // Body
    const bodyEl = document.getElementById('onb-body');
    bodyEl.innerHTML = `<div class="onb-step">${step.body}</div>`;

    // Dots
    const dotsEl = document.getElementById('onb-dots');
    dotsEl.innerHTML = onboardingSteps.map((_, i) => {
        let cls = 'onb-dot';
        if (i === currentStep) cls += ' active';
        else if (i < currentStep) cls += ' done';
        return `<div class="${cls}"></div>`;
    }).join('');

    // Buttons
    const nextBtn = document.getElementById('onb-next');
    const skipBtn = document.getElementById('onb-skip');
    if (isLast) {
        nextBtn.innerHTML = 'Comenzar <i class="bi bi-check-lg"></i>';
        skipBtn.style.display = 'none';
    } else {
        nextBtn.innerHTML = 'Siguiente <i class="bi bi-arrow-right"></i>';
        skipBtn.style.display = '';
    }
}

function replayOnboarding() {
    localStorage.removeItem('xauusd_onboarding_done');
    showOnboarding();
}

// Auto-show on first visit
document.addEventListener('DOMContentLoaded', function () {
    if (!localStorage.getItem('xauusd_onboarding_done')) {
        setTimeout(showOnboarding, 500);
    }
});
