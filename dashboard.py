# dashboard.py - VERSION COMPLÈTE AVEC PORTEFEUILLE AUTOMATIQUE
import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from datetime import datetime, timedelta
from tkinter import ttk, messagebox
import re

from purchases import PurchasesPage
from sales import SalesPage
from expenses import show_expenses_page
from stock import StockPage
from database import conn, cursor

# ================================================
# CRÉATION DES TABLES PORTEFEUILLE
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

conn.commit()

class Dashboard(ctk.CTkFrame):
    def __init__(self, master, user_email, logout_callback=None):
        super().__init__(master)
        self.master = master
        self.user_email = user_email
        self.logout_callback = logout_callback
        self.configure(fg_color="#0f172a")
        
        self.app = master.master  # Référence à l'instance App

        self.create_header()
        self.create_stats_cards()
        self.create_chart_and_actions()

    # ---------------- HEADER ----------------
    def create_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(header, text=f"📊 Dashboard — {self.user_email}",
                     font=("Segoe UI", 26, "bold"), text_color="white").pack(side="left")

        if self.logout_callback:
            ctk.CTkButton(header, text="Déconnexion", fg_color="#dc2626",
                          hover_color="#991b1b", width=130,
                          command=self.logout_callback).pack(side="right")

    # ---------------- STATS CARDS ----------------
    def calculate_stats(self):
        """Calcule les vraies statistiques depuis la base de données"""
        
        # 1. TOTAL DES VENTES
        cursor.execute(
            "SELECT COALESCE(SUM(quantity * price), 0) FROM sales WHERE user_email = ?",
            (self.user_email,)
        )
        total_sales = cursor.fetchone()[0]
        
        # 2. TOTAL DES ACHATS (prix * quantité SEULEMENT - sans frais)
        cursor.execute(
            "SELECT COALESCE(SUM(quantity * price), 0) FROM purchases WHERE user_email = ?",
            (self.user_email,)
        )
        total_purchases_no_fees = cursor.fetchone()[0]
        
        # 3. TOTAL DES FRAIS D'ACHAT
        cursor.execute(
            "SELECT COALESCE(SUM(fees), 0) FROM purchases WHERE user_email = ?",
            (self.user_email,)
        )
        total_purchase_fees = cursor.fetchone()[0]
        
        # 4. TOTAL DES DÉPENSES BUSINESS
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM business_expenses WHERE user_email = ?",
            (self.user_email,)
        )
        total_expenses = cursor.fetchone()[0]
        
        # 5. VALEUR DU STOCK
        cursor.execute("""
            WITH StockCalcul AS (
                SELECT 
                    p.product_name,
                    SUM(p.quantity) - COALESCE(SUM(s.quantity), 0) as remaining_qty,
                    COALESCE(p.price, 0) as avg_price
                FROM purchases p
                LEFT JOIN sales s ON p.product_name = s.product_name 
                    AND p.user_email = s.user_email
                WHERE p.user_email = ?
                GROUP BY p.product_name
                HAVING remaining_qty > 0
            )
            SELECT COALESCE(SUM(remaining_qty * avg_price), 0) as stock_value
            FROM StockCalcul
        """, (self.user_email,))
        
        stock_value = cursor.fetchone()[0]
        
        # 6. BALANCE BUSINESS (Ventes - Achats SANS frais)
        balance = total_sales - total_purchases_no_fees
        
        # 7. BÉNÉFICE NET (Ventes - Achats - Frais - Dépenses)
        profit = total_sales - total_purchases_no_fees - total_purchase_fees - total_expenses
        
        return {
            "balance": balance,                       # Balance Business
            "profit": profit,                         # Bénéfice Net
            "stock_value": stock_value,               # Valeur Stock
            "total_sales": total_sales,               # Total Ventes
            "total_purchases_no_fees": total_purchases_no_fees,  # Achats sans frais
            "total_purchase_fees": total_purchase_fees,          # Frais d'achat
            "total_expenses": total_expenses          # Dépenses business
        }

    def create_stats_cards(self):
        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="x", padx=20, pady=10)

        # Récupérer les vraies données
        stats_data = self.calculate_stats()
        
        balance = stats_data["balance"]
        profit = stats_data["profit"]
        stock_value = stats_data["stock_value"]
        total_sales = stats_data["total_sales"]
        total_purchases_no_fees = stats_data["total_purchases_no_fees"]
        total_purchase_fees = stats_data["total_purchase_fees"]
        total_all_expenses = stats_data["total_purchase_fees"] + stats_data["total_expenses"]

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
            row = i // 2  # 0, 1 ou 2
            col = i % 2   # 0 ou 1
            card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
            
            ctk.CTkLabel(card, text=title, text_color="white", 
                        font=("Segoe UI", 11), wraplength=180).pack(pady=(10,3), padx=5)
            ctk.CTkLabel(card, text=value, text_color="white", 
                        font=("Segoe UI", 18, "bold")).pack(pady=(0,10))
            
            cards_frame.grid_columnconfigure(col, weight=1)
            cards_frame.grid_rowconfigure(row, weight=1)

    # ---------------- CHART + ACTIONS ----------------
    def get_monthly_profits(self):
        """Récupère les bénéfices mensuels réels depuis la base de données"""
        monthly_data = []
        
        # Calculer pour les 6 derniers mois
        for i in range(5, -1, -1):
            date_start = (datetime.now().replace(day=1) - timedelta(days=30*i))
            month_start = date_start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            next_month = month_start.replace(month=month_start.month+1) if month_start.month < 12 else month_start.replace(year=month_start.year+1, month=1)
            
            # Formatter les dates pour SQL
            month_start_str = month_start.strftime("%Y-%m-%d")
            next_month_str = next_month.strftime("%Y-%m-%d")
            
            # Ventes du mois
            cursor.execute(
                """SELECT COALESCE(SUM(quantity * price), 0) 
                   FROM sales 
                   WHERE user_email = ? AND date >= ? AND date < ?""",
                (self.user_email, month_start_str, next_month_str)
            )
            month_sales = cursor.fetchone()[0]
            
            # Achats du mois (sans frais)
            cursor.execute(
                """SELECT COALESCE(SUM(quantity * price), 0) 
                   FROM purchases 
                   WHERE user_email = ? AND date >= ? AND date < ?""",
                (self.user_email, month_start_str, next_month_str)
            )
            month_purchases = cursor.fetchone()[0]
            
            # Frais d'achat du mois
            cursor.execute(
                """SELECT COALESCE(SUM(fees), 0) 
                   FROM purchases 
                   WHERE user_email = ? AND date >= ? AND date < ?""",
                (self.user_email, month_start_str, next_month_str)
            )
            month_purchase_fees = cursor.fetchone()[0]
            
            # Dépenses business du mois
            cursor.execute(
                """SELECT COALESCE(SUM(amount), 0) 
                   FROM business_expenses 
                   WHERE user_email = ? AND date >= ? AND date < ?""",
                (self.user_email, month_start_str, next_month_str)
            )
            month_expenses = cursor.fetchone()[0]
            
            # Bénéfice du mois (avec frais séparés)
            month_profit = month_sales - month_purchases - month_purchase_fees - month_expenses
            
            monthly_data.append({
                "month": month_start.strftime("%b"),
                "sales": month_sales,
                "purchases": month_purchases,
                "purchase_fees": month_purchase_fees,
                "expenses": month_expenses,
                "profit": month_profit
            })
        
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
                     font=("Segoe UI",16,"bold"), text_color="white").pack(pady=10)

        buttons = [
            ("➕ Ajouter Vente", lambda: self.show_sales_page()),
            ("➕ Ajouter Achat", lambda: self.show_purchases_page()),
            ("📜 Historique Ventes", lambda: self.show_sales_history()),
            ("📜 Historique Achats", lambda: self.show_purchases_history()),
            ("📦 Gestion Stock", lambda: self.show_stock_page()),
            ("📊 Analyse Avancée", lambda: self.show_advanced_analysis()),
            ("👛 Portefeuille", lambda: self.show_wallet_page()),
            ("📈 Détails Financiers", lambda: self.show_financial_details())
        ]

        for text, cmd in buttons:
            ctk.CTkButton(actions, text=text, width=200,
                          fg_color="#1e293b", hover_color="#334155",
                          command=cmd).pack(pady=6, padx=10)
    
    # ---------------- MÉTHODES POUR LES PAGES ----------------
    def show_sales_page(self):
        self.pack_forget()
        sales_page = SalesPage(self.master, self.user_email, 
                               back_callback=self.show_dashboard_back)
        sales_page.pack(expand=True, fill="both")
    
    def show_purchases_page(self):
        self.pack_forget()
        purchases_page = PurchasesPage(self.master, self.user_email, 
                                       back_callback=self.show_dashboard_back)
        purchases_page.pack(expand=True, fill="both")
    
    def show_dashboard_back(self):
        """Recréer le dashboard avec données fraîches"""
        for w in self.master.winfo_children():
            w.destroy()
        
        new_dashboard = Dashboard(self.master, self.user_email, 
                                  logout_callback=self.logout_callback)
        new_dashboard.pack(expand=True, fill="both")
    
    def show_stock_page(self):
        self.pack_forget()
        stock_page = StockPage(self.master, self.user_email,
                               back_callback=self.show_dashboard_back)
        stock_page.pack(expand=True, fill="both")
    
    # ================================================
    # MÉTHODES PORTEFEUILLE - VERSION AUTOMATIQUE
    # ================================================
    
    def show_wallet_page(self):
        """Affiche la page complète du portefeuille personnel avec scrolling"""
        self.pack_forget()
        
        # Créer un frame principal avec scrollbar
        main_container = ctk.CTkFrame(self.master, fg_color="#0f172a")
        main_container.pack(expand=True, fill="both")
        
        # Créer un canvas avec scrollbar verticale
        canvas = ctk.CTkCanvas(main_container, bg="#0f172a", highlightthickness=0)
        scrollbar = ctk.CTkScrollbar(main_container, orientation="vertical", command=canvas.yview)
        scrollable_frame = ctk.CTkFrame(canvas, fg_color="#0f172a")
        
        # Configurer le scrolling
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Pack le canvas et scrollbar
        canvas.pack(side="left", fill="both", expand=True, padx=(20, 0), pady=20)
        scrollbar.pack(side="right", fill="y", padx=(0, 20), pady=20)
        
        # Adapter la largeur du canvas
        def configure_canvas(event):
            canvas.itemconfig(canvas_window, width=event.width - 40)
        
        canvas.bind("<Configure>", configure_canvas)
        
        # Utiliser scrollable_frame comme frame principal
        frame = scrollable_frame
        
        # Header avec bouton retour
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                     command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="👛 Portefeuille Personnel", 
                    font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        # ============ CALCULER LA BALANCE DU PORTEFEUILLE ============
        wallet_balance = self.calculate_wallet_balance()
        
        # ============ SECTION STATISTIQUES ============
        stats_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        stats_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkLabel(stats_frame, text="💰 État de votre Portefeuille",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        # Grille pour les statistiques (2 lignes de 3 cartes)
        stats_grid = ctk.CTkFrame(stats_frame, fg_color="transparent")
        stats_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # Cartes de statistiques - SIMPLIFIÉES
        stats_cards = [
            ("💼 Balance Portefeuille", f"${wallet_balance['total_balance']:,.2f}", "#16a34a"),
            ("📈 Revenus Personnels", f"${wallet_balance['total_income']:,.2f}", "#0ea5e9"),
            ("📉 Dépenses Personnelles", f"${wallet_balance['total_expenses']:,.2f}", "#dc2626"),
            ("💰 Bénéfice Business Actuel", f"${wallet_balance['business_profit']:,.2f}", "#f59e0b"),
            ("📊 30% du Bénéfice", f"${wallet_balance['available_30_percent']:,.2f}", "#10b981"),
            ("⚖️ Différence", f"${wallet_balance['difference']:,.2f}", 
             "#22c55e" if wallet_balance['difference'] >= 0 else "#ef4444")
        ]
        
        for i, (title, value, color) in enumerate(stats_cards):
            row = i // 3
            col = i % 3
            card = ctk.CTkFrame(stats_grid, corner_radius=8, fg_color=color, height=100)
            card.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")
            card.grid_propagate(False)
            
            ctk.CTkLabel(card, text=title, text_color="white", 
                        font=("Segoe UI", 11), wraplength=150).pack(pady=(15, 3), padx=10)
            ctk.CTkLabel(card, text=value, text_color="white", 
                        font=("Segoe UI", 16, "bold")).pack(pady=(0, 15))
            
            stats_grid.grid_columnconfigure(col, weight=1)
        
        # ============ SECTION AJOUT RAPIDE ============
        quick_add_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        quick_add_frame.pack(fill="x", pady=(0, 20), padx=10)
        
        ctk.CTkLabel(quick_add_frame, text="⚡ Ajout Rapide",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        # Grille pour les boutons d'ajout rapide
        quick_grid = ctk.CTkFrame(quick_add_frame, fg_color="transparent")
        quick_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # Formulaire d'ajout rapide - REVENU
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
                amount = float(income_amount.get().strip())
                source = income_source.get().strip()
                
                if amount <= 0:
                    income_msg.configure(text="Montant invalide", text_color="red")
                    return
                if not source:
                    income_msg.configure(text="Source requise", text_color="red")
                    return
                
                # Enregistrer le revenu
                cursor.execute("""
                    INSERT INTO personal_income 
                    (user_email, amount, source, category, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email, amount, source, "Autre",
                    datetime.now().strftime("%Y-%m-%d"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                conn.commit()
                income_msg.configure(text="✅ Revenu ajouté !", text_color="#22c55e")
                
                # Vider les champs
                income_amount.delete(0, "end")
                income_source.delete(0, "end")
                
                # Rafraîchir les statistiques après 1 seconde
                income_frame.after(1000, lambda: self.refresh_wallet_page(main_container))
                
            except ValueError:
                income_msg.configure(text="Montant invalide", text_color="red")
        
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
        
        expense_category_var = ctk.StringVar(value="Autre")
        expense_categories = ["Nourriture", "Transport", "Loisirs", "Shopping", "Autre"]
        expense_category = ctk.CTkOptionMenu(expense_frame, values=expense_categories, 
                                           variable=expense_category_var, width=150, height=35)
        expense_category.pack(pady=5)
        
        expense_msg = ctk.CTkLabel(expense_frame, text="", font=("Segoe UI", 10))
        expense_msg.pack(pady=5)
        
        def add_quick_expense():
            try:
                amount = float(expense_amount.get().strip())
                category = expense_category_var.get()
                
                if amount <= 0:
                    expense_msg.configure(text="Montant invalide", text_color="red")
                    return
                
                # Enregistrer la dépense
                cursor.execute("""
                    INSERT INTO personal_expenses 
                    (user_email, amount, category, date, created_at)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    self.user_email, amount, category,
                    datetime.now().strftime("%Y-%m-%d"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                conn.commit()
                expense_msg.configure(text="✅ Dépense ajoutée !", text_color="#22c55e")
                
                # Vider les champs
                expense_amount.delete(0, "end")
                
                # Rafraîchir les statistiques après 1 seconde
                expense_frame.after(1000, lambda: self.refresh_wallet_page(main_container))
                
            except ValueError:
                expense_msg.configure(text="Montant invalide", text_color="red")
        
        ctk.CTkButton(expense_frame, text="💾 Enregistrer", width=120, height=35,
                     fg_color="#dc2626", hover_color="#b91c1c",
                     command=add_quick_expense).pack(pady=(5, 10))
        
        # Configuration égale
        equal_frame = ctk.CTkFrame(quick_grid, fg_color="#0f172a", corner_radius=8)
        equal_frame.grid(row=0, column=2, padx=5, pady=5, sticky="nsew")
        
        ctk.CTkLabel(equal_frame, text="⚖️ Système Auto", 
                    font=("Segoe UI", 14, "bold"), text_color="#8b5cf6").pack(pady=(10, 5))
        
        # Explication
        explanation = (
            "Votre portefeuille est automatiquement égal à 30% du bénéfice business.\n\n"
            "Balance = 30% du bénéfice business\n"
            "Cette balance se remplit automatiquement quand vous faites du profit."
        )
        
        ctk.CTkLabel(equal_frame, text=explanation, 
                    font=("Segoe UI", 11), text_color="#cbd5e1",
                    wraplength=200, justify="left").pack(pady=5, padx=10)
        
        # Bouton pour forcer la synchronisation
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
        
        # Grille de boutons
        buttons_grid = ctk.CTkFrame(actions_frame, fg_color="transparent")
        buttons_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # Boutons d'actions complètes
        buttons = [
            ("📝 Revenu Complet", lambda: self.show_add_personal_income(main_container)),
            ("📝 Dépense Complète", lambda: self.show_add_personal_expense(main_container)),
            ("📋 Historique Revenus", lambda: self.show_income_history(main_container)),
            ("📋 Historique Dépenses", lambda: self.show_expense_history(main_container)),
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
        
        # Créer le graphique
        self.create_wallet_chart(chart_frame)
        
        # ============ SECTION EXPLICATION ============
        explanation_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        explanation_frame.pack(fill="x", pady=(0, 30), padx=10)
        
        ctk.CTkLabel(explanation_frame, text="📝 Comment ça marche ?",
                    font=("Segoe UI", 18, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        explanation_text = (
            "💰 VOTRE SYSTÈME PORTEFEUILLE :\n\n"
            "1. Votre balance portefeuille est TOUJOURS égale à 30% de votre bénéfice business\n"
            "2. Quand votre bénéfice business augmente, votre portefeuille augmente automatiquement\n"
            "3. Vous pouvez ajouter des revenus personnels (salaire, cadeaux, etc.)\n"
            "4. Vous pouvez ajouter des dépenses personnelles (nourriture, loisirs, etc.)\n"
            "5. La différence montre si vous êtes au-dessus ou en-dessous des 30%\n\n"
            "📊 Formule : Balance = 30% × Bénéfice Business + Revenus Perso - Dépenses Perso"
        )
        
        ctk.CTkLabel(explanation_frame, text=explanation_text, 
                    font=("Segoe UI", 12), text_color="#cbd5e1",
                    wraplength=800, justify="left").pack(anchor="w", padx=20, pady=(0, 15))
    
    def refresh_wallet_page(self, old_container):
        """Rafraîchit la page portefeuille avec les données actuelles"""
        old_container.destroy()
        self.show_wallet_page()
    
    def calculate_wallet_balance(self):
        """Calcule toutes les statistiques du portefeuille avec nouvelle logique"""
        # 1. Bénéfice business actuel
        business_stats = self.calculate_stats()
        business_profit = business_stats["profit"]
        
        # 2. Total des revenus personnels
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM personal_income WHERE user_email = ?",
            (self.user_email,)
        )
        total_income = cursor.fetchone()[0] or 0
        
        # 3. Total des dépenses personnelles
        cursor.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM personal_expenses WHERE user_email = ?",
            (self.user_email,)
        )
        total_expenses = cursor.fetchone()[0] or 0
        
        # 4. 30% du bénéfice business (c'est la cible)
        target_30_percent = business_profit * 0.30 if business_profit > 0 else 0
        
        # 5. Balance actuelle du portefeuille (30% + revenus - dépenses)
        current_balance = target_30_percent + total_income - total_expenses
        
        # 6. Différence entre balance actuelle et 30% cible
        difference = current_balance - target_30_percent
        
        return {
            "total_balance": current_balance,
            "total_income": total_income,
            "total_expenses": total_expenses,
            "business_profit": business_profit,
            "available_30_percent": target_30_percent,
            "difference": difference
        }
    
    def show_wallet_analysis(self, parent_container):
        """Affiche une analyse détaillée du portefeuille"""
        wallet_balance = self.calculate_wallet_balance()
        
        # Créer une fenêtre modale
        analysis_window = ctk.CTkToplevel(parent_container)
        analysis_window.title("Analyse du Portefeuille")
        analysis_window.geometry("600x500")
        analysis_window.configure(fg_color="#0f172a")
        analysis_window.grab_set()
        
        # Titre
        ctk.CTkLabel(analysis_window, text="📊 Analyse du Portefeuille", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        # Frame pour l'analyse
        analysis_frame = ctk.CTkFrame(analysis_window, fg_color="#1e293b", corner_radius=10)
        analysis_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Calculs détaillés
        analysis_text = (
            f"📈 Bénéfice Business Actuel: ${wallet_balance['business_profit']:,.2f}\n\n"
            f"📊 30% du Bénéfice (cible): ${wallet_balance['available_30_percent']:,.2f}\n\n"
            f"💰 Revenus Personnels: ${wallet_balance['total_income']:,.2f}\n"
            f"📉 Dépenses Personnelles: ${wallet_balance['total_expenses']:,.2f}\n\n"
            f"💼 Balance Actuelle: ${wallet_balance['total_balance']:,.2f}\n\n"
        )
        
        # Ajouter l'analyse de la différence
        if wallet_balance['difference'] >= 0:
            analysis_text += f"✅ Excédent: +${wallet_balance['difference']:,.2f} au-dessus des 30%\n"
            analysis_text += "Votre portefeuille est en excédent par rapport à la cible."
        else:
            analysis_text += f"⚠️ Déficit: -${abs(wallet_balance['difference']):,.2f} par rapport aux 30%\n"
            analysis_text += "Votre portefeuille se remplira automatiquement avec vos prochains bénéfices."
        
        ctk.CTkLabel(analysis_frame, text=analysis_text, 
                    font=("Segoe UI", 14), text_color="#cbd5e1",
                    wraplength=500, justify="left").pack(pady=20, padx=20)
        
        # Boutons d'action
        buttons_frame = ctk.CTkFrame(analysis_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="➕ Ajouter Revenu", width=150, height=40,
                     fg_color="#16a34a", hover_color="#15803d",
                     command=lambda: [analysis_window.destroy(), 
                                     self.show_add_personal_income(parent_container)]).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="➖ Ajouter Dépense", width=150, height=40,
                     fg_color="#dc2626", hover_color="#b91c1c",
                     command=lambda: [analysis_window.destroy(), 
                                     self.show_add_personal_expense(parent_container)]).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="Fermer", width=100, height=40,
                     fg_color="#64748b", hover_color="#475569",
                     command=analysis_window.destroy).pack(side="left", padx=10)
    
    def create_wallet_chart(self, parent_frame):
        """Crée un graphique pour le portefeuille"""
        # Récupérer les données mensuelles
        monthly_data = self.get_wallet_monthly_data()
        
        if not monthly_data:
            ctk.CTkLabel(parent_frame, text="Aucune donnée disponible pour le moment",
                        font=("Segoe UI", 14), text_color="#94a3b8").pack(pady=50)
            return
        
        # Préparer les données pour le graphique
        months = [data["month"] for data in monthly_data]
        incomes = [data["income"] for data in monthly_data]
        expenses = [data["expenses"] for data in monthly_data]
        balances = [data["balance"] for data in monthly_data]
        
        # Créer le graphique
        fig = Figure(figsize=(8, 4), dpi=100, facecolor='#1e293b')
        
        # Graphique 1: Revenus vs Dépenses
        ax1 = fig.add_subplot(121)
        
        bar_width = 0.35
        indices = range(len(months))
        
        ax1.bar([i - bar_width/2 for i in indices], incomes, width=bar_width, 
              label='Revenus', color='#0ea5e9')
        ax1.bar([i + bar_width/2 for i in indices], expenses, width=bar_width, 
              label='Dépenses', color='#dc2626')
        
        ax1.set_facecolor('#1e293b')
        ax1.set_title('Revenus vs Dépenses', color='white', fontsize=12, pad=10)
        ax1.set_xlabel('Mois', color='white')
        ax1.set_ylabel('Montant ($)', color='white')
        ax1.set_xticks(indices)
        ax1.set_xticklabels(months, color='white')
        ax1.tick_params(colors='white')
        ax1.legend(facecolor='#1e293b', labelcolor='white', fontsize=8)
        ax1.grid(True, alpha=0.3, color='#475569')
        
        for spine in ax1.spines.values():
            spine.set_color('white')
        
        # Graphique 2: Évolution de la balance
        ax2 = fig.add_subplot(122)
        
        colors = ["#16a34a" if b >= 0 else "#dc2626" for b in balances]
        ax2.bar(months, balances, color=colors)
        
        ax2.set_facecolor('#1e293b')
        ax2.set_title('Balance Mensuelle', color='white', fontsize=12, pad=10)
        ax2.set_xlabel('Mois', color='white')
        ax2.set_ylabel('Balance ($)', color='white')
        ax2.set_xticks(indices)
        ax2.set_xticklabels(months, color='white')
        ax2.tick_params(colors='white')
        ax2.grid(True, alpha=0.3, color='#475569')
        
        for spine in ax2.spines.values():
            spine.set_color('white')
        
        # Ajouter le graphique au frame
        canvas = FigureCanvasTkAgg(fig, master=parent_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=20, pady=10)
    
    def get_wallet_monthly_data(self):
        """Récupère les données mensuelles du portefeuille"""
        monthly_data = []
        
        # Calculer pour les 6 derniers mois
        for i in range(5, -1, -1):
            date_start = (datetime.now().replace(day=1) - timedelta(days=30*i))
            month_start = date_start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            next_month = month_start.replace(month=month_start.month+1) if month_start.month < 12 else month_start.replace(year=month_start.year+1, month=1)
            
            # Formatter les dates pour SQL
            month_start_str = month_start.strftime("%Y-%m-%d")
            next_month_str = next_month.strftime("%Y-%m-%d")
            
            # Revenus du mois
            cursor.execute(
                """SELECT COALESCE(SUM(amount), 0) 
                   FROM personal_income 
                   WHERE user_email = ? AND date >= ? AND date < ?""",
                (self.user_email, month_start_str, next_month_str)
            )
            month_income = cursor.fetchone()[0] or 0
            
            # Dépenses du mois
            cursor.execute(
                """SELECT COALESCE(SUM(amount), 0) 
                   FROM personal_expenses 
                   WHERE user_email = ? AND date >= ? AND date < ?""",
                (self.user_email, month_start_str, next_month_str)
            )
            month_expenses = cursor.fetchone()[0] or 0
            
            # Bénéfice business du mois
            cursor.execute(
                """SELECT COALESCE(SUM(quantity * price), 0) - 
                          COALESCE(SUM(p.quantity * p.price), 0) -
                          COALESCE(SUM(p.fees), 0) -
                          COALESCE(SUM(b.amount), 0)
                   FROM sales s
                   LEFT JOIN purchases p ON s.user_email = p.user_email 
                        AND s.date >= ? AND s.date < ?
                   LEFT JOIN business_expenses b ON s.user_email = b.user_email 
                        AND s.date >= ? AND s.date < ?
                   WHERE s.user_email = ? AND s.date >= ? AND s.date < ?
                   GROUP BY s.user_email""",
                (month_start_str, next_month_str, month_start_str, next_month_str,
                 self.user_email, month_start_str, next_month_str)
            )
            result = cursor.fetchone()
            month_business_profit = result[0] if result and result[0] else 0
            
            # 30% du bénéfice business
            month_30_percent = month_business_profit * 0.30 if month_business_profit > 0 else 0
            
            # Balance du mois (30% + revenus - dépenses)
            month_balance = month_30_percent + month_income - month_expenses
            
            monthly_data.append({
                "month": month_start.strftime("%b %y"),
                "income": month_income,
                "expenses": month_expenses,
                "balance": month_balance
            })
        
        return monthly_data
    
    def show_add_personal_income(self, parent_container):
        """Affiche le formulaire complet pour ajouter un revenu personnel"""
        # Créer une fenêtre modale
        income_window = ctk.CTkToplevel(parent_container)
        income_window.title("Ajouter un Revenu Personnel")
        income_window.geometry("500x600")
        income_window.configure(fg_color="#0f172a")
        income_window.grab_set()
        
        # Titre
        ctk.CTkLabel(income_window, text="➕ Ajouter un Revenu Personnel", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        # Frame pour le formulaire
        form_frame = ctk.CTkFrame(income_window, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Montant
        ctk.CTkLabel(form_frame, text="Montant ($)*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(20, 5))
        amount_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 500.00", width=300)
        amount_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Source
        ctk.CTkLabel(form_frame, text="Source*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        source_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: Salaire, Freelance, Cadeau...", width=300)
        source_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Catégorie
        ctk.CTkLabel(form_frame, text="Catégorie", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        category_var = ctk.StringVar(value="Autre")
        categories = ["Salaire", "Freelance", "Investissement", "Cadeau", "Vente personnelle", "Autre"]
        category_menu = ctk.CTkOptionMenu(form_frame, values=categories, variable=category_var, width=300)
        category_menu.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Description
        ctk.CTkLabel(form_frame, text="Description", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        desc_entry = ctk.CTkTextbox(form_frame, width=300, height=80)
        desc_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Date
        ctk.CTkLabel(form_frame, text="Date", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        date_entry = ctk.CTkEntry(form_frame, placeholder_text="YYYY-MM-DD", width=300)
        date_entry.pack(anchor="w", padx=20, pady=(0, 10))
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        # Message d'erreur/succès
        msg_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 12))
        msg_label.pack(pady=10)
        
        def save_income():
            try:
                amount = float(amount_entry.get().strip())
                source = source_entry.get().strip()
                category = category_var.get()
                description = desc_entry.get("1.0", "end-1c").strip()
                date = date_entry.get().strip()
                
                if amount <= 0:
                    msg_label.configure(text="Le montant doit être positif", text_color="red")
                    return
                if not source:
                    msg_label.configure(text="La source est obligatoire", text_color="red")
                    return
                if not re.match(r'^\d{4}-\d{2}-\d{2}$', date):
                    msg_label.configure(text="Format de date invalide (YYYY-MM-DD)", text_color="red")
                    return
                
                # Insérer dans la base de données
                cursor.execute("""
                    INSERT INTO personal_income 
                    (user_email, amount, source, description, category, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email, amount, source, description, category, 
                    date, datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                conn.commit()
                msg_label.configure(text="✅ Revenu ajouté avec succès !", text_color="#16a34a")
                
                # Fermer la fenêtre après 2 secondes
                income_window.after(2000, income_window.destroy)
                
                # Rafraîchir la page portefeuille
                self.refresh_wallet_page(parent_container)
                
            except ValueError:
                msg_label.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                msg_label.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        # Boutons
        buttons_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer", width=150, height=40,
                     font=("Segoe UI", 14, "bold"), fg_color="#16a34a", hover_color="#15803d",
                     command=save_income).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=150, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=income_window.destroy).pack(side="left", padx=10)
    
    def show_add_personal_expense(self, parent_container):
        """Affiche le formulaire complet pour ajouter une dépense personnelle"""
        # Créer une fenêtre modale
        expense_window = ctk.CTkToplevel(parent_container)
        expense_window.title("Ajouter une Dépense Personnelle")
        expense_window.geometry("500x550")
        expense_window.configure(fg_color="#0f172a")
        expense_window.grab_set()
        
        # Titre
        ctk.CTkLabel(expense_window, text="➖ Ajouter une Dépense Personnelle", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        # Frame pour le formulaire
        form_frame = ctk.CTkFrame(expense_window, fg_color="#1e293b", corner_radius=10)
        form_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Montant
        ctk.CTkLabel(form_frame, text="Montant ($)*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(20, 5))
        amount_entry = ctk.CTkEntry(form_frame, placeholder_text="Ex: 50.00", width=300)
        amount_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Catégorie
        ctk.CTkLabel(form_frame, text="Catégorie*", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        category_var = ctk.StringVar(value="Nourriture")
        categories = ["Nourriture", "Transport", "Logement", "Loisirs", "Santé", "Shopping", "Éducation", "Autre"]
        category_menu = ctk.CTkOptionMenu(form_frame, values=categories, variable=category_var, width=300)
        category_menu.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Description
        ctk.CTkLabel(form_frame, text="Description", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        desc_entry = ctk.CTkTextbox(form_frame, width=300, height=80)
        desc_entry.pack(anchor="w", padx=20, pady=(0, 10))
        
        # Date
        ctk.CTkLabel(form_frame, text="Date", 
                    font=("Segoe UI", 14), text_color="#cbd5e1").pack(anchor="w", padx=20, pady=(10, 5))
        date_entry = ctk.CTkEntry(form_frame, placeholder_text="YYYY-MM-DD", width=300)
        date_entry.pack(anchor="w", padx=20, pady=(0, 10))
        date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        # Message d'erreur/succès
        msg_label = ctk.CTkLabel(form_frame, text="", font=("Segoe UI", 12))
        msg_label.pack(pady=10)
        
        def save_expense():
            try:
                amount = float(amount_entry.get().strip())
                category = category_var.get()
                description = desc_entry.get("1.0", "end-1c").strip()
                date = date_entry.get().strip()
                
                if amount <= 0:
                    msg_label.configure(text="Le montant doit être positif", text_color="red")
                    return
                if not re.match(r'^\d{4}-\d{2}-\d{2}$', date):
                    msg_label.configure(text="Format de date invalide (YYYY-MM-DD)", text_color="red")
                    return
                
                # Insérer dans la base de données
                cursor.execute("""
                    INSERT INTO personal_expenses 
                    (user_email, amount, category, description, date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    self.user_email, amount, category, description, date,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                ))
                
                conn.commit()
                msg_label.configure(text="✅ Dépense ajoutée avec succès !", text_color="#16a34a")
                
                # Fermer la fenêtre après 2 secondes
                expense_window.after(2000, expense_window.destroy)
                
                # Rafraîchir la page portefeuille
                self.refresh_wallet_page(parent_container)
                
            except ValueError:
                msg_label.configure(text="Montant invalide", text_color="red")
            except Exception as e:
                msg_label.configure(text=f"Erreur: {str(e)}", text_color="red")
        
        # Boutons
        buttons_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        buttons_frame.pack(pady=20)
        
        ctk.CTkButton(buttons_frame, text="💾 Enregistrer", width=150, height=40,
                     font=("Segoe UI", 14, "bold"), fg_color="#dc2626", hover_color="#b91c1c",
                     command=save_expense).pack(side="left", padx=10)
        
        ctk.CTkButton(buttons_frame, text="❌ Annuler", width=150, height=40,
                     font=("Segoe UI", 14), fg_color="#64748b", hover_color="#475569",
                     command=expense_window.destroy).pack(side="left", padx=10)
    
    def show_income_history(self, parent_container):
        """Affiche l'historique des revenus personnels"""
        # Créer une fenêtre modale
        history_window = ctk.CTkToplevel(parent_container)
        history_window.title("Historique des Revenus Personnels")
        history_window.geometry("900x600")
        history_window.configure(fg_color="#0f172a")
        history_window.grab_set()
        
        # Titre
        ctk.CTkLabel(history_window, text="📋 Historique des Revenus Personnels", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        # Frame pour le tableau
        table_frame = ctk.CTkFrame(history_window, fg_color="#1e293b", corner_radius=10)
        table_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Récupérer les données
        cursor.execute("""
            SELECT date, amount, source, category, description
            FROM personal_income
            WHERE user_email = ?
            ORDER BY date DESC
        """, (self.user_email,))
        
        data = cursor.fetchall()
        
        # Créer le tableau
        tree_frame = ctk.CTkFrame(table_frame, fg_color="#1e293b")
        tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
        
        columns = ("Date", "Montant", "Source", "Catégorie", "Description")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
        
        # Définir les en-têtes
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=150, anchor="center")
        
        # Ajouter les données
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
        
        # Style du treeview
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
        
        # Ajouter une barre de défilement
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Afficher le total
        total_frame = ctk.CTkFrame(table_frame, fg_color="transparent")
        total_frame.pack(fill="x", padx=10, pady=(5, 0))
        
        ctk.CTkLabel(total_frame, text=f"📊 Total: {len(data)} revenus | Montant total: ${total_amount:,.2f}",
                     font=("Segoe UI", 12, "bold"), text_color="#22c55e").pack(side="left")
        
        # Bouton de fermeture
        ctk.CTkButton(history_window, text="Fermer", width=100,
                     command=history_window.destroy).pack(pady=20)
    
    def show_expense_history(self, parent_container):
        """Affiche l'historique des dépenses personnelles"""
        # Créer une fenêtre modale
        history_window = ctk.CTkToplevel(parent_container)
        history_window.title("Historique des Dépenses Personnelles")
        history_window.geometry("900x600")
        history_window.configure(fg_color="#0f172a")
        history_window.grab_set()
        
        # Titre
        ctk.CTkLabel(history_window, text="📋 Historique des Dépenses Personnelles", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(pady=20)
        
        # Frame pour le tableau
        table_frame = ctk.CTkFrame(history_window, fg_color="#1e293b", corner_radius=10)
        table_frame.pack(fill="both", expand=True, padx=20, pady=10)
        
        # Récupérer les données
        cursor.execute("""
            SELECT date, amount, category, description
            FROM personal_expenses
            WHERE user_email = ?
            ORDER BY date DESC
        """, (self.user_email,))
        
        data = cursor.fetchall()
        
        # Créer le tableau
        tree_frame = ctk.CTkFrame(table_frame, fg_color="#1e293b")
        tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
        
        columns = ("Date", "Montant", "Catégorie", "Description")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=20)
        
        # Définir les en-têtes
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=180, anchor="center")
        
        # Ajouter les données
        total_amount = 0
        for date_str, amount, category, description in data:
            total_amount += amount
            tree.insert("", "end", values=(
                date_str, 
                f"${amount:,.2f}",
                category,
                description[:60] + "..." if description and len(description) > 60 else description or ""
            ))
        
        # Style du treeview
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
        
        # Ajouter une barre de défilement
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Afficher le total
        total_frame = ctk.CTkFrame(table_frame, fg_color="transparent")
        total_frame.pack(fill="x", padx=10, pady=(5, 0))
        
        ctk.CTkLabel(total_frame, text=f"📊 Total: {len(data)} dépenses | Montant total: ${total_amount:,.2f}",
                     font=("Segoe UI", 12, "bold"), text_color="#ef4444").pack(side="left")
        
        # Bouton de fermeture
        ctk.CTkButton(history_window, text="Fermer", width=100,
                     command=history_window.destroy).pack(pady=20)

    # ================================================
    # MÉTHODES EXISTANTES (conservées)
    # ================================================
    
    def show_sales_history(self):
        """Affiche l'historique des ventes avec filtres"""
        self.show_transaction_history_with_filters("sales", "📋 Historique des Ventes")
    
    def show_purchases_history(self):
        """Affiche l'historique des achats"""
        self.show_transaction_history("purchases", "📋 Historique des Achats")
    
    def show_transaction_history_with_filters(self, table_name, title):
        """Affiche un tableau d'historique avec filtres avancés"""
        self.pack_forget()
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        # Header avec bouton retour
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text=title, 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        # ============ SECTION FILTRES ============
        filters_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        filters_frame.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(filters_frame, text="🔍 Filtres de recherche",
                     font=("Segoe UI", 16, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        # Grille pour les filtres
        filters_grid = ctk.CTkFrame(filters_frame, fg_color="transparent")
        filters_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # Filtre par produit
        ctk.CTkLabel(filters_grid, text="Rechercher produit:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        self.filter_product_var = ctk.StringVar()
        self.filter_product_entry = ctk.CTkEntry(filters_grid, 
                                                 placeholder_text="Nom du produit...",
                                                 width=200, textvariable=self.filter_product_var)
        self.filter_product_entry.grid(row=0, column=1, sticky="w", padx=(0, 20), pady=5)
        
        # Filtre par date (début)
        ctk.CTkLabel(filters_grid, text="Date début:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=0, column=2, sticky="w", padx=(0, 10), pady=5)
        self.filter_date_start_var = ctk.StringVar()
        self.filter_date_start_entry = ctk.CTkEntry(filters_grid, 
                                                   placeholder_text="YYYY-MM-DD",
                                                   width=120, textvariable=self.filter_date_start_var)
        self.filter_date_start_entry.grid(row=0, column=3, sticky="w", padx=(0, 20), pady=5)
        
        # Filtre par date (fin)
        ctk.CTkLabel(filters_grid, text="Date fin:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        self.filter_date_end_var = ctk.StringVar()
        self.filter_date_end_entry = ctk.CTkEntry(filters_grid, 
                                                 placeholder_text="YYYY-MM-DD",
                                                 width=120, textvariable=self.filter_date_end_var)
        self.filter_date_end_entry.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=5)
        
        # Type de tri
        ctk.CTkLabel(filters_grid, text="Trier par:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=1, column=2, sticky="w", padx=(0, 10), pady=5)
        self.sort_type_var = ctk.StringVar(value="date_desc")
        sort_options = [
            ("Date (récent)", "date_desc"),
            ("Date (ancien)", "date_asc"),
            ("Produit A-Z", "product_asc"),
            ("Produit Z-A", "product_desc"),
            ("Quantité (haut)", "quantity_desc"),
            ("Quantité (bas)", "quantity_asc"),
            ("Prix (haut)", "price_desc"),
            ("Prix (bas)", "price_asc"),
            ("Total (haut)", "total_desc"),
            ("Total (bas)", "total_asc")
        ]
        self.sort_menu = ctk.CTkOptionMenu(filters_grid, values=[opt[0] for opt in sort_options],
                                          variable=ctk.StringVar(value="Date (récent)"), width=150)
        self.sort_menu.grid(row=1, column=3, sticky="w", padx=(0, 20), pady=5)
        
        # Boutons de filtrage
        filter_buttons_frame = ctk.CTkFrame(filters_grid, fg_color="transparent")
        filter_buttons_frame.grid(row=2, column=0, columnspan=4, sticky="w", pady=10)
        
        ctk.CTkButton(filter_buttons_frame, text="🔍 Appliquer filtres", width=140,
                      command=lambda: self.apply_sales_filters(frame, table_name)).pack(side="left", padx=(0, 10))
        ctk.CTkButton(filter_buttons_frame, text="🔄 Réinitialiser", width=100,
                      command=lambda: self.reset_sales_filters(frame, table_name)).pack(side="left", padx=(0, 10))
        ctk.CTkButton(filter_buttons_frame, text="📊 Voir analyse", width=120,
                      command=self.show_advanced_analysis).pack(side="left")
        
        # ============ SECTION TABLEAU ============
        self.sales_table_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        self.sales_table_frame.pack(expand=True, fill="both", pady=10)
        
        # Charger les données initiales
        self.load_sales_data(self.sales_table_frame, table_name)
    
    def load_sales_data(self, parent_frame, table_name, product_filter="", date_start="", date_end="", sort_by="date_desc"):
        """Charge les données de vente avec filtres et tri"""
        # Nettoyer le frame existant
        for widget in parent_frame.winfo_children():
            widget.destroy()
        
        # Construire la requête SQL avec filtres
        query = """SELECT product_name, quantity, price, date 
                   FROM sales 
                   WHERE user_email = ?"""
        params = [self.user_email]
        
        # Ajouter les filtres
        if product_filter:
            query += " AND product_name LIKE ?"
            params.append(f"%{product_filter}%")
        
        if date_start:
            query += " AND date >= ?"
            params.append(date_start)
        
        if date_end:
            query += " AND date <= ?"
            params.append(date_end)
        
        # Ajouter le tri
        sort_map = {
            "date_desc": "ORDER BY date DESC",
            "date_asc": "ORDER BY date ASC",
            "product_asc": "ORDER BY product_name ASC",
            "product_desc": "ORDER BY product_name DESC",
            "quantity_desc": "ORDER BY quantity DESC",
            "quantity_asc": "ORDER BY quantity ASC",
            "price_desc": "ORDER BY price DESC",
            "price_asc": "ORDER BY price ASC",
            "total_desc": "ORDER BY (quantity * price) DESC",
            "total_asc": "ORDER BY (quantity * price) ASC"
        }
        
        sort_text = self.sort_menu.get()
        sort_key = {
            "Date (récent)": "date_desc",
            "Date (ancien)": "date_asc",
            "Produit A-Z": "product_asc",
            "Produit Z-A": "product_desc",
            "Quantité (haut)": "quantity_desc",
            "Quantité (bas)": "quantity_asc",
            "Prix (haut)": "price_desc",
            "Prix (bas)": "price_asc",
            "Total (haut)": "total_desc",
            "Total (bas)": "total_asc"
        }.get(sort_text, "date_desc")
        
        query += " " + sort_map.get(sort_key, "ORDER BY date DESC")
        
        cursor.execute(query, tuple(params))
        data = cursor.fetchall()
        
        # Créer le tableau
        tree_frame = ctk.CTkFrame(parent_frame, fg_color="#1e293b")
        tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
        
        columns = ("Produit", "Quantité", "Prix unitaire", "Total", "Date")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
        
        # Définir les en-têtes
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=120, anchor="center")
        
        # Ajouter les données
        total_ventes = 0
        total_quantite = 0
        for product, qty, price, date_str in data:
            total = qty * price
            total_ventes += total
            total_quantite += qty
            tree.insert("", "end", values=(product, f"{qty}", f"${price:.2f}", 
                                          f"${total:.2f}", date_str))
        
        # Style du treeview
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
        
        # Ajouter une barre de défilement
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Afficher les totaux
        totals_frame = ctk.CTkFrame(parent_frame, fg_color="transparent")
        totals_frame.pack(fill="x", padx=10, pady=(5, 0))
        
        ctk.CTkLabel(totals_frame, text=f"📊 Total: {len(data)} ventes | Quantité totale: {total_quantite} | Chiffre d'affaires: ${total_ventes:.2f}",
                     font=("Segoe UI", 12, "bold"), text_color="#22c55e").pack(side="left")
    
    def apply_sales_filters(self, parent_frame, table_name):
        """Applique les filtres aux ventes"""
        product_filter = self.filter_product_var.get().strip()
        date_start = self.filter_date_start_var.get().strip()
        date_end = self.filter_date_end_var.get().strip()
        
        # Validation des dates
        if date_start:
            try:
                datetime.strptime(date_start, "%Y-%m-%d")
            except ValueError:
                messagebox.showerror("Erreur", "Format de date début invalide. Utilisez YYYY-MM-DD")
                return
        
        if date_end:
            try:
                datetime.strptime(date_end, "%Y-%m-%d")
            except ValueError:
                messagebox.showerror("Erreur", "Format de date fin invalide. Utilisez YYYY-MM-DD")
                return
        
        self.load_sales_data(self.sales_table_frame, table_name, product_filter, date_start, date_end)
    
    def reset_sales_filters(self, parent_frame, table_name):
        """Réinitialise tous les filtres"""
        self.filter_product_var.set("")
        self.filter_date_start_var.set("")
        self.filter_date_end_var.set("")
        self.sort_menu.set("Date (récent)")
        self.load_sales_data(self.sales_table_frame, table_name)
    
    def show_transaction_history(self, table_name, title):
        """Affiche l'historique des achats"""
        self.pack_forget()
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        # Header avec bouton retour
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text=title, 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        # Récupérer les données
        cursor.execute(
            """SELECT product_name, quantity, price, fees, sale_price_min, date 
               FROM purchases 
               WHERE user_email = ? 
               ORDER BY date DESC""",
            (self.user_email,)
        )
        data = cursor.fetchall()
        
        # Créer un tableau
        tree_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        tree_frame.pack(expand=True, fill="both", pady=10)
        
        columns = ("Produit", "Quantité", "Prix", "Frais", "Prix vente min", "Total achat", "Date")
        tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=15)
        
        # Définir les en-têtes
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=110, anchor="center")
        
        # Ajouter les données
        for product, qty, price, fees, sale_price_min, date_str in data:
            total = (qty * price) + (fees or 0)
            tree.insert("", "end", values=(product, f"{qty}", f"${price:.2f}", 
                                          f"${fees:.2f}" if fees else "$0.00",
                                          f"${sale_price_min:.2f}" if sale_price_min else "$0.00",
                                          f"${total:.2f}", date_str))
        
        # Style du treeview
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
        
        # Ajouter une barre de défilement
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side="left", fill="both", expand=True, padx=10, pady=10)
        scrollbar.pack(side="right", fill="y", padx=(0, 10), pady=10)
    
    def show_advanced_analysis(self):
        """Affiche l'analyse avancée des produits avec filtres"""
        self.pack_forget()
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        # Header avec bouton retour
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="📊 Analyse Avancée des Produits", 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        # ============ SECTION FILTRES ============
        filters_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        filters_frame.pack(fill="x", pady=(0, 15))
        
        ctk.CTkLabel(filters_frame, text="🔍 Filtres d'analyse",
                     font=("Segoe UI", 16, "bold"), text_color="white").pack(anchor="w", padx=20, pady=(15, 10))
        
        # Grille pour les filtres
        filters_grid = ctk.CTkFrame(filters_frame, fg_color="transparent")
        filters_grid.pack(fill="x", padx=20, pady=(0, 15))
        
        # Recherche produit
        ctk.CTkLabel(filters_grid, text="Rechercher produit:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        self.analysis_product_filter_var = ctk.StringVar()
        self.analysis_product_filter_entry = ctk.CTkEntry(filters_grid, 
                                                         placeholder_text="Nom du produit...",
                                                         width=200, textvariable=self.analysis_product_filter_var)
        self.analysis_product_filter_entry.grid(row=0, column=1, sticky="w", padx=(0, 20), pady=5)
        
        # Type d'analyse
        ctk.CTkLabel(filters_grid, text="Type d'analyse:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=0, column=2, sticky="w", padx=(0, 10), pady=5)
        self.analysis_type_var = ctk.StringVar(value="top_selling_qty")
        self.analysis_type_menu = ctk.CTkOptionMenu(filters_grid, 
                                                   values=[
                                                       "Produits les plus vendus (quantité)",
                                                       "Produits avec plus de vente (revenu)",
                                                       "Produits les plus rentables (profit)",
                                                       "Produits avec plus de bénéfice (profit)"
                                                   ],
                                                   variable=self.analysis_type_var, width=220)
        self.analysis_type_menu.grid(row=0, column=3, sticky="w", padx=(0, 20), pady=5)
        
        # Ordre de tri
        ctk.CTkLabel(filters_grid, text="Ordre de tri:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        self.analysis_order_var = ctk.StringVar(value="desc")
        self.analysis_order_menu = ctk.CTkOptionMenu(filters_grid, 
                                                    values=["Décroissant (haut → bas)", "Croissant (bas → haut)"],
                                                    variable=self.analysis_order_var, width=180)
        self.analysis_order_menu.grid(row=1, column=1, sticky="w", padx=(0, 20), pady=5)
        
        # Limite de résultats
        ctk.CTkLabel(filters_grid, text="Nombre de résultats:", 
                     font=("Segoe UI", 12), text_color="#cbd5e1").grid(row=1, column=2, sticky="w", padx=(0, 10), pady=5)
        self.analysis_limit_var = ctk.StringVar(value="20")
        self.analysis_limit_entry = ctk.CTkEntry(filters_grid, 
                                                placeholder_text="Ex: 10, 20, 50",
                                                width=100, textvariable=self.analysis_limit_var)
        self.analysis_limit_entry.grid(row=1, column=3, sticky="w", padx=(0, 20), pady=5)
        
        # Boutons
        filter_buttons_frame = ctk.CTkFrame(filters_grid, fg_color="transparent")
        filter_buttons_frame.grid(row=2, column=0, columnspan=4, sticky="w", pady=10)
        
        ctk.CTkButton(filter_buttons_frame, text="🔍 Analyser", width=120,
                      command=self.apply_analysis_filters).pack(side="left", padx=(0, 10))
        ctk.CTkButton(filter_buttons_frame, text="🔄 Réinitialiser", width=120,
                      command=self.reset_analysis_filters).pack(side="left")
        
        # ============ SECTION RÉSULTATS ============
        self.analysis_results_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        self.analysis_results_frame.pack(expand=True, fill="both", pady=10)
        
        # Charger l'analyse initiale
        self.load_analysis_data()
    
    def load_analysis_data(self, product_filter="", analysis_type="top_selling_qty", order="desc", limit=20):
        """Charge les données d'analyse avec filtres"""
        # Nettoyer le frame existant
        for widget in self.analysis_results_frame.winfo_children():
            widget.destroy()
        
        # Déterminer le type d'analyse
        analysis_type_map = {
            "Produits les plus vendus (quantité)": "top_selling_qty",
            "Produits avec plus de vente (revenu)": "top_selling_revenue",
            "Produits les plus rentables (profit)": "top_profitable",
            "Produits avec plus de bénéfice (profit)": "top_profitable"  # Même que précédent
        }
        analysis_key = analysis_type_map.get(analysis_type, "top_selling_qty")
        
        # Déterminer l'ordre
        order_sql = "DESC" if order == "Décroissant (haut → bas)" else "ASC"
        
        # Convertir la limite
        try:
            limit_num = int(limit)
        except:
            limit_num = 20
        
        # Construire la requête en fonction du type d'analyse
        if analysis_key == "top_selling_qty":
            # Produits les plus vendus (quantité)
            query = f"""
                SELECT 
                    product_name,
                    SUM(quantity) as total_quantity,
                    SUM(quantity * price) as total_revenue,
                    COUNT(*) as sales_count,
                    AVG(price) as avg_price
                FROM sales 
                WHERE user_email = ?
                {f"AND product_name LIKE ?" if product_filter else ""}
                GROUP BY product_name
                ORDER BY total_quantity {order_sql}
                LIMIT ?
            """
            params = [self.user_email]
            if product_filter:
                params.append(f"%{product_filter}%")
            params.append(limit_num)
            
            cursor.execute(query, tuple(params))
            data = cursor.fetchall()
            
            # Créer le tableau
            tree_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Produit", "Quantité vendue", "Chiffre d'affaires", "Prix moyen", "Nombre de ventes")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=140, anchor="center")
            
            # Ajouter les données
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
            
            # Titre
            order_text = "décroissant" if order_sql == "DESC" else "croissant"
            title_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            title_frame.pack(fill="x", padx=10, pady=(10, 0))
            
            ctk.CTkLabel(title_frame, 
                        text=f"📦 TOP {limit_num} PRODUITS LES PLUS VENDUS (par quantité, ordre {order_text})",
                        font=("Segoe UI", 16, "bold"), text_color="#22c55e").pack(side="left")
            
            # Résumé
            summary_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            summary_frame.pack(fill="x", padx=10, pady=(5, 10))
            
            ctk.CTkLabel(summary_frame, 
                        text=f"Total: {len(data)} produits | Quantité totale: {total_qty:.0f} | CA total: ${total_revenue:.2f}",
                        font=("Segoe UI", 12), text_color="#cbd5e1").pack(side="left")
            
        elif analysis_key == "top_selling_revenue":
            # Produits avec plus de vente (revenu/chiffre d'affaires)
            query = f"""
                SELECT 
                    product_name,
                    SUM(quantity) as total_quantity,
                    SUM(quantity * price) as total_revenue,
                    COUNT(*) as sales_count,
                    AVG(price) as avg_price
                FROM sales 
                WHERE user_email = ?
                {f"AND product_name LIKE ?" if product_filter else ""}
                GROUP BY product_name
                ORDER BY total_revenue {order_sql}
                LIMIT ?
            """
            params = [self.user_email]
            if product_filter:
                params.append(f"%{product_filter}%")
            params.append(limit_num)
            
            cursor.execute(query, tuple(params))
            data = cursor.fetchall()
            
            # Créer le tableau
            tree_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Produit", "Chiffre d'affaires", "Quantité vendue", "Prix moyen", "Nombre de ventes")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=140, anchor="center")
            
            # Ajouter les données
            total_qty = 0
            total_revenue = 0
            for product, qty, revenue, count, avg_price in data:
                total_qty += qty
                total_revenue += revenue
                tree.insert("", "end", values=(
                    product, 
                    f"${revenue:.2f}", 
                    f"{qty:.0f}",
                    f"${avg_price:.2f}" if avg_price else "$0.00",
                    f"{count}"
                ))
            
            # Titre
            order_text = "décroissant" if order_sql == "DESC" else "croissant"
            title_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            title_frame.pack(fill="x", padx=10, pady=(10, 0))
            
            ctk.CTkLabel(title_frame, 
                        text=f"💰 TOP {limit_num} PRODUITS AVEC PLUS DE VENTE (par revenu, ordre {order_text})",
                        font=("Segoe UI", 16, "bold"), text_color="#22c55e").pack(side="left")
            
            # Résumé
            summary_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            summary_frame.pack(fill="x", padx=10, pady=(5, 10))
            
            # Calculer le pourcentage du revenu total
            cursor.execute("SELECT COALESCE(SUM(quantity * price), 0) FROM sales WHERE user_email = ?", (self.user_email,))
            total_all_revenue = cursor.fetchone()[0]
            percentage = (total_revenue / total_all_revenue * 100) if total_all_revenue > 0 else 0
            
            ctk.CTkLabel(summary_frame, 
                        text=f"Total: {len(data)} produits | CA total: ${total_revenue:.2f} | {percentage:.1f}% du CA global",
                        font=("Segoe UI", 12), text_color="#cbd5e1").pack(side="left")
            
        else:  # top_profitable
            # Produits les plus rentables (profit)
            query = f"""
                SELECT 
                    s.product_name,
                    SUM(s.quantity) as total_sold,
                    SUM(s.quantity * s.price) as total_revenue,
                    AVG(p.price) as avg_cost,
                    SUM(s.quantity * s.price) - SUM(s.quantity * COALESCE(p.price, 0)) as total_profit,
                    CASE 
                        WHEN SUM(s.quantity * s.price) > 0 
                        THEN (SUM(s.quantity * s.price) - SUM(s.quantity * COALESCE(p.price, 0))) / SUM(s.quantity * s.price) * 100
                        ELSE 0 
                    END as profit_margin
                FROM sales s
                LEFT JOIN purchases p ON s.product_name = p.product_name AND s.user_email = p.user_email
                WHERE s.user_email = ?
                {f"AND s.product_name LIKE ?" if product_filter else ""}
                GROUP BY s.product_name
                HAVING total_profit IS NOT NULL
                ORDER BY total_profit {order_sql}
                LIMIT ?
            """
            params = [self.user_email]
            if product_filter:
                params.append(f"%{product_filter}%")
            params.append(limit_num)
            
            cursor.execute(query, tuple(params))
            data = cursor.fetchall()
            
            # Créer le tableau
            tree_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="#1e293b")
            tree_frame.pack(expand=True, fill="both", padx=10, pady=10)
            
            columns = ("Produit", "Profit total", "Revenu", "Coût moyen", "Quantité", "Marge %")
            tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
            
            for col in columns:
                tree.heading(col, text=col)
                tree.column(col, width=120, anchor="center")
            
            # Ajouter les données
            total_profit = 0
            total_revenue = 0
            for product, qty, revenue, avg_cost, profit, margin in data:
                total_profit += profit if profit else 0
                total_revenue += revenue
                
                tree.insert("", "end", values=(
                    product, 
                    f"${profit:.2f}" if profit else "$0.00",
                    f"${revenue:.2f}", 
                    f"${avg_cost:.2f}" if avg_cost else "N/A",
                    f"{qty:.0f}",
                    f"{margin:.1f}%" if margin else "0.0%"
                ))
            
            # Titre
            order_text = "décroissant" if order_sql == "DESC" else "croissant"
            title_text = "PLUS DE BÉNÉFICE" if analysis_type == "Produits avec plus de bénéfice (profit)" else "LES PLUS RENTABLES"
            
            title_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            title_frame.pack(fill="x", padx=10, pady=(10, 0))
            
            ctk.CTkLabel(title_frame, 
                        text=f"📈 TOP {limit_num} PRODUITS {title_text} (par profit, ordre {order_text})",
                        font=("Segoe UI", 16, "bold"), text_color="#22c55e").pack(side="left")
            
            # Résumé
            summary_frame = ctk.CTkFrame(self.analysis_results_frame, fg_color="transparent")
            summary_frame.pack(fill="x", padx=10, pady=(5, 10))
            
            avg_margin = (total_profit / total_revenue * 100) if total_revenue > 0 else 0
            ctk.CTkLabel(summary_frame, 
                        text=f"Total: {len(data)} produits | Profit total: ${total_profit:.2f} | Marge moyenne: {avg_margin:.1f}%",
                        font=("Segoe UI", 12), text_color="#cbd5e1").pack(side="left")
        
        # Style du treeview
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
        
        # Ajouter une barre de défilement
        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
    
    def apply_analysis_filters(self):
        """Applique les filtres d'analyse"""
        product_filter = self.analysis_product_filter_var.get().strip()
        analysis_type = self.analysis_type_var.get()
        order = self.analysis_order_var.get()
        limit = self.analysis_limit_var.get().strip()
        
        # Validation de la limite
        try:
            limit_num = int(limit) if limit else 20
            if limit_num <= 0:
                limit_num = 20
        except:
            limit_num = 20
        
        self.load_analysis_data(product_filter, analysis_type, order, limit_num)
    
    def reset_analysis_filters(self):
        """Réinitialise les filtres d'analyse"""
        self.analysis_product_filter_var.set("")
        self.analysis_type_var.set("Produits les plus vendus (quantité)")
        self.analysis_order_var.set("Décroissant (haut → bas)")
        self.analysis_limit_var.set("20")
        self.load_analysis_data()
    
    def show_financial_details(self):
        """Affiche les détails financiers"""
        self.pack_forget()
        frame = ctk.CTkFrame(self.master, fg_color="#0f172a")
        frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        # Header
        header_frame = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 20))
        
        ctk.CTkButton(header_frame, text="← Retour", width=100,
                      command=self.show_dashboard_back).pack(side="left")
        
        ctk.CTkLabel(header_frame, text="📊 Détails Financiers Complets", 
                     font=("Segoe UI", 24, "bold"), text_color="white").pack(side="left", padx=20)
        
        # Récupérer les données
        stats = self.calculate_stats()
        monthly = self.get_monthly_profits()
        
        # Frame pour les détails
        details_frame = ctk.CTkFrame(frame, fg_color="#1e293b", corner_radius=10)
        details_frame.pack(expand=True, fill="both", pady=10)
        
        # Afficher les détails dans un scrollable frame
        scroll_frame = ctk.CTkScrollableFrame(details_frame, fg_color="#1e293b")
        scroll_frame.pack(expand=True, fill="both", padx=20, pady=20)
        
        # Résumé financier
        ctk.CTkLabel(scroll_frame, text="📈 Résumé Financier Détaillé", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(anchor="w", pady=(0, 15))
        
        # Détails avec explications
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
        
        # Calculer les ratios
        if stats['total_sales'] > 0:
            profit_margin = (stats['profit'] / stats['total_sales']) * 100
            margin_color = "#22c55e" if profit_margin >= 0 else "#ef4444"
            margin_text = f"📊 Marge bénéficiaire nette: {profit_margin:,.1f}%"
            
            ctk.CTkLabel(scroll_frame, text=margin_text, 
                        font=("Segoe UI", 16), text_color=margin_color).pack(anchor="w", pady=15)
        
        # Séparateur
        ctk.CTkLabel(scroll_frame, text="─" * 60, 
                    font=("Segoe UI", 14), text_color="#475569").pack(anchor="w", pady=20)
        
        # Bénéfice par mois
        ctk.CTkLabel(scroll_frame, text="📅 Analyse Mensuelle", 
                    font=("Segoe UI", 20, "bold"), text_color="white").pack(anchor="w", pady=(0, 15))
        
        # Créer un frame pour le tableau mensuel
        monthly_frame = ctk.CTkFrame(scroll_frame, fg_color="transparent")
        monthly_frame.pack(fill="x", pady=10)
        
        # En-têtes du tableau
        headers = ["Mois", "Ventes", "Achats", "Frais", "Dépenses", "Bénéfice"]
        for i, header in enumerate(headers):
            ctk.CTkLabel(monthly_frame, text=header, 
                        font=("Segoe UI", 12, "bold"), text_color="#94a3b8").grid(
                row=0, column=i, padx=8, pady=3, sticky="w")
        
        # Données mensuelles
        for row, month_data in enumerate(monthly, start=1):
            # Mois
            ctk.CTkLabel(monthly_frame, text=month_data["month"], 
                        font=("Segoe UI", 12), text_color="white").grid(
                row=row, column=0, padx=8, pady=3, sticky="w")
            
            # Ventes
            ctk.CTkLabel(monthly_frame, text=f"${month_data['sales']:,.0f}", 
                        font=("Segoe UI", 11), text_color="#22c55e").grid(
                row=row, column=1, padx=8, pady=3, sticky="w")
            
            # Achats
            ctk.CTkLabel(monthly_frame, text=f"${month_data['purchases']:,.0f}", 
                        font=("Segoe UI", 11), text_color="#ef4444").grid(
                row=row, column=2, padx=8, pady=3, sticky="w")
            
            # Frais
            ctk.CTkLabel(monthly_frame, text=f"${month_data['purchase_fees']:,.0f}", 
                        font=("Segoe UI", 11), text_color="#f59e0b").grid(
                row=row, column=3, padx=8, pady=3, sticky="w")
            
            # Dépenses
            ctk.CTkLabel(monthly_frame, text=f"${month_data['expenses']:,.0f}", 
                        font=("Segoe UI", 11), text_color="#f59e0b").grid(
                row=row, column=4, padx=8, pady=3, sticky="w")
            
            # Bénéfice
            profit_color = "#22c55e" if month_data['profit'] >= 0 else "#ef4444"
            ctk.CTkLabel(monthly_frame, text=f"${month_data['profit']:,.0f}", 
                        font=("Segoe UI", 11, "bold"), text_color=profit_color).grid(
                row=row, column=5, padx=8, pady=3, sticky="w")

# Fonction pour montrer la page dashboard depuis main.py
def show_dashboard_page(app, user_email):
    """Fonction pour compatibilité"""
    app.clear()
    dashboard = Dashboard(app.container, user_email, logout_callback=app.show_welcome_page)
    dashboard.pack(expand=True, fill="both")