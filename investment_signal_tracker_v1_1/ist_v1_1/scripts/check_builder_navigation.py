"""Run from the app directory with PYTHONPATH=. python scripts/check_builder_navigation.py."""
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
a.toggle(key="plan5_strict").set_value(True)
a.checkbox(key="plan5_corr").check().run()
a.slider(key="plan5_margin").set_value(.25)
a.slider(key="plan5_limit").set_value(.65)
a.multiselect(key="plan5_omit").select("DNB.OL").run()
check()
click('Signaler')
click('Porteføljebygger')
assert a.toggle(key="plan5_strict").value
assert a.slider(key="plan5_limit").value==.65
assert a.slider(key="plan5_margin").value==.25
assert a.multiselect(key="plan5_omit").value==['DNB.OL']
click("Gjenopprett standardvalg")
assert not a.toggle(key="plan5_strict").value
assert not a.checkbox(key="plan5_corr").value
assert not a.multiselect(key="plan5_omit").value
print("PASS")
for label,fee,rate in [("Nordnet Normal",79.,.049),("Nordnet Mini",29.,.15),("Simuler null kurtasje",0.,0.)]:
 click(label)
 assert a.number_input(key="plan5_fee").value==fee
 assert a.number_input(key="plan5_rate").value==rate
 assert a.number_input(key="plan5_spread").value==.15
print('Rates OK')
