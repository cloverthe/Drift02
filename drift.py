import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from fractions import Fraction



CROP_SAMPLE_SECONDS = 2.0


def require_tools():
    missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
    if missing:
        raise RuntimeError(
            "Missing required tool(s): " + ", ".join(missing) +
            ". Install FFmpeg and make sure ffmpeg/ffprobe are in PATH."
        )


def parse_fraction(value):
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_video(path):
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries",
        "format=duration:stream=index,codec_type,width,height,avg_frame_rate,r_frame_rate,sample_aspect_ratio:stream_side_data=rotation:stream_disposition=attached_pic",
        "-of", "json",
        path,
    ]
    data = json.loads(run(cmd).stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition",{}).get("attached_pic")), None)
    if not video:
        raise ValueError("No video stream found.")

    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    fps = parse_fraction(video.get("avg_frame_rate") or "0/1")
    if fps <= 0:
        fps = parse_fraction(video.get("r_frame_rate") or "0/1")

    duration = float(data.get("format", {}).get("duration") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    if width <= 0 or height <= 0:
        raise ValueError("Invalid video dimensions.")
    if duration <= 0:
        raise ValueError("Could not determine video duration.")
    if fps <= 0:
        fps = 30.0

    rotation = next((x.get("rotation",0) for x in video.get("side_data_list",[]) if "rotation" in x),0)
    sar = parse_fraction(video.get("sample_aspect_ratio","1:1").replace(":","/")) or 1
    if abs(rotation)%180==90:
        width,height,sar=height,width,1/sar
    return {
        "sar":sar,
        "width": width,
        "height": height,
        "fps": fps,
        "duration": duration,
        "has_audio": has_audio,
    }


def even(value):
    value = max(2, int(round(value)))
    return value if value % 2 == 0 else value - 1


def clamp_crop(crop, src_w, src_h):
    w, h, x, y = crop
    x = max(0, min(int(x) - int(x) % 2, src_w - 2))
    y = max(0, min(int(y) - int(y) % 2, src_h - 2))
    w = even(min(w, src_w - x))
    h = even(min(h, src_h - y))
    if w <= 0 or h <= 0:
        return None
    return w, h, x, y


def detect_crop_at(path, start, sample_seconds):
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "info",
        "-ss", f"{start:.3f}", "-i", path,
        "-t", f"{sample_seconds:.3f}",
        "-map","0:V:0","-an", "-sn",
        "-vf", "cropdetect=24:2:0",
        "-f", "null", os.devnull,
    ]
    result = run(cmd, capture=True, check=False)
    matches = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", result.stderr or "")
    if not matches:
        return None
    # cropdetect converges as frames are processed; the final value is usually the useful one.
    w, h, x, y = map(int, matches[-1])
    return w, h, x, y


def detect_stable_crop(path, duration, src_w, src_h):
    if duration <= 0:
        return None

    sample_len = min(CROP_SAMPLE_SECONDS, max(0.5, duration / 8.0))
    if duration <= sample_len + 0.1:
        starts = [0.0]
    else:
        # Avoid relying only on the first/last frame, where fades are common.
        fractions = [0.10, 0.30, 0.50, 0.70, 0.90]
        starts = [max(0.0, min(duration - sample_len, duration * f - sample_len / 2)) for f in fractions]

    crops = []
    for start in starts:
        crop = detect_crop_at(path, start, sample_len)
        if crop:
            crop = clamp_crop(crop, src_w, src_h)
            if crop:
                crops.append(crop)

    if not crops:
        return None

    best_crop, count = Counter(crops).most_common(1)[0]
    required = max(3, math.ceil(len(crops) * 0.70))
    if count < required:
        return None

    w, h, x, y = best_crop

    # Do not crop tiny edge differences caused by compression noise.
    removed_area = 1.0 - (w * h) / (src_w * src_h)
    edge_removed = (x + y + (src_w - (x + w)) + (src_h - (y + h)))
    if removed_area < 0.005 or edge_removed < 8:
        return None

    return best_crop


def choose_audio_bitrate(total_kbps, has_audio, force_no_audio=False):
    if force_no_audio or not has_audio:
        return 0
    if total_kbps >= 1200:
        return 128
    if total_kbps >= 700:
        return 96
    if total_kbps >= 400:
        return 64
    if total_kbps >= 250:
        return 48
    if total_kbps >= 150:
        return 40
    if total_kbps >= 100:
        return 32
    if total_kbps >= 70:
        return 24
    if total_kbps >= 45:
        return 16
    return 0



import ctypes as c
from pathlib import Path
import threading, queue
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

home=Path(__file__).resolve().parent
os.environ['PATH']=str(home)+os.pathsep+os.environ.get('PATH','')
stop=threading.Event()
events=queue.Queue()
sad=c.CDLL(str(home/'field.dll')).sad
sad.argtypes=[c.c_char_p,c.c_char_p,c.c_size_t,c.c_size_t]
sad.restype=c.c_uint64

def run(cmd,capture=True,check=True,binary=False):
    if stop.is_set(): raise InterruptedError
    with subprocess.Popen(cmd,stdout=-1,stderr=-1,stdin=subprocess.DEVNULL,
                          creationflags=subprocess.CREATE_NO_WINDOW) as p:
        while True:
            try:
                out,err=p.communicate(timeout=.2)
                break
            except subprocess.TimeoutExpired:
                if stop.is_set():
                    p.kill()
                    p.communicate()
                    raise InterruptedError
    err=err.decode('utf8','replace')
    if check and p.returncode: raise ValueError(err[-700:])
    return SimpleNamespace(stdout=out if binary else out.decode('utf8','replace'),stderr=err)

import random
from statistics import mean

field=c.CDLL(str(home/'field.dll'))
SIMD={16:'SSE2',32:'AVX2',64:'AVX-512BW'}[field.lanes()]
field.features.argtypes=[c.c_char_p,c.POINTER(c.c_double)]
field.features.restype=None
for fn in (field.flow,field.ssim):
    fn.argtypes=[c.c_char_p,c.c_char_p]
    fn.restype=c.c_double

def evolve(path,t,duration,crop,rate,w,h,candidates,loss,log):
    """Elitist selection on a common clip, crossover and one-gene mutation."""
    rng=random.Random(137)
    span=min(1.6,duration)
    start=max(0,min(duration-span,t+.32-span/2))
    source=['ffmpeg','-v','error','-y','-ss',str(start),'-t',str(span),
            '-i',path,'-map','0:V:0','-an']
    prefix='crop=%d:%d:%d:%d,'%crop if crop else ''
    def decode(args,pre):
        data=run(args+['-vf',pre+'fps=24,scale=256:144:flags=area,format=gray',
                       '-f','rawvideo','-'],binary=True).stdout
        n=256*144
        return [data[i:i+n] for i in range(0,len(data)-n+1,n)]
    ref=decode(source,prefix)
    if len(ref)<6:
        log('Clip too short for trials. Using frame statistics.')
        return min(candidates,key=lambda g:loss(*g))
    pool=sorted(set(candidates),key=lambda g:(loss(*g),g))
    s0,f0=pool[0]
    def near(s,f,seen):
        return min((g for g in pool if g not in seen),
                   key=lambda g:math.log(g[0]/s)**2+math.log(g[1]/f)**2)
    scores={}
    with tempfile.TemporaryDirectory() as tmp:
        clip=str(Path(tmp)/'trial.mp4')
        for generation in range(3):
            if generation==0:
                targets=[(s0,f0),(s0*1.25,f0*.67),(s0*.82,f0*1.5),max(pool)]
            else:
                a,b=sorted(scores,key=scores.get,reverse=True)[:2]
                targets=[(a[0]*rng.choice([.92,1.09]),b[1]),
                         (b[0],a[1]*rng.choice([.8,1.2]))]
            for s,f in targets:
                if len(scores)==len(pool): break
                g=near(s,f,scores)
                s,f=g
                x,y=even(w*s),even(h*s)
                vf=prefix+f'scale={x}:{y}:flags=lanczos,setsar=1,fps={f:.6f},format=yuv420p'
                run(source+['-vf',vf,'-c:v','libx264','-preset','veryfast','-b:v',f'{rate}k',
                            '-maxrate',f'{rate}k','-bufsize',f'{rate}k',clip])
                test=decode(['ffmpeg','-v','error','-i',clip],'')
                if not test: raise ValueError('Trial yielded no frames.')
                quality=mean(field.ssim(a,b) for a,b in zip(ref,test))
                pressure=Path(clip).stat().st_size*8/(1000*span*rate)
                scores[g]=quality-.018*loss(s,f)-.015*max(0,pressure-1.08)
                log(f'G{generation+1}   {x:4} x {y:<4}   {f:5.1f} fps    SSIM {quality:.4f}')
    return max(scores,key=scores.get)


def measure(path,duration,crop,log):
    # Five short bursts at a common temporal scale. Avoid comparing across seeks.
    prefix='crop=%d:%d:%d:%d,'%crop if crop else ''
    spatial,temporal,stats,flows,bursts=[],[],[],[],[]
    n=256*144
    for f in (.1,.3,.5,.7,.9):
        t=max(0,min(duration-.65,duration*f-.32))
        raw=run(['ffmpeg','-v','error','-ss',str(t),'-i',path,'-map','0:V:0',
                 '-vf',prefix+'scale=256:144:flags=area,format=gray,fps=12',
                 '-frames:v','8','-f','rawvideo','-'],binary=True).stdout
        prev=None
        trace=[]
        for i in range(0,len(raw)-n+1,n):
            a=raw[i:i+n]
            # Ignore last row. Horizontal differences include one seam per row.
            spatial.append((sad(a,a,n-256,1)+sad(a,a,n-256,256))/(2*(n-256)))
            if prev is not None: temporal.append(sad(a,prev,n,0)/n)
            if prev is not None:
                trace.append(temporal[-1])
                flows.append(field.flow(a,prev))
            values=(c.c_double*3)()
            field.features(a,values)
            stats.append(tuple(values))
            prev=a
        if getattr(log,'__self__',None) is events:
            events.put(('tile',len(bursts),raw[:n],trace))
        bursts.append((mean(trace) if trace else 0,t))
    def robust(seq):
        return sorted(seq)[int(.75*(len(seq)-1))] if seq else 0
    entropy,edge,hf=map(robust,zip(*stats)) if stats else (0,0,0)
    log(f'Entropy {entropy:.2f} bits    Sobel {edge:.1f}    DCT high {hf:.1%}')
    log(f'Block motion {robust(flows):.2f} px / 83 ms    {SIMD}')
    return (robust(spatial),robust(temporal),entropy,edge,hf,robust(flows),
            sorted(bursts)[3][1])

def plan(path,opt,log):
    require_tools()
    v=SimpleNamespace(**probe_video(path))
    log(f'{v.width} × {v.height}   ·   {v.fps:.2f} fps   ·   {v.duration:.2f} s')
    crop=detect_stable_crop(path,v.duration,v.width,v.height) if opt.crop else None
    if crop: log('Crop %d × %d   ·   offset %d, %d'%crop)
    w,h=crop[:2] if crop else (v.width,v.height)
    w*=v.sar
    total=int(opt.limit*8*.965/v.duration/1000)
    audio=choose_audio_bitrate(total,v.has_audio) if opt.audio=='Auto' else int(opt.audio)*v.has_audio
    rate=total-audio
    if rate<25: raise ValueError('Raise the size limit or lower the audio bitrate.')
    if v.has_audio and not audio: log('Audio off.')
    log('Sampling frames...')
    detail,motion,entropy,edge,hf,flow,t=measure(path,v.duration,crop,log)
    d,m=1-math.exp(-detail/16-edge/150-hf*.6),1-math.exp(-motion/18-flow/3)
    log(f'Luma delta   {detail:.1f} spatial   /   {motion:.1f} temporal')
    bias={'Balanced':0,'Detail':-.45,'Motion':.65}[opt.mode]
    cap=min(v.fps,float(opt.fps)) if opt.fps!='Auto' else v.fps
    scale=min(1,opt.height/max(w*9/16,h) if w>=h else opt.height/max(h*9/16,w))
    # Competing geometries. Penalize spatial loss, time loss and bit starvation.
    bpp=.014+.036*d+.052*m+.001*entropy
    def loss(s,f):
        pressure=w*h*s*s*f*bpp/(rate*1000)
        return ((1+d-bias)*math.log(1/s)
                +max(.12,.22+1.6*m+bias)*math.log(cap/f)
                +1.25*math.log1p(pressure**2))
    rates=[cap]+[f for f in (12,15,20,24,25,30,40,48,50,60,v.fps/2) if 12<=f<cap]
    candidates=[(scale*.92**i,f) for i in range(31) for f in rates
                if i==0 or min(w,h)*scale*.92**i>=120]
    s,f=min(candidates,key=lambda x:loss(*x))
    if getattr(opt,'deep',True) and v.duration>=.3 and cap>=5:
        log('Evolution   /   comparing trial encodes...')
        try:
            s,f=evolve(path,t,v.duration,crop,rate,w,h,candidates,loss,log)
        except ValueError as exc:
            log('Trial failed. Using frame statistics. '+str(exc)[-120:])
    x,y=even(w*s),even(h*s)
    vf=('crop=%d:%d:%d:%d,'%crop if crop else '')+f'scale={x}:{y}:flags=lanczos,setsar=1,fps={f:.6f},format=yuv420p'
    log(f'Target   {x} × {y}   ·   {f:.2f} fps   ·   H.264 {rate} + AAC {audio} kbps')
    return vf,rate,audio

def convert(path,opt,log,analyse=False):
    vf,rate,audio=plan(path,opt,log)
    if analyse: return
    src=Path(path)
    folder=Path(opt.folder or src.parent)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        dest=Path(temp)/'video.mp4'
        for attempt in range(4):
            for stage in (1,2):
                log(f'Try {attempt+1}   ·   pass {stage}/2   ·   {rate} kbps')
                cmd=['ffmpeg','-v','error','-y','-i',path,'-map','0:V:0','-vf',vf,
                     '-c:v','libx264','-preset',opt.preset,'-b:v',f'{rate}k',
                     '-pass',str(stage),'-passlogfile',str(Path(temp)/'stats')]
                if stage==1: cmd+=['-an','-f','null',os.devnull]
                else:
                    if audio: cmd+=['-map','0:a:0','-c:a','aac','-ac','1' if audio<48 else '2','-b:a',f'{audio}k']
                    cmd+=['-map_metadata','-1','-map_chapters','-1','-movflags','+faststart',str(dest)]
                run(cmd)
            size=dest.stat().st_size
            if stop.is_set(): raise InterruptedError
            if 0<size<=opt.limit:
                probe_video(str(dest))
                for i in range(10000):
                    out=folder/(src.stem+'.discord'+(f'-{i}' if i else '')+'.mp4')
                    try: dest.rename(out)
                    except FileExistsError: continue
                    log(f'Saved   {size/1048576:.3f} MiB   ·   {out}')
                    return out
                raise ValueError('No available filename.')
            rate=int((rate+audio)*opt.limit/max(size,1)*.94-audio)
            if rate<20: break
    raise ValueError('Size limit exceeded. Raise the limit or disable audio.')

def gui():
    c.windll.shcore.SetProcessDpiAwareness(1)
    root=tk.Tk()
    root.title('Drift 02   /   MP4')
    bg,panel,ink,muted,accent='#090e10','#162124','#e2f1e9','#93a9a7','#75ffae'
    root.configure(bg=bg)
    root.option_add('*Font','Consolas 11')
    root.option_add('*Listbox.background',panel)
    root.option_add('*Listbox.foreground',ink)
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('TCombobox',padding=6,foreground=ink,fieldbackground=panel,
        background=panel,bordercolor=panel,lightcolor=panel,darkcolor=panel,arrowcolor=accent)
    style.map('TCombobox',fieldbackground=[('readonly',panel)],selectbackground=[('readonly',panel)],
              selectforeground=[('readonly',ink)],foreground=[('readonly',ink)])
    frame=tk.Frame(root,bg=bg,padx=20,pady=16)
    frame.pack(fill='both',expand=True)
    for i in range(3): frame.columnconfigure(i,weight=1,uniform='grid')
    def label(parent,text,r,col,span=1,color=muted,size=10,anchor='w'):
        w=tk.Label(parent,text=text,fg=color,bg=bg,font=('Consolas',size),anchor=anchor,width=1)
        w.grid(row=r,column=col,columnspan=span,sticky='ew',padx=4,pady=5)
        return w
    def button(title,fn,row,col,primary=False,parent=frame):
        b=tk.Button(parent,text=title,command=fn,bg=accent if primary else panel,
            fg=bg if primary else ink,activebackground='#b1ffcf',activeforeground=bg,
            disabledforeground='#60706f',relief='flat',bd=0,pady=8,cursor='hand2')
        b.grid(row=row,column=col,padx=4,pady=5,sticky='ew')
        return b
    label(frame,'>_ DRIFT  /  02',0,0,2,accent,19)
    status=label(frame,'● READY',0,2,1,accent,10,'e')
    files=[]
    folder=tk.StringVar()
    def choose():
        paths=filedialog.askopenfilenames(title='Open videos')
        if paths:
            tiles.clear()
            render()
            readout.config(text='READY TO SAMPLE')
            files[:]=paths
            name=Path(paths[0]).name
            source.config(text=(name if len(name)<=28 else name[:17]+'...'+name[-8:])+
                          (f' +{len(paths)-1}' if len(paths)>1 else ''))
    open_btn=button('+ Open video',choose,1,0)
    source=label(frame,'No file selected',1,1,2,ink)
    def choice(parent,title,values,i,editable=False):
        label(parent,title,2,i)
        item=ttk.Combobox(parent,values=values,state='normal' if editable else 'readonly',width=10)
        item.current(0)
        item.grid(row=3,column=i,sticky='ew',padx=4)
        return item
    limit=choice(frame,'LIMIT / MiB',[8,10,25,50,100,500],0,True)
    mode=choice(frame,'PRIORITY',['Balanced','Detail','Motion'],1)
    advanced=tk.Frame(frame,bg=bg)
    for i in range(3): advanced.columnconfigure(i,weight=1,uniform='a')
    previous_height=None
    def toggle():
        nonlocal previous_height
        if advanced.winfo_manager():
            advanced.grid_remove()
            expand.config(text='+ Advanced')
            if previous_height and root.state()=='normal' and root.winfo_height()==previous_height[1]:
                root.geometry(f'{root.winfo_width()}x{previous_height[0]}')
            previous_height=None
        else:
            old=root.winfo_height()
            advanced.grid(row=4,column=0,columnspan=3,sticky='ew')
            expand.config(text='- Advanced')
            root.update_idletasks()
            needed=root.winfo_reqheight()
            if root.state()=='normal' and old<needed:
                previous_height=(old,needed)
                root.geometry(f'{root.winfo_width()}x{needed}')
    expand=button('+ Advanced',toggle,3,2)
    max_frame=choice(advanced,'MAX FRAME',['1080p','720p','480p','360p','1440p','2160p'],0)
    fps=choice(advanced,'MAX FPS',['Auto',60,50,30,25,24,20,15],1)
    audio=choice(advanced,'AAC kbps / 0 off',['Auto',0,32,48,64,96,128,192],2)
    extra=tk.Frame(advanced,bg=bg)
    extra.grid(row=4,column=0,columnspan=3,sticky='ew')
    for i in range(3): extra.columnconfigure(i,weight=1,uniform='e')
    preset=choice(extra,'X264 PRESET',['slow','medium','fast','veryfast','slower'],0)
    crop=tk.BooleanVar(value=True)
    tk.Checkbutton(extra,text='Auto-crop black bars',variable=crop,bg=bg,fg=ink,
        selectcolor=panel,activebackground=bg,activeforeground=accent).grid(row=3,column=1,columnspan=2,sticky='w')
    def destination():
        path=filedialog.askdirectory()
        if path: folder.set(path)
    button('Output folder',destination,5,0,parent=advanced)
    where=label(advanced,'Next to source',5,1,2)
    folder.trace_add('write',lambda *_:where.config(text=folder.get()[-32:]))
    # Each tile is a sampled frame. The trace below it plots temporal SAD.
    strip=tk.Canvas(frame,height=92,width=1,bg='#0d171a',highlightthickness=0)
    strip.grid(row=6,column=0,columnspan=3,sticky='ew',padx=4,pady=(9,0))
    tiles=[]
    def render(event=None):
        strip.delete('all')
        width=strip.winfo_width()
        for i in range(5):
            x=(i+.5)*width/5
            strip.create_line(i*width/5,0,i*width/5,92,fill=bg,width=3)
            if i<len(tiles):
                photo,trace=tiles[i]
                strip.create_image(x,31,image=photo)
                for k,v in enumerate(trace):
                    left=x-42+k*12
                    strip.create_rectangle(left,76-min(15,v*.75),left+9,77,
                                           fill=accent,outline='')
            else:
                for j in range(18):
                    amp=2+16*math.sin((j+18*i)*.16)**2*math.sin(j*.37)**2
                    left=x+(j-8.5)*4
                    strip.create_line(left,36-amp,left,36+amp,fill='#28534b',width=2)
            strip.create_text(x,85,text=f'{10+i*20}%',fill=muted,font=('Consolas',8))
    def tile(msg):
        _,index,a,trace=msg
        if index==0: tiles.clear()
        if a:
            rgb=bytes(channel for y in range(0,144,3) for p in a[y*256:y*256+255:3]
                      for channel in (p*3//5,p,p*4//5))
            photo=tk.PhotoImage(data=b'P6\n85 48\n255\n'+rgb,format='PPM')
        else: photo=tk.PhotoImage(width=1,height=1)
        tiles.append((photo,trace))
        render()
    strip.bind('<Configure>',render)
    deep=tk.BooleanVar(value=True)
    tk.Checkbutton(advanced,text='Evolution   /   up to 8 test encodes',variable=deep,
                   bg=bg,fg=ink,selectcolor=panel,activebackground=bg,activeforeground=accent
                   ).grid(row=6,column=0,columnspan=3,sticky='w')


    readout=label(frame,'AWAITING INPUT',5,0,3,accent,11)
    label(frame,'// SIGNAL',7,0,1,accent)
    label(frame,SIMD+'  /  H.264 + AAC',7,1,2,muted,10,'e')
    box=tk.Text(frame,bg='#0e1719',fg='#aedbc3',width=72,height=6,font=('Consolas',10),
                wrap='word',relief='flat',padx=10,pady=8,state='disabled')
    box.grid(row=8,column=0,columnspan=3,sticky='nsew',padx=4,pady=4)
    frame.rowconfigure(8,weight=1)

    def write(s):
        if s.startswith('Target   '):
            readout.config(text=s[9:].replace('   ·   ','  /  '))
        elif s.startswith('G') and 'SSIM ' in s:
            readout.config(text='TRIAL  /  '+s)
        elif s.startswith('Sampling'):
            readout.config(text='SCANNING  /  5 WINDOWS')
        elif s.startswith('Error   '): readout.config(text='ERROR  /  SEE LOG')
        elif s=='Stopped': readout.config(text='STOPPED')
        box.config(state='normal')
        box.insert('end',s+'\n')
        box.see('end')
        box.config(state='disabled')
    write('Ready. Select video files or press Ctrl+O.')
    def start(preview):
        if not files: choose()
        if not files: return
        try:
            budget=int(float(limit.get().replace(',','.'))*1048576)
            if budget<=0: raise ValueError
        except (ValueError,OverflowError):
            return messagebox.showerror('Size limit','Enter a positive size in MiB.')
        opt=SimpleNamespace(limit=budget,mode=mode.get(),preset=preset.get(),
                height=int(max_frame.get()[:-1]),fps=fps.get(),audio=audio.get(),
                deep=deep.get(),crop=crop.get(),folder=folder.get())
        paths=files.copy()
        def worker():
            try:
                for i,path in enumerate(paths,1):
                    if stop.is_set(): break
                    events.put(f'\n{i}/{len(paths)}   {Path(path).name}')
                    try: convert(path,opt,events.put,preview)
                    except InterruptedError: break
                    except Exception as exc: events.put('Error   '+str(exc))
            finally:
                if stop.is_set(): events.put('Stopped')
                events.put(None)
        stop.clear()
        for b in (analyse,encode,open_btn): b.config(state='disabled')
        cancel.config(state='normal')
        status.config(text='● WORKING')
        threading.Thread(target=worker).start()
    analyse=button('Analyze',lambda:start(True),10,0)
    encode=button('Encode MP4',lambda:start(False),10,1,True)
    cancel=button('Stop',stop.set,10,2)
    cancel.config(state='disabled')
    def poll():
        while not events.empty():
            msg=events.get()
            if msg is None:
                status.config(text='● READY')
                for b in (analyse,encode,open_btn): b.config(state='normal')
                cancel.config(state='disabled')
            elif isinstance(msg,tuple): tile(msg)
            else: write(msg)
        nonlocal timer
        timer=root.after(100,poll)
    timer=None
    normal=None
    settings=Path(os.getenv("LOCALAPPDATA") or Path.home())/"Drift"/"window.json"
    try:
        saved=json.loads(settings.read_text(encoding="utf8"))
        width,height=saved["width"],saved["height"]
        if not all(type(n) is int and 0<n<65536 for n in (width,height)):
            raise ValueError
        root.geometry(f"{min(width,root.winfo_screenwidth())}x{min(height,root.winfo_screenheight())}")
        normal=(width,height)
        if saved.get("zoomed") is True:
            root.update_idletasks()
            root.state("zoomed")
    except (OSError,ValueError,TypeError,KeyError):
        pass

    def remember(event):
        nonlocal normal
        if event.widget is root and root.state()=="normal" and event.width>1:
            normal=(event.width,event.height)
    root.bind("<Configure>",remember,add="+")
    def close_window():
        stop.set()
        if timer: root.after_cancel(timer)
        try:
            width,height=normal or (root.winfo_reqwidth(),root.winfo_reqheight())
            data=dict(width=width,height=height,zoomed=root.state()=="zoomed")
            settings.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w",dir=settings.parent,delete=False,
                                             encoding="utf8") as tmp:
                json.dump(data,tmp)
            os.replace(tmp.name,settings)
        except OSError:
            pass
        finally:
            root.destroy()
    root.protocol('WM_DELETE_WINDOW',close_window)
    root.bind('<Control-o>',lambda e: open_btn.invoke())
    root.bind('<Escape>',lambda e: cancel.invoke())
    root.bind('<Control-Return>',lambda e: encode.invoke())
    poll()
    root.mainloop()

if __name__=='__main__': gui()

