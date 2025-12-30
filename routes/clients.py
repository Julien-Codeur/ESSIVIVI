from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from models import db, Client, User, Delivery, Order
from utils import (
    role_required, upload_image_to_cloudinary,
    log_activity, get_request_ip, paginate_query
)
from sqlalchemy import func, desc

clients_bp = Blueprint('clients', __name__)


@clients_bp.route('/', methods=['GET'])
@jwt_required()
@role_required('admin')
def get_clients():
    """
    Liste tous les clients
    ---
    tags:
      - Clients
    security:
      - Bearer: []
    parameters:
      - name: page
        in: query
        type: integer
      - name: per_page
        in: query
        type: integer
      - name: status
        in: query
        type: string
      - name: client_type
        in: query
        type: string
      - name: search
        in: query
        type: string
    responses:
      200:
        description: Liste des clients
    """
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        client_type = request.args.get('client_type')
        search = request.args.get('search')
        
        query = Client.query
        
        if status:
            query = query.filter_by(status=status)
        
        if client_type:
            query = query.filter_by(client_type=client_type)
        
        if search:
            query = query.filter(
                (Client.shop_name.ilike(f'%{search}%')) |
                (Client.manager_name.ilike(f'%{search}%')) |
                (Client.client_code.ilike(f'%{search}%'))
            )
        
        result = paginate_query(query, page, per_page)
        
        return jsonify({
            'clients': [client.to_dict(include_stats=True) for client in result['items']],
            'pagination': {
                'total': result['total'],
                'page': result['page'],
                'per_page': result['per_page'],
                'pages': result['pages']
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@clients_bp.route('/<int:client_id>', methods=['GET'])
@jwt_required()
def get_client(client_id):
    """
    Détails d'un client
    ---
    tags:
      - Clients
    security:
      - Bearer: []
    responses:
      200:
        description: Détails du client
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        
        # Admin peut voir tous les clients, client ne peut voir que lui-même
        if claims.get('role') == 'client':
            client = Client.query.filter_by(id=client_id, user_id=user_id).first()
        else:
            client = Client.query.get(client_id)
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        return jsonify(client.to_dict(include_stats=True)), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@clients_bp.route('/<int:client_id>', methods=['PUT'])
@jwt_required()
def update_client(client_id):
    """
    Modifier un client
    ---
    tags:
      - Clients
    security:
      - Bearer: []
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        client = Client.query.get(client_id)
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        # Seul admin ou le client lui-même peut modifier
        if claims.get('role') != 'admin' and client.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        
        if claims.get('role') == 'admin':
            if 'shop_name' in data:
                client.shop_name = data['shop_name']
            if 'manager_name' in data:
                client.manager_name = data['manager_name']
            if 'address' in data:
                client.address = data['address']
            if 'gps_latitude' in data:
                client.gps_latitude = float(data['gps_latitude'])
            if 'gps_longitude' in data:
                client.gps_longitude = float(data['gps_longitude'])
            if 'client_type' in data:
                client.client_type = data['client_type']
            if 'status' in data:
                client.status = data['status']
        else:
            # Client peut modifier certains champs
            if 'shop_name' in data:
                client.shop_name = data['shop_name']
            if 'manager_name' in data:
                client.manager_name = data['manager_name']
            if 'address' in data:
                client.address = data['address']
        
        db.session.commit()
        
        log_activity(user_id, 'client_updated', {'client_id': client_id}, get_request_ip())
        
        return jsonify({
            'message': 'Client updated successfully',
            'client': client.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@clients_bp.route('/<int:client_id>/orders', methods=['GET'])
@jwt_required()
def get_client_orders(client_id):
    """
    Commandes d'un client
    ---
    tags:
      - Clients
    security:
      - Bearer: []
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        client = Client.query.get(client_id)
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        if claims.get('role') != 'admin' and client.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        
        query = Order.query.filter_by(client_id=client_id).order_by(desc(Order.created_at))
        
        if status:
            query = query.filter_by(status=status)
        
        result = paginate_query(query, page, per_page)
        
        return jsonify({
            'orders': [order.to_dict() for order in result['items']],
            'pagination': {
                'total': result['total'],
                'page': result['page'],
                'per_page': result['per_page'],
                'pages': result['pages']
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@clients_bp.route('/<int:client_id>/deliveries', methods=['GET'])
@jwt_required()
def get_client_deliveries(client_id):
    """
    Historique des livraisons d'un client
    ---
    tags:
      - Clients
    security:
      - Bearer: []
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        client = Client.query.get(client_id)
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        if claims.get('role') != 'admin' and client.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        
        query = Delivery.query.filter_by(client_id=client_id).order_by(desc(Delivery.created_at))
        
        if status:
            query = query.filter_by(status=status)
        
        result = paginate_query(query, page, per_page)
        
        return jsonify({
            'deliveries': [delivery.to_dict() for delivery in result['items']],
            'pagination': {
                'total': result['total'],
                'page': result['page'],
                'per_page': result['per_page'],
                'pages': result['pages']
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@clients_bp.route('/<int:client_id>/dashboard', methods=['GET'])
@jwt_required()
def get_client_dashboard(client_id):
    """
    Tableau de bord client
    ---
    tags:
      - Clients
    security:
      - Bearer: []
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        client = Client.query.get(client_id)
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        if claims.get('role') != 'admin' and client.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Statistiques
        total_orders = Order.query.filter_by(client_id=client_id).count()
        pending_orders = Order.query.filter_by(client_id=client_id, status='pending').count()
        total_deliveries = Delivery.query.filter_by(client_id=client_id, status='completed').count()
        total_amount = db.session.query(func.sum(Delivery.amount)).filter(
            Delivery.client_id == client_id,
            Delivery.status == 'completed'
        ).scalar() or 0
        
        # Dernières commandes
        recent_orders = Order.query.filter_by(client_id=client_id)\
            .order_by(desc(Order.created_at))\
            .limit(5)\
            .all()
        
        return jsonify({
            'client': client.to_dict(),
            'stats': {
                'total_orders': total_orders,
                'pending_orders': pending_orders,
                'total_deliveries': total_deliveries,
                'total_amount': float(total_amount),
                'credit_balance': float(client.credit_balance)
            },
            'recent_orders': [order.to_dict() for order in recent_orders]
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
