from __future__ import annotations
import streamlit as st
from ces_hunter.local_ai import ask_local_ai, draft_application
from ces_hunter.profile import get_profile
from ces_hunter.search import search_web, enrich_and_rank
from ces_hunter.storage import list_opportunities, save_opportunity, update_status
st.set_page_config(page_title="CES Opportunity Hunter", page_icon="🌍", layout="wide")
st.title("🌍 CES Opportunity Hunter")
st.caption("Assistant local de recherche de missions du Corps européen de solidarité")
if "profile" not in st.session_state: st.session_state.profile = get_profile()
if "results" not in st.session_state: st.session_state.results = []
if "chat" not in st.session_state: st.session_state.chat = []
profile=st.session_state.profile
with st.sidebar:
 st.header("Ton profil"); st.write(f"**Âge :** {profile['age']} ans"); st.write(f"**Résidence :** {profile['country_of_residence']}")
 st.write(f"**Durée :** {profile['duration_min_months']} à {profile['duration_max_months']} mois"); st.write(f"**Anglais :** {profile['english_level']}")
 st.write("**Pays prioritaires :** "+", ".join(profile['priority_countries'])); st.write("**Domaines :** "+", ".join(profile['themes']))
 st.divider(); st.caption("Les résultats sont des pistes à vérifier. L'agent ne candidate jamais automatiquement.")
search_tab,saved_tab,assistant_tab,guide_tab=st.tabs(["🔎 Rechercher","⭐ Mes offres","💬 Assistant IA","⚙️ Installation"])
with search_tab:
 st.subheader("Trouver des missions adaptées"); st.write("La recherche privilégie le Portail européen de la jeunesse et les sources institutionnelles.")
 max_results=st.slider("Nombre maximum de résultats",10,50,25,5)
 if st.button("Lancer la recherche",type="primary"):
  with st.spinner("Recherche sur le Web et analyse des pages…"):
   try:
    raw=search_web(profile,max_results=max_results); st.session_state.results=[x.to_dict() for x in enrich_and_rank(raw,profile)]
   except Exception as exc: st.error(str(exc))
 for item in st.session_state.results:
  with st.container(border=True):
   c1,c2=st.columns([5,1])
   with c1:
    st.markdown(f"**[{item['title']}]({item['url']})**"); st.caption(item.get("source","Source inconnue"))
   with c2: st.metric("Pertinence",f"{item.get('score',0)}/100")
   if item.get("snippet"): st.write(item["snippet"])
   if item.get("reasons"): st.write("**Pourquoi cette offre ressort :** "+" ; ".join(item["reasons"]))
   if item.get("funding_evidence"): st.write("**Financement repéré :** "+", ".join(item["funding_evidence"]))
   if item.get("warnings"): st.warning("À vérifier : "+" ; ".join(item["warnings"]))
   a,b=st.columns(2)
   with a:
    if st.button("Enregistrer dans mes offres",key="save_"+item["url"]): save_opportunity(item); st.success("Offre enregistrée.")
   with b:
    if st.button("Préparer une candidature",key="draft_"+item["url"]):
     try: st.session_state["draft_"+item["url"]]=draft_application(item,"English")
     except Exception as exc: st.session_state["draft_"+item["url"]]=str(exc)
   if st.session_state.get("draft_"+item["url"]): st.text_area("Brouillon à relire avant envoi",st.session_state["draft_"+item["url"]],height=220,key="draft_text_"+item["url"])
with saved_tab:
 st.subheader("Offres enregistrées")
 for row in list_opportunities():
  with st.container(border=True):
   st.markdown(f"**[{row['title']}]({row['url']})** · {row['score']}/100"); st.write(f"Statut : {row['status']}")
   status=st.selectbox("Mettre à jour le suivi",["À examiner","Candidature préparée","Candidature envoyée","Réponse reçue","Refus","Accepté"],key="status_"+row["url"])
   if st.button("Enregistrer le statut",key="update_"+row["url"]): update_status(row["url"],status); st.rerun()
with assistant_tab:
 st.subheader("Parler avec l'assistant"); st.caption("L'analyse IA est exécutée localement avec Ollama.")
 for message in st.session_state.chat:
  with st.chat_message(message["role"]): st.markdown(message["content"])
 prompt=st.chat_input("Ex. Cette mission correspond-elle à mon profil ?")
 if prompt:
  st.session_state.chat.append({"role":"user","content":prompt})
  context="\n\n".join(f"Titre: {x['title']}\nURL: {x['url']}\nExtrait: {x.get('snippet','')}\nTexte: {x.get('page_text','')}\nScore: {x.get('score',0)}" for x in st.session_state.results[:8])
  try: answer=ask_local_ai(prompt,context)
  except Exception as exc: answer=str(exc)
  st.session_state.chat.append({"role":"assistant","content":answer}); st.rerun()
with guide_tab:
 st.subheader("Ce que l'agent vérifie")
 st.markdown("- Correspondance avec les thèmes et pays recherchés.\n- Mentions éventuelles de l'hébergement, des repas, du transport, de l'argent de poche et de l'assurance.\n- Présence de frais de participation à exclure.\n\n**Important :** le score aide au tri. Vérifie toujours les critères d'éligibilité, les dates et le financement sur la fiche originale.")
 st.markdown("[Portail officiel des missions CES](https://youth.europa.eu/solidarity/young-people/volunteering_en)")
