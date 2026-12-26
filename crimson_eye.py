"""Crimson Eye: a mouse-reactive ASCII horror animation.
Install: python -m pip install numpy pillow
Run: python crimson_eye.py  |  F11 fullscreen, Space blink, Esc quit.
Render a still without a window: python crimson_eye.py --still eye.png
"""
import math
import random
import sys
import time
import tkinter as tk
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageTk

GLYPHS = ' .,:;-+=*#%&@'
CW, CH = 8, 13


def font_for_ascii():
    for path in ('DejaVuSansMono.ttf', 'C:/Windows/Fonts/consola.ttf',
                 '/System/Library/Fonts/Menlo.ttc'):
        try:
            return ImageFont.truetype(path, 13)
        except OSError:
            continue
    return ImageFont.load_default()


class CrimsonEye:
    def __init__(self, width=1100, height=800):
        self.rng = np.random.default_rng(91)
        self.gaze = np.zeros(2)
        self.blink_start = -10.0
        self.next_blink = 2.8
        self.atlas = self.make_atlas()
        self.resize(width, height)

    def make_atlas(self):
        atlas = []
        font = font_for_ascii()
        for char in GLYPHS:
            im = Image.new('L', (CW, CH))
            d = ImageDraw.Draw(im)
            box = d.textbbox((0, 0), char, font=font)
            d.text(((CW-(box[2]-box[0]))/2-box[0],
                    (CH-(box[3]-box[1]))/2-box[1]),
                   char, font=font, fill=255)
            atlas.append(np.asarray(im))
        return np.array(atlas, dtype=np.uint8)

    def resize(self, width, height):
        self.cols = max(20, width // CW)
        self.rows = max(16, height // CH)
        self.w, self.h = self.cols*CW, self.rows*CH
        yy, xx = np.mgrid[0:self.rows, 0:self.cols]
        scale = self.w * .46
        self.x = ((xx+.5)*CW-self.w*.5)/scale
        self.y = ((yy+.5)*CH-self.h*.48)/scale
        self.half = min(.51, self.h*.24/scale)
        self.noise = self.rng.random((self.rows, self.cols))
        coarse = Image.fromarray(self.rng.integers(0, 255, (12, 18), dtype=np.uint8))
        self.skin = np.asarray(coarse.resize((self.cols, self.rows), Image.Resampling.BICUBIC))/255.
        cracks = Image.new('L', (self.cols, self.rows))
        draw = ImageDraw.Draw(cracks)
        for _ in range(32):
            x, y = self.rng.uniform(0, self.cols), self.rng.uniform(0, self.rows)
            angle = self.rng.uniform(0, 2*math.pi)
            for _ in range(int(self.rng.integers(6, 30))):
                angle += self.rng.normal(0, .55)
                nx, ny = x+math.cos(angle)*1.7, y+math.sin(angle)*1.1
                draw.line((x,y,nx,ny), fill=180, width=1)
                x,y = nx,ny
        self.cracks = np.asarray(cracks)/255.

    def blink(self, t):
        self.blink_start = t

    def frame(self, t, mouse=None, dt=1/30):
        x,y = self.x,self.y
        if mouse is None:
            target = np.array([.26*math.sin(t*.8), .20*math.sin(t*1.3)])
        else:
            mx,my = mouse
            target = np.array([np.clip((mx/self.w-.5)*1.22,-.60,.60),
                               np.clip((my/self.h-.48)*1.12,-.42,.42)])
        self.gaze += (target-self.gaze)*(1-math.exp(-max(dt,0)*10))
        gx,gy = self.gaze
        if t >= self.next_blink:
            self.blink(t)
            self.next_blink = t+random.uniform(2.7,6.2)
        phase = (t-self.blink_start)/.30
        opening = 1-.97*math.sin(math.pi*phase)**1.6 if 0<=phase<=1 else 1.
        curve = np.maximum(0, 1-x*x)**.72
        upper = -self.half*curve*opening + .035*x
        lower = self.half*.92*curve*opening + .035*x
        edge = np.minimum(y-upper, lower-y)
        inside = (np.abs(x)<1)&(edge>=0)
        lid = np.exp(-((y-upper)/.025)**2)+np.exp(-((y-lower)/.025)**2)
        folds = np.zeros_like(x)
        for k in range(1,5):
            folds += np.exp(-((np.abs(y)-self.half*curve-.07*k)/.024)**2)*(.5/k)
        # Faint textured skin, fissures and red digital noise.
        background = np.clip(.095+.14*self.skin+.12*self.noise+.17*folds-.16*self.cracks,0,1)
        density = background.copy()
        rgb = np.stack((62+85*background, 38+58*background, 41+54*background), axis=-1)
        red_noise = self.rng.random(x.shape)
        sparks = (red_noise>.989)&(~inside)
        rgb[sparks] = (133,17,32)
        density[sparks] = .39
        outside_lid = (~inside)&(np.abs(x)<1.06)
        density[outside_lid] += .15*lid[outside_lid]
        rgb[outside_lid] += lid[outside_lid,None]*np.array([30,3,8])
        # Sclera: bone-white, dark around the eyelid and veined at corners.
        shade = np.clip(edge/.12,0,1)*(.94-.30*np.abs(x)**3)
        vein = (np.sin(65*y+12*np.sin(8*x)+3*np.sin(17*x))>.94)*np.abs(x)**4
        density[inside] = np.clip(.35+.61*shade[inside]-.15*vein[inside],0,1)
        sclera = np.stack((100+150*shade, 85+145*shade-40*vein, 86+142*shade-34*vein),axis=-1)
        rgb[inside] = sclera[inside]
        # The iris is circular in physical pixels, not in character coordinates.
        dx,dy = x-gx,y-gy
        r = np.hypot(dx,dy)
        a = np.arctan2(dy,dx)
        radius = min(.47, self.half*1.16)
        iris = inside&(r<radius)
        rr = r/radius
        fibers = (.5+.5*np.sin(a*78+rr*24+2*np.sin(a*11)))
        fibers = .65*fibers+.35*(.5+.5*np.sin(a*137-rr*38))
        ring = np.exp(-((rr-.48)/.20)**2)
        rim = np.clip((1-rr)/.12,0,1)
        glow = np.clip((.23+.63*ring+.28*fibers)*rim,0,1)
        scan = .68+.32*(.5+.5*np.sin(y*290+t*9))
        pulse = .93+.07*math.sin(t*3)
        density[iris] = (.18+.74*glow[iris])*scan[iris]
        iris_rgb = np.stack((35+220*glow*pulse, 3+24*glow, 10+39*glow),axis=-1)
        rgb[iris] = iris_rgb[iris]
        pupil_radius = radius*(.28+.035*math.sin(t*2.1))
        pupil = iris&(r<pupil_radius)
        density[pupil] = .035
        rgb[pupil] = (22,1,5)
        # A small off-centre catchlight, plus a weaker secondary glint.
        glint = np.exp(-(((dx+radius*.35)/.049)**2+((dy+radius*.42)/.037)**2))
        glint += .35*np.exp(-(((dx-radius*.18)/.022)**2+((dy-radius*.17)/.022)**2))
        glint = np.clip(glint,0,1)*iris
        density = np.maximum(density,glint)
        rgb = rgb*(1-glint[...,None])+np.array([255,222,213])*glint[...,None]
        # Blood-red trails falling from the lower eyelid.
        for i, pos in enumerate((-.35,-.26,.22,.48)):
            start = self.half*.92*max(0,1-pos*pos)**.72+.035*pos
            length = (.17+.18*(i%2))*(.90+.10*math.sin(t*.8+i))
            trail = (~inside)&(y>start)&(y<start+length)&(np.abs(x-pos)<.009)
            density[trail]=.5+.19*np.sin(t*4+i)
            rgb[trail]=(126,5,19)
        # Occasional horizontal red glitches.
        if self.rng.random()<.16:
            row=int(self.rng.integers(0,self.rows)); lo=int(self.rng.integers(0,self.cols//2))
            hi=min(self.cols,lo+int(self.rng.integers(4,max(5,self.cols//3))))
            density[row,lo:hi]=np.maximum(density[row,lo:hi],.35)
            rgb[row,lo:hi]=rgb[row,lo:hi]*.55+np.array([70,0,10])
        density = np.clip(density,0,1)
        idx = np.clip(np.rint(density*(len(GLYPHS)-1)),0,len(GLYPHS)-1).astype(np.intp)
        masks = self.atlas[idx]
        # Render real characters through a cached glyph atlas, no per-cell drawing.
        tiles = (masks[...,None].astype(np.uint16)*np.clip(rgb,0,255).astype(np.uint16)[:,:,None,None,:]//255).astype(np.uint8)
        pixels = tiles.transpose(0,2,1,3,4).reshape(self.h,self.w,3)
        return Image.fromarray(pixels)


def run():
    root = tk.Tk()
    root.title('CRIMSON EYE // ASCII')
    root.geometry('1100x800')
    root.configure(bg='black')
    canvas = tk.Canvas(root,bg='black',highlightthickness=0)
    canvas.pack(fill='both',expand=True)
    eye = CrimsonEye()
    item = canvas.create_image(0,0,anchor='center')
    start = last = time.perf_counter()
    fullscreen = False
    photo = None

    def toggle(event=None):
        nonlocal fullscreen
        fullscreen = not fullscreen
        root.attributes('-fullscreen',fullscreen)
    root.bind('<F11>',toggle)
    root.bind('<Escape>',lambda e:root.destroy())
    root.bind('<space>',lambda e:eye.blink(time.perf_counter()-start))
    canvas.bind('<Button-1>',lambda e:eye.blink(time.perf_counter()-start))

    def tick():
        nonlocal last,photo
        now=time.perf_counter()
        w,h=canvas.winfo_width(),canvas.winfo_height()
        if w>=160 and h>=208:
            if (w//CW,h//CH)!=(eye.cols,eye.rows): eye.resize(w,h)
            mx=canvas.winfo_pointerx()-canvas.winfo_rootx()-(w-eye.w)/2
            my=canvas.winfo_pointery()-canvas.winfo_rooty()-(h-eye.h)/2
            photo=ImageTk.PhotoImage(eye.frame(now-start,(mx,my),now-last))
            canvas.coords(item,w/2,h/2)
            canvas.itemconfigure(item,image=photo)
        last=now
        root.after(max(1,int(33-(time.perf_counter()-now)*1000)),tick)
    tick()
    root.mainloop()


if __name__=='__main__':
    if len(sys.argv)>2 and sys.argv[1]=='--still':
        eye=CrimsonEye()
        eye.frame(1.0,(550,385),.1).save(Path(sys.argv[2]))
    else:
        run()
