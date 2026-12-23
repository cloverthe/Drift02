import drift as d
import time, random, tempfile
from pathlib import Path
from ctypes import c_char_p, c_size_t, c_uint64, c_int, c_double

def kernels():
    gen=random.Random(137)
    fn=d.field.distance_bytes
    fn.argtypes=[c_char_p,c_char_p,c_size_t,c_int]
    fn.restype=c_uint64
    for n in (0,1,15,16,31,32,63,64,65,257,36864):
        a,b=gen.randbytes(n),gen.randbytes(n)
        expected=sum(abs(x-y) for x,y in zip(a,b))
        for width in (16,32,64):
            assert fn(a,b,n,width)==expected
    z=bytes(len(a))
    out=(c_double*3)()
    d.field.features(z,out)
    assert tuple(out)==(0,0,0)
    d.field.features(bytes(range(256))*144,out)
    assert abs(out[0]-8)<1e-8 and abs(out[1]-8)<1e-8
    assert d.field.ssim(a,a)==1 and d.field.ssim(a,b)<.2
    assert d.field.flow(a,a)==0 and d.field.flow(a,a[2:]+a[:2])==2
    print('Kernels OK /',d.SIMD)

def walk(w):
    for x in w.winfo_children():
        yield x
        yield from walk(x)

def test(root):
    root.update()
    buttons={w['text']:w for w in walk(root) if isinstance(w,d.tk.Button)}
    b=buttons['+ Advanced']
    h=root.winfo_height()
    b.invoke()
    root.update()
    assert root.winfo_height()>=h
    b.invoke()
    root.update()
    box=next(w for w in walk(root) if isinstance(w,d.tk.Text))
    canvas=next(w for w in walk(root) if isinstance(w,d.tk.Canvas))
    def wait(condition):
        end=time.time()+40
        while not condition():
            root.update()
            time.sleep(.02)
            assert time.time()<end,box.get('1.0','end')
    def idle(): return buttons['Analyze']['state']=='normal'
    buttons['Analyze'].invoke()
    wait(idle)
    assert 'G3' in box.get('1.0','end') and 'Target' in box.get('1.0','end')
    assert sum(canvas.type(i)=='image' for i in canvas.find_all())==5
    buttons['Encode MP4'].invoke()
    wait(idle)
    assert 'Saved   ' in box.get('1.0','end'),box.get('1.0','end')
    assert d.probe_video(str(Path(tmp)/'demo.discord.mp4'))['width']>0
    print('Restored window: Analyze and Encode MP4 OK')
    box.config(state='normal')
    box.delete('1.0','end')
    buttons['Analyze'].invoke()
    wait(lambda:'G1' in box.get('1.0','end'))
    buttons['Stop'].invoke()
    wait(idle)
    assert 'Stopped' in box.get('1.0','end')
    print('Preview, advanced, evolution and stop OK')
    root.destroy()

if __name__=='__main__':
    kernels()
    with tempfile.TemporaryDirectory() as tmp:
        path=str(Path(tmp)/'demo.mp4')
        d.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=640x360:r=30:d=3',path])
        d.filedialog.askopenfilenames=lambda **kw:[path]
        d.os.environ['LOCALAPPDATA']=tmp
        def first(root):
            root.geometry('820x620')
            root.update()
            root.tk.call(root.protocol('WM_DELETE_WINDOW'))
        d.tk.Tk.mainloop=first
        d.gui()
        assert (Path(tmp)/'Drift'/'window.json').exists()
        d.tk.Tk.mainloop=test
        d.gui()
