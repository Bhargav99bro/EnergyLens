"""Local-only HTTP dashboard; no analytics telemetry or third-party services."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from pathlib import Path
from io import StringIO
import argparse,csv,json,sqlite3,webbrowser
from contextlib import closing
from .pipeline import DEFAULT_DB,ROOT,build_database,connect,evaluate
from .analytics import dashboard,metadata

class Handler(BaseHTTPRequestHandler):
    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
    def send(self,data,status=200,ctype="application/json; charset=utf-8",filename=None):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(data)))
        self.send_header("X-Content-Type-Options","nosniff");self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if filename:self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if not self.valid_host():return self.send({"error":"Loopback host required."},403)
        url=urlparse(self.path);query=parse_qs(url.query)
        try:
            if url.path in ("/","/app.js","/app.css"):
                file={"/":"index.html","/app.js":"app.js","/app.css":"app.css"}[url.path]
                mime={"/":"text/html","/app.js":"text/javascript","/app.css":"text/css"}[url.path]
                return self.send((ROOT/"web"/file).read_bytes(),ctype=mime+"; charset=utf-8")
            with closing(connect(self.server.db)) as conn:
                if url.path=="/api/info":
                    return self.send({"metadata":metadata(conn),"buildings":[dict(r) for r in conn.execute("SELECT * FROM buildings ORDER BY building_id")],"evaluation":evaluate(conn)})
                if url.path in ("/api/dashboard","/api/export"):
                    val=lambda key,default=None:query.get(key,[default])[0]
                    result=dashboard(conn,val("building","ALL"),val("start"),val("end"))
                    if url.path=="/api/export":
                        buffer=StringIO();writer=csv.DictWriter(buffer,fieldnames=list(result["trend"][0]));writer.writeheader();writer.writerows(result["trend"])
                        return self.send(buffer.getvalue().encode(),ctype="text/csv; charset=utf-8",filename="energylens-daily-series.csv")
                    return self.send(result)
            return self.send({"error":"Not found."},404)
        except ValueError as exc:return self.send({"error":str(exc)},400)
        except sqlite3.Error:return self.send({"error":"Dataset unavailable; regenerate using pipeline."},503)
    def log_message(self,*args):pass

def create_server(db=DEFAULT_DB,port=8767):
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler);server.db=Path(db);return server

def main():
    p=argparse.ArgumentParser();p.add_argument("--db",type=Path,default=DEFAULT_DB);p.add_argument("--port",type=int,default=8767);p.add_argument("--open",action="store_true")
    a=p.parse_args()
    if not a.db.exists():build_database(a.db)
    server=create_server(a.db,a.port)
    url=f"http://127.0.0.1:{server.server_port}"
    print("EnergyLens: "+url,flush=True)
    if a.open:
        from threading import Thread
        Thread(target=webbrowser.open,args=(url,),daemon=True).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
