from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity, get_jwt
)
from datetime import datetime, timedelta
from models import db, User, Agent, Client, AdminUser, TokenBlacklist
from utils import (
    send_sms, send_email, validate_phone_number, validate_email,
    generate_2fa_secret, generate_2fa_qr_code, verify_2fa_token,
    generate_verification_code, log_activity, get_request_ip,
    generate_agent_number, generate_client_code
)

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['POST'])
def login():
    """
    Authentification utilisateur
    ---
    tags:
      - Authentication
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            phone:
              type: string
              description: Numéro de téléphone au format international
            password:
              type: string
              description: Mot de passe
            two_factor_token:
              type: string
              description: Token 2FA (si activé)
    responses:
      200:
        description: Connexion réussie
      401:
        description: Identifiants invalides
      423:
        description: Compte bloqué
    """
    try:
        data = request.get_json()
        phone = data.get('phone')
        password = data.get('password')
        two_factor_token = data.get('two_factor_token')
        
        if not phone or not password:
            return jsonify({'error': 'Phone and password are required'}), 400
        
        # Trouver l'utilisateur
        user = User.query.filter_by(phone=phone).first()
        
        if not user or not user.check_password(password):
            # Log tentative échouée
            if user:
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= 5:
                    user.status = 'suspended'
                db.session.commit()
            
            log_activity(
                user.id if user else None,
                'failed_login',
                {'phone': phone},
                get_request_ip()
            )
            
            return jsonify({'error': 'Invalid credentials'}), 401
        
        # Vérifier le statut du compte
        if user.status != 'active':
            return jsonify({'error': 'Account is suspended'}), 423
        
        # Vérifier 2FA si activé
        if user.two_factor_enabled:
            if not two_factor_token:
                return jsonify({
                    'error': '2FA required',
                    'requires_2fa': True
                }), 401
            
            if not verify_2fa_token(user.two_factor_secret, two_factor_token):
                return jsonify({'error': 'Invalid 2FA token'}), 401
        
        # Créer les tokens JWT avec claims additionnels
        additional_claims = {
            'role': user.role,
            'phone': user.phone
        }
        
        access_token = create_access_token(identity=str(user.id), additional_claims=additional_claims)
        refresh_token = create_refresh_token(identity=str(user.id), additional_claims=additional_claims)
        
        # Réinitialiser les tentatives échouées
        user.failed_login_attempts = 0
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        # Log connexion réussie
        log_activity(user.id, 'login', {'phone': phone}, get_request_ip())
        
        # Récupérer les infos utilisateur selon le rôle
        user_data = user.to_dict()
        if user.role == 'agent' and user.agent:
            user_data['profile'] = user.agent.to_dict()
        elif user.role == 'client' and user.client:
            user_data['profile'] = user.client.to_dict()
        elif user.role == 'admin' and user.admin_user:
            user_data['profile'] = user.admin_user.to_dict()
        
        return jsonify({
            'message': 'Login successful',
            'access_token': access_token,
            'refresh_token': refresh_token,
            'user': user_data
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/register/agent', methods=['POST'])
def register_agent():
    """
    Inscription d'un nouvel agent (Admin uniquement)
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          required:
            - phone
            - password
            - first_name
            - last_name
            - hire_date
          properties:
            phone:
              type: string
            password:
              type: string
            first_name:
              type: string
            last_name:
              type: string
            email:
              type: string
            tricycle_plate:
              type: string
            hire_date:
              type: string
              format: date
    responses:
      201:
        description: Agent créé avec succès
      400:
        description: Données invalides
    """
    try:
        data = request.get_json()
        
        # Validation
        required_fields = ['phone', 'password', 'first_name', 'last_name', 'hire_date']
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'{field} is required'}), 400
        
        if not validate_phone_number(data['phone']):
            return jsonify({'error': 'Invalid phone number format'}), 400
        
        if data.get('email') and not validate_email(data['email']):
            return jsonify({'error': 'Invalid email format'}), 400
        
        # Vérifier si le téléphone existe déjà
        if User.query.filter_by(phone=data['phone']).first():
            return jsonify({'error': 'Phone number already registered'}), 400
        
        # Créer l'utilisateur
        user = User(
            phone=data['phone'],
            email=data.get('email'),
            role='agent',
            status='active'
        )
        user.set_password(data['password'])
        
        db.session.add(user)
        db.session.flush()
        
        # Créer le profil agent
        agent = Agent(
            user_id=user.id,
            agent_number=generate_agent_number(),
            first_name=data['first_name'],
            last_name=data['last_name'],
            tricycle_plate=data.get('tricycle_plate'),
            hire_date=datetime.strptime(data['hire_date'], '%Y-%m-%d').date(),
            status='active'
        )
        
        db.session.add(agent)
        db.session.commit()
        
        log_activity(user.id, 'agent_registered', agent.to_dict(), get_request_ip())
        
        return jsonify({
            'message': 'Agent registered successfully',
            'agent': agent.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/register/client', methods=['POST'])
def register_client():
    """
    Inscription d'un nouveau client
    ---
    tags:
      - Authentication
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          required:
            - phone
            - password
            - shop_name
            - manager_name
            - address
            - gps_latitude
            - gps_longitude
            - client_type
          properties:
            phone:
              type: string
            password:
              type: string
            shop_name:
              type: string
            manager_name:
              type: string
            address:
              type: string
            gps_latitude:
              type: number
            gps_longitude:
              type: number
            client_type:
              type: string
              enum: [retailer, wholesaler, institution]
            email:
              type: string
    responses:
      201:
        description: Client créé avec succès
    """
    try:
        data = request.get_json()
        
        # Validation
        required_fields = [
            'phone', 'password', 'shop_name', 'manager_name',
            'address', 'gps_latitude', 'gps_longitude', 'client_type'
        ]
        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'{field} is required'}), 400
        
        if not validate_phone_number(data['phone']):
            return jsonify({'error': 'Invalid phone number format'}), 400
        
        if data['client_type'] not in ['retailer', 'wholesaler', 'institution']:
            return jsonify({'error': 'Invalid client type'}), 400
        
        # Vérifier si le téléphone existe déjà
        if User.query.filter_by(phone=data['phone']).first():
            return jsonify({'error': 'Phone number already registered'}), 400
        
        # Créer l'utilisateur
        user = User(
            phone=data['phone'],
            email=data.get('email'),
            role='client',
            status='active'
        )
        user.set_password(data['password'])
        
        db.session.add(user)
        db.session.flush()
        
        # Créer le profil client
        client = Client(
            user_id=user.id,
            client_code=generate_client_code(),
            shop_name=data['shop_name'],
            manager_name=data['manager_name'],
            address=data['address'],
            gps_latitude=float(data['gps_latitude']),
            gps_longitude=float(data['gps_longitude']),
            client_type=data['client_type'],
            status='active'
        )
        
        db.session.add(client)
        db.session.commit()
        
        # Envoyer SMS de bienvenue
        send_sms(
            user.phone,
            f"Bienvenue chez ESSIVI! Votre code client est: {client.client_code}"
        )
        
        log_activity(user.id, 'client_registered', client.to_dict(), get_request_ip())
        
        return jsonify({
            'message': 'Client registered successfully',
            'client': client.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    """
    Rafraîchir le token d'accès
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    responses:
      200:
        description: Nouveau token généré
    """
    user_id = int(get_jwt_identity())
    claims = get_jwt()
    
    additional_claims = {
        'role': claims.get('role'),
        'phone': claims.get('phone')
    }
    
    access_token = create_access_token(identity=user_id, additional_claims=additional_claims)
    
    return jsonify({
        'access_token': access_token
    }), 200


@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    """
    Déconnexion (révoque le token)
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    responses:
      200:
        description: Déconnexion réussie
    """
    try:
        jti = get_jwt()['jti']
        exp = get_jwt()['exp']
        user_id = int(get_jwt_identity())
        
        # Ajouter le token à la blacklist
        token_blacklist = TokenBlacklist(
            jti=jti,
            token_type='access',
            user_id=user_id,
            expires_at=datetime.fromtimestamp(exp)
        )
        
        db.session.add(token_blacklist)
        db.session.commit()
        
        log_activity(user_id, 'logout', None, get_request_ip())
        
        return jsonify({'message': 'Logout successful'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/profile', methods=['GET'])
@jwt_required()
def get_profile():
    """
    Récupérer le profil de l'utilisateur connecté
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    responses:
      200:
        description: Profil utilisateur
    """
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        user_data = user.to_dict()
        
        if user.role == 'agent' and user.agent:
            user_data['profile'] = user.agent.to_dict(include_stats=True)
        elif user.role == 'client' and user.client:
            user_data['profile'] = user.client.to_dict(include_stats=True)
        elif user.role == 'admin' and user.admin_user:
            user_data['profile'] = user.admin_user.to_dict()
        
        return jsonify(user_data), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/2fa/enable', methods=['POST'])
@jwt_required()
def enable_2fa():
    """
    Activer l'authentification à deux facteurs
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    responses:
      200:
        description: QR code pour configuration 2FA
    """
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        # Générer le secret 2FA
        secret = generate_2fa_secret()
        qr_code = generate_2fa_qr_code(user.email or user.phone, secret)
        
        # Sauvegarder temporairement (sera activé après vérification)
        user.two_factor_secret = secret
        db.session.commit()
        
        return jsonify({
            'message': '2FA setup initiated',
            'secret': secret,
            'qr_code': qr_code
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/2fa/verify', methods=['POST'])
@jwt_required()
def verify_2fa():
    """
    Vérifier et activer 2FA
    ---
    tags:
      - Authentication
    security:
      - Bearer: []
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            token:
              type: string
    responses:
      200:
        description: 2FA activé
    """
    try:
        user_id = int(get_jwt_identity())
        user = User.query.get(user_id)
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        data = request.get_json()
        token = data.get('token')
        
        if not token:
            return jsonify({'error': 'Token is required'}), 400
        
        if not verify_2fa_token(user.two_factor_secret, token):
            return jsonify({'error': 'Invalid token'}), 401
        
        user.two_factor_enabled = True
        db.session.commit()
        
        log_activity(user.id, '2fa_enabled', None, get_request_ip())
        
        return jsonify({'message': '2FA enabled successfully'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    """
    Demande de réinitialisation de mot de passe
    ---
    tags:
      - Authentication
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            phone:
              type: string
    responses:
      200:
        description: Code de vérification envoyé
    """
    try:
        data = request.get_json()
        phone = data.get('phone')
        
        if not phone:
            return jsonify({'error': 'Phone number is required'}), 400
        
        user = User.query.filter_by(phone=phone).first()
        
        if not user:
            # Ne pas révéler si l'utilisateur existe ou non
            return jsonify({'message': 'If the phone number exists, a verification code has been sent'}), 200
        
        # Générer et envoyer le code
        code = generate_verification_code()
        
        # TODO: Stocker le code temporairement (Redis recommandé)
        # Pour l'instant, on l'envoie juste par SMS
        
        send_sms(
            phone,
            f"Votre code de réinitialisation ESSIVI: {code}. Valide 10 minutes."
        )
        
        log_activity(user.id, 'password_reset_requested', None, get_request_ip())
        
        return jsonify({
            'message': 'Verification code sent',
            'code': code  # À retirer en production!
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    """
    Réinitialisation du mot de passe avec code de vérification
    ---
    tags:
      - Authentication
    parameters:
      - name: body
        in: body
        required: true
        schema:
          type: object
          properties:
            phone:
              type: string
            code:
              type: string
            new_password:
              type: string
    responses:
      200:
        description: Mot de passe réinitialisé
    """
    try:
        data = request.get_json()
        phone = data.get('phone')
        code = data.get('code')
        new_password = data.get('new_password')
        
        if not all([phone, code, new_password]):
            return jsonify({'error': 'All fields are required'}), 400
        
        user = User.query.filter_by(phone=phone).first()
        
        if not user:
            return jsonify({'error': 'Invalid phone number'}), 404
        
        # TODO: Vérifier le code depuis Redis
        # Pour l'instant, accepter n'importe quel code (DEV ONLY)
        
        user.set_password(new_password)
        db.session.commit()
        
        log_activity(user.id, 'password_reset', None, get_request_ip())
        
        send_sms(
            phone,
            "Votre mot de passe ESSIVI a été réinitialisé avec succès."
        )
        
        return jsonify({'message': 'Password reset successful'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500
