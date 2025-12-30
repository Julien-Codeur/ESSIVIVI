-- Script pour réinitialiser les utilisateurs de test
-- Supprime les anciens utilisateurs et les recrée avec init_db.py

-- Supprimer les données existantes dans l'ordre inverse des dépendances
DELETE FROM admin_users;
DELETE FROM agents;
DELETE FROM clients;
DELETE FROM deliveries;
DELETE FROM tours;
DELETE FROM orders;
DELETE FROM payments;
DELETE FROM token_blacklist;
DELETE FROM users;
DELETE FROM system_settings;

-- Réinitialiser les séquences
ALTER SEQUENCE users_id_seq RESTART WITH 1;
ALTER SEQUENCE agents_id_seq RESTART WITH 1;
ALTER SEQUENCE clients_id_seq RESTART WITH 1;
ALTER SEQUENCE admin_users_id_seq RESTART WITH 1;
ALTER SEQUENCE tours_id_seq RESTART WITH 1;
ALTER SEQUENCE deliveries_id_seq RESTART WITH 1;
ALTER SEQUENCE orders_id_seq RESTART WITH 1;
ALTER SEQUENCE payments_id_seq RESTART WITH 1;
ALTER SEQUENCE system_settings_id_seq RESTART WITH 1;
ALTER SEQUENCE token_blacklist_id_seq RESTART WITH 1;

SELECT 'Données supprimées. Exécutez maintenant: python init_db.py --with-samples' AS message;
