"""Run with server listening at localhost:8911; optional playwright dependency."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import shutil
with sync_playwright() as p:
 print('chromium',p.chromium.executable_path)
 b=p.chromium.launch(executable_path=None,headless=True,args=['--no-sandbox'])
 page=b.new_page(viewport={'width':1440,'height':1000})
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8911/')
 page.get_by_text('¥768,873.6',exact=True).wait_for(timeout=10000)
 page.screenshot(path='docs/dashboard.png',full_page=True)
 page.get_by_text('知识图谱',exact=True).click()
 page.locator('#graph-canvas').wait_for()
 page.screenshot(path='docs/graph.png',full_page=False)
 page.get_by_text('智能分析 Agent',exact=True).click()
 page.get_by_text('宴会备料是否不足？',exact=True).click()
 page.get_by_text('牛肉宴会备料缺口',exact=True).first.wait_for()
 page.screenshot(path='docs/agent.png',full_page=False)
 page.get_by_text('异常预警',exact=True).click()
 page.get_by_text('查看 / 复核',exact=True).first.click()
 page.locator('#review-note').fill('测试复核记录')
 page.locator('#review-state').select_option('reviewing')
 page.locator('#review-save').click()
 page.get_by_text('处理中',exact=True).first.wait_for()
 page.get_by_text('数据融合',exact=True).click()
 page.locator('#import-btn').wait_for()
 page.get_by_text('映射详情',exact=True).first.click()
 page.get_by_text('外部字段 → 统一字段',exact=True).wait_for()
 page.locator('#close-detail').click()
 page.get_by_text('领域本体',exact=True).click()
 page.get_by_text('领域对象与属性',exact=True).wait_for()
 assert not errors,errors
 b.close()
 print('PASS dashboard, graph, agent, review, mappings, ontology')
