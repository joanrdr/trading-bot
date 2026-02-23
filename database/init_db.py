from database.models import db, User, StrategyConfig
from config import Config, DEFAULT_STRATEGY_PARAMS


def init_database(app):
    """Inicializa la base de datos y carga parametros por defecto."""
    with app.app_context():
        db.create_all()

        # Crear usuario admin si no existe
        admin = User.query.filter_by(username=Config.ADMIN_USERNAME).first()
        if admin is None:
            admin = User(username=Config.ADMIN_USERNAME)
            admin.set_password(Config.ADMIN_PASSWORD)
            db.session.add(admin)
            db.session.commit()
            print(f"[DB] Usuario admin '{Config.ADMIN_USERNAME}' creado.")

        # Cargar parametros por defecto si no existen
        existing = StrategyConfig.get_all_params()
        for key, value in DEFAULT_STRATEGY_PARAMS.items():
            if key not in existing:
                StrategyConfig.set_param(key, value)
        print("[DB] Parametros de estrategia inicializados.")
