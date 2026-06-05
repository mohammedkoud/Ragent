"""
VitaChain — Interface Streamlit pour lacaisse.ma
Importe catalogue + clients, saisit le stock, génère l'analyse IA.

Lancement :
    streamlit run interface.py
"""

import sys, os
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import json
import pandas as pd
import streamlit as st
from datetime import datetime
from openai import OpenAI
from prompts_epicerie import SYSTEM_PROMPT_EPICERIE, USER_PROMPT_EPICERIE

# ─── Config page ───────────────────────────────────────────────
st.set_page_config(
    page_title="VitaChain — Analyse IA épicerie",
    page_icon="🏪",
    layout="wide",
)

# ─── CSS ───────────────────────────────────────────────────────
st.markdown("""
<style>
.metric-card {
    background: white; border-radius: 10px; padding: 16px;
    border-left: 5px solid #2ecc71; margin: 8px 0;
    box-shadow: 0 2px 6px rgba(0,0,0,.08);
}
.alerte-critique { border-left-color: #e74c3c !important; }
.alerte-eleve    { border-left-color: #e67e22 !important; }
.alerte-modere   { border-left-color: #f1c40f !important; }
</style>
""", unsafe_allow_html=True)


# ─── Helpers ───────────────────────────────────────────────────

def lire_csv_lacaisse(fichier) -> pd.DataFrame:
    """Lit un CSV lacaisse.ma (BOM UTF-8, séparateur virgule)."""
    content = fichier.read().decode("utf-8-sig")
    from io import StringIO
    return pd.read_csv(StringIO(content))


def nettoyer_catalogue(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ["Prix_de_revient", "Prix_de_vente"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    if "Prix_de_revient" in df.columns and "Prix_de_vente" in df.columns:
        df["Marge_DH"]  = df["Prix_de_vente"] - df["Prix_de_revient"]
        df["Marge_PCT"] = ((df["Marge_DH"] / df["Prix_de_vente"].replace(0, 1)) * 100).round(1)
    return df


def couleur_marge(pct: float) -> str:
    if pct >= 40: return "🟢"
    if pct >= 20: return "🟡"
    if pct >= 0:  return "🟠"
    return "🔴"


def appeler_ia(catalogue_records, clients_df, stock_dict, nom_epicerie):
    api_key = os.environ.get("OPENROUTER_API_KEY") or st.session_state.get("api_key", "")
    if not api_key:
        st.error("Clé OPENROUTER_API_KEY manquante. Entre-la dans le panneau gauche.")
        return None

    client = OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")

    nb_clients = len(clients_df) if clients_df is not None else 0
    nouveaux = 0
    if clients_df is not None and "Date_creation" in clients_df.columns:
        mois_actuel = datetime.now().strftime("%Y-%m")
        nouveaux = clients_df["Date_creation"].astype(str).str.startswith(mois_actuel).sum()

    stock_json = json.dumps(
        [{"designation": k, "stock_actuel": v} for k, v in stock_dict.items() if v is not None],
        ensure_ascii=False, indent=2
    )

    prompt = USER_PROMPT_EPICERIE.format(
        nom_epicerie=nom_epicerie,
        nb_produits=len(catalogue_records),
        date_analyse=datetime.now().isoformat(),
        catalogue_json=json.dumps(catalogue_records, ensure_ascii=False, indent=2),
        nb_clients=nb_clients,
        nouveaux_clients=int(nouveaux),
        stock_json=stock_json,
    )

    FREE_MODELS = [
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "nousresearch/hermes-3-llama-3.1-405b:free",
        "nvidia/nemotron-3-super-120b-a12b:free",
        "moonshotai/kimi-k2.6:free",
        "meta-llama/llama-3.3-70b-instruct:free",
    ]

    for model in FREE_MODELS:
        try:
            response = client.chat.completions.create(
                model=model,
                max_tokens=8192,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT_EPICERIE},
                    {"role": "user",   "content": prompt},
                ],
            )
            raw = response.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("```", 2)[1]
                if raw.startswith("json"):
                    raw = raw[4:]
                raw = raw.rsplit("```", 1)[0].strip()
            return json.loads(raw)
        except Exception as e:
            st.warning(f"Modèle {model} indisponible : {e}")
            continue

    st.error("Tous les modèles gratuits sont indisponibles. Réessaie dans 30 secondes.")
    return None


def afficher_rapport(rapport: dict) -> None:
    r = rapport.get("resume_executif", {})
    niveau = r.get("niveau_alerte", "BON")
    score  = r.get("score_sante_commerce", 0)
    couleur_niveau = {"CRITIQUE": "#e74c3c", "ELEVE": "#e67e22", "MODERE": "#f1c40f", "BON": "#2ecc71"}.get(niveau, "#95a5a6")

    # ─── Header résumé ───
    st.markdown(f"""
    <div class="metric-card {'alerte-critique' if niveau=='CRITIQUE' else 'alerte-modere' if niveau=='MODERE' else ''}">
      <h2 style="margin:0">Score santé commerce : <span style="color:{couleur_niveau}">{score}/100</span>
        <span style="background:{couleur_niveau};color:white;padding:3px 12px;border-radius:20px;font-size:0.7em;margin-left:12px">{niveau}</span>
      </h2>
      <p style="margin:8px 0 0;font-size:1.1em">{r.get('message_principal','')}</p>
    </div>
    """, unsafe_allow_html=True)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("CA Potentiel",       f"{r.get('chiffre_affaires_potentiel_dh',0):,.0f} DH")
    col2.metric("Marge moyenne",      f"{r.get('marge_moyenne_pct',0):.1f}%")
    col3.metric("Produits à risque",  r.get('nb_produits_risque', 0))
    col4.metric("Produits rentables", r.get('nb_produits_rentables', 0))

    st.divider()

    # ─── Onglets ───
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Marges produits",
        "🚨 Alertes & risques",
        "💡 Opportunités",
        "🏭 Fournisseurs",
        "📋 Plan d'action 30j",
    ])

    with tab1:
        st.subheader("Analyse des marges par produit")
        marges = rapport.get("analyse_marges", [])
        if marges:
            df_m = pd.DataFrame(marges)
            df_m[""] = df_m["marge_pct"].apply(couleur_marge)
            cols = ["", "designation", "categorie", "prix_revient", "prix_vente", "marge_dh", "marge_pct", "statut", "action", "conseil"]
            cols = [c for c in cols if c in df_m.columns]
            st.dataframe(df_m[cols], use_container_width=True, hide_index=True)

            st.subheader("Top produits rentables")
            top = rapport.get("top_produits_rentables", [])
            if top:
                df_top = pd.DataFrame(top)
                st.bar_chart(df_top.set_index("designation")["marge_pct"])

        st.subheader("Par catégorie")
        cats = rapport.get("categories", [])
        if cats:
            df_cat = pd.DataFrame(cats)
            if "marge_moyenne_pct" in df_cat.columns and "categorie" in df_cat.columns:
                st.bar_chart(df_cat.set_index("categorie")["marge_moyenne_pct"])
            for cat in cats:
                with st.expander(f"📂 {cat.get('categorie','')} — marge moy. {cat.get('marge_moyenne_pct',0):.1f}%"):
                    st.write(f"**Produits :** {cat.get('nb_produits',0)}")
                    st.write(f"**Fournisseurs :** {', '.join(cat.get('fournisseurs',[]))}")
                    st.info(cat.get("recommandation",""))

    with tab2:
        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Produits à risque")
            for p in rapport.get("produits_a_risque", []):
                urgence = p.get("urgence_jours", 30)
                bg = "#ffeaea" if urgence <= 7 else "#fff8e1"
                st.markdown(f"""
                <div style="background:{bg};border-radius:8px;padding:12px;margin:6px 0">
                  <strong>{p.get('designation','')}</strong><br>
                  ⚠ {p.get('probleme','')}<br>
                  → <em>{p.get('action_recommandee','')}</em>
                </div>
                """, unsafe_allow_html=True)
        with col_b:
            st.subheader("Alertes stock")
            for a in rapport.get("alertes_stock", []):
                ic = "🔴" if a.get("urgence") == "CRITIQUE" else "🟡" if a.get("urgence") == "ATTENTION" else "🟢"
                st.write(f"{ic} **{a.get('designation','')}** — stock {a.get('stock_actuel',0)} (min {a.get('seuil_minimum',0)}) → {a.get('action','')}")

    with tab3:
        st.subheader("Opportunités identifiées")
        for opp in rapport.get("opportunites", []):
            effort_couleur = {"FAIBLE": "#2ecc71", "MOYEN": "#f39c12", "ELEVE": "#e74c3c"}.get(opp.get("effort",""), "#95a5a6")
            gain = opp.get("gain_estime_dh_mois", 0)
            st.markdown(f"""
            <div class="metric-card">
              <span style="background:#3498db;color:white;padding:2px 8px;border-radius:4px;font-size:0.8em">{opp.get('type','')}</span>
              <span style="background:{effort_couleur};color:white;padding:2px 8px;border-radius:4px;font-size:0.8em;margin-left:6px">Effort : {opp.get('effort','')}</span>
              <h4 style="margin:8px 0 4px">{opp.get('produit_ou_categorie','')}</h4>
              <p style="margin:0">{opp.get('description','')}</p>
              <p style="color:#27ae60;font-weight:bold;margin:6px 0 0">+{gain:,.0f} DH/mois estimés</p>
            </div>
            """, unsafe_allow_html=True)

    with tab4:
        st.subheader("Analyse par fournisseur")
        fournisseurs = rapport.get("fournisseurs_analyse", [])
        if fournisseurs:
            df_f = pd.DataFrame(fournisseurs)
            st.dataframe(df_f, use_container_width=True, hide_index=True)

    with tab5:
        st.subheader("Plan d'action — 30 prochains jours")
        plan = sorted(rapport.get("plan_action_30_jours", []), key=lambda x: x.get("priorite", 99))
        for item in plan:
            prio = item.get("priorite", 0)
            ic = "🔴" if prio == 1 else "🟠" if prio == 2 else "🟡" if prio == 3 else "🟢"
            st.markdown(f"""
            **{ic} #{prio} — {item.get('action','')}**
            Produit : {item.get('produit_concerne','')} | Impact : **+{item.get('impact_estime_dh',0):,.0f} DH** | Délai : {item.get('delai_jours',0)}j
            """)
            st.divider()

        st.info(f"💬 **Conseil général :** {rapport.get('conseil_general','')}")

    # ─── Export JSON ───
    st.download_button(
        "📥 Télécharger le rapport JSON",
        data=json.dumps(rapport, ensure_ascii=False, indent=2),
        file_name=f"rapport_vitachain_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
        mime="application/json",
    )


# ══════════════════════════════════════════════════════════════
# INTERFACE PRINCIPALE
# ══════════════════════════════════════════════════════════════

st.title("🏪 VitaChain — Analyse IA de votre épicerie")
st.caption("Importez vos exports lacaisse.ma pour obtenir des recommandations personnalisées")

# ─── Sidebar ───────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Configuration")

    nom_epicerie = st.text_input("Nom de l'épicerie", value="Mon Épicerie")

    api_key_input = st.text_input(
        "Clé OpenRouter (GRATUITE)",
        type="password",
        help="Obtenir une clé gratuite sur openrouter.ai/keys",
        value=os.environ.get("OPENROUTER_API_KEY", ""),
    )
    if api_key_input:
        st.session_state["api_key"] = api_key_input
        os.environ["OPENROUTER_API_KEY"] = api_key_input
        st.success("Clé enregistrée ✓")

    st.divider()
    st.markdown("**Formats acceptés :** CSV lacaisse.ma")
    st.markdown("**Modèles IA :** OpenRouter (gratuit)")


# ─── Zone d'import ─────────────────────────────────────────────
col1, col2 = st.columns(2)

with col1:
    st.subheader("📦 Catalogue produits")
    catalogue_file = st.file_uploader(
        "lacaisse_ma_catalogue_*.csv",
        type=["csv"],
        key="catalogue",
    )

with col2:
    st.subheader("👥 Clients (optionnel)")
    clients_file = st.file_uploader(
        "lacaisse_ma_clients_*.csv",
        type=["csv"],
        key="clients",
    )

# ─── Traitement catalogue ──────────────────────────────────────
if catalogue_file:
    df_cat = nettoyer_catalogue(lire_csv_lacaisse(catalogue_file))

    st.divider()
    st.subheader(f"✅ Catalogue importé — {len(df_cat)} produits")

    # Afficher tableau avec marges
    cols_afficher = [c for c in ["Designation", "Categorie", "Fournisseur", "Prix_de_revient", "Prix_de_vente", "Marge_DH", "Marge_PCT"] if c in df_cat.columns]
    st.dataframe(df_cat[cols_afficher], use_container_width=True, hide_index=True)

    # Résumé rapide
    if "Marge_PCT" in df_cat.columns:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Produits",        len(df_cat))
        c2.metric("Marge moyenne",   f"{df_cat['Marge_PCT'].mean():.1f}%")
        c3.metric("Marge max",       f"{df_cat['Marge_PCT'].max():.1f}%")
        c4.metric("Produits < 20%",  int((df_cat["Marge_PCT"] < 20).sum()))

    # ─── Stock actuel ──────────────────────────────────────────
    st.divider()
    st.subheader("📦 Stock actuel (optionnel — améliore l'analyse)")
    st.caption("Laisse vide si tu ne veux pas renseigner le stock maintenant")

    stock_dict = {}
    if "Designation" in df_cat.columns:
        produits = df_cat["Designation"].dropna().tolist()
        nb_cols = 3
        rows = [produits[i:i+nb_cols] for i in range(0, min(len(produits), 15), nb_cols)]
        for row in rows:
            cols = st.columns(nb_cols)
            for j, prod in enumerate(row):
                val = cols[j].number_input(prod[:25], min_value=0, value=0, step=1, key=f"stock_{prod}")
                if val > 0:
                    stock_dict[prod] = val

    # ─── Clients ───────────────────────────────────────────────
    df_clients = None
    if clients_file:
        df_clients = lire_csv_lacaisse(clients_file)
        st.divider()
        st.subheader(f"✅ Clients importés — {len(df_clients)} clients")
        st.dataframe(df_clients.head(5), use_container_width=True, hide_index=True)

    # ─── Bouton analyse ────────────────────────────────────────
    st.divider()
    analyser = st.button("🤖 Lancer l'analyse IA", type="primary", use_container_width=True)

    if analyser:
        if not (os.environ.get("OPENROUTER_API_KEY") or st.session_state.get("api_key")):
            st.error("Entre ta clé OpenRouter dans le panneau de gauche.")
        else:
            catalogue_records = df_cat[cols_afficher].fillna("").to_dict("records")

            with st.spinner("Analyse en cours (IA)... 30–60 secondes"):
                rapport = appeler_ia(catalogue_records, df_clients, stock_dict, nom_epicerie)

            if rapport:
                st.divider()
                st.success("Analyse terminée !")
                afficher_rapport(rapport)

else:
    st.info("👆 Importe ton fichier **lacaisse_ma_catalogue_*.csv** pour commencer")
    with st.expander("Comment exporter depuis lacaisse.ma ?"):
        st.markdown("""
        1. Connecte-toi sur **lacaisse.ma**
        2. Va dans **Catalogue → Produits**
        3. Clique sur **Exporter → CSV**
        4. Le fichier s'appelle `lacaisse_ma_catalogue_exemple.csv`
        5. Importe-le ici ✓

        Fais pareil pour **Clients → Exporter → CSV** (optionnel)
        """)
