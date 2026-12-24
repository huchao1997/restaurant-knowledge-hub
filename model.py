"""Demo ontology, source schemas, deterministic data and canonical validation."""
from datetime import date, timedelta, datetime
from decimal import Decimal, InvalidOperation
from collections import defaultdict
AS_OF = date(2026,12,24)
STORES = {"S01":"合肥示范餐厅 A", "S02":"南京示范宴会中心 B", "S03":"合肥示范食品工坊 C", "S04":"合肥示范酒店 D"}
DISHES = {"D01":("红烧鱼",68,{"I01":.6,"I02":.08}),"D02":("招牌肉包",12,{"I03":.12,"I04":.08}),"D03":("宴会牛肉",98,{"I05":.45,"I02":.06}),"D04":("时蔬",28,{"I06":.35,"I02":.03})}
INGREDIENTS = {"I01":("鱼",32,1),"I02":("调味料",15,1),"I03":("面粉",5,1),"I04":("猪肉",24,1),"I05":("牛肉",62,1),"I06":("青菜",8,1)}
SUPPLIERS={"V01":"示范水产供应商","V02":"示范粮油供应商","V03":"示范肉品供应商"}
SUPPLY={"I01":"V01","I02":"V02","I03":"V02","I04":"V03","I05":"V03","I06":"V02"}
CLASSES = {
 "Store":("经营单元","门店/宴会/酒店/食品工坊",["id","name","business_type"]),
 "Dish":("菜品/食品","可销售的标准品",["id","name","unit_price"]),
 "Ingredient":("原料","统一为 kg 的原料主数据",["id","name","unit"]),
 "Supplier":("供应商","供货主体",["id","name"]),
 "Recipe":("标准配方","菜品单份原料用量",["id","name"]),
 "Sale":("销售记录","门店商品日汇总（模拟）",["date","qty","net_revenue"]),
 "Purchase":("采购记录","批次原料采购",["date","qty_kg","unit_cost"]),
 "Stock":("库存批次","门店在手量及到期日",["qty_kg","expiry"]),
 "Banquet":("宴会预订","已确认未来预订",["event_date","tables","dish_qty"]),
 "Device":("冷链设备","与经营单元关联的设备",["id","name"]),
 "Reading":("设备观测","温度观测数据",["observed_at","temp_c"]),
 "Campaign":("营销活动","营销活动与销售渠道",["date","spend","attributed_revenue"]),
 "Policy":("制度文档","模拟 SOP 非结构化文档",["id","label","source"]),
 "Rule":("业务规则","可配置业务规则；非企业真实制度",["id","description"]),
 "Risk":("异常事件","规则推理得出的待复核事项",["id","severity","status"]),
}
RELATIONS = {
 "sells":("Store","Dish","经营商品"),"hasRecipe":("Dish","Recipe","使用配方"),"requires":("Recipe","Ingredient","依赖原料"),
 "supplies":("Supplier","Ingredient","供应原料"),"atStore":("*","Store","所属经营单元"),
 "saleOf":("Sale","Dish","销售商品"),"purchaseOf":("Purchase","Ingredient","采购原料"),"fromSupplier":("Purchase","Supplier","来自供应商"),
 "stockOf":("Stock","Ingredient","库存原料"),"booksDish":("Banquet","Dish","预订菜品"),
 "hasDevice":("Store","Device","拥有设备"),"observedBy":("Reading","Device","来自设备"),
 "governs":("Policy","Rule","规则来源"),
 "derivedBy":("Risk","Rule","由规则推导"),"affects":("Risk","*","影响对象"),"evidencedBy":("Risk","*","来源证据"),
}
RULES = {
 "R01":("采购价格波动","最近一次采购单价比历史均价高 15%（演示阈值）"),
 "R02":("菜品毛利预警","销售净额减估算配方成本，毛利率低于 45%（仅食材口径）"),
 "R03":("宴会备料不足","未来 7 天已确认宴会配方需求超过未过期库存"),
 "R04":("库存批次临期","未过期批次距离到期不超过 3 天且库存大于零"),
 "R05":("设备温度异常","指定冷藏设备单次观测超过演示阈值 8℃；须人工复核"),
}
SCHEMAS = {
 "pos":{"外部单号":"id","门店编码":"store","日期":"date","商品编码":"dish","销售份数":"qty","净销售额":"revenue"},
 "erp":{"采购单号":"id","门店编码":"store","日期":"date","物料编码":"ingredient","供应商编码":"supplier","采购公斤":"qty_kg","单价":"unit_cost"},
 "wms":{"库存单号":"id","门店编码":"store","物料编码":"ingredient","在手公斤":"qty_kg","到期日":"expiry"},
 "crm":{"宴会单号":"id","门店编码":"store","宴会日期":"event_date","桌数":"tables","商品编码":"dish","订餐份数":"dish_qty","状态":"status"},
 "iot":{"观测单号":"id","门店编码":"store","设备编码":"device","采集时间":"observed_at","温度":"temp_c"},
 "marketing":{"活动单号":"id","门店编码":"store","日期":"date","费用":"spend","归因销售额":"attributed_revenue"},
}
SRC_CN={"pos":"POS 收银","erp":"ERP 采购","wms":"WMS 库存","crm":"CRM 宴会","iot":"IoT 设备","marketing":"营销平台"}
# source aliases are intentionally different; this is the MDM crosswalk
def aliases(source):
 return {f"{source.upper()}-{s}":s for s in STORES}
def amount(v, nonnegative=True):
 try:
  x=Decimal(str(v))
  if not x.is_finite() or abs(x)>Decimal("1000000000") or (nonnegative and x<0):raise ValueError()
  return float(x)
 except (InvalidOperation,ValueError,TypeError): raise ValueError("数值无效或超出范围")
def text(v,max_len=80):
 s=str(v or "").strip()
 if not s or len(s)>max_len: raise ValueError("必填字段为空或过长")
 return s
def valid_date(v):
 return date.fromisoformat(text(v)).isoformat()
def member(v, catalog):
 s=text(v)
 if s not in catalog:raise ValueError(f"无主数据映射：{s}")
 return s
def integer(v):
 x=amount(v)
 if x!=int(x):raise ValueError("数量必须为整数")
 return int(x)
def normalize(source, raw):
 schema=SCHEMAS[source]
 if set(raw)!=set(schema): raise ValueError("列名必须与模板完全一致")
 d={target:raw[col] for col,target in schema.items()}
 d["id"]=text(d["id"]);d["store"]=member(d["store"],aliases(source))
 d["store"]=aliases(source)[d["store"]]
 for k in ("date","expiry","event_date"):
  if k in d:d[k]=valid_date(d[k])
 for k,c in (("dish",DISHES),("ingredient",INGREDIENTS),("supplier",SUPPLIERS)):
  if k in d:d[k]=member(d[k],c)
 for k in ("qty","tables","dish_qty"):
  if k in d:d[k]=integer(d[k])
 for k in ("qty_kg","unit_cost","revenue","spend","attributed_revenue"):
  if k in d:d[k]=amount(d[k])
 if source=="crm":d["status"]=member(d["status"],{"confirmed","cancelled","pending"})
 if source=="iot":
  d["device"]=text(d["device"])
  if d["device"]!=f"FRIDGE-{d['store']}":raise ValueError("设备与门店映射不一致")
  d["observed_at"]=datetime.fromisoformat(text(d["observed_at"])).isoformat()
  d["temp_c"]=amount(d["temp_c"],False)
  if not -80<=d["temp_c"]<=100:raise ValueError("温度超出模拟设备范围")
 return d
def raw_record(source, canonical):
 d=canonical.copy();d["store"]=f"{source.upper()}-{d['store']}"
 return {col:d[k] for col,k in SCHEMAS[source].items()}
def seed_records():
 records=[]
 def add(src, **kw):records.append((src,normalize(src,raw_record(src,kw))))
 for s_idx,s in enumerate(STORES):
  for day in range(30):
   dt=(AS_OF-timedelta(days=29-day)).isoformat()
   dishes=list(DISHES) if s in ("S01","S02") else ["D02","D04"] if s=="S03" else ["D01","D04"]
   for j,d in enumerate(dishes):
    qty=21+s_idx*7+j*9+(day*7+s_idx*3)%23
    price=DISHES[d][1]
    if s=="S02" and d=="D03" and day>=23:price=53
    add("pos",id=f"P-{s}-{day:02d}-{d}",store=s,date=dt,dish=d,qty=qty,revenue=round(qty*price*.96,2))
  for i,(name,price,_) in INGREDIENTS.items():
   for w,n in enumerate((28,14,1)):
    p=price*(1+0.03*w)
    if s=="S02" and i=="I05" and w==2:p=90
    add("erp",id=f"E-{s}-{i}-{w}",store=s,date=(AS_OF-timedelta(days=n)).isoformat(),ingredient=i,supplier=SUPPLY[i],qty_kg=100+w*20,unit_cost=round(p,2))
   qty=12 if s=="S02" and i=="I05" else 90
   expiry=AS_OF+timedelta(days=2 if i=="I01" and s=="S01" else 12)
   add("wms",id=f"W-{s}-{i}",store=s,ingredient=i,qty_kg=qty,expiry=expiry.isoformat())
  for d in range(7):
   add("iot",id=f"T-{s}-{d}",store=s,device=f"FRIDGE-{s}",observed_at=f"{(AS_OF-timedelta(days=6-d)).isoformat()}T09:00:00",temp_c=10.6 if s=="S01" and d==6 else 4.1+(d%3)*.6)
  for w in range(3):
   add("marketing",id=f"M-{s}-{w}",store=s,date=(AS_OF-timedelta(days=w*7)).isoformat(),spend=800+s_idx*100,attributed_revenue=3200+w*500)
 add("crm",id="B-S02-01",store="S02",event_date=(AS_OF+timedelta(days=3)).isoformat(),tables=32,dish="D03",dish_qty=320,status="confirmed")
 add("crm",id="B-S01-01",store="S01",event_date=(AS_OF+timedelta(days=4)).isoformat(),tables=12,dish="D01",dish_qty=120,status="confirmed")
 add("crm",id="B-S02-02",store="S02",event_date=(AS_OF+timedelta(days=2)).isoformat(),tables=8,dish="D03",dish_qty=80,status="cancelled")
 return records
