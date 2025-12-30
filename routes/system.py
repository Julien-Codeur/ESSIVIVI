from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from datetime import datetime
from models import db, SystemSettings
from utils import role_required, log_activity, get_request_ip
from pymongo import MongoClient
from config import Config

system_bp = Blueprint('system', __name__)

# MongoDB connection
mongo_client = MongoClient(Config.MONGODB_URL)
mongo_db = mongo_client[Config.MONGODB_DB_NAME]


@system_bp.route('/health', methods=['GET'])
def health_check():
    """
    Vérification de l'état du système
    ---
    tags:
      - System
    responses:
      200:
        description: État du système
    """
    try:
        # Vérifier la connexion DB
        db.session.execute('SELECT 1')
        db_status = 'ok'
    except Exception as e:
        db_status = f'error: {str(e)}'
    
    try:
        # Vérifier MongoDB
        mongo_db.command('ping')
        mongo_status = 'ok'
    except Exception as e:
        mongo_status = f'error: {str(e)}'
    
    return jsonify({
        'status': 'healthy' if db_status == 'ok' and mongo_status == 'ok' else 'degraded',
        'timestamp': datetime.utcnow().isoformat(),
        'services': {
            'database': db_status,
            'mongodb': mongo_status
        }
    }), 200


@system_bp.route('/settings', methods=['GET'])
@jwt_required()
def get_settings():
    """
    Récupérer les paramètres système
    ---
    tags:
      - System
    security:
      - Bearer: []
    responses:
      200:
        description: Paramètres système
    """
    try:
        settings = SystemSettings.query.first()
        
        if not settings:
            # Créer des paramètres par défaut
            settings = SystemSettings(
                company_name='ESSIVI-Sarl',
                currency='FCFA',
                timezone='Africa/Porto-Novo'
            )
            db.session.add(settings)
            db.session.commit()
        
        return jsonify(settings.to_dict()), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@system_bp.route('/settings', methods=['PUT'])
@jwt_required()
@role_required('admin')
def update_settings():
    """
    Mettre à jour les paramètres système
    ---
    tags:
      - System
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        schema:
          type: object
          properties:
            company_name:
              type: string
            currency:
              type: string
            timezone:
              type: string
            delivery_settings:
              type: object
            notification_settings:
              type: object
    responses:
      200:
        description: Paramètres mis à jour
    """
    try:
        settings = SystemSettings.query.first()
        
        if not settings:
            settings = SystemSettings()
            db.session.add(settings)
        
        data = request.get_json()
        
        if 'company_name' in data:
            settings.company_name = data['company_name']
        if 'currency' in data:
            settings.currency = data['currency']
        if 'timezone' in data:
            settings.timezone = data['timezone']
        if 'delivery_settings' in data:
            settings.set_delivery_settings(data['delivery_settings'])
        if 'notification_settings' in data:
            settings.set_notification_settings(data['notification_settings'])
        
        db.session.commit()
        
        from flask_jwt_extended import get_jwt_identity
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        log_activity(user_id, 'settings_updated', data, get_request_ip())
        
        return jsonify({
            'message': 'Settings updated successfully',
            'settings': settings.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@system_bp.route('/logs', methods=['GET'])
@jwt_required()
@role_required('admin')
def get_system_logs():
    """
    Récupérer les logs système
    ---
    tags:
      - System
    security:
      - Bearer: []
    parameters:
      - name: limit
        in: query
        type: integer
        default: 100
      - name: severity
        in: query
        type: string
    responses:
      200:
        description: Logs système
    """
    try:
        limit = request.args.get('limit', 100, type=int)
        severity = request.args.get('severity')
        
        query = {}
        if severity:
            query['severity'] = severity
        
        logs = list(mongo_db.system_logs.find(query).sort('timestamp', -1).limit(limit))
        
        # Convertir ObjectId en string
        for log in logs:
            log['_id'] = str(log['_id'])
            if 'timestamp' in log:
                log['timestamp'] = log['timestamp'].isoformat()
        
        return jsonify({
            'logs': logs,
            'count': len(logs)
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
