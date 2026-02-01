# stock.py
import customtkinter as ctk
from database import conn, cursor

class StockPage(ctk.CTkFrame):
    def __init__(self, master, user_email, back_callback=None):
        super().__init__(master)
        self.user_email = user_email
        self.back_callback = back_callback
        self.create_ui()

    def create_ui(self):
        frame = self
        ctk.CTkLabel(frame, text="📦 Gestion Stock", font=("Segoe UI", 22, "bold")).pack(pady=10)

        # Liste des produits
        products = cursor.execute(
            "SELECT product_name, SUM(quantity) as qty FROM purchases WHERE user_email=? GROUP BY product_name",
            (self.user_email,)
        ).fetchall()

        for name, qty in products:
            ctk.CTkLabel(frame, text=f"{name} — Quantité: {qty}", font=("Segoe UI", 16)).pack(pady=5)

        ctk.CTkButton(frame, text="← Retour Dashboard", width=200,
                      command=self.back_callback).pack(pady=10)
