import customtkinter as ctk

def show_wallet_page(app, user_email):
    app.clear()
    frame = ctk.CTkFrame(app.container)
    frame.pack(expand=True, fill="both", padx=20, pady=20)

    ctk.CTkLabel(frame, text="👛 Portefeuille", font=("Segoe UI",22,"bold")).pack(pady=20)
    ctk.CTkLabel(frame, text=f"Portefeuille de {user_email}\n\nFonctionnalité à venir...",
                 font=("Segoe UI",16)).pack(pady=10)

    ctk.CTkButton(frame, text="Retour Dashboard", width=200,
                  command=lambda: app.show_dashboard(user_email)).pack(pady=20)
