from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from datetime import datetime
from models import db, Delivery, Agent, Client, Tour
from utils import (
    role_required, upload_image_to_cloudinary,
    validate_delivery_distance, log_activity, get_request_ip,
    paginate_query, send_sms
)
from sqlalchemy import desc, func

deliveries_bp = Blueprint('deliveries', __name__)


@deliveries_bp.route('/record', methods=['POST'])
@jwt_required()
@role_required('agent')
def record_delivery():
    """
    Enregistrer une nouvelle livraison
    ---
    tags:
      - Deliveries
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          required:
            - client_id
            - quantities
            - amount
            - gps_latitude
            - gps_longitude
          properties:
            client_id:
              type: integer
            quantities:
              type: object
            amount:
              type: number
            gps_latitude:
              type: number
            gps_longitude:
              type: number
            tour_id:
              type: integer
            photo:
              type: string
            signature:
              type: string
            notes:
              type: string
    responses:
      201:
        description: Livraison enregistrée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        
        # Récupérer l'agent
        agent = Agent.query.filter_by(user_id=user_id).first()
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        data = request.get_json()
        
        # Validation
        required_fields = ['client_id', 'quantities', 'amount', 'gps_latitude', 'gps_longitude']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'{field} is required'}), 400
        
        # Vérifier le client
        client = Client.query.get(data['client_id'])
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        # Valider la distance
        delivery_gps = (float(data['gps_latitude']), float(data['gps_longitude']))
        client_gps = (client.gps_latitude, client.gps_longitude)
        
        distance_validation = validate_delivery_distance(delivery_gps, client_gps)
        
        if not distance_validation['valid']:
            return jsonify({
                'error': 'Delivery location too far from client',
                'distance': distance_validation['distance'],
                'max_allowed': 2
            }), 400
        
        # Créer la livraison
        delivery = Delivery(
            tour_id=data.get('tour_id') or agent.current_tour_id,
            agent_id=agent.id,
            client_id=data['client_id'],
            order_id=data.get('order_id'),
            amount=float(data['amount']),
            gps_latitude=float(data['gps_latitude']),
            gps_longitude=float(data['gps_longitude']),
            distance_from_client=distance_validation['distance'],
            status='completed',
            start_time=datetime.utcnow(),
            end_time=datetime.utcnow(),
            notes=data.get('notes'),
            synced_from_offline=data.get('synced_from_offline', False)
        )
        
        # Enregistrer les quantités
        delivery.set_quantities(data['quantities'])
        
        db.session.add(delivery)
        db.session.flush()
        
        # Upload photo si fournie
        if 'photo' in data and data['photo']:
            # Si c'est une URL Cloudinary déjà uploadée (hors ligne)
            delivery.photo_url = data['photo']
        
        # Upload signature si fournie
        if 'signature' in data and data['signature']:
            delivery.signature_url = data['signature']
        
        # Mettre à jour la tournée
        if delivery.tour_id:
            tour = Tour.query.get(delivery.tour_id)
            if tour:
                tour.total_deliveries += 1
                tour.total_amount += delivery.amount
        
        db.session.commit()
        
        # Envoyer SMS au client
        send_sms(
            client.user.phone,
            f"Livraison ESSIVI confirmée. Montant: {data['amount']} FCFA. Merci!"
        )
        
        log_activity(
            user_id,
            'delivery_recorded',
            delivery.to_dict(),
            get_request_ip()
        )
        
        return jsonify({
            'message': 'Delivery recorded successfully',
            'delivery': delivery.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@deliveries_bp.route('/sync-offline', methods=['POST'])
@jwt_required()
@role_required('agent')
def sync_offline_deliveries():
    """
    Synchroniser les livraisons hors ligne
    ---
    tags:
      - Deliveries
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            deliveries:
              type: array
              items:
                type: object
    responses:
      200:
        description: Livraisons synchronisées
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.filter_by(user_id=user_id).first()
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        data = request.get_json()
        deliveries_data = data.get('deliveries', [])
        
        synced = []
        failed = []
        
        for delivery_data in deliveries_data:
            try:
                delivery_data['synced_from_offline'] = True
                
                # Utiliser la route record_delivery logique
                client = Client.query.get(delivery_data['client_id'])
                if not client:
                    failed.append({
                        'data': delivery_data,
                        'error': 'Client not found'
                    })
                    continue
                
                delivery = Delivery(
                    tour_id=delivery_data.get('tour_id') or agent.current_tour_id,
                    agent_id=agent.id,
                    client_id=delivery_data['client_id'],
                    amount=float(delivery_data['amount']),
                    gps_latitude=float(delivery_data['gps_latitude']),
                    gps_longitude=float(delivery_data['gps_longitude']),
                    photo_url=delivery_data.get('photo_url'),
                    signature_url=delivery_data.get('signature_url'),
                    status='completed',
                    synced_from_offline=True,
                    created_at=datetime.fromisoformat(delivery_data.get('created_at', datetime.utcnow().isoformat()))
                )
                
                delivery.set_quantities(delivery_data['quantities'])
                db.session.add(delivery)
                synced.append(delivery_data)
                
            except Exception as e:
                failed.append({
                    'data': delivery_data,
                    'error': str(e)
                })
        
        db.session.commit()
        
        return jsonify({
            'message': f'{len(synced)} deliveries synced, {len(failed)} failed',
            'synced': len(synced),
            'failed': failed
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@deliveries_bp.route('/', methods=['GET'])
@jwt_required()
def get_deliveries():
    """
    Liste des livraisons avec filtres
    ---
    tags:
      - Deliveries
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
      - name: agent_id
        in: query
        type: integer
      - name: client_id
        in: query
        type: integer
      - name: date_from
        in: query
        type: string
      - name: date_to
        in: query
        type: string
    responses:
      200:
        description: Liste des livraisons
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status = request.args.get('status')
        agent_id = request.args.get('agent_id', type=int)
        client_id = request.args.get('client_id', type=int)
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        
        query = Delivery.query.order_by(desc(Delivery.created_at))
        
        # Filtres selon le rôle
        if claims.get('role') == 'agent':
            agent = Agent.query.filter_by(user_id=user_id).first()
            query = query.filter_by(agent_id=agent.id)
        elif claims.get('role') == 'client':
            client = Client.query.filter_by(user_id=user_id).first()
            query = query.filter_by(client_id=client.id)
        
        if status:
            query = query.filter_by(status=status)
        
        if agent_id:
            query = query.filter_by(agent_id=agent_id)
        
        if client_id:
            query = query.filter_by(client_id=client_id)
        
        if date_from:
            date_from_obj = datetime.strptime(date_from, '%Y-%m-%d')
            query = query.filter(Delivery.created_at >= date_from_obj)
        
        if date_to:
            date_to_obj = datetime.strptime(date_to, '%Y-%m-%d')
            query = query.filter(Delivery.created_at <= date_to_obj)
        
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


@deliveries_bp.route('/<int:delivery_id>', methods=['GET'])
@jwt_required()
def get_delivery(delivery_id):
    """
    Détails d'une livraison
    ---
    tags:
      - Deliveries
    security:
      - Bearer: []
    """
    try:
        delivery = Delivery.query.get(delivery_id)
        
        if not delivery:
            return jsonify({'error': 'Delivery not found'}), 404
        
        return jsonify(delivery.to_dict()), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@deliveries_bp.route('/<int:delivery_id>/rate', methods=['POST'])
@jwt_required()
@role_required('client')
def rate_delivery(delivery_id):
    """
    Noter une livraison (client uniquement)
    ---
    tags:
      - Deliveries
    security:
      - Bearer: []
    parameters:
      - name: delivery_id
        in: path
        type: integer
        required: true
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            rating:
              type: integer
              minimum: 1
              maximum: 5
            feedback:
              type: string
    responses:
      200:
        description: Notation enregistrée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        client = Client.query.filter_by(user_id=user_id).first()
        
        if not client:
            return jsonify({'error': 'Client not found'}), 404
        
        delivery = Delivery.query.get(delivery_id)
        
        if not delivery:
            return jsonify({'error': 'Delivery not found'}), 404
        
        if delivery.client_id != client.id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        data = request.get_json()
        rating = data.get('rating')
        feedback = data.get('feedback')
        
        if not rating or rating < 1 or rating > 5:
            return jsonify({'error': 'Rating must be between 1 and 5'}), 400
        
        delivery.rating = rating
        delivery.client_feedback = feedback
        
        db.session.commit()
        
        return jsonify({
            'message': 'Rating recorded successfully',
            'delivery': delivery.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@deliveries_bp.route('/start-tour', methods=['POST'])
@jwt_required()
@role_required('agent')
def start_tour():
    """
    Démarrer une nouvelle tournée
    ---
    tags:
      - Deliveries
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        schema:
          type: object
          properties:
            gps_latitude:
              type: number
            gps_longitude:
              type: number
            notes:
              type: string
    responses:
      201:
        description: Tournée démarrée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.filter_by(user_id=user_id).first()
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        # Vérifier qu'il n'y a pas de tournée active
        active_tour = Tour.query.filter_by(agent_id=agent.id, status='active').first()
        if active_tour:
            return jsonify({'error': 'Tour already active'}), 400
        
        data = request.get_json() or {}
        
        tour = Tour(
            agent_id=agent.id,
            start_time=datetime.utcnow(),
            status='active',
            start_gps_lat=data.get('gps_latitude'),
            start_gps_lng=data.get('gps_longitude'),
            notes=data.get('notes')
        )
        
        db.session.add(tour)
        db.session.flush()
        
        agent.current_tour_id = tour.id
        agent.is_available = False
        
        db.session.commit()
        
        log_activity(user_id, 'tour_started', tour.to_dict(), get_request_ip())
        
        return jsonify({
            'message': 'Tour started successfully',
            'tour': tour.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@deliveries_bp.route('/end-tour', methods=['POST'])
@jwt_required()
@role_required('agent')
def end_tour():
    """
    Terminer la tournée en cours
    ---
    tags:
      - Deliveries
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        schema:
          type: object
          properties:
            gps_latitude:
              type: number
            gps_longitude:
              type: number
    responses:
      200:
        description: Tournée terminée
    """
    try:
        user_id = int(get_jwt_identity())

        claims = get_jwt()
        agent = Agent.query.filter_by(user_id=user_id).first()
        
        if not agent:
            return jsonify({'error': 'Agent not found'}), 404
        
        if not agent.current_tour_id:
            return jsonify({'error': 'No active tour'}), 400
        
        tour = Tour.query.get(agent.current_tour_id)
        if not tour:
            return jsonify({'error': 'Tour not found'}), 404
        
        data = request.get_json() or {}
        
        tour.end_time = datetime.utcnow()
        tour.status = 'completed'
        tour.end_gps_lat = data.get('gps_latitude')
        tour.end_gps_lng = data.get('gps_longitude')
        
        agent.current_tour_id = None
        agent.is_available = True
        
        db.session.commit()
        
        log_activity(user_id, 'tour_ended', tour.to_dict(), get_request_ip())
        
        return jsonify({
            'message': 'Tour ended successfully',
            'tour': tour.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
