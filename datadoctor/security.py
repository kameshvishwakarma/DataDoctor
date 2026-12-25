"""Optional single-owner HTTP Basic authentication and request origin/size checks.
Use only behind HTTPS in private deployment; no multi-user isolation.
"""
import os,base64,binascii,hmac
from urllib.parse import urlsplit
from starlette.responses import JSONResponse

def credentials():
    user=os.environ.get("DATADOCTOR_USERNAME","")
    password=os.environ.get("DATADOCTOR_PASSWORD","")
    if bool(user)!=bool(password):
        raise RuntimeError("Set both DATADOCTOR_USERNAME and DATADOCTOR_PASSWORD, or neither for local-only mode.")
    if password and len(password)<16:raise RuntimeError("Use a password of at least 16 characters.")
    return user,password

def add_security(app):
    @app.middleware("http")
    async def guard(request,call_next):
        if request.method not in {"GET","HEAD","OPTIONS"}:
            origin=request.headers.get("origin")
            if request.headers.get("sec-fetch-site")=="cross-site" or (origin and urlsplit(origin).netloc.lower()!=request.headers.get("host","").lower()):
                return JSONResponse({"detail":"Cross-origin write request denied."},403)
        try:
            size=int(request.headers.get("content-length","0"))
        except ValueError:
            return JSONResponse({"detail":"Invalid content length."},400)
        if size>55*1024*1024:return JSONResponse({"detail":"Request exceeds 55 MB."},413)
        user,password=credentials()
        if password and request.url.path!="/api/health":
            authorized=False
            try:
                scheme,token=request.headers.get("authorization","").split(" ",1)
                raw=base64.b64decode(token,validate=True).decode("utf-8")
                name,secret=raw.split(":",1)
                if scheme.lower()=="basic":
                    authorized=hmac.compare_digest(name.encode(),user.encode()) & hmac.compare_digest(secret.encode(),password.encode())
            except (ValueError,UnicodeError,binascii.Error):pass
            if not authorized:return JSONResponse({"detail":"Private workspace: authentication required."},401,headers={"WWW-Authenticate":'Basic realm="DataDoctor private workspace", charset="UTF-8"'})
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Cache-Control"]="no-store"
        return response
