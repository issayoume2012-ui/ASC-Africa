# -*- coding: utf-8 -*-
"""Portail public et outil de gestion du Daaras Mounawiroul Bounya.

Lancement : streamlit run mounawiroul_bounya.py
Stockage : schéma PostgreSQL dédié mounawiroul_bounya dans la base Supabase configurée.
Les anciennes tables ASC AFRICA ne sont ni lues, ni modifiées, ni migrées.
"""
from datetime import date, datetime
from pathlib import Path
import hashlib
import html
import os
import secrets

import pandas as pd
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
DAARAS = "Mounawiroul Bounya"
CURRENCY = "FCFA"
DB_SCHEMA = "mounawiroul_bounya"

st.set_page_config(page_title=f"{DAARAS} | Daaras mouride", page_icon="📖", layout="wide")

st.markdown("""
<style>
:root{--navy:#102c4c;--green:#14634b;--gold:#c9962e;--cream:#faf8f1;--line:#e6e1d5}
.stApp{background:linear-gradient(180deg,#fff 0%,#faf8f1 100%);color:#172033}
[data-testid="stHeader"],#MainMenu,footer{visibility:hidden}
.block-container{max-width:1500px;padding-top:1.2rem;padding-bottom:2rem}
.hero{padding:clamp(25px,4vw,52px);border-radius:26px;color:white;background:radial-gradient(circle at 88% 8%,#49856c 0,transparent 30%),linear-gradient(125deg,#0a2039,#155a46 70%,#97712d);box-shadow:0 16px 42px #102c4c20;margin-bottom:22px;border-bottom:4px solid #d7ac51}
.hero .kicker{letter-spacing:.16em;text-transform:uppercase;color:#f2d894;font-weight:800;font-size:.78rem}
.hero h1{font-size:clamp(2.1rem,5vw,4.6rem);line-height:1.05;margin:.5rem 0;font-weight:900}
.hero p{max-width:900px;font-size:clamp(1rem,1.5vw,1.25rem);line-height:1.65;color:#eef6f0}
.card{padding:20px;border-radius:18px;border:1px solid var(--line);background:#fff;box-shadow:0 8px 22px #102c4c0a;height:100%}
.verse{padding:20px 22px;border-left:5px solid var(--gold);border-radius:14px;background:#fffdf6;line-height:1.8;margin:12px 0}
.section-title{font-size:1.55rem;color:var(--navy);font-weight:850;margin:1.2rem 0 .7rem}
.pill{display:inline-block;border-radius:99px;background:#eaf3ec;color:#185b44;padding:5px 11px;font-size:.8rem;font-weight:750}
.stButton>button,.stDownloadButton>button{border-radius:11px;font-weight:750;min-height:42px}
[data-testid="stForm"]{padding:16px;border:1px solid var(--line);border-radius:16px;background:#fff}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:12px}
@media(max-width:700px){.block-container{padding-left:12px;padding-right:12px}.hero{padding:22px 18px;border-radius:18px}.card{padding:15px}}
</style>
""", unsafe_allow_html=True)

def _cfg(section):
    try:
        return st.secrets.get(section, {})
    except Exception:
        return {}

DB_CFG = _cfg("database")
APP_CFG = _cfg("app")

def _pool_config():
    def setting(key, env, default=None):
        return DB_CFG.get(key, os.getenv(env, default))
    host = setting("host", "SUPABASE_DB_HOST")
    user = setting("user", "SUPABASE_DB_USER")
    password = setting("password", "SUPABASE_DB_PASSWORD")
    if not all((host, user, password)):
        raise RuntimeError("Base Supabase non configurée. Ajoutez les paramètres [database] dans .streamlit/secrets.toml ou les variables SUPABASE_DB_HOST, SUPABASE_DB_USER et SUPABASE_DB_PASSWORD.")
    return dict(host=host, port=int(setting("port", "SUPABASE_DB_PORT", "5432")),
                dbname=setting("database", "SUPABASE_DB_NAME", "postgres"), user=user,
                password=password, sslmode="require", connect_timeout=10,
                application_name="Mounawiroul-Bounya-Daaras")

@st.cache_resource(show_spinner=False)
def pool():
    cfg = _pool_config()
    bootstrap = psycopg2.connect(**cfg)
    try:
        bootstrap.autocommit = True
        with bootstrap.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(DB_SCHEMA)))
    finally:
        bootstrap.close()
    return ThreadedConnectionPool(1, 8, **cfg)

def db_query(statement, params=(), one=False):
    conn = pool().getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SET LOCAL search_path TO mounawiroul_bounya")
            cur.execute(statement.replace("?", "%s"), tuple(params or ()))
            rows = cur.fetchall() if cur.description else []
        conn.commit()
        return (dict(rows[0]) if rows else None) if one else [dict(r) for r in rows]
    except Exception:
        conn.rollback()
        raise
    finally:
        pool().putconn(conn)

def db_exec(statement, params=()):
    conn = pool().getconn()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL search_path TO mounawiroul_bounya")
            cur.execute(statement.replace("?", "%s"), tuple(params or ()))
            result = cur.fetchone()[0] if cur.description else cur.rowcount
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        pool().putconn(conn)

SCHEMA = """
CREATE TABLE IF NOT EXISTS daara_admins(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, username TEXT UNIQUE NOT NULL,
 full_name TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'admin',
 active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daara_students(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, student_code TEXT UNIQUE NOT NULL,
 full_name TEXT NOT NULL, sex TEXT DEFAULT '', birth_date TEXT DEFAULT '', guardian_name TEXT DEFAULT '',
 guardian_phone TEXT DEFAULT '', village TEXT DEFAULT '', class_group TEXT DEFAULT 'Débutant',
 program TEXT DEFAULT 'Apprentissage du Coran', residence TEXT DEFAULT 'Externe',
 monthly_fee DOUBLE PRECISION DEFAULT 0, enrollment_date TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'À valider', notes TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daara_teachers(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, full_name TEXT NOT NULL,
 phone TEXT DEFAULT '', teaching_area TEXT DEFAULT 'Coran', monthly_salary DOUBLE PRECISION DEFAULT 0,
 start_date TEXT DEFAULT '', active INTEGER NOT NULL DEFAULT 1, notes TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daara_transactions(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, receipt_no TEXT UNIQUE NOT NULL,
 tx_date TEXT NOT NULL, direction TEXT NOT NULL CHECK(direction IN ('Recette','Dépense')),
 category TEXT NOT NULL, label TEXT NOT NULL, amount DOUBLE PRECISION NOT NULL CHECK(amount>0),
 method TEXT DEFAULT 'Espèces', counterparty TEXT DEFAULT '', phone TEXT DEFAULT '',
 student_id BIGINT REFERENCES daara_students(id) ON DELETE SET NULL,
 teacher_id BIGINT REFERENCES daara_teachers(id) ON DELETE SET NULL,
 period TEXT DEFAULT '', restricted_fund INTEGER NOT NULL DEFAULT 0, reference TEXT DEFAULT '',
 note TEXT DEFAULT '', created_by TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daara_attendance(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
 student_id BIGINT NOT NULL REFERENCES daara_students(id) ON DELETE CASCADE,
 class_date TEXT NOT NULL, attendance_status TEXT NOT NULL, lesson_note TEXT DEFAULT '',
 recorded_by TEXT DEFAULT '', UNIQUE(student_id,class_date));
CREATE TABLE IF NOT EXISTS daara_progress(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
 student_id BIGINT NOT NULL REFERENCES daara_students(id) ON DELETE CASCADE,
 recorded_at TEXT NOT NULL, surah TEXT NOT NULL, verse_from INTEGER DEFAULT 1,
 verse_to INTEGER DEFAULT 1, progress_status TEXT DEFAULT 'Nouvelle mémorisation',
 teacher_id BIGINT REFERENCES daara_teachers(id) ON DELETE SET NULL, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS daara_budgets(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, fiscal_year INTEGER NOT NULL,
 category TEXT NOT NULL, planned_amount DOUBLE PRECISION NOT NULL CHECK(planned_amount>=0),
 UNIQUE(fiscal_year,category));
CREATE TABLE IF NOT EXISTS daara_events(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, title TEXT NOT NULL,
 event_date TEXT NOT NULL, location TEXT DEFAULT '', description TEXT DEFAULT '',
 public INTEGER NOT NULL DEFAULT 1, created_by TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daara_announcements(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, title TEXT NOT NULL,
 body TEXT NOT NULL, publish_date TEXT NOT NULL, public INTEGER NOT NULL DEFAULT 1,
 created_by TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS daara_audit(
 id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, created_at TEXT NOT NULL,
 actor TEXT NOT NULL, action TEXT NOT NULL, entity TEXT DEFAULT '', entity_id BIGINT, details TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS daara_idx_students_name ON daara_students(full_name);
CREATE INDEX IF NOT EXISTS daara_idx_tx_date ON daara_transactions(tx_date);
CREATE INDEX IF NOT EXISTS daara_idx_attendance_date ON daara_attendance(class_date);
"""

@st.cache_resource(show_spinner=False)
def init_db():
    db_exec(SCHEMA)
    # Premier compte créé uniquement si des identifiants ont été explicitement configurés.
    first_user = str(APP_CFG.get("initial_admin_username", os.getenv("DAARA_ADMIN_USER", ""))).strip()
    first_pass = str(APP_CFG.get("initial_admin_password", os.getenv("DAARA_ADMIN_PASSWORD", "")))
    if first_user and first_pass and not db_query("SELECT id FROM daara_admins LIMIT 1", one=True):
        db_exec("INSERT INTO daara_admins(username,full_name,password_hash,role,active,created_at) VALUES(?,?,?,?,1,?)",
                (first_user, "Administrateur du daaras", password_hash(first_pass), "admin", datetime.now().isoformat(timespec="seconds")))

def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 240_000).hex()
    return f"{salt}${digest}"

def password_ok(password, stored):
    try:
        salt, digest = stored.split("$", 1)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), 240_000).hex()
        return secrets.compare_digest(candidate, digest)
    except Exception:
        return False

def audit(action, entity="", entity_id=None, details=""):
    db_exec("INSERT INTO daara_audit(created_at,actor,action,entity,entity_id,details) VALUES(?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), st.session_state.get("actor", "Public"), action, entity, entity_id, str(details)[:1500]))

def money(value):
    try:
        return f"{float(value or 0):,.0f}".replace(",", " ") + " FCFA"
    except Exception:
        return "0 FCFA"

def receipt_no(prefix="MB"):
    return f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2).upper()}"

def table(rows, rename=None):
    df = pd.DataFrame(rows)
    if rename and not df.empty:
        df = df.rename(columns=rename)
    st.dataframe(df, use_container_width=True, hide_index=True)

def hero():
    st.markdown(f"""<section class="hero"><div class="kicker">Daaras mouride · Sénégal</div>
    <h1>{DAARAS}</h1><p>Apprendre le Coran, cultiver le savoir et servir avec discipline, adab et solidarité.</p></section>""", unsafe_allow_html=True)

QURAN_ITEMS = [
    ("Coran 96:1–5 · Sourate Al-‘Alaq", "« Lis, au nom de ton Seigneur qui a créé. » (96:1)",
     "Ces premiers versets placent la lecture et l’enseignement au cœur de la transmission du savoir. Traduction française à rapprocher de l’édition choisie par le Daaras.",
     "https://quran.com/fr/96/1"),
    ("Coran 58:11 · Sourate Al-Mujâdilah", "Le verset rappelle qu’Allah élève en degrés les croyants et ceux qui ont reçu le savoir.",
     "Paraphrase explicative, non citation littérale.", "https://quran.com/fr/58/11"),
    ("Coran 2:282 · Sourate Al-Baqara", "Ce long verset recommande de consigner les dettes et les engagements financiers avec équité.",
     "Repère utile pour la tenue transparente des recettes, dépenses, dons et justificatifs du Daaras.", "https://quran.com/fr/2/282"),
]
HADITHS = [
    ("« Le meilleur d’entre vous est celui qui apprend et enseigne le Coran. »",
     "Parole du Prophète Muhammad ﷺ, rapportée par al-Bukhari (Sahih al-Bukhari, 5027 ; Riyad as-Salihin, 993).",
     "https://sunnah.com/riyadussalihin:993"),
    ("« Les actes ne valent que par les intentions. »",
     "Parole du Prophète Muhammad ﷺ, rapportée par al-Bukhari (1) et Muslim (1907). Traduction française concise.",
     "https://sunnah.com/bukhari:1"),
]
TOUBA_TEXT = ("« L’abandon à Dieu n’exclut nullement le travail pour gagner le pain. »",
              "Enseignement attribué à Cheikh Ahmadou Bamba dans Masâlik al-Jinân, vers 1037, sur l’effort et la confiance en Dieu. La traduction varie selon les éditions ; à vérifier avec l’édition validée par le Daaras.",
              "https://khadimrassoul.net/netali11-le-culte-du-travail-selon-cheikh-ahmadou-bamba/")

def teachings_page():
    st.markdown('<div class="section-title">📚 Coran, hadiths et enseignements mourides</div>', unsafe_allow_html=True)
    st.info("Pour éviter toute confusion : un hadith rapporte une parole ou un acte du Prophète Muhammad ﷺ. Les textes de Serigne Touba sont présentés séparément comme ses écrits et enseignements.")
    st.subheader("Versets du Coran")
    for title, quote, note, url in QURAN_ITEMS:
        st.markdown(f"<div class='verse'><span class='pill'>Verset</span><h3>{html.escape(title)}</h3><p><b>{html.escape(quote)}</b></p><p>{html.escape(note)}</p><a href='{url}' target='_blank'>Lire la référence</a></div>", unsafe_allow_html=True)
    st.subheader("Hadiths du Prophète ﷺ")
    for quote, source, url in HADITHS:
        st.markdown(f"<div class='verse'><span class='pill'>Hadith prophétique</span><p><b>{html.escape(quote)}</b></p><p>{html.escape(source)}</p><a href='{url}' target='_blank'>Vérifier la référence</a></div>", unsafe_allow_html=True)
    quote, source, url = TOUBA_TEXT
    st.subheader("Écrits et enseignements de Serigne Touba")
    st.markdown(f"<div class='verse'><span class='pill'>Masâlik al-Jinân · v. 1037</span><p><b>{html.escape(quote)}</b></p><p>{html.escape(source)}</p><a href='{url}' target='_blank'>Consulter la référence</a></div>", unsafe_allow_html=True)
    st.caption("Les références et traductions peuvent être revues dans le code par le responsable pédagogique. Les extraits ne remplacent pas l’étude auprès des maîtres du Daaras.")

def public_page():
    hero()
    options = ["Accueil", "Présentation du Daaras", "Enseignements", "Activités", "Actualités", "Inscription", "Contact", "Espace de gestion"]
    page = st.selectbox("Menu", options, label_visibility="collapsed", key="public_menu")
    if page == "Accueil":
        a, b, c = st.columns(3)
        for col, title, text in [(a,"📖 Apprentissage","Récitation, lecture, mémorisation et révision du Coran."),
                                 (b,"🧑🏾‍🏫 Encadrement","Suivi pédagogique des élèves par groupe et par maître."),
                                 (c,"🤲🏾 Solidarité","Gestion claire des contributions, dons et besoins du Daaras.")]:
            with col: st.markdown(f"<div class='card'><h3>{title}</h3><p>{text}</p></div>", unsafe_allow_html=True)
        st.markdown('<div class="section-title">Repère du jour</div>', unsafe_allow_html=True)
        q, source, url = TOUBA_TEXT
        st.markdown(f"<div class='verse'><b>{html.escape(q)}</b><p>{html.escape(source)}</p><a href='{url}' target='_blank'>Voir la source</a></div>", unsafe_allow_html=True)
        latest = db_query("SELECT title,body,publish_date FROM daara_announcements WHERE public=1 ORDER BY publish_date DESC,id DESC LIMIT 4")
        if latest:
            st.markdown('<div class="section-title">Informations récentes</div>', unsafe_allow_html=True)
            for item in latest:
                st.markdown(f"<div class='card'><span class='pill'>{html.escape(item['publish_date'])}</span><h3>{html.escape(item['title'])}</h3><p>{html.escape(item['body'])}</p></div>", unsafe_allow_html=True)
    elif page == "Présentation du Daaras":
        st.markdown('<div class="section-title">Une école coranique dans la voie mouride</div>', unsafe_allow_html=True)
        st.write("Mounawiroul Bounya est un Daaras consacré à l’apprentissage du Coran et à la formation des élèves dans le respect, la discipline, l’entraide, le travail et le service.")
        st.markdown("""
        <div class="card"><h3>Nos domaines de suivi</h3>
        <ul><li>Lecture et récitation du Coran</li><li>Mémorisation et révision des sourates</li>
        <li>Éducation religieuse et bon comportement (adab)</li><li>Assiduité et accompagnement individualisé</li>
        <li>Accueil, repas, hygiène et besoins des élèves, selon les moyens disponibles</li></ul></div>
        """, unsafe_allow_html=True)
        st.caption("Les modalités d’accueil, les niveaux, les horaires et les coordonnées restent à compléter par la direction avant publication.")
    elif page == "Enseignements": teachings_page()
    elif page == "Activités":
        st.markdown('<div class="section-title">📅 Calendrier du Daaras</div>', unsafe_allow_html=True)
        events = db_query("SELECT title,event_date,location,description FROM daara_events WHERE public=1 AND event_date>=? ORDER BY event_date LIMIT 40", (date.today().isoformat(),))
        if not events: st.info("Aucune activité publique n’est annoncée pour le moment.")
        for e in events:
            st.markdown(f"<div class='card'><span class='pill'>{html.escape(e['event_date'])}</span><h3>{html.escape(e['title'])}</h3><p>{html.escape(e['location'] or '')}</p><p>{html.escape(e['description'] or '')}</p></div>", unsafe_allow_html=True)
    elif page == "Actualités":
        st.markdown('<div class="section-title">📣 Informations du Daaras</div>', unsafe_allow_html=True)
        news = db_query("SELECT title,body,publish_date FROM daara_announcements WHERE public=1 ORDER BY publish_date DESC,id DESC LIMIT 50")
        if not news: st.info("Les annonces validées par l’administration apparaîtront ici.")
        for n in news: st.markdown(f"<div class='card'><span class='pill'>{html.escape(n['publish_date'])}</span><h3>{html.escape(n['title'])}</h3><p>{html.escape(n['body'])}</p></div>", unsafe_allow_html=True)
    elif page == "Inscription":
        st.markdown('<div class="section-title">📝 Demande d’inscription</div>', unsafe_allow_html=True)
        st.caption("Les informations sont transmises à l’administration et ne sont pas affichées publiquement.")
        with st.form("public_student_application"):
            name=st.text_input("Nom complet de l’élève *")
            sex=st.selectbox("Sexe",["À préciser","Garçon","Fille"])
            birth=st.date_input("Date de naissance",value=None,min_value=date(1900,1,1),max_value=date.today())
            guardian=st.text_input("Parent ou responsable légal *")
            phone=st.text_input("Téléphone du responsable *")
            village=st.text_input("Village / quartier")
            boarding=st.selectbox("Régime souhaité",["Externe","Interne","À discuter"])
            sent=st.form_submit_button("Envoyer la demande",type="primary",use_container_width=True)
        if sent:
            if not name.strip() or not guardian.strip() or not phone.strip(): st.error("Indiquez le nom de l’élève et les coordonnées du responsable.")
            else:
                code=receipt_no("ELV")
                db_exec("INSERT INTO daara_students(student_code,full_name,sex,birth_date,guardian_name,guardian_phone,village,class_group,program,residence,monthly_fee,enrollment_date,status,notes,created_at) VALUES(?,?,?,?,?,?,?,'À évaluer','Apprentissage du Coran',?,0,?,'À valider','Demande publique',?)",
                        (code,name.strip(),"" if sex=="À préciser" else sex,birth.isoformat() if birth else "",guardian.strip(),phone.strip(),village.strip(),boarding,date.today().isoformat(),datetime.now().isoformat(timespec="seconds")))
                audit("Demande d’inscription reçue","élève",None,code)
                st.success("Votre demande a été transmise à l’administration du Daaras.")
    elif page == "Contact":
        st.markdown('<div class="section-title">📍 Contacter le Daaras</div>', unsafe_allow_html=True)
        st.info("Ajoutez ici l’adresse, le téléphone officiel, l’e-mail et les horaires d’accueil du Daaras avant de publier le site.")
        st.markdown("**Nom :** Mounawiroul Bounya  \n**Lieu :** à compléter par la direction")
    else:
        login_page()

def login_page():
    st.markdown('<div class="section-title">🔐 Espace de gestion</div>', unsafe_allow_html=True)
    try:
        count = int(db_query("SELECT COUNT(*) AS n FROM daara_admins", one=True)["n"])
    except Exception as exc:
        st.error(f"Connexion à la base impossible : {exc}")
        st.info("Configurez d’abord la connexion Supabase dans .streamlit/secrets.toml. Le script inclut un exemple de structure dans le guide livré avec lui.")
        return
    if count == 0:
        st.warning("Aucun compte d’administration n’est encore initialisé. Configurez initial_admin_username et initial_admin_password dans la section [app] des secrets Streamlit, puis redémarrez l’application.")
        return
    with st.form("daara_login"):
        username=st.text_input("Identifiant")
        password=st.text_input("Mot de passe",type="password")
        submitted=st.form_submit_button("Se connecter",type="primary",use_container_width=True)
    if submitted:
        account=db_query("SELECT * FROM daara_admins WHERE username=? AND active=1",(username.strip(),),one=True)
        if account and password_ok(password,account["password_hash"]):
            st.session_state.update(authenticated=True,actor=account["full_name"],actor_username=account["username"],actor_role=account["role"])
            audit("Connexion","administration",account["id"])
            st.rerun()
        st.error("Identifiant ou mot de passe incorrect.")

def dashboard_page():
    year=date.today().year
    totals=db_query("SELECT COALESCE(SUM(CASE WHEN direction='Recette' THEN amount ELSE 0 END),0) AS income, COALESCE(SUM(CASE WHEN direction='Dépense' THEN amount ELSE 0 END),0) AS expense FROM daara_transactions WHERE LEFT(tx_date,4)=?",(str(year),),one=True)
    students=db_query("SELECT COUNT(*) AS n FROM daara_students WHERE status='Inscrit'",one=True)["n"]
    teachers=db_query("SELECT COUNT(*) AS n FROM daara_teachers WHERE active=1",one=True)["n"]
    cols=st.columns(4)
    for col,label,value in zip(cols,["Élèves inscrits",f"Recettes {year}",f"Dépenses {year}","Maîtres actifs"],[f"{students}",money(totals["income"]),money(totals["expense"]),str(teachers)]): col.metric(label,value)
    st.markdown('<div class="section-title">Situation de caisse</div>',unsafe_allow_html=True)
    st.metric("Solde net enregistré cette année",money(float(totals["income"])-float(totals["expense"])))
    rows=db_query("SELECT tx_date,direction,category,label,amount,method,counterparty,period FROM daara_transactions ORDER BY tx_date DESC,id DESC LIMIT 12")
    st.subheader("Dernières opérations")
    table(rows,{"tx_date":"Date","direction":"Sens","category":"Catégorie","label":"Objet","amount":"Montant FCFA","method":"Mode","counterparty":"Tiers","period":"Période"})
    expense_rows=db_query("SELECT category,SUM(amount) AS total FROM daara_transactions WHERE direction='Dépense' AND LEFT(tx_date,4)=? GROUP BY category ORDER BY total DESC",(str(year),))
    if expense_rows:
        st.subheader("Dépenses par poste")
        df=pd.DataFrame(expense_rows).set_index("category")
        st.bar_chart(df["total"])

def students_page(read_only=False, finance_mode=False):
    st.markdown('<div class="section-title">👧🏾👦🏾 Registre des élèves</div>',unsafe_allow_html=True)
    if finance_mode:
        rows=db_query("SELECT id,student_code,full_name,class_group,monthly_fee,status FROM daara_students ORDER BY full_name")
        tabs=st.tabs(["Fiches élèves"])
    else:
        rows=db_query("SELECT id,student_code,full_name,sex,birth_date,guardian_name,guardian_phone,village,class_group,program,residence,monthly_fee,enrollment_date,status,notes FROM daara_students ORDER BY full_name")
        tabs=st.tabs(["Fiches élèves","Ajouter un élève","Suivi des présences et du Coran"] if not read_only else ["Fiches élèves","Suivi des présences et du Coran"])
    with tabs[0]:
        if rows:
            search=st.text_input("Rechercher un élève",key="student_search")
            df=pd.DataFrame(rows)
            if search.strip(): df=df[df.full_name.str.contains(search.strip(),case=False,na=False)]
            table(df.to_dict("records"),{"student_code":"Matricule","full_name":"Élève","sex":"Sexe","birth_date":"Naissance","guardian_name":"Responsable","guardian_phone":"Téléphone responsable","village":"Adresse","class_group":"Groupe","program":"Parcours","residence":"Régime","monthly_fee":"Contribution mensuelle FCFA","enrollment_date":"Inscription","status":"Statut","notes":"Notes internes"})
            st.download_button("Exporter le registre CSV",df.to_csv(index=False).encode("utf-8-sig"),"registre_eleves_mounawiroul_bounya.csv","text/csv")
            if not read_only:
                selected=st.selectbox("Modifier le statut d’un dossier",[r["id"] for r in rows],format_func=lambda i: next(f"{r['student_code']} — {r['full_name']} · {r['status']}" for r in rows if r["id"]==i))
                new_status=st.selectbox("Nouveau statut",["À valider","Inscrit","Suspendu","Sorti"],key="student_status_update")
                if st.button("Enregistrer le statut"):
                    db_exec("UPDATE daara_students SET status=? WHERE id=?",(new_status,selected)); audit("Modification statut élève","élève",selected,new_status); st.rerun()
        else: st.info("Aucun élève enregistré pour le moment.")
    offset=1
    if not read_only and not finance_mode:
        with tabs[offset]:
            with st.form("add_student"):
                name=st.text_input("Nom complet *")
                c1,c2=st.columns(2)
                sex=c1.selectbox("Sexe",["À préciser","Garçon","Fille"])
                birth=c2.date_input("Date de naissance",value=None,min_value=date(1900,1,1),max_value=date.today(),key="student_birth")
                guardian=st.text_input("Parent / responsable légal")
                phone=st.text_input("Téléphone du responsable")
                village=st.text_input("Village / quartier")
                c1,c2,c3=st.columns(3)
                group=c1.text_input("Groupe / niveau",value="Débutant")
                program=c2.selectbox("Parcours",["Apprentissage du Coran","Mémorisation","Lecture et tajwid","Révision","Autre"])
                residence=c3.selectbox("Régime",["Externe","Interne"])
                fee=st.number_input("Contribution mensuelle indicative (FCFA)",min_value=0,step=1000)
                notes=st.text_area("Notes internes (santé, accompagnement ou autre information utile)")
                save=st.form_submit_button("Enregistrer l’élève",type="primary",use_container_width=True)
            if save:
                if not name.strip(): st.error("Le nom complet est obligatoire.")
                else:
                    code=receipt_no("ELV")
                    sid=db_exec("INSERT INTO daara_students(student_code,full_name,sex,birth_date,guardian_name,guardian_phone,village,class_group,program,residence,monthly_fee,enrollment_date,status,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
                        (code,name.strip(),"" if sex=="À préciser" else sex,birth.isoformat() if birth else "",guardian.strip(),phone.strip(),village.strip(),group.strip(),program,residence,float(fee),date.today().isoformat(),"Inscrit",notes.strip(),datetime.now().isoformat(timespec="seconds")))
                    audit("Création élève","élève",sid,code); st.success(f"Fiche enregistrée. Matricule : {code}"); st.rerun()
        offset=2
    if not finance_mode:
      with tabs[offset]:
        active=[r for r in rows if r["status"]=="Inscrit"]
        if not active: st.info("Ajoutez ou validez des élèves avant d’enregistrer leur suivi.")
        else:
            labels={r["id"]:f"{r['student_code']} — {r['full_name']}" for r in active}
            st.subheader("Assiduité")
            with st.form("attendance_form"):
                sid=st.selectbox("Élève",list(labels),format_func=lambda i:labels[i],key="attendance_student")
                day=st.date_input("Date de séance",value=date.today())
                attendance=st.selectbox("Présence",["Présent","Absent justifié","Absent non justifié","Retard"])
                lesson=st.text_input("Note de séance")
                save_att=st.form_submit_button("Enregistrer la présence")
            if save_att:
                db_exec("INSERT INTO daara_attendance(student_id,class_date,attendance_status,lesson_note,recorded_by) VALUES(?,?,?,?,?) ON CONFLICT(student_id,class_date) DO UPDATE SET attendance_status=EXCLUDED.attendance_status,lesson_note=EXCLUDED.lesson_note,recorded_by=EXCLUDED.recorded_by",(sid,day.isoformat(),attendance,lesson,st.session_state.get("actor","")))
                audit("Présence élève","présence",sid,f"{day} · {attendance}"); st.success("Présence enregistrée.")
            st.subheader("Progression de mémorisation")
            teachers=db_query("SELECT id,full_name FROM daara_teachers WHERE active=1 ORDER BY full_name")
            teacher_labels={t["id"]:t["full_name"] for t in teachers}
            with st.form("progress_form"):
                pid=st.selectbox("Élève à suivre",list(labels),format_func=lambda i:labels[i],key="progress_student")
                surah=st.text_input("Sourate / passage étudié")
                c1,c2=st.columns(2); verse_from=c1.number_input("Verset de début",min_value=1,value=1); verse_to=c2.number_input("Verset de fin",min_value=1,value=1)
                state=st.selectbox("Étape",["Nouvelle mémorisation","En cours","Révision","Acquis à vérifier"])
                teacher_id=st.selectbox("Maître référent",[None]+list(teacher_labels),format_func=lambda i:"À préciser" if i is None else teacher_labels[i])
                note=st.text_input("Observation pédagogique")
                save_progress=st.form_submit_button("Enregistrer la progression")
            if save_progress:
                if not surah.strip() or verse_to<verse_from: st.error("Indiquez le passage et un intervalle de versets valide.")
                else:
                    db_exec("INSERT INTO daara_progress(student_id,recorded_at,surah,verse_from,verse_to,progress_status,teacher_id,note) VALUES(?,?,?,?,?,?,?,?)",(pid,date.today().isoformat(),surah.strip(),int(verse_from),int(verse_to),state,teacher_id,note.strip()))
                    audit("Progression Coran","élève",pid,f"{surah} {verse_from}-{verse_to}"); st.success("Progression enregistrée.")
            c1,c2=st.columns(2)
            with c1:
                st.markdown("**Dernières présences**")
                table(db_query("SELECT s.student_code,s.full_name,a.class_date,a.attendance_status,a.lesson_note FROM daara_attendance a JOIN daara_students s ON s.id=a.student_id ORDER BY a.class_date DESC,a.id DESC LIMIT 100"),{"student_code":"Matricule","full_name":"Élève","class_date":"Date","attendance_status":"Présence","lesson_note":"Note"})
            with c2:
                st.markdown("**Dernières progressions**")
                table(db_query("SELECT s.student_code,s.full_name,p.recorded_at,p.surah,p.verse_from,p.verse_to,p.progress_status FROM daara_progress p JOIN daara_students s ON s.id=p.student_id ORDER BY p.recorded_at DESC,p.id DESC LIMIT 100"),{"student_code":"Matricule","full_name":"Élève","recorded_at":"Date","surah":"Sourate","verse_from":"Début","verse_to":"Fin","progress_status":"Étape"})

def teachers_page():
    st.markdown('<div class="section-title">🧑🏾‍🏫 Maîtres et équipe du Daaras</div>',unsafe_allow_html=True)
    teachers=db_query("SELECT id,full_name,phone,teaching_area,monthly_salary,start_date,active,notes FROM daara_teachers ORDER BY full_name")
    if teachers: table(teachers,{"full_name":"Nom","phone":"Téléphone","teaching_area":"Enseignement","monthly_salary":"Rémunération mensuelle indicative FCFA","start_date":"Depuis","active":"Actif","notes":"Notes"})
    with st.form("teacher_form"):
        name=st.text_input("Nom complet *"); phone=st.text_input("Téléphone")
        area=st.selectbox("Fonction / enseignement",["Coran","Tajwid","Éducation religieuse","Encadrement","Administration","Autre"])
        salary=st.number_input("Rémunération mensuelle indicative (FCFA)",min_value=0,step=5000)
        notes=st.text_area("Notes")
        save=st.form_submit_button("Ajouter le maître",type="primary")
    if save:
        if not name.strip(): st.error("Le nom est obligatoire.")
        else:
            tid=db_exec("INSERT INTO daara_teachers(full_name,phone,teaching_area,monthly_salary,start_date,active,notes,created_at) VALUES(?,?,?,?,?,1,?,?) RETURNING id",(name.strip(),phone.strip(),area,float(salary),date.today().isoformat(),notes.strip(),datetime.now().isoformat(timespec="seconds")))
            audit("Ajout maître","maître",tid,name.strip()); st.success("Maître ajouté."); st.rerun()
    if teachers:
        teacher_id=st.selectbox("Modifier l’état d’un maître",[t["id"] for t in teachers],format_func=lambda i:next(t["full_name"] for t in teachers if t["id"]==i))
        active=st.selectbox("État",[1,0],format_func=lambda v:"Actif" if v else "Inactif")
        if st.button("Mettre à jour le statut du maître"):
            db_exec("UPDATE daara_teachers SET active=? WHERE id=?",(active,teacher_id)); audit("Statut maître","maître",teacher_id,str(active)); st.rerun()

def finance_page():
    st.markdown('<div class="section-title">💰 Finances et transparence</div>',unsafe_allow_html=True)
    t1,t2,t3=st.tabs(["Nouvelle opération","Journal et reçus","Budgets"])
    with t1:
        students=db_query("SELECT id,student_code,full_name FROM daara_students ORDER BY full_name")
        teachers=db_query("SELECT id,full_name FROM daara_teachers WHERE active=1 ORDER BY full_name")
        student_labels={s["id"]:f"{s['student_code']} — {s['full_name']}" for s in students}
        teacher_labels={t["id"]:t["full_name"] for t in teachers}
        with st.form("transaction_form"):
            direction=st.radio("Type d’opération",["Recette","Dépense"],horizontal=True)
            if direction=="Recette": cats=["Frais d’inscription","Contribution mensuelle","Repas / hébergement","Don libre","Don affecté","Autre recette"]
            else: cats=["Alimentation","Rémunération des maîtres","Hygiène et santé","Loyer / hébergement","Matériel pédagogique","Électricité / eau","Transport","Entretien","Administration","Autre dépense"]
            c1,c2=st.columns(2)
            category=c1.selectbox("Catégorie",cats)
            tx_date=c2.date_input("Date",value=date.today())
            label=st.text_input("Objet précis *")
            amount=st.number_input("Montant (FCFA) *",min_value=0,step=1000)
            c1,c2=st.columns(2)
            method=c1.selectbox("Mode de paiement",["Espèces","Wave","Orange Money","Virement bancaire","Chèque","Autre"])
            period=c2.text_input("Période concernée (facultatif)",placeholder="Ex. 2026-06")
            counterparty=st.text_input("Payeur / bénéficiaire")
            phone=st.text_input("Téléphone (facultatif)")
            student_id=st.selectbox("Élève concerné",[None]+list(student_labels),format_func=lambda i:"Aucun / non concerné" if i is None else student_labels[i]) if direction=="Recette" else None
            teacher_id=st.selectbox("Maître concerné",[None]+list(teacher_labels),format_func=lambda i:"Aucun / non concerné" if i is None else teacher_labels[i]) if direction=="Dépense" and category=="Rémunération des maîtres" else None
            restricted=st.checkbox("Fonds affecté à une dépense précise",value=(category=="Don affecté")) if direction=="Recette" else False
            reference=st.text_input("Référence du justificatif")
            note=st.text_area("Note / détail du justificatif")
            save=st.form_submit_button("Enregistrer l’opération",type="primary",use_container_width=True)
        if save:
            if not label.strip() or amount<=0: st.error("Indiquez un objet et un montant supérieur à zéro.")
            else:
                receipt=receipt_no("REC" if direction=="Recette" else "DEP")
                tid=db_exec("INSERT INTO daara_transactions(receipt_no,tx_date,direction,category,label,amount,method,counterparty,phone,student_id,teacher_id,period,restricted_fund,reference,note,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
                    (receipt,tx_date.isoformat(),direction,category,label.strip(),float(amount),method,counterparty.strip(),phone.strip(),student_id,teacher_id,period.strip(),int(bool(restricted)),reference.strip(),note.strip(),st.session_state.get("actor",""),datetime.now().isoformat(timespec="seconds")))
                audit("Opération financière","transaction",tid,f"{receipt} · {direction} · {amount} FCFA")
                st.success(f"Opération enregistrée. Référence : {receipt}"); st.rerun()
    with t2:
        start=st.date_input("Du",value=date(date.today().year,1,1),key="finance_start")
        end=st.date_input("Au",value=date.today(),key="finance_end")
        rows=db_query("SELECT receipt_no,tx_date,direction,category,label,amount,method,counterparty,phone,period,restricted_fund,reference,note FROM daara_transactions WHERE tx_date BETWEEN ? AND ? ORDER BY tx_date DESC,id DESC",(start.isoformat(),end.isoformat()))
        df=pd.DataFrame(rows)
        if not df.empty:
            inc=df.loc[df.direction=="Recette","amount"].sum(); out=df.loc[df.direction=="Dépense","amount"].sum()
            c1,c2,c3=st.columns(3); c1.metric("Recettes",money(inc)); c2.metric("Dépenses",money(out)); c3.metric("Solde",money(inc-out))
            table(rows,{"receipt_no":"Reçu","tx_date":"Date","direction":"Type","category":"Catégorie","label":"Objet","amount":"FCFA","method":"Mode","counterparty":"Tiers","period":"Période","restricted_fund":"Affecté","reference":"Justificatif","note":"Note"})
            st.download_button("Exporter le journal CSV",df.to_csv(index=False).encode("utf-8-sig"),"journal_financier_mounawiroul_bounya.csv","text/csv")
        else: st.info("Aucune opération sur cette période.")
        st.caption("Enregistrez les dons affectés séparément et conservez leurs justificatifs. Les fonds particuliers (zakat, waqf ou autre) doivent être suivis selon les consignes validées par la direction religieuse.")
    with t3:
        yr=st.number_input("Exercice",min_value=2020,max_value=2100,value=date.today().year,step=1)
        expenses=["Alimentation","Rémunération des maîtres","Hygiène et santé","Loyer / hébergement","Matériel pédagogique","Électricité / eau","Transport","Entretien","Administration","Autre dépense"]
        with st.form("budget_form"):
            category=st.selectbox("Poste budgétaire",expenses)
            planned=st.number_input("Budget annuel prévu (FCFA)",min_value=0,step=10000)
            save_budget=st.form_submit_button("Enregistrer le budget")
        if save_budget:
            db_exec("INSERT INTO daara_budgets(fiscal_year,category,planned_amount) VALUES(?,?,?) ON CONFLICT(fiscal_year,category) DO UPDATE SET planned_amount=EXCLUDED.planned_amount",(int(yr),category,float(planned)))
            audit("Mise à jour budget","budget",None,f"{yr} · {category} · {planned}"); st.success("Budget enregistré.")
        budget=db_query("SELECT b.category,b.planned_amount,COALESCE(SUM(t.amount),0) AS spent FROM daara_budgets b LEFT JOIN daara_transactions t ON t.category=b.category AND t.direction='Dépense' AND LEFT(t.tx_date,4)=CAST(b.fiscal_year AS TEXT) WHERE b.fiscal_year=? GROUP BY b.category,b.planned_amount ORDER BY b.category",(int(yr),))
        if budget:
            for row in budget: row["reste_fcfa"]=float(row["planned_amount"])-float(row["spent"])
            table(budget,{"category":"Poste","planned_amount":"Prévu FCFA","spent":"Dépensé FCFA","reste_fcfa":"Disponible FCFA"})
        else: st.info("Aucun budget enregistré pour cet exercice.")

def activities_page_admin():
    st.markdown('<div class="section-title">📅 Activités et annonces</div>',unsafe_allow_html=True)
    t1,t2=st.tabs(["Activités","Annonces publiques"])
    with t1:
        events=db_query("SELECT id,title,event_date,location,description,public FROM daara_events ORDER BY event_date DESC")
        if events: table(events,{"title":"Activité","event_date":"Date","location":"Lieu","description":"Description","public":"Visible au public"})
        with st.form("event_form"):
            title=st.text_input("Titre de l’activité *"); day=st.date_input("Date",value=date.today()); place=st.text_input("Lieu"); desc=st.text_area("Détails"); public=st.checkbox("Afficher sur le site public",True)
            save=st.form_submit_button("Ajouter au calendrier")
        if save:
            if not title.strip(): st.error("Donnez un titre à l’activité.")
            else:
                eid=db_exec("INSERT INTO daara_events(title,event_date,location,description,public,created_by,created_at) VALUES(?,?,?,?,?,?,?) RETURNING id",(title.strip(),day.isoformat(),place.strip(),desc.strip(),int(public),st.session_state.get("actor",""),datetime.now().isoformat(timespec="seconds")))
                audit("Ajout activité","activité",eid,title.strip()); st.success("Activité ajoutée."); st.rerun()
    with t2:
        announcements=db_query("SELECT id,title,publish_date,public FROM daara_announcements ORDER BY publish_date DESC")
        if announcements: table(announcements,{"title":"Titre","publish_date":"Date","public":"Visible"})
        with st.form("announcement_form"):
            title=st.text_input("Titre de l’annonce *"); body=st.text_area("Message *",height=130); day=st.date_input("Date de publication",value=date.today(),key="announce_date"); public=st.checkbox("Publier sur le site",True,key="announce_public")
            save=st.form_submit_button("Enregistrer l’annonce")
        if save:
            if not title.strip() or not body.strip(): st.error("Le titre et le message sont obligatoires.")
            else:
                nid=db_exec("INSERT INTO daara_announcements(title,body,publish_date,public,created_by,created_at) VALUES(?,?,?,?,?,?) RETURNING id",(title.strip(),body.strip(),day.isoformat(),int(public),st.session_state.get("actor",""),datetime.now().isoformat(timespec="seconds")))
                audit("Annonce créée","annonce",nid,title.strip()); st.success("Annonce enregistrée."); st.rerun()

def reports_page():
    st.markdown('<div class="section-title">📊 Rapports du Daaras</div>',unsafe_allow_html=True)
    year=st.number_input("Exercice",min_value=2020,max_value=2100,value=date.today().year,step=1)
    tx=db_query("SELECT tx_date,direction,category,label,amount,method,counterparty,period,restricted_fund,reference FROM daara_transactions WHERE LEFT(tx_date,4)=? ORDER BY tx_date",(str(int(year)),))
    df=pd.DataFrame(tx)
    if df.empty: st.info("Aucune opération pour cet exercice.")
    else:
        ins=df.loc[df.direction=="Recette","amount"].sum(); outs=df.loc[df.direction=="Dépense","amount"].sum()
        a,b,c=st.columns(3); a.metric("Recettes",money(ins)); b.metric("Dépenses",money(outs)); c.metric("Solde",money(ins-outs))
        st.dataframe(df,use_container_width=True,hide_index=True)
        st.download_button("Télécharger le rapport CSV",df.to_csv(index=False).encode("utf-8-sig"),f"rapport_daaras_{int(year)}.csv","text/csv")
    st.subheader("Effectif et assiduité")
    student_count=db_query("SELECT status,COUNT(*) AS n FROM daara_students GROUP BY status ORDER BY status")
    table(student_count,{"status":"Statut élève","n":"Nombre"})
    attendance=db_query("SELECT attendance_status,COUNT(*) AS n FROM daara_attendance WHERE LEFT(class_date,4)=? GROUP BY attendance_status",(str(int(year)),))
    table(attendance,{"attendance_status":"Présence","n":"Enregistrements"})

def settings_page():
    st.markdown('<div class="section-title">⚙️ Réglages et accès</div>',unsafe_allow_html=True)
    st.info("Les données des élèves et des familles sont confidentielles. N’accordez les accès qu’aux responsables concernés et faites des sauvegardes régulières de Supabase.")
    users=db_query("SELECT id,username,full_name,role,active,created_at FROM daara_admins ORDER BY username")
    table(users,{"username":"Identifiant","full_name":"Responsable","role":"Rôle","active":"Actif","created_at":"Créé le"})
    with st.form("new_user_form"):
        st.subheader("Créer un accès")
        uname=st.text_input("Identifiant"); fullname=st.text_input("Nom du responsable"); role=st.selectbox("Droits",["admin","finance","teacher","secretariat"],format_func=lambda x:{"admin":"Direction — accès complet","finance":"Trésorerie — finances et rapports","teacher":"Maître — élèves et suivi pédagogique","secretariat":"Secrétariat — élèves, activités et annonces"}[x]); password=st.text_input("Mot de passe temporaire",type="password")
        save=st.form_submit_button("Créer le compte")
    if save:
        if not uname.strip() or not fullname.strip() or len(password)<10: st.error("Renseignez l’identifiant, le nom et un mot de passe d’au moins 10 caractères.")
        elif db_query("SELECT id FROM daara_admins WHERE username=?",(uname.strip(),),one=True): st.error("Cet identifiant existe déjà.")
        else:
            uid=db_exec("INSERT INTO daara_admins(username,full_name,password_hash,role,active,created_at) VALUES(?,?,?,?,1,?) RETURNING id",(uname.strip(),fullname.strip(),password_hash(password),role,datetime.now().isoformat(timespec="seconds")))
            audit("Création accès","compte",uid,f"{uname} · {role}"); st.success("Compte créé."); st.rerun()
    st.subheader("Sauvegarde")
    st.caption("La base PostgreSQL est sauvegardée dans Supabase. Configurez ses sauvegardes, puis vérifiez la restauration. Les données sont stockées dans le schéma dédié mounawiroul_bounya et ne réutilisent pas les tables de l’ancien site.")

def admin_page():
    role=st.session_state.get("actor_role","teacher")
    st.markdown(f"<div class='hero'><div class='kicker'>Espace sécurisé</div><h1>Gestion du Daaras</h1><p>Connecté : {html.escape(st.session_state.get('actor',''))} · Rôle : {html.escape(role)}</p></div>",unsafe_allow_html=True)
    common=["Tableau de bord","Élèves","Activités et annonces","Enseignements"]
    if role=="admin": menu=common+["Maîtres","Finances","Rapports","Réglages"]
    elif role=="finance": menu=["Tableau de bord","Élèves","Finances","Rapports"]
    elif role=="secretariat": menu=["Tableau de bord","Élèves","Activités et annonces"]
    else: menu=["Élèves","Enseignements"]
    selected=st.selectbox("Service",menu,key="admin_menu")
    a,b=st.columns([5,1]); a.caption("Mounawiroul Bounya · Daaras mouride");
    if b.button("Déconnexion",use_container_width=True):
        audit("Déconnexion","administration"); st.session_state.clear(); st.rerun()
    st.divider()
    if selected=="Tableau de bord": dashboard_page()
    elif selected=="Élèves": students_page(read_only=(role in ("finance","teacher")),finance_mode=(role=="finance"))
    elif selected=="Maîtres": teachers_page()
    elif selected=="Finances": finance_page()
    elif selected=="Rapports": reports_page()
    elif selected=="Activités et annonces": activities_page_admin()
    elif selected=="Enseignements":
        teachings_page()
        if role=="admin": st.caption("Les références ci-dessus sont intégrées au site public. Toute nouvelle citation doit conserver sa source complète et être vérifiée par la direction pédagogique.")
    elif selected=="Réglages": settings_page()

def main():
    try:
        init_db()
    except Exception as exc:
        hero()
        st.error(f"Impossible de se connecter à la base Supabase : {exc}")
        st.markdown("Configurez une base PostgreSQL Supabase dans `.streamlit/secrets.toml`, puis relancez l’application. Le script n’importe pas les données du site ASC AFRICA.")
        return
    if st.session_state.get("authenticated"):
        admin_page()
    else:
        public_page()
    st.divider()
    st.caption(f"© {date.today().year} {DAARAS} · École coranique mouride · Gestion confidentielle des élèves et des finances")

if __name__ == "__main__":
    main()
