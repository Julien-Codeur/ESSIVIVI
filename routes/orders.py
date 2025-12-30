from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from models import db, Order, Client, Agent
from utils import (
    role_required, log_activity, get_request_ip,
    paginate_query, send_sms
)
from sqlalchemy import desc

orders_bp = Blueprint('orders', __name__)


@orders_bp.route('/', methods=['POST'])
@jwt_required()
@role_required('client')
def create_order():
    """
    Créer une nouvelle commande (client uniquement)
    ---
    tags:
      - Orders
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          required:
            - quantities
          properties:
            quantities:
              type: object
            preferred_time:
              type: string
              format: date-time
            delivery_address:
              type: string
            delivery_gps_lat:
              type: number
            delivery_gps_lng:
              type: number
            notes:
              type: string
    responses:
      201:
        description: Commande créée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        client = Client.query.filter_by(user_id=user_id).first()
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        data = request.get_json()
        
        if 'quantities' not in data:
            return jsonify({'error': 'Quantities are required'}), 400
        
        order = Order(
            client_id=client.id,
            delivery_address=data.get('delivery_address') or client.address,
            delivery_gps_lat=data.get('delivery_gps_lat') or client.gps_latitude,
            delivery_gps_lng=data.get('delivery_gps_lng') or client.gps_longitude,
            status='pending',
            notes=data.get('notes')
        )
        
        order.set_quantities(data['quantities'])
        
        if 'preferred_time' in data:
            order.preferred_time = datetime.fromisoformat(data['preferred_time'])
        
        db.session.add(order)
        db.session.commit()
        
        # Envoyer SMS de confirmation
        send_sms(
            client.user.phone,
            f"Commande ESSIVI #{order.id} enregistrée. Nous vous contacterons bientôt."
        )
        
        log_activity(user_id, 'order_created', order.to_dict(), get_request_ip())
        
        return jsonify({
            'message': 'Order created successfully',
            'order': order.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@orders_bp.route('/', methods=['GET'])
@jwt_required()
def get_orders():
    """
    Liste des commandes
    ---
    tags:
      - Orders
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
      - name: client_id
        in: query
        type: integer
      - name: agent_id
        in: query
        type: integer
    responses:
      200:
        description: Liste des commandes
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        client_id = request.args.get('client_id', type=int)
        agent_id = request.args.get('agent_id', type=int)
        
        query = Order.query.order_by(desc(Order.created_at))
        
        # Filtres selon le rôle
        if claims.get('role') == 'client':
            client = Client.query.filter_by(user_id=user_id).first()
            query = query.filter_by(client_id=client.id)
        elif claims.get('role') == 'agent':
            agent = Agent.query.filter_by(user_id=user_id).first()
            query = query.filter_by(agent_id=agent.id)
        
        if status:
            query = query.filter_by(status=status)
        
        if client_id and claims.get('role') == 'admin':
            query = query.filter_by(client_id=client_id)
        
        if agent_id and claims.get('role') == 'admin':
            query = query.filter_by(agent_id=agent_id)
        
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


@orders_bp.route('/<int:order_id>', methods=['GET'])
@jwt_required()
def get_order(order_id):
    """
    Détails d'une commande
    ---
    tags:
      - Orders
    security:
      - Bearer: []
    """
    try:
        order = Order.query.get(order_id)
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        return jsonify(order.to_dict()), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@orders_bp.route('/<int:order_id>/assign', methods=['POST'])
@jwt_required()
@role_required('admin')
def assign_order(order_id):
    """
    Assigner une commande à un agent (admin uniquement)
    ---
    tags:
      - Orders
    security:
      - Bearer: []
    parameters:
      - name: order_id
        in: path
        type: integer
        required: true
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            agent_id:
              type: integer
            estimated_time:
              type: string
              format: date-time
    responses:
      200:
        description: Commande assignée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        order = Order.query.get(order_id)
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        data = request.get_json()
        agent_id = data.get('agent_id')
        
        if not agent_id:
            # Auto-assignment: trouver un agent disponible
            agent = Agent.query.filter_by(status='active', is_available=True).first()
            if not agent:
                return jsonify({'error': 'No available agent'}), 400
            agent_id = agent.id
        else:
            agent = Agent.query.get(agent_id)
            if not agent:
                return jsonify({'error': 'Agent not found'}), 404
        
        order.agent_id = agent_id
        order.status = 'assigned'
        order.assigned_at = datetime.utcnow()
        order.assigned_by = user_id
        
        if 'estimated_time' in data:
            order.estimated_time = datetime.fromisoformat(data['estimated_time'])
        
        db.session.commit()
        
        # Envoyer SMS à l'agent et au client
        send_sms(
            agent.user.phone,
            f"Nouvelle commande assignée: #{order.id} - {order.client.shop_name}"
        )
        
        send_sms(
            order.client.user.phone,
            f"Votre commande #{order.id} a été assignée à {agent.first_name}."
        )
        
        log_activity(
            user_id,
            'order_assigned',
            {'order_id': order_id, 'agent_id': agent_id},
            get_request_ip()
        )
        
        return jsonify({
            'message': 'Order assigned successfully',
            'order': order.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@orders_bp.route('/<int:order_id>/status', methods=['PUT'])
@jwt_required()
def update_order_status(order_id):
    """
    Mettre à jour le statut d'une commande
    ---
    tags:
      - Orders
    security:
      - Bearer: []
    parameters:
      - name: order_id
        in: path
        type: integer
        required: true
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            status:
              type: string
              enum: [pending, assigned, in_progress, delivered, cancelled]
    responses:
      200:
        description: Statut mis à jour
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        order = Order.query.get(order_id)
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        data = request.get_json()
        new_status = data.get('status')
        
        if new_status not in ['pending', 'assigned', 'in_progress', 'delivered', 'cancelled']:
            return jsonify({'error': 'Invalid status'}), 400
        
        # Vérifier les permissions
        if claims.get('role') == 'agent':
            agent = Agent.query.filter_by(user_id=user_id).first()
            if order.agent_id != agent.id:
                return jsonify({'error': 'Unauthorized'}), 403
        elif claims.get('role') == 'client':
            client = Client.query.filter_by(user_id=user_id).first()
            if order.client_id != client.id:
                return jsonify({'error': 'Unauthorized'}), 403
            # Client ne peut que annuler
            if new_status not in ['cancelled']:
                return jsonify({'error': 'Clients can only cancel orders'}), 403
        
        old_status = order.status
        order.status = new_status
        
        if new_status == 'delivered':
            order.completed_at = datetime.utcnow()
        
        db.session.commit()
        
        # Notifier selon le changement de statut
        if new_status == 'in_progress' and order.client:
            send_sms(
                order.client.user.phone,
                f"Votre commande #{order.id} est en cours de livraison."
            )
        
        log_activity(
            user_id,
            'order_status_updated',
            {'order_id': order_id, 'old_status': old_status, 'new_status': new_status},
            get_request_ip()
        )
        
        return jsonify({
            'message': 'Order status updated',
            'order': order.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
