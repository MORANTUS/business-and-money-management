import customtkinter as ctk
import sqlite3
from dashboard import Dashboard

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Connexion à la base de données
DB_FILE = 'business_manager.db'
conn = sqlite3.connect(DB_FILE, check_same_thread=False)
cursor = conn.cursor()

# Créer la table des utilisateurs si elle n'existe pas
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE,
    password TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
""")
conn.commit()

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Business & Money Manager")
        self.geometry("1000x600")

        self.container = ctk.CTkFrame(self)
        self.container.pack(expand=True, fill="both")

        self.show_welcome_page()

    # ---------------- PAGE ACCUEIL ----------------
    def show_welcome_page(self):
        self.clear()
        frame = ctk.CTkFrame(self.container)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(frame, text="Bienvenue", font=("Segoe UI", 26, "bold")).pack(pady=25)
        ctk.CTkButton(frame, text="Se connecter", width=220, command=self.show_login_page).pack(pady=10)
        ctk.CTkButton(frame, text="S'inscrire", width=220, command=self.show_register_page).pack(pady=10)

    # ---------------- INSCRIPTION ----------------
    def show_register_page(self):
        self.clear()
        frame = ctk.CTkFrame(self.container)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(frame, text="Créer un compte", font=("Segoe UI", 22, "bold")).pack(pady=15)
        email = ctk.CTkEntry(frame, placeholder_text="Email", width=300)
        email.pack(pady=5)
        password = ctk.CTkEntry(frame, placeholder_text="Mot de passe", show="*", width=300)
        password.pack(pady=5)
        msg = ctk.CTkLabel(frame, text="")
        msg.pack()

        def register():
            e = email.get().strip()
            p = password.get().strip()
            if not e or not p:
                msg.configure(text="Tous les champs sont obligatoires", text_color="red")
                return
            
            # Vérifier si l'utilisateur existe déjà
            cursor.execute("SELECT email FROM users WHERE email = ?", (e,))
            if cursor.fetchone():
                msg.configure(text="Utilisateur déjà existant", text_color="red")
                return
            
            # Insérer le nouvel utilisateur
            try:
                cursor.execute(
                    "INSERT INTO users (email, password) VALUES (?, ?)",
                    (e, p)  # Note: En production, il faudrait hacher le mot de passe
                )
                conn.commit()
                self.show_login_page()
            except Exception as ex:
                msg.configure(text=f"Erreur: {str(ex)}", text_color="red")

        ctk.CTkButton(frame, text="S'inscrire", width=220, command=register).pack(pady=15)
        ctk.CTkButton(frame, text="Retour", width=220, command=self.show_welcome_page).pack()

    # ---------------- CONNEXION ----------------
    def show_login_page(self):
        self.clear()
        frame = ctk.CTkFrame(self.container)
        frame.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(frame, text="Connexion", font=("Segoe UI", 22, "bold")).pack(pady=15)
        email = ctk.CTkEntry(frame, placeholder_text="Email", width=300)
        email.pack(pady=5)
        password = ctk.CTkEntry(frame, placeholder_text="Mot de passe", show="*", width=300)
        password.pack(pady=5)
        msg = ctk.CTkLabel(frame, text="")
        msg.pack()

        def login():
            e = email.get().strip()
            p = password.get().strip()
            
            # Vérifier dans la base de données
            cursor.execute("SELECT password FROM users WHERE email = ?", (e,))
            result = cursor.fetchone()
            
            if result and result[0] == p:  # Note: En production, vérifier le hash
                self.show_dashboard(e)
            else:
                msg.configure(text="Email ou mot de passe incorrect", text_color="red")

        ctk.CTkButton(frame, text="Se connecter", width=220, command=login).pack(pady=15)
        ctk.CTkButton(frame, text="Retour", width=220, command=self.show_welcome_page).pack()

    # ---------------- DASHBOARD ----------------
    def show_dashboard(self, user_email):
        self.clear()
        from dashboard import Dashboard
        dashboard = Dashboard(self.container, user_email, logout_callback=self.show_welcome_page)
        dashboard.pack(expand=True, fill="both")

    # ---------------- UTILS ----------------
    def clear(self):
        for w in self.container.winfo_children():
            w.destroy()

if __name__ == "__main__":
    try:
        app = App()
        app.mainloop()
    finally:
        # Fermer proprement la connexion à la base de données
        if 'conn' in locals():
            conn.close()