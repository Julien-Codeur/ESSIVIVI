from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime, timedelta
from models import db, Agent, Client, Delivery, Order, Tour, User, AdminUser
from utils import role_required, paginate_query, get_request_ip, log_activity
from sqlalchemy import func, desc
from pymongo import MongoClient
from config import Config

admin_bp = Blueprint('admin', __name__)

# MongoDB connection
mongo_client = MongoClient(Config.MONGODB_URL)
mongo_db = mongo_client[Config.MONGODB_DB_NAME]


@admin_bp.route('/dashboard', methods=['GET'])
@jwt_required()
@role_required('admin')
def get_dashboard():
    """
    Tableau de bord admin avec KPIs temps réel
    ---
    tags:
      - Admin
    security:
      - Bearer: []
    responses:
      200:
        description: KPIs et statistiques
    """
    try:
        print(f"DEBUG: Dashboard accessed by user: {get_jwt_identity()}")
        today = datetime.utcnow().date()
        
        # KPIs généraux
        total_agents = Agent.query.filter_by(status='active').count()
        total_clients = Client.query.filter_by(status='active').count()
        
        # Statistiques du jour
        today_deliveries = Delivery.query.filter(
            func.date(Delivery.created_at) == today,
            Delivery.status == 'completed'
        ).count()
        
        today_amount = db.session.query(func.sum(Delivery.amount)).filter(
            func.date(Delivery.created_at) == today,
            Delivery.status == 'completed'
        ).scalar() or 0
        
        # Tournées actives
        active_tours = Tour.query.filter_by(status='active').count()
        
        # Commandes en attente
        pending_orders = Order.query.filter_by(status='pending').count()
        
        # Top agents du mois
        current_month = datetime.utcnow().replace(day=1)
        top_agents = db.session.query(
            Agent,
            func.count(Delivery.id).label('delivery_count'),
            func.sum(Delivery.amount).label('total_amount')
        ).join(Delivery).filter(
            Delivery.created_at >= current_month,
            Delivery.status == 'completed'
        ).group_by(Agent.id).order_by(desc('total_amount')).limit(5).all()
        
        # Statistiques des 7 derniers jours
        seven_days_ago = datetime.utcnow() - timedelta(days=7)
        weekly_stats = db.session.query(
            func.date(Delivery.created_at).label('date'),
            func.count(Delivery.id).label('count'),
            func.sum(Delivery.amount).label('amount')
        ).filter(
            Delivery.created_at >= seven_days_ago,
            Delivery.status == 'completed'
        ).group_by(func.date(Delivery.created_at)).all()
        
        return jsonify({
            'kpis': {
                'total_agents': total_agents,
                'total_clients': total_clients,
                'active_tours': active_tours,
                'pending_orders': pending_orders,
                'today_deliveries': today_deliveries,
                'today_amount': float(today_amount)
            },
            'top_agents': [
                {
                    'agent': agent.to_dict(),
                    'deliveries': count,
                    'amount': float(amount)
                }
                for agent, count, amount in top_agents
            ],
            'weekly_stats': [
                {
                    'date': stat.date.isoformat(),
                    'deliveries': stat.count,
                    'amount': float(stat.amount)
                }
                for stat in weekly_stats
            ]
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@admin_bp.route('/agents', methods=['GET', 'POST', 'PUT', 'DELETE'])
@jwt_required()
@role_required('admin')
def manage_agents():
    """CRUD complet pour agents (voir routes/agents.py pour plus de détails)"""
    if request.method == 'GET':
        # Voir routes/agents.py
        pass


@admin_bp.route('/logs', methods=['GET'])
@jwt_required()
@role_required('admin')
def get_logs():
    """
    Récupérer les logs d'activité
    ---
    tags:
      - Admin
    security:
      - Bearer: []
    parameters:
      - name: limit
        in: query
        type: integer
        default: 100
      - name: user_id
        in: query
        type: integer
      - name: action
        in: query
        type: string
    responses:
      200:
        description: Logs d'activité
    """
    try:
        limit = request.args.get('limit', 100, type=int)
        user_id = request.args.get('user_id', type=int)
        action = request.args.get('action')
        
        query = {}
        if user_id:
            query['user_id'] = user_id
        if action:
            query['action'] = action
        
        logs = list(mongo_db.activity_logs.find(query).sort('timestamp', -1).limit(limit))
        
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


@admin_bp.route('/system-logs', methods=['GET'])
@jwt_required()
@role_required('admin')
def get_system_logs():
    """
    Récupérer les logs système
    ---
    tags:
      - Admin
    security:
      - Bearer: []
    """
    try:
        limit = request.args.get('limit', 100, type=int)
        severity = request.args.get('severity')
        
        query = {}
        if severity:
            query['severity'] = severity
        
        logs = list(mongo_db.system_logs.find(query).sort('timestamp', -1).limit(limit))
        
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
