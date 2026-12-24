from pathlib import Path
import os, json, urllib.request
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from contextlib import asynccontextmanager
import engine, storage, knowledge
from model import *
BASE=Path(__file__).parent
@asynccontextmanager
async def lifespan(app):
 storage.init()
 yield
app=FastAPI(title="餐饮企业知识中枢 · 独立演示",version="1.0.0",lifespan=lifespan)
app.mount("/static",StaticFiles(directory=BASE/"web"),name="static")
@app.get("/",response_class=HTMLResponse)
def home():return (BASE/"web/index.html").read_text(encoding="utf-8")
def snapshot():
 rows=storage.records();risks=engine.infer(rows,storage.states());return rows,risks
def check_store(store):
 if store!="all" and store not in STORES:raise HTTPException(400,"未知经营单元")
@app.get("/api/overview")
def overview(store:str="all",days:int=Query(30,ge=7,le=30)):
 check_store(store);rows,risks=snapshot()
 scoped=[r for r in risks if store=="all" or r["store"]==store]
 n,e=engine.graph(rows,risks)
 return dict(metrics=engine.metrics(rows,store,days),risks=scoped,graph={"nodes":len(n),"edges":len(e)},stores=STORES,as_of=AS_OF.isoformat(),sources=SRC_CN)
@app.get("/api/ontology")
def ontology():
 return {"classes":[{"id":k,"label":v[0],"description":v[1],"attributes":v[2]} for k,v in CLASSES.items()],"relations":[{"id":k,"from":v[0],"to":v[1],"label":v[2]} for k,v in RELATIONS.items()],"rules":[{"id":k,"label":v[0],"description":v[1]} for k,v in RULES.items()]}
@app.get("/api/ontology.ttl",response_class=PlainTextResponse)
def ontology_export():return engine.ontology_ttl()
@app.get("/api/graph.ttl",response_class=PlainTextResponse)
def graph_export():
 rows,risks=snapshot();return engine.graph_ttl(*engine.graph(rows,risks))
@app.get("/api/graph")
def graph(focus:str="D03",depth:int=Query(2,ge=1,le=2)):
 rows,risks=snapshot();n,e=engine.graph(rows,risks)
 try:return engine.neighborhood(n,e,focus,depth)
 except ValueError as ex:raise HTTPException(404,str(ex))
@app.get("/api/entities")
def entities(q:str=""):
 rows,risks=snapshot();n,e=engine.graph(rows,risks)
 result=[{"id":k,"label":v["label"],"type":v["type"]} for k,v in n.items() if q.lower() in (k+" "+v["label"]+" "+v["type"]).lower()]
 return sorted(result,key=lambda x:(x["type"] in ("Sale","Purchase","Stock","Reading","Campaign"),x["id"]))[:80]
@app.get("/api/evidence")
def evidence(id:str):
 rows,risks=snapshot();n,e=engine.graph(rows,risks)
 if id not in n:raise HTTPException(404,"未找到证据")
 return n[id]
@app.get("/api/sources")
def sources():
 rows=storage.records()
 return [{"id":s,"label":SRC_CN[s],"rows":sum(r["source"]==s for r in rows),"schema":SCHEMAS[s],"aliases":aliases(s),"sample":next((r for r in rows if r["source"]==s),None)} for s in SCHEMAS]
@app.get("/api/template/{source}",response_class=PlainTextResponse)
def template(source:str):
 if source not in SCHEMAS:raise HTTPException(404,"未知数据源")
 return PlainTextResponse("\ufeff"+storage.template(source),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename={source}_template.csv"})
class ImportRequest(BaseModel):
 source:str
 csv:str
@app.post("/api/import")
def import_data(req:ImportRequest):
 try:return storage.import_csv(req.source,req.csv)
 except ValueError as e:raise HTTPException(400,str(e))
class ReviewRequest(BaseModel):
 id:str
 status:str
 note:str
@app.post("/api/review")
def review(req:ReviewRequest):
 _,risks=snapshot()
 if not any(r["id"]==req.id for r in risks):raise HTTPException(404,"异常不存在")
 try:storage.set_state(req.id,req.status,req.note)
 except ValueError as e:raise HTTPException(400,str(e))
 return {"ok":True}
@app.get("/api/knowledge")
def knowledge_search(q:str=""):
 return {"documents":knowledge.documents(),"matches":knowledge.retrieve(q) if q.strip() else []}
@app.get("/api/audit")
def audit():return storage.audit()
class AskRequest(BaseModel):
 question:str
 store:str="all"
 use_ollama:bool=False
@app.post("/api/agent")
def agent(req:AskRequest):
 check_store(req.store)
 q=req.question.strip()
 if not q or len(q)>400:raise HTTPException(400,"问题长度需为 1—400 字")
 rows,risks=snapshot();scoped=[r for r in risks if req.store=="all" or r["store"]==req.store]
 rules=[]
 for kws,rule in [(("宴会","备料","缺货","库存缺口","生产计划"),"R03"),(("毛利","利润","成本"),"R02"),(("采购","涨价","价格"),"R01"),(("临期","到期"),"R04"),(("温度","冷链","设备"),"R05")]:
  if any(k in q for k in kws):rules.append(rule)
 overview_intent=any(k in q for k in ("经营","总览","异常","风险","日报","营业","收入"))
 policy_intent=any(k in q for k in ("制度","SOP","sop","文档","标准","依据","流程"))
 if not rules and not overview_intent and not policy_intent:
  return {"answer":"当前演示仅支持经营总览、采购价格、食材毛利、宴会备料、批次临期和设备温度。请选择这些场景之一。","risks":[],"trace":[{"name":"意图路由","result":"未匹配已授权工具，未执行其他操作"}],"mode":"规则工具模式","evidence":[],"citations":[]}
 filtered=[r for r in scoped if not rules or r["rule"] in rules] if (rules or overview_intent) else []
 citations=knowledge.retrieve(q,rules or (list(RULES) if overview_intent else None))
 m=engine.metrics(rows,req.store,30)
 trace=[{"name":"意图路由","result":"选择规则工具："+("、".join(RULES[r][0] for r in rules) if rules else "经营总览")},
 {"name":"数据查询 Agent","result":f"限定经营单元：{STORES.get(req.store,'全部')}；模拟基准日 {AS_OF.isoformat()}"},
 {"name":"知识图谱 Agent","result":"关联经营对象、菜品配方、原料、采购、库存与设备证据"},
 {"name":"规则推理 Agent","result":f"命中 {len(filtered)} 条规则异常（含已复核）"},
 {"name":"报告 Agent","result":"输出可追溯证据；仅建议人工复核，不执行采购或设备控制"}]
 summary=f"截至模拟日期 {AS_OF.isoformat()}，近30日净销售额 ¥{m['revenue']:,.2f}，估算食材毛利率 {m['margin']}%。" if overview_intent else ""
 if policy_intent and not rules and not overview_intent:
  summary="以下为模拟制度文档的检索结果，非真实企业政策。"
 summary+=f"本次查询命中 {len(filtered)} 条异常，其中 {sum(r['status']!='closed' for r in filtered)} 条未关闭。"
 if filtered:summary+="\n"+"\n".join(f"{i+1}. {r['store_name']}：{r['title']}。{r['detail']}" for i,r in enumerate(filtered[:8]))
 else:summary+="\n未命中当前演示规则；不代表没有其他风险。"
 mode="规则工具模式"; note=None
 model=os.getenv("RESTAURANT_OLLAMA_MODEL")
 if req.use_ollama:
  if not model:note="未配置 RESTAURANT_OLLAMA_MODEL，已使用离线规则工具。"
  else:
   try:
    prompt="仅将下列已经计算的模拟业务结果整理成简明人工复核建议。不可改写数字、编造证据或执行操作。\n"+summary
    body=json.dumps({"model":model,"messages":[{"role":"user","content":prompt}],"stream":False}).encode()
    request=urllib.request.Request("http://127.0.0.1:11434/api/chat",data=body,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(request,timeout=20) as response:advice=json.load(response)["message"]["content"]
    note="本地模型建议（未经核实，不替代规则结果）：\n"+str(advice)[:2000];mode="规则结果 + Ollama 建议"
   except Exception:note="本地模型不可用，规则结果不受影响。"
 return {"answer":summary,"risks":filtered,"trace":trace,"mode":mode,"note":note,"citations":citations,"evidence":list(dict.fromkeys(x for r in filtered for x in r["evidence"]))[:40]}
if __name__=="__main__":
 import uvicorn
 uvicorn.run(app,host="127.0.0.1",port=8000)
