from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import json

db = SQLAlchemy()


class User(db.Model):
    """Modèle utilisateur de base"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)
    phone = db.Column(db.String(20), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # agent, client, admin
    status = db.Column(db.String(20), default='active')  # active, inactive, suspended
    two_factor_enabled = db.Column(db.Boolean, default=False)
    two_factor_secret = db.Column(db.String(32), nullable=True)
    failed_login_attempts = db.Column(db.Integer, default=0)
    last_login = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    agent = db.relationship('Agent', backref='user', uselist=False, cascade='all, delete-orphan')
    client = db.relationship('Client', backref='user', uselist=False, cascade='all, delete-orphan')
    admin_user = db.relationship('AdminUser', backref='user', uselist=False, cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def to_dict(self):
        return {
            'id': self.id,
            'email': self.email,
            'phone': self.phone,
            'role': self.role,
            'status': self.status,
            'two_factor_enabled': self.two_factor_enabled,
            'last_login': self.last_login.isoformat() if self.last_login else None,
            'created_at': self.created_at.isoformat()
        }


class Agent(db.Model):
    """Modèle agent/livreur"""
    __tablename__ = 'agents'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    agent_number = db.Column(db.String(20), unique=True, nullable=False, index=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    tricycle_plate = db.Column(db.String(20), unique=True, nullable=True)
    photo_url = db.Column(db.String(500), nullable=True)
    hire_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default='active')  # active, on_leave, suspended, terminated
    current_tour_id = db.Column(db.Integer, nullable=True)
    is_available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    deliveries = db.relationship('Delivery', backref='agent', lazy='dynamic')
    tours = db.relationship('Tour', backref='agent', lazy='dynamic')
    
    def to_dict(self, include_stats=False):
        data = {
            'id': self.id,
            'user_id': self.user_id,
            'agent_number': self.agent_number,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'full_name': f"{self.first_name} {self.last_name}",
            'tricycle_plate': self.tricycle_plate,
            'photo_url': self.photo_url,
            'hire_date': self.hire_date.isoformat() if self.hire_date else None,
            'status': self.status,
            'is_available': self.is_available,
            'phone': self.user.phone if self.user else None,
            'email': self.user.email if self.user else None
        }
        
        if include_stats:
            total_deliveries = self.deliveries.filter_by(status='completed').count()
            total_amount = db.session.query(db.func.sum(Delivery.amount)).filter(
                Delivery.agent_id == self.id,
                Delivery.status == 'completed'
            ).scalar() or 0
            
            data['stats'] = {
                'total_deliveries': total_deliveries,
                'total_amount': float(total_amount)
            }
        
        return data


class Client(db.Model):
    """Modèle client/point de vente"""
    __tablename__ = 'clients'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    client_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    shop_name = db.Column(db.String(200), nullable=False)
    manager_name = db.Column(db.String(200), nullable=False)
    address = db.Column(db.Text, nullable=False)
    gps_latitude = db.Column(db.Float, nullable=False)
    gps_longitude = db.Column(db.Float, nullable=False)
    client_type = db.Column(db.String(20), nullable=False)  # retailer, wholesaler, institution
    photo_url = db.Column(db.String(500), nullable=True)
    credit_balance = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='active')  # active, inactive, suspended
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    deliveries = db.relationship('Delivery', backref='client', lazy='dynamic')
    orders = db.relationship('Order', backref='client', lazy='dynamic')
    
    def to_dict(self, include_stats=False):
        data = {
            'id': self.id,
            'user_id': self.user_id,
            'client_code': self.client_code,
            'shop_name': self.shop_name,
            'manager_name': self.manager_name,
            'address': self.address,
            'gps_latitude': self.gps_latitude,
            'gps_longitude': self.gps_longitude,
            'client_type': self.client_type,
            'photo_url': self.photo_url,
            'credit_balance': float(self.credit_balance),
            'status': self.status,
            'phone': self.user.phone if self.user else None,
            'email': self.user.email if self.user else None
        }
        
        if include_stats:
            total_orders = self.orders.count()
            total_deliveries = self.deliveries.filter_by(status='completed').count()
            total_amount = db.session.query(db.func.sum(Delivery.amount)).filter(
                Delivery.client_id == self.id,
                Delivery.status == 'completed'
            ).scalar() or 0
            
            avg_amount = total_amount / total_deliveries if total_deliveries > 0 else 0
            
            data['stats'] = {
                'total_orders': total_orders,
                'total_deliveries': total_deliveries,
                'total_amount': float(total_amount),
                'average_order_amount': float(avg_amount)
            }
        
        return data


class Tour(db.Model):
    """Modèle tournée"""
    __tablename__ = 'tours'
    
    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id'), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    end_time = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default='active')  # active, completed, cancelled
    start_gps_lat = db.Column(db.Float, nullable=True)
    start_gps_lng = db.Column(db.Float, nullable=True)
    end_gps_lat = db.Column(db.Float, nullable=True)
    end_gps_lng = db.Column(db.Float, nullable=True)
    total_deliveries = db.Column(db.Integer, default=0)
    total_amount = db.Column(db.Float, default=0.0)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relations
    deliveries = db.relationship('Delivery', backref='tour', lazy='dynamic')
    
    def to_dict(self):
        return {
            'id': self.id,
            'agent_id': self.agent_id,
            'agent_name': f"{self.agent.first_name} {self.agent.last_name}" if self.agent else None,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'status': self.status,
            'total_deliveries': self.total_deliveries,
            'total_amount': float(self.total_amount),
            'notes': self.notes
        }


class Delivery(db.Model):
    """Modèle livraison"""
    __tablename__ = 'deliveries'
    
    id = db.Column(db.Integer, primary_key=True)
    tour_id = db.Column(db.Integer, db.ForeignKey('tours.id'), nullable=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id'), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey('clients.id'), nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True)
    
    # Quantités (JSON stockant les détails par type d'eau)
    quantities = db.Column(db.Text, nullable=False)  # JSON: {"vitale": 10, "voltic": 5, "autres": 2}
    amount = db.Column(db.Float, nullable=False)
    
    # GPS et preuve
    gps_latitude = db.Column(db.Float, nullable=False)
    gps_longitude = db.Column(db.Float, nullable=False)
    distance_from_client = db.Column(db.Float, nullable=True)  # en mètres
    photo_url = db.Column(db.String(500), nullable=True)
    signature_url = db.Column(db.String(500), nullable=True)
    
    # Status et timing
    status = db.Column(db.String(20), default='pending')  # pending, completed, validated, cancelled
    start_time = db.Column(db.DateTime, nullable=True)
    end_time = db.Column(db.DateTime, nullable=True)
    validated_at = db.Column(db.DateTime, nullable=True)
    validated_by = db.Column(db.Integer, nullable=True)
    
    # Notation client
    rating = db.Column(db.Integer, nullable=True)  # 1-5
    client_feedback = db.Column(db.Text, nullable=True)
    
    # Metadata
    notes = db.Column(db.Text, nullable=True)
    synced_from_offline = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_quantities(self):
        return json.loads(self.quantities) if self.quantities else {}
    
    def set_quantities(self, quantities_dict):
        self.quantities = json.dumps(quantities_dict)
    
    def to_dict(self):
        return {
            'id': self.id,
            'tour_id': self.tour_id,
            'agent_id': self.agent_id,
            'agent_name': f"{self.agent.first_name} {self.agent.last_name}" if self.agent else None,
            'client_id': self.client_id,
            'client_name': self.client.shop_name if self.client else None,
            'order_id': self.order_id,
            'quantities': self.get_quantities(),
            'amount': float(self.amount),
            'gps_latitude': self.gps_latitude,
            'gps_longitude': self.gps_longitude,
            'distance_from_client': self.distance_from_client,
            'photo_url': self.photo_url,
            'signature_url': self.signature_url,
            'status': self.status,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'validated_at': self.validated_at.isoformat() if self.validated_at else None,
            'rating': self.rating,
            'client_feedback': self.client_feedback,
            'notes': self.notes,
            'created_at': self.created_at.isoformat()
        }


class Order(db.Model):
    """Modèle commande"""
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey('clients.id'), nullable=False)
    agent_id = db.Column(db.Integer, db.ForeignKey('agents.id'), nullable=True)
    
    quantities = db.Column(db.Text, nullable=False)  # JSON
    preferred_time = db.Column(db.DateTime, nullable=True)
    delivery_address = db.Column(db.Text, nullable=True)
    delivery_gps_lat = db.Column(db.Float, nullable=True)
    delivery_gps_lng = db.Column(db.Float, nullable=True)
    
    status = db.Column(db.String(20), default='pending')  # pending, assigned, in_progress, delivered, cancelled
    estimated_time = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    
    assigned_at = db.Column(db.DateTime, nullable=True)
    assigned_by = db.Column(db.Integer, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    deliveries = db.relationship('Delivery', backref='order', lazy='dynamic')
    
    def get_quantities(self):
        return json.loads(self.quantities) if self.quantities else {}
    
    def set_quantities(self, quantities_dict):
        self.quantities = json.dumps(quantities_dict)
    
    def to_dict(self):
        return {
            'id': self.id,
            'client_id': self.client_id,
            'client_name': self.client.shop_name if self.client else None,
            'agent_id': self.agent_id,
            'agent_name': f"{self.agent.first_name} {self.agent.last_name}" if self.agent else None,
            'quantities': self.get_quantities(),
            'preferred_time': self.preferred_time.isoformat() if self.preferred_time else None,
            'delivery_address': self.delivery_address,
            'status': self.status,
            'estimated_time': self.estimated_time.isoformat() if self.estimated_time else None,
            'notes': self.notes,
            'created_at': self.created_at.isoformat()
        }


class AdminUser(db.Model):
    """Modèle administrateur"""
    __tablename__ = 'admin_users'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # super_admin, manager, supervisor
    permissions = db.Column(db.Text, nullable=True)  # JSON
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_permissions(self):
        return json.loads(self.permissions) if self.permissions else []
    
    def set_permissions(self, permissions_list):
        self.permissions = json.dumps(permissions_list)
    
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'full_name': f"{self.first_name} {self.last_name}",
            'role': self.role,
            'permissions': self.get_permissions(),
            'phone': self.user.phone if self.user else None,
            'email': self.user.email if self.user else None
        }


class Payment(db.Model):
    """Modèle paiement"""
    __tablename__ = 'payments'
    
    id = db.Column(db.Integer, primary_key=True)
    delivery_id = db.Column(db.Integer, db.ForeignKey('deliveries.id'), nullable=True)
    amount = db.Column(db.Float, nullable=False)
    method = db.Column(db.String(20), nullable=False)  # cash, mobile_money, credit
    status = db.Column(db.String(20), default='pending')  # pending, completed, failed, refunded
    transaction_id = db.Column(db.String(100), unique=True, nullable=True)
    reference = db.Column(db.String(100), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relations
    delivery = db.relationship('Delivery', backref='payments')
    
    def to_dict(self):
        return {
            'id': self.id,
            'delivery_id': self.delivery_id,
            'amount': float(self.amount),
            'method': self.method,
            'status': self.status,
            'transaction_id': self.transaction_id,
            'reference': self.reference,
            'notes': self.notes,
            'created_at': self.created_at.isoformat()
        }


class SystemSettings(db.Model):
    """Modèle paramètres système"""
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(200), default='ESSIVI-Sarl')
    logo_url = db.Column(db.String(500), nullable=True)
    currency = db.Column(db.String(10), default='FCFA')
    timezone = db.Column(db.String(50), default='Africa/Porto-Novo')
    delivery_settings = db.Column(db.Text, nullable=True)  # JSON
    notification_settings = db.Column(db.Text, nullable=True)  # JSON
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def get_delivery_settings(self):
        return json.loads(self.delivery_settings) if self.delivery_settings else {}
    
    def set_delivery_settings(self, settings_dict):
        self.delivery_settings = json.dumps(settings_dict)
    
    def get_notification_settings(self):
        return json.loads(self.notification_settings) if self.notification_settings else {}
    
    def set_notification_settings(self, settings_dict):
        self.notification_settings = json.dumps(settings_dict)
    
    def to_dict(self):
        return {
            'id': self.id,
            'company_name': self.company_name,
            'logo_url': self.logo_url,
            'currency': self.currency,
            'timezone': self.timezone,
            'delivery_settings': self.get_delivery_settings(),
            'notification_settings': self.get_notification_settings()
        }


class TokenBlacklist(db.Model):
    """Modèle pour tokens révoqués (logout)"""
    __tablename__ = 'token_blacklist'
    
    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(36), nullable=False, unique=True, index=True)
    token_type = db.Column(db.String(10), nullable=False)  # access, refresh
    user_id = db.Column(db.Integer, nullable=False)
    revoked_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    
    def to_dict(self):
        return {
            'jti': self.jti,
            'token_type': self.token_type,
            'user_id': self.user_id,
            'revoked_at': self.revoked_at.isoformat()
        }
