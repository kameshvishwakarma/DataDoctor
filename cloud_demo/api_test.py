"""Authenticated local v4 API regression tests (no listening socket)."""
import os
from fastapi.testclient import TestClient
from local_api import app
def run():
    token="unit-test-token-longer-than-32-characters"
    os.environ["DATADOCTOR_API_TOKEN"]=token
    c=TestClient(app)
    data={"records":[{"age":20},{"age":20},{"age":30}]}
    assert c.get("/health").json()["version"]=="4.0"
    assert c.post("/v4/eda",json=data).status_code==401
    h={"Authorization":"Bearer "+token}
    r=c.post("/v4/eda",json=data,headers=h)
    assert r.status_code==200 and r.json()["metrics"]["duplicates"]==1,(r.status_code,r.text)
    r=c.post("/v4/pipeline",json={**data,"recipe":{"version":1,"steps":[{"op":"drop_duplicates"}]}},headers=h)
    assert r.status_code==200 and r.content.count(b"\n")==3
    assert c.post("/v4/pipeline",json={**data,"recipe":{"version":1,"steps":[{"op":"exec"}]}},headers=h).status_code==400
    assert c.post("/v4/eda",content=b"x"*(10*1024*1024+1),headers=h).status_code==413
    assert "HTTPBearer" in c.get("/openapi.json").json()["components"]["securitySchemes"]
    print("PASS: local API auth, EDA, CSV pipeline, operation allowlist, size cap and OpenAPI")
if __name__=="__main__":run()
