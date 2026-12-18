"""Run from the app directory with PYTHONPATH=. python scripts/check_long.py."""
from streamlit.testing.v1 import AppTest
import os
a=AppTest.from_file(os.path.abspath('app.py'),default_timeout=100)
a.session_state['page']='Markedsoversikt'
a.run()
def check():
 assert not a.exception,a.exception
def click(label):
 next(x for x in a.button if x.label==label).click().run()
 check()
click("Prøv med syntetiske testdata")
click("Porteføljebygger")
a.session_state["market_snapshot"]["_long55"]=("old",{"legacy":True})
a.segmented_control(key="plan_path").set_value("Langsiktig").run()
check()
for horizon in (252,126,63):
 a.selectbox(key="long_h").select(horizon).run()
 check()
 print(horizon,[m.value for m in a.metric], [i.value for i in a.info][:2])
 assert any(m.label=="Slo indeks" for m in a.metric)
click("Vis dekningsrapport")
assert any("mulige hull" in x.value for x in a.markdown)
