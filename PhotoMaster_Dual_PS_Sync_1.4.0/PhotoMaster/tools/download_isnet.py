"""Run manually with the Python interpreter used by PhotoMaster_Standalone.pyw."""
if __name__ == "__main__":
    try:
        from rembg import new_session
        session = new_session("isnet-general-use", providers=["CPUExecutionProvider"])
        print("IS-Net ready.")
    except Exception as exc:
        print("IS-Net setup failed:", exc)
        raise SystemExit(1)
