import numpy as np
from PIL import Image, ImageDraw
def detect(img):
    a=np.asarray(img.convert('RGB')).astype(int); H,W,_=a.shape
    q=(a//24); key=q[...,0]*10000+q[...,1]*100+q[...,2]
    vals,cnt=np.unique(key,return_counts=True); bgk=vals[cnt.argmax()]
    bg=np.array([bgk//10000,(bgk//100)%100,bgk%100])*24+12
    diff=np.abs(a-bg).sum(2)>60
    frac=diff.mean(1)
    top=int(H*0.05)
    row=frac>0.6
    row[:top]=False; row[int(H*0.92):]=False
    # fill gaps <=3
    runs=[];y=0
    while y<H:
        if row[y]:
            s=y
            while y<H and (row[y] or (row[y:y+4].any())): y+=1
            e=y
            while e>s and not row[e-1]: e-=1
            runs.append((s,e))
        else: y+=1
    out=[]
    for s,e in runs:
        h=e-s
        if h<W*0.2: continue
        reg=diff[s:e]
        colf=reg.mean(0)>0.2
        cols=[];x=0
        while x<W:
            if colf[x]:
                st=x
                while x<W and (colf[x] or colf[x:x+2].any()): x+=1
                cols.append((st,x))
            else: x+=1
        cols=[c for c in cols if c[1]-c[0]>W*0.15]
        if not cols: continue
        if len(cols)==1 and cols[0][1]-cols[0][0]>W*0.85:
            w=cols[0][1]-cols[0][0]
            if abs(h/w-0.5625)<0.12 or (h<w*0.5625 and (s<=top+2 or e>=H-2)): out.append(('video',(0,s,W,e)))
            else: out.append(('post',(0,s,W,e)))
        else:
            for c in cols:
                w=c[1]-c[0]; th=w*16/9; n=max(1,round(h/th))
                for i in range(n): out.append(('short',(c[0],int(s+i*h/n),c[1],int(s+(i+1)*h/n))))
    return out
if __name__=='__main__':
    import sys,glob
    fs=sorted(glob.glob('g*.png'))[int(sys.argv[1])::int(sys.argv[2])][:12]
    ims=[]
    col={'video':'#22d3ee','post':'#ff9f1c','short':'#e056fd'}
    for f in fs:
        im=Image.open(f).convert('RGB'); d=ImageDraw.Draw(im)
        for i,(k,b) in enumerate(detect(im)):
            d.rectangle(b,outline=col[k],width=3); d.text((b[0]+6,b[1]+6),str(i+1)+k[0],fill=col[k])
        ims.append(im)
    s=Image.new('RGB',(270*6,600*2))
    for i,im in enumerate(ims[:12]): s.paste(im,((i%6)*270,(i//6)*600))
    s.save('out.png')
