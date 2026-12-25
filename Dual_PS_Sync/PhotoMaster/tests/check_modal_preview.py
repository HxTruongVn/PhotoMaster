"""Standalone simulation. Run with python tests/check_modal_preview.py."""
import sys,types,os,runpy
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if os.getenv('MP_REAL'):
 import mediapipe
else:
 sys.modules['mediapipe']=types.SimpleNamespace()
for name in ['winreg','win32api','win32gui','win32event','win32con','winerror']:
 sys.modules[name]=types.SimpleNamespace(CreateMutex=lambda *a:1,GetLastError=lambda:0,ERROR_ALREADY_EXISTS=183)
from PySide6.QtWidgets import QApplication
import numpy as np
app=QApplication([])
mode=False
from photomaster.ui.window import StudioWindow as base
if not mode:
 from photomaster.photoshop.window import PhotoshopWindow as Window,PhotoshopBridge as bridge
 from photomaster.photoshop.websocket_server import _UxpWsServer
 for func in ('_start_ps_auto_launcher','_start_ps_f2_listener','_start_ps_lifecycle_watcher'):
    setattr(Window,func,lambda self:None)
 bridge.start_server=lambda **kw:None
 srv=_UxpWsServer.get()
 bridge.__init__=lambda self:None
else:
 from photomaster.standalone.window import StandaloneWindow as Window
 assert not any(k.startswith("photomaster.photoshop") for k in sys.modules)
import tempfile
test_profile=tempfile.TemporaryDirectory()
import photomaster.ui.preferences as preferences
preferences.location=lambda local: Path(test_profile.name)/'test.json'
w=Window()
w.show()
app.processEvents()
if not mode: srv._connected.set()
import tempfile,time,json
from PIL import Image
state=dict(bridge=2,id=0,count=0,name='')
calls=[]
w._finish_ps_view.__globals__["extract_preview_landmarks"]=lambda a:None
def execute(self,job,items,config,**kw):
 calls.append((job,items,config))
 if job=='open':
    assert items[0]=='open_src'
    state.update(id=51,count=1,name=Path(config['srcPath']).name)
 if job=='snapshot':
    assert config['expectedId']==state['id']!=0
    Image.new('RGB',(64,90),'red').save(config['backupPath'])
 return json.dumps(state)
bridge.run_pipeline=execute
def wait():
 for n in range(300):
    app.processEvents()
    if not w._preview_grabbing: return
    time.sleep(.01)
 raise AssertionError
w.load_active_ps_preview()
wait()
assert w.session.document_id==0
with tempfile.TemporaryDirectory() as tmp:
 src=Path(tmp)/'Ảnh số 1.psd'
 src.touch()
 __import__("PySide6.QtWidgets",fromlist=["QFileDialog"]).QFileDialog.getOpenFileNames=lambda *args:([str(src)],'')
 w._pick_preview_images()
 wait()
 assert w.filename.text()==src.name and w.session.document_id==51 and not w.session.paths
 assert [x[0] for x in calls]==['docinfo','docinfo','open','snapshot','docinfo'],calls
 state.update(id=52)
 srv.active_notice=(52,src.name)
 w._follow_ps()
 wait()
 assert w.session.document_id==52
 state.update(id=0,count=0,name='')
 srv.active_notice=(0,'')
 w._follow_ps()
 assert w.canvas.current==None and w.session.document_id==0
 w._bg_worker({'selected_source_paths':[]})
 wait()
 assert w.session.document_id==51
 assert sum(a[0]=='open' for a in calls)==2
 print('PASS: empty PS, immediate open, same-name tab change, last close, F2 when empty')
old=w.canvas.current
state.update(history=11)
srv.active_notice=(51,src.name)
w._last_notice=srv.active_notice
busy=[True]
def simulate(self,job,items,c,**opts):
 if job=='snapshot' and busy[0]:
    calls.append((job,items,c))
    raise RuntimeError('host is in a modal state')
 return execute(self,job,items,c,**opts)
bridge.run_pipeline=simulate
calls.clear()
w.load_active_ps_preview()
wait()
assert w._retry_at and w.canvas.current is old
w.run_process()
assert not w._running
for i in range(2):
 w._retry_at=0
 w._follow_ps()
 wait()
assert w._retry_delay==3
busy[0]=False
state.update(history=12)
w._retry_at=0
w._follow_ps()
wait()
assert w.canvas.current is not None and w._retry_at is None and w.session.document_state==12
assert all(j in {'snapshot','docinfo'} for j,_,_ in calls)
print('PASS blocked 3 times, automatic preview recovery same tab, no export, no reopen')
busy[0]=True
w.load_active_ps_preview()
wait()
state.update(id=77,name='new.psd')
srv.active_notice=(77,'new.psd')
busy[0]=False
w._follow_ps()
wait()
assert w.session.document_id==77 and w._retry_at is None
busy[0]=True
w.load_active_ps_preview()
wait()
srv.active_notice=(0,'')
w._follow_ps()
assert not w.session.document_id and w._retry_at is None
assert w.dpi_input.text()=='300'
print('PASS tab switch, close while waiting, DPI')
busy[0]=False
state.update(id=77,name='new.psd',history=41)
srv.active_notice=(77,'new.psd',41)
w._follow_ps()
wait()
assert w.session.sources.get((77,41)).path.is_file()
state.update(history=42)
srv.active_notice=(77,'new.psd',42)
w._follow_ps()
wait()
assert w.session.document_state==42 and w.session.sources.get((77,42))
print("PASS same-document history refresh")
