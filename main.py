# -*- coding: utf-8 -*-
"""
Offre Acceptée - Êta Consult Sàrl
Application avec interface graphique Tkinter pour automatiser le workflow "Offre Acceptée"
"""

import os
import re
import json
import base64
import shutil
import threading
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle


# ============================================
# CHARGEMENT CONFIGURATION
# ============================================

# Charger le fichier .env depuis le même répertoire que le script
script_dir = Path(__file__).parent
env_path = script_dir / ".env"
load_dotenv(env_path)

BEXIO_TOKEN = os.getenv("BEXIO_TOKEN", "")
NOTION_TOKEN = os.getenv("NOTION_TOKEN", "")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")
DOSSIERS_ACTIFS = Path(os.getenv("DOSSIERS_ACTIFS", ""))
DOSSIER_MODELES = Path(os.getenv("DOSSIER_MODELES", ""))


# ============================================
# CLASSE APPLICATION PRINCIPALE
# ============================================

class OffreAccepteeApp:
    """Application Tkinter pour le workflow Offre Acceptée"""

    def __init__(self, root):
        self.root = root
        self.root.title("Offre Acceptée - Êta Consult Sàrl")
        self.root.geometry("700x600")
        self.root.resizable(True, True)

        # Variables
        self.numero_offre = tk.StringVar()
        self.is_running = False

        # Créer l'interface
        self._create_widgets()

    def _create_widgets(self):
        """Crée tous les widgets de l'interface"""

        # Frame principal avec padding
        main_frame = ttk.Frame(self.root, padding="15")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Titre
        title_label = ttk.Label(
            main_frame,
            text="Workflow Offre Acceptée",
            font=("Segoe UI", 16, "bold")
        )
        title_label.pack(pady=(0, 15))

        # Frame pour la saisie
        input_frame = ttk.LabelFrame(main_frame, text="Offre Bexio", padding="10")
        input_frame.pack(fill=tk.X, pady=(0, 10))

        # Champ de saisie numéro d'offre
        ttk.Label(input_frame, text="Numéro d'offre:").pack(side=tk.LEFT, padx=(0, 10))

        self.entry_offre = ttk.Entry(
            input_frame,
            textvariable=self.numero_offre,
            width=20,
            font=("Segoe UI", 11)
        )
        self.entry_offre.pack(side=tk.LEFT, padx=(0, 10))
        self.entry_offre.bind("<Return>", lambda e: self._lancer_workflow())

        # Bouton Lancer
        self.btn_lancer = ttk.Button(
            input_frame,
            text="Lancer",
            command=self._lancer_workflow,
            width=15
        )
        self.btn_lancer.pack(side=tk.LEFT)

        # Barre de progression
        self.progress_frame = ttk.LabelFrame(main_frame, text="Progression", padding="10")
        self.progress_frame.pack(fill=tk.X, pady=(0, 10))

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(
            self.progress_frame,
            variable=self.progress_var,
            maximum=100,
            mode="determinate"
        )
        self.progress_bar.pack(fill=tk.X)

        self.progress_label = ttk.Label(
            self.progress_frame,
            text="En attente...",
            font=("Segoe UI", 9)
        )
        self.progress_label.pack(pady=(5, 0))

        # Zone de log
        log_frame = ttk.LabelFrame(main_frame, text="Journal", padding="10")
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=20,
            font=("Consolas", 9),
            state=tk.DISABLED,
            wrap=tk.WORD
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # Configuration des tags pour les couleurs
        self.log_text.tag_configure("info", foreground="black")
        self.log_text.tag_configure("success", foreground="green")
        self.log_text.tag_configure("warning", foreground="orange")
        self.log_text.tag_configure("error", foreground="red")
        self.log_text.tag_configure("header", foreground="blue", font=("Consolas", 9, "bold"))

        # Bouton pour ouvrir le dossier créé
        self.btn_ouvrir = ttk.Button(
            main_frame,
            text="Ouvrir le dossier créé",
            command=self._ouvrir_dossier,
            state=tk.DISABLED
        )
        self.btn_ouvrir.pack(pady=(10, 0))

        # Variable pour stocker le chemin du dossier créé
        self.dossier_cree = None

    def log(self, message, tag="info"):
        """Ajoute un message au journal"""
        self.log_text.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {message}\n", tag)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)
        self.root.update_idletasks()

    def update_progress(self, value, text=""):
        """Met à jour la barre de progression"""
        self.progress_var.set(value)
        if text:
            self.progress_label.config(text=text)
        self.root.update_idletasks()

    def _ask_yesno(self, title, message):
        """Pose une question oui/non à l'utilisateur (thread-safe, défaut: Non)"""
        result = [None]
        event = threading.Event()

        def ask():
            result[0] = messagebox.askyesno(title, message, default=messagebox.NO)
            event.set()

        self.root.after(0, ask)
        event.wait()
        return result[0]

    def _lancer_workflow(self):
        """Lance le workflow dans un thread séparé"""
        if self.is_running:
            messagebox.showwarning("Attention", "Un workflow est déjà en cours.")
            return

        numero = self.numero_offre.get().strip()
        if not numero:
            messagebox.showerror("Erreur", "Veuillez entrer un numéro d'offre.")
            return

        # Vérifier la configuration
        if not BEXIO_TOKEN:
            messagebox.showerror("Erreur", "Token Bexio non configuré dans le fichier .env")
            return

        # Lancer dans un thread
        self.is_running = True
        self.btn_lancer.config(state=tk.DISABLED)
        self.btn_ouvrir.config(state=tk.DISABLED)

        # Nettoyer le log
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

        thread = threading.Thread(target=self._executer_workflow, args=(numero,))
        thread.daemon = True
        thread.start()

    def _executer_workflow(self, numero_offre):
        """Exécute le workflow complet"""
        try:
            self.log("=" * 50, "header")
            self.log("DÉMARRAGE DU WORKFLOW OFFRE ACCEPTÉE", "header")
            self.log("=" * 50, "header")

            # Étape 1: Récupérer l'offre (10%)
            self.update_progress(5, "Récupération de l'offre...")
            self.log(f"Récupération de l'offre {numero_offre}...")
            offre = self._get_offre(numero_offre)

            titre = offre.get("title", "")
            document_nr = offre.get("document_nr", "")
            montant = offre.get("total", 0)

            self.log(f"  Titre: {titre}", "success")
            self.log(f"  Document: {document_nr}", "info")
            self.log(f"  Montant: {montant} CHF", "info")
            self.update_progress(10)

            # Étape 2: Parser le titre (15%)
            self.update_progress(12, "Analyse du titre...")
            self.log("Analyse du titre de l'offre...")
            infos = self._parse_titre_offre(titre)

            if not infos:
                self.log("ERREUR: Impossible de parser le titre de l'offre", "error")
                self.log(f"Format attendu: 'Type - Rue n°, NPA, Localité'", "warning")
                self._workflow_termine(False)
                return

            rue = infos["rue"]
            npa = infos["npa"]
            localite = infos["localite"]
            type_projet = infos["type"]

            self.log(f"  Type: {type_projet}", "info")
            self.log(f"  Adresse: {rue}, {npa} {localite}", "success")
            self.update_progress(15)

            # Étape 3: Créer la structure de dossiers (30%)
            self.update_progress(18, "Création des dossiers...")
            self.log("Création de la structure de dossiers...")
            dossier_projet = self._creer_structure_dossiers(rue, localite)
            self.dossier_cree = dossier_projet
            self.log(f"  Dossier créé: {dossier_projet.name}", "success")
            self.update_progress(30)

            # Étape 4: Copier les templates (45%)
            self.update_progress(32, "Copie des templates...")
            self.log("Copie des fichiers templates...")
            self._copier_templates(dossier_projet, rue, localite)
            self.update_progress(45)

            # Étape 5: Télécharger le PDF de l'offre (55%)
            self.update_progress(47, "Téléchargement du PDF...")
            telecharger_pdf = self._ask_yesno(
                "Téléchargement PDF",
                "Voulez-vous télécharger le PDF de l'offre depuis Bexio?"
            )
            if telecharger_pdf:
                self.log("Téléchargement du PDF de l'offre...")
                try:
                    pdf_base64 = self._get_offre_pdf(numero_offre)
                    if pdf_base64:
                        pdf_bytes = base64.b64decode(pdf_base64)
                        pdf_filename = re.sub(r'^OF', 'of', document_nr)
                        pdf_path = dossier_projet / "1. Admin" / "11. Offre" / f"{pdf_filename}.pdf"
                        pdf_path.write_bytes(pdf_bytes)
                        self.log(f"  PDF sauvegardé: {pdf_filename}.pdf", "success")
                    else:
                        self.log("  Aucun PDF retourné par l'API", "warning")
                except Exception as e:
                    self.log(f"  Erreur téléchargement PDF: {e}", "warning")
            else:
                self.log("  Téléchargement PDF ignoré (choix utilisateur)", "info")
            self.update_progress(55)

            # Étape 6: Récupérer coordonnées geo.admin.ch (65%)
            self.update_progress(57, "Recherche géographique...")
            self.log("Recherche des coordonnées géographiques...")
            x, y = self._get_coordonnees(rue, npa, localite)

            regbl_data = {}
            if x and y:
                self.log(f"  Coordonnées LV95: E={x}, N={y}", "success")
                self.update_progress(65)

                # Étape 7: Récupérer données RegBL (75%)
                self.update_progress(67, "Récupération données RegBL...")
                self.log("Récupération des données RegBL...")
                regbl_data = self._get_regbl(x, y)

                if regbl_data:
                    self.log(f"  EGID: {regbl_data.get('egid', 'N/A')}", "info")
                    self.log(f"  Année construction: {regbl_data.get('gbauj', 'N/A')}", "info")
                    self.log(f"  Surface au sol: {regbl_data.get('garea', 'N/A')} m²", "info")
                else:
                    self.log("  Aucune donnée RegBL trouvée", "warning")
            else:
                self.log("  Coordonnées non trouvées", "warning")
            self.update_progress(75)

            # Étape 8: Générer rapport PDF RegBL (85%)
            self.update_progress(77, "Génération rapport PDF...")
            self.log("Génération du rapport RegBL en PDF...")
            if regbl_data:
                self._generer_rapport_pdf_regbl(regbl_data, dossier_projet, rue, localite, x, y)
                self.log("  Rapport PDF créé dans 53. Annexes", "success")
            else:
                self.log("  Rapport non généré (pas de données)", "warning")
            self.update_progress(85)

            # Étape 9: Créer page Notion (95%)
            self.update_progress(87, "Création page Notion...")
            self.log("Création de la page Notion...")
            if NOTION_TOKEN and NOTION_DATABASE_ID:
                result = self._creer_page_notion(rue, localite, montant, type_projet)
                if result:
                    self.log("  Page Notion créée avec succès", "success")
                else:
                    self.log("  Erreur lors de la création Notion", "warning")
            else:
                self.log("  Configuration Notion manquante", "warning")
            self.update_progress(95)

            # Terminé
            self.update_progress(100, "Terminé!")
            self.log("=" * 50, "header")
            self.log("WORKFLOW TERMINÉ AVEC SUCCÈS", "success")
            self.log(f"Dossier: {dossier_projet}", "success")
            self.log("=" * 50, "header")

            self._workflow_termine(True)

        except requests.exceptions.HTTPError as e:
            self.log(f"ERREUR API: {e}", "error")
            self._workflow_termine(False)
        except Exception as e:
            self.log(f"ERREUR: {e}", "error")
            import traceback
            self.log(traceback.format_exc(), "error")
            self._workflow_termine(False)

    def _workflow_termine(self, succes):
        """Appelé quand le workflow est terminé"""
        self.is_running = False
        self.btn_lancer.config(state=tk.NORMAL)
        if succes and self.dossier_cree:
            self.btn_ouvrir.config(state=tk.NORMAL)

    def _ouvrir_dossier(self):
        """Ouvre le dossier créé dans l'explorateur"""
        if self.dossier_cree and self.dossier_cree.exists():
            os.startfile(self.dossier_cree)

    # ============================================
    # FONCTIONS BEXIO
    # ============================================

    def _get_offre(self, numero_offre):
        """Récupère les détails d'une offre Bexio"""
        url = f"https://api.bexio.com/2.0/kb_offer/{numero_offre}"
        headers = {
            "Authorization": f"Bearer {BEXIO_TOKEN}",
            "Accept": "application/json"
        }
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        return response.json()

    def _get_offre_pdf(self, numero_offre):
        """Récupère le PDF d'une offre en base64"""
        url = f"https://api.bexio.com/2.0/kb_offer/{numero_offre}/pdf"
        headers = {
            "Authorization": f"Bearer {BEXIO_TOKEN}",
            "Accept": "application/json"
        }
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data.get("content", "")

    # ============================================
    # PARSING ADRESSE
    # ============================================

    def _parse_titre_offre(self, titre):
        """
        Parse le titre de l'offre.
        Format attendu: "Type - Rue n°, NPA, Localité"
        Exemple: "CECB - Rue du Lac 15, 1000, Lausanne"
        """
        pattern = r"(?P<type>[^-]+)\s*-\s*(?P<rue>[^,]+),\s*(?P<npa>\d+),\s*(?P<localite>.+)"
        match = re.match(pattern, titre.strip())
        if match:
            return {
                "type": match.group("type").strip(),
                "rue": match.group("rue").strip(),
                "npa": match.group("npa").strip(),
                "localite": match.group("localite").strip()
            }
        return None

    # ============================================
    # CRÉATION DOSSIERS
    # ============================================

    def _creer_structure_dossiers(self, rue, localite):
        """Crée la structure complète des dossiers projet"""

        # Nom du dossier principal: YYYYMM_Rue_Localité
        date_prefix = datetime.now().strftime("%Y%m")
        # Nettoyer le nom pour éviter les caractères problématiques
        rue_clean = re.sub(r'[<>:"/\\|?*]', '_', rue)
        localite_clean = re.sub(r'[<>:"/\\|?*]', '_', localite)
        nom_dossier = f"{date_prefix}_{rue_clean}_{localite_clean}"

        dossier_principal = DOSSIERS_ACTIFS / nom_dossier

        # Structure à créer
        date_jour = datetime.now().strftime("%Y%m%d")
        sous_dossiers = [
            "Offres",
            "1. Admin",
            "1. Admin/11. Offre",
            "1. Admin/12. Facture",
            "1. Admin/13. Demande de subventions",
            "2. Documents du MO",
            "2. Documents du MO/21. Plans",
            "2. Documents du MO/22. Consommations",
            "2. Documents du MO/24. CECB existant",
            "3. CAO",
            "4. Lesosaï",
            "4. Lesosaï/41. Bilan thermique",
            "4. Lesosaï/42. Rapport norme",
            "5. Rapport",
            "5. Rapport/51. Documents de travail",
            "5. Rapport/52. SRE",
            "5. Rapport/53. Annexes",
            "5. Rapport/54. CECB",
            "5. Rapport/55. CECB Plus",
            "5. Rapport/56. Conseil incitatif",
            f"6. Photos_{date_jour}",
        ]

        dossier_principal.mkdir(exist_ok=True)

        for sous_dossier in sous_dossiers:
            chemin = dossier_principal / sous_dossier
            chemin.mkdir(parents=True, exist_ok=True)
            self.log(f"    {sous_dossier}", "info")

        return dossier_principal

    # ============================================
    # COPIE TEMPLATES
    # ============================================

    def _copier_templates(self, dossier_projet, rue, localite):
        """Copie et renomme les fichiers templates"""

        # Nettoyer les noms
        rue_clean = re.sub(r'[<>:"/\\|?*]', '_', rue)
        localite_clean = re.sub(r'[<>:"/\\|?*]', '_', localite)
        nom_fichier = f"{rue_clean}_{localite_clean}"

        templates = [
            ("Rue n°_Localité.3dm", "3. CAO", f"{nom_fichier}.3dm"),
            ("Rue n°_Localité.gh", "3. CAO", f"{nom_fichier}.gh"),
            ("Rue n°_Localité.bld", "4. Lesosaï", f"{nom_fichier}.bld"),
        ]

        for template, destination, nouveau_nom in templates:
            source = DOSSIER_MODELES / template
            dest = dossier_projet / destination / nouveau_nom

            if source.exists():
                shutil.copy2(source, dest)
                self.log(f"    {template} -> {nouveau_nom}", "success")
            else:
                self.log(f"    Template non trouvé: {template}", "warning")

    # ============================================
    # GEO.ADMIN.CH & RegBL
    # ============================================

    def _get_coordonnees(self, rue, npa, localite):
        """Récupère les coordonnées LV95 via geo.admin.ch SearchServer"""
        search_text = f"{rue} {npa} {localite}"
        url = "https://api3.geo.admin.ch/rest/services/api/SearchServer"
        params = {
            "searchText": search_text,
            "lang": "fr",
            "type": "locations"
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            if data.get("results"):
                result = data["results"][0]["attrs"]
                # Les coordonnées sont en MN95/LV95
                x_lv95 = result.get("y", 0) + 2000000
                y_lv95 = result.get("x", 0) + 1000000
                return x_lv95, y_lv95
        except Exception as e:
            self.log(f"    Erreur recherche coordonnées: {e}", "warning")

        return None, None

    def _get_regbl(self, x_lv95, y_lv95):
        """Récupère les données RegBL pour des coordonnées données"""

        xmin, ymin = x_lv95 - 50, y_lv95 - 50
        xmax, ymax = x_lv95 + 50, y_lv95 + 50

        url = "https://api3.geo.admin.ch/rest/services/api/MapServer/identify"
        params = {
            "geometry": f"{x_lv95},{y_lv95}",
            "geometryType": "esriGeometryPoint",
            "layers": "all:ch.bfs.gebaeude_wohnungs_register",
            "sr": "2056",
            "geometryFormat": "geojson",
            "returnGeometry": "false",
            "mapExtent": f"{xmin},{ymin},{xmax},{ymax}",
            "imageDisplay": "400,300,96",
            "tolerance": "10"
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            if data.get("results"):
                return data["results"][0].get("properties", {})
        except Exception as e:
            self.log(f"    Erreur récupération RegBL: {e}", "warning")

        return {}

    # ============================================
    # GÉNÉRATION RAPPORT PDF RegBL
    # ============================================

    def _generer_rapport_pdf_regbl(self, regbl_data, dossier_projet, rue, localite, x_lv95, y_lv95):
        """Génère un rapport PDF avec les données RegBL"""

        # Nettoyer les noms pour le fichier
        rue_clean = re.sub(r'[<>:"/\\|?*]', '_', rue)
        localite_clean = re.sub(r'[<>:"/\\|?*]', '_', localite)

        fichier_pdf = dossier_projet / "5. Rapport" / "53. Annexes" / f"{rue_clean}_{localite_clean}_RegBL.pdf"

        # Créer le document PDF
        doc = SimpleDocTemplate(
            str(fichier_pdf),
            pagesize=A4,
            rightMargin=2*cm,
            leftMargin=2*cm,
            topMargin=2*cm,
            bottomMargin=2*cm
        )

        # Styles
        styles = getSampleStyleSheet()

        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=20,
            textColor=colors.HexColor('#2c3e50')
        )

        section_style = ParagraphStyle(
            'SectionTitle',
            parent=styles['Heading2'],
            fontSize=12,
            spaceBefore=15,
            spaceAfter=10,
            textColor=colors.HexColor('#34495e')
        )

        normal_style = styles['Normal']

        # Contenu du document
        story = []

        # Titre
        story.append(Paragraph(f"Rapport RegBL - {rue}, {localite}", title_style))
        story.append(Paragraph(f"Généré le {datetime.now().strftime('%d.%m.%Y à %H:%M')}", normal_style))
        story.append(Spacer(1, 20))

        # Section Identification
        story.append(Paragraph("Identification", section_style))

        id_data = [
            ["EGID", str(regbl_data.get('egid', 'N/A'))],
            ["EGRID", str(regbl_data.get('egrid', 'N/A'))],
            ["Adresse", str(regbl_data.get('strname_deinr', 'N/A'))],
            ["NPA", str(regbl_data.get('dplz4', 'N/A'))],
            ["Localité", str(regbl_data.get('ggdename', 'N/A'))],
            ["Canton", str(regbl_data.get('gdekt', 'N/A'))],
            ["Coordonnées LV95", f"E: {x_lv95}, N: {y_lv95}"],
        ]

        id_table = Table(id_data, colWidths=[5*cm, 10*cm])
        id_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(id_table)
        story.append(Spacer(1, 15))

        # Section Caractéristiques du bâtiment
        story.append(Paragraph("Caractéristiques du bâtiment", section_style))

        caract_data = [
            ["Année de construction", str(regbl_data.get('gbauj', 'N/A'))],
            ["Surface au sol", f"{regbl_data.get('garea', 'N/A')} m²"],
            ["Volume", f"{regbl_data.get('gvol', 'N/A')} m³"],
            ["Nombre de logements", str(regbl_data.get('ganzwhg', 'N/A'))],
            ["Catégorie", str(regbl_data.get('gkat', 'N/A'))],
            ["Classe", str(regbl_data.get('gklas', 'N/A'))],
            ["N° parcelle", str(regbl_data.get('lparz', 'N/A'))],
        ]

        caract_table = Table(caract_data, colWidths=[5*cm, 10*cm])
        caract_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(caract_table)
        story.append(Spacer(1, 15))

        # Section Chauffage
        story.append(Paragraph("Chauffage", section_style))

        chauff_data = [
            ["Système 1", f"{regbl_data.get('gwaerzh1', 'N/A')} (énergie: {regbl_data.get('genh1', 'N/A')})"],
            ["Système 2", f"{regbl_data.get('gwaerzh2', 'N/A')} (énergie: {regbl_data.get('genh2', 'N/A')})"],
        ]

        chauff_table = Table(chauff_data, colWidths=[5*cm, 10*cm])
        chauff_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(chauff_table)
        story.append(Spacer(1, 15))

        # Section Eau chaude
        story.append(Paragraph("Eau chaude sanitaire", section_style))

        ecs_data = [
            ["Système 1", f"{regbl_data.get('gwaerzw1', 'N/A')} (énergie: {regbl_data.get('genw1', 'N/A')})"],
            ["Système 2", f"{regbl_data.get('gwaerzw2', 'N/A')} (énergie: {regbl_data.get('genw2', 'N/A')})"],
        ]

        ecs_table = Table(ecs_data, colWidths=[5*cm, 10*cm])
        ecs_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(ecs_table)

        # Pied de page
        story.append(Spacer(1, 30))
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=8,
            textColor=colors.grey
        )
        story.append(Paragraph(
            "Données issues du Registre fédéral des bâtiments et des logements (RegBL) - geo.admin.ch",
            footer_style
        ))
        story.append(Paragraph(
            f"Êta Consult Sàrl - {datetime.now().strftime('%Y')}",
            footer_style
        ))

        # Générer le PDF
        doc.build(story)

        return fichier_pdf

    # ============================================
    # NOTION
    # ============================================

    def _creer_page_notion(self, rue, localite, montant_offre, type_projet="CECB"):
        """Crée une page dans la base de données Notion"""

        url = "https://api.notion.com/v1/pages"
        headers = {
            "Authorization": f"Bearer {NOTION_TOKEN}",
            "Content-Type": "application/json",
            "Notion-Version": "2022-06-28"
        }

        data = {
            "parent": {"database_id": NOTION_DATABASE_ID},
            "properties": {
                "Nom": {
                    "title": [{"text": {"content": f"{rue} {localite}"}}]
                },
                "Type": {
                    "select": {"name": type_projet}
                },
                "Localisation": {
                    "rich_text": [{"text": {"content": localite}}]
                },
                "Offre": {
                    "number": float(montant_offre) if montant_offre else 0
                },
                "Dessinateur": {
                    "status": {"name": "Pas commencé"}
                }
            }
        }

        try:
            response = requests.post(url, headers=headers, json=data, timeout=10)

            if response.status_code == 200:
                return response.json()
            else:
                self.log(f"    Erreur Notion ({response.status_code}): {response.text}", "warning")
                return None
        except Exception as e:
            self.log(f"    Erreur Notion: {e}", "warning")
            return None


# ============================================
# POINT D'ENTRÉE
# ============================================

def main():
    root = tk.Tk()

    # Style ttk moderne
    style = ttk.Style()
    style.theme_use('clam')

    app = OffreAccepteeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
