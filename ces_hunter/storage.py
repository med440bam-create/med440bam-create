from __future__ import annotations
import json,sqlite3
from pathlib import Path
DB_PATH=Path(__file__).resolve().parents[1]/"ces_hunter.sqlite3"
def connect():
 conn=sqlite3.connect(DB_PATH); conn.row_factory=sqlite3.Row
 conn.execute("""CREATE TABLE IF NOT EXISTS opportunities (url TEXT PRIMARY KEY,title TEXT NOT NULL,score INTEGER NOT NULL,country TEXT,status TEXT NOT NULL DEFAULT 'À examiner',payload TEXT NOT NULL,saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
 return conn
def save_opportunity(item:dict)->None:
 with connect() as conn: conn.execute("INSERT INTO opportunities(url,title,score,country,status,payload) VALUES(?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,score=excluded.score,payload=excluded.payload",(item["url"],item["title"],item.get("score",0),item.get("country",""),"À examiner",json.dumps(item,ensure_ascii=False)))
def list_opportunities()->list[dict]:
 with connect() as conn: rows=conn.execute("SELECT * FROM opportunities ORDER BY score DESC,saved_at DESC").fetchall()
 return [dict(row) for row in rows]
def update_status(url:str,status:str)->None:
 allowed={"À examiner","Candidature préparée","Candidature envoyée","Réponse reçue","Refus","Accepté"}
 if status not in allowed: raise ValueError("Statut inconnu")
 with connect() as conn: conn.execute("UPDATE opportunities SET status=? WHERE url=?",(status,url))
