"""Evaluate labeled predictions, including confusion matrix and per-class metrics."""
import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score,precision_score,recall_score,f1_score,
                             mean_absolute_error,mean_squared_error,r2_score,
                             confusion_matrix,precision_recall_fscore_support)
from decimal import Decimal

MAX_CM_CLASSES=25

def evaluate(df, target, prediction, task):
    if target==prediction or target not in df or prediction not in df:
        raise ValueError("Choose two distinct existing columns for actual and predicted values.")
    valid=df[[target,prediction]].dropna()
    extra={}
    if task=="regression":
        valid=valid.apply(pd.to_numeric,errors="coerce").replace([np.inf,-np.inf],np.nan).dropna()
        if len(valid)<2: raise ValueError("Regression requires at least two valid numeric pairs.")
        a,b=valid[target],valid[prediction]; r2=r2_score(a,b) if a.nunique()>1 else None
        metrics={"MAE":float(mean_absolute_error(a,b)),"RMSE":float(np.sqrt(mean_squared_error(a,b))),"R²":float(r2) if r2 is not None else None}
        residual=a-b
        extra={"residual_summary":{"mean":float(residual.mean()),"median":float(residual.median()),"min":float(residual.min()),"max":float(residual.max())},
               "sample_pairs":[{"actual":float(x),"predicted":float(y)} for x,y in valid.sample(n=min(len(valid),120),random_state=17).itertuples(index=False,name=None)]}
    elif task=="classification":
        if valid.empty: raise ValueError("No complete prediction-label pairs.")
        # Pandas may read integer labels as floats when there are missing cells.
        # Canonicalize numeric labels only when both columns are numeric.
        if pd.api.types.is_numeric_dtype(valid[target]) and pd.api.types.is_numeric_dtype(valid[prediction]):
            valid=valid.replace([np.inf,-np.inf],np.nan).dropna()
            if valid.empty: raise ValueError("No finite prediction-label pairs.")
            a=valid[target].map(lambda x:format(Decimal(str(x)).normalize(),'f'))
            b=valid[prediction].map(lambda x:format(Decimal(str(x)).normalize(),'f'))
        else:
            a,b=valid[target].astype(str),valid[prediction].astype(str)
        labels=sorted(set(a)|set(b))
        if len(labels)>1000:
            raise ValueError("Classification has over 1,000 distinct labels. Verify the prediction column or choose regression.")
        metrics={"Accuracy":float(accuracy_score(a,b)),"Macro precision":float(precision_score(a,b,average="macro",zero_division=0)),
                 "Macro recall":float(recall_score(a,b,average="macro",zero_division=0)),"Macro F1":float(f1_score(a,b,average="macro",zero_division=0))}
        counts=a.value_counts()
        extra={"majority_baseline":float(counts.iloc[0]/len(a)),
               "actual_classes":int(a.nunique()),"predicted_classes":int(b.nunique()),
               "correct_predictions":int((a==b).sum()),"warnings":[]}
        unexpected=set(b)-set(a)
        if unexpected: extra["warnings"].append(f"{len(unexpected)} predicted class(es) absent from the actual labels. Verify column selection and encoding.")
        if not set(a)&set(b):extra["warnings"].append("No actual class overlaps with predicted classes; this may be an invalid column selection.")
        if len(labels)<=MAX_CM_CLASSES:
            precision,recall,f1,support=precision_recall_fscore_support(a,b,labels=labels,zero_division=0)
            extra["confusion"]={"labels":labels,"matrix":confusion_matrix(a,b,labels=labels).tolist()}
            extra["per_class"]=[{"label":x,"precision":float(p),"recall":float(r),"f1":float(f),"support":int(s)} for x,p,r,f,s in zip(labels,precision,recall,f1,support)]
        else:
            extra["warnings"].append("Confusion matrix hidden for more than 25 classes; aggregate metrics remain available.")
    else: raise ValueError("Task must be classification or regression.")
    return {"task":task,"rows_used":len(valid),"rows_excluded":len(df)-len(valid),"metrics":metrics,**extra}
