# purchases.py
import customtkinter as ctk
from database import conn, cursor
from datetime import datetime, date
import re

class PurchasesPage(ctk.CTkFrame):
    def __init__(self, master, user_email, back_callback=None):
        super().__init__(master)
        self.user_email = user_email
        self.back_callback = back_callback
        self.configure(fg_color="#0f172a")
        self.create_ui()

    def create_ui(self):
        # Frame principal avec défilement si nécessaire
        main_frame = ctk.CTkScrollableFrame(self, fg_color="#0f172a")
        main_frame.pack(expand=True, fill="both", padx=20, pady=20)

        # Titre
        ctk.CTkLabel(main_frame, text="➕ Ajouter un Achat de Produit", 
                    font=("Segoe UI", 24, "bold"), text_color="white").pack(pady=15)

        # Frame pour les champs
        form_frame = ctk.CTkFrame(main_frame, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="x", pady=10, padx=10)

        # ============ SECTION 1 : INFORMATION PRODUIT ============
        ctk.CTkLabel(form_frame, text="📦 Information du Produit", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        # Nom du produit
        ctk.CTkLabel(form_frame, text="Nom du Produit *", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20)
        self.product_name_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: iPhone 13, T-shirt coton...", 
                                             width=400, height=35)
        self.product_name_entry.pack(anchor="w", padx=20, pady=(0, 10))

        # ============ SECTION 2 : DÉTAILS ACHAT ============
        ctk.CTkLabel(form_frame, text="💰 Détails de l'Achat", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        # Grille pour les champs numériques
        grid_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        grid_frame.pack(fill="x", padx=20, pady=10)

        # Ligne 1
        ctk.CTkLabel(grid_frame, text="Quantité *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=0, column=0, sticky="w", padx=(0, 20), pady=5)
        self.quantity_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 10", width=150, height=35)
        self.quantity_entry.grid(row=1, column=0, sticky="w", padx=(0, 20), pady=(0, 15))

        ctk.CTkLabel(grid_frame, text="Prix d'achat unitaire *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=0, column=1, sticky="w", padx=(0, 20), pady=5)
        self.unit_price_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 49.99 ($)", width=150, height=35)
        self.unit_price_entry.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=(0, 15))

        # Ligne 2
        ctk.CTkLabel(grid_frame, text="Frais supplémentaires", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=2, column=0, sticky="w", padx=(0, 20), pady=5)
        self.fees_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 15.50 (transport, etc.)", width=150, height=35)
        self.fees_entry.grid(row=3, column=0, sticky="w", padx=(0, 20), pady=(0, 15))
        self.fees_entry.insert(0, "0")

        ctk.CTkLabel(grid_frame, text="Prix de vente minimum", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=2, column=1, sticky="w", padx=(0, 20), pady=5)
        self.sale_price_min_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 79.99 ($)", width=150, height=35)
        self.sale_price_min_entry.grid(row=3, column=1, sticky="w", padx=(0, 20), pady=(0, 15))
        self.sale_price_min_entry.insert(0, "0")

        # Ligne 3 - Date
        ctk.CTkLabel(grid_frame, text="Date d'achat *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=4, column=0, sticky="w", padx=(0, 20), pady=5)
        
        date_frame = ctk.CTkFrame(grid_frame, fg_color="transparent", width=150, height=35)
        date_frame.grid(row=5, column=0, sticky="w")
        today = date.today()
        self.date_entry = ctk.CTkEntry(date_frame, placeholder_text="YYYY-MM-DD", width=120, height=35)
        self.date_entry.pack(side="left")
        self.date_entry.insert(0, today.strftime("%Y-%m-%d"))
        
        # Bouton pour aujourd'hui
        ctk.CTkButton(date_frame, text="📅", width=30, height=35,
                     command=self.set_today_date).pack(side="left", padx=(5, 0))

        # ============ SECTION 3 : CALCULS AUTOMATIQUES ============
        ctk.CTkLabel(form_frame, text="🧮 Calculs Automatiques", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        self.calc_frame = ctk.CTkFrame(form_frame, fg_color="#0f172a", corner_radius=8)
        self.calc_frame.pack(fill="x", padx=20, pady=10)

        # Labels pour les calculs
        self.total_cost_label = ctk.CTkLabel(self.calc_frame, text="Coût total (sans frais): $0.00", 
                                           font=("Segoe UI", 14), text_color="#cbd5e1")
        self.total_cost_label.pack(anchor="w", pady=2)

        self.total_with_fees_label = ctk.CTkLabel(self.calc_frame, text="Coût total (avec frais): $0.00", 
                                               font=("Segoe UI", 14), text_color="#cbd5e1")
        self.total_with_fees_label.pack(anchor="w", pady=2)

        self.cost_per_unit_label = ctk.CTkLabel(self.calc_frame, text="Coût par unité: $0.00", 
                                              font=("Segoe UI", 14), text_color="#cbd5e1")
        self.cost_per_unit_label.pack(anchor="w", pady=2)

        self.min_profit_label = ctk.CTkLabel(self.calc_frame, text="Profit minimum par unité: $0.00", 
                                           font=("Segoe UI", 14), text_color="#cbd5e1")
        self.min_profit_label.pack(anchor="w", pady=2)

        # Bouton pour calculer
        ctk.CTkButton(form_frame, text="📊 Calculer les Totaux", width=200, height=35,
                     command=self.calculate_totals, fg_color="#3b0764", hover_color="#4c1d95").pack(anchor="w", padx=20, pady=(5, 15))

        # ============ SECTION 4 : BOUTONS ============
        buttons_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)

        # Message d'erreur/succès
        self.msg_label = ctk.CTkLabel(buttons_frame, text="", font=("Segoe UI", 14))
        self.msg_label.pack(pady=5)

        # Boutons d'action
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer l'Achat", width=220, height=45,
                     font=("Segoe UI", 16, "bold"), fg_color="#16a34a", hover_color="#15803d",
                     command=self.save_purchase).pack(pady=10)

        ctk.CTkButton(buttons_frame, text="📥 Enregistrer & Ajouter un Autre", width=220, height=40,
                     font=("Segoe UI", 14), fg_color="#0ea5e9", hover_color="#0284c7",
                     command=self.save_and_add_another).pack(pady=5)

        ctk.CTkButton(buttons_frame, text="🔄 Réinitialiser le Formulaire", width=220, height=40,
                     font=("Segoe UI", 14), fg_color="#f59e0b", hover_color="#d97706",
                     command=self.reset_form).pack(pady=5)

        ctk.CTkButton(buttons_frame, text="← Retour au Dashboard", width=220, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=self.back_callback).pack(pady=10)

        # Lier le calcul automatique
        self.bind_auto_calculate()

    def bind_auto_calculate(self):
        """Lier les événements de saisie pour calcul automatique"""
        entries_to_bind = [
            self.quantity_entry,
            self.unit_price_entry,
            self.fees_entry,
            self.sale_price_min_entry
        ]
        
        for entry in entries_to_bind:
            entry.bind("<KeyRelease>", lambda e: self.calculate_totals())

    def set_today_date(self):
        """Définir la date d'aujourd'hui"""
        today = date.today()
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, today.strftime("%Y-%m-%d"))

    def calculate_totals(self):
        """Calcule les totaux automatiquement"""
        try:
            # Récupérer les valeurs
            qty = float(self.quantity_entry.get() or 0)
            unit_price = float(self.unit_price_entry.get() or 0)
            fees = float(self.fees_entry.get() or 0)
            sale_price_min = float(self.sale_price_min_entry.get() or 0)

            # Calculs
            subtotal = qty * unit_price
            total_with_fees = subtotal + fees
            cost_per_unit = total_with_fees / qty if qty > 0 else 0
            min_profit_per_unit = sale_price_min - cost_per_unit if sale_price_min > 0 else 0

            # Mettre à jour les labels
            self.total_cost_label.configure(text=f"Coût total (sans frais): ${subtotal:,.2f}")
            self.total_with_fees_label.configure(text=f"Coût total (avec frais): ${total_with_fees:,.2f}")
            self.cost_per_unit_label.configure(text=f"Coût par unité: ${cost_per_unit:,.2f}")
            
            # Couleur pour le profit minimum
            profit_color = "#16a34a" if min_profit_per_unit >= 0 else "#dc2626"
            self.min_profit_label.configure(text=f"Profit minimum par unité: ${min_profit_per_unit:,.2f}",
                                          text_color=profit_color)

        except (ValueError, ZeroDivisionError):
            # Réinitialiser si erreur
            self.total_cost_label.configure(text="Coût total (sans frais): $0.00")
            self.total_with_fees_label.configure(text="Coût total (avec frais): $0.00")
            self.cost_per_unit_label.configure(text="Coût par unité: $0.00")
            self.min_profit_label.configure(text="Profit minimum par unité: $0.00")

    def validate_form(self):
        """Valide tous les champs du formulaire"""
        errors = []
        
        # Nom du produit
        product_name = self.product_name_entry.get().strip()
        if not product_name:
            errors.append("Le nom du produit est obligatoire")
        
        # Quantité
        try:
            quantity = float(self.quantity_entry.get().strip())
            if quantity <= 0:
                errors.append("La quantité doit être supérieure à 0")
        except:
            errors.append("La quantité doit être un nombre valide")
        
        # Prix d'achat
        try:
            unit_price = float(self.unit_price_entry.get().strip())
            if unit_price <= 0:
                errors.append("Le prix d'achat doit être supérieur à 0")
        except:
            errors.append("Le prix d'achat doit être un nombre valide")
        
        # Frais
        try:
            fees = float(self.fees_entry.get() or 0)
            if fees < 0:
                errors.append("Les frais ne peuvent pas être négatifs")
        except:
            errors.append("Les frais doivent être un nombre valide")
        
        # Prix de vente minimum
        try:
            sale_price_min = float(self.sale_price_min_entry.get() or 0)
            if sale_price_min < 0:
                errors.append("Le prix de vente minimum ne peut pas être négatif")
        except:
            errors.append("Le prix de vente minimum doit être un nombre valide")
        
        # Date
        date_str = self.date_entry.get().strip()
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
            errors.append("La date doit être au format YYYY-MM-DD")
        else:
            try:
                datetime.strptime(date_str, "%Y-%m-%d")
            except:
                errors.append("Date invalide")
        
        return errors

    def get_form_data(self):
        """Récupère toutes les données du formulaire"""
        try:
            return {
                "user_email": self.user_email,
                "product_name": self.product_name_entry.get().strip(),
                "quantity": float(self.quantity_entry.get().strip()),
                "price": float(self.unit_price_entry.get().strip()),
                "fees": float(self.fees_entry.get() or 0),
                "sale_price_min": float(self.sale_price_min_entry.get() or 0),
                "date": self.date_entry.get().strip()
            }
        except Exception as e:
            print(f"Erreur get_form_data: {e}")
            return None

    def save_purchase(self):
        """Enregistre l'achat dans la base de données"""
        # Validation
        errors = self.validate_form()
        if errors:
            self.show_message("❌ " + "\n".join(errors), "red")
            return
        
        # Récupération des données
        data = self.get_form_data()
        if not data:
            self.show_message("❌ Erreur dans les données du formulaire", "red")
            return
        
        try:
            # Insérer dans la table purchases
            cursor.execute("""
                INSERT INTO purchases (
                    user_email, product_name, quantity, price, fees, sale_price_min, date
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                data["user_email"], data["product_name"], data["quantity"],
                data["price"], data["fees"], data["sale_price_min"], data["date"]
            ))
            
            conn.commit()
            self.show_message("✅ Achat enregistré avec succès !", "#16a34a")
            
            # Réinitialiser après un délai
            self.after(1500, self.reset_form)
            
        except Exception as e:
            conn.rollback()
            self.show_message(f"❌ Erreur d'enregistrement: {str(e)}", "red")

    def save_and_add_another(self):
        """Enregistre et prépare pour un nouvel achat"""
        errors = self.validate_form()
        if errors:
            self.show_message("❌ " + "\n".join(errors), "red")
            return
        
        data = self.get_form_data()
        if not data:
            return
        
        try:
            # Enregistrer
            cursor.execute("""
                INSERT INTO purchases (
                    user_email, product_name, quantity, price, fees, sale_price_min, date
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                data["user_email"], data["product_name"], data["quantity"],
                data["price"], data["fees"], data["sale_price_min"], data["date"]
            ))
            
            conn.commit()
            self.show_message("✅ Achat enregistré ! Prêt pour le suivant...", "#16a34a")
            
            # Réinitialisation douce
            self.reset_form(soft=True)
            
        except Exception as e:
            conn.rollback()
            self.show_message(f"❌ Erreur: {str(e)}", "red")

    def reset_form(self, soft=False):
        """Réinitialise le formulaire"""
        if not soft:
            # Réinitialisation complète
            self.product_name_entry.delete(0, "end")
            self.quantity_entry.delete(0, "end")
            self.unit_price_entry.delete(0, "end")
            self.fees_entry.delete(0, "end")
            self.fees_entry.insert(0, "0")
            self.sale_price_min_entry.delete(0, "end")
            self.sale_price_min_entry.insert(0, "0")
            self.set_today_date()
        else:
            # Réinitialisation partielle (garder la date et certains champs)
            self.product_name_entry.delete(0, "end")
            self.quantity_entry.delete(0, "end")
            self.unit_price_entry.delete(0, "end")
            self.fees_entry.delete(0, "end")
            self.fees_entry.insert(0, "0")
            self.sale_price_min_entry.delete(0, "end")
            self.sale_price_min_entry.insert(0, "0")
        
        # Réinitialiser les calculs
        self.calculate_totals()
        
        # Focus sur le premier champ
        self.product_name_entry.focus()

    def show_message(self, message, color):
        """Affiche un message temporaire"""
        self.msg_label.configure(text=message, text_color=color)
        # Effacer le message après 5 secondes
        self.after(5000, lambda: self.msg_label.configure(text=""))

# Fonction de compatibilité
def show_purchases_page(app, user_email):
    """Fonction pour compatibilité avec l'ancien code"""
    app.clear()
    purchases_page = PurchasesPage(app.container, user_email, 
                                   back_callback=lambda: app.show_dashboard(user_email))
    purchases_page.pack(expand=True, fill="both")