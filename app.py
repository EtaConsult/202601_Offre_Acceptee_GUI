# -*- coding: utf-8 -*-
"""
Offre Acceptée - Êta Consult Sàrl
Backend Flask pour l'application web
"""

import os
import re
import json
import base64
import shutil
import webbrowser
import threading
from datetime import datetime
from pathlib import Path

import requests
from flask import Flask, render_template, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv


# ============================================
# CHARGEMENT CONFIGURATION
# ============================================

script_dir = Path(__file__).parent
env_path = script_dir / ".env"
load_dotenv(env_path)

BEXIO_TOKEN = os.getenv("BEXIO_TOKEN", "")
NOTION_TOKEN = os.getenv("NOTION_TOKEN", "")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "")
DOSSIERS_ACTIFS = Path(os.getenv("DOSSIERS_ACTIFS", ""))
DOSSIER_MODELES = Path(os.getenv("DOSSIER_MODELES", ""))


# ============================================
# APPLICATION FLASK
# ============================================

app = Flask(__name__, static_folder='.', static_url_path='')
CORS(app)

# Variable globale pour stocker les logs
workflow_logs = []
workflow_progress = 0
workflow_status = "idle"
dossier_cree = None
egid_trouve = None
pdf_confirm_event = threading.Event()
pdf_confirm_result = False
pdf_confirm_pending = False


@app.route('/')
def index():
    return app.send_static_file('index.html')


@app.route('/api/status')
def get_status():
    """Retourne le statut actuel du workflow"""
    return jsonify({
        "status": workflow_status,
        "progress": workflow_progress,
        "logs": workflow_logs,
        "dossier": str(dossier_cree) if dossier_cree else None,
        "egid": egid_trouve,
        "pdf_confirm_pending": pdf_confirm_pending
    })


@app.route('/api/clear')
def clear_logs():
    """Efface les logs"""
    global workflow_logs, workflow_progress, workflow_status, dossier_cree, egid_trouve, pdf_confirm_pending
    workflow_logs = []
    workflow_progress = 0
    workflow_status = "idle"
    dossier_cree = None
    egid_trouve = None
    pdf_confirm_pending = False
    return jsonify({"success": True})


@app.route('/api/ouvrir-dossier')
def ouvrir_dossier():
    """Ouvre le dossier créé"""
    global dossier_cree
    if dossier_cree and Path(dossier_cree).exists():
        os.startfile(dossier_cree)
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Dossier non trouvé"})


@app.route('/api/confirm-pdf', methods=['POST'])
def confirm_pdf():
    """Reçoit la réponse de l'utilisateur pour le téléchargement PDF"""
    global pdf_confirm_result, pdf_confirm_pending
    data = request.json
    pdf_confirm_result = data.get('download', False)
    pdf_confirm_pending = False
    pdf_confirm_event.set()
    return jsonify({"success": True})


@app.route('/api/lancer', methods=['POST'])
def lancer_workflow():
    """Lance le workflow"""
    global workflow_status

    if workflow_status == "running":
        return jsonify({"success": False, "error": "Un workflow est déjà en cours"})

    data = request.json
    numero_offre = data.get('numero_offre', '').strip()

    if not numero_offre:
        return jsonify({"success": False, "error": "Numéro d'offre requis"})

    if not BEXIO_TOKEN:
        return jsonify({"success": False, "error": "Token Bexio non configuré"})

    # Lancer dans un thread
    thread = threading.Thread(target=executer_workflow, args=(numero_offre,))
    thread.daemon = True
    thread.start()

    return jsonify({"success": True})


# ============================================
# FONCTIONS UTILITAIRES
# ============================================

def log(message, level="info"):
    """Ajoute un message au journal"""
    global workflow_logs
    timestamp = datetime.now().strftime("%H:%M:%S")
    workflow_logs.append({
        "time": timestamp,
        "message": message,
        "level": level
    })


def update_progress(value, text=""):
    """Met à jour la progression"""
    global workflow_progress
    workflow_progress = value
    if text:
        log(text, "info")


# ============================================
# VÉRIFICATIONS EXISTANCE
# ============================================

def verifier_dossier_existe(rue, localite):
    """Vérifie si un dossier avec cette adresse existe déjà dans Dossiers actifs"""
    rue_clean = re.sub(r'[<>:"/\\|?*]', '_', rue)
    localite_clean = re.sub(r'[<>:"/\\|?*]', '_', localite)
    pattern = f"*_{rue_clean}_{localite_clean}"

    # Chercher tous les dossiers correspondants
    dossiers_existants = list(DOSSIERS_ACTIFS.glob(pattern))

    if dossiers_existants:
        return dossiers_existants[0]  # Retourne le premier trouvé
    return None


def verifier_page_notion_existe(rue, localite):
    """Vérifie si une page Notion avec ce nom existe déjà"""
    if not NOTION_TOKEN or not NOTION_DATABASE_ID:
        return None

    url = f"https://api.notion.com/v1/databases/{NOTION_DATABASE_ID}/query"
    headers = {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Content-Type": "application/json",
        "Notion-Version": "2022-06-28"
    }

    # Rechercher par nom
    nom_recherche = f"{rue} {localite}"
    data = {
        "filter": {
            "property": "Nom",
            "title": {
                "contains": rue
            }
        }
    }

    try:
        response = requests.post(url, headers=headers, json=data, timeout=10)
        if response.status_code == 200:
            results = response.json().get("results", [])
            for page in results:
                titre = page.get("properties", {}).get("Nom", {}).get("title", [])
                if titre:
                    nom_page = titre[0].get("text", {}).get("content", "")
                    if nom_page == nom_recherche:
                        return page.get("url")
        return None
    except Exception as e:
        log(f"Erreur vérification Notion: {e}", "warning")
        return None


# ============================================
# WORKFLOW PRINCIPAL
# ============================================

def executer_workflow(numero_offre):
    """Exécute le workflow complet"""
    global workflow_status, workflow_progress, workflow_logs, dossier_cree, egid_trouve

    workflow_status = "running"
    workflow_logs = []
    workflow_progress = 0
    dossier_cree = None
    egid_trouve = None

    try:
        log("=" * 40, "header")
        log("DÉMARRAGE DU WORKFLOW", "header")
        log("=" * 40, "header")

        # Étape 1: Récupérer l'offre
        update_progress(5, f"Récupération de l'offre {numero_offre}...")
        offre = get_offre(numero_offre)

        titre = offre.get("title", "")
        document_nr = offre.get("document_nr", "")
        montant = offre.get("total", 0)

        log(f"Titre: {titre}", "success")
        log(f"Document: {document_nr}", "info")
        log(f"Montant: {montant} CHF", "info")
        update_progress(10)

        # Étape 2: Parser le titre
        update_progress(12, "Analyse du titre...")
        infos = parse_titre_offre(titre)

        if not infos:
            log("ERREUR: Impossible de parser le titre", "error")
            log("Format attendu: 'Type - Rue n°, NPA, Localité'", "warning")
            workflow_status = "error"
            return

        rue = infos["rue"]
        npa = infos["npa"]
        localite = infos["localite"]
        type_projet = infos["type"]

        log(f"Type: {type_projet}", "info")
        log(f"Adresse: {rue}, {npa} {localite}", "success")
        update_progress(15)

        # Étape 3: Vérifier si le dossier existe déjà
        update_progress(18, "Vérification dossier existant...")
        dossier_existant = verifier_dossier_existe(rue, localite)

        if dossier_existant:
            log(f"ATTENTION: Dossier existant trouvé!", "warning")
            log(f"  {dossier_existant.name}", "warning")
            log("Workflow annulé - Le dossier existe déjà", "error")
            dossier_cree = dossier_existant
            workflow_status = "error"
            return

        log("Aucun dossier existant trouvé", "success")
        update_progress(25)

        # Étape 4: Vérifier si la page Notion existe déjà
        update_progress(28, "Vérification page Notion...")
        page_existante = verifier_page_notion_existe(rue, localite)

        if page_existante:
            log(f"ATTENTION: Page Notion existante trouvée!", "warning")
            log("Workflow annulé - La page Notion existe déjà", "error")
            workflow_status = "error"
            return

        log("Aucune page Notion existante trouvée", "success")
        update_progress(35)

        # Étape 5: Créer la structure de dossiers
        update_progress(38, "Création des dossiers...")
        dossier_projet = creer_structure_dossiers(rue, localite)
        dossier_cree = dossier_projet
        log(f"Dossier créé: {dossier_projet.name}", "success")
        update_progress(50)

        # Étape 6: Copier les templates
        update_progress(52, "Copie des templates...")
        copier_templates(dossier_projet, rue, localite)
        update_progress(65)

        # Étape 7: Télécharger le PDF (demander confirmation)
        global pdf_confirm_pending, pdf_confirm_result
        update_progress(67, "En attente de confirmation PDF...")
        pdf_confirm_event.clear()
        pdf_confirm_pending = True
        pdf_confirm_event.wait()

        if pdf_confirm_result:
            log("Téléchargement du PDF de l'offre...", "info")
            try:
                pdf_base64 = get_offre_pdf(numero_offre)
                if pdf_base64:
                    pdf_bytes = base64.b64decode(pdf_base64)
                    pdf_filename = re.sub(r'^OF', 'of', document_nr)
                    pdf_path = dossier_projet / "1. Admin" / "11. Offre" / f"{pdf_filename}.pdf"
                    pdf_path.write_bytes(pdf_bytes)
                    log(f"PDF sauvegardé: {pdf_filename}.pdf", "success")
                else:
                    log("Aucun PDF retourné par l'API", "warning")
            except Exception as e:
                log(f"Erreur PDF: {e}", "warning")
        else:
            log("Téléchargement PDF ignoré (choix utilisateur)", "info")
        update_progress(80)

        # Étape 8: Coordonnées geo.admin.ch (info seulement)
        update_progress(82, "Recherche géographique...")
        x, y = get_coordonnees(rue, npa, localite)

        if x and y:
            log(f"Coordonnées LV95: E={x}, N={y}", "success")

            # Récupérer données RegBL (info seulement, pas de rapport)
            regbl_data = get_regbl(x, y)
            if regbl_data:
                egid_trouve = regbl_data.get('egid')
                log(f"EGID: {egid_trouve}", "info")
                log(f"Année construction: {regbl_data.get('gbauj', 'N/A')}", "info")
        else:
            log("Coordonnées non trouvées", "warning")
        update_progress(90)

        # Étape 9: Page Notion
        update_progress(92, "Création page Notion...")
        if NOTION_TOKEN and NOTION_DATABASE_ID:
            result = creer_page_notion(rue, localite, montant, type_projet)
            if result:
                log("Page Notion créée", "success")
            else:
                log("Erreur Notion", "warning")
        update_progress(100)

        # Terminé
        log("=" * 40, "header")
        log("WORKFLOW TERMINÉ AVEC SUCCÈS", "success")
        log(f"Dossier: {dossier_projet}", "success")
        log("=" * 40, "header")

        workflow_status = "completed"

    except requests.exceptions.HTTPError as e:
        log(f"ERREUR API: {e}", "error")
        workflow_status = "error"
    except Exception as e:
        log(f"ERREUR: {e}", "error")
        workflow_status = "error"


# ============================================
# FONCTIONS BEXIO
# ============================================

def get_offre(numero_offre):
    url = f"https://api.bexio.com/2.0/kb_offer/{numero_offre}"
    headers = {
        "Authorization": f"Bearer {BEXIO_TOKEN}",
        "Accept": "application/json"
    }
    response = requests.get(url, headers=headers)
    response.raise_for_status()
    return response.json()


def get_offre_pdf(numero_offre):
    url = f"https://api.bexio.com/2.0/kb_offer/{numero_offre}/pdf"
    headers = {
        "Authorization": f"Bearer {BEXIO_TOKEN}",
        "Accept": "application/json"
    }
    response = requests.get(url, headers=headers)
    response.raise_for_status()
    return response.json().get("content", "")


# ============================================
# PARSING
# ============================================

def parse_titre_offre(titre):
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
# DOSSIERS
# ============================================

def creer_structure_dossiers(rue, localite):
    date_prefix = datetime.now().strftime("%Y%m")
    rue_clean = re.sub(r'[<>:"/\\|?*]', '_', rue)
    localite_clean = re.sub(r'[<>:"/\\|?*]', '_', localite)
    nom_dossier = f"{date_prefix}_{rue_clean}_{localite_clean}"

    dossier_principal = DOSSIERS_ACTIFS / nom_dossier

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
        log(f"  {sous_dossier}", "info")

    return dossier_principal


def copier_templates(dossier_projet, rue, localite):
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
            log(f"  {template} -> {nouveau_nom}", "success")
        else:
            log(f"  Template non trouvé: {template}", "warning")


# ============================================
# GEO.ADMIN.CH
# ============================================

def get_coordonnees(rue, npa, localite):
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
            x_lv95 = result.get("y", 0) + 2000000
            y_lv95 = result.get("x", 0) + 1000000
            return x_lv95, y_lv95
    except Exception as e:
        log(f"Erreur coordonnées: {e}", "warning")

    return None, None


def get_regbl(x_lv95, y_lv95):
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
        log(f"Erreur RegBL: {e}", "warning")

    return {}


# ============================================
# NOTION
# ============================================

def creer_page_notion(rue, localite, montant_offre, type_projet="CECB"):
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
        if response.status_code in [200, 201]:
            return response.json()
        else:
            log(f"Notion API: {response.status_code} - {response.text[:200]}", "warning")
    except Exception as e:
        log(f"Erreur Notion: {e}", "warning")

    return None


# ============================================
# POINT D'ENTRÉE
# ============================================

if __name__ == "__main__":
    # Ouvrir le navigateur automatiquement
    def open_browser():
        webbrowser.open('http://127.0.0.1:5000')

    threading.Timer(1.0, open_browser).start()

    print("=" * 50)
    print("  Offre Bexio acceptée - Êta Consult Sàrl")
    print("  http://127.0.0.1:5000")
    print("=" * 50)

    app.run(debug=False, port=5000)
