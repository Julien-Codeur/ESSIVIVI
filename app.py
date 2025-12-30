from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Mail
from flasgger import Swagger
from datetime import datetime
import os

from config import config
from models import db, TokenBlacklist

# Extensions
jwt = JWTManager()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"]
)
mail = Mail()


def create_app(config_name=None):
    """Factory pour créer l'application Flask"""
    
    if config_name is None:
        config_name = os.getenv('FLASK_ENV', 'development')
    
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    
    # Initialiser les extensions
    db.init_app(app)
    jwt.init_app(app)
    CORS(app)
    limiter.init_app(app)
    mail.init_app(app)
    
    # Configuration Swagger
    swagger_config = {
        "headers": [],
        "specs": [
            {
                "endpoint": 'apispec',
                "route": '/apispec.json',
                "rule_filter": lambda rule: True,
                "model_filter": lambda tag: True,
            }
        ],
        "static_url_path": "/flasgger_static",
        "swagger_ui": True,
        "specs_route": "/api/docs/"
    }
    
    swagger_template = {
        "swagger": "2.0",
        "info": {
            "title": "ESSIVI Water Distribution API",
            "description": "API REST pour le système de gestion de distribution d'eau ESSIVI",
            "version": "1.0.0",
            "contact": {
                "name": "ESSIVI-Sarl",
                "email": "contact@essivi.com"
            }
        },
        "securityDefinitions": {
            "Bearer": {
                "type": "apiKey",
                "name": "Authorization",
                "in": "header",
                "description": "JWT Authorization header using the Bearer scheme. Example: 'Bearer {token}'"
            }
        },
        "security": [
            {"Bearer": []}
        ]
    }
    
    Swagger(app, config=swagger_config, template=swagger_template)
    
    # JWT Configuration
    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(jwt_header, jwt_payload):
        jti = jwt_payload['jti']
        token = db.session.query(TokenBlacklist).filter_by(jti=jti).first()
        return token is not None
    
    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({
            'error': 'Token has expired',
            'message': 'Please login again'
        }), 401
    
    @jwt.unauthorized_loader
    def missing_token_callback(error):
        print(f"DEBUG: Missing token - {error}")
        return jsonify({
            'error': 'Authorization required',
            'message': 'Request does not contain an access token. Use: Authorization: Bearer <token>'
        }), 401
    
    @jwt.invalid_token_loader
    def invalid_token_callback(error):
        print(f"DEBUG: Invalid token - {error}")
        return jsonify({
            'error': 'Invalid token',
            'message': str(error)
        }), 401
    
    # Enregistrer les blueprints
    from routes.auth import auth_bp
    from routes.agents import agents_bp
    from routes.clients import clients_bp
    from routes.deliveries import deliveries_bp
    from routes.orders import orders_bp
    from routes.admin import admin_bp
    from routes.reports import reports_bp
    from routes.notifications import notifications_bp
    from routes.system import system_bp
    
    app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')
    app.register_blueprint(agents_bp, url_prefix='/api/v1/agents')
    app.register_blueprint(clients_bp, url_prefix='/api/v1/clients')
    app.register_blueprint(deliveries_bp, url_prefix='/api/v1/deliveries')
    app.register_blueprint(orders_bp, url_prefix='/api/v1/orders')
    app.register_blueprint(admin_bp, url_prefix='/api/v1/admin')
    app.register_blueprint(reports_bp, url_prefix='/api/v1/reports')
    app.register_blueprint(notifications_bp, url_prefix='/api/v1/notifications')
    app.register_blueprint(system_bp, url_prefix='/api/v1/system')
    
    # Route de base
    @app.route('/')
    def index():
        return jsonify({
            'message': 'ESSIVI Water Distribution API',
            'version': '1.0.0',
            'status': 'running',
            'timestamp': datetime.utcnow().isoformat()
        })
    
    @app.route('/health')
    def health():
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.utcnow().isoformat()
        })
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Resource not found'}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return jsonify({'error': 'Internal server error'}), 500
    
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({'error': 'Bad request'}), 400
    
    return app


if __name__ == '__main__':
    app = create_app()
    
    # Créer les tables si elles n'existent pas
    with app.app_context():
        db.create_all()
    
    app.run(host='0.0.0.0', port=5000, debug=True)
