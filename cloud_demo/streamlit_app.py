"""DataDoctor public cloud edition with its original web dashboard."""
from pathlib import Path
import sys
import os
import tempfile
import logging
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"
ROOT=Path(__file__).resolve().parents[1]
for path in (ROOT,ROOT/"cloud_demo"):
    if str(path) not in sys.path:
        sys.path.insert(0,str(path))
import streamlit as st
import streamlit.components.v1 as components
from pro_backend import ProWorkspace
from classic_layout import build_html

st.set_page_config(page_title="DataDoctor | Cloud workspace",page_icon="🩺",layout="wide")
# Fit the classic dashboard to the browser viewport; the iframe owns scrolling.
st.markdown("""<style>
[data-testid="stHeader"]{display:none}
[data-testid="stMainBlockContainer"]{padding:0!important;max-width:none!important}
[data-testid="stVerticalBlock"]{gap:0!important}
iframe[title$="classic_dashboard"]{width:100%!important;height:100dvh!important;display:block;border:0}
[data-testid="stAppViewContainer"]{overflow:hidden}
</style>""",unsafe_allow_html=True)

@st.cache_resource
def frontend_dir(html):
    path=Path(tempfile.mkdtemp(prefix="datadoctor-classic-"))
    (path/"index.html").write_text(html,encoding="utf-8")
    return str(path)

component=components.declare_component("classic_dashboard",path=frontend_dir(build_html()))
if "workspace" not in st.session_state or not isinstance(st.session_state.workspace,ProWorkspace):
    st.session_state.workspace=ProWorkspace()
    st.session_state.response=None
    st.session_state.last_request=None
request=component(response=st.session_state.response,key="datadoctor-classic",default=None)
if isinstance(request,dict) and isinstance(request.get("id"),str) and len(request["id"])==36 and request["id"]!=st.session_state.last_request:
    # ID is an opaque correlation token; only a fixed allowlist of workspace operations is dispatched.
    st.session_state.last_request=request["id"]
    try:
        result=st.session_state.workspace.dispatch(request.get("method"),request.get("url"),request.get("body"))
        response={"id":request["id"],"result":result}
    except ValueError as exc:
        response={"id":request["id"],"error":str(exc)[:300]}
    except (TypeError,KeyError):
        response={"id":request["id"],"error":"Invalid request."}
    except Exception as exc:
        logging.warning("Cloud operation failed: %s",type(exc).__name__)
        response={"id":request["id"],"error":"The cloud operation failed. Check the dataset and try again."}
    st.session_state.response=response
    st.rerun()

elif request is None and st.session_state.response is not None:
    # Components explicitly clear their value after credential/recovery actions.
    st.session_state.response=None
    st.rerun()
