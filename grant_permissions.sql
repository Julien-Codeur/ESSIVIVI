-- ==========================================
-- Script de permissions pour la base ESSIVI
-- À exécuter après create_database.sql
-- ==========================================

-- Se connecter à la base essivi_db avant d'exécuter ce script

-- Donner tous les droits sur toutes les tables à myuser
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO myuser;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO myuser;

-- Donner les droits sur les futures tables
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO myuser;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO myuser;

-- Permissions spécifiques par table
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE users TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE agents TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE clients TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE tours TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE deliveries TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE orders TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE admin_users TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE payments TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE system_settings TO myuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE token_blacklist TO myuser;

-- Permissions sur les séquences (pour les ID auto-incrémentés)
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO myuser;

-- Vérification des permissions
SELECT 
    grantee, 
    table_schema, 
    table_name, 
    privilege_type 
FROM information_schema.role_table_grants 
WHERE grantee = 'myuser' 
  AND table_schema = 'public'
ORDER BY table_name, privilege_type;
