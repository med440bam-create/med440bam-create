from __future__ import annotations
import re,time
from dataclasses import asdict,dataclass
from typing import Iterable
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
TRUSTED_DOMAINS=("youth.europa.eu","europa.eu","service-public.gouv.fr","salto-youth.net","youthworkireland.ie","eurodesk.eu")
COUNTRY_QUERIES={"Ireland":"Ireland OR Irish","Malta":"Malta","Netherlands":"Netherlands OR Dutch","Denmark":"Denmark OR Danish","Sweden":"Sweden OR Swedish","Finland":"Finland OR Finnish"}
THEME_QUERIES={"sport":"sport sports coaching","education":"education school youth learning","social":"social inclusion community youth work","humanitarian":"humanitarian solidarity community support","communication":"communication media events","marketing":"marketing digital promotion social media","animal welfare":"animal welfare animal shelter","animal protection":"animal protection rescue shelter"}
@dataclass
class Opportunity:
 title:str
 url:str
 snippet:str=""
 source:str=""
 country:str=""
 page_text:str=""
 score:int=0
 reasons:list[str]|None=None
 warnings:list[str]|None=None
 funding_evidence:list[str]|None=None
 def to_dict(self)->dict:return asdict(self)
def build_queries(profile:dict)->list[str]:
 themes=profile.get("themes") or ["volunteering"]; countries=profile.get("priority_countries") or []
 combined=" OR ".join(THEME_QUERIES.get(t.lower(),t) for t in themes[:6])
 queries=[f'"European Solidarity Corps" volunteering opportunity {COUNTRY_QUERIES.get(c,c)} ({combined}) 2027' for c in countries[:6]]
 return queries+[f'site:youth.europa.eu/solidarity/opportunity volunteering 2027 ({combined})','site:youth.europa.eu/solidarity/opportunity "European Solidarity Corps" 2027 Ireland OR Malta','"European Solidarity Corps" volunteering 2027 accommodation food travel pocket money']
def _domain(url:str)->str:
 try:return urlparse(url).netloc.lower().removeprefix("www.")
 except Exception:return ""
def _is_relevant_source(url:str)->bool:
 d=_domain(url); return any(d==x or d.endswith("."+x) for x in TRUSTED_DOMAINS) or "youth.europa.eu" in d
def search_web(profile:dict,max_results:int=30,pause:float=0.15)->list[Opportunity]:
 from ddgs import DDGS
 found={}; queries=build_queries(profile); per_query=max(3,min(8,max_results//max(1,min(len(queries),10))))
 try:
  with DDGS() as ddgs:
   for query in queries[:10]:
    try:
     for row in ddgs.text(query,max_results=per_query):
      url=(row.get("href") or row.get("url") or "").strip(); title=(row.get("title") or "Sans titre").strip()
      if url.startswith("http") and url not in found: found[url]=Opportunity(title,url,(row.get("body") or row.get("snippet") or "").strip(),_domain(url))
    except Exception: pass
    time.sleep(pause)
 except Exception as exc: raise RuntimeError(f"Recherche Web indisponible : {exc}") from exc
 results=list(found.values()); results.sort(key=lambda x:("youth.europa.eu" not in x.source,x.title.lower()))
 return results[:max_results]
def fetch_page_text(url:str,timeout:int=12)->str:
 response=requests.get(url,headers={"User-Agent":"CESOpportunityHunter/0.1"},timeout=timeout); response.raise_for_status()
 soup=BeautifulSoup(response.text,"html.parser")
 for tag in soup(["script","style","nav","footer","header","noscript"]):tag.decompose()
 return re.sub(r"\s+"," ",soup.get_text(" ",strip=True))[:18000]
def _contains_any(text:str,terms:Iterable[str])->bool:return any(t.lower() in text.lower() for t in terms)
def evaluate_opportunity(item:Opportunity,profile:dict)->Opportunity:
 text=f"{item.title} {item.snippet} {item.page_text}".lower(); reasons=[]; warnings=[]; funding=[]; score=0
 if "youth.europa.eu" in item.source:score+=30; reasons.append("Source officielle du Portail européen de la jeunesse")
 elif _is_relevant_source(item.url):score+=18; reasons.append("Source institutionnelle ou spécialisée reconnue")
 else:warnings.append("Source à vérifier : ce n'est pas un portail institutionnel prioritaire")
 hits=[t for t in profile.get("themes",[]) if t.lower() in text]
 if hits:score+=min(25,8+4*len(hits)); reasons.append("Thèmes repérés : "+", ".join(hits[:5]))
 else:warnings.append("Thématique recherchée non confirmée dans le texte disponible")
 countries=[c for c in profile.get("priority_countries",[]) if c.lower() in text]; item.country=countries[0] if countries else item.country
 if countries:score+=15; reasons.append("Pays prioritaire repéré : "+", ".join(countries))
 if "european solidarity corps" in text or "corps européen de solidarité" in text:score+=12; reasons.append("Lien avec le CES repéré")
 if any(t in text for t in ["2027","2026","apply by","application deadline","deadline"]):score+=5; reasons.append("Informations de calendrier repérées, à vérifier")
 terms={"hébergement":["accommodation","lodging","housing","hébergement"],"repas":["food","meals","repas"],"transport":["travel costs","travel expenses","transport","travel"],"argent de poche":["pocket money","allowance","argent de poche"],"assurance":["insurance","assurance"]}
 for label,words in terms.items():
  if _contains_any(text,words):funding.append(label)
 if len(funding)>=3:score+=10; reasons.append("Plusieurs éléments de financement sont mentionnés")
 elif funding:score+=4; reasons.append("Financement partiellement mentionné : "+", ".join(funding))
 else:warnings.append("Financement non vérifié dans les informations récupérées")
 if profile.get("exclude_participation_fees") and _contains_any(text,["participation fee","participation fees","frais de participation"]):warnings.append("Attention : des frais de participation semblent être mentionnés"); score-=20
 if not item.page_text:warnings.append("Page non lue : classement basé sur le titre et l'extrait")
 if not countries:warnings.append("Pays de mission non identifié avec certitude")
 warnings += ["Vérifier que les résidents de France sont autorisés à candidater.","Vérifier la durée de 6 à 12 mois et la date de début."]
 item.score=max(0,min(100,score)); item.reasons=reasons; item.warnings=warnings; item.funding_evidence=funding
 return item
def enrich_and_rank(items:list[Opportunity],profile:dict,fetch_limit:int=18)->list[Opportunity]:
 enriched=[]
 for i,item in enumerate(items):
  if i<fetch_limit:
   try:item.page_text=fetch_page_text(item.url)
   except Exception as exc:item.warnings=[f"Lecture de la page impossible : {type(exc).__name__}"]
  enriched.append(evaluate_opportunity(item,profile))
 return sorted(enriched,key=lambda x:x.score,reverse=True)
