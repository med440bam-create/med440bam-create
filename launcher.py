import os,sys,threading,time,webbrowser
from streamlit.web import cli as stcli
def open_browser():
 time.sleep(2); webbrowser.open("http://localhost:8501")
if __name__=="__main__":
 os.environ.setdefault("STREAMLIT_SERVER_HEADLESS","true")
 os.environ.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS","false")
 threading.Thread(target=open_browser,daemon=True).start()
 sys.argv=["streamlit","run","app.py","--server.headless=true","--server.port=8501","--browser.gatherUsageStats=false"]
 stcli.main()
