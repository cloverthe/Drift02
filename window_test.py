import tempfile, os, json
from pathlib import Path
import drift as d

def run(action):
    def simulate(root):
        root.update()
        action(root)
        root.update()
        print(root.geometry(),root.state())
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))
    d.tk.Tk.mainloop=simulate
    d.gui()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["LOCALAPPDATA"]=tmp
        cfg=Path(tmp)/"Drift"/"window.json"
        run(lambda r:r.geometry("820x620"))
        def check(r):
            assert (r.winfo_width(),r.winfo_height())==(820,620)
            r.state("zoomed")
        run(check)
        print(cfg.read_text())
        def restore(r):
            assert r.state()=="zoomed"
            r.state("normal")
            r.update()
            assert (r.winfo_width(),r.winfo_height())==(820,620)
        run(restore)
        cfg.write_text("{bad")
        run(lambda r:None)
        assert json.loads(cfg.read_text())["width"]>0
