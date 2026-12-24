"""Small local text retrieval (character bigram TF-IDF); evidence always retained."""
from pathlib import Path
from collections import Counter
import math,re
POLICIES={
 "DOC-PROCUREMENT":("模拟采购复核 SOP","PROCUREMENT.md",["R01","R02"]),
 "DOC-BANQUET":("模拟宴会备料 SOP","BANQUET.md",["R03"]),
 "DOC-STOCK":("模拟库存批次管理 SOP","STOCK.md",["R04"]),
 "DOC-DEVICE":("模拟设备温度复核 SOP","DEVICE.md",["R05"]),
}
BASE=Path(__file__).parent/"data/policies"
def documents():
 return [{"id":id,"label":name,"file":"data/policies/"+f,"rules":rules,"text":(BASE/f).read_text(encoding="utf-8")} for id,(name,f,rules) in POLICIES.items()]
def tokens(s):
 s=re.sub(r"[^\w\u4e00-\u9fff]","",s.lower());return Counter(s[i:i+2] for i in range(max(0,len(s)-1)))
def retrieve(query,rule_ids=None,k=3):
 docs=documents();chunks=[]
 for d in docs:
  for i,p in enumerate(d["text"].split("\n\n"),1):
   if i==1 or not p.strip():continue
   chunks.append((d,i,p.strip(),tokens(p)))
 q=tokens(query);df=Counter(t for _,_,_,ts in chunks for t in ts)
 def vector(ts):return {t:c*(math.log((len(chunks)+1)/(df[t]+1))+1) for t,c in ts.items()}
 qv=vector(q);qn=math.sqrt(sum(x*x for x in qv.values()))
 scored=[]
 for d,i,p,ts in chunks:
  v=vector(ts);vn=math.sqrt(sum(x*x for x in v.values()))
  score=sum(qv.get(t,0)*x for t,x in v.items())/(qn*vn) if qn and vn else 0
  if rule_ids and set(d["rules"])&set(rule_ids):score+=0.25
  if score>0:scored.append({"id":d["id"],"title":d["label"],"source":d["file"],"paragraph":i,"excerpt":p,"score":round(score,4),"rules":d["rules"]})
 return sorted(scored,key=lambda r:-r["score"])[:k]
