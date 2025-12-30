"""
Utilitaires et fonctions helper pour l'application ESSIVI
"""
import os
import re
from functools import wraps
from datetime import datetime, timedelta
from flask import request, jsonify
from flask_jwt_extended import get_jwt_identity, get_jwt, verify_jwt_in_request
from werkzeug.utils import secure_filename
import cloudinary
import cloudinary.uploader
from twilio.rest import Client
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import smtplib
from geopy.distance import geodesic
import pyotp
import qrcode
import io
import base64
from pymongo import MongoClient
from config import Config

# Configuration Cloudinary
cloudinary.config(
    cloud_name=Config.CLOUDINARY_CLOUD_NAME,
    api_key=Config.CLOUDINARY_API_KEY,
    api_secret=Config.CLOUDINARY_API_SECRET
)

# Configuration Twilio
twilio_client = Client(Config.TWILIO_ACCOUNT_SID, Config.TWILIO_AUTH_TOKEN) if Config.TWILIO_ACCOUNT_SID else None

# Configuration MongoDB
mongo_client = MongoClient(Config.MONGODB_URL)
mongo_db = mongo_client[Config.MONGODB_DB_NAME]


def allowed_file(filename):
    """Vérifie si le fichier a une extension autorisée"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in Config.ALLOWED_EXTENSIONS


def upload_image_to_cloudinary(file, folder='essivi'):
    """
    Upload une image vers Cloudinary
    
    Args:
        file: Fichier image
        folder: Dossier de destination dans Cloudinary
        
    Returns:
        dict: {'success': bool, 'url': str, 'error': str}
    """
    try:
        if not file:
            return {'success': False, 'error': 'No file provided'}
        
        if not allowed_file(file.filename):
            return {'success': False, 'error': 'File type not allowed'}
        
        result = cloudinary.uploader.upload(
            file,
            folder=folder,
            resource_type='auto'
        )
        
        return {
            'success': True,
            'url': result['secure_url'],
            'public_id': result['public_id']
        }
    except Exception as e:
        return {'success': False, 'error': str(e)}


def delete_image_from_cloudinary(public_id):
    """Supprime une image de Cloudinary"""
    try:
        result = cloudinary.uploader.destroy(public_id)
        return result.get('result') == 'ok'
    except Exception as e:
        print(f"Error deleting from Cloudinary: {e}")
        return False


def send_sms(phone_number, message):
    """
    Envoie un SMS via Twilio
    
    Args:
        phone_number: Numéro de téléphone au format international
        message: Contenu du SMS
        
    Returns:
        dict: {'success': bool, 'error': str}
    """
    try:
        if not twilio_client:
            return {'success': False, 'error': 'Twilio not configured'}
        
        message = twilio_client.messages.create(
            body=message,
            from_=Config.TWILIO_PHONE_NUMBER,
            to=phone_number
        )
        
        return {'success': True, 'sid': message.sid}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def send_email(to_email, subject, body, html=False):
    """
    Envoie un email via SMTP
    
    Args:
        to_email: Email destinataire
        subject: Sujet de l'email
        body: Corps du message
        html: Si True, envoie en HTML
        
    Returns:
        dict: {'success': bool, 'error': str}
    """
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = Config.MAIL_DEFAULT_SENDER
        msg['To'] = to_email
        msg['Subject'] = subject
        
        if html:
            msg.attach(MIMEText(body, 'html'))
        else:
            msg.attach(MIMEText(body, 'plain'))
        
        with smtplib.SMTP(Config.MAIL_SERVER, Config.MAIL_PORT) as server:
            if Config.MAIL_USE_TLS:
                server.starttls()
            server.login(Config.MAIL_USERNAME, Config.MAIL_PASSWORD)
            server.send_message(msg)
        
        return {'success': True}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def calculate_distance(lat1, lon1, lat2, lon2):
    """
    Calcule la distance en mètres entre deux points GPS
    
    Args:
        lat1, lon1: Coordonnées du point 1
        lat2, lon2: Coordonnées du point 2
        
    Returns:
        float: Distance en mètres
    """
    try:
        point1 = (lat1, lon1)
        point2 = (lat2, lon2)
        distance = geodesic(point1, point2).meters
        return distance
    except Exception as e:
        print(f"Error calculating distance: {e}")
        return None


def validate_delivery_distance(delivery_gps, client_gps, max_distance=None):
    """
    Valide que la livraison est effectuée dans le rayon acceptable
    
    Args:
        delivery_gps: Tuple (lat, lon) de la livraison
        client_gps: Tuple (lat, lon) du client
        max_distance: Distance maximale en mètres (défaut: Config.MAX_DELIVERY_DISTANCE_METERS)
        
    Returns:
        dict: {'valid': bool, 'distance': float, 'message': str}
    """
    if max_distance is None:
        max_distance = Config.MAX_DELIVERY_DISTANCE_METERS
    
    distance = calculate_distance(
        delivery_gps[0], delivery_gps[1],
        client_gps[0], client_gps[1]
    )
    
    if distance is None:
        return {'valid': False, 'distance': None, 'message': 'Error calculating distance'}
    
    valid = distance <= max_distance
    
    return {
        'valid': valid,
        'distance': round(distance, 2),
        'message': f'Delivery is {distance:.2f}m from client location' if valid else f'Delivery too far: {distance:.2f}m (max: {max_distance}m)'
    }


def generate_2fa_secret():
    """Génère un secret pour l'authentification à deux facteurs"""
    return pyotp.random_base32()


def generate_2fa_qr_code(user_email, secret):
    """
    Génère un QR code pour la configuration 2FA
    
    Returns:
        str: QR code encodé en base64
    """
    try:
        totp = pyotp.TOTP(secret)
        uri = totp.provisioning_uri(
            name=user_email,
            issuer_name=Config.APP_NAME
        )
        
        qr = qrcode.QRCode(version=1, box_size=10, border=5)
        qr.add_data(uri)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        
        qr_base64 = base64.b64encode(buffer.getvalue()).decode()
        return f"data:image/png;base64,{qr_base64}"
    except Exception as e:
        print(f"Error generating QR code: {e}")
        return None


def verify_2fa_token(secret, token):
    """
    Vérifie un token 2FA
    
    Args:
        secret: Secret 2FA de l'utilisateur
        token: Token à vérifier (6 chiffres)
        
    Returns:
        bool: True si le token est valide
    """
    try:
        totp = pyotp.TOTP(secret)
        return totp.verify(token, valid_window=1)
    except Exception as e:
        print(f"Error verifying 2FA token: {e}")
        return False


def generate_verification_code():
    """Génère un code de vérification à 6 chiffres"""
    import random
    return str(random.randint(100000, 999999))


def validate_phone_number(phone):
    """Valide un numéro de téléphone au format international"""
    pattern = r'^\+?[1-9]\d{1,14}$'
    return re.match(pattern, phone) is not None


def validate_email(email):
    """Valide un email"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def log_activity(user_id, action, details=None, ip_address=None):
    """
    Enregistre une activité dans MongoDB
    
    Args:
        user_id: ID de l'utilisateur
        action: Type d'action
        details: Détails additionnels (dict)
        ip_address: Adresse IP
    """
    try:
        log_entry = {
            'user_id': user_id,
            'action': action,
            'details': details or {},
            'ip_address': ip_address,
            'timestamp': datetime.utcnow()
        }
        mongo_db.activity_logs.insert_one(log_entry)
    except Exception as e:
        print(f"Error logging activity: {e}")


def log_gps_track(agent_id, coordinates, tour_id=None):
    """
    Enregistre une trace GPS dans MongoDB
    
    Args:
        agent_id: ID de l'agent
        coordinates: Liste de coordonnées [(lat, lon, timestamp), ...]
        tour_id: ID de la tournée
    """
    try:
        track_entry = {
            'agent_id': agent_id,
            'tour_id': tour_id,
            'coordinates': [
                {'lat': coord[0], 'lon': coord[1], 'timestamp': coord[2]}
                for coord in coordinates
            ],
            'created_at': datetime.utcnow()
        }
        mongo_db.gps_tracks.insert_one(track_entry)
    except Exception as e:
        print(f"Error logging GPS track: {e}")


def log_system_event(event_type, message, severity='info'):
    """
    Enregistre un événement système dans MongoDB
    
    Args:
        event_type: Type d'événement
        message: Message
        severity: 'info', 'warning', 'error', 'critical'
    """
    try:
        log_entry = {
            'type': event_type,
            'message': message,
            'severity': severity,
            'timestamp': datetime.utcnow()
        }
        mongo_db.system_logs.insert_one(log_entry)
    except Exception as e:
        print(f"Error logging system event: {e}")


# Décorateurs pour l'autorisation

def role_required(*roles):
    """
    Décorateur pour vérifier le rôle de l'utilisateur
    
    Usage:
        @role_required('admin', 'manager')
        def some_function():
            pass
    
    Note: Ce décorateur doit être utilisé APRÈS @jwt_required()
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            claims = get_jwt()
            user_role = claims.get('role')
            
            if user_role not in roles:
                return jsonify({'error': 'Insufficient permissions'}), 403
            
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def admin_required(fn):
    """Décorateur pour requérir un rôle admin"""
    return role_required('admin')(fn)


def agent_required(fn):
    """Décorateur pour requérir un rôle agent"""
    return role_required('agent')(fn)


def client_required(fn):
    """Décorateur pour requérir un rôle client"""
    return role_required('client')(fn)


def get_request_ip():
    """Récupère l'adresse IP de la requête"""
    if request.environ.get('HTTP_X_FORWARDED_FOR'):
        return request.environ['HTTP_X_FORWARDED_FOR'].split(',')[0]
    return request.environ.get('REMOTE_ADDR', 'unknown')


def generate_agent_number():
    """Génère un numéro d'agent unique (format: AGT-XXXXX)"""
    import random
    return f"AGT-{random.randint(10000, 99999)}"


def generate_client_code():
    """Génère un code client unique (format: CLT-XXXXX)"""
    import random
    return f"CLT-{random.randint(10000, 99999)}"


def format_currency(amount, currency=None):
    """Formate un montant avec la devise"""
    if currency is None:
        currency = Config.CURRENCY
    return f"{amount:,.2f} {currency}"


def paginate_query(query, page=1, per_page=20):
    """
    Pagine une requête SQLAlchemy
    
    Returns:
        dict: {
            'items': [...],
            'total': int,
            'page': int,
            'per_page': int,
            'pages': int
        }
    """
    total = query.count()
    items = query.offset((page - 1) * per_page).limit(per_page).all()
    pages = (total + per_page - 1) // per_page
    
    return {
        'items': items,
        'total': total,
        'page': page,
        'per_page': per_page,
        'pages': pages
    }
