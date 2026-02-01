# sales.py
import customtkinter as ctk
from database import conn, cursor
from datetime import datetime, date
import re

class SalesPage(ctk.CTkFrame):
    def __init__(self, master, user_email, back_callback=None):
        super().__init__(master)
        self.user_email = user_email
        self.back_callback = back_callback
        self.configure(fg_color="#0f172a")
        self.create_ui()

    def create_ui(self):
        # Frame principal avec défilement
        main_frame = ctk.CTkScrollableFrame(self, fg_color="#0f172a")
        main_frame.pack(expand=True, fill="both", padx=20, pady=20)

        # Titre
        ctk.CTkLabel(main_frame, text="💰 Ajouter une Vente", 
                    font=("Segoe UI", 24, "bold"), text_color="white").pack(pady=15)

        # Frame pour les champs
        form_frame = ctk.CTkFrame(main_frame, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="x", pady=10, padx=10)

        # ============ SECTION 1 : SÉLECTION PRODUIT ============
        ctk.CTkLabel(form_frame, text="📦 Sélection du Produit", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        # Recherche de produit dans le stock
        ctk.CTkLabel(form_frame, text="Rechercher un produit en stock", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20)
        
        search_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        search_frame.pack(anchor="w", padx=20, pady=(0, 10), fill="x")
        
        self.search_entry = ctk.CTkEntry(search_frame, placeholder_text="Nom du produit...", 
                                        width=300, height=35)
        self.search_entry.pack(side="left")
        
        ctk.CTkButton(search_frame, text="🔍 Rechercher", width=100, height=35,
                     command=self.search_product).pack(side="left", padx=10)

        # Liste des produits en stock
        ctk.CTkLabel(form_frame, text="Produits disponibles en stock", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        
        self.stock_listbox_frame = ctk.CTkFrame(form_frame, fg_color="#0f172a", corner_radius=8, height=150)
        self.stock_listbox_frame.pack(anchor="w", padx=20, pady=(0, 10), fill="x")
        
        self.product_listbox = ctk.CTkTextbox(self.stock_listbox_frame, width=400, height=120, 
                                            font=("Segoe UI", 12))
        self.product_listbox.pack(padx=5, pady=5)
        self.product_listbox.configure(state="disabled")
        
        # Charger les produits au démarrage
        self.load_stock_products()

        # ============ SECTION 2 : DÉTAILS VENTE ============
        ctk.CTkLabel(form_frame, text="💰 Détails de la Vente", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        # Grille pour les champs
        grid_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        grid_frame.pack(fill="x", padx=20, pady=10)

        # Ligne 1
        ctk.CTkLabel(grid_frame, text="Nom du Produit *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=0, column=0, sticky="w", padx=(0, 20), pady=5)
        self.product_name_entry = ctk.CTkEntry(grid_frame, placeholder_text="Sélectionnez ou saisissez", width=200, height=35)
        self.product_name_entry.grid(row=1, column=0, sticky="w", padx=(0, 20), pady=(0, 15))

        ctk.CTkLabel(grid_frame, text="Quantité *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=0, column=1, sticky="w", padx=(0, 20), pady=5)
        self.quantity_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 5", width=150, height=35)
        self.quantity_entry.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=(0, 15))

        # Ligne 2
        ctk.CTkLabel(grid_frame, text="Prix de vente unitaire *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=2, column=0, sticky="w", padx=(0, 20), pady=5)
        self.unit_price_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 79.99 ($)", width=200, height=35)
        self.unit_price_entry.grid(row=3, column=0, sticky="w", padx=(0, 20), pady=(0, 15))

        ctk.CTkLabel(grid_frame, text="Réduction/Remise", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=2, column=1, sticky="w", padx=(0, 20), pady=5)
        self.discount_entry = ctk.CTkEntry(grid_frame, placeholder_text="Ex: 10 (%) ou 5 ($)", width=150, height=35)
        self.discount_entry.grid(row=3, column=1, sticky="w", padx=(0, 20), pady=(0, 15))
        self.discount_entry.insert(0, "0")

        # Ligne 3
        ctk.CTkLabel(grid_frame, text="Type de client", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=4, column=0, sticky="w", padx=(0, 20), pady=5)
        self.client_type_var = ctk.StringVar(value="Particulier")
        client_types = ["Particulier", "Professionnel", "Revendeur", "Grossiste"]
        self.client_type_menu = ctk.CTkOptionMenu(grid_frame, values=client_types, 
                                                variable=self.client_type_var, width=200, height=35)
        self.client_type_menu.grid(row=5, column=0, sticky="w", padx=(0, 20), pady=(0, 15))

        ctk.CTkLabel(grid_frame, text="Date de vente *", font=("Segoe UI", 14), text_color="#cbd5e1").grid(row=4, column=1, sticky="w", padx=(0, 20), pady=5)
        
        date_frame = ctk.CTkFrame(grid_frame, fg_color="transparent", width=150, height=35)
        date_frame.grid(row=5, column=1, sticky="w")
        today = date.today()
        self.date_entry = ctk.CTkEntry(date_frame, placeholder_text="YYYY-MM-DD", width=120, height=35)
        self.date_entry.pack(side="left")
        self.date_entry.insert(0, today.strftime("%Y-%m-%d"))
        
        ctk.CTkButton(date_frame, text="📅", width=30, height=35,
                     command=self.set_today_date).pack(side="left", padx=(5, 0))

        # ============ SECTION 3 : CALCULS AUTOMATIQUES ============
        ctk.CTkLabel(form_frame, text="🧮 Calculs Automatiques", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        self.calc_frame = ctk.CTkFrame(form_frame, fg_color="#0f172a", corner_radius=8)
        self.calc_frame.pack(fill="x", padx=20, pady=10)

        # Labels pour les calculs
        self.subtotal_label = ctk.CTkLabel(self.calc_frame, text="Sous-total: $0.00", 
                                         font=("Segoe UI", 14), text_color="#cbd5e1")
        self.subtotal_label.pack(anchor="w", pady=2)

        self.discount_amount_label = ctk.CTkLabel(self.calc_frame, text="Montant remise: $0.00", 
                                                font=("Segoe UI", 14), text_color="#cbd5e1")
        self.discount_amount_label.pack(anchor="w", pady=2)

        self.total_label = ctk.CTkLabel(self.calc_frame, text="Total après remise: $0.00", 
                                      font=("Segoe UI", 16, "bold"), text_color="#22c55e")
        self.total_label.pack(anchor="w", pady=2)

        # Bouton pour calculer
        ctk.CTkButton(form_frame, text="📊 Calculer le Total", width=200, height=35,
                     command=self.calculate_total, fg_color="#3b0764", hover_color="#4c1d95").pack(anchor="w", padx=20, pady=(5, 15))

        # ============ SECTION 4 : INFORMATION CLIENT ============
        ctk.CTkLabel(form_frame, text="👤 Information Client", 
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))

        ctk.CTkLabel(form_frame, text="Nom du client", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20)
        self.client_name_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: Jean Dupont", 
                                            width=400, height=35)
        self.client_name_entry.pack(anchor="w", padx=20, pady=(0, 10))

        ctk.CTkLabel(form_frame, text="Contact client", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20)
        self.client_contact_entry = ctk.CTkEntry(form_frame, placeholder_text="Email ou téléphone", 
                                               width=400, height=35)
        self.client_contact_entry.pack(anchor="w", padx=20, pady=(0, 10))

        ctk.CTkLabel(form_frame, text="Notes additionnelles", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20)
        self.notes_entry = ctk.CTkTextbox(form_frame, width=400, height=80)
        self.notes_entry.pack(anchor="w", padx=20, pady=(0, 10))

        # ============ SECTION 5 : BOUTONS ============
        buttons_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)

        # Message d'erreur/succès
        self.msg_label = ctk.CTkLabel(buttons_frame, text="", font=("Segoe UI", 14))
        self.msg_label.pack(pady=5)

        # Boutons d'action
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer la Vente", width=220, height=45,
                     font=("Segoe UI", 16, "bold"), fg_color="#16a34a", hover_color="#15803d",
                     command=self.save_sale).pack(pady=10)

        ctk.CTkButton(buttons_frame, text="📥 Enregistrer & Ajouter une Autre", width=220, height=40,
                     font=("Segeo UI", 14), fg_color="#0ea5e9", hover_color="#0284c7",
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
            self.discount_entry
        ]
        
        for entry in entries_to_bind:
            entry.bind("<KeyRelease>", lambda e: self.calculate_total())

    def load_stock_products(self):
        """Charge les produits disponibles en stock"""
        try:
            # Calculer le stock disponible: achats - ventes
            cursor.execute("""
                SELECT 
                    p.product_name,
                    SUM(p.quantity) - COALESCE(SUM(s.quantity), 0) as stock_qty,
                    AVG(p.price) as avg_cost,
                    AVG(p.sale_price_min) as min_sale_price
                FROM purchases p
                LEFT JOIN sales s ON p.product_name = s.product_name 
                    AND p.user_email = s.user_email
                WHERE p.user_email = ?
                GROUP BY p.product_name
                HAVING stock_qty > 0
                ORDER BY p.product_name
            """, (self.user_email,))
            
            products = cursor.fetchall()
            
            self.product_listbox.configure(state="normal")
            self.product_listbox.delete("1.0", "end")
            
            if products:
                for product_name, stock_qty, avg_cost, min_price in products:
                    text = f"📦 {product_name}\n"
                    text += f"   Stock: {stock_qty:.0f} unités"
                    if avg_cost:
                        text += f" | Coût moyen: ${avg_cost:.2f}"
                    if min_price and min_price > 0:
                        text += f" | Prix min: ${min_price:.2f}"
                    text += "\n" + "─" * 50 + "\n"
                    self.product_listbox.insert("end", text)
            else:
                self.product_listbox.insert("end", "📭 Aucun produit en stock\nAjoutez d'abord des achats!")
            
            self.product_listbox.configure(state="disabled")
            
        except Exception as e:
            print(f"Erreur chargement stock: {e}")

    def search_product(self):
        """Recherche un produit dans le stock"""
        search_term = self.search_entry.get().strip().lower()
        
        if not search_term:
            self.load_stock_products()
            return
            
        try:
            cursor.execute("""
                SELECT 
                    p.product_name,
                    SUM(p.quantity) - COALESCE(SUM(s.quantity), 0) as stock_qty,
                    AVG(p.price) as avg_cost,
                    AVG(p.sale_price_min) as min_sale_price
                FROM purchases p
                LEFT JOIN sales s ON p.product_name = s.product_name 
                    AND p.user_email = s.user_email
                WHERE p.user_email = ? AND LOWER(p.product_name) LIKE ?
                GROUP BY p.product_name
                HAVING stock_qty > 0
                ORDER BY p.product_name
            """, (self.user_email, f"%{search_term}%"))
            
            products = cursor.fetchall()
            
            self.product_listbox.configure(state="normal")
            self.product_listbox.delete("1.0", "end")
            
            if products:
                for product_name, stock_qty, avg_cost, min_price in products:
                    text = f"📦 {product_name}\n"
                    text += f"   Stock: {stock_qty:.0f} unités"
                    if avg_cost:
                        text += f" | Coût moyen: ${avg_cost:.2f}"
                    if min_price and min_price > 0:
                        text += f" | Prix min: ${min_price:.2f}"
                    text += "\n" + "─" * 50 + "\n"
                    self.product_listbox.insert("end", text)
                    
                    # Si un seul produit trouvé, le pré-remplir
                    if len(products) == 1:
                        self.product_name_entry.delete(0, "end")
                        self.product_name_entry.insert(0, product_name)
                        if min_price and min_price > 0:
                            self.unit_price_entry.delete(0, "end")
                            self.unit_price_entry.insert(0, str(min_price))
            else:
                self.product_listbox.insert("end", f"❌ Aucun produit trouvé pour '{search_term}'")
            
            self.product_listbox.configure(state="disabled")
            
        except Exception as e:
            print(f"Erreur recherche: {e}")

    def set_today_date(self):
        """Définir la date d'aujourd'hui"""
        today = date.today()
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, today.strftime("%Y-%m-%d"))

    def calculate_total(self):
        """Calcule les totaux automatiquement"""
        try:
            # Récupérer les valeurs
            qty = float(self.quantity_entry.get() or 0)
            unit_price = float(self.unit_price_entry.get() or 0)
            discount_str = self.discount_entry.get().strip()
            
            # Calcul du sous-total
            subtotal = qty * unit_price
            
            # Calcul de la remise
            discount_amount = 0
            if discount_str:
                if "%" in discount_str:
                    # Remise en pourcentage
                    discount_percent = float(discount_str.replace("%", ""))
                    discount_amount = subtotal * (discount_percent / 100)
                else:
                    # Remise fixe
                    discount_amount = float(discount_str)
            
            total = subtotal - discount_amount
            if total < 0:
                total = 0
            
            # Mettre à jour les labels
            self.subtotal_label.configure(text=f"Sous-total: ${subtotal:,.2f}")
            self.discount_amount_label.configure(text=f"Montant remise: ${discount_amount:,.2f}")
            self.total_label.configure(text=f"Total après remise: ${total:,.2f}")

        except ValueError:
            # Réinitialiser si erreur
            self.subtotal_label.configure(text="Sous-total: $0.00")
            self.discount_amount_label.configure(text="Montant remise: $0.00")
            self.total_label.configure(text="Total après remise: $0.00")

    def check_stock_availability(self, product_name, quantity):
        """Vérifie si le produit est disponible en stock"""
        try:
            cursor.execute("""
                SELECT 
                    SUM(p.quantity) - COALESCE(SUM(s.quantity), 0) as stock_qty
                FROM purchases p
                LEFT JOIN sales s ON p.product_name = s.product_name 
                    AND p.user_email = s.user_email
                WHERE p.user_email = ? AND p.product_name = ?
                GROUP BY p.product_name
            """, (self.user_email, product_name))
            
            result = cursor.fetchone()
            
            if result and result[0]:
                available_qty = result[0]
                return available_qty >= quantity, available_qty
            else:
                return False, 0
                
        except Exception as e:
            print(f"Erreur vérification stock: {e}")
            return False, 0

    def validate_form(self):
        """Valide tous les champs du formulaire"""
        errors = []
        
        # Nom du produit
        product_name = self.product_name_entry.get().strip()
        if not product_name:
            errors.append("Le nom du produit est obligatoire")
        
        # Vérification du stock
        try:
            quantity = float(self.quantity_entry.get().strip())
            if quantity <= 0:
                errors.append("La quantité doit être supérieure à 0")
            else:
                # Vérifier le stock
                is_available, available_qty = self.check_stock_availability(product_name, quantity)
                if not is_available:
                    errors.append(f"Stock insuffisant! Disponible: {available_qty:.0f} unités")
        except:
            errors.append("La quantité doit être un nombre valide")
        
        # Prix de vente
        try:
            unit_price = float(self.unit_price_entry.get().strip())
            if unit_price <= 0:
                errors.append("Le prix de vente doit être supérieur à 0")
        except:
            errors.append("Le prix de vente doit être un nombre valide")
        
        # Remise
        discount_str = self.discount_entry.get().strip()
        if discount_str and discount_str != "0":
            try:
                if "%" in discount_str:
                    discount_percent = float(discount_str.replace("%", ""))
                    if discount_percent < 0 or discount_percent > 100:
                        errors.append("La remise en % doit être entre 0 et 100")
                else:
                    discount_amount = float(discount_str)
                    if discount_amount < 0:
                        errors.append("La remise ne peut pas être négative")
            except:
                errors.append("Format de remise invalide. Utilisez '10%' ou '5'")
        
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
            discount_str = self.discount_entry.get().strip()
            discount_percent = 0
            discount_fixed = 0
            
            if discount_str and discount_str != "0":
                if "%" in discount_str:
                    discount_percent = float(discount_str.replace("%", ""))
                else:
                    discount_fixed = float(discount_str)
            
            qty = float(self.quantity_entry.get().strip())
            unit_price = float(self.unit_price_entry.get().strip())
            
            # Calculs
            subtotal = qty * unit_price
            discount_amount = subtotal * (discount_percent / 100) if discount_percent > 0 else discount_fixed
            total = subtotal - discount_amount
            
            data = {
                "user_email": self.user_email,
                "product_name": self.product_name_entry.get().strip(),
                "quantity": qty,
                "price": unit_price,
                "subtotal": subtotal,
                "discount_percent": discount_percent,
                "discount_amount": discount_amount,
                "total_amount": total,
                "client_type": self.client_type_var.get(),
                "client_name": self.client_name_entry.get().strip() or None,
                "client_contact": self.client_contact_entry.get().strip() or None,
                "notes": self.notes_entry.get("1.0", "end-1c").strip() or None,
                "date": self.date_entry.get().strip(),
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            
            return data
        except Exception as e:
            print(f"Erreur get_form_data: {e}")
            return None

    def save_sale(self):
        """Enregistre la vente dans la base de données"""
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
            # Vérifier à nouveau le stock (concurrence)
            is_available, available_qty = self.check_stock_availability(
                data["product_name"], data["quantity"]
            )
            
            if not is_available:
                self.show_message(f"❌ Stock insuffisant! Disponible: {available_qty:.0f} unités", "red")
                return
            
            # Insérer dans la table sales
            cursor.execute("""
                INSERT INTO sales (
                    user_email, product_name, quantity, price, date
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                data["user_email"], data["product_name"], data["quantity"],
                data["price"], data["date"]
            ))
            
            conn.commit()
            self.show_message("✅ Vente enregistrée avec succès !", "#16a34a")
            
            # Mettre à jour la liste des produits
            self.load_stock_products()
            
            # Réinitialiser après un délai
            self.after(1500, self.reset_form)
            
        except Exception as e:
            conn.rollback()
            self.show_message(f"❌ Erreur d'enregistrement: {str(e)}", "red")

    def save_and_add_another(self):
        """Enregistre et prépare pour une nouvelle vente"""
        errors = self.validate_form()
        if errors:
            self.show_message("❌ " + "\n".join(errors), "red")
            return
        
        data = self.get_form_data()
        if not data:
            return
        
        try:
            # Vérifier le stock
            is_available, available_qty = self.check_stock_availability(
                data["product_name"], data["quantity"]
            )
            
            if not is_available:
                self.show_message(f"❌ Stock insuffisant! Disponible: {available_qty:.0f} unités", "red")
                return
            
            # Enregistrer
            cursor.execute("""
                INSERT INTO sales (
                    user_email, product_name, quantity, price, date
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                data["user_email"], data["product_name"], data["quantity"],
                data["price"], data["date"]
            ))
            
            conn.commit()
            self.show_message("✅ Vente enregistrée ! Prêt pour la suivante...", "#16a34a")
            
            # Réinitialisation douce
            self.reset_form(soft=True)
            
            # Mettre à jour la liste des produits
            self.load_stock_products()
            
        except Exception as e:
            conn.rollback()
            self.show_message(f"❌ Erreur: {str(e)}", "red")

    def reset_form(self, soft=False):
        """Réinitialise le formulaire"""
        if not soft:
            # Réinitialisation complète
            self.search_entry.delete(0, "end")
            self.product_name_entry.delete(0, "end")
            self.quantity_entry.delete(0, "end")
            self.unit_price_entry.delete(0, "end")
            self.discount_entry.delete(0, "end")
            self.discount_entry.insert(0, "0")
            self.client_type_var.set("Particulier")
            self.set_today_date()
            self.client_name_entry.delete(0, "end")
            self.client_contact_entry.delete(0, "end")
            self.notes_entry.delete("1.0", "end")
        else:
            # Réinitialisation partielle (garder client et date)
            self.product_name_entry.delete(0, "end")
            self.quantity_entry.delete(0, "end")
            self.unit_price_entry.delete(0, "end")
            self.discount_entry.delete(0, "end")
            self.discount_entry.insert(0, "0")
        
        # Réinitialiser les calculs
        self.calculate_total()
        
        # Focus sur la recherche
        self.search_entry.focus()

    def show_message(self, message, color):
        """Affiche un message temporaire"""
        self.msg_label.configure(text=message, text_color=color)
        # Effacer le message après 5 secondes
        self.after(5000, lambda: self.msg_label.configure(text=""))

# Fonction de compatibilité (à conserver pour dashboard.py)
def show_sales_page(app, user_email):
    """Fonction pour compatibilité avec l'ancien code"""
    app.clear()
    sales_page = SalesPage(app.container, user_email, 
                           back_callback=lambda: app.show_dashboard(user_email))
    sales_page.pack(expand=True, fill="both")