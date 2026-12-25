"""Compatibility shortcut. New installs use PhotoMaster_Standalone.pyw."""
from launch_app import start

if __name__=="__main__":
    raise SystemExit(start(local=True))
