from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, User
from utils import send_sms, send_email, log_activity, get_request_ip
from pymongo import MongoClient
from config import Config

notifications_bp = Blueprint('notifications', __name__)

# MongoDB connection
mongo_client = MongoClient(Config.MONGODB_URL)
mongo_db = mongo_client[Config.MONGODB_DB_NAME]


@notifications_bp.route('/send', methods=['POST'])
@jwt_required()
def send_notification():
    """
    Envoyer une notification
    ---
    tags:
      - Notifications
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            user_id:
              type: integer
            phone:
              type: string
            email:
              type: string
            message:
              type: string
            type:
              type: string
              enum: [sms, email, both]
    responses:
      200:
        description: Notification envoyée
    """
    try:
        data = request.get_json()
        notification_type = data.get('type', 'sms')
        message = data.get('message')
        
        if not message:
            return jsonify({'error': 'Message is required'}), 400
        
        results = {}
        
        if notification_type in ['sms', 'both']:
            phone = data.get('phone')
            if phone:
                sms_result = send_sms(phone, message)
                results['sms'] = sms_result
        
        if notification_type in ['email', 'both']:
            email = data.get('email')
            if email:
                email_result = send_email(email, 'ESSIVI Notification', message)
                results['email'] = email_result
        
        return jsonify({
            'message': 'Notification sent',
            'results': results
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@notifications_bp.route('/<int:user_id>', methods=['GET'])
@jwt_required()
def get_user_notifications(user_id):
    """
    Récupérer les notifications d'un utilisateur
    ---
    tags:
      - Notifications
    security:
      - Bearer: []
    """
    try:
        # TODO: Implémenter un système de notifications stockées
        return jsonify({
            'notifications': [],
            'message': 'Notification system not fully implemented yet'
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
