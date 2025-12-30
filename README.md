# ESSIVI Water Distribution Backend API

## 📋 Vue d'ensemble

API REST complète pour le système de gestion de distribution d'eau potable ESSIVI-Sarl, développée avec Flask, PostgreSQL et MongoDB.

## 🚀 Fonctionnalités

### Authentification & Sécurité

- ✅ JWT avec Access & Refresh Tokens
- ✅ Authentification à deux facteurs (2FA) avec QR Code
- ✅ Rate limiting
- ✅ Blacklist de tokens (logout)
- ✅ Récupération de mot de passe par SMS
- ✅ Limitation des tentatives de connexion

### Gestion des Utilisateurs

- ✅ **Agents/Livreurs** : Profil complet, tournées, statistiques
- ✅ **Clients** : Points de vente, géolocalisation, historique
- ✅ **Administrateurs** : 3 niveaux (Super Admin, Gestionnaire, Superviseur)

### Livraisons

- ✅ Enregistrement avec validation GPS (≤2m du client)
- ✅ Upload photo & signature
- ✅ Mode hors ligne avec synchronisation
- ✅ Gestion des tournées (start/end)
- ✅ Tracking GPS en temps réel
- ✅ Notation des livraisons par clients

### Commandes

- ✅ Création par clients
- ✅ Assignment automatique/manuelle aux agents
- ✅ Suivi du statut en temps réel
- ✅ Notifications SMS automatiques

### Rapports & Analytics

- ✅ Dashboard admin temps réel
- ✅ KPIs : livraisons, CA, performances agents
- ✅ Rapports journaliers/hebdomadaires/mensuels
- ✅ Export Excel & PDF
- ✅ Envoi par email

### Système

- ✅ Logs d'activité (MongoDB)
- ✅ Logs système
- ✅ Tracking GPS (MongoDB)
- ✅ Configuration centralisée
- ✅ Health check

## 📦 Installation

### Prérequis

```bash
Python 3.10+
PostgreSQL 14+
MongoDB 6+
Redis (optionnel, pour cache)
```

### 1. Cloner et installer

```powershell
cd backend

# Créer environnement virtuel
python -m venv venv

# Activer (Windows)
.\venv\Scripts\Activate

# Installer dépendances
pip install -r requirements.txt
```

### 2. Configuration

Copiez `.env.example` vers `.env` et configurez :

```env
# Database
DATABASE_URL=postgresql://user:password@localhost:5432/essivi_db
MONGODB_URL=mongodb://localhost:27017/

# JWT
JWT_SECRET_KEY=votre-secret-super-securise

# Cloudinary (images)
CLOUDINARY_CLOUD_NAME=your-cloud
CLOUDINARY_API_KEY=your-key
CLOUDINARY_API_SECRET=your-secret

# Twilio (SMS)
TWILIO_ACCOUNT_SID=your-sid
TWILIO_AUTH_TOKEN=your-token
TWILIO_PHONE_NUMBER=+1234567890

# Email
MAIL_USERNAME=your-email@gmail.com
MAIL_PASSWORD=your-app-password
```

### 3. Initialiser la base de données

```powershell
# Créer les tables + compte admin
python init_db.py

# Avec données d'exemple
python init_db.py --with-samples
```

### 4. Lancer le serveur

```powershell
# Développement
python app.py

# Production (avec Gunicorn)
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

Le serveur démarre sur **http://localhost:5000**

## 📚 Documentation API

### Swagger UI

Une fois le serveur lancé, visitez :

- **http://localhost:5000/api/docs/** - Interface Swagger interactive
- **http://localhost:5000/apispec.json** - Spécification OpenAPI JSON

### Endpoints principaux

#### 🔐 Authentication (`/api/v1/auth/`)

```
POST   /login              - Connexion
POST   /register/agent     - Inscription agent (admin)
POST   /register/client    - Inscription client
POST   /refresh            - Rafraîchir token
POST   /logout             - Déconnexion
GET    /profile            - Profil utilisateur
POST   /2fa/enable         - Activer 2FA
POST   /2fa/verify         - Vérifier 2FA
POST   /forgot-password    - Demande reset
POST   /reset-password     - Réinitialiser MDP
```

#### 👨‍💼 Agents (`/api/v1/agents/`)

```
GET    /                   - Liste agents
GET    /:id                - Détails agent
PUT    /:id                - Modifier agent
POST   /:id/photo          - Upload photo
POST   /:id/location       - MAJ position GPS
GET    /:id/dashboard      - Dashboard agent
GET    /:id/deliveries     - Historique livraisons
PUT    /:id/status         - Changer statut (admin)
```

#### 👥 Clients (`/api/v1/clients/`)

```
GET    /                   - Liste clients
GET    /:id                - Détails client
PUT    /:id                - Modifier client
GET    /:id/orders         - Commandes client
GET    /:id/deliveries     - Livraisons client
GET    /:id/dashboard      - Dashboard client
```

#### 📦 Livraisons (`/api/v1/deliveries/`)

```
POST   /record             - Enregistrer livraison
POST   /sync-offline       - Synchroniser hors ligne
GET    /                   - Liste avec filtres
GET    /:id                - Détails livraison
POST   /:id/rate           - Noter livraison (client)
POST   /start-tour         - Démarrer tournée
POST   /end-tour           - Terminer tournée
```

#### 📋 Commandes (`/api/v1/orders/`)

```
POST   /                   - Créer commande (client)
GET    /                   - Liste commandes
GET    /:id                - Détails commande
POST   /:id/assign         - Assigner agent (admin)
PUT    /:id/status         - MAJ statut
```

#### 👨‍💼 Admin (`/api/v1/admin/`)

```
GET    /dashboard          - KPIs temps réel
GET    /logs               - Logs d'activité
GET    /system-logs        - Logs système
```

#### 📊 Rapports (`/api/v1/reports/`)

```
GET    /daily              - Rapport journalier
GET    /weekly             - Rapport hebdomadaire
GET    /monthly            - Rapport mensuel
GET    /export/excel       - Export Excel
GET    /export/pdf         - Export PDF
POST   /send-email         - Envoyer par email
```

#### 🔔 Notifications (`/api/v1/notifications/`)

```
POST   /send               - Envoyer notification
GET    /:user_id           - Notifications utilisateur
```

#### ⚙️ Système (`/api/v1/system/`)

```
GET    /health             - État du système
GET    /settings           - Paramètres système
PUT    /settings           - MAJ paramètres (admin)
GET    /logs               - Logs système
```

## 🔑 Authentification

Toutes les routes protégées nécessitent un token JWT dans le header :

```http
Authorization: Bearer <votre_access_token>
```

### Exemple de connexion

```bash
curl -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "+22997000000",
    "password": "Admin@2024"
  }'
```

Réponse :

```json
{
  "message": "Login successful",
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "refresh_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "user": {
    "id": 1,
    "phone": "+22997000000",
    "role": "admin",
    "profile": {...}
  }
}
```

## 🧪 Tests

```powershell
# Installer dépendances de test
pip install pytest pytest-cov

# Lancer les tests
pytest

# Avec couverture
pytest --cov=.
```

## 📁 Structure du Projet

```
backend/
├── routes/                # Blueprints Flask
│   ├── auth.py           # Authentification
│   ├── agents.py         # Gestion agents
│   ├── clients.py        # Gestion clients
│   ├── deliveries.py     # Livraisons
│   ├── orders.py         # Commandes
│   ├── admin.py          # Administration
│   ├── reports.py        # Rapports
│   ├── notifications.py  # Notifications
│   └── system.py         # Système
├── models.py             # Modèles SQLAlchemy
├── utils.py              # Fonctions utilitaires
├── config.py             # Configuration
├── app.py                # Application Flask
├── init_db.py            # Initialisation DB
├── requirements.txt      # Dépendances
├── .env.example          # Exemple config
└── README.md             # Documentation
```

## 🔒 Sécurité

### Bonnes pratiques implémentées

- ✅ Mots de passe hashés avec Bcrypt
- ✅ Tokens JWT avec expiration
- ✅ Rate limiting par IP
- ✅ Validation des entrées
- ✅ Protection CORS
- ✅ Headers de sécurité
- ✅ Logs complets des actions

### Recommandations production

1. Changez tous les secrets dans `.env`
2. Utilisez HTTPS uniquement
3. Configurez un pare-feu
4. Limitez les accès à la base de données
5. Activez 2FA pour les admins
6. Sauvegardez régulièrement
7. Surveillez les logs

## 🐛 Dépannage

### Erreur de connexion DB

```powershell
# Vérifier PostgreSQL
psql -U postgres -c "SELECT version();"

# Créer la base si nécessaire
createdb essivi_db
```

### Erreur MongoDB

```powershell
# Démarrer MongoDB
mongod --dbpath /path/to/data
```

### Import errors

```powershell
# Réinstaller dépendances
pip install --upgrade -r requirements.txt
```

## 📊 Monitoring

### Logs

Les logs sont stockés dans MongoDB :

- **activity_logs** : Actions utilisateurs
- **system_logs** : Événements système
- **gps_tracks** : Traces GPS

### Métriques

Accédez aux métriques via `/api/v1/admin/dashboard`

## 🚀 Déploiement

### Docker (recommandé)

```dockerfile
# Créer Dockerfile
FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "app:app"]
```

```bash
docker build -t essivi-backend .
docker run -p 5000:5000 --env-file .env essivi-backend
```

### Serveur classique

```bash
# Installer Gunicorn
pip install gunicorn

# Lancer avec 4 workers
gunicorn -w 4 -b 0.0.0.0:5000 --access-logfile - --error-logfile - app:app
```

## 📞 Support

- **Email** : contact@essivi.com
- **Documentation** : http://localhost:5000/api/docs/
- **Issues** : Voir avec l'équipe de développement

## 📝 Licence

© 2024 ESSIVI-Sarl - Tous droits réservés

---

**Fait avec ❤️ pour ESSIVI-Sarl**
