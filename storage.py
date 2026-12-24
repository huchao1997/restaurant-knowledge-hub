import csv, io, json, sqlite3, os
from pathlib import Path
from datetime import datetime, timezone
from model import seed_records, SCHEMAS, normalize, raw_record
DB=Path(os.getenv("RESTAURANT_DB","runtime/demo.sqlite3"))
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def connect():
 DB.parent.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(DB,timeout=10);c.row_factory=sqlite3.Row
 c.execute("PRAGMA journal_mode=WAL")
 return c
def init():
 with connect() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS records(source TEXT NOT NULL,id TEXT NOT NULL,payload TEXT NOT NULL,loaded TEXT NOT NULL, origin TEXT NOT NULL, PRIMARY KEY(source,id));
  CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, action TEXT NOT NULL, details TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS risk_state(id TEXT PRIMARY KEY, status TEXT NOT NULL,note TEXT NOT NULL, updated TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);""")
  if not c.execute("SELECT 1 FROM meta WHERE key='seeded'").fetchone():
   c.executemany("INSERT INTO records VALUES(?,?,?,?,?)",[(s,d["id"],json.dumps(d,ensure_ascii=False),now(),"seed:synthetic") for s,d in seed_records()])
   c.execute("INSERT INTO meta VALUES('seeded','yes')")
   c.execute("INSERT INTO audit(ts,action,details) VALUES(?,?,?)",(now(),"初始化","模拟数据初始化"))
def records():
 with connect() as c:
  out=[]
  for r in c.execute("SELECT * FROM records ORDER BY source,id"):
   d=json.loads(r["payload"]);d.update(source=r["source"],origin=r["origin"],loaded=r["loaded"]);out.append(d)
  return out
def states():
 with connect() as c:return {r["id"]:dict(r) for r in c.execute("SELECT * FROM risk_state")}
def audit():
 with connect() as c:return [dict(r) for r in c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 100")]
def import_csv(source, content):
 if source not in SCHEMAS:raise ValueError("未知数据源")
 if len(content)>500000:raise ValueError("CSV 超过 500 KB")
 reader=csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
 if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)) or set(reader.fieldnames)!=set(SCHEMAS[source]):raise ValueError("表头与模板不一致")
 validated=[]
 for i,r in enumerate(reader,2):
  if i>2001:raise ValueError("最多 2000 行")
  try:validated.append(normalize(source,r))
  except (ValueError,TypeError) as e:raise ValueError(f"第 {i} 行：{e}") from e
 if not validated:raise ValueError("没有数据行")
 inserts=duplicates=0
 with connect() as c:
  c.execute("BEGIN IMMEDIATE")
  for d in validated:
   old=c.execute("SELECT payload FROM records WHERE source=? AND id=?",(source,d["id"])).fetchone()
   if old:
    if json.loads(old["payload"])!=d:raise ValueError(f"单号 {d['id']} 已存在但内容不同，需人工确认；整批取消")
    duplicates+=1;continue
   c.execute("INSERT INTO records VALUES(?,?,?,?,?)",(source,d["id"],json.dumps(d,ensure_ascii=False),now(),"csv:manual"));inserts+=1
  c.execute("INSERT INTO audit(ts,action,details) VALUES(?,?,?)",(now(),"数据导入",f"{source}：新增 {inserts}，重复 {duplicates}"))
 return {"inserted":inserts,"duplicates":duplicates}
def set_state(risk_id,status,note):
 if status not in ("pending","reviewing","closed"):raise ValueError("非法状态")
 if not note.strip() or len(note)>500:raise ValueError("请输入 1—500 字复核说明")
 with connect() as c:
  c.execute("INSERT INTO risk_state VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,note=excluded.note,updated=excluded.updated",(risk_id,status,note,now()))
  c.execute("INSERT INTO audit(ts,action,details) VALUES(?,?,?)",(now(),"异常复核",f"{risk_id} → {status}：{note}"))
def template(source):
 fields=list(SCHEMAS[source]);s=io.StringIO();w=csv.DictWriter(s,fieldnames=fields);w.writeheader()
 # template sample uses existing row, safe idempotent
 for src,d in seed_records():
  if src==source:w.writerow(raw_record(src,d));break
 return s.getvalue()
