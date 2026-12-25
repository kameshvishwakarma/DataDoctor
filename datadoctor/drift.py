"""Feature drift with statistical significance, effect size, and BH correction."""
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, chi2_contingency, wasserstein_distance
from scipy.spatial.distance import jensenshannon
from .engine import kind,num,is_identifier

def bh(p):
    p=np.asarray(p,dtype=float)
    if not len(p): return []
    order=np.argsort(p); adjusted=np.minimum.accumulate((p[order]*len(p)/np.arange(1,len(p)+1))[::-1])[::-1]
    out=np.empty(len(p)); out[order]=np.clip(adjusted,0,1)
    return out.tolist()

def drift(current, reference, alpha=.05, ks_threshold=.10, js_threshold=.10):
    if not 0<alpha<=.25 or not 0<=ks_threshold<=1 or not 0<=js_threshold<=1:
        raise ValueError("FDR must be in (0, 0.25]; effect thresholds must be in [0, 1].")
    settings={"alpha":float(alpha),"ks_threshold":float(ks_threshold),"js_threshold":float(js_threshold)}
    if reference is None: return {"available":False,"features":[],"count":0,"tested":0,"note":"Upload a reference dataset to test drift.",**settings}
    rows=[]
    for c in reference:
        if c not in current or is_identifier(c): continue
        r=reference[c]; s=current[c]; t=kind(r)
        if t=="numeric":
            a=num(r).dropna().to_numpy(); b=num(s).dropna().to_numpy()
            if min(len(a),len(b))<20: continue
            k=ks_2samp(a,b,method="asymp")
            edges=np.unique(np.quantile(a,np.linspace(0,1,11)))
            edges=np.r_[-np.inf,edges[1:-1],np.inf]
            ac=np.histogram(a,edges)[0]; bc=np.histogram(b,edges)[0]
            pa=(ac+.5)/(ac.sum()+.5*len(ac)); pb=(bc+.5)/(bc.sum()+.5*len(bc))
            psi=float(np.sum((pb-pa)*np.log(pb/pa)))
            row={"column":c,"type":"numeric","test":"KS","p":float(k.pvalue),"effect":float(k.statistic),"effect_name":"KS D","threshold":ks_threshold,"psi":psi,
                 "wasserstein":float(wasserstein_distance(a,b)),"reference_n":len(a),"current_n":len(b),
                 "reference_mean":float(a.mean()),"current_mean":float(b.mean()),
                 "bins":[{"label":("All values" if len(pa)==1 else f"< {edges[i+1]:.4g}" if i==0 else f"≥ {edges[i]:.4g}" if i==len(pa)-1 else f"{edges[i]:.4g}–{edges[i+1]:.4g}"),"reference":float(x*100),"current":float(y*100)} for i,(x,y) in enumerate(zip(pa,pb))]}
        elif t=="categorical":
            a=r.dropna().astype(str); b=s.dropna().astype(str)
            if min(len(a),len(b))<20 or a.nunique()>100: continue
            pooled=pd.concat([a,b]).value_counts()
            keep=set(pooled[pooled>=10].head(25).index)
            # Use a non-colliding bucket for sparse levels.
            other="(other categories)"
            while other in pooled.index: other="_"+other
            aa=a.where(a.isin(keep),other); bb=b.where(b.isin(keep),other)
            cats=sorted(set(aa)|set(bb)); ac=aa.value_counts().reindex(cats,fill_value=0).to_numpy(); bc=bb.value_counts().reindex(cats,fill_value=0).to_numpy()
            if len(cats)<2: continue
            p=float(chi2_contingency(np.vstack([ac,bc]),correction=False)[1])
            pa=ac/ac.sum(); pb=bc/bc.sum(); js=float(jensenshannon(pa,pb,base=2))
            row={"column":c,"type":"categorical","test":"Chi-square","p":p,"effect":js,"effect_name":"JS distance","threshold":js_threshold,
                 "reference_n":len(a),"current_n":len(b),"bins":[{"label":str(k)[:50],"reference":float(x*100),"current":float(y*100)} for k,x,y in zip(cats,pa,pb)]}
        else: continue
        row["missing_shift_pp"]=round((s.isna().mean()-r.isna().mean())*100,2)
        rows.append(row)
    for r,q in zip(rows,bh([r["p"] for r in rows])):
        r["q"]=q; r["drift"]=bool(q<alpha and r["effect"]>=r["threshold"])
    rows.sort(key=lambda r:(not r["drift"],-r["effect"]))
    return {"available":True,"features":rows,"count":sum(r["drift"] for r in rows),"tested":len(rows),**settings,
            "note":f"Flags require BH-adjusted q < {alpha:g} and KS D ≥ {ks_threshold:g} (numeric) or JS distance ≥ {js_threshold:g} (categorical). These research settings are not universal standards. Numeric bins use reference deciles; sparse, ID and high-cardinality features may be skipped; missingness shifts are separate."}
