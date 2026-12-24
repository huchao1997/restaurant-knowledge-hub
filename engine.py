"""Deterministic semantic graph, rule inference and metrics. No LLM arithmetic."""
from collections import defaultdict, deque, Counter
from datetime import timedelta
from decimal import Decimal
from model import *
import json, re
from knowledge import documents
D=lambda x:Decimal(str(x))
def rounded(x,n=2):return round(float(x),n)
def key(r):return r["source"]+":"+r["id"]
def latest_cost(rows,store,ing):
 p=sorted([r for r in rows if r["source"]=="erp" and r["store"]==store and r["ingredient"]==ing and r["date"]<=AS_OF.isoformat()],key=lambda r:(r["date"],r["id"]))
 return (D(p[-1]["unit_cost"]),p[-1]) if p else (None,None)
def cost_of(rows,store,dish):
 total=Decimal(0); refs=[]
 for ing,req in DISHES[dish][2].items():
  cost,row=latest_cost(rows,store,ing)
  if cost is None:return None,[]
  total+=cost*D(req);refs.append(key(row))
 return total,refs
def metrics(rows,store="all",days=30):
 start=(AS_OF-timedelta(days=days-1)).isoformat()
 selected=[r for r in rows if r["source"]=="pos" and (store=="all" or r["store"]==store) and start<=r["date"]<=AS_OF.isoformat()]
 total=Decimal(0);cost=Decimal(0);unpriced=0; qty=0; trend=defaultdict(lambda:Decimal(0)); stores=defaultdict(lambda:{"revenue":Decimal(0),"cost":Decimal(0),"qty":0,"unpriced":0})
 for r in selected:
  rev=D(r["revenue"]);total+=rev;qty+=r["qty"];trend[r["date"]]+=rev
  g=stores[r["store"]];g["revenue"]+=rev;g["qty"]+=r["qty"]
  unit,_=cost_of(rows,r["store"],r["dish"])
  if unit is not None:cost+=unit*r["qty"];g["cost"]+=unit*r["qty"]
  else:unpriced+=1;g["unpriced"]+=1
 def margin(a,b,c):return rounded((a-b)/a*100) if a>0 and not c else None
 out=[{"store":s,"name":STORES[s],"revenue":rounded(v["revenue"]),"qty":v["qty"],"cost":rounded(v["cost"]),"margin":margin(v["revenue"],v["cost"],v["unpriced"])} for s,v in stores.items()]
 future=[r for r in rows if r["source"]=="crm" and r["status"]=="confirmed" and (store=="all" or r["store"]==store) and AS_OF.isoformat()<=r["event_date"]<=(AS_OF+timedelta(days=7)).isoformat()]
 ads=[r for r in rows if r["source"]=="marketing" and (store=="all" or r["store"]==store) and start<=r["date"]<=AS_OF.isoformat()]
 spend=sum(D(r["spend"]) for r in ads); attributed=sum(D(r["attributed_revenue"]) for r in ads)
 return {"as_of":AS_OF.isoformat(),"days":days,"revenue":rounded(total),"cost":rounded(cost),"margin":margin(total,cost,unpriced),"qty":qty,"unpriced":unpriced,"banquet_tables":sum(r["tables"] for r in future),"marketing_spend":rounded(spend),"marketing_roas":rounded(attributed/spend) if spend else None,"stores":sorted(out,key=lambda x:-x["revenue"]),"trend":[{"date":(AS_OF-timedelta(days=k)).isoformat(),"revenue":rounded(trend[(AS_OF-timedelta(days=k)).isoformat()])} for k in range(days-1,-1,-1)]}
def infer(rows,states=None):
 states=states or {};result=[]
 def add(rule,s,suffix,title,detail,severity,evidence,affects,values):
  rid=f"{rule}:{s}:{suffix}"
  state=states.get(rid,{})
  result.append(dict(id=rid,rule=rule,rule_name=RULES[rule][0],store=s,store_name=STORES[s],title=title,detail=detail,severity=severity,evidence=list(dict.fromkeys(evidence)),affects=affects,values=values,status=state.get("status","pending"),note=state.get("note",""),updated=state.get("updated","")))
 for s in STORES:
  local=[r for r in rows if r["store"]==s]
  for ing,(name,_,_) in INGREDIENTS.items():
   buys=sorted([r for r in local if r["source"]=="erp" and r["ingredient"]==ing and r["date"]<=AS_OF.isoformat()],key=lambda r:(r["date"],r["id"]))
   if len(buys)>=2:
    last=buys[-1];old=buys[:-1];base=sum(D(r["unit_cost"]) for r in old)/len(old)
    if base>0 and D(last["unit_cost"])/base>Decimal("1.15"):
     pct=rounded((D(last["unit_cost"])/base-1)*100)
     add("R01",s,ing,f"{name}采购价格上涨",f"最新 ¥{last['unit_cost']}/kg，历史单笔均价 ¥{rounded(base)}/kg（+{pct}%）；核查采购规格及合同。","high",[key(x) for x in buys],[ing],{"change_pct":pct,"latest":last["unit_cost"],"baseline":rounded(base)})
  for dish,(name,_,recipe) in DISHES.items():
   sales=[r for r in local if r["source"]=="pos" and r["dish"]==dish and (AS_OF-timedelta(days=6)).isoformat()<=r["date"]<=AS_OF.isoformat()]
   rev=sum(D(r["revenue"]) for r in sales);qty=sum(r["qty"] for r in sales)
   cost,refs=cost_of(rows,s,dish)
   if rev>0 and cost is not None:
    ratio=(rev-cost*qty)/rev*100
    if ratio<45:
     add("R02",s,dish,f"{name}食材毛利率偏低",f"近7日净销售 ¥{rounded(rev):,.2f}，按最新采购价估算食材成本 ¥{rounded(cost*qty):,.2f}，毛利率 {rounded(ratio)}%；未含人工、房租及损耗。","high" if ratio<30 else "medium",[key(x) for x in sales]+refs,[dish,*recipe],{"margin_pct":rounded(ratio),"revenue":rounded(rev),"estimated_cost":rounded(cost*qty)})
  demand=defaultdict(lambda:Decimal(0));refs=defaultdict(list);affected=defaultdict(set)
  for b in local:
   if b["source"]=="crm" and b["status"]=="confirmed" and AS_OF.isoformat()<=b["event_date"]<=(AS_OF+timedelta(days=7)).isoformat():
    for ing,q in DISHES[b["dish"]][2].items():
     demand[ing]+=D(q)*b["dish_qty"];refs[ing].append(key(b));affected[ing].add(b["dish"])
  for ing,qty in demand.items():
   lots=[r for r in local if r["source"]=="wms" and r["ingredient"]==ing and r["expiry"]>=AS_OF.isoformat()]
   avail=sum(D(r["qty_kg"]) for r in lots)
   if qty>avail:
    add("R03",s,ing,f"{INGREDIENTS[ing][0]}宴会备料缺口",f"未来7日已确认预订需 {rounded(qty)}kg，在手未过期库存 {rounded(avail)}kg，缺口 {rounded(qty-avail)}kg；需核查在途及预留库存。","high",refs[ing]+[key(r) for r in lots],[ing,*sorted(affected[ing])],{"demand_kg":rounded(qty),"available_kg":rounded(avail),"shortage_kg":rounded(qty-avail)})
  for r in local:
   if r["source"]=="wms" and AS_OF.isoformat()<=r["expiry"]<=(AS_OF+timedelta(days=3)).isoformat() and r["qty_kg"]>0:
    left=(date.fromisoformat(r["expiry"])-AS_OF).days
    add("R04",s,r["id"],f"{INGREDIENTS[r['ingredient']][0]}库存临期",f"批次 {r['id']} 剩余 {r['qty_kg']}kg，{left}天后到期；复核批次并按先进先出管理。","medium",[key(r)],[r["ingredient"]],{"days_left":left,"qty_kg":r["qty_kg"]})
  latest={}
  for r in local:
   if r["source"]=="iot" and r["observed_at"][:10]<=AS_OF.isoformat():
    old=latest.get(r["device"])
    if not old or (r["observed_at"],r["id"])>(old["observed_at"],old["id"]):latest[r["device"]]=r
  for dev,r in latest.items():
   if r["temp_c"]>8:
    add("R05",s,dev,"冷藏设备温度待复核",f"{dev} 最近观测 {r['temp_c']}℃，超过演示阈值 8℃。请使用经校准仪器复测；不据此认定食品安全。","high",[key(r)],[dev],{"temp_c":r["temp_c"]})
 return sorted(result,key=lambda x:(x["status"]=="closed",x["severity"]!="high",x["rule"],x["store"],x["id"]))
def graph(rows,risks):
 nodes={};edges=[]
 def node(id,typ,label,**attrs):nodes[id]={"id":id,"type":typ,"label":label,"attrs":attrs}
 def edge(a,rel,b,**attrs):
  if a not in nodes or b not in nodes:raise ValueError(f"孤立边：{a} {rel} {b}")
  valid_from,valid_to,_=RELATIONS[rel]
  if valid_from!="*" and nodes[a]["type"]!=valid_from or valid_to!="*" and nodes[b]["type"]!=valid_to:raise ValueError("关系类型违反本体")
  edges.append({"from":a,"to":b,"rel":rel,"label":RELATIONS[rel][2],"attrs":attrs})
 for s,label in STORES.items():node(s,"Store",label)
 for i,(name,base,_) in INGREDIENTS.items():node(i,"Ingredient",name,unit="kg")
 for v,name in SUPPLIERS.items():node(v,"Supplier",name)
 for i,v in SUPPLY.items():edge(v,"supplies",i)
 for d,(name,price,recipe) in DISHES.items():
  node(d,"Dish",name,unit_price=price);node("REC-"+d,"Recipe",name+"配方");edge(d,"hasRecipe","REC-"+d)
  for i,q in recipe.items():edge("REC-"+d,"requires",i,kg_per_serving=q)
 for s in STORES:node("FRIDGE-"+s,"Device",STORES[s]+" 冷藏设备");edge(s,"hasDevice","FRIDGE-"+s)
 for r,texts in RULES.items():node(r,"Rule",texts[0],description=texts[1])
 for d in documents():
  node(d["id"],"Policy",d["label"],source=d["file"],text=d["text"]);
  for r in d["rules"]:edge(d["id"],"governs",r)
 seen=set()
 typemap={"pos":"Sale","erp":"Purchase","wms":"Stock","crm":"Banquet","iot":"Reading","marketing":"Campaign"}
 for r in rows:
  id=key(r);s=r["store"];src=r["source"]
  node(id,typemap[src],r["id"],**{k:v for k,v in r.items() if k!="id"})
  edge(id,"atStore",s)
  if src=="pos":
   edge(id,"saleOf",r["dish"]); k=(s,r["dish"])
   if k not in seen:edge(s,"sells",r["dish"]);seen.add(k)
  if src=="erp":edge(id,"purchaseOf",r["ingredient"]);edge(id,"fromSupplier",r["supplier"])
  if src=="wms":edge(id,"stockOf",r["ingredient"])
  if src=="crm":edge(id,"booksDish",r["dish"])
  if src=="iot":edge(id,"observedBy",r["device"])
 for r in risks:
  id=r["id"];node(id,"Risk",r["title"],severity=r["severity"],status=r["status"]);edge(id,"derivedBy",r["rule"]);edge(id,"atStore",r["store"])
  for x in r["affects"]:edge(id,"affects",x)
  for x in r["evidence"]:edge(id,"evidencedBy",x)
 return nodes,edges
def neighborhood(nodes,edges,focus,depth=2,limit=48):
 if focus not in nodes:raise ValueError("未知实体")
 adj=defaultdict(list)
 for e in edges:
  adj[e["from"]].append(e["to"]);adj[e["to"]].append(e["from"])
 primary={"Store","Dish","Recipe","Ingredient","Supplier","Device","Risk","Rule","Banquet","Policy"}
 selected={focus:0};q=deque([focus])
 while q and len(selected)<limit:
  a=q.popleft();d=selected[a]
  if d>=depth:continue
  for b in sorted(set(adj[a]),key=lambda b:(nodes[b]["type"] not in primary,b)):
   if b not in selected:
    selected[b]=d+1;q.append(b)
    if len(selected)>=limit:break
 return {"focus":focus,"total_nodes":len(nodes),"total_edges":len(edges),"nodes":[dict(nodes[n],distance=d) for n,d in selected.items()],"edges":[e for e in edges if e["from"] in selected and e["to"] in selected]}
def ontology_ttl():
 lines=['@prefix ex: <https://example.org/restaurant-demo#> .','@prefix owl: <http://www.w3.org/2002/07/owl#> .','@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .','@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .','ex:RestaurantOntology a owl:Ontology .','']
 for cls,(label,desc,_) in CLASSES.items():lines.append(f'ex:{cls} a owl:Class ; rdfs:label {json.dumps(label,ensure_ascii=False)}@zh ; rdfs:comment {json.dumps(desc,ensure_ascii=False)}@zh .')
 for rel,(a,b,label) in RELATIONS.items():
  parts=[f'ex:{rel} a owl:ObjectProperty',f'rdfs:label {json.dumps(label,ensure_ascii=False)}@zh']
  if a!="*":parts.append(f"rdfs:domain ex:{a}")
  if b!="*":parts.append(f"rdfs:range ex:{b}")
  lines.append(" ; ".join(parts)+" .")
 for a in sorted({a for v in CLASSES.values() for a in v[2]}|{"kg_per_serving","source","origin","loaded","store","text","status","severity","description","dish","ingredient","supplier","device","revenue","event_date","observed_at","rules"}):
  lines.append(f'ex:{a} a owl:DatatypeProperty .')
 return "\n".join(lines)+"\n"
def graph_ttl(nodes,edges):
 from urllib.parse import quote
 def uri(id):return f'<https://example.org/restaurant-demo/entity/{quote(id,safe="")}>'
 lines=[ontology_ttl()]
 def literal(v):
  if isinstance(v,bool):return str(v).lower()
  if isinstance(v,(int,float)):return str(v)
  return json.dumps(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False),ensure_ascii=False)
 for id,n in nodes.items():
  parts=[f'{uri(id)} a ex:{n["type"]}',f'rdfs:label {literal(n["label"])}@zh']
  parts += [f'ex:{k} {literal(v)}' for k,v in n["attrs"].items() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",k)]
  lines.append(" ; ".join(parts)+" .")
 for e in edges:
  lines.append(f'{uri(e["from"])} ex:{e["rel"]} {uri(e["to"])} .')
  if e["attrs"]:
   lines.append(f'[ a owl:Axiom ; owl:annotatedSource {uri(e["from"])} ; owl:annotatedProperty ex:{e["rel"]} ; owl:annotatedTarget {uri(e["to"])} ; '+" ; ".join(f'ex:{k} {literal(v)}' for k,v in e["attrs"].items())+' ] .')
 return "\n".join(lines)+"\n"
