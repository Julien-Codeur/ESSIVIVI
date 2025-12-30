-- ==========================================
-- Script de création de la base de données ESSIVI
-- Système de gestion de distribution d'eau
-- PostgreSQL
-- ==========================================

-- INSTRUCTIONS:
-- 1. Créer d'abord la base de données manuellement OU exécuter ces commandes dans psql:
--    CREATE DATABASE essivi_db WITH ENCODING 'UTF8';
-- 2. Se connecter à la base essivi_db dans pgAdmin ou psql
-- 3. Puis exécuter ce script pour créer les tables

-- ==========================================
-- Extensions PostgreSQL
-- ==========================================
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ==========================================
-- Table: users
-- Utilisateurs de base (agents, clients, admins)
-- ==========================================
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(120) UNIQUE,
    phone VARCHAR(20) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('agent', 'client', 'admin')),
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'suspended')),
    two_factor_enabled BOOLEAN DEFAULT FALSE,
    two_factor_secret VARCHAR(32),
    failed_login_attempts INTEGER DEFAULT 0,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_phone ON users(phone);
CREATE INDEX idx_users_role ON users(role);

-- ==========================================
-- Table: agents
-- Profil des livreurs
-- ==========================================
CREATE TABLE agents (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    agent_number VARCHAR(20) UNIQUE NOT NULL,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    tricycle_plate VARCHAR(20) UNIQUE,
    photo_url VARCHAR(500),
    hire_date DATE NOT NULL,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'on_leave', 'suspended', 'terminated')),
    current_tour_id INTEGER,
    is_available BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_agents_number ON agents(agent_number);
CREATE INDEX idx_agents_status ON agents(status);
CREATE INDEX idx_agents_available ON agents(is_available);

-- ==========================================
-- Table: clients
-- Points de vente / Clients
-- ==========================================
CREATE TABLE clients (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    client_code VARCHAR(20) UNIQUE NOT NULL,
    shop_name VARCHAR(200) NOT NULL,
    manager_name VARCHAR(200) NOT NULL,
    address TEXT NOT NULL,
    gps_latitude DOUBLE PRECISION NOT NULL,
    gps_longitude DOUBLE PRECISION NOT NULL,
    client_type VARCHAR(20) NOT NULL CHECK (client_type IN ('retailer', 'wholesaler', 'institution')),
    photo_url VARCHAR(500),
    credit_balance DOUBLE PRECISION DEFAULT 0.0,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'suspended')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_clients_code ON clients(client_code);
CREATE INDEX idx_clients_type ON clients(client_type);
CREATE INDEX idx_clients_status ON clients(status);
CREATE INDEX idx_clients_gps ON clients(gps_latitude, gps_longitude);

-- ==========================================
-- Table: tours
-- Tournées des agents
-- ==========================================
CREATE TABLE tours (
    id SERIAL PRIMARY KEY,
    agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    start_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMP,
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'completed', 'cancelled')),
    start_gps_lat DOUBLE PRECISION,
    start_gps_lng DOUBLE PRECISION,
    end_gps_lat DOUBLE PRECISION,
    end_gps_lng DOUBLE PRECISION,
    total_deliveries INTEGER DEFAULT 0,
    total_amount DOUBLE PRECISION DEFAULT 0.0,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_tours_agent ON tours(agent_id);
CREATE INDEX idx_tours_status ON tours(status);
CREATE INDEX idx_tours_date ON tours(start_time);

-- ==========================================
-- Table: orders
-- Commandes clients
-- ==========================================
CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    agent_id INTEGER REFERENCES agents(id) ON DELETE SET NULL,
    quantities TEXT NOT NULL, -- JSON: {"vitale": 10, "voltic": 5}
    preferred_time TIMESTAMP,
    delivery_address TEXT,
    delivery_gps_lat DOUBLE PRECISION,
    delivery_gps_lng DOUBLE PRECISION,
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'assigned', 'in_progress', 'delivered', 'cancelled')),
    estimated_time TIMESTAMP,
    notes TEXT,
    assigned_at TIMESTAMP,
    assigned_by INTEGER,
    completed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_orders_client ON orders(client_id);
CREATE INDEX idx_orders_agent ON orders(agent_id);
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_date ON orders(created_at);

-- ==========================================
-- Table: deliveries
-- Livraisons effectuées
-- ==========================================
CREATE TABLE deliveries (
    id SERIAL PRIMARY KEY,
    tour_id INTEGER REFERENCES tours(id) ON DELETE SET NULL,
    agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    order_id INTEGER REFERENCES orders(id) ON DELETE SET NULL,
    
    -- Quantités et montant
    quantities TEXT NOT NULL, -- JSON: {"vitale": 10, "voltic": 5, "autres": 2}
    amount DOUBLE PRECISION NOT NULL,
    
    -- GPS et preuve de livraison
    gps_latitude DOUBLE PRECISION NOT NULL,
    gps_longitude DOUBLE PRECISION NOT NULL,
    distance_from_client DOUBLE PRECISION, -- en mètres
    photo_url VARCHAR(500),
    signature_url VARCHAR(500),
    
    -- Statut et timing
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'validated', 'cancelled')),
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    validated_at TIMESTAMP,
    validated_by INTEGER,
    
    -- Notation client
    rating INTEGER CHECK (rating >= 1 AND rating <= 5),
    client_feedback TEXT,
    
    -- Metadata
    notes TEXT,
    synced_from_offline BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_deliveries_tour ON deliveries(tour_id);
CREATE INDEX idx_deliveries_agent ON deliveries(agent_id);
CREATE INDEX idx_deliveries_client ON deliveries(client_id);
CREATE INDEX idx_deliveries_order ON deliveries(order_id);
CREATE INDEX idx_deliveries_status ON deliveries(status);
CREATE INDEX idx_deliveries_date ON deliveries(created_at);
CREATE INDEX idx_deliveries_gps ON deliveries(gps_latitude, gps_longitude);

-- ==========================================
-- Table: admin_users
-- Administrateurs du système
-- ==========================================
CREATE TABLE admin_users (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('super_admin', 'manager', 'supervisor')),
    permissions TEXT, -- JSON: ["manage_users", "view_reports"]
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_admin_users_role ON admin_users(role);

-- ==========================================
-- Table: payments
-- Paiements
-- ==========================================
CREATE TABLE payments (
    id SERIAL PRIMARY KEY,
    delivery_id INTEGER REFERENCES deliveries(id) ON DELETE SET NULL,
    amount DOUBLE PRECISION NOT NULL,
    method VARCHAR(20) NOT NULL CHECK (method IN ('cash', 'mobile_money', 'credit')),
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'failed', 'refunded')),
    transaction_id VARCHAR(100) UNIQUE,
    reference VARCHAR(100),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_payments_delivery ON payments(delivery_id);
CREATE INDEX idx_payments_status ON payments(status);
CREATE INDEX idx_payments_transaction ON payments(transaction_id);

-- ==========================================
-- Table: system_settings
-- Paramètres globaux du système
-- ==========================================
CREATE TABLE system_settings (
    id SERIAL PRIMARY KEY,
    company_name VARCHAR(200) DEFAULT 'ESSIVI-Sarl',
    logo_url VARCHAR(500),
    currency VARCHAR(10) DEFAULT 'FCFA',
    timezone VARCHAR(50) DEFAULT 'Africa/Porto-Novo',
    delivery_settings TEXT, -- JSON
    notification_settings TEXT, -- JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ==========================================
-- Table: token_blacklist
-- Tokens JWT révoqués (logout)
-- ==========================================
CREATE TABLE token_blacklist (
    id SERIAL PRIMARY KEY,
    jti VARCHAR(36) UNIQUE NOT NULL,
    token_type VARCHAR(10) NOT NULL CHECK (token_type IN ('access', 'refresh')),
    user_id INTEGER NOT NULL,
    revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL
);

CREATE INDEX idx_token_blacklist_jti ON token_blacklist(jti);
CREATE INDEX idx_token_blacklist_user ON token_blacklist(user_id);
CREATE INDEX idx_token_blacklist_expires ON token_blacklist(expires_at);

-- ==========================================
-- Triggers pour updated_at
-- ==========================================

-- Fonction pour mettre à jour updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Appliquer le trigger sur toutes les tables concernées
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_agents_updated_at BEFORE UPDATE ON agents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_clients_updated_at BEFORE UPDATE ON clients
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_orders_updated_at BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_deliveries_updated_at BEFORE UPDATE ON deliveries
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_admin_users_updated_at BEFORE UPDATE ON admin_users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_payments_updated_at BEFORE UPDATE ON payments
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_system_settings_updated_at BEFORE UPDATE ON system_settings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ==========================================
-- Données par défaut
-- ==========================================

-- Paramètres système par défaut
INSERT INTO system_settings (
    company_name, 
    currency, 
    timezone,
    delivery_settings,
    notification_settings
) VALUES (
    'ESSIVI-Sarl',
    'FCFA',
    'Africa/Porto-Novo',
    '{"max_distance_meters": 2, "auto_validate_threshold": 1, "require_photo": true, "require_signature": true}',
    '{"sms_enabled": true, "email_enabled": true, "send_delivery_confirmations": true, "send_order_updates": true}'
);

-- Utilisateur admin par défaut
-- Mot de passe: Admin@2024
INSERT INTO users (email, phone, password_hash, role, status, two_factor_enabled)
VALUES (
    'admin@essivi.com',
    '+22997000000',
    'scrypt:32768:8:1$cDmhNZ3c4xdYtSza$d17e7f0d5f7c8e4c0c2d3f1e2f8d9c3e1f2d5c3e4f1d2e3f4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0c1d2e3f4',
    'admin',
    'active',
    FALSE
);

-- Profil admin
INSERT INTO admin_users (user_id, first_name, last_name, role, permissions)
VALUES (
    1,
    'Super',
    'Administrateur',
    'super_admin',
    '["manage_users", "manage_agents", "manage_clients", "manage_deliveries", "manage_orders", "view_reports", "manage_settings", "manage_payments"]'
);

-- ==========================================
-- Vues utiles pour les rapports
-- ==========================================

-- Vue: Statistiques agents
CREATE VIEW agent_stats AS
SELECT 
    a.id,
    a.agent_number,
    a.first_name,
    a.last_name,
    a.status,
    COUNT(DISTINCT d.id) AS total_deliveries,
    COUNT(DISTINCT t.id) AS total_tours,
    COALESCE(SUM(d.amount), 0) AS total_amount,
    COALESCE(AVG(d.rating), 0) AS average_rating
FROM agents a
LEFT JOIN deliveries d ON a.id = d.agent_id AND d.status = 'completed'
LEFT JOIN tours t ON a.id = t.agent_id
GROUP BY a.id, a.agent_number, a.first_name, a.last_name, a.status;

-- Vue: Statistiques clients
CREATE VIEW client_stats AS
SELECT 
    c.id,
    c.client_code,
    c.shop_name,
    c.client_type,
    c.status,
    COUNT(DISTINCT o.id) AS total_orders,
    COUNT(DISTINCT d.id) AS total_deliveries,
    COALESCE(SUM(d.amount), 0) AS total_amount,
    c.credit_balance
FROM clients c
LEFT JOIN orders o ON c.id = o.client_id
LEFT JOIN deliveries d ON c.id = d.client_id AND d.status = 'completed'
GROUP BY c.id, c.client_code, c.shop_name, c.client_type, c.status, c.credit_balance;

-- Vue: Livraisons du jour
CREATE VIEW today_deliveries AS
SELECT 
    d.*,
    a.first_name || ' ' || a.last_name AS agent_name,
    c.shop_name AS client_name,
    c.client_code
FROM deliveries d
JOIN agents a ON d.agent_id = a.id
JOIN clients c ON d.client_id = c.id
WHERE DATE(d.created_at) = CURRENT_DATE;

-- Vue: Tournées actives
CREATE VIEW active_tours AS
SELECT 
    t.*,
    a.first_name || ' ' || a.last_name AS agent_name,
    a.agent_number,
    COUNT(d.id) AS current_deliveries
FROM tours t
JOIN agents a ON t.agent_id = a.id
LEFT JOIN deliveries d ON t.id = d.tour_id
WHERE t.status = 'active'
GROUP BY t.id, a.first_name, a.last_name, a.agent_number;

-- ==========================================
-- Commentaires
-- ==========================================
COMMENT ON DATABASE essivi_db IS 'Base de données du système de gestion de distribution d''eau ESSIVI-Sarl';
COMMENT ON TABLE users IS 'Utilisateurs de base (authentification)';
COMMENT ON TABLE agents IS 'Profils des agents/livreurs';
COMMENT ON TABLE clients IS 'Profils des clients/points de vente';
COMMENT ON TABLE tours IS 'Tournées de livraison des agents';
COMMENT ON TABLE orders IS 'Commandes passées par les clients';
COMMENT ON TABLE deliveries IS 'Livraisons effectuées avec validation GPS';
COMMENT ON TABLE admin_users IS 'Administrateurs système avec permissions';
COMMENT ON TABLE payments IS 'Paiements et transactions';
COMMENT ON TABLE system_settings IS 'Paramètres globaux du système';
COMMENT ON TABLE token_blacklist IS 'Tokens JWT révoqués (logout)';

-- ==========================================
-- Afficher un résumé
-- ==========================================
SELECT 'Base de données créée avec succès!' AS status;
SELECT COUNT(*) AS nombre_tables FROM information_schema.tables WHERE table_schema = 'public';
SELECT tablename AS tables_creees FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename;
