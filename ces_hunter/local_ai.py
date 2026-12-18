from __future__ import annotations
import requests
OLLAMA_URL="http://localhost:11434/api/chat"
DEFAULT_MODEL="qwen2.5:7b"
SYSTEM_PROMPT="""Tu es CES Opportunity Hunter. Réponds en français. N'invente jamais une information absente des sources. Distingue faits confirmés et informations à vérifier. Ne prétends jamais qu'une mission est financée si la page ne le confirme pas. Profil : candidat de 21 ans résidant en France, anglais B1, disponible 6 à 12 mois, intéressé par sport, éducation, social/humanitaire, communication/marketing et protection animale. Il exige l'absence de frais de participation et privilégie hébergement, repas, transport, argent de poche et assurance couverts."""
def ask_local_ai(question:str,context:str="",model:str=DEFAULT_MODEL)->str:
 payload={"model":model,"stream":False,"messages":[{"role":"system","content":SYSTEM_PROMPT},{"role":"user","content":f"Contexte vérifié :\n{context[:14000]}\n\nQuestion : {question}"}],"options":{"temperature":0.2}}
 try:
  response=requests.post(OLLAMA_URL,json=payload,timeout=120); response.raise_for_status(); return response.json()["message"]["content"]
 except requests.RequestException as exc: raise RuntimeError("Ollama ne répond pas. Installe-le, lance le service et télécharge qwen2.5:7b.") from exc
def draft_application(opportunity:dict,language:str="English")->str:
 context=f"Offer title: {opportunity.get('title')}\nURL: {opportunity.get('url')}\nExtract: {opportunity.get('snippet','')}\nPage text: {opportunity.get('page_text','')[:10000]}\nWarnings: {opportunity.get('warnings',[])}"
 instruction="Write a concise personalized application email in simple B1 English. Use only facts in the candidate profile and offer context. Do not invent dates, organization names, tasks, qualifications or funding. Use [brackets] for missing details. Return subject and body." if language=="English" else "Rédige un e-mail concis en français sans inventer d'informations. Utilise des crochets pour les détails manquants."
 return ask_local_ai(instruction,context)
