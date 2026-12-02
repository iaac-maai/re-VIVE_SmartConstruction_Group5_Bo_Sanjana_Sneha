import numpy as np
from PIL import Image, ImageDraw
PX=5; W=H=190; rng=np.random.default_rng(3)
img=Image.new("L",(W*PX,H*PX),255); d=ImageDraw.Draw(img)
def line(a,b,w=0.8):
    a,b=np.array(a,float),np.array(b,float); n=max(2,int(np.linalg.norm(b-a)/2))
    t=np.linspace(0,1,n); p=a+(b-a)*t[:,None]
    nrm=np.array([-(b-a)[1],(b-a)[0]])/np.linalg.norm(b-a)
    wob=np.convolve(rng.normal(0,0.35,n),np.ones(5)/5,"same")*np.sin(np.pi*t)
    p=p+nrm*wob[:,None]
    pts=[(x*PX,(H-y)*PX) for x,y in p]   # mm, y up -> pixels
    d.line(pts,fill=20,width=int(w*PX),joint="curve")
def rect(x0,y0,x1,y1):
    for a,b in [((x0,y0),(x1,y0)),((x1,y0),(x1,y1)),((x1,y1),(x0,y1)),((x0,y1),(x0,y0))]: line(a,b)
rect(35,25,155,105)                       # walls
line((28,100),(95,160)); line((95,160),(162,100))   # roof
line((80,25),(80,70)); line((80,70),(110,70)); line((110,70),(110,25))   # door
rect(45,65,70,90); line((57.5,65),(57.5,90)); line((45,77.5),(70,77.5))  # window left
rect(120,65,145,90); line((132.5,65),(132.5,90)); line((120,77.5),(145,77.5))  # window right
img.save("house.png"); print("house.png", img.size)
