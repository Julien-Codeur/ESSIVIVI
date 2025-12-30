"""
Script d'initialisation de la base de données ESSIVI
"""
from app import create_app
from models import db, User, Agent, Client, AdminUser, SystemSettings
from datetime import date

def init_database():
    """Créer toutes les tables"""
    app = create_app()
    
    with app.app_context():
        print("Création des tables...")
        db.create_all()
        print("✓ Tables créées avec succès")
        
        # Vérifier si un admin existe et le supprimer s'il a un mauvais hash
        admin_exists = User.query.filter_by(role='admin').first()
        
        if admin_exists:
            print("\n⚠ Admin existant trouvé, recréation avec le bon mot de passe...")
            # Supprimer l'admin profile d'abord
            if admin_exists.admin_user:
                db.session.delete(admin_exists.admin_user)
            db.session.delete(admin_exists)
            db.session.commit()
        
        print("\nCréation du compte administrateur par défaut...")
        
        # Créer utilisateur admin
        admin_user = User(
            phone='+22997000000',
            email='admin@essivi.com',
            role='admin',
            status='active',
            two_factor_enabled=False
        )
        admin_user.set_password('Admin@2024')
        
        db.session.add(admin_user)
        db.session.flush()
        
        # Créer profil admin
        admin_profile = AdminUser(
            user_id=admin_user.id,
            first_name='Super',
            last_name='Admin',
            role='super_admin'
        )
        admin_profile.set_permissions([
            'manage_users',
            'manage_agents',
            'manage_clients',
            'manage_deliveries',
            'view_reports',
            'manage_settings',
            'view_logs'
        ])
        
        db.session.add(admin_profile)
        
        print("✓ Compte admin créé")
        print("\n📧 Email: admin@essivi.com")
        print("📱 Téléphone: +22997000000")
        print("🔑 Mot de passe: Admin@2024")
        print("\n⚠️  Changez ce mot de passe dès la première connexion!")
        
        # Créer paramètres système par défaut
        settings = SystemSettings.query.first()
        if not settings:
            print("\nCréation des paramètres système par défaut...")
            settings = SystemSettings(
                company_name='ESSIVI-Sarl',
                currency='FCFA',
                timezone='Africa/Porto-Novo'
            )
            settings.set_delivery_settings({
                'max_distance_meters': 2,
                'price_per_unit': 50,
                'units': ['vitale', 'voltic', 'autres']
            })
            settings.set_notification_settings({
                'sms_enabled': True,
                'email_enabled': True,
                'notify_on_delivery': True,
                'notify_on_order': True
            })
            
            db.session.add(settings)
            print("✓ Paramètres système créés")
        
        db.session.commit()
        print("\n✓ Initialisation terminée avec succès!\n")


def create_sample_data():
    """Créer des données d'exemple pour les tests"""
    app = create_app()
    
    with app.app_context():
        print("Création de données d'exemple...")
        
        # Supprimer les données existantes si elles existent
        existing_agent_user = User.query.filter_by(phone='+22997111111').first()
        if existing_agent_user:
            if existing_agent_user.agent:
                db.session.delete(existing_agent_user.agent)
            db.session.delete(existing_agent_user)
        
        existing_client_user = User.query.filter_by(phone='+22997222222').first()
        if existing_client_user:
            if existing_client_user.client:
                db.session.delete(existing_client_user.client)
            db.session.delete(existing_client_user)
        
        db.session.commit()
        
        # Agent d'exemple
        agent_user = User(
            phone='+22997111111',
            email='agent@essivi.com',
            role='agent',
            status='active'
        )
        agent_user.set_password('Agent@2024')
        db.session.add(agent_user)
        db.session.flush()
        
        agent = Agent(
            user_id=agent_user.id,
            agent_number='AGT-10001',
            first_name='Jean',
            last_name='Dupont',
            tricycle_plate='AB-1234-CD',
            hire_date=date.today(),
            status='active'
        )
        db.session.add(agent)
        
        # Client d'exemple
        client_user = User(
            phone='+22997222222',
            email='client@essivi.com',
            role='client',
            status='active'
        )
        client_user.set_password('Client@2024')
        db.session.add(client_user)
        db.session.flush()
        
        client = Client(
            user_id=client_user.id,
            client_code='CLT-20001',
            shop_name='Boutique Test',
            manager_name='Marie Martin',
            address='Cotonou, Bénin',
            gps_latitude=6.3702,
            gps_longitude=2.3912,
            client_type='retailer',
            status='active'
        )
        db.session.add(client)
        
        db.session.commit()
        
        print("✓ Données d'exemple créées")
        print("\n👤 Agent - Tél: +22997111111 | MDP: Agent@2024")
        print("👤 Client - Tél: +22997222222 | MDP: Client@2024\n")


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == '--with-samples':
        init_database()
        create_sample_data()
    else:
        init_database()
        print("💡 Pour créer des données d'exemple, exécutez:")
        print("   python init_db.py --with-samples\n")
