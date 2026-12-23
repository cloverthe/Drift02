from drift import *
def check():
    assert sad(bytes(256),bytes(range(256)),256,0)==sum(range(256))
    with tempfile.TemporaryDirectory() as tmp:
        opt=SimpleNamespace(limit=150000,crop=True,audio='Auto',mode='Balanced',
                            height=1080,fps='Auto',preset='fast',folder=tmp)
        for src in ('testsrc2','color=navy'):
            path=str(Path(tmp)/'пример 1.mp4')
            run(['ffmpeg','-v','error','-y','-f','lavfi','-i',src+('=' if src=='testsrc2' else ':')+'s=640x360:r=60:d=4',
                 '-f','lavfi','-i','sine=d=4','-vf','pad=640:440:0:40',path])
            out=convert(path,opt,lambda s: print(s.encode('ascii','replace').decode()))
            assert out.stat().st_size<=opt.limit and probe_video(str(out))['has_audio']
            run(['ffmpeg','-v','error','-xerror','-i',str(out),'-f','null',os.devnull])
        assert len(list(Path(tmp).glob('*discord*.mp4')))==2
    tk.Tk.mainloop=lambda self: (self.update(),self.destroy())
    gui()
    print('OK')
if __name__=='__main__': check()
