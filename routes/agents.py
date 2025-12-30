from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from datetime import datetime
from models import db, Agent, User, Tour, Delivery
from utils import (
    role_required, upload_image_to_cloudinary,
    log_activity, get_request_ip, paginate_query,
    log_gps_track
)
from sqlalchemy import func, desc

agents_bp = Blueprint('agents', __name__)


@agents_bp.route('/', methods=['GET'])
@jwt_required()
@role_required('admin')
def get_agents():
    """
    Liste tous les agents
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: page
        in: query
        type: integer
        default: 1
      - name: per_page
        in: query
        type: integer
        default: 20
      - name: status
        in: query
        type: string
      - name: search
        in: query
        type: string
    responses:
      200:
        description: Liste des agents
    """
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        search = request.args.get('search')
        
        query = Agent.query
        
        if status:
            query = query.filter_by(status=status)
        
        if search:
            query = query.filter(
                (Agent.first_name.ilike(f'%{search}%')) |
                (Agent.last_name.ilike(f'%{search}%')) |
                (Agent.agent_number.ilike(f'%{search}%'))
            )
        
        result = paginate_query(query, page, per_page)
        
        return jsonify({
            'agents': [agent.to_dict(include_stats=True) for agent in result['items']],
            'pagination': {
                'total': result['total'],
                'page': result['page'],
                'per_page': result['per_page'],
                'pages': result['pages']
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@agents_bp.route('/<int:agent_id>', methods=['GET'])
@jwt_required()
def get_agent(agent_id):
    """
    Détails d'un agent
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
        in: path
        type: integer
        required: true
    responses:
      200:
        description: Détails de l'agent
      404:
        description: Agent non trouvé
    """
    try:
        user_id = int(get_jwt_identity())
        claims = get_jwt()
        
        # Admin peut voir tous les agents, agent ne peut voir que lui-même
        if claims.get('role') == 'agent':
            agent = Agent.query.filter_by(id=agent_id, user_id=user_id).first()
        else:
            agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        return jsonify(agent.to_dict(include_stats=True)), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@agents_bp.route('/<int:agent_id>', methods=['PUT'])
@jwt_required()
def update_agent(agent_id):
    """
    Modifier un agent
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
        in: path
        type: integer
        required: true
      - name: body
        in: body
        schema:
          type: object
          properties:
            first_name:
              type: string
            last_name:
              type: string
            tricycle_plate:
              type: string
            status:
              type: string
    responses:
      200:
        description: Agent modifié
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        # Seul admin ou l'agent lui-même peut modifier
        if claims.get('role') != 'admin' and agent.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        
        # Admin peut modifier tous les champs, agent seulement certains
        if claims.get('role') == 'admin':
            if 'first_name' in data:
                agent.first_name = data['first_name']
            if 'last_name' in data:
                agent.last_name = data['last_name']
            if 'tricycle_plate' in data:
                agent.tricycle_plate = data['tricycle_plate']
            if 'status' in data:
                agent.status = data['status']
        else:
            # Agent peut modifier seulement son nom
            if 'first_name' in data:
                agent.first_name = data['first_name']
            if 'last_name' in data:
                agent.last_name = data['last_name']
        
        db.session.commit()
        
        log_activity(user_id, 'agent_updated', {'agent_id': agent_id}, get_request_ip())
        
        return jsonify({
            'message': 'Agent updated successfully',
            'agent': agent.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@agents_bp.route('/<int:agent_id>/photo', methods=['POST'])
@jwt_required()
def upload_agent_photo(agent_id):
    """
    Upload photo de profil agent
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
        in: path
        type: integer
        required: true
      - name: photo
        in: formData
        type: file
        required: true
    responses:
      200:
        description: Photo uploadée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        # Seul admin ou l'agent lui-même peut modifier
        if claims.get('role') != 'admin' and agent.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        if 'photo' not in request.files:
            return jsonify({'error': 'No photo file provided'}), 400
        
        file = request.files['photo']
        
        result = upload_image_to_cloudinary(file, folder='agents')
        
        if not result['success']:
            return jsonify({'error': result['error']}), 400
        
        agent.photo_url = result['url']
        db.session.commit()
        
        return jsonify({
            'message': 'Photo uploaded successfully',
            'photo_url': result['url']
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@agents_bp.route('/<int:agent_id>/location', methods=['POST'])
@jwt_required()
@role_required('agent')
def update_location(agent_id):
    """
    Mettre à jour la position GPS de l'agent
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
        in: path
        type: integer
        required: true
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            latitude:
              type: number
            longitude:
              type: number
    responses:
      200:
        description: Position mise à jour
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        if agent.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        latitude = data.get('latitude')
        longitude = data.get('longitude')
        
        if not latitude or not longitude:
            return jsonify({'error': 'Latitude and longitude are required'}), 400
        
        # Enregistrer dans MongoDB
        log_gps_track(
            agent_id,
            [(latitude, longitude, datetime.utcnow())],
            agent.current_tour_id
        )
        
        return jsonify({'message': 'Location updated'}), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@agents_bp.route('/<int:agent_id>/dashboard', methods=['GET'])
@jwt_required()
def get_agent_dashboard(agent_id):
    """
    Tableau de bord agent avec statistiques
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
        in: path
        type: integer
        required: true
    responses:
      200:
        description: Statistiques de l'agent
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        # Vérifier les permissions
        if claims.get('role') != 'admin' and agent.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        today = datetime.utcnow().date()
        
        # Statistiques du jour
        today_deliveries = Delivery.query.filter(
            Delivery.agent_id == agent_id,
            func.date(Delivery.created_at) == today,
            Delivery.status == 'completed'
        ).count()
        
        today_amount = db.session.query(func.sum(Delivery.amount)).filter(
            Delivery.agent_id == agent_id,
            func.date(Delivery.created_at) == today,
            Delivery.status == 'completed'
        ).scalar() or 0
        
        # Statistiques totales
        total_deliveries = Delivery.query.filter_by(
            agent_id=agent_id,
            status='completed'
        ).count()
        
        total_amount = db.session.query(func.sum(Delivery.amount)).filter(
            Delivery.agent_id == agent_id,
            Delivery.status == 'completed'
        ).scalar() or 0
        
        # Tournée en cours
        active_tour = Tour.query.filter_by(
            agent_id=agent_id,
            status='active'
        ).first()
        
        return jsonify({
            'agent': agent.to_dict(),
            'today': {
                'deliveries': today_deliveries,
                'amount': float(today_amount)
            },
            'total': {
                'deliveries': total_deliveries,
                'amount': float(total_amount)
            },
            'active_tour': active_tour.to_dict() if active_tour else None
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@agents_bp.route('/<int:agent_id>/deliveries', methods=['GET'])
@jwt_required()
def get_agent_deliveries(agent_id):
    """
    Historique des livraisons de l'agent
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
        in: path
        type: integer
        required: true
      - name: page
        in: query
        type: integer
      - name: per_page
        in: query
        type: integer
      - name: status
        in: query
        type: string
    responses:
      200:
        description: Liste des livraisons
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        if claims.get('role') != 'admin' and agent.user_id != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        
        query = Delivery.query.filter_by(agent_id=agent_id).order_by(desc(Delivery.created_at))
        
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


@agents_bp.route('/<int:agent_id>/status', methods=['PUT'])
@jwt_required()
@role_required('admin')
def update_agent_status(agent_id):
    """
    Changer le statut d'un agent (Admin uniquement)
    ---
    tags:
      - Agents
    security:
      - Bearer: []
    parameters:
      - name: agent_id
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
              enum: [active, on_leave, suspended, terminated]
    responses:
      200:
        description: Statut mis à jour
    """
    try:
        agent = Agent.query.get(agent_id)
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        data = request.get_json()
        status = data.get('status')
        
        if status not in ['active', 'on_leave', 'suspended', 'terminated']:
            return jsonify({'error': 'Invalid status'}), 400
        
        agent.status = status
        
        # Mettre à jour aussi le statut de l'utilisateur
        if status in ['suspended', 'terminated']:
            agent.user.status = 'inactive'
        else:
            agent.user.status = 'active'
        
        db.session.commit()
        
        user_id = int(get_jwt_identity())

        
        claims = get_jwt()
        log_activity(
            user_id,
            'agent_status_changed',
            {'agent_id': agent_id, 'new_status': status},
            get_request_ip()
        )
        
        return jsonify({
            'message': 'Agent status updated',
            'agent': agent.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
