#!/usr/bin/env python3
"""
Script de configuration pour Google Drive Backup
"""

import os
import json
import sys

def check_credentials():
    """Vérifie si credentials.json existe"""
    if os.path.exists("credentials.json"):
        print("✅ credentials.json déjà présent")
        return True
    
    print("""
    ⚠️  CRÉDENTIALS GOOGLE DRIVE MANQUANTS
    
    Pour utiliser Google Drive Backup, vous devez :
    
    1. Aller sur : https://console.cloud.google.com
    2. Créer un projet
    3. Activer Google Drive API
    4. Créer des identifiants OAuth 2.0
    5. Télécharger le fichier JSON
    6. Le renommer en 'credentials.json'
    7. Le placer dans ce dossier
    
    Ou utilisez le mode 'Test Setup' ci-dessous.
    """)
    
    choice = input("Voulez-vous créer un fichier de test ? (oui/non): ").lower()
    
    if choice == 'oui':
        create_test_credentials()
        return True
    
    return False

def create_test_credentials():
    """Crée un fichier credentials.json de test"""
    test_credentials = {
        "installed": {
            "client_id": "INSÉREZ_VOTRE_CLIENT_ID",
            "project_id": "business-manager-test",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "client_secret": "INSÉREZ_VOTRE_CLIENT_SECRET",
            "redirect_uris": ["http://localhost"]
        }
    }
    
    with open("credentials.json", "w") as f:
        json.dump(test_credentials, f, indent=2)
    
    print("""
    📄 Fichier credentials.json créé.
    
    ⚠️  REMPLACEZ LES VALEURS :
    
    1. 'INSÉREZ_VOTRE_CLIENT_ID' → Votre vrai Client ID
    2. 'INSÉREZ_VOTRE_CLIENT_SECRET' → Votre vrai Client Secret
    
    Pour obtenir ces valeurs :
    - console.cloud.google.com
    - APIs & Services → Identifiants
    - Cliquez sur votre client OAuth 2.0
    """)

def setup_backup_folder():
    """Crée le dossier de backups"""
    if not os.path.exists("backups"):
        os.makedirs("backups")
        print("✅ Dossier 'backups' créé")
    else:
        print("✅ Dossier 'backups' existe déjà")

if __name__ == "__main__":
    print("🔧 Configuration Google Drive Backup\n")
    
    setup_backup_folder()
    
    if check_credentials():
        print("\n✅ Configuration terminée !")
        print("Lancez l'application et cliquez sur '☁️ Backup Cloud'")
    else:
        print("\n❌ Configuration incomplète")
        print("L'application fonctionnera mais sans Google Drive Backup")
    
    input("\nAppuyez sur Entrée pour quitter...")