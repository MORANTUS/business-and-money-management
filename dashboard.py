# dashboard.py - VERSION AVEC BACKUP CLOUD GOOGLE DRIVE
import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from datetime import datetime, timedelta
from tkinter import ttk, messagebox
import re
import logging
import sqlite3

# ================================================
# IMPORTS POUR SAUVEGARDE CLOUD
# ================================================
import os
import json
import tempfile
import threading
import time
from pathlib import Path
import sys
import shutil
from datetime import datetime as dt

# Google Drive API
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

# Connexion à la base de données
DB_FILE = 'business_manager.db'
conn = sqlite3.connect(DB_FILE, check_same_thread=False)
cursor = conn.cursor()

# ================================================
# CONFIGURATION BACKUP CLOUD
# ================================================

BACKUP_TEMP = 'backup_temp.db'
BACKUP_DIR = 'backups'
TOKEN_FILE = 'token.json'
CREDENTIALS_FILE = 'credentials.json'

# Scopes Google Drive
SCOPES = ['https://www.googleapis.com/auth/drive.file']

# Compteur d'écritures pour backup périodique
write_counter = 0
BACKUP_THRESHOLD = 10  # Backup toutes les 10 écritures
backup_lock = threading.Lock()

# Dossier pour PyInstaller
def get_resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller"""
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    
    return os.path.join(base_path, relative_path)

# ================================================
# FONCTIONS DE BACKUP SQLITE SÉCURISÉ
# ================================================

def safe_sqlite_backup():
    """Crée une copie de sauvegarde sécurisée de la base de données"""
    global write_counter
    
    try:
        timestamp = dt.now().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"backup_{timestamp}.db"
        backup_path = os.path.join(BACKUP_DIR, backup_filename)
        
        # Créer le dossier de backup s'il n'existe pas
        os.makedirs(BACKUP_DIR, exist_ok=True)
        
        # Utiliser sqlite3 backup() pour une copie atomique
        source_conn = sqlite3.connect(DB_FILE)
        backup_conn = sqlite3.connect(backup_path)
        
        with source_conn:
            source_conn.backup(backup_conn)
        
        backup_conn.close()
        source_conn.close()
        
        logging.info(f"Backup local créé: {backup_filename}")
        
        # Réinitialiser le compteur
        with backup_lock:
            write_counter = 0
        
        # Upload vers Google Drive en arrière-plan
        threading.Thread(target=upload_backup_to_drive, args=(backup_path,), daemon=True).start()
        
        return backup_path
        
    except Exception as e:
        logging.error(f"Erreur lors du backup: {str(e)}")
        return None

# ================================================
# FONCTIONS GOOGLE DRIVE API
# ================================================

def get_drive_service():
    """Authentifie et retourne le service Google Drive"""
    creds = None
    
    try:
        # Vérifier si le token existe
        if os.path.exists(TOKEN_FILE):
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
        
        # Si pas de credentials valides, demander l'authentification
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                # Chercher le fichier credentials.json
                creds_path = None
                
                # Essayer différents chemins
                possible_paths = [
                    CREDENTIALS_FILE,
                    get_resource_path(CREDENTIALS_FILE),
                    os.path.join(os.path.dirname(__file__), CREDENTIALS_FILE),
                    os.path.join(BACKUP_DIR, CREDENTIALS_FILE)
                ]
                
                for path in possible_paths:
                    if os.path.exists(path):
                        creds_path = path
                        break
                
                if not creds_path:
                    logging.warning("Fichier credentials.json non trouvé")
                    return None
                
                flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                creds = flow.run_local_server(port=0)
            
            # Sauvegarder les credentials pour la prochaine fois
            with open(TOKEN_FILE, 'w') as token:
                token.write(creds.to_json())
        
        return build('drive', 'v3', credentials=creds)
        
    except Exception as e:
        logging.error(f"Erreur authentification Google Drive: {str(e)}")
        return None

def upload_backup_to_drive(backup_path):
    """Upload un fichier de backup vers Google Drive"""
    try:
        service = get_drive_service()
        if not service:
            logging.warning("Service Google Drive non disponible")
            return False
        
        # Vérifier si le fichier existe
        if not os.path.exists(backup_path):
            logging.error(f"Fichier backup introuvable: {backup_path}")
            return False
        
        # Chercher le dossier de backup
        folder_id = None
        query = "mimeType='application/vnd.google-apps.folder' and name='BusinessManagerBackups' and trashed=false"
        
        try:
            results = service.files().list(q=query, spaces='drive', fields='files(id, name)').execute()
            folders = results.get('files', [])
            
            if folders:
                folder_id = folders[0]['id']
            else:
                # Créer le dossier si il n'existe pas
                file_metadata = {
                    'name': 'BusinessManagerBackups',
                    'mimeType': 'application/vnd.google-apps.folder'
                }
                folder = service.files().create(body=file_metadata, fields='id').execute()
                folder_id = folder.get('id')
                logging.info(f"Dossier créé sur Drive: {folder_id}")
        
        except Exception as e:
            logging.error(f"Erreur gestion dossier Drive: {str(e)}")
            return False
        
        # Nom du fichier avec timestamp
        filename = os.path.basename(backup_path)
        file_metadata = {
            'name': filename,
            'parents': [folder_id]
        }
        
        # Upload du fichier
        media = MediaFileUpload(backup_path, mimetype='application/x-sqlite3')
        
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id'
        ).execute()
        
        logging.info(f"Backup uploadé sur Drive: {filename} (ID: {file.get('id')})")
        
        # Supprimer les anciens backups (garder les 5 plus récents)
        cleanup_old_backups(service, folder_id)
        
        return True
        
    except HttpError as e:
        logging.error(f"Erreur HTTP Google Drive: {str(e)}")
        return False
    except Exception as e:
        logging.error(f"Erreur upload vers Drive: {str(e)}")
        return False

def cleanup_old_backups(service, folder_id, keep_count=5):
    """Supprime les vieux backups, garde seulement les plus récents"""
    try:
        query = f"'{folder_id}' in parents and trashed=false"
        results = service.files().list(
            q=query,
            spaces='drive',
            fields='files(id, name, createdTime)',
            orderBy='createdTime desc'
        ).execute()
        
        files = results.get('files', [])
        
        if len(files) > keep_count:
            for file in files[keep_count:]:
                try:
                    service.files().delete(fileId=file['id']).execute()
                    logging.info(f"Ancien backup supprimé: {file['name']}")
                except Exception as e:
                    logging.error(f"Erreur suppression fichier {file['name']}: {str(e)}")
        
    except Exception as e:
        logging.error(f"Erreur nettoyage vieux backups: {str(e)}")

def download_latest_backup():
    """Télécharge le dernier backup depuis Google Drive"""
    try:
        service = get_drive_service()
        if not service:
            return None
        
        # Chercher le dossier de backup
        query = "mimeType='application/vnd.google-apps.folder' and name='BusinessManagerBackups' and trashed=false"
        results = service.files().list(q=query, spaces='drive', fields='files(id)').execute()
        folders = results.get('files', [])
        
        if not folders:
            logging.warning("Dossier de backup non trouvé sur Drive")
            return None
        
        folder_id = folders[0]['id']
        
        # Chercher le fichier le plus récent
        query = f"'{folder_id}' in parents and trashed=false"
        results = service.files().list(
            q=query,
            spaces='drive',
            fields='files(id, name, createdTime)',
            orderBy='createdTime desc',
            pageSize=1
        ).execute()
        
        files = results.get('files', [])
        
        if not files:
            logging.warning("Aucun backup trouvé sur Drive")
            return None
        
        latest_file = files[0]
        
        # Créer le dossier de restauration
        restore_dir = 'restore'
        os.makedirs(restore_dir, exist_ok=True)
        
        # Télécharger le fichier
        request = service.files().get_media(fileId=latest_file['id'])
        
        restore_path = os.path.join(restore_dir, latest_file['name'])
        
        with open(restore_path, 'wb') as f:
            f.write(request.execute())
        
        logging.info(f"Backup téléchargé: {restore_path}")
        return restore_path
        
    except Exception as e:
        logging.error(f"Erreur téléchargement backup: {str(e)}")
        return None

def restore_database(backup_path):
    """Restaure la base de données depuis un fichier de backup"""
    try:
        if not os.path.exists(backup_path):
            logging.error(f"Fichier de restauration introuvable: {backup_path}")
            return False, "Fichier de restauration introuvable"
        
        # Sauvegarder la base actuelle avant restauration
        timestamp = dt.now().strftime("%Y%m%d_%H%M%S")
        pre_restore_backup = f"{DB_FILE}.pre_restore_{timestamp}.bak"
        shutil.copy2(DB_FILE, pre_restore_backup)
        
        # Fermer toutes les connexions existantes
        global conn, cursor
        conn.close()
        
        # Copier le backup vers le fichier principal
        shutil.copy2(backup_path, DB_FILE)
        
        # Rétablir la connexion
        conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        cursor = conn.cursor()
        
        logging.info(f"Base de données restaurée depuis: {backup_path}")
        return True, "Restauration réussie!"
        
    except Exception as e:
        logging.error(f"Erreur restauration: {str(e)}")
        return False, f"Erreur: {str(e)}"

# ================================================
# WRAPPER POUR LES COMMITS AVEC BACKUP
# ================================================

def backup_after_write():
    """Déclenche un backup après un certain nombre d'écritures"""
    global write_counter
    
    with backup_lock:
        write_counter += 1
        
        if write_counter >= BACKUP_THRESHOLD:
            logging.debug(f"Seuil de {BACKUP_THRESHOLD} écritures atteint, lancement du backup...")
            threading.Thread(target=safe_sqlite_backup, daemon=True).start()

def execute_with_backup(query, params=None):
    """Exécute une requête SQL et déclenche un backup si nécessaire"""
    global cursor, conn
    try:
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        
        conn.commit()
        
        # Vérifier si c'est une écriture
        query_lower = query.strip().lower()
        if any(keyword in query_lower for keyword in ['insert', 'update', 'delete']):
            backup_after_write()
        
        return True
        
    except Exception as e:
        conn.rollback()
        logging.error(f"Erreur SQL avec backup: {str(e)}")
        raise e

# ================================================
# CRÉATION DES TABLES POUR LA NOUVELLE LOGIQUE
# ================================================

# Table pour les revenus personnels
cursor.execute("""
CREATE TABLE IF NOT EXISTS personal_income (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    amount REAL,
    source TEXT,
    description TEXT,
    category TEXT,
    date TEXT,
    created_at TEXT
)
""")

# Table pour les dépenses personnelles
cursor.execute("""
CREATE TABLE IF NOT EXISTS personal_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    amount REAL,
    category TEXT,
    description TEXT,
    date TEXT,
    created_at TEXT
)
""")

# Table pour le stock
cursor.execute("""
CREATE TABLE IF NOT EXISTS stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    product_name TEXT,
    quantity INTEGER DEFAULT 0,
    last_updated TEXT,
    UNIQUE(user_email, product_name)
)
""")

# Table pour le suivi des transferts portefeuille (NOUVELLE TABLE)
cursor.execute("""
CREATE TABLE IF NOT EXISTS wallet_transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    amount REAL,
    from_field TEXT,  -- 'business_profit' ou 'personal_funds'
    to_field TEXT,    -- 'wallet_balance' ou 'business_balance'
    description TEXT,
    date TEXT,
    created_at TEXT
)
""")

# Table pour le suivi des 30% théoriques (NOUVELLE TABLE)
cursor.execute("""
CREATE TABLE IF NOT EXISTS wallet_30_percent (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    business_profit REAL,
    thirty_percent REAL,
    total_transferred REAL DEFAULT 0,
    available_for_transfer REAL,
    last_updated TEXT,
    UNIQUE(user_email)
)
""")

# Table pour les ventes
cursor.execute("""
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    product_name TEXT,
    quantity INTEGER,
    price REAL,
    date TEXT,
    created_at TEXT
)
""")

# Table pour les achats
cursor.execute("""
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    product_name TEXT,
    quantity INTEGER,
    price REAL,
    fees REAL DEFAULT 0,
    sale_price_min REAL,
    date TEXT,
    created_at TEXT
)
""")

# Table pour les dépenses business
cursor.execute("""
CREATE TABLE IF NOT EXISTS business_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_email TEXT,
    amount REAL,
    category TEXT,
    description TEXT,
    date TEXT,
    created_at TEXT
)
""")

conn.commit()

# Configuration du logging
logging.basicConfig(
    filename='app_debug.log',
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

class Dashboard(ctk.CTkFrame):
    def __init__(self, master, user_email, logout_callback=None):
        super().__init__(master)
        self.master = master
        self.user_email = user_email
        self.logout_callback = logout_callback
        self.configure(fg_color="#0f172a")
        
        self.app = master.master
        
        # Vérifier l'intégrité des données au démarrage
        self.verify_data_integrity()
        # Synchroniser la table stock
        self.sync_stock_table()
        # Initialiser les 30% du bénéfice
        self.initialize_thirty_percent()
        
        self.create_header()
        self.create_stats_cards()
        self.create_chart_and_actions()

    # ================================================
    # MÉTHODES POUR LA NOUVELLE LOGIQUE PORTEFEUILLE
    # ================================================
    
    def initialize_thirty_percent(self):
        """Initialise ou met à jour les 30% du bénéfice"""
        try:
            # Calculer le bénéfice business actuel
            stats = self.calculate_stats()
            business_profit = stats["profit"]
            
            thirty_percent = business_profit * 0.30 if business_profit > 0 else 0
            
            # Calculer le total déjà transféré
            cursor.execute("""
                SELECT COALESCE(SUM(amount), 0) 
                FROM wallet_transfers 
                WHERE user_email = ? AND from_field = 'business_profit' AND to_field = 'wallet_balance'
            """, (self.user_email,))
            
            result = cursor.fetchone()
            total_transferred = float(result[0]) if result and result[0] else 0.0
            
            available_for_transfer = max(thirty_percent - total_transferred, 0)
            
            # Insérer ou mettre à jour
            execute_with_backup("""
                INSERT OR REPLACE INTO wallet_30_percent 
                (user_email, business_profit, thirty_percent, total_transferred, available_for_transfer, last_updated)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                self.user_email, 
                business_profit, 
                thirty_percent,
                total_transferred,
                available_for_transfer,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            ))
            
            logging.debug(f"30% initialisés: bénéfice=${business_profit:.2f}, 30%=${thirty_percent:.2f}, transféré=${total_transferred:.2f}, disponible=${available_for_transfer:.2f}")
            
        except Exception as e:
            logging.error(f"Erreur initialisation 30%: {str(e)}")
    
    def update_thirty_percent_after_sale(self):
        """Met à jour les 30% après une nouvelle vente"""
        try:
            # Recalculer le bénéfice
            stats = self.calculate_stats()
            business_profit = stats["profit"]
            
            thirty_percent = business_profit * 0.30 if business_profit > 0 else 0
            
            # Récupérer le total déjà transféré
            cursor.execute("""
                SELECT COALESCE(SUM(amount), 0) 
                FROM wallet_transfers 
                WHERE user_email = ? AND from_field = 'business_profit' AND to_field = 'wallet_balance'
            """, (self.user_email,))
            
            result = cursor.fetchone()
            total_transferred = float(result[0]) if result and result[0] else 0.0
            
            available_for_transfer = max(thirty_percent - total_transferred, 0)
            
            # Mettre à jour
            execute_with_backup("""
                UPDATE wallet_30_percent 
                SET business_profit = ?, 
                    thirty_percent = ?,
                    available_for_transfer = ?,
                    last_updated = ?
                WHERE user_email = ?
            """, (
                business_profit,
                thirty_percent,
                available_for_transfer,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                self.user_email
            ))
            
            logging.debug(f"30% mis à jour après vente: bénéfice=${business_profit:.2f}, disponible=${available_for_transfer:.2f}")
            
        except Exception as e:
            logging.error(f"Erreur mise à jour 30% après vente: {str(e)}")
    
    def get_wallet_30_percent_info(self):
        """Récupère les informations sur les 30% du bénéfice"""
        try:
            cursor.execute("""
                SELECT business_profit, thirty_percent, total_transferred, available_for_transfer
                FROM wallet_30_percent
                WHERE user_email = ?
            """, (self.user_email,))
            
            result = cursor.fetchone()
            
            if result:
                return {
                    "business_profit": float(result[0]),
                    "thirty_percent": float(result[1]),
                    "total_transferred": float(result[2]),
                    "available_for_transfer": float(result[3])
                }
            else:
                # Si pas encore initialisé
                self.initialize_thirty_percent()
                return self.get_wallet_30_percent_info()
                
        except Exception as e:
            logging.error(f"Erreur récupération info 30%: {str(e)}")
            return {
                "business_profit": 0.0,
                "thirty_percent": 0.0,
                "total_transferred": 0.0,
                "available_for_transfer": 0.0
            }
    
    def calculate_wallet_balance(self):
        """Calcule la balance du portefeuille selon la nouvelle logique"""
        try:
            # NOUVELLE LOGIQUE: La balance du portefeuille contient UNIQUEMENT:
            # 1. Les transferts depuis les 30% du bénéfice business
            # 2. Les dépenses personnelles (en négatif)
            # 3. Les revenus personnels NE SONT PAS inclus ici
            
            # 1. Total des transferts depuis les 30% (positifs)
            cursor.execute("""
                SELECT COALESCE(SUM(amount), 0) 
                FROM wallet_transfers 
                WHERE user_email = ? 
                AND from_field = 'business_profit' 
                AND to_field = 'wallet_balance'
            """, (self.user_email,))
            
            result = cursor.fetchone()
            transfers_from_business = float(result[0]) if result and result[0] else 0.0
            
            # 2. Total des dépenses personnelles (affectent la balance du portefeuille)
            cursor.execute("""
                SELECT COALESCE(SUM(amount), 0) 
                FROM wallet_transfers 
                WHERE user_email = ? 
                AND from_field = 'personal_funds' 
                AND to_field = 'wallet_balance'
            """, (self.user_email,))
            
            result = cursor.fetchone()
            personal_expenses_transfers = float(result[0]) if result and result[0] else 0.0
            
            # 3. Balance du portefeuille = Transferts business - Dépenses personnelles
            wallet_balance = transfers_from_business + personal_expenses_transfers
            
            # 4. Total des revenus personnels (séparé - n'affecte PAS la balance)
            cursor.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM personal_income WHERE user_email = ?",
                (self.user_email,)
            )
            total_income_result = cursor.fetchone()
            total_income = float(total_income_result[0]) if total_income_result and total_income_result[0] else 0.0
            
            # 5. Total des dépenses personnelles (pour affichage)
            cursor.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM personal_expenses WHERE user_email = ?",
                (self.user_email,)
            )
            total_expenses_result = cursor.fetchone()
            total_expenses = float(total_expenses_result[0]) if total_expenses_result and total_expenses_result[0] else 0.0
            
            # 6. Balance personnelle complète = Revenus personnels + Balance portefeuille
            #    Note: Les revenus sont séparés mais peuvent être utilisés pour les dépenses
            personal_net = total_income + wallet_balance
            
            # 7. Informations sur les 30%
            thirty_info = self.get_wallet_30_percent_info()
            
            # 8. Bénéfice business actuel
            business_stats = self.calculate_stats()
            business_profit = business_stats["profit"]
            
            # 9. Nouveau calcul : 30% disponibles pour transfert
            thirty_percent = business_profit * 0.30 if business_profit > 0 else 0
            total_transferred = thirty_info["total_transferred"]
            available_for_transfer = max(thirty_percent - total_transferred, 0)
            
            return {
                "wallet_balance": round(wallet_balance, 2),           # Argent transféré depuis business - dépenses
                "total_income": round(total_income, 2),              # Revenus personnels (séparés)
                "total_expenses": round(total_expenses, 2),          # Dépenses personnelles (total)
                "personal_net": round(personal_net, 2),              # Balance personnelle totale
                "business_profit": round(business_profit, 2),        # Bénéfice business actuel
                "thirty_percent": round(thirty_percent, 2),          # 30% du bénéfice théorique
                "total_transferred": round(total_transferred, 2),    # Déjà transféré
                "available_for_transfer": round(available_for_transfer, 2),  # Disponible pour transfert
                "total_income_separated": round(total_income, 2)     # Revenus personnels (affiché séparément)
            }
            
        except Exception as e:
            logging.error(f"Erreur calcul portefeuille: {str(e)}")
            return {
                "wallet_balance": 0.0,
                "total_income": 0.0,
                "total_expenses": 0.0,
                "personal_net": 0.0,
                "business_profit": 0.0,
                "thirty_percent": 0.0,
                "total_transferred": 0.0,
                "available_for_transfer": 0.0,
                "total_income_separated": 0.0
            }
    
    def transfer_to_wallet(self, amount, description=""):
        """Transfère un montant depuis les 30% disponibles vers le portefeuille"""
        try:
            # Vérifier le montant disponible
            wallet_info = self.get_wallet_30_percent_info()
            available = wallet_info["available_for_transfer"]
            
            if amount <= 0:
                return False, "Le montant doit être positif"
            
            if amount > available:
                return False, f"Montant insuffisant. Disponible: ${available:.2f}"
            
            # Démarrer la transaction
            conn.execute("BEGIN TRANSACTION")
            
            try:
                # Enregistrer le transfert
                execute_with_backup("""
                    INSERT INTO wallet_transfers 
                    (user_email, amount, from_field, to_field, description, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email,
                    amount,
                    'business_profit',
                    'wallet_balance',
                    description or "Transfert vers portefeuille",
                    datetime.now().strftime("%Y-%m-%d"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                # Mettre à jour les 30%
                execute_with_backup("""
                    UPDATE wallet_30_percent 
                    SET total_transferred = total_transferred + ?,
                        available_for_transfer = available_for_transfer - ?,
                        last_updated = ?
                    WHERE user_email = ?
                """, (
                    amount,
                    amount,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    self.user_email
                ))
                
                logging.debug(f"Transfert réussi: ${amount:.2f} vers portefeuille")
                return True, "Transfert réussi!"
                
            except Exception as e:
                conn.rollback()
                raise e
                
        except Exception as e:
            logging.error(f"Erreur transfert portefeuille: {str(e)}")
            return False, f"Erreur: {str(e)}"
    
    def add_personal_expense_with_transfer(self, amount, category, description=""):
        """Ajoute une dépense personnelle et crée un transfert négatif depuis le portefeuille"""
        try:
            # Démarrer la transaction
            conn.execute("BEGIN TRANSACTION")
            
            try:
                # 1. Enregistrer la dépense dans personal_expenses
                execute_with_backup("""
                    INSERT INTO personal_expenses 
                    (user_email, amount, category, description, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email,
                    amount,
                    category,
                    description,
                    datetime.now().strftime("%Y-%m-%d"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                # 2. Enregistrer un transfert NÉGATIF depuis le portefeuille
                #    Ceci affecte directement la balance du portefeuille
                execute_with_backup("""
                    INSERT INTO wallet_transfers 
                    (user_email, amount, from_field, to_field, description, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email,
                    -amount,  # Montant NÉGATIF pour retirer de la balance
                    'personal_funds',
                    'wallet_balance',
                    f"Dépense: {category} - {description}" if description else f"Dépense: {category}",
                    datetime.now().strftime("%Y-%m-%d"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                logging.debug(f"Dépense ajoutée: ${amount:.2f} pour {category}")
                return True, "Dépense ajoutée avec succès!"
                
            except Exception as e:
                conn.rollback()
                raise e
                
        except Exception as e:
            logging.error(f"Erreur ajout dépense: {str(e)}")
            return False, f"Erreur: {str(e)}"
    
    def add_personal_income_without_transfer(self, amount, source, category="Autre", description=""):
        """Ajoute un revenu personnel SANS affecter la balance du portefeuille"""
        try:
            # Démarrer la transaction
            conn.execute("BEGIN TRANSACTION")
            
            try:
                # 1. Enregistrer le revenu dans personal_income SEULEMENT
                #    PAS de transfert vers wallet_transfers
                execute_with_backup("""
                    INSERT INTO personal_income 
                    (user_email, amount, source, category, description, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email,
                    amount,
                    source,
                    category,
                    description,
                    datetime.now().strftime("%Y-%m-%d"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                logging.debug(f"Revenu ajouté (sans transfert): ${amount:.2f} de {source}")
                return True, "Revenu ajouté avec succès!"
                
            except Exception as e:
                conn.rollback()
                raise e
                
        except Exception as e:
            logging.error(f"Erreur ajout revenu: {str(e)}")
            return False, f"Erreur: {str(e)}"
    
    def can_afford_personal_expense(self, amount):
        """Vérifie si l'utilisateur peut se permettre une dépense personnelle"""
        wallet_info = self.calculate_wallet_balance()
        
        # On peut dépenser depuis:
        # 1. La balance du portefeuille (transferts business)
        # 2. Les revenus personnels (séparés)
        total_available = wallet_info["wallet_balance"] + wallet_info["total_income"]
        
        return amount <= total_available
    
    def use_income_for_expense(self, amount):
        """Utilise les revenus personnels pour couvrir une dépense"""
        try:
            # Cette méthode n'enregistre rien dans la base
            # Elle est juste pour la logique de vérification
            wallet_info = self.calculate_wallet_balance()
            
            # Logique: D'abord utiliser la balance du portefeuille
            # Si insuffisant, utiliser les revenus personnels
            if wallet_info["wallet_balance"] >= amount:
                return True  # Balance portefeuille suffisante
            elif (wallet_info["wallet_balance"] + wallet_info["total_income"]) >= amount:
                return True  # Revenus + balance suffisants
            else:
                return False  # Insuffisant
            
        except Exception as e:
            logging.error(f"Erreur vérification revenus: {str(e)}")
            return False
    
    # ================================================
    # MÉTHODES EXISTANTES (modifiées pour la nouvelle logique)
    # ================================================
    
    def calculate_stats(self):
        """Calcule les vraies statistiques depuis la base de données"""
        logging.debug(f"Calcul des statistiques pour {self.user_email}")
        
        try:
            # 1. TOTAL DES VENTES
            cursor.execute(
                "SELECT COALESCE(SUM(quantity * price), 0) FROM sales WHERE user_email = ? AND quantity > 0",
                (self.user_email,)
            )
            total_sales_result = cursor.fetchone()
            total_sales = float(total_sales_result[0]) if total_sales_result and total_sales_result[0] else 0.0
            
            # 2. TOTAL DES ACHATS (prix * quantité SEULEMENT - sans frais)
            cursor.execute(
                "SELECT COALESCE(SUM(quantity * price), 0) FROM purchases WHERE user_email = ? AND quantity > 0",
                (self.user_email,)
            )
            total_purchases_result = cursor.fetchone()
            total_purchases_no_fees = float(total_purchases_result[0]) if total_purchases_result and total_purchases_result[0] else 0.0
            
            # 3. TOTAL DES FRAIS D'ACHAT
            cursor.execute(
                "SELECT COALESCE(SUM(fees), 0) FROM purchases WHERE user_email = ?",
                (self.user_email,)
            )
            total_purchase_fees_result = cursor.fetchone()
            total_purchase_fees = float(total_purchase_fees_result[0]) if total_purchase_fees_result and total_purchase_fees_result[0] else 0.0
            
            # 4. TOTAL DES DÉPENSES BUSINESS
            cursor.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM business_expenses WHERE user_email = ?",
                (self.user_email,)
            )
            total_expenses_result = cursor.fetchone()
            total_expenses = float(total_expenses_result[0]) if total_expenses_result and total_expenses_result[0] else 0.0
            
            # 5. VALEUR DU STOCK
            stock_value = self.calculate_accurate_stock_value()
            
            # 6. BALANCE BUSINESS (Ventes - Achats SANS frais)
            balance = total_sales - total_purchases_no_fees
            
            # 7. BÉNÉFICE NET (Ventes - Achats - Frais - Dépenses)
            profit = total_sales - total_purchases_no_fees - total_purchase_fees - total_expenses
            
            logging.debug(f"""
            === CALCUL STATS ===
            Ventes: ${total_sales:.2f}
            Achats (sans frais): ${total_purchases_no_fees:.2f}
            Frais achats: ${total_purchase_fees:.2f}
            Dépenses: ${total_expenses:.2f}
            Stock: ${stock_value:.2f}
            Balance: ${balance:.2f}
            Profit: ${profit:.2f}
            """)
            
            return {
                "balance": balance,
                "profit": profit,
                "stock_value": stock_value,
                "total_sales": total_sales,
                "total_purchases_no_fees": total_purchases_no_fees,
                "total_purchase_fees": total_purchase_fees,
                "total_expenses": total_expenses
            }
            
        except Exception as e:
            logging.error(f"Erreur calcul stats: {str(e)}")
            return {
                "balance": 0.0,
                "profit": 0.0,
                "stock_value": 0.0,
                "total_sales": 0.0,
                "total_purchases_no_fees": 0.0,
                "total_purchase_fees": 0.0,
                "total_expenses": 0.0
            }
    
    def sync_stock_table(self):
        """Synchronise la table stock avec les achats et ventes"""
        try:
            # 1. SUPPRIMER TOUTES LES ENTREES EXISTANTES
            execute_with_backup("""
                DELETE FROM stock 
                WHERE user_email = ?
            """, (self.user_email,))
            
            # 2. RECALCULER LE STOCK POUR CHAQUE PRODUIT
            cursor.execute("""
                WITH product_purchases AS (
                    SELECT 
                        product_name,
                        SUM(quantity) as total_purchased
                    FROM purchases 
                    WHERE user_email = ? 
                    AND quantity > 0
                    GROUP BY product_name
                ),
                product_sales AS (
                    SELECT 
                        product_name,
                        SUM(quantity) as total_sold
                    FROM sales 
                    WHERE user_email = ? 
                    AND quantity > 0
                    GROUP BY product_name
                ),
                all_products AS (
                    SELECT product_name FROM product_purchases
                    UNION
                    SELECT product_name FROM product_sales
                ),
                stock_calculated AS (
                    SELECT 
                        ap.product_name,
                        COALESCE(pp.total_purchased, 0) as total_purchased,
                        COALESCE(ps.total_sold, 0) as total_sold,
                        (COALESCE(pp.total_purchased, 0) - COALESCE(ps.total_sold, 0)) as current_stock
                    FROM all_products ap
                    LEFT JOIN product_purchases pp ON ap.product_name = pp.product_name
                    LEFT JOIN product_sales ps ON ap.product_name = ps.product_name
                )
                INSERT INTO stock (user_email, product_name, quantity, last_updated)
                SELECT 
                    ? as user_email,
                    sc.product_name,
                    sc.current_stock as quantity,
                    datetime('now') as last_updated
                FROM stock_calculated sc
                WHERE sc.current_stock > 0
            """, (self.user_email, self.user_email, self.user_email))
            
            conn.commit()
            logging.debug("Table stock synchronisée")
            
            # 3. VERIFIER QUE LE STOCK N'EST JAMAIS NEGATIF
            execute_with_backup("""
                UPDATE stock 
                SET quantity = 0 
                WHERE user_email = ? AND quantity < 0
            """, (self.user_email,))
            
        except Exception as e:
            logging.error(f"Erreur synchronisation stock: {str(e)}")
            conn.rollback()
    
    def calculate_accurate_stock_value(self):
        """Calcule la valeur du stock de manière précise"""
        try:
            self.sync_stock_table()
            
            cursor.execute("""
                SELECT COALESCE(SUM(s.quantity * (
                    SELECT COALESCE(AVG(p.price), 0)
                    FROM purchases p 
                    WHERE p.product_name = s.product_name 
                    AND p.user_email = s.user_email
                    AND p.quantity > 0
                )), 0) as stock_value
                FROM stock s
                WHERE s.user_email = ? AND s.quantity > 0
            """, (self.user_email,))
            
            result = cursor.fetchone()
            stock_value = float(result[0]) if result and result[0] else 0.0
            
            logging.debug(f"Valeur stock calculée: ${stock_value:.2f}")
            
            return max(stock_value, 0)
            
        except Exception as e:
            logging.error(f"Erreur calcul stock: {str(e)}")
            return 0.0
    
    def get_current_stock(self, product_name):
        """Retourne la quantité en stock pour un produit"""
        try:
            self.sync_stock_table()
            
            cursor.execute("""
                SELECT COALESCE(quantity, 0) 
                FROM stock 
                WHERE user_email = ? AND product_name = ?
            """, (self.user_email, product_name))
            
            result = cursor.fetchone()
            stock = int(result[0]) if result and result[0] else 0
            
            return max(stock, 0)
            
        except Exception as e:
            logging.error(f"Erreur récupération stock: {str(e)}")
            return 0
    
    def verify_data_integrity(self):
        """Vérifie et corrige automatiquement les problèmes de données"""
        try:
            corrections_made = 0
            
            # Corriger les quantités négatives
            execute_with_backup("""
                UPDATE purchases 
                SET quantity = ABS(quantity) 
                WHERE user_email = ? AND quantity < 0
            """, (self.user_email,))
            corrections_made += cursor.rowcount
            
            execute_with_backup("""
                UPDATE sales 
                SET quantity = ABS(quantity) 
                WHERE user_email = ? AND quantity < 0
            """, (self.user_email,))
            corrections_made += cursor.rowcount
            
            # Supprimer les enregistrements avec quantité 0
            execute_with_backup("""
                DELETE FROM purchases 
                WHERE user_email = ? AND quantity = 0
            """, (self.user_email,))
            corrections_made += cursor.rowcount
            
            execute_with_backup("""
                DELETE FROM sales 
                WHERE user_email = ? AND quantity = 0
            """, (self.user_email,))
            corrections_made += cursor.rowcount
            
            # Corriger les prix négatifs
            execute_with_backup("""
                UPDATE purchases 
                SET price = ABS(price) 
                WHERE user_email = ? AND price < 0
            """, (self.user_email,))
            corrections_made += cursor.rowcount
            
            execute_with_backup("""
                UPDATE sales 
                SET price = ABS(price) 
                WHERE user_email = ? AND price < 0
            """, (self.user_email,))
            corrections_made += cursor.rowcount
            
            if corrections_made > 0:
                logging.info(f"Données corrigées: {corrections_made} corrections")
            
            return True
            
        except Exception as e:
            logging.error(f"Erreur vérification données: {str(e)}")
            return False
    
    def create_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(header, text=f"📊 Dashboard — {self.user_email}",
                     font=("Segoe UI", 26, "bold"), text_color="white").pack(side="left")

        if self.logout_callback:
            ctk.CTkButton(header, text="Déconnexion", fg_color="#dc2626",
                          hover_color="#991b1b", width=130,
                          command=self.logout_callback).pack(side="right")
    
    def create_stats_cards(self):
        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="x", padx=20, pady=10)

        # Récupérer les vraies données
        stats_data = self.calculate_stats()
        
        # Arrondir les valeurs
        balance = round(stats_data["balance"], 2)
        profit = round(stats_data["profit"], 2)
        stock_value = round(stats_data["stock_value"], 2)
        total_sales = round(stats_data["total_sales"], 2)
        total_purchases_no_fees = round(stats_data["total_purchases_no_fees"], 2)
        total_purchase_fees = round(stats_data["total_purchase_fees"], 2)
        total_expenses = round(stats_data["total_expenses"], 2)
        total_all_expenses = round(total_purchase_fees + total_expenses, 2)

        # Couleurs dynamiques
        profit_color = "#16a34a" if profit >= 0 else "#dc2626"
        balance_color = "#16a34a" if balance >= 0 else "#dc2626"

        # Statistiques avec 6 cartes
        stats = [
            ("💼 Balance Business\n(Ventes - Achats)", f"${balance:,.2f}", balance_color),
            ("📈 Bénéfice Net\n(Ventes - Achats - Frais - Dépenses)", f"${profit:,.2f}", profit_color),
            ("📦 Valeur Stock\n(Produits non vendus)", f"${stock_value:,.2f}", "#065f46"),
            ("💰 Total Ventes\n(Chiffre d'affaires)", f"${total_sales:,.2f}", "#0f766e"),
            ("🛒 Total Achats\n(Coût marchandises)", f"${total_purchases_no_fees:,.2f}", "#7c2d12"),
            ("💸 Total Frais & Dépenses\n(Toutes charges)", f"${total_all_expenses:,.2f}", "#dc2626"),
        ]

        # Ajuster la grille pour 6 cartes (3x2)
        for i, (title, value, color) in enumerate(stats):
            card = ctk.CTkFrame(cards_frame, corner_radius=12, fg_color=color)
            row = i // 2
            col = i % 2
            card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
            
            ctk.CTkLabel(card, text=title, text_color="white", 
                        font=("Segoe UI", 11), wraplength=180).pack(pady=(10,3), padx=5)
            ctk.CTkLabel(card, text=value, text_color="white", 
                        font=("Segoe UI", 18, "bold")).pack(pady=(0,10))
            
            cards_frame.grid_columnconfigure(col, weight=1)
            cards_frame.grid_rowconfigure(row, weight=1)
    
    def get_monthly_profits(self):
        """Récupère les bénéfices mensuels réels depuis la base de données"""
        monthly_data = []
        
        try:
            for i in range(5, -1, -1):
                date_start = (datetime.now().replace(day=1) - timedelta(days=30*i))
                month_start = date_start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                next_month = month_start.replace(month=month_start.month+1) if month_start.month < 12 else month_start.replace(year=month_start.year+1, month=1)
                
                month_start_str = month_start.strftime("%Y-%m-%d")
                next_month_str = next_month.strftime("%Y-%m-%d")
                
                # Ventes du mois
                cursor.execute(
                    """SELECT COALESCE(SUM(quantity * price), 0) 
                       FROM sales 
                       WHERE user_email = ? AND date >= ? AND date < ? AND quantity > 0""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_sales_result = cursor.fetchone()
                month_sales = float(month_sales_result[0]) if month_sales_result and month_sales_result[0] else 0.0
                
                # Achats du mois (sans frais)
                cursor.execute(
                    """SELECT COALESCE(SUM(quantity * price), 0) 
                       FROM purchases 
                       WHERE user_email = ? AND date >= ? AND date < ? AND quantity > 0""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_purchases_result = cursor.fetchone()
                month_purchases = float(month_purchases_result[0]) if month_purchases_result and month_purchases_result[0] else 0.0
                
                # Frais d'achat du mois
                cursor.execute(
                    """SELECT COALESCE(SUM(fees), 0) 
                       FROM purchases 
                       WHERE user_email = ? AND date >= ? AND date < ?""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_purchase_fees_result = cursor.fetchone()
                month_purchase_fees = float(month_purchase_fees_result[0]) if month_purchase_fees_result and month_purchase_fees_result[0] else 0.0
                
                # Dépenses business du mois
                cursor.execute(
                    """SELECT COALESCE(SUM(amount), 0) 
                       FROM business_expenses 
                       WHERE user_email = ? AND date >= ? AND date < ?""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_expenses_result = cursor.fetchone()
                month_expenses = float(month_expenses_result[0]) if month_expenses_result and month_expenses_result[0] else 0.0
                
                # Bénéfice du mois
                month_profit = month_sales - month_purchases - month_purchase_fees - month_expenses
                
                monthly_data.append({
                    "month": month_start.strftime("%b"),
                    "sales": round(month_sales, 2),
                    "purchases": round(month_purchases, 2),
                    "purchase_fees": round(month_purchase_fees, 2),
                    "expenses": round(month_expenses, 2),
                    "profit": round(month_profit, 2)
                })
            
            logging.debug(f"Données mensuelles: {monthly_data}")
            
        except Exception as e:
            logging.error(f"Erreur calcul bénéfices mensuels: {str(e)}")
            current_month = datetime.now().strftime("%b")
            monthly_data = [{
                "month": current_month,
                "sales": 0.0,
                "purchases": 0.0,
                "purchase_fees": 0.0,
                "expenses": 0.0,
                "profit": 0.0
            }]
        
        return monthly_data
    
    def create_chart_and_actions(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=10)

        # --- CHART ---
        chart_frame = ctk.CTkFrame(main, corner_radius=15, fg_color="#020617")
        chart_frame.pack(side="left", fill="both", expand=True, padx=(0,10))
        ctk.CTkLabel(chart_frame, text="📉 Évolution du bénéfice mensuel",
                     font=("Segoe UI", 16, "bold"), text_color="white").pack(pady=10)

        # Récupérer les données réelles
        monthly_data = self.get_monthly_profits()
        months = [data["month"] for data in monthly_data]
        profits = [data["profit"] for data in monthly_data]
        
        fig = Figure(figsize=(5,3), dpi=100)
        ax = fig.add_subplot(111)
        colors = ["#16a34a" if p>=0 else "#dc2626" for p in profits]
        bars = ax.bar(months, profits, color=colors)
        ax.set_facecolor("#020617")
        fig.patch.set_facecolor("#020617")
        ax.tick_params(colors="white")
        ax.spines["bottom"].set_color("white")
        ax.spines["left"].set_color("white")
        ax.spines["top"].set_color("white")
        ax.spines["right"].set_color("white")
        ax.set_title("Bénéfice mensuel", color="white", pad=15)
        ax.set_xlabel("Mois", color="white")
        ax.set_ylabel("Montant ($)", color="white")
        
        # Ajouter les valeurs sur les barres
        if profits:
            max_abs = max([abs(p) for p in profits]) if profits else 1
            for i, v in enumerate(profits):
                if v != 0:
                    offset = max_abs * 0.05
                    ax.text(i, v + offset if v >= 0 else v - offset, 
                            f"${v:,.0f}", 
                            ha='center', va='bottom' if v >= 0 else 'top',
                            color='white', fontweight='bold', fontsize=8)
        
        canvas = FigureCanvasTkAgg(fig, master=chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=10)

        # --- ACTIONS ---
        actions = ctk.CTkFrame(main, corner_radius=15, fg_color="#020617")
        actions.pack(side="right", fill="y")
        ctk.CTkLabel(actions, text="⚡ Actions rapides",
                     font=("Segoe UI", 16, "bold"), text_color="white").pack(pady=10)

        buttons = [
            ("➕ Ajouter Vente", lambda: self.show_sales_page()),
            ("➕ Ajouter Achat", lambda: self.show_purchases_page()),
            ("📜 Historique Ventes", lambda: self.show_sales_history()),
            ("📜 Historique Achats", lambda: self.show_purchases_history()),
            ("📦 Gestion Stock", lambda: self.show_stock_page()),
            ("📊 Analyse Avancée", lambda: self.show_advanced_analysis()),
            ("👛 Portefeuille", lambda: self.show_wallet_page()),
            ("📈 Détails Financiers", lambda: self.show_financial_details()),
            ("🔧 Vérifier Données", lambda: self.verify_and_repair_data()),
            ("📦 Vérifier Stock", lambda: self.verify_stock_integrity()),
            ("☁️ Backup Cloud", lambda: self.show_backup_page()),
            ("🔄 Restaurer", lambda: self.show_restore_page())
        ]

        for text, cmd in buttons:
            ctk.CTkButton(actions, text=text, width=200,
                          fg_color="#1e293b", hover_color="#334155",
                          command=cmd).pack(pady=6, padx=10)
    
    # ================================================
    # PAGES DE GESTION - MODIFIÉES POUR LA NOUVELLE LOGIQUE
    # ================================================
    
    def show_sales_page(self):
        """Affiche la page d'ajout de vente avec vérification de stock"""
        self.pack_forget()
        self.create_sales_page()
    
    def create_sales_page(self):
        """Crée la page d'ajout de vente"""
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="➕ Ajouter une Vente", 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        form_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="both", expand=True, pady=10)
        
        # Product name
        ctk.CTkLabel(form_frame, text="Nom du produit*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(30, 5))
        product_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: Maillot, Chaussures...", width=300)
        product_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Quantity
        ctk.CTkLabel(form_frame, text="Quantité*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        quantity_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 5", width=150)
        quantity_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Price
        ctk.CTkLabel(form_frame, text="Prix unitaire ($)*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        price_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 29.99", width=150)
        price_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Date
        ctk.CTkLabel(form_frame, text="Date", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        date_entry = ctk.CTkEntry(form_frame, placeholder_text="YYYY-MM-DD", width=150)
        date_entry.pack(anchor="w", padx=30, pady=(0, 15))
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        msg_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 12))
        msg_label.pack(pady=10)
        
        stock_info_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 11))
        stock_info_label.pack(pady=5)
        
        def check_stock():
            product_name = product_entry.get().strip()
            if product_name:
                self.sync_stock_table()
                current_stock = self.get_current_stock(product_name)
                if current_stock > 0:
                    stock_info_label.configure(
                        text=f"📦 Stock disponible pour '{product_name}': {current_stock} unités",
                        text_color="#22c55e"
                    )
                else:
                    stock_info_label.configure(
                        text=f"⚠️ Aucun stock disponible pour '{product_name}'",
                        text_color="#ef4444"
                    )
        
        ctk.CTkButton(form_frame, text="📦 Vérifier le stock", width=150,
                     command=check_stock).pack(pady=10)
        
        def save_sale():
            try:
                product_name = product_entry.get().strip()
                quantity_str = quantity_entry.get().strip()
                price_str = price_entry.get().strip()
                date_str = date_entry.get().strip()
                
                if not product_name:
                    msg_label.configure(text="Nom du produit requis", text_color="red")
                    return
                    
                if not quantity_str:
                    msg_label.configure(text="Quantité requise", text_color="red")
                    return
                    
                if not price_str:
                    msg_label.configure(text="Prix requis", text_color="red")
                    return
                
                quantity = int(quantity_str)
                price = float(price_str)
                
                if quantity <= 0:
                    msg_label.configure(text="Quantité doit être > 0", text_color="red")
                    return
                    
                if price <= 0:
                    msg_label.configure(text="Prix doit être > 0", text_color="red")
                    return
                    
                if not re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
                    msg_label.configure(text="Format de date invalide (YYYY-MM-DD)", text_color="red")
                    return
                
                self.sync_stock_table()
                current_stock = self.get_current_stock(product_name)
                
                if current_stock < quantity:
                    msg_label.configure(
                        text=f"❌ Stock insuffisant! Disponible: {current_stock}, Demandé: {quantity}",
                        text_color="#ef4444"
                    )
                    return
                
                if current_stock - quantity < 0:
                    msg_label.configure(
                        text=f"❌ Vente impossible! Le stock deviendrait négatif: {current_stock - quantity}",
                        text_color="#ef4444"
                    )
                    return
                
                conn.execute("BEGIN TRANSACTION")
                
                try:
                    execute_with_backup("""
                        INSERT INTO sales (user_email, product_name, quantity, price, date)
                        VALUES (?, ?, ?, ?, ?)
                    """, (self.user_email, product_name, quantity, price, date_str))
                    
                    execute_with_backup("""
                        DELETE FROM stock 
                        WHERE user_email = ? AND product_name = ?
                    """, (self.user_email, product_name))
                    
                    cursor.execute("""
                        SELECT 
                            COALESCE(SUM(p.quantity), 0) - COALESCE(SUM(s.quantity), 0) as new_stock
                        FROM (
                            SELECT quantity FROM purchases 
                            WHERE user_email = ? AND product_name = ? AND quantity > 0
                        ) p,
                        (
                            SELECT quantity FROM sales 
                            WHERE user_email = ? AND product_name = ? AND quantity > 0
                        ) s
                    """, (self.user_email, product_name, self.user_email, product_name))
                    
                    result = cursor.fetchone()
                    new_stock = int(result[0]) if result and result[0] else 0
                    
                    if new_stock > 0:
                        execute_with_backup("""
                            INSERT INTO stock (user_email, product_name, quantity, last_updated)
                            VALUES (?, ?, ?, ?)
                        """, (self.user_email, product_name, new_stock, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
                    
                    # IMPORTANT: Mettre à jour les 30% après la vente
                    self.update_thirty_percent_after_sale()
                    
                    msg_label.configure(
                        text=f"✅ Vente enregistrée! Nouveau stock: {max(new_stock, 0)} unités", 
                        text_color="#16a34a"
                    )
                    
                    frame.after(2000, lambda: [
                        product_entry.delete(0, "end"),
                        quantity_entry.delete(0, "end"),
                        price_entry.delete(0, "end"),
                        stock_info_label.configure(text=""),
                        msg_label.configure(text="")
                    ])
                    
                except Exception as e:
                    conn.rollback()
                    raise e
                    
            except ValueError as e:
                msg_label.configure(text="Valeur numérique invalide", text_color="red")
            except Exception as e:
                msg_label.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        buttons_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer", width=150, height=40,
                     font=("Segoe UI", 14, "bold"), fg_color="#16a34a", hover_color="#15803d",
                     command=save_sale).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=150, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=self.show_dashboard_back).pack(side="left", padx=10)
    
    def show_purchases_page(self):
        self.pack_forget()
        self.create_purchases_page()
    
    def create_purchases_page(self):
        """Crée la page d'ajout d'achat"""
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="➕ Ajouter un Achat", 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        form_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="both", expand=True, pady=10)
        
        # Product name
        ctk.CTkLabel(form_frame, text="Nom du produit*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(30, 5))
        product_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: Maillot, Chaussures...", width=300)
        product_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Quantity
        ctk.CTkLabel(form_frame, text="Quantité*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        quantity_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 10", width=150)
        quantity_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Price
        ctk.CTkLabel(form_frame, text="Prix unitaire ($)*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        price_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 15.99", width=150)
        price_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Fees
        ctk.CTkLabel(form_frame, text="Frais supplémentaires ($)", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        fees_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 5.00 (optionnel)", width=150)
        fees_entry.pack(anchor="w", padx=30, pady=(0, 15))
        
        # Date
        ctk.CTkLabel(form_frame, text="Date", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=30, pady=(10, 5))
        date_entry = ctk.CTkEntry(form_frame, placeholder_text="YYYY-MM-DD", width=150)
        date_entry.pack(anchor="w", padx=30, pady=(0, 15))
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        msg_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 12))
        msg_label.pack(pady=10)
        
        def save_purchase():
            try:
                product_name = product_entry.get().strip()
                quantity_str = quantity_entry.get().strip()
                price_str = price_entry.get().strip()
                fees_str = fees_entry.get().strip()
                date_str = date_entry.get().strip()
                
                if not product_name:
                    msg_label.configure(text="Nom du produit requis", text_color="red")
                    return
                    
                if not quantity_str:
                    msg_label.configure(text="Quantité requise", text_color="red")
                    return
                    
                if not price_str:
                    msg_label.configure(text="Prix requis", text_color="red")
                    return
                
                quantity = int(quantity_str)
                price = float(price_str)
                fees = float(fees_str) if fees_str else 0.0
                
                if quantity <= 0:
                    msg_label.configure(text="Quantité doit être > 0", text_color="red")
                    return
                    
                if price <= 0:
                    msg_label.configure(text="Prix doit être > 0", text_color="red")
                    return
                    
                if not re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
                    msg_label.configure(text="Format de date invalide (YYYY-MM-DD)", text_color="red")
                    return
                
                conn.execute("BEGIN TRANSACTION")
                
                try:
                    execute_with_backup("""
                        INSERT INTO purchases (user_email, product_name, quantity, price, fees, date)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (self.user_email, product_name, quantity, price, fees, date_str))
                    
                    execute_with_backup("""
                        DELETE FROM stock 
                        WHERE user_email = ? AND product_name = ?
                    """, (self.user_email, product_name))
                    
                    cursor.execute("""
                        SELECT 
                            COALESCE(SUM(p.quantity), 0) - COALESCE(SUM(s.quantity), 0) as new_stock
                        FROM (
                            SELECT quantity FROM purchases 
                            WHERE user_email = ? AND product_name = ? AND quantity > 0
                        ) p,
                        (
                            SELECT quantity FROM sales 
                            WHERE user_email = ? AND product_name = ? AND quantity > 0
                        ) s
                    """, (self.user_email, product_name, self.user_email, product_name))
                    
                    result = cursor.fetchone()
                    new_stock = int(result[0]) if result and result[0] else 0
                    
                    if new_stock > 0:
                        execute_with_backup("""
                            INSERT INTO stock (user_email, product_name, quantity, last_updated)
                            VALUES (?, ?, ?, ?)
                        """, (self.user_email, product_name, new_stock, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
                    
                    msg_label.configure(
                        text=f"✅ Achat enregistré! Stock mis à jour: {max(new_stock, 0)} unités", 
                        text_color="#16a34a"
                    )
                    
                    frame.after(2000, lambda: [
                        product_entry.delete(0, "end"),
                        quantity_entry.delete(0, "end"),
                        price_entry.delete(0, "end"),
                        fees_entry.delete(0, "end"),
                        msg_label.configure(text="")
                    ])
                    
                except Exception as e:
                    conn.rollback()
                    raise e
                    
            except ValueError as e:
                msg_label.configure(text="Valeur numérique invalide", text_color="red")
            except Exception as e:
                msg_label.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        buttons_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer", width=150, height=40,
                     font=("Segoe UI", 14, "bold"), fg_color="#16a34a", hover_color="#15803d",
                     command=save_purchase).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=150, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=self.show_dashboard_back).pack(side="left", padx=10)
    
    def show_dashboard_back(self):
        for w in self.master.winfo_children():
            w.destroy()
        
        new_dashboard = Dashboard(self.master, self.user_email, 
                                  logout_callback=self.logout_callback)
        new_dashboard.pack(expand=True, fill="both")
    
    # ================================================
    # PAGE PORTEFEUILLE - VERSION CORRIGÉE
    # ================================================
    
    def show_wallet_page(self):
        """Affiche la page complète du portefeuille avec la nouvelle logique"""
        self.pack_forget()
        
        main_container = ctk.CTkFrame(self.master, fg_color="#0f172a")
        main_container.pack(expand=True, fill="both")
        
        canvas = ctk.CTkCanvas(main_container, bg="#0f172a", highlightthickness=0)
        scrollbar = ctk.CTkScrollbar(main_container, orientation="vertical", command=canvas.yview)
        scrollable_frame = ctk.CTkFrame(canvas, fg_color="#0f172a")
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True, padx=(20, 0), pady=20)
        scrollbar.pack(side="right", fill="y", padx=(0, 20), pady=20)
        
        def configure_canvas(event):
            canvas.itemconfig(canvas_window, width=event.width - 40)
        
        canvas.bind("<Configure>", configure_canvas)
        
        frame = scrollable_frame
        
        # Header
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                     command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="👛 Portefeuille Personnel", 
                    font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        # ============ STATISTIQUES ============
        wallet_info = self.calculate_wallet_balance()
        
        stats_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        stats_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkLabel(stats_frame, text="💰 État de votre Portefeuille",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        # Grille pour les statistiques
        stats_grid = ctk.CTkFrame(stats_frame, fg_color="transparent")
        stats_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # NOUVELLE LOGIQUE: Cartes de statistiques (revenus séparés)
        stats_cards = [
            ("💼 Balance Portefeuille\n(Transferts business - dépenses)", f"${wallet_info['wallet_balance']:,.2f}", "#0ea5e9"),
            ("💰 Revenus Personnels\n(Séparés - n'affectent pas la balance)", f"${wallet_info['total_income']:,.2f}", "#10b981"),
            ("📉 Dépenses Personnelles", f"${wallet_info['total_expenses']:,.2f}", "#dc2626"),
            ("📊 Total Disponible\n(Balance + Revenus)", f"${wallet_info['personal_net']:,.2f}", 
             "#22c55e" if wallet_info['personal_net'] >= 0 else "#ef4444"),
            ("💼 Bénéfice Business", f"${wallet_info['business_profit']:,.2f}", "#f59e0b"),
            ("🎯 30% du Bénéfice\n(Théorique)", f"${wallet_info['thirty_percent']:,.2f}", "#8b5cf6"),
            ("🚀 Disponible Transfert\n(Depuis 30%)", f"${wallet_info['available_for_transfer']:,.2f}", 
             "#22c55e" if wallet_info['available_for_transfer'] > 0 else "#64748b"),
            ("📥 Déjà Transféré", f"${wallet_info['total_transferred']:,.2f}", "#0ea5e9")
        ]
        
        for i, (title, value, color) in enumerate(stats_cards):
            row = i // 4
            col = i % 4
            card = ctk.CTkFrame(stats_grid, corner_radius=8, fg_color=color, height=100)
            card.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")
            card.grid_propagate(False)
            
            ctk.CTkLabel(card, text=title, text_color="white", 
                        font=("Segoe UI", 11), wraplength=150).pack(pady=(15, 3), padx=10)
            ctk.CTkLabel(card, text=value, text_color="white", 
                        font=("Segoe UI", 16, "bold")).pack(pady=(0, 15))
            
            stats_grid.grid_columnconfigure(col, weight=1)
        
        # ============ SECTION TRANSFERT ============
        transfer_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        transfer_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkLabel(transfer_frame, text="🔄 Transférer depuis Business",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        transfer_form = ctk.CTkFrame(transfer_frame, fg_color="#0f172a", corner_radius=8)
        transfer_form.pack(fill="x", padx=20, pady=(0, 15))
        
        # Montant disponible
        available_info = wallet_info['available_for_transfer']
        if available_info > 0:
            color = "#22c55e"
            info_text = f"💰 Disponible pour transfert: ${available_info:,.2f}"
        else:
            color = "#64748b"
            info_text = f"💰 Aucun transfert disponible: ${available_info:,.2f}"
        
        ctk.CTkLabel(transfer_form, 
                     text=info_text,
                     font=("Segoe UI", 14), text_color=color).pack(pady=(10, 5))
        
        # Champ de montant
        ctk.CTkLabel(transfer_form, text="Montant à transférer ($):", 
                    font=("Segoe UI", 12), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        
        amount_var = ctk.StringVar()
        amount_entry = ctk.CTkEntry(transfer_form, placeholder_text="Ex: 100.00", 
                                   width=200, textvariable=amount_var)
        amount_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Description
        ctk.CTkLabel(transfer_form, text="Description (optionnel):", 
                    font=("Segoe UI", 12), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        
        desc_entry = ctk.CTkEntry(transfer_form, placeholder_text="Ex: Prélèvement mensuel", 
                                 width=300)
        desc_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        transfer_msg = ctk.CTkLabel(transfer_form, text="", font=("Segoe UI", 11))
        transfer_msg.pack(pady=10)
        
        def execute_transfer():
            try:
                amount_str = amount_var.get().strip()
                description = desc_entry.get().strip()
                
                if not amount_str:
                    transfer_msg.configure(text="Veuillez entrer un montant", text_color="red")
                    return
                
                amount = float(amount_str)
                
                if amount <= 0:
                    transfer_msg.configure(text="Le montant doit être positif", text_color="red")
                    return
                
                success, message = self.transfer_to_wallet(amount, description)
                
                if success:
                    transfer_msg.configure(text=f"✅ {message}", text_color="#22c55e")
                    # Rafraîchir après 2 secondes
                    transfer_form.after(2000, lambda: self.refresh_wallet_page(main_container))
                else:
                    transfer_msg.configure(text=f"❌ {message}", text_color="#ef4444")
                    
            except ValueError:
                transfer_msg.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                transfer_msg.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        ctk.CTkButton(transfer_form, text="🚀 Effectuer le transfert", width=200,
                     fg_color="#8b5cf6", hover_color="#7c3aed",
                     command=execute_transfer).pack(pady=(5, 15))
        
        # ============ SECTION AJOUT RAPIDE ============
        quick_add_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        quick_add_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkLabel(quick_add_frame, text="⚡ Ajout Rapide",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        quick_grid = ctk.CTkFrame(quick_add_frame, fg_color="transparent")
        quick_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # Formulaire d'ajout rapide - REVENU (NOUVEAU: sans affecter la balance)
        income_frame = ctk.CTkFrame(quick_grid, fg_color="#0f172a", corner_radius=8)
        income_frame.grid(row=0, column=0, padx=5, pady=5, sticky="nsew")
        
        ctk.CTkLabel(income_frame, text="➕ Ajouter Revenu", 
                    font=("Segoe UI", 14, "bold"), text_color="#22c55e").pack(pady=(10, 5))
        
        income_amount = ctk.CTkEntry(income_frame, placeholder_text="Montant ($)", width=150, height=35)
        income_amount.pack(pady=5)
        
        income_source = ctk.CTkEntry(income_frame, placeholder_text="Source", width=150, height=35)
        income_source.pack(pady=5)
        
        income_msg = ctk.CTkLabel(income_frame, text="", font=("Segoe UI", 10))
        income_msg.pack(pady=5)
        
        def add_quick_income():
            try:
                amount_str = income_amount.get().strip()
                source = income_source.get().strip()
                
                if not amount_str:
                    income_msg.configure(text="Montant requis", text_color="red")
                    return
                    
                amount = float(amount_str)
                if amount <= 0:
                    income_msg.configure(text="Montant doit être > 0", text_color="red")
                    return
                    
                if not source:
                    income_msg.configure(text="Source requise", text_color="red")
                    return
                
                # Utiliser la nouvelle méthode qui N'ajoute PAS de transfert
                success, message = self.add_personal_income_without_transfer(
                    amount, source, "Autre", ""
                )
                
                if success:
                    income_msg.configure(text="✅ Revenu ajouté !", text_color="#22c55e")
                    
                    income_amount.delete(0, "end")
                    income_source.delete(0, "end")
                    
                    income_frame.after(1000, lambda: self.refresh_wallet_page(main_container))
                else:
                    income_msg.configure(text=f"❌ {message}", text_color="#ef4444")
                
            except ValueError:
                income_msg.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                income_msg.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        ctk.CTkButton(income_frame, text="💾 Enregistrer", width=120, height=35,
                     fg_color="#16a34a", hover_color="#15803d",
                     command=add_quick_income).pack(pady=(5, 10))
        
        # Formulaire d'ajout rapide - DÉPENSE
        expense_frame = ctk.CTkFrame(quick_grid, fg_color="#0f172a", corner_radius=8)
        expense_frame.grid(row=0, column=1, padx=5, pady=5, sticky="nsew")
        
        ctk.CTkLabel(expense_frame, text="➖ Ajouter Dépense", 
                    font=("Segoe UI", 14, "bold"), text_color="#ef4444").pack(pady=(10, 5))
        
        expense_amount = ctk.CTkEntry(expense_frame, placeholder_text="Montant ($)", width=150, height=35)
        expense_amount.pack(pady=5)
        
        expense_category_var = ctk.StringVar(value="Nourriture")
        expense_categories = ["Nourriture", "Transport", "Loisirs", "Shopping", "Autre"]
        expense_category = ctk.CTkOptionMenu(expense_frame, values=expense_categories, 
                                           variable=expense_category_var, width=150, height=35)
        expense_category.pack(pady=5)
        
        expense_msg = ctk.CTkLabel(expense_frame, text="", font=("Segoe UI", 10))
        expense_msg.pack(pady=5)
        
        def add_quick_expense():
            try:
                amount_str = expense_amount.get().strip()
                category = expense_category_var.get()
                
                if not amount_str:
                    expense_msg.configure(text="Montant requis", text_color="red")
                    return
                    
                amount = float(amount_str)
                if amount <= 0:
                    expense_msg.configure(text="Montant doit être > 0", text_color="red")
                    return
                
                # Vérifier si l'utilisateur peut se permettre cette dépense
                # (balance du portefeuille + revenus personnels)
                if not self.can_afford_personal_expense(amount):
                    expense_msg.configure(
                        text=f"❌ Solde insuffisant! Total disponible: ${wallet_info['personal_net']:.2f}",
                        text_color="#ef4444"
                    )
                    return
                
                # Utiliser la méthode qui crée un transfert négatif
                success, message = self.add_personal_expense_with_transfer(
                    amount, category, ""
                )
                
                if success:
                    expense_msg.configure(text="✅ Dépense ajoutée !", text_color="#22c55e")
                    
                    expense_amount.delete(0, "end")
                    
                    expense_frame.after(1000, lambda: self.refresh_wallet_page(main_container))
                else:
                    expense_msg.configure(text=f"❌ {message}", text_color="#ef4444")
                
            except ValueError:
                expense_msg.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                expense_msg.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        ctk.CTkButton(expense_frame, text="💾 Enregistrer", width=120, height=35,
                     fg_color="#dc2626", hover_color="#b91c1c",
                     command=add_quick_expense).pack(pady=(5, 10))
        
        # Section explication
        equal_frame = ctk.CTkFrame(quick_grid, fg_color="#0f172a", corner_radius=8)
        equal_frame.grid(row=0, column=2, padx=5, pady=5, sticky="nsew")
        
        ctk.CTkLabel(equal_frame, text="📋 Explication Système", 
                    font=("Segoe UI", 14, "bold"), text_color="#8b5cf6").pack(pady=(10, 5))
        
        explanation = (
            "NOUVELLE LOGIQUE PORTEFEUILLE:\n\n"
            "1. Revenus → Enregistrés séparément\n"
            "   (N'affectent PAS la balance)\n"
            "2. Dépenses → - sur balance portefeuille\n"
            "3. Transfert business → depuis les 30%\n"
            "4. Total disponible = Balance + Revenus\n"
        )
        
        ctk.CTkLabel(equal_frame, text=explanation, 
                    font=("Segoe UI", 11), text_color="#cbd5e1",
                    wraplength=200, justify="left").pack(pady=5, padx=10)
        
        ctk.CTkButton(equal_frame, text="🔄 Actualiser", width=120, height=35,
                     fg_color="#8b5cf6", hover_color="#7c3aed",
                     command=lambda: self.refresh_wallet_page(main_container)).pack(pady=(5, 10))
        
        quick_grid.grid_columnconfigure(0, weight=1)
        quick_grid.grid_columnconfigure(1, weight=1)
        quick_grid.grid_columnconfigure(2, weight=1)
        
        # ============ SECTION ACTIONS ============
        actions_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        actions_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkLabel(actions_frame, text="📋 Plus d'Actions",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        buttons_grid = ctk.CTkFrame(actions_frame, fg_color="transparent")
        buttons_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        buttons = [
            ("📝 Revenu Complet", lambda: self.show_add_personal_income(main_container)),
            ("📝 Dépense Complète", lambda: self.show_add_personal_expense(main_container)),
            ("📋 Historique Revenus", lambda: self.show_income_history(main_container)),
            ("📋 Historique Dépenses", lambda: self.show_expense_history(main_container)),
            ("📋 Historique Transferts", lambda: self.show_transfer_history(main_container)),
            ("📊 Analyse Détails", lambda: self.show_wallet_analysis(main_container)),
            ("🔄 Rafraîchir", lambda: self.refresh_wallet_page(main_container))
        ]
        
        for i, (text, command) in enumerate(buttons):
            row = i // 3
            col = i % 3
            btn = ctk.CTkButton(buttons_grid, text=text, width=180, height=45,
                               font=("Segoe UI", 12, "bold"), 
                               fg_color="#334155", hover_color="#475569",
                               command=command)
            btn.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
            buttons_grid.grid_columnconfigure(col, weight=1)
        
        # ============ SECTION GRAPHIQUE ============
        chart_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        chart_frame.pack(fill="both", expand=True, pady=(0, 20), padx=10)
        
        ctk.CTkLabel(chart_frame, text="📈 Évolution du Portefeuille",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        self.create_wallet_chart(chart_frame)
        
        # ============ SECTION EXPLICATION ============
        explanation_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        explanation_frame.pack(fill="x", pady=(0, 30), padx=10)
        
        ctk.CTkLabel(explanation_frame, text="📝 Comment ça marche ?",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        explanation_text = (
            "💰 NOUVELLE LOGIQUE PORTEFEUILLE :\n\n"
            "1. Dashboard Business:\n"
            "   - Balance Business = Ventes - Achats\n"
            "   - Bénéfice Net = Ventes - Achats - Frais - Dépenses\n"
            "   - Les 30% du bénéfice sont calculés automatiquement\n\n"
            "2. Dashboard Portefeuille:\n"
            "   - Balance Portefeuille = argent transféré depuis les 30% - dépenses\n"
            "   - Revenus Personnels = enregistrés séparément (n'affectent PAS la balance)\n"
            "   - 30% du bénéfice = montant théorique disponible pour transfert\n"
            "   - Disponible pour transfert = 30% - déjà transféré\n"
            "   - Total Disponible = Balance Portefeuille + Revenus Personnels\n\n"
            "3. Quand une dépense est ajoutée:\n"
            "   - Crée une entrée dans personal_expenses\n"
            "   - Crée un transfert NÉGATIF depuis le portefeuille\n"
            "   - Réduit la balance portefeuille IMMÉDIATEMENT\n\n"
            "4. Quand un revenu est ajouté:\n"
            "   - Crée une entrée dans personal_income SEULEMENT\n"
            "   - N'affecte PAS la balance du portefeuille\n"
            "   - Est ajouté au 'Total Disponible' pour les dépenses\n"
        )
        
        ctk.CTkLabel(explanation_frame, text=explanation_text, 
                    font=("Segoe UI", 12), text_color="#cbd5e1",
                    wraplength=800, justify="left").pack(anchor="w", padx=20, pady=(0, 15))
    
    def refresh_wallet_page(self, old_container):
        old_container.destroy()
        self.show_wallet_page()
    
    def show_add_personal_income(self, parent_container):
        income_window = ctk.CTkToplevel(parent_container)
        income_window.title("Ajouter un Revenu Personnel")
        income_window.geometry("500x600")
        income_window.configure(fg_color="#0f172a")
        income_window.grab_set()
        
        ctk.CTkLabel(income_window, text="➕ Ajouter un Revenu Personnel", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        form_frame = ctk.CTkFrame(income_window, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        ctk.CTkLabel(form_frame, text="Montant ($)*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(20, 5))
        amount_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 500.00", width=300)
        amount_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Source*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        source_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: Salaire, Freelance...", width=300)
        source_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Catégorie", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        category_var = ctk.StringVar(value="Autre")
        categories = ["Salaire", "Freelance", "Investissement", "Cadeau", "Vente personnelle", "Autre"]
        category_menu = ctk.CTkOptionMenu(form_frame, values=categories, variable=category_var, width=300)
        category_menu.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Description", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        desc_entry = ctk.CTkTextbox(form_frame, width=300, height=80)
        desc_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Date", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        date_entry = ctk.CTkEntry(form_frame, placeholder_text="YYYY-MM-DD", width=300)
        date_entry.pack(anchor="w", padx=20, pady=(0, 10))
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        msg_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 12))
        msg_label.pack(pady=10)
        
        def save_income():
            try:
                amount_str = amount_entry.get().strip()
                source = source_entry.get().strip()
                category = category_var.get()
                description = desc_entry.get("1.0", "end-1c").strip()
                date = date_entry.get().strip()
                
                if not amount_str:
                    msg_label.configure(text="Montant requis", text_color="red")
                    return
                    
                amount = float(amount_str)
                if amount <= 0:
                    msg_label.configure(text="Le montant doit être positif", text_color="red")
                    return
                    
                if not source:
                    msg_label.configure(text="La source est obligatoire", text_color="red")
                    return
                    
                if not re.match(r'^\d{4}-\d{2}-\d{2}$', date):
                    msg_label.configure(text="Format de date invalide (YYYY-MM-DD)", text_color="red")
                    return
                
                # Utiliser la nouvelle méthode qui N'ajoute PAS de transfert
                success, message = self.add_personal_income_without_transfer(
                    amount, source, category, description
                )
                
                if success:
                    msg_label.configure(text="✅ Revenu ajouté avec succès !", text_color="#16a34a")
                    
                    income_window.after(2000, income_window.destroy)
                    self.refresh_wallet_page(parent_container)
                else:
                    msg_label.configure(text=f"❌ {message}", text_color="red")
                
            except ValueError:
                msg_label.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                msg_label.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        buttons_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer", width=150, height=40,
                     font=("Segoe UI", 14, "bold"), fg_color="#16a34a", hover_color="#15803d",
                     command=save_income).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=150, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=income_window.destroy).pack(side="left", padx=10)
    
    def show_add_personal_expense(self, parent_container):
        expense_window = ctk.CTkToplevel(parent_container)
        expense_window.title("Ajouter une Dépense Personnelle")
        expense_window.geometry("500x550")
        expense_window.configure(fg_color="#0f172a")
        expense_window.grab_set()
        
        ctk.CTkLabel(expense_window, text="➖ Ajouter une Dépense Personnelle", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        form_frame = ctk.CTkFrame(expense_window, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        ctk.CTkLabel(form_frame, text="Montant ($)*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(20, 5))
        amount_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 50.00", width=300)
        amount_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Catégorie*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        category_var = ctk.StringVar(value="Nourriture")
        categories = ["Nourriture", "Transport", "Logement", "Loisirs", "Santé", "Shopping", "Éducation", "Autre"]
        category_menu = ctk.CTkOptionMenu(form_frame, values=categories, variable=category_var, width=300)
        category_menu.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Description", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        desc_entry = ctk.CTkTextbox(form_frame, width=300, height=80)
        desc_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        ctk.CTkLabel(form_frame, text="Date", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        date_entry = ctk.CTkEntry(form_frame, placeholder_text="YYYY-MM-DD", width=300)
        date_entry.pack(anchor="w", padx=20, pady=(0, 10))
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        msg_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 12))
        msg_label.pack(pady=10)
        
        def save_expense():
            try:
                amount_str = amount_entry.get().strip()
                category = category_var.get()
                description = desc_entry.get("1.0", "end-1c").strip()
                date = date_entry.get().strip()
                
                if not amount_str:
                    msg_label.configure(text="Montant requis", text_color="red")
                    return
                    
                amount = float(amount_str)
                if amount <= 0:
                    msg_label.configure(text="Le montant doit être positif", text_color="red")
                    return
                    
                if not re.match(r'^\d{4}-\d{2}-\d{2}$', date):
                    msg_label.configure(text="Format de date invalide (YYYY-MM-DD)", text_color="red")
                    return
                
                # Vérifier si l'utilisateur peut se permettre cette dépense
                if not self.can_afford_personal_expense(amount):
                    wallet_info = self.calculate_wallet_balance()
                    msg_label.configure(
                        text=f"❌ Solde insuffisant! Total disponible: ${wallet_info['personal_net']:.2f}",
                        text_color="#ef4444"
                    )
                    return
                
                # Utiliser la méthode qui crée un transfert négatif
                success, message = self.add_personal_expense_with_transfer(
                    amount, category, description
                )
                
                if success:
                    msg_label.configure(text="✅ Dépense ajoutée avec succès !", text_color="#16a34a")
                    
                    expense_window.after(2000, expense_window.destroy)
                    self.refresh_wallet_page(parent_container)
                else:
                    msg_label.configure(text=f"❌ {message}", text_color="red")
                
            except ValueError:
                msg_label.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                msg_label.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        buttons_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer", width=150, height=40,
                     font=("Segoe UI", 14, "bold"), fg_color="#dc2626", hover_color="#b91c1c",
                     command=save_expense).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=150, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=expense_window.destroy).pack(side="left", padx=10)
    
    def show_income_history(self, parent_container):
        try:
            history_window = ctk.CTkToplevel(parent_container)
            history_window.title("Historique des Revenus Personnels")
            history_window.geometry("900x600")
            history_window.configure(fg_color="#0f172a")
            history_window.grab_set()
            
            ctk.CTkLabel(history_window, text="📋 Historique des Revenus Personnels", 
                        font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
            
            table_frame = ctk.CTkFrame(history_window, fg_color="#1e293b", corner_radius=10)
            table_frame.pack(fill="both", expand=True, padx=20, pady=10)
            
            cursor.execute("""
                SELECT date, amount, source, category, description
                FROM personal_income
                WHERE user_email = ?
                ORDER BY date DESC
            """, (self.user_email,))
            
            data = cursor.fetchall()
            
            tree_frame = ctk.CTkFrame(table_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Date", "Montant", "Source", "Catégorie", "Description")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=150, anchor="center")
            
            total_amount = 0
            for date_str, amount, source, category, description in data:
                total_amount += amount
                tree.insert("", "end", values=(
                    date_str, 
                    f"${amount:,.2f}",
                    source,
                    category,
                    description[:50] + "..." if description and len(description) > 50 else description or ""
                ))
            
            style = ttk.Style()
            style.theme_use("default")
            style.configure("Treeview", 
                           background="#1e293b",
                           foreground="white",
                           fieldbackground="#1e293b",
                           rowheight=25,
                           font=("Segoe UI", 10))
            style.configure("Treeview.Heading", 
                           background="#334155",
                           foreground="white",
                           font=("Segoe UI", 11, "bold"))
            style.map("Treeview", background=[("selected", "#475569")])
            
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            total_frame = ctk.CTkFrame(table_frame, fg_color="transparent")
            total_frame.pack(fill="x", padx=10, pady=(5, 0))
            
            ctk.CTkLabel(total_frame, text=f"📊 Total: {len(data)} revenus | Montant total: ${total_amount:,.2f}",
                         font=("Segoe UI", 12, "bold"), text_color="#22c55e").pack(side="left")
            
            ctk.CTkButton(history_window, text="Fermer", width=100,
                         command=history_window.destroy).pack(pady=20)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher l'historique: {str(e)}")
    
    def show_expense_history(self, parent_container):
        try:
            history_window = ctk.CTkToplevel(parent_container)
            history_window.title("Historique des Dépenses Personnelles")
            history_window.geometry("900x600")
            history_window.configure(fg_color="#0f172a")
            history_window.grab_set()
            
            ctk.CTkLabel(history_window, text="📋 Historique des Dépenses Personnelles", 
                        font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
            
            table_frame = ctk.CTkFrame(history_window, fg_color="#1e293b", corner_radius=10)
            table_frame.pack(fill="both", expand=True, padx=20, pady=10)
            
            cursor.execute("""
                SELECT date, amount, category, description
                FROM personal_expenses
                WHERE user_email = ?
                ORDER BY date DESC
            """, (self.user_email,))
            
            data = cursor.fetchall()
            
            tree_frame = ctk.CTkFrame(table_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Date", "Montant", "Catégorie", "Description")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=180, anchor="center")
            
            total_amount = 0
            for date_str, amount, category, description in data:
                total_amount += amount
                tree.insert("", "end", values=(
                    date_str, 
                    f"${amount:,.2f}",
                    category,
                    description[:60] + "..." if description and len(description) > 60 else description or ""
                ))
            
            style = ttk.Style()
            style.theme_use("default")
            style.configure("Treeview", 
                           background="#1e293b",
                           foreground="white",
                           fieldbackground="#1e293b",
                           rowheight=25,
                           font=("Segoe UI", 10))
            style.configure("Treeview.Heading", 
                           background="#334155",
                           foreground="white",
                           font=("Segoe UI", 11, "bold"))
            style.map("Treeview", background=[("selected", "#475569")])
            
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            total_frame = ctk.CTkFrame(table_frame, fg_color="transparent")
            total_frame.pack(fill="x", padx=10, pady=(5, 0))
            
            ctk.CTkLabel(total_frame, text=f"📊 Total: {len(data)} dépenses | Montant total: ${total_amount:,.2f}",
                         font=("Segoe UI", 12, "bold"), text_color="#ef4444").pack(side="left")
            
            ctk.CTkButton(history_window, text="Fermer", width=100,
                         command=history_window.destroy).pack(pady=20)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher l'historique: {str(e)}")
    
    def show_transfer_history(self, parent_container):
        try:
            history_window = ctk.CTkToplevel(parent_container)
            history_window.title("Historique des Transferts")
            history_window.geometry("900x600")
            history_window.configure(fg_color="#0f172a")
            history_window.grab_set()
            
            ctk.CTkLabel(history_window, text="📋 Historique des Transferts", 
                        font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
            
            table_frame = ctk.CTkFrame(history_window, fg_color="#1e293b", corner_radius=10)
            table_frame.pack(fill="both", expand=True, padx=20, pady=10)
            
            cursor.execute("""
                SELECT date, amount, from_field, to_field, description, created_at
                FROM wallet_transfers
                WHERE user_email = ?
                ORDER BY created_at DESC
            """, (self.user_email,))
            
            data = cursor.fetchall()
            
            tree_frame = ctk.CTkFrame(table_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Date", "Montant", "De", "Vers", "Description", "Heure")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=120, anchor="center")
            
            total_amount = 0
            for date_str, amount, from_field, to_field, description, created_at in data:
                total_amount += amount
                tree.insert("", "end", values=(
                    date_str, 
                    f"${amount:,.2f}",
                    from_field,
                    to_field,
                    description,
                    created_at[11:19] if created_at and len(created_at) > 10 else "N/A"
                ))
            
            style = ttk.Style()
            style.theme_use("default")
            style.configure("Treeview", 
                           background="#1e293b",
                           foreground="white",
                           fieldbackground="#1e293b",
                           rowheight=25,
                           font=("Segoe UI", 10))
            style.configure("Treeview.Heading", 
                           background="#334155",
                           foreground="white",
                           font=("Segoe UI", 11, "bold"))
            style.map("Treeview", background=[("selected", "#475569")])
            
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            total_frame = ctk.CTkFrame(table_frame, fg_color="transparent")
            total_frame.pack(fill="x", padx=10, pady=(5, 0))
            
            ctk.CTkLabel(total_frame, text=f"📊 Total: {len(data)} transferts | Montant total: ${total_amount:,.2f}",
                         font=("Segoe UI", 12, "bold"), text_color="#0ea5e9").pack(side="left")
            
            ctk.CTkButton(history_window, text="Fermer", width=100,
                         command=history_window.destroy).pack(pady=20)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher l'historique: {str(e)}")
    
    def show_wallet_analysis(self, parent_container):
        try:
            wallet_info = self.calculate_wallet_balance()
            
            analysis_window = ctk.CTkToplevel(parent_container)
            analysis_window.title("Analyse du Portefeuille")
            analysis_window.geometry("600x500")
            analysis_window.configure(fg_color="#0f172a")
            analysis_window.grab_set()
            
            ctk.CTkLabel(analysis_window, text="📊 Analyse du Portefeuille", 
                        font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
            
            analysis_frame = ctk.CTkFrame(analysis_window, fg_color="#1e293b", corner_radius=10)
            analysis_frame.pack(fill="both", expand=True, padx=20, pady=10)
            
            analysis_text = (
                f"📈 Bénéfice Business Actuel: ${wallet_info['business_profit']:,.2f}\n\n"
                f"📊 30% du Bénéfice (théorique): ${wallet_info['thirty_percent']:,.2f}\n"
                f"📥 Déjà transféré: ${wallet_info['total_transferred']:,.2f}\n"
                f"🚀 Disponible pour transfert: ${wallet_info['available_for_transfer']:,.2f}\n\n"
                f"💰 Revenus Personnels: ${wallet_info['total_income']:,.2f}\n"
                f"📉 Dépenses Personnelles: ${wallet_info['total_expenses']:,.2f}\n\n"
                f"💼 Balance Portefeuille: ${wallet_info['wallet_balance']:,.2f}\n"
                f"📊 Total Disponible: ${wallet_info['personal_net']:,.2f}\n\n"
            )
            
            # Ajouter des conseils
            if wallet_info['available_for_transfer'] > 0:
                analysis_text += "💡 Conseil: Vous pouvez transférer de l'argent depuis votre business!\n"
            elif wallet_info['business_profit'] <= 0:
                analysis_text += "⚠️ Attention: Votre business n'est pas rentable actuellement.\n"
            elif wallet_info['personal_net'] < 0:
                analysis_text += "⚠️ Attention: Votre total disponible est négatif.\n"
            else:
                analysis_text += "✅ Votre situation financière est saine!\n"
            
            ctk.CTkLabel(analysis_frame, text=analysis_text, 
                        font=("Segoe UI", 14), text_color="#cbd5e1",
                        wraplength=500, justify="left").pack(pady=20, padx=20)
            
            buttons_frame = ctk.CTkFrame(analysis_frame, fg_color="transparent")
            buttons_frame.pack(pady=20)
            
            if wallet_info['available_for_transfer'] > 0:
                ctk.CTkButton(buttons_frame, text="🔄 Transférer", width=150, height=40,
                             fg_color="#8b5cf6", hover_color="#7c3aed",
                             command=lambda: [analysis_window.destroy(), 
                                            self.show_wallet_page()]).pack(side="left", padx=10)
            
            ctk.CTkButton(buttons_frame, text="➕ Ajouter Revenu", width=150, height=40,
                         fg_color="#16a34a", hover_color="#15803d",
                         command=lambda: [analysis_window.destroy(), 
                                        self.show_add_personal_income(parent_container)]).pack(side="left", padx=10)
            
            ctk.CTkButton(buttons_frame, text="Fermer", width=100, height=40,
                         fg_color="#64748b", hover_color="#475569",
                         command=analysis_window.destroy).pack(side="left", padx=10)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher l'analyse: {str(e)}")
    
    def create_wallet_chart(self, parent_frame):
        try:
            monthly_data = self.get_wallet_monthly_data()
            
            if not monthly_data:
                ctk.CTkLabel(parent_frame, text="Aucune donnée disponible pour le moment",
                            font=("Segoe UI", 14), text_color="#94a3b8").pack(pady=50)
                return
            
            months = [data["month"] for data in monthly_data]
            incomes = [data["income"] for data in monthly_data]
            expenses = [data["expenses"] for data in monthly_data]
            transfers = [data["transfers"] for data in monthly_data]
            
            fig = Figure(figsize=(8, 4), dpi=100, facecolor='#1e293b')
            
            ax1 = fig.add_subplot(121)
            
            bar_width = 0.25
            indices = range(len(months))
            
            ax1.bar([i - bar_width for i in indices], incomes, width=bar_width, 
                  label='Revenus', color='#0ea5e9')
            ax1.bar(indices, expenses, width=bar_width, 
                  label='Dépenses', color='#dc2626')
            ax1.bar([i + bar_width for i in indices], transfers, width=bar_width, 
                  label='Transferts', color='#8b5cf6')
            
            ax1.set_facecolor('#1e293b')
            ax1.set_title('Revenus vs Dépenses vs Transferts', color='white', fontsize=12, pad=10)
            ax1.set_xlabel('Mois', color='white')
            ax1.set_ylabel('Montant ($)', color='white')
            ax1.set_xticks(indices)
            ax1.set_xticklabels(months, color='white')
            ax1.tick_params(colors='white')
            ax1.legend(facecolor='#1e293b', labelcolor='white', fontsize=8)
            ax1.grid(True, alpha=0.3, color='#475569')
            
            for spine in ax1.spines.values():
                spine.set_color('white')
            
            ax2 = fig.add_subplot(122)
            
            wallet_balances = []
            balance = 0
            for data in monthly_data:
                # Note: Les revenus n'affectent pas la balance dans cette nouvelle logique
                balance += data["transfers"] - data["expenses"]
                wallet_balances.append(balance)
            
            ax2.plot(months, wallet_balances, marker='o', color='#22c55e', linewidth=2)
            ax2.fill_between(months, wallet_balances, alpha=0.2, color='#22c55e')
            
            ax2.set_facecolor('#1e293b')
            ax2.set_title('Évolution Balance Portefeuille', color='white', fontsize=12, pad=10)
            ax2.set_xlabel('Mois', color='white')
            ax2.set_ylabel('Balance ($)', color='white')
            ax2.set_xticks(indices)
            ax2.set_xticklabels(months, color='white')
            ax2.tick_params(colors='white')
            ax2.grid(True, alpha=0.3, color='#475569')
            
            for spine in ax2.spines.values():
                spine.set_color('white')
            
            canvas = FigureCanvasTkAgg(fig, master=parent_frame)
            canvas.draw()
            canvas.get_tk_widget().pack(fill="both", expand=True, padx=20, pady=10)
            
        except Exception as e:
            logging.error(f"Erreur création graphique: {str(e)}")
            ctk.CTkLabel(parent_frame, text="Erreur lors de la création du graphique",
                        font=("Segoe UI", 14), text_color="#ef4444").pack(pady=50)
    
    def get_wallet_monthly_data(self):
        monthly_data = []
        
        try:
            for i in range(5, -1, -1):
                date_start = (datetime.now().replace(day=1) - timedelta(days=30*i))
                month_start = date_start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                next_month = month_start.replace(month=month_start.month+1) if month_start.month < 12 else month_start.replace(year=month_start.year+1, month=1)
                
                month_start_str = month_start.strftime("%Y-%m-%d")
                next_month_str = next_month.strftime("%Y-%m-%d")
                
                # Revenus du mois
                cursor.execute(
                    """SELECT COALESCE(SUM(amount), 0) 
                       FROM personal_income 
                       WHERE user_email = ? AND date >= ? AND date < ?""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_income_result = cursor.fetchone()
                month_income = float(month_income_result[0]) if month_income_result and month_income_result[0] else 0.0
                
                # Dépenses du mois
                cursor.execute(
                    """SELECT COALESCE(SUM(amount), 0) 
                       FROM personal_expenses 
                       WHERE user_email = ? AND date >= ? AND date < ?""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_expenses_result = cursor.fetchone()
                month_expenses = float(month_expenses_result[0]) if month_expenses_result and month_expenses_result[0] else 0.0
                
                # Transferts du mois (positifs et négatifs)
                cursor.execute(
                    """SELECT COALESCE(SUM(amount), 0) 
                       FROM wallet_transfers 
                       WHERE user_email = ? AND date >= ? AND date < ? AND to_field = 'wallet_balance'""",
                    (self.user_email, month_start_str, next_month_str)
                )
                month_transfers_result = cursor.fetchone()
                month_transfers = float(month_transfers_result[0]) if month_transfers_result and month_transfers_result[0] else 0.0
                
                monthly_data.append({
                    "month": month_start.strftime("%b %y"),
                    "income": round(month_income, 2),
                    "expenses": round(month_expenses, 2),
                    "transfers": round(month_transfers, 2)
                })
            
        except Exception as e:
            logging.error(f"Erreur récupération données mensuelles: {str(e)}")
        
        return monthly_data
    
    # ================================================
    # MÉTHODES DE VÉRIFICATION DE STOCK
    # ================================================
    
    def verify_stock_integrity(self):
        try:
            self.sync_stock_table()
            
            cursor.execute("""
                SELECT 
                    p.product_name,
                    SUM(p.quantity) as total_purchased,
                    COALESCE(SUM(s.quantity), 0) as total_sold,
                    COALESCE(st.quantity, 0) as stock_quantity,
                    (SUM(p.quantity) - COALESCE(SUM(s.quantity), 0)) as calculated_stock
                FROM purchases p
                LEFT JOIN sales s ON p.product_name = s.product_name AND p.user_email = s.user_email
                LEFT JOIN stock st ON p.product_name = st.product_name AND p.user_email = st.user_email
                WHERE p.user_email = ?
                GROUP BY p.product_name
                HAVING (SUM(p.quantity) - COALESCE(SUM(s.quantity), 0)) != COALESCE(st.quantity, 0)
                   OR (st.quantity IS NULL AND (SUM(p.quantity) - COALESCE(SUM(s.quantity), 0)) > 0)
            """, (self.user_email,))
            
            discrepancies = cursor.fetchall()
            
            if discrepancies:
                report = "⚠️ **Rapport d'anomalies de stock:**\n\n"
                for product, purchased, sold, stock_qty, calculated in discrepancies:
                    report += f"📦 **{product}**:\n"
                    report += f"   - Acheté: {purchased}\n"
                    report += f"   - Vendu: {sold}\n"
                    report += f"   - Stock actuel: {stock_qty}\n"
                    report += f"   - Stock calculé: {calculated}\n"
                    report += f"   - Différence: {calculated - stock_qty}\n\n"
                
                report_window = ctk.CTkToplevel(self)
                report_window.title("Vérification du Stock")
                report_window.geometry("600x400")
                report_window.grab_set()
                
                textbox = ctk.CTkTextbox(report_window, width=580, height=300)
                textbox.pack(padx=10, pady=10)
                textbox.insert("1.0", report)
                
                buttons_frame = ctk.CTkFrame(report_window, fg_color="transparent")
                buttons_frame.pack(pady=10)
                
                ctk.CTkButton(buttons_frame, text="🔄 Corriger automatiquement", 
                             command=lambda: [self.fix_stock_discrepancies(), report_window.destroy()]).pack(side="left", padx=5)
                
                ctk.CTkButton(buttons_frame, text="📦 Voir le stock", 
                             command=lambda: [report_window.destroy(), self.show_stock_page()]).pack(side="left", padx=5)
                
                ctk.CTkButton(buttons_frame, text="Fermer", 
                             command=report_window.destroy).pack(side="left", padx=5)
            else:
                messagebox.showinfo("Vérification du Stock", "✅ Aucune anomalie détectée! Le stock est synchronisé.")
                
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la vérification: {str(e)}")
    
    def fix_stock_discrepancies(self):
        try:
            self.sync_stock_table()
            messagebox.showinfo("Succès", "✅ Stock corrigé avec succès!")
            self.show_dashboard_back()
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Erreur lors de la correction: {str(e)}")
    
    # ================================================
    # AUTRES MÉTHODES (simplifiées pour la démo)
    # ================================================
    
    def show_stock_page(self):
        self.pack_forget()
        self.sync_stock_table()
        self.create_stock_page()
    
    def create_stock_page(self):
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="📦 Gestion du Stock", 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        ctk.CTkButton(header_frame, text="🔄 Rafraîchir", width=100,
                      command=self.refresh_stock_page).pack(side="right")
        
        table_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        table_frame.pack(expand=True, fill="both", pady=10)
        
        self.load_stock_data(table_frame)
    
    def load_stock_data(self, parent_frame):
        try:
            for widget in parent_frame.winfo_children():
                widget.destroy()
            
            self.sync_stock_table()
            
            cursor.execute("""
                SELECT s.product_name, s.quantity, s.last_updated,
                       COALESCE(SUM(p.quantity), 0) as total_purchased,
                       COALESCE(SUM(sales.quantity), 0) as total_sold
                FROM stock s
                LEFT JOIN purchases p ON s.product_name = p.product_name AND s.user_email = p.user_email
                LEFT JOIN sales ON s.product_name = sales.product_name AND s.user_email = sales.user_email
                WHERE s.user_email = ? 
                GROUP BY s.product_name, s.quantity, s.last_updated
                ORDER BY s.quantity DESC, s.product_name
            """, (self.user_email,))
            
            stock_data = cursor.fetchall()
            
            cursor.execute("""
                SELECT p.product_name, SUM(p.quantity) as total_purchased, 
                       COALESCE(SUM(s.quantity), 0) as total_sold
                FROM purchases p
                LEFT JOIN sales s ON p.product_name = s.product_name AND p.user_email = s.user_email
                WHERE p.user_email = ?
                GROUP BY p.product_name
                HAVING SUM(p.quantity) <= COALESCE(SUM(s.quantity), 0)
            """, (self.user_email,))
            
            sold_out_data = cursor.fetchall()
            
            if stock_data:
                ctk.CTkLabel(parent_frame, text="📦 Produits en stock", 
                           font=("Segoe UI", 18, "bold"), text_color="#22c55e").pack(anchor="w", padx=20, pady=(20, 10))
                
                tree_frame = ctk.CTkFrame(parent_frame, fg_color="#1e293b")
                tree_frame.pack(expand=True, fill="both", padx=20, pady=(0, 20))
                
                columns = ("Produit", "Quantité", "Acheté", "Vendu", "Dernière mise à jour")
                tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=10)
                
                for col in columns:
                    tree.heading(col, text=col)
                    tree.column(col, width=120, anchor="center")
                
                total_stock = 0
                for product, quantity, last_updated, purchased, sold in stock_data:
                    total_stock += quantity
                    tree.insert("", "end", values=(
                        product, 
                        f"{quantity}",
                        f"{int(purchased)}",
                        f"{int(sold)}",
                        last_updated[:10] if last_updated else "N/A"
                    ))
                
                style = ttk.Style()
                style.theme_use("default")
                style.configure("Treeview", 
                               background="#1e293b",
                               foreground="white",
                               fieldbackground="#1e293b",
                               rowheight=25,
                               font=("Segoe UI", 10))
                style.configure("Treeview.Heading", 
                               background="#334155",
                               foreground="white",
                               font=("Segoe UI", 11, "bold"))
                style.map("Treeview", background=[("selected", "#475569")])
                
                scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
                tree.configure(yscrollcommand=scrollbar.set)
                
                tree.pack(side="left", fill="both", expand=True)
                scrollbar.pack(side="right", fill="y")
                
                total_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
                total_frame.pack(fill="x", padx=20, pady=(0, 10))
                
                ctk.CTkLabel(total_frame, text=f"📊 Total: {len(stock_data)} produits en stock | Quantité totale: {total_stock}",
                           font=("Segoe UI", 12, "bold"), text_color="#22c55e").pack(side="left")
            else:
                ctk.CTkLabel(parent_frame, text="📭 Aucun produit en stock pour le moment",
                           font=("Segoe UI", 14), text_color="#94a3b8").pack(pady=50)
            
            if sold_out_data:
                ctk.CTkLabel(parent_frame, text="📭 Produits épuisés (vendus)", 
                           font=("Segoe UI", 18, "bold"), text_color="#ef4444").pack(anchor="w", padx=20, pady=(20, 10))
                
                tree_frame2 = ctk.CTkFrame(parent_frame, fg_color="#1e293b")
                tree_frame2.pack(expand=True, fill="both", padx=20, pady=(0, 20))
                
                columns2 = ("Produit", "Total acheté", "Total vendu", "Statut")
                tree2 = ttk.Treeview(tree_frame2, columns=columns2, show="headings", height=5)
                
                for col in columns2:
                    tree2.heading(col, text=col)
                    tree2.column(col, width=140, anchor="center")
                
                for product, purchased, sold in sold_out_data:
                    tree2.insert("", "end", values=(
                        product, 
                        f"{int(purchased)}",
                        f"{int(sold)}",
                        "🔄 Épuisé"
                    ))
                
                tree2.configure(style="Treeview")
                
                scrollbar2 = ttk.Scrollbar(tree_frame2, orient="vertical", command=tree2.yview)
                tree2.configure(yscrollcommand=scrollbar2.set)
                
                tree2.pack(side="left", fill="both", expand=True)
                scrollbar2.pack(side="right", fill="y")
                
        except Exception as e:
            logging.error(f"Erreur chargement données stock: {str(e)}")
            ctk.CTkLabel(parent_frame, text="Erreur lors du chargement des données",
                        font=("Segoe UI", 14), text_color="#ef4444").pack(pady=50)
    
    def refresh_stock_page(self):
        self.show_stock_page()
    
    # Méthodes simplifiées pour les autres pages
    def show_sales_history(self):
        self.show_transaction_history_with_filters("sales", "📋 Historique des Ventes")
    
    def show_purchases_history(self):
        self.show_transaction_history("purchases", "📋 Historique des Achats")
    
    def show_transaction_history_with_filters(self, table_name, title):
        self.pack_forget()
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text=title, 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        self.sales_table_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        self.sales_table_frame.pack(expand=True, fill="both", pady=10)
        
        self.load_sales_data(self.sales_table_frame, table_name)
    
    def load_sales_data(self, parent_frame, table_name, product_filter="", date_start="", date_end="", sort_by="date_desc"):
        try:
            for widget in parent_frame.winfo_children():
                widget.destroy()
            
            query = """SELECT product_name, quantity, price, date 
                       FROM sales 
                       WHERE user_email = ? AND quantity > 0"""
            params = [self.user_email]
            
            if product_filter:
                query += " AND product_name LIKE ?"
                params.append(f"%{product_filter}%")
            
            if date_start:
                query += " AND date >= ?"
                params.append(date_start)
            
            if date_end:
                query += " AND date <= ?"
                params.append(date_end)
            
            query += " ORDER BY date DESC"
            
            cursor.execute(query, tuple(params))
            data = cursor.fetchall()
            
            tree_frame = ctk.CTkFrame(parent_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Produit", "Quantité", "Prix unitaire", "Total", "Date")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=120, anchor="center")
            
            total_ventes = 0
            total_quantite = 0
            for product, qty, price, date_str in data:
                total = qty * price
                total_ventes += total
                total_quantite += qty
                tree.insert("", "end", values=(product, f"{qty}", f"${price:.2f}", 
                                              f"${total:.2f}", date_str))
            
            style = ttk.Style()
            style.theme_use("default")
            style.configure("Treeview", 
                           background="#1e293b",
                           foreground="white",
                           fieldbackground="#1e293b",
                           rowheight=25,
                           font=("Segoe UI", 10))
            style.configure("Treeview.Heading", 
                           background="#334155",
                           foreground="white",
                           font=("Segoe UI", 11, "bold"))
            style.map("Treeview", background=[("selected", "#475569")])
            
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
            totals_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
            totals_frame.pack(fill="x", padx=10, pady=(5, 0))
            
            ctk.CTkLabel(totals_frame, text=f"📊 Total: {len(data)} ventes | Quantité totale: {total_quantite} | Chiffre d'affaires: ${total_ventes:.2f}",
                         font=("Segoe UI", 12, "bold"), text_color="#22c55e").pack(side="left")
            
        except Exception as e:
            logging.error(f"Erreur chargement données ventes: {str(e)}")
            ctk.CTkLabel(parent_frame, text="Erreur lors du chargement des données",
                        font=("Segoe UI", 14), text_color="#ef4444").pack(pady=50)
    
    def show_transaction_history(self, table_name, title):
        try:
            self.pack_forget()
            frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
            frame.pack(expand=True, fill="both", padx=20, pady=20)
            
            header_frame = ctk.CTkFrame(frame, fg_color="transparent")
            header_frame.pack(fill="x", pady=(0, 20))
            
            ctk.CTkButton(header_frame, text="← Retour", width=100,
                          command=self.show_dashboard_back).pack(side="left")
            
            ctk.CTkLabel(header_frame, text=title, 
                         font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
            
            cursor.execute(
                """SELECT product_name, quantity, price, fees, sale_price_min, date 
                   FROM purchases 
                   WHERE user_email = ? AND quantity > 0
                   ORDER BY date DESC""",
                (self.user_email,)
            )
            data = cursor.fetchall()
            
            tree_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
            tree_frame.pack(expand=True, fill="both", pady=10)
            
            columns = ("Produit", "Quantité", "Prix", "Frais", "Prix vente min", "Total achat", "Date")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=15)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=110, anchor="center")
            
            for product, qty, price, fees, sale_price_min, date_str in data:
                total = (qty * price) + (fees or 0)
                tree.insert("", "end", values=(product, f"{qty}", f"${price:.2f}", 
                                              f"${fees:.2f}" if fees else "$0.00",
                                              f"${sale_price_min:.2f}" if sale_price_min else "$0.00",
                                              f"${total:.2f}", date_str))
            
            style = ttk.Style()
            style.theme_use("default")
            style.configure("Treeview", 
                           background="#1e293b",
                           foreground="white",
                           fieldbackground="#1e293b",
                           rowheight=25,
                           font=("Segoe UI", 10))
            style.configure("Treeview.Heading", 
                           background="#334155",
                           foreground="white",
                           font=("Segoe UI", 11, "bold"))
            style.map("Treeview", background=[("selected", "#475569")])
            
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True, padx=10, pady=10)
            scrollbar.pack(side="right", fill="y", padx=(0, 10), pady=10)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher l'historique: {str(e)}")
            self.show_dashboard_back()
    
    def show_advanced_analysis(self):
        try:
            self.pack_forget()
            frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
            frame.pack(expand=True, fill="both", padx=20, pady=20)
            
            header_frame = ctk.CTkFrame(frame, fg_color="transparent")
            header_frame.pack(fill="x", pady=(0, 20))
            
            ctk.CTkButton(header_frame, text="← Retour", width=100,
                          command=self.show_dashboard_back).pack(side="left")
            
            ctk.CTkLabel(header_frame, text="📊 Analyse Avancée des Produits", 
                         font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
            
            self.analysis_results_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
            self.analysis_results_frame.pack(expand=True, fill="both", pady=10)
            
            self.load_analysis_data()
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher l'analyse: {str(e)}")
            self.show_dashboard_back()
    
    def load_analysis_data(self, product_filter="", analysis_type="top_selling_qty", order="desc", limit=20):
        try:
            for widget in self.analysis_results_frame.winfo_children():
                widget.destroy()
            
            query = f"""
                SELECT 
                    product_name,
                    SUM(quantity) as total_quantity,
                    SUM(quantity * price) as total_revenue,
                    COUNT(*) as sales_count,
                    AVG(price) as avg_price
                FROM sales 
                WHERE user_email = ? AND quantity > 0
                {f"AND product_name LIKE ?" if product_filter else ""}
                GROUP BY product_name
                ORDER BY total_quantity DESC
                LIMIT ?
            """
            params = [self.user_email]
            if product_filter:
                params.append(f"%{product_filter}%")
            params.append(20)
            
            cursor.execute(query, tuple(params))
            data = cursor.fetchall()
            
            tree_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Produit", "Quantité vendue", "Chiffre d'affaires", "Prix moyen", "Nombre de ventes")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=140, anchor="center")
            
            total_qty = 0
            total_revenue = 0
            for product, qty, revenue, count, avg_price in data:
                total_qty += qty
                total_revenue += revenue
                tree.insert("", "end", values=(
                    product, 
                    f"{qty:.0f}", 
                    f"${revenue:.2f}", 
                    f"${avg_price:.2f}" if avg_price else "$0.00",
                    f"{count}"
                ))
            
            title_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            title_frame.pack(fill="x", padx=10, pady=(10, 0))
            
            ctk.CTkLabel(title_frame, 
                        text=f"📦 TOP 20 PRODUITS LES PLUS VENDUS",
                        font=("Segoe UI", 16, "bold"), text_color="#22c55e").pack(side="left")
            
            summary_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            summary_frame.pack(fill="x", padx=10, pady=(5, 10))
            
            ctk.CTkLabel(summary_frame, 
                        text=f"Total: {len(data)} produits | Quantité totale: {total_qty:.0f} | CA total: ${total_revenue:.2f}",
                        font=("Segoe UI", 12), text_color="#cbd5e1").pack(side="left")
            
            style = ttk.Style()
            style.theme_use("default")
            style.configure("Treeview", 
                           background="#1e293b",
                           foreground="white",
                           fieldbackground="#1e293b",
                           rowheight=25,
                           font=("Segoe UI", 10))
            style.configure("Treeview.Heading", 
                           background="#334155",
                           foreground="white",
                           font=("Segoe UI", 11, "bold"))
            style.map("Treeview", background=[("selected", "#475569")])
            
            scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
            tree.configure(yscrollcommand=scrollbar.set)
            
            tree.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")
            
        except Exception as e:
            logging.error(f"Erreur chargement analyse: {str(e)}")
            ctk.CTkLabel(self.analysis_results_frame, text="Erreur lors du chargement des données",
                        font=("Segoe UI", 14), text_color="#ef4444").pack(pady=50)
    
    def show_financial_details(self):
        try:
            self.pack_forget()
            frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
            frame.pack(expand=True, fill="both", padx=20, pady=20)
            
            header_frame = ctk.CTkFrame(frame, fg_color="transparent")
            header_frame.pack(fill="x", pady=(0, 20))
            
            ctk.CTkButton(header_frame, text="← Retour", width=100,
                          command=self.show_dashboard_back).pack(side="left")
            
            ctk.CTkLabel(header_frame, text="📊 Détails Financiers Complets", 
                         font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
            
            stats = self.calculate_stats()
            monthly = self.get_monthly_profits()
            
            details_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
            details_frame.pack(expand=True, fill="both", pady=10)
            
            scroll_frame = ctk.CTkScrollableFrame(details_frame, fg_color="#1e293b")
            scroll_frame.pack(expand=True, fill="both", padx=20, pady=20)
            
            ctk.CTkLabel(scroll_frame, text="📈 Résumé Financier Détaillé", 
                        font=("Segoe UI", 20, "bold"), text_color="white").pack(anchor="w", pady=(0, 15))
            
            details_items = [
                (f"💰 Ventes totales: ${stats['total_sales']:,.2f}", 
                 "Argent reçu des clients"),
                
                (f"🛒 Achats marchandises: ${stats['total_purchases_no_fees']:,.2f}", 
                 "Coût des produits achetés (sans frais)"),
                
                (f"📄 Frais d'achat: ${stats['total_purchase_fees']:,.2f}", 
                 "Frais supplémentaires sur les achats"),
                
                (f"🧾 Dépenses business: ${stats['total_expenses']:,.2f}", 
                 "Autres dépenses"),
                
                (f"📦 Valeur du stock: ${stats['stock_value']:,.2f}", 
                 "Valeur des produits non vendus"),
                
                (f"💼 Balance Business: ${stats['balance']:,.2f}", 
                 f"Ventes - Achats marchandises"),
                
                (f"📈 Bénéfice net: ${stats['profit']:,.2f}", 
                 f"Ventes - Achats - Frais - Dépenses")
            ]
            
            for main_text, sub_text in details_items:
                ctk.CTkLabel(scroll_frame, text=main_text, 
                            font=("Segoe UI", 16), text_color="#cbd5e1").pack(anchor="w", pady=(8, 0))
                ctk.CTkLabel(scroll_frame, text=f"   → {sub_text}", 
                            font=("Segoe UI", 12), text_color="#94a3b8").pack(anchor="w", pady=(0, 8))
            
            if stats['total_sales'] > 0:
                profit_margin = (stats['profit'] / stats['total_sales']) * 100
                margin_color = "#22c55e" if profit_margin >= 0 else "#ef4444"
                margin_text = f"📊 Marge bénéficiaire nette: {profit_margin:,.1f}%"
                
                ctk.CTkLabel(scroll_frame, text=margin_text, 
                            font=("Segoe UI", 16), text_color=margin_color).pack(anchor="w", pady=15)
            
        except Exception as e:
            messagebox.showerror("Erreur", f"Impossible d'afficher les détails: {str(e)}")
            self.show_dashboard_back()
    
    # ================================================
    # MÉTHODES BACKUP ET RESTAURATION
    # ================================================
    
    def show_backup_page(self):
        """Affiche la page de gestion des backups"""
        backup_window = ctk.CTkToplevel(self)
        backup_window.title("Sauvegarde Cloud")
        backup_window.geometry("500x450")
        backup_window.configure(fg_color="#0f172a")
        backup_window.grab_set()
        
        ctk.CTkLabel(backup_window, text="☁️ Gestion des Sauvegardes", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        frame = ctk.CTkFrame(backup_window, fg_color="#1e293b", corner_radius=10)
        frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Informations
        info_text = (
            "Système de sauvegarde automatique:\n\n"
            "✓ Backup local créé toutes les 10 écritures\n"
            "✓ Upload automatique vers Google Drive\n"
            "✓ Les 5 derniers backups sont conservés\n"
            "✓ Sécurisé avec sqlite3 backup()\n"
            "✓ Backup manuel disponible à tout moment\n"
        )
        
        ctk.CTkLabel(frame, text=info_text, 
                    font=("Segoe UI", 12), text_color="#cbd5e1",
                    wraplength=400, justify="left").pack(pady=20, padx=20)
        
        status_label = ctk.CTkLabel(frame, text="", font=("Segoe UI", 11))
        status_label.pack(pady=10)
        
        def perform_backup():
            status_label.configure(text="⏳ Création du backup en cours...", text_color="#f59e0b")
            backup_window.update()
            
            def backup_thread():
                try:
                    backup_path = safe_sqlite_backup()
                    if backup_path:
                        status_label.configure(text="✅ Backup créé et uploadé avec succès!", text_color="#22c55e")
                    else:
                        status_label.configure(text="❌ Erreur lors du backup", text_color="#ef4444")
                except Exception as e:
                    status_label.configure(text=f"❌ Erreur: {str(e)}", text_color="#ef4444")
            
            threading.Thread(target=backup_thread, daemon=True).start()
        
        def check_auth():
            status_label.configure(text="⏳ Vérification de l'authentification...", text_color="#f59e0b")
            backup_window.update()
            
            def auth_thread():
                try:
                    service = get_drive_service()
                    if service:
                        status_label.configure(text="✅ Connecté à Google Drive!", text_color="#22c55e")
                    else:
                        status_label.configure(text="❌ Non connecté à Google Drive", text_color="#ef4444")
                except Exception as e:
                    status_label.configure(text=f"❌ Erreur: {str(e)}", text_color="#ef4444")
            
            threading.Thread(target=auth_thread, daemon=True).start()
        
        # Boutons
        buttons_frame = ctk.CTkFrame(frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="🔄 Backup Manuel", width=180, height=40,
                     fg_color="#0ea5e9", hover_color="#0284c7",
                     command=perform_backup).pack(pady=5)
        
        ctk.CTkButton(buttons_frame, text="🔐 Vérifier Connexion", width=180, height=40,
                     fg_color="#8b5cf6", hover_color="#7c3aed",
                     command=check_auth).pack(pady=5)
        
        ctk.CTkButton(buttons_frame, text="📁 Ouvrir Dossier Backups", width=180, height=40,
                     fg_color="#64748b", hover_color="#475569",
                     command=lambda: os.startfile(BACKUP_DIR) if os.path.exists(BACKUP_DIR) else None).pack(pady=5)
        
        ctk.CTkButton(buttons_frame, text="Fermer", width=180, height=40,
                     fg_color="#dc2626", hover_color="#b91c1c",
                     command=backup_window.destroy).pack(pady=5)
    
    def show_restore_page(self):
        """Affiche la page de restauration"""
        restore_window = ctk.CTkToplevel(self)
        restore_window.title("Restauration depuis Backup")
        restore_window.geometry("500x400")
        restore_window.configure(fg_color="#0f172a")
        restore_window.grab_set()
        
        ctk.CTkLabel(restore_window, text="🔄 Restauration depuis Backup", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        frame = ctk.CTkFrame(restore_window, fg_color="#1e293b", corner_radius=10)
        frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        warning_text = (
            "⚠️ ATTENTION: La restauration écrasera la base de données actuelle!\n\n"
            "Une sauvegarde de précaution sera créée automatiquement.\n"
            "Cette opération ne peut pas être annulée.\n"
        )
        
        ctk.CTkLabel(frame, text=warning_text, 
                    font=("Segoe UI", 12), text_color="#ef4444",
                    wraplength=400, justify="left").pack(pady=20, padx=20)
        
        status_label = ctk.CTkLabel(frame, text="", font=("Segoe UI", 11))
        status_label.pack(pady=10)
        
        def restore_from_local():
            try:
                # Chercher le dernier backup local
                if not os.path.exists(BACKUP_DIR):
                    status_label.configure(text="❌ Aucun dossier backup trouvé", text_color="#ef4444")
                    return
                
                backup_files = [f for f in os.listdir(BACKUP_DIR) if f.endswith('.db')]
                if not backup_files:
                    status_label.configure(text="❌ Aucun backup local trouvé", text_color="#ef4444")
                    return
                
                backup_files.sort(reverse=True)
                latest_backup = os.path.join(BACKUP_DIR, backup_files[0])
                
                if messagebox.askyesno("Confirmation", 
                                     f"Restauration depuis:\n{backup_files[0]}\n\nConfirmer?"):
                    status_label.configure(text="⏳ Restauration en cours...", text_color="#f59e0b")
                    restore_window.update()
                    
                    success, message = restore_database(latest_backup)
                    if success:
                        status_label.configure(text="✅ " + message, text_color="#22c55e")
                        restore_window.after(3000, lambda: [restore_window.destroy(), self.show_dashboard_back()])
                    else:
                        status_label.configure(text="❌ " + message, text_color="#ef4444")
                        
            except Exception as e:
                status_label.configure(text=f"❌ Erreur: {str(e)}", text_color="#ef4444")
        
        def restore_from_cloud():
            if not messagebox.askyesno("Confirmation", 
                                      "Télécharger et restaurer depuis Google Drive?\n\nCette opération peut prendre du temps."):
                return
            
            status_label.configure(text="⏳ Téléchargement depuis Google Drive...", text_color="#f59e0b")
            restore_window.update()
            
            def restore_thread():
                try:
                    backup_path = download_latest_backup()
                    if not backup_path:
                        status_label.configure(text="❌ Aucun backup trouvé sur Google Drive", text_color="#ef4444")
                        return
                    
                    status_label.configure(text="⏳ Restauration en cours...", text_color="#f59e0b")
                    restore_window.update()
                    
                    success, message = restore_database(backup_path)
                    if success:
                        status_label.configure(text="✅ " + message, text_color="#22c55e")
                        restore_window.after(3000, lambda: [restore_window.destroy(), self.show_dashboard_back()])
                    else:
                        status_label.configure(text="❌ " + message, text_color="#ef4444")
                        
                except Exception as e:
                    status_label.configure(text=f"❌ Erreur: {str(e)}", text_color="#ef4444")
            
            threading.Thread(target=restore_thread, daemon=True).start()
        
        # Boutons
        buttons_frame = ctk.CTkFrame(frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Depuis Backup Local", width=200, height=40,
                     fg_color="#0ea5e9", hover_color="#0284c7",
                     command=restore_from_local).pack(pady=5)
        
        ctk.CTkButton(buttons_frame, text="☁️ Depuis Google Drive", width=200, height=40,
                     fg_color="#8b5cf6", hover_color="#7c3aed",
                     command=restore_from_cloud).pack(pady=5)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=200, height=40,
                     fg_color="#dc2626", hover_color="#b91c1c",
                     command=restore_window.destroy).pack(pady=5)