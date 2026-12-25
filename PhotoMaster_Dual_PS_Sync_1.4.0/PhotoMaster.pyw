from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).with_name("chinh_anh.pyw")),
               init_globals={"LOCAL_MODE": True}, run_name="__main__")
