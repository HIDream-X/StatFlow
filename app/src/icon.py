from PIL import Image, ImageDraw
from pathlib import Path
im=Image.new('RGBA',(512,512))
p=ImageDraw.Draw(im)
p.rounded_rectangle((10,10,502,502),radius=110,fill='#1049b8')
for i,color in enumerate(['#9cd8ff','#79e2dc','#fff']):
 x=96+115*i
 p.rounded_rectangle((x,254-77*i,x+86,412),radius=12,fill=color)
p.line([(75,390),(208,278),(284,300),(445,166)],'#1049b8',34,joint='curve')
im.save(Path(__file__).with_name('StatFlow.ico'),sizes=[(s,s) for s in [16,24,32,48,64,128,256]])
