import streamlit as st
import torch, json, io, ezdxf
from PIL import Image
from streamlit_drawable_canvas import st_canvas
st.set_page_config(page_title='re:VIVE',layout='wide')
st.title('re:VIVE / Façade restoration workspace')
st.caption('Prototype • manual annotation and rule-based geometry • no trained AI')
with st.sidebar:
    f=st.file_uploader('Façade photograph',type=['png','jpg','jpeg'])
    width=st.number_input('Measured image width (mm)',min_value=1.,value=6000.)
    calibrated=st.checkbox('Image is rectified and width is verified')
    material=st.selectbox('Material',['Unknown','Stone','Brick','Plaster','Wood','Metal','Glass'])
    floors=st.number_input('Floors',1,30,2)
    age=st.text_input('Building age / period')
    layer=st.selectbox('Stroke classification',['EXISTING','INFERRED','PROPOSED'])
    offset=st.number_input('Repeat offset (mm)',value=1000.)
    repeat=st.checkbox('Preview repeated geometry')
    approved=st.checkbox('Approve proposed geometry for export')
if not f:
    st.info('Upload a front-facing façade photograph to begin.')
    st.stop()
im=Image.open(f).convert('RGB'); im.thumbnail((900,600)); w,h=im.size
st.subheader('01 / Annotate façade')
c=st_canvas(background_image=im,stroke_width=2,stroke_color='#00C8FF',drawing_mode='freedraw',width=w,height=h,key='canvas',update_streamlit=True)
# Fabric freehand path coordinates are local to the path; transform using object bounds.
strokes=[]
for obj in (c.json_data or {}).get('objects',[]):
    if obj.get('type')!='path': continue
    path=obj.get('path',[]); pts=[]
    for p in path:
        if p[0] in ('M','L','Q','C') and len(p)>=3: pts.append([float(p[-2]),float(p[-1])])
    if len(pts)<2: continue
    # Canvas freehand paths use original canvas coordinates when not transformed.
    strokes.append({'layer':layer,'points_px':pts})
scale=width/w
for s in strokes: s['points_mm']=[[x*scale,(h-y)*scale,0.] for x,y in s['points_px']]
proposed=[]
if repeat and strokes:
    proposed=[{'layer':'PROPOSED','points_mm':[[x+offset,y,z] for x,y,z in s['points_mm']]} for s in strokes]
st.subheader('02 / Geometry preview')
import matplotlib.pyplot as plt
fig,ax=plt.subplots(); ax.imshow(im,extent=(0,width,0,h*scale));
for s in strokes+proposed:
    p=s['points_mm']; ax.plot([v[0] for v in p],[v[1] for v in p],color='orange' if s in proposed else 'cyan')
ax.set_aspect('equal'); st.pyplot(fig); plt.close(fig)
st.caption('Orange = rule-based translation, not AI restoration. Preview is a line overlay, not photorealistic inpainting.')
if strokes:
    export=strokes+(proposed if approved else [])
    rows=[[i,j,*p] for i,s in enumerate(export) for j,p in enumerate(s['points_mm'])]
    tensor=torch.tensor(rows,dtype=torch.float32)
    data={'shape':list(tensor.shape),'dtype':str(tensor.dtype),'data':tensor.tolist(),'columns':['stroke_id','point_index','x','y','z'],'units':'mm' if calibrated else 'assumed_mm','calibrated':calibrated,'material':material,'floors':floors,'period':age,'strokes':export}
    st.subheader('03 / Export')
    st.download_button('JSON',json.dumps(data,indent=2),'geometry.json','application/json')
    b=io.BytesIO(); torch.save(tensor,b); st.download_button('PyTorch tensor',b.getvalue(),'geometry.pt')
    if calibrated:
        doc=ezdxf.new(); doc.units=4
        for name in ['EXISTING','INFERRED','PROPOSED']: doc.layers.new(name)
        for s in export: doc.modelspace().add_lwpolyline([p[:2] for p in s['points_mm']],dxfattribs={'layer':s['layer']})
        out=io.StringIO(); doc.write(out); st.download_button('Layered DXF',out.getvalue(),'geometry.dxf')
    else: st.warning('Verify rectification and scale to enable DXF export.')
