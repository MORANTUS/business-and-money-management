import customtkinter as ctk
from database import conn, cursor
from datetime import datetime

def show_expenses_page(app, user_email):
    app.clear()
    frame = ctk.CTkFrame(app.container)
    frame.pack(expand=True, fill="both", padx=20, pady=20)

    ctk.CTkLabel(frame, text="💸 Ajouter Dépense", font=("Segoe UI",22,"bold")).pack(pady=10)

    amount = ctk.CTkEntry(frame, placeholder_text="Montant", width=300)
    amount.pack(pady=5)
    desc = ctk.CTkEntry(frame, placeholder_text="Description", width=300)
    desc.pack(pady=5)
    msg = ctk.CTkLabel(frame, text="")
    msg.pack(pady=5)

    def add_expense():
        try:
            a = float(amount.get().strip())
            d = desc.get().strip()
            date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if a<=0 or not d:
                msg.configure(text="Remplissez correctement tous les champs", text_color="red")
                return

            cursor.execute("INSERT INTO business_expenses (user_email, amount, description, date) VALUES (?, ?, ?, ?)",
                           (user_email, a, d, date))
            conn.commit()
            msg.configure(text="Dépense ajoutée avec succès ✅", text_color="green")
        except Exception as e:
            msg.configure(text=str(e), text_color="red")

    ctk.CTkButton(frame, text="Ajouter Dépense", width=200, command=add_expense).pack(pady=15)
    ctk.CTkButton(frame, text="Retour Dashboard", width=200,
                  command=lambda: app.show_dashboard(user_email)).pack()
