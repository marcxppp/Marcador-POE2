# -*- coding: utf-8 -*-
"""Marcador 3.5. Windows, Python 3.9 o posterior con Tk.
Señala posiciones estimadas de piezas con calidad o engarces. No confirma recogidas.
Lectura local por pulsación. Sin red, archivos de registro ni controles del juego.
"""
import math
import time
import os
import tempfile
import json
from pathlib import Path
import sys
import queue
import threading
import ctypes as C
from ctypes import wintypes as W

# El lanzador se puede abrir desde otra carpeta. No se instala nada.
if globals().get('__file__') and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
from marcador.catalogo import FILTRO, POSICIONES as TODAS_POSICIONES, FORMA
from marcador.tablero import Inventario, CON_MARCA, puentes, engarces_claros, item_signature, visual_distance
from marcador import visor, equipo, memoria, mano, suelo, visor_suelo, vinculos
from marcador.tablero import distancia, patron_centrado, reparar_contorno, diferencia_iluminada

COLS, ROWS = 12, 5
TRANSPARENT = "#020104"
GOLD = "#c28d45"
# Referencias del fondo protegido de la capa. Se conservan para el lector y sus pruebas.
DARK = "#101820"
PALE = "#edf6fc"
TEAL = "#75e3d5"


def area_valid(box):
    x, y, x2, y2 = box
    w, h = x2-x, y2-y
    return (COLS*16 <= w <= COLS*200 and ROWS*16 <= h <= ROWS*200
            and abs(w*ROWS / (h*COLS) - 1) <= 0.075)


def occupied(pixels, width, height):
    """Una imagen efímera BGRX. Devuelve sólo posiciones, nunca píxeles."""
    if len(pixels) != width*height*4:
        raise ValueError("No se pudo leer toda la zona seleccionada.")
    xs = [[int((i + 0.135 + 0.73*k/13)*width/COLS) for k in range(14)]
          for i in range(COLS)]
    ys = [[int((j + 0.135 + 0.73*k/13)*height/ROWS) for k in range(14)]
          for j in range(ROWS)]
    cells = set()
    any_light = False
    for j in range(ROWS):
        for i in range(COLS):
            count, total = 0, 0
            for y in ys[j]:
                row = y*width
                for x in xs[i]:
                    p = (row+x)*4
                    v = max(pixels[p], pixels[p+1], pixels[p+2])
                    count += v >= 18
                    total += min(72, v)
            any_light |= total > 196
            if count >= 80 or total >= 18*196:
                # Una estrella residual sobre una casilla vacía puede elevar
                # el promedio, sobre todo con escalado de Windows. Exigir su
                # color y que el resto de la casilla esté realmente oscuro.
                if count<80:
                    dorado=fuera=vacias=continuas=0
                    for v,y in enumerate(ys[j]):
                        oscuros=luminosos=0
                        for u,x in enumerate(xs[i]):
                            p=4*(y*width+x)
                            b,g,r=pixels[p:p+3]
                            oscuros+=max(r,g,b)<16
                            luminosos+=max(r,g,b)>=44
                            if u>=6 and v<8:
                                dorado+=r>=229 and 190<=g<=244 and 68<=b<=148
                            else:
                                fuera+=max(r,g,b)>=18
                        vacias+=oscuros>=12
                        continuas+=luminosos>=13
                    # Leyendas de inspección sobre un hueco libre. Las dos
                    # líneas de letras no llenan el fondo de la casilla.
                    # Conservar los trazos continuos de un icono horizontal.
                    if vacias>=7 and count<=70 and continuas<2:
                        continue
                    if dorado>=8 and fuera<6:
                        continue
                cells.add((i,j))
    if not any_light:
        raise ValueError("Imagen negra. Usa el juego en ventana sin bordes.")
    return frozenset(cells)


def margin(box):
    return max(4, round((box[2]-box[0])/COLS*0.21))


def extract_regions(raw, w, h, m):
    """Una captura única. Conservar solo rasgos de los bordes y casillas ocupadas."""
    step=4*w
    if len(raw) != (h+2*m)*step:
        raise ValueError("No se pudo leer toda la zona.")
    # Perfiles de luminancia de dos bandas decorativas junto a la cuadrícula.
    # No se retienen los píxeles de la pantalla.
    features=[]
    for base in (0,m+h):
        for k in range(24):
            l=int((0.055+0.89*k/24)*w)
            r=int((0.055+0.89*(k+1)/24)*w)
            profile=[]
            for j in range(m):
                lo=(base+j)*step+4*l
                hi=(base+j)*step+4*r
                profile.append(sum(raw[lo+1:hi:4])//(r-l))
            features.append(tuple(profile))
    return tuple(features),raw[m*step:(m+h)*step]


def matches(frame, sample):
    if not frame or len(frame)!=len(sample):
        return False
    # Acepta pequeñas variaciones del HUD. Rechaza mundo abierto o panel oculto.
    good=0
    for p,q in zip(frame,sample):
        if len(p)==len(q) and sum(abs(a-b) for a,b in zip(p,q)) <= len(p)*6:
            good+=1
    return good>=len(frame)*0.63


def line_strengths(raw,width,height,vertical,start,stop,cell):
    """Fuerza de los separadores finos. Solo se consulta el recorte de la pulsación."""
    length,depth=(width,height) if vertical else (height,width)
    stride,cross=(4,width*4) if vertical else (width*4,4)
    start,stop=max(0,start),min(depth,stop)
    if stop-start<12 or len(raw)!=width*height*4:
        return []
    taps=[(start+int((i+.5)*(stop-start)/65))*cross+1 for i in range(65)]
    radius=max(2,round(cell*.05))
    d=stride*radius
    scores=[0]*length
    for i in range(radius,length-radius):
        offset=i*stride
        hits=0
        for tap in taps:
            p=tap+offset
            g=raw[p]
            if 17<=g<=145 and 2*g>=raw[p-d]+raw[p+d]+24:
                hits+=1
        scores[i]=hits
    return scores


def grid_present(raw,w,h,m):
    """Segunda comprobación cuando cambia el brillo exterior de la mochila."""
    cell=w/COLS
    total=h+2*m
    def aligned(profile,origin,step,count):
        tol=max(2,round(step*.075))
        found=0
        for i in range(1,count):
            c=round(origin+i*step)
            found+=max(profile[max(c-tol,0):c+tol+1],default=0)>=24
        return found
    xs=line_strengths(raw,w,total,True,m,m+h,cell)
    if aligned(xs,0,w/COLS,COLS)<8:
        return False
    ys=line_strengths(raw,w,total,False,0,w,cell)
    return aligned(ys,m,h/ROWS,ROWS)>=3


def fit_axis(profile,count,expected_step,expected_start,minimum,maximum):
    """Ajusta líneas equidistantes con espacios vacíos o llenos."""
    peaks=[i for i in range(2,len(profile)-2)
           if profile[i]>=23 and profile[i]==max(profile[i-2:i+3])]
    peaks=sorted(sorted(peaks,key=lambda x:-profile[x])[:36])
    need=8 if count==COLS else 3
    if len(peaks)<need:
        return None
    scale=.23 if count==COLS else .045
    best=None
    for lo in peaks:
        for hi in peaks:
            if hi-lo<expected_step*(count-4)*(1-scale) or hi<=lo:
                continue
            for first in range(3):
                for last in range(count-2,count+1):
                    step=(hi-lo)/(last-first)
                    if abs(step/expected_step-1)>scale:
                        continue
                    a=lo-step*first
                    if a<minimum-1 or a+count*step>maximum+1:
                        continue
                    points=[]
                    for i in range(count+1):
                        z=round(a+step*i)
                        idx=max(range(max(0,z-2),min(len(profile),z+3)),
                                key=lambda j:profile[j],default=None)
                        if idx is not None and profile[idx]>=23:
                            points.append((i,idx))
                    if sum(0<i<count for i,j in points)<need or len(points)<need+1:
                        continue
                    # Reajustar la posición inicial y el paso por mínimos cuadrados.
                    xm=sum(i for i,j in points)/len(points)
                    ym=sum(j for i,j in points)/len(points)
                    slope=sum((i-xm)*(j-ym) for i,j in points)/sum((i-xm)**2 for i,j in points)
                    intercept=ym-xm*slope
                    err=sum(abs(intercept+i*slope-j) for i,j in points)/len(points)
                    if err>.97 or abs(slope/expected_step-1)>scale:
                        continue
                    rank=(sum((1+.01*profile[j]) for i,j in points)
                          -err*2-abs(intercept-expected_start)/expected_step*.34)
                    # El borde derecho del panel coincide con su marco. La primera
                    # columna tiene una línea fiable aunque la última no la tenga.
                    if count==COLS and points[0][0]==0:
                        rank+=1.3
                    if best is None or rank>best[0]:
                        best=(rank,intercept,slope)
    return best[1:] if best else None


def locate_grid(raw,w,h,near):
    """Solo al calibrar o con Ctrl + F11. Devuelve la cuadrícula del mismo recorte."""
    x,y,r,b=near
    cell=(r-x)/COLS
    xs=line_strengths(raw,w,h,True,y+round(cell*.16),b-round(cell*.16),cell)
    xf=fit_axis(xs,COLS,cell,x,0,w)
    if not xf:
        return None
    left,step=xf
    x0=max(0,round(left))
    x1=min(w,round(left+COLS*step))
    ys=line_strengths(raw,w,h,False,x0,x1,step)
    yf=fit_axis(ys,ROWS,step,y,0,h)
    if not yf:
        return None
    top,row=yf
    rect=x0,round(top),x1,round(top+row*ROWS)
    pad=margin(rect)
    if not area_valid(rect) or rect[1]<pad or rect[3]+pad>h:
        return None
    return rect


def calibration_region(near,window):
    x,y,r,b=near
    l,t,right,bottom=window
    # Incluir el extremo derecho de la mochila y un margen para corregir
    # desviaciones al señalar las esquinas. Nunca se sale del área de juego.
    cell=(r-x)/COLS
    a=max(l, min(x-round(cell*.55),right-round(13.4*cell)))
    return (a,max(t,y-round(cell*.82)),min(right,max(r+round(cell*.6),min(right,x+round(17*cell)))),
            min(bottom,b+round(cell*.82)))


def unpack_grid(raw,region,box):
    a,c,right,bottom=region
    x,y,r,b=box
    m=margin(box)
    w=right-a
    if not (a<=x<r<=right and c<=y-m<b+m<=bottom and len(raw)==w*(bottom-c)*4):
        raise ValueError("La cuadrícula no cabe en la zona de lectura.")
    return b''.join(raw[4*(j*w+x-a):4*(j*w+r-a)] for j in range(y-c-m,b-c+m))


def capture_state(raw,w,h,m,frame=None,details=False):
    signature,pixels=extract_regions(raw,w,h,m)
    if frame is not None and not matches(frame,signature) and not grid_present(raw,w,h,m):
        return None
    state=signature,occupied(pixels,w,h)
    if not details:
        return state
    return state+(grid_features(pixels,w,h),visible_sockets(pixels,w,h,state[1]),
                  puentes(pixels,w,h,state[1]))


def cubiertas(pixels,w,h):
    """La parte oscura de una ficha puede simular una casilla vacía,
    y el texto puede simular una llena. Detectar ambas en el mismo recorte."""
    xs=[tuple(4*int((i+k/11)*w/COLS) for k in range(1,11)) for i in range(COLS)]
    tapadas=set()
    for j in range(ROWS):
        ys=tuple(4*w*int((j+k/11)*h/ROWS) for k in range(1,11))
        for i,col in enumerate(xs):
            negros=0
            for y in ys:
                for x in col:
                    p=x+y
                    negros+=max(pixels[p],pixels[p+1],pixels[p+2])<4
            if negros>=47:
                tapadas.add((i,j))
    return frozenset(tapadas)


def marco_parcial(data,w,h,m,frame):
    """Una ficha puede ocultar la fila superior y la mitad del marco.
    Exigir la franja opuesta casi intacta y separadores en ambos sentidos."""
    if not frame or len(frame)!=48:
        return False
    bandas,pix=extract_regions(data,w,h,m)
    def fiable(i):
        return sum(len(f)==m and sum(abs(a-b) for a,b in zip(f,g))<=m*6
                   for f,g in zip(frame[i:i+24],bandas[i:i+24]))>=21
    if not (fiable(0) or fiable(24)) or len(cubiertas(pix,w,h))<3:
        return False
    cw=w/COLS
    radio=max(2,round(cw*.065))
    for vertical,carga,origen,paso,n in ((True,COLS,0,cw,7),(False,ROWS,m,h/ROWS,2)):
        desde,hasta=(m,m+h) if vertical else (0,w)
        perfil=line_strengths(data,w,h+2*m,vertical,desde,hasta,cw)
        if sum(max(perfil[u-radio:u+radio+1],default=0)>=17
               for u in (round(origen+i*paso) for i in range(1,carga)))<n:
            return False
    return True


def sombra_de_pieza(pix,w,h,celda):
    """Dibujo flotante sobre el fondo vacío de una casilla. Este control
    solo se aplica con una silueta de equipo realzada y sin pieza dentro."""
    i,j=celda
    oscuras=fondo=0
    for v in range(12):
        fila=int((j+.12+.76*(v+.5)/12)*h/ROWS)*w
        for u in range(12):
            p=4*(fila+int((i+.12+.76*(u+.5)/12)*w/COLS))
            b,g,r=pix[p:p+3]
            oscuras+=max(r,g,b)<15
            fondo+=((b>=22 and b-r>=14 and b-g>=13) or
                    (g>=22 and g-r>=14 and g-b>=13))
    return oscuras>=66 and fondo<=3


def estado_panel(raw,region,box,frame,target=None):
    """Mochila, selección, equipo y zonas tapadas, con una única captura."""
    x,y,r,b=box
    data=unpack_grid(raw,region,box)
    m=margin(box)
    sample=capture_state(data,r-x,b-y,m,frame,True)
    if not sample and marco_parcial(data,r-x,b-y,m,frame):
        sample=capture_state(data,r-x,b-y,m,None,True)
    if not sample:
        return None
    pix=data[4*m*(r-x):-4*m*(r-x)]
    sel=selected_item(pix,r-x,b-y,target) if target is not None else None
    if sel and not sel<=sample[1]:
        sel=None
    realzados=set()
    slots=equipo.escanear(raw,region,box,grid_features,visible_sockets,realzados)
    if slots and realzados:
        sombras={q for q in sample[1] if sombra_de_pieza(pix,r-x,b-y,q)}
        if sombras:
            limpias=sample[1]-sombras
            rasgos={q:v if q not in sombras else (0,)*len(v) for q,v in sample[2].items()}
            centros=visible_sockets(pix,r-x,b-y,limpias)
            enlaces=puentes(pix,r-x,b-y,limpias)
            sample=(sample[0],limpias,rasgos,centros,enlaces)
            if sel and not sel<=limpias:
                sel=None
    return sample+(sel,slots,cubiertas(pix,r-x,b-y))


def proteger_lectura(inv,sample,gestos,movimiento,objetivo,observaciones):
    """El mapa se modifica localmente. Una pérdida parcial en una pieza
    ajena a una entrega no justifica volver a partirla en varios objetos."""
    if not inv.revision:
        return sample
    _,now,features,sockets,enlaces=sample[:5]
    tapadas=sample[7] if len(sample)>7 else frozenset()
    conocidas=inv.ocupadas
    ajenas=set()
    if movimiento and not observaciones:
        for r in inv.zonas:
            if r in gestos or objetivo in r:
                continue
            if r&now and not r<=now and r&tapadas:
                ajenas.update(r)
    inciertas=(set(tapadas)|ajenas)-set().union(*gestos)
    # Una esquina oscura aislada no demuestra una retirada. Solo corregir
    # la máscara cuando persiste el dibujo original y no hay destino nuevo.
    # No devolver casillas de una pieza en mano, ni corregir contra el gesto.
    if (features and inv.rasgos and now<conocidas and not gestos and
            not movimiento and not observaciones and not inv.cursor):
        for r,p in inv.zonas.items():
            faltan=r-now
            if (len(r)<4 or len(faltan)!=1 or not p.firma or r&tapadas or
                    p.numero in inv.destinos or p.numero==inv.mano):
                continue
            if distancia(p,item_signature(features,r))<=.14:
                inciertas.update(faltan)
    if not inciertas:
        return sample
    # Mantener también la referencia visual de las partes bajo el panel.
    # Nunca recuperar aquí el hueco del objeto que se está trasladando.
    celdas=(now-inciertas)|(conocidas&inciertas)
    if features and inv.rasgos:
        features=dict(features)
        features.update({k:inv.rasgos[k] for k in inciertas if k in inv.rasgos})
    enlaces={e:n for e,n in enlaces.items() if not (inciertas & set(e))}
    enlaces.update({e:n for e,n in inv.enlaces.items() if inciertas & set(e)})
    return (sample[0],frozenset(celdas),features,sockets,enlaces)+sample[5:]


QUALITY = frozenset(('oro','rosa'))
STARRED = CON_MARCA
LABELS = {'oro':'Calidad', 'rosa':'Calidad + huecos', 'gris':'Sin indicios',
          'azul':'Engarces', 'pila':'Pila', '?':'Sin confirmar'}
OUTLINE = {'oro':'#ffdb6c', 'rosa':'#ff9dd7', 'gris':'#c3cad0',
           'azul':'#86eaff', 'pila':'#b8c5d6'}
# Los códigos se separan por más del doble de la tolerancia de lectura.
PALETTE = {}
for _w in (1, 2):
    for _h in (1, 2, 3, 4):
        PALETTE[_w, _h, 'oro'] = (255, 183+22*(_h-1), 47 if _w==1 else 94)
        PALETTE[_w, _h, 'rosa'] = (255, 80+23*(_h-1), 181 if _w==1 else 229)
        PALETTE[_w, _h, 'azul'] = (39 if _w==1 else 92,191+20*(_h-1),255)
        _v = 65+19*(_h-1)
        _t = 13 if _w==1 else -13
        PALETTE[_w, _h, 'gris'] = (_v+_t,_v,_v-_t)
PALETTE[1,1,'pila']=(68,81,119)
# La búsqueda rápida permite descartar clics del escenario sin examinar toda la imagen.
LOOKUP = [[] for _ in range(256)]
for _code, (_r,_g,_b) in PALETTE.items():
    for _red in range(max(0,_r-8),min(256,_r+9)):
        LOOKUP[_red].append((_code,_g,_b))


def decode_color(r,g,b):
    for code,green,blue in LOOKUP[r]:
        if abs(g-green)<=7 and abs(b-blue)<=8:
            return code
    return None


def color_match(pixels,offset,target):
    r,g,b=target
    return (abs(pixels[offset+2]-r)<=8 and abs(pixels[offset+1]-g)<=7
            and abs(pixels[offset]-b)<=8)


def label_body(raw,width,l,t,r,b,cell,kind):
    """Evidencia independiente del matiz. También para el camino rápido."""
    if not (.54*cell <= b-t <= 1.94*cell and r-l >= 1.12*cell):
        return False
    ink=dark=overlay=azul_filtro=0
    votes=dict(oro=0,rosa=0,azul=0)
    for j in range(1,16):
        row=t+(b-t)*j//16
        for i in range(1,36):
            p=4*(row*width+l+(r-l)*i//36)
            z,g,a=raw[p:p+3]
            ink+=max(a,g,z)>=120
            dark+=max(a,g,z)<=82
            overlay+=abs(a-16)<=4 and abs(g-24)<=4 and abs(z-31)<=5
            # Fondo celeste del filtro (3,26,33,245) sobre suelo coloreado.
            # El aviso opaco del propio Marcador queda fuera de este rango.
            azul_filtro+=3<=a<=13 and 25<=g<=35 and 32<=z<=42
            votes['oro']+=26<=a<=46 and 16<=g<=33 and z<=13 and a-z>=20
            votes['rosa']+=32<=a<=55 and g<=18 and 24<=z<=46 and a-g>=20
            votes['azul']+=25<=z<=45 and a<=13 and 18<=g<=38 and z-a>=19
    if dark<175 or ink<12 or (overlay>145 and
            not (azul_filtro>=280 and kind in ('azul','neutro'))):
        return False
    # Un fondo saturado contradictorio invalida el borde. El resaltado
    # al señalar puede neutralizar el color, como en los guantes.
    if kind=='neutro':
        return next((k for k,n in votes.items() if n>=280),None)
    return not any(n>=200 and k!=kind for k,n in votes.items())


def interrupted_border(pixels,width,height,x,y,cell):
    """Segundo análisis del MISMO recorte. Admite cursor y pequeños cortes.
    No amplía la paleta. Exige dos líneas del mismo tono y al menos un lateral.
    """
    if len(pixels)!=width*height*4 or not (0<=x<width and 0<=y<height):
        return None
    d=max(4,round(.19*cell))
    probes=[a for a in range(x-5*d,x+5*d+1,d) if 0<=a<width]
    min_h=max(9,round(.36*cell))
    max_h=round(2.5*cell)
    lines=[]
    for j in range(max(0,y-max_h),min(height,y+max_h+1)):
        votes={}
        for i in probes:
            p=(j*width+i)*4
            code=decode_color(pixels[p+2],pixels[p+1],pixels[p])
            if code:
                votes.setdefault(code,[]).append(i)
        for k,points in votes.items():
            if len(points)<4 or points[-1]-points[0]<3*d:
                continue
            tint=PALETTE[k]
            def check(i):
                return color_match(pixels,(j*width+i)*4,tint)
            # No confundir otros carteles del mismo tono a ambos lados.
            lo,hi=points[0],points[-1]
            if sum(check(i) for i in range(lo,hi+1,2))<.32*(hi-lo+1):
                continue
            for sign in (-1,1):
                p=lo if sign<0 else hi
                last=p
                while 0<=p<width and abs(last-p)<=3:
                    if check(p):
                        last=p
                    p+=sign
                if sign<0: lo=last
                else: hi=last
            if (hi-lo>=.73*cell and lo-d*2<=x<=hi+d*2):
                lines.append((j,k,lo,hi))
            if len(lines)>16:
                return None
    codes=set()
    for top,key,l,r in lines:
        if top>y:
            break
        for bot,other,L,R in lines:
            if key!=other or bot<y or not min_h<=bot-top<=max_h:
                continue
            if not ((l<=x<=r) or (L<=x<=R)):
                continue
            if min(r,R)-max(l,L)<.62*cell:
                continue
            for a,b in ((l,L),(r,R)):
                if abs(a-b)>3 or not 0<a<width-1:
                    continue
                for c in range(max(0,a-1),min(width,a+2)):
                    score=sum(color_match(pixels,((top+(bot-top)*i//12)*width+c)*4,PALETTE[key])
                              for i in range(1,12))
                    if score>=8 and label_body(pixels,width,max(l,L),top,min(r,R),bot,cell,key[2]):
                        codes.add(key)
                        break
    return codes.pop() if len(codes)==1 else None


def label_at(pixels, width, height, x, y, cell):
    """Reconoce el borde continuo que encierra el puntero. No lee el texto."""
    if len(pixels)!=width*height*4 or not (0<=x<width and 0<=y<height):
        return None
    # Buscar dos horizontales del mismo tono con suficiente recorrido.
    # Probar a ambos lados para admitir clics en los extremos y el cursor.
    gap=max(4,round(0.13*cell))
    offsets=[a for a in (x-gap,x+gap,x) if 0<=a<width]
    min_run=max(18,round(.78*cell))
    def border(row):
        start=row*width*4
        for anchor in offsets:
            p=start+anchor*4
            if not LOOKUP[pixels[p+2]]:
                continue
            code=decode_color(pixels[p+2],pixels[p+1],pixels[p])
            if not code:
                continue
            tint=PALETTE[code]
            def same(col, line=row):
                a=(line*width+col)*4
                return color_match(pixels,a,tint)
            left=right=anchor
            while left>0 and same(left-1):
                left-=1
            while right+1<width and same(right+1):
                right+=1
            if right-left+1>=min_run and left<=x<=right:
                return row,code,left,right
        return None

    max_h=round(cell*2.50)
    min_h=max(9,round(cell*.36))
    edges=[]
    for row in range(max(0,y-max_h),min(height,y+max_h+1)):
        line=border(row)
        if line:
            edges.append(line)
    found=set()
    for top,code,l,r in edges:
        if top>y:
            break
        for bottom,other,l2,r2 in edges:
            if other!=code or bottom<y or not min_h<=bottom-top<=max_h:
                continue
            if abs(l-l2)>3 or abs(r-r2)>3:
                continue
            # Una vertical real evita confundir el hueco entre dos etiquetas.
            tint=PALETTE[code]
            visible=[col for col in (l,r) if 0<col<width-1]
            if visible:
                best=0
                for col in visible:
                    for side in range(max(0,col-1),min(width,col+2)):
                        n=0
                        for i in range(1,10):
                            a=((top+(bottom-top)*i//10)*width+side)*4
                            n+=int(color_match(pixels,a,tint))
                        best=max(n,best)
                if best<6:
                    continue
            else:
                # Si el cartel excede el recorte, pedir también el fondo clásico.
                target={'oro':(34,23,3),'rosa':(43,8,34),'azul':(3,26,33)}.get(code[2],(15,15,15))
                matches_bg=0
                for i in range(1,8):
                    for j in range(1,12):
                        a=((top+(bottom-top)*i//8)*width+l+(r-l)*j//12)*4
                        matches_bg+=int(all(abs(pixels[a+2-k]-target[k])<=15 for k in range(3)))
                if matches_bg<12:
                    continue
            if label_body(pixels,width,l,top,r,bottom,cell,code[2]):
                found.add(code)
    return found.pop() if len(found)==1 else None


def side_kind(r,g,b):
    # La saturación del borde fino puede bajar. No usar el color del texto.
    y=(77*r+150*g+29*b)//256
    if 42<=y<=137 and max(r,g,b)-min(r,g,b)<=34:
        return 'gris'
    if 138<=y<=245 and max(r,g,b)-min(r,g,b)<=18:
        return 'neutro'
    if 130<=y<=230 and b-r>=25 and g-r>=max(15,.46*(b-r)) and b>=g-5:
        return 'azul'
    if 155<=y<=245 and r-b>=31 and g-b>=13 and r>=g-6:
        return 'oro'
    if 119<=y<=220 and r-g>=29 and b-g>=13 and r>=b-8:
        return 'rosa'
    return None


def panel_label(pixels,width,height,x,y,cell):
    """Fallback por geometría. Valida dos laterales, el relleno y los dos bordes.
    Si la tonalidad identifica la familia pero no la talla, aplaza esta última.
    """
    if len(pixels)!=width*height*4 or not (0<=x<width and 0<=y<height):
        return None
    scale=max(1,round(cell*.036))
    def brightness(col,row):
        p=(row*width+col)*4
        return (pixels[p]*29+pixels[p+1]*150+pixels[p+2]*77)>>8
    # Perfil a los dos lados de la posición, sin acudir a otra captura.
    def sides(sign):
        cols=range(x,0,-1) if sign<0 else range(x,width-1)
        hits=[]
        step=scale*2
        taps=[i for i in range(y-7*scale,y+7*scale+1,scale) if 0<=i<height]
        if len(taps)<6:
            return []
        for i in cols:
            if not (0<=i-sign*step<width):
                continue
            anchor=brightness(i,y)
            if not 35<=anchor<=250:
                continue
            if anchor-brightness(i-sign*step,y)<12:
                continue
            strong=[]
            for j in taps:
                v=brightness(i,j)
                if abs(v-anchor)<=16 and v-brightness(i-sign*step,j)>=16:
                    strong.append(j)
            if len(strong)<6:
                continue
            pos=[(j*width+i)*4 for j in strong]
            tint=tuple(sorted(pixels[p+t] for p in pos)[len(pos)//2] for t in (2,1,0))
            exact=decode_color(*tint)
            kind=exact[2] if exact else side_kind(*tint)
            if kind is not None:
                # Los trazos de letras no cubren la altura de una etiqueta.
                extent=max(9,round(cell*.58))
                reach=range(max(0,y-extent),min(height,y+extent+1),scale)
                if sum(abs(brightness(i,j)-anchor)<=16 for j in reach)*scale < .46*cell:
                    continue
                hits.append((i,tint,kind))
                if len(hits)>=8:
                    break
        return hits
    left=sides(-1)
    if not left:
        return None
    right=sides(1)
    if not right:
        return None
    found=set()
    for a,col,kind in left:
        for b,other,kind2 in right:
            if kind!=kind2 or b-a<cell*.85:
                continue
            if max(abs(j-k) for j,k in zip(col,other))>24:
                continue
            ref=sum((col[i]+other[i])*v for i,v in enumerate((77,150,29)))//512
            # Exigir tramos horizontales sobre un relleno más oscuro.
            xs=[a+round((b-a)*t/22) for t in range(1,22)]
            def edge(sign):
                for i in range(y,y+sign*(int(cell*2.5)+1),sign):
                    if not (0<=i<height and 0<=i-sign*scale<height):
                        break
                    if min(abs(brightness(a,i)-ref),abs(brightness(b,i)-ref))>40:
                        continue
                    votes=0
                    for j in xs:
                        v=brightness(j,i)
                        if (abs(v-ref)<=max(25,ref*.25)
                                and v-brightness(j,i-sign*scale)>=18):
                            votes+=1
                    if votes>=12:
                        beyond=i+sign*scale*2
                        if 0<=beyond<height and all(abs(brightness(t,beyond)-ref)<18 for t in (a,b)):
                            continue
                        return i
                return None
            top=edge(-1)
            if top is None:
                continue
            bottom=edge(1)
            if bottom is None:
                continue
            # Una o dos líneas del nombre. Evita la barra de oro, las celdas
            # de equipo y los mensajes de la propia aplicación.
            ratio=(bottom-top)/cell
            if kind in ('gris','pila'):
                if not (.60<=ratio<=.89 or 1.10<=ratio<=1.46):
                    continue
            elif not (.69<=ratio<=.99 or 1.12<=ratio<=1.86):
                continue
            if sum(abs(brightness(i,j)-ref)<=19
                   for i in (a,b) for j in range(top+1,bottom))<1.38*(bottom-top-1):
                continue
            # Debe haber letras claras centradas en todas las líneas, incluso
            # si el fondo o el borde han cambiado al colocar el puntero.
            lines=1 if ratio<1 else 2
            def contains_letters(line):
                ctr=top+round((bottom-top)*(line+.5)/lines)
                half=max(2,round((bottom-top)*.22/lines))
                reads=hits=0
                for j in range(ctr-half,ctr+half+1,scale):
                    for i in xs[2:-2]:
                        p=(j*width+i)*4
                        hits+=max(pixels[p],pixels[p+1],pixels[p+2])>=126
                        reads+=1
                return hits>=reads*.085
            if not all(contains_letters(i) for i in range(lines)):
                continue
            body=label_body(pixels,width,a,top,b,bottom,cell,kind)
            if not body:
                continue
            if kind=='neutro':
                # Borde aclarado sin talla. Exigir mayoría absoluta del fondo.
                found.add((0,0,body))
                continue
            # Los dos laterales deben corroborar el código para confiar en la talla.
            one,two=decode_color(*col),decode_color(*other)
            if one is not None and one==two and one[2]==kind:
                found.add(one)
            elif kind!='pila':
                found.add((0,0,kind))
    return found.pop() if len(found)==1 else None


def label_margins(cell):
    # La etiqueta completa puede medir más de seis casillas de ancho.
    # Dejar suficiente espacio a ambos lados de un clic en un extremo.
    return round(8*cell),round(2.55*cell)


def classify(pixels,width,height,x,y,cell,near=False):
    """Usa una sola imagen. En la prueba manual admite apuntar justo debajo."""
    args=(pixels,width,height,x,y,cell)
    def detect(args):
        continuous=label_at(*args)
        fast=continuous or interrupted_border(*args)
        panel=panel_label(*args)
        if fast and panel and fast!=panel:
            if fast[2]!=panel[2]:
                return None
            # En un extremo del recuadro el perfil lateral puede perder
            # la talla. Confirmarla con ambas horizontales y una vertical.
            if not panel[0] and (not continuous or interrupted_border(*args)==fast):
                return fast
            return (0,0,fast[2])
        return fast or panel
    code=detect(args)
    if code or not near:
        return code
    # Una comprobación manual sin desplegar la ficha puede apuntar a pocos
    # píxeles por debajo del nombre. Nunca desplazar un clic de recogida.
    j=y-round(cell*.31)
    if j<0:
        return None
    args=(pixels,width,height,x,j,cell)
    return detect(args)


def label_desc(code):
    w,h,kind=code
    size=f'{w}×{h}' if w and h else 'tamaño al abrir'
    if not w and getattr(code,'opciones',()):
        size=' o '.join(f'{a}×{b}' for a,b in code.opciones)
    return f'{LABELS[kind]} · {size}'


# Mochila de 12 × 5. El modelo prueba la primera posición libre, por columnas.
# Una simulación compatible es una estimación, no una confirmación del servidor.
# El filtro ya instalado comunica las ocho formas estándar. Las cuatro
# anchas solo se usan para la lectura física y la selección de la mochila.
POSITIONS = {s:TODAS_POSICIONES[s] for s in FILTRO}


def ordered_quality(before,after,clicks):
    """Simula el lote. Para una talla pendiente exige coincidencia entre
    todas las colocaciones posibles y las casillas de la siguiente lectura."""
    before,after=frozenset(before),frozenset(after)
    if not before<=after or len(clicks)>100:
        return None
    if any((w,h,k) not in PALETTE and not (w==h==0 and k in ('azul','gris','oro','rosa'))
           for w,h,k in clicks):
        return None
    low=sum((w*h or 1) if k!='pila' else 0 for w,h,k in clicks)
    high=sum(w*h or 8 for w,h,k in clicks)
    if not low<=len(after-before)<=high:
        return None
    plans={before:()}
    for w,h,k in clicks:
        low-=(w*h or 1) if k!='pila' else 0
        high-=w*h or 8
        options={}
        shapes=((w,h),) if w else tuple(POSITIONS)
        def add(space,path):
            pending=len(after)-len(space)
            if low<=pending<=high:
                if space in options and options[space]!=path:
                    options[space]=None
                else:
                    options[space]=path
        for space,path in plans.items():
            if k=='pila':
                add(space,path)
            for u,v in shapes:
                if not low<=len(after)-len(space)-u*v<=high:
                    continue
                rect=next((r for r in POSITIONS[u,v] if r.isdisjoint(space)),None)
                if rect is None or not rect<=after:
                    continue
                updated=path
                if k in QUALITY and path is not None:
                    updated=path+(rect,)
                add(space|rect,updated)
        plans=options
        if not plans or len(plans)>128:
            return None
    result=plans.get(after)
    return list(result) if result is not None else None


def grid_features(pixels,w,h,cols=COLS,rows=ROWS):
    """16 medias de luz por casilla de una cuadrícula BGRX sin márgenes."""
    xs=[[4*int((i+.10+.80*(k+.5)/12)*w/cols) for k in range(12)]
          for i in range(cols)]
    features={}
    for j in range(rows):
        ys=[4*w*int((j+.10+.80*(k+.5)/12)*h/rows) for k in range(12)]
        for i,columnas in enumerate(xs):
            blocks=[0]*16
            for v,y in enumerate(ys):
                base=(v//3)*4
                for u,x in enumerate(columnas):
                    p=y+x
                    # El fondo azul o verde no forma parte del icono.
                    light=(pixels[p]+2*pixels[p+1]+pixels[p+2])//4
                    if light>34:
                        blocks[base+u//3]+=min(120,light-34)
            features[i,j]=tuple(n//9 for n in blocks)
    return features


def locate_item(signature,features,candidates,extra=(),objetivo=None):
    """Buscar solo entre rectángulos ocupados del mismo tamaño. Rechaza empates."""
    if not signature or not features:
        return None
    scores=[]
    for r in candidates:
        actual=item_signature(features,r)
        # La compensación de brillo solo es válida si tenemos el gesto y
        # la casilla de llegada. Un objeto nuevo puede tener el mismo dibujo.
        comparar=diferencia_iluminada if objetivo in r else visual_distance
        scores.append((min(comparar(ref,actual) for ref in (signature,)+extra),r))
    scores.sort(key=lambda p:p[0])
    if not scores or scores[0][0]>.24:
        return None
    if len(scores)>1 and scores[1][0]<scores[0][0]+.14:
        return None
    return scores[0][1]


def resolve_batch(before,after,clicks,uniform=False,boundary=None,ubicaciones=None,iconos=None,
                  usar_nombres=False):
    """Altas inequívocas por región y clase. No asigna marcas a pilas.
    Supone el primer hueco por columnas y el orden observado. Prueba primero
    un lote completo, después lecturas sobrantes o piezas sin lectura.
    No combina ambos fallos a ciegas ni elige una solución al agotar el límite.
    """
    if before is None or not clicks or len(clicks)>100:
        return {}
    base,goal=frozenset(before),frozenset(after)
    if not base<goal or any((w,h,k) not in PALETTE and not
            (w==h==0 and k in ('oro','rosa','azul','gris','?')) and not
            ((w,h) in POSITIONS and k=='?') for w,h,k in clicks):
        return {}
    minimum=sum((w*h or 1) if k!='pila' else 0 for w,h,k in clicks)
    maximum=sum(w*h or 8 for w,h,k in clicks)
    delta=len(goal)-len(base)

    def place(space,size):
        # El primer hueco puede no estar en la lectura final. Nunca saltarlo.
        rect=next((r for r in POSITIONS[size] if r.isdisjoint(space)),None)
        if not rect or not rect<=goal:
            return None
        # Ninguna pieza distinta puede atravesar la selección comprobada.
        if boundary and rect!=boundary and not rect.isdisjoint(boundary):
            return None
        return rect

    def merge(plans,space,known):
        # Dos recorridos en el mismo estado tienen los mismos futuros.
        # Solo sus coincidencias (región, clase) sobreviven a la unión.
        if space not in plans:
            plans[space]=known
        elif plans[space]!=known:
            # La propiedad concreta puede variar entre soluciones, pero si
            # en todas hay calidad o engarces, la misma estrella es segura.
            left={r:(k,i) for r,k,i in plans[space]}
            comun=set()
            for r,k,i in known:
                if r not in left:
                    continue
                anterior,j=left[r]
                if k==anterior or (uniform and k in STARRED and anterior in STARRED):
                    # Puede haber una estrella segura sin saber cuál de dos
                    # clics idénticos la produjo. No adjudicarle un nombre.
                    comun.add((r,k if k==anterior else 'especial',i if i==j else None))
            plans[space]=frozenset(comun)

    def solve(skip=False,missing=False):
        low,high=minimum,maximum
        plans={base:frozenset()}
        budget=6000
        for index,(w,h,k) in enumerate(list(clicks)+[(0,0,None)]):
            if missing:
                # Con clics ausentes se intercalan piezas sin clase, incluso
                # antes del primer registro o después del último. El área
                # creciente permite fusionar todas las rutas antes de avanzar.
                ceiling=len(goal)-low
                buckets=[[] for _ in range(ceiling+1)]
                for space in plans:
                    buckets[len(space)].append(space)
                for area,spaces in enumerate(buckets):
                    if area==ceiling:
                        break
                    for space in spaces:
                        for size in POSITIONS:
                            if area+size[0]*size[1]>ceiling:
                                continue
                            rect=place(space,size)
                            if rect:
                                new=space|rect
                                if new not in plans:
                                    buckets[len(new)].append(new)
                                merge(plans,new,plans[space])
                        if len(plans)>512:
                            return {}
            if k is None:
                break
            budget-=len(plans)
            if budget<0:
                return {}
            low-=(w*h or 1) if k!='pila' else 0
            high-=w*h or 8
            candidatas=((w,h),) if w else getattr(clicks[index],'opciones',()) or POSITIONS
            if not w and iconos and index in iconos and FORMA[iconos[index]] in candidatas:
                candidatas=(FORMA[iconos[index]],)
            if usar_nombres and getattr(clicks[index],'pistas',()):
                candidatas=tuple(s for s in candidatas if s in clicks[index].pistas)
            options={}
            for space,known in plans.items():
                free=len(goal)-len(space)
                if (skip or k=='pila') and (missing or free<=high):
                    merge(options,space,known)
                for size in candidatas:
                    if size not in POSITIONS:
                        continue
                    left=free-size[0]*size[1]
                    if left<(0 if skip else low) or (not missing and left>high):
                        continue
                    rect=place(space,size)
                    if rect:
                        updated=known if k=='pila' else known|{(rect,k,index)}
                        merge(options,space|rect,updated)
            plans=options
            if not plans:
                return None
            if len(plans)>512:
                return {}
        if goal not in plans:
            return None
        if ubicaciones is not None:
            ubicaciones.update({i:r for r,k,i in plans[goal] if i is not None})
        return {r:k for r,k,i in sorted(plans[goal],key=lambda item:min(item[0]))}

    if minimum<=delta<=maximum:
        complete=solve()
        if complete is not None:
            return complete
    if usar_nombres:
        return {}
    if maximum>=delta:
        return solve(skip=True) or {}
    return solve(missing=True) or {}


def item_size(rect):
    return len({x for x,y in rect}),len({y for x,y in rect})


def unique_regions(delta,readings,boundary=None):
    """Comprobación independiente cuando falla el orden. Solo lotes
    completos con tallas conocidas y cobertura exacta de las altas.
    Nunca elegir entre dos posiciones intercambiables por orden arbitrario."""
    if (not readings or len(readings)>60 or not delta
            or any(code not in PALETTE or code[2]=='pila' for code in readings)
            or sum(w*h for w,h,k in readings)!=len(delta)):
        return {}
    groups={}
    for w,h,kind in readings:
        groups.setdefault((w,h),[]).append(kind)
    # Si hay dos clases intercambiables del mismo tamaño, solo importa
    # si todas merecen la misma estrella.
    kinds={}
    for size,options in groups.items():
        if len(set(options))==1:
            kinds[size]=options[0]
        elif all(k in STARRED for k in options):
            kinds[size]='especial'
    if not kinds:
        return {}
    sizes=tuple(groups)
    count=[len(groups[size]) for size in sizes]
    shapes={}
    for size in sizes:
        for r in POSITIONS[size]:
            if r<=delta and (not boundary or r==boundary or r.isdisjoint(boundary)):
                shapes.setdefault(min(r),[]).append((sizes.index(size),r))
    cache={}
    def cover(cells):
        if not cells:
            return frozenset()
        key=cells,tuple(count)
        if key in cache:
            return cache[key]
        if len(cache)>1000:
            raise OverflowError
        common=None
        for index,rect in shapes.get(min(cells),()):
            if count[index]==0 or not rect<=cells:
                continue
            count[index]-=1
            rest=cover(cells-rect)
            count[index]+=1
            if rest is None:
                continue
            kind=kinds.get(sizes[index])
            path=rest|{(rect,kind)} if kind else rest
            common=path if common is None else common & path
            if not common:
                break
        cache[key]=common
        return common
    try:
        return dict(sorted(cover(frozenset(delta)) or (),key=lambda pair:min(pair[0])))
    except OverflowError:
        return {}


def contrast_match(a,b):
    """Segundo criterio solo con un traslado observado y geometría exacta."""
    if not a or not b or len(a)!=len(b):
        return False
    sa,sb=sum(a),sum(b)
    if min(sa,sb)<.32*max(sa,sb) or min(max(a)-min(a),max(b)-min(b))<14:
        return False
    distance=sum(abs(x/sa-y/sb) for x,y in zip(a,b))/2
    return distance<=.26


def visible_sockets(pixels,w,h,occupied_cells,cols=COLS,rows=ROWS):
    """Símbolo de engarce de la mochila. Coordenadas en medias casillas.
    Busca el rombo con cruz, el fondo azulado y el anillo oscuro, no el
    azul del texto de la ficha ni el del fondo de la pieza."""
    cw,ch=w/cols,h/rows
    cell=(cw+ch)/2
    if len(pixels)!=4*w*h or cell<24:
        return frozenset()
    scale=cell/52
    def at(x,y):
        p=(y*w+x)*4
        return pixels[p],pixels[p+1],pixels[p+2]
    def bright(x,y):
        b,g,r=at(x,y)
        return b>=160 and g>=116 and b>=g and b-r>=14
    def offset(dx,dy):
        return round(scale*dx),round(scale*dy)
    # Puntas, ejes y tramos inclinados. Se permite el suavizado de píxeles.
    arms=[offset(dx,dy) for dx in (-8,-4,0,4,8) for dy in (0,)]
    arms.extend(offset(0,dy) for dy in (-8,-4,4,8))
    diamond=[offset(dx,dy) for sx in (-1,1) for sy in (-1,1)
             for dx,dy in ((sx*6,sy*2),(sx*3,sy*5))]
    ring=[offset(11*math.cos(j*math.pi/8),11*math.sin(j*math.pi/8)) for j in range(16)]
    adjacent=[(0,0),(0,1),(1,0),(0,-1),(-1,0)]
    bg=[offset(sx*k,sy*k) for sx in (-1,1) for sy in (-1,1) for k in (2,5)]
    def test(x,y):
        def stroke(dx,dy):
            return any(bright(x+dx+i,y+dy+j) for i,j in adjacent)
        if sum(stroke(dx,dy) for dx,dy in arms)<7:
            return False
        if sum(stroke(dx,dy) for dx,dy in diamond)<6:
            return False
        blue=0
        for dx,dy in bg:
            b,g,r=at(x+dx,y+dy)
            blue+=b-r>=24 and b-g>=12 and 46<=b<188
        if blue<4:
            return False
        return sum(at(x+dx,y+dy)[1]<98 for dx,dy in ring)>=12
    tol=max(3,round(.09*cell)) if cols!=COLS else max(2,round(.06*cell))
    centers=set()
    for u in range(1,2*cols):
        for v in range(1,2*rows):
            # Los puntos entre celdas pertenecen al interior de una pieza.
            if not all((i,j) in occupied_cells for i in {(u-1)//2,u//2}
                       for j in {(v-1)//2,v//2}):
                continue
            x0,y0=round(u*cw/2),round(v*ch/2)
            if any(bright(x,y) and test(x,y) for y in range(y0-tol,y0+tol+1)
                   for x in range(x0-tol,x0+tol+1)):
                centers.add((u,v))
    return frozenset(centers)


def has_socket(rect,centers):
    if not rect or not centers:
        return False
    x,y=min(rect)
    width,height=item_size(rect)
    return any(2*x<u<2*(x+width) and 2*y<v<2*(y+height) for u,v in centers)


def socket_regions(cells,centers):
    """Acotar el objeto que contiene cada engarce a las altas libres.
    Si hay varias tallas o posiciones compatibles no se presupone el tamaño.
    El borde de una pieza no puede atravesar el centro de un engarce."""
    if not centers or not cells:
        return set()
    possible=[r for group in POSITIONS.values() for r in group
              if r<=cells and has_socket(r,centers)]
    found=set()
    for uv in centers:
        choices=[r for r in possible if has_socket(r,(uv,))]
        if len(choices)==1:
            found.add(choices[0])
    return {r for r in found if all(r==q or r.isdisjoint(q) for q in found)}


def project_move(rect,grab,target):
    """Huella provisional para encadenar gestos antes de la próxima lectura.
    No se puede confirmar una marca ni pintar un destino con esta previsión."""
    if not rect or grab not in rect or not target:
        return None
    dx,dy=target[0]-grab[0],target[1]-grab[1]
    proposal=frozenset((i+dx,j+dy) for i,j in rect)
    if proposal in TODAS_POSICIONES.get(item_size(rect),()):
        return proposal
    return None


def project_inside(rect,grab,target):
    """Limitar la hipótesis al borde. La lectura final debe confirmarla."""
    if not rect or grab not in rect or not target:
        return None
    u,v=target
    if not (0<=u<COLS and 0<=v<ROWS):
        return None
    w,h=item_size(rect)
    x,y=min(rect)
    left=max(0,min(COLS-w,x+u-grab[0]))
    top=max(0,min(ROWS-h,y+v-grab[1]))
    return project_move(rect,(x,y),(left,top))


def traslado_incompleto(antes,ahora,gestos,previstas):
    """Un único gesto, con destino libre antes de soltar y solo parte
    de su huella visible. No publicar los trozos como objetos nuevos.
    Cualquier otro cambio se deja al conciliador de equipo e intercambios."""
    if antes is None or len(gestos)!=1:
        return False
    origen,punto=next(iter(gestos.items()))
    destino=previstas.get(origen)
    if (not destino or origen==destino or punto not in destino
            or FORMA.get(origen)!=FORMA.get(destino) or not origen<=antes):
        return False
    resto=antes-origen
    return (destino.isdisjoint(resto) and resto<ahora and
            ahora-resto<destino and not origen<=ahora)


def move_source(cursor,tracked,transfers,projected):
    # La misma casilla prevista por dos piezas es una ambigüedad, no
    # evidencia suficiente para traspasar la marca de una a otra.
    candidates=[r for r in tracked if (cursor in r if r not in transfers else
                cursor in projected.get(r,()) or transfers[r]==cursor)]
    return candidates[0] if len(candidates)==1 else None


def confirm_gestures(before,now,previous,icons,features,targets,projected):
    """Una secuencia puede terminar antes de la siguiente lectura.
    Vaciar simultáneamente los orígenes y comparar las huellas previstas
    con toda la ocupación final, sin confiar solo en una casilla de llegada."""
    if (before is None or not projected or projected.keys()!=targets.keys()
            or any(r not in previous or not r<=before for r in targets)):
        return {}
    if before==now:
        # Un intercambio no libera casillas. Exigir un ciclo completo y
        # que los dibujos favorezcan la permutación sobre el estado anterior.
        if len(targets)<2 or set(projected.values())!=set(targets):
            return {}
        for src,dest in projected.items():
            if src!=dest:
                obs=item_signature(features,dest)
                d=visual_distance(icons.get(src),obs)
                if d>.24 or d+.06>visual_distance(icons.get(dest),obs):
                    return {}
    filled=set(before)-set().union(*targets)
    for r,dest in projected.items():
        if (dest not in TODAS_POSICIONES[item_size(r)] or targets[r] not in dest
                or not dest<=now or not dest.isdisjoint(filled)):
            return {}
        known=icons.get(r)
        actual=item_signature(features,dest)
        if known and actual and visual_distance(known,actual)>.24 and not contrast_match(known,actual):
            return {}
        filled.update(dest)
    if filled!=now:
        return {}
    return {r:d for r,d in projected.items() if r!=d}




def track_items(before,now,previous,icons,features,clicks,rescue=None,
                source=None,target=None,transfers=None,moving=False,
                rescue_kind='oro',sockets=frozenset(),batch_start=None,projections=None,selection=None,
                variantes=None,ubicaciones=None,enlaces=None):
    """Actualiza regiones y categoría sin conservar capturas. Primero traslados,
    luego botín en los huecos restantes. Una firma nunca concede calidad."""
    kept={}
    pending={}
    moved={}
    hints=dict(transfers or {})
    variantes=variantes or {}
    if source is not None:
        hints[source]=target
    changed=now-before if before is not None else set()
    if hints and not clicks:
        moved=confirm_gestures(before,now,previous,icons,features,hints,projections)
        kept.update({dst:previous[src] for src,dst in moved.items()})
    for rect,kind in previous.items():
        if rect in moved:
            continue
        stored=icons.get(rect)
        if rect<=now:
            current=item_signature(features,rect)
            # La misma ubicación prevalece para dos dibujos iguales. Solo
            # buscar un intercambio si el dibujo ha cambiado claramente.
            if (not stored or not current or
                    min(visual_distance(f,current) for f in (stored,)+variantes.get(rect,()))<.48):
                kept[rect]=kind
                continue
        if stored or rect in hints:
            pending[rect]=kind
    reserved=set().union(*kept)
    proposals={}
    for src in pending:
        # El destino puede ser un hueco liberado por otra pieza mientras
        # estaba pendiente la lectura. No limitarlo a las casillas nuevas.
        aim=hints.get(src)
        choices=[r for r in TODAS_POSICIONES[item_size(src)] if r<=now and r!=src
                 and r.isdisjoint(reserved)
                 and not any(p in r for src2,p in hints.items() if src2!=src) and
                 (r & changed or (src<=now and not changed) or aim in r)]
        aimed=[r for r in choices if aim in r]
        pattern=icons.get(src)
        dst=locate_item(pattern,features,aimed,variantes.get(src,()),aim)
        if not dst and len(aimed)!=len(choices):
            dst=locate_item(pattern,features,choices,variantes.get(src,()))
        if not dst and src in hints and not clicks and before is not None and before-now:
            # Si el dibujo es demasiado oscuro, el clic y un único hueco
            # compatible bastan. Una diferencia visual explícita lo invalida.
            exact=now-(before-src)
            if len(aimed)==1:
                possible=aimed[0]
            elif (aim is None or aim in exact) and before-src<=now and exact in choices:
                possible=exact
            else:
                possible=None
            if possible:
                candidate=item_signature(features,possible)
                if (not pattern or not candidate or
                        (possible==exact and aim in possible and before-src<=now
                         and contrast_match(pattern,candidate))):
                    dst=possible
        if dst:
            proposals[src]=dst
    for src,dst in proposals.items():
        if all(dst.isdisjoint(other) for key,other in proposals.items() if key!=src):
            moved[src]=dst
            kept[dst]=pending[src]
    if moving:
        # Una previsualización o ficha puede tapar el dibujo de una pieza
        # ajena. Conservarla si sigue ocupada y no hay destino que la desplace.
        blocked=set().union(*kept)
        for src,kind in pending.items():
            if (src not in hints and src not in moved and src<=now
                    and src.isdisjoint(blocked) and all(aim not in src for aim in hints.values())):
                kept[src]=kind
                blocked.update(src)
    # Una reubicación manual no consume ninguna lectura de botín. Al
    # completar una lectura tardía la referencia es la anterior al lote,
    # no el subconjunto de objetos que ya se vio al abrir la mochila.
    resolved={}
    if before is not None:
        reserved=set().union(*kept)
        retry=(batch_start is not None and batch_start<=before<=now and not moved and not moving)
        base=batch_start if retry else (now & before) | reserved
        boundary=selection if selection and selection<=now-base else None
        if ubicaciones is None:
            ubicaciones={}
        evidencias=vinculos.localizar(clicks,now-base,features)
        plan=resolve_batch(base,now,clicks,uniform=True,boundary=boundary,
                           ubicaciones=ubicaciones,iconos=evidencias)
        if (len(plan)<len(clicks) and not before-now and not moved and
                any(getattr(c,'pistas',()) for c in clicks) and
                all(c[2] not in ('pila','?') for c in clicks)):
            destinos={}
            propuesta=resolve_batch(base,now,clicks,uniform=True,boundary=boundary,
                         ubicaciones=destinos,iconos=evidencias,usar_nombres=True)
            if vinculos.validar_reparto(plan,propuesta,destinos,now-base,clicks,enlaces):
                plan=propuesta
                ubicaciones.update(destinos)
                for c in clicks:
                    if getattr(c,'pistas',()):
                        c.fuente='Nombre y hueco'
        if not plan and not before-now and not moved:
            plan=unique_regions(now-base,clicks,boundary=boundary)
            for r in plan:
                candidatos=[i for i,c in enumerate(clicks) if c[:2]==item_size(r)]
                if len(candidatos)==1:
                    ubicaciones[candidatos[0]]=r
        vinculos.comprobar(clicks,plan,ubicaciones,evidencias,sockets)
        for rect,kind in plan.items():
            # No pisar otra estrella si cambiaron los límites de una pieza.
            if rect not in kept and not rect.isdisjoint(reserved):
                continue
            resolved[rect]=kind
            if has_socket(rect,sockets):
                kind='rosa' if kind in QUALITY else 'azul'
            if kind in STARRED:
                kept[rect]=kind
        # A veces no se leyó el cartel. Un símbolo dentro de la única
        # región nueva compatible permite recuperar un engarce por sí solo.
        # No inferir el tamaño de una pieza seleccionando entre alternativas.
        if sockets and not moving and not moved and not before-now and not hints:
            free=now-base-set().union(*kept,*resolved)
            for rect in sorted(socket_regions(free,sockets),key=min):
                kept[rect]='azul'
    if rescue:
        previous_kind=kept.get(rescue)
        quality=rescue_kind in QUALITY or previous_kind in QUALITY
        socket=rescue_kind in ('azul','rosa') or previous_kind in ('azul','rosa')
        kept={r:k for r,k in kept.items() if r.isdisjoint(rescue)}
        kept[rescue]=('rosa' if quality and socket else 'azul' if socket else
                      'oro' if quality else 'manual')
    # Conservar el patrón de la primera lectura. Así un cursor, una animación
    # o una superposición temporal no lo sustituyen por un icono parcial.
    origins={dst:src for src,dst in moved.items()}
    active={r:icons.get(origins.get(r,r)) or item_signature(features,r) for r in kept}
    return kept,active,moved,resolved


def update_batch(before,after,starred,clicks,reset=False):
    """Interfaz para las simulaciones de ocupación sin datos de iconos."""
    if reset or before is None:
        return after, [], 'base'
    old=dict.fromkeys(starred,'oro')
    items,_,_,found=track_items(before,after,old,{},None,clicks)
    result=[r for r,k in items.items() if k in STARRED]
    if not after-before:
        reason='movimiento' if before-after else 'igual'
        if any(k!='pila' for w,h,k in clicks):
            reason='sin_hueco'
    elif not found:
        reason='incierto'
    else:
        reason='orden' if len(found)==sum(k!='pila' for w,h,k in clicks) else 'parcial'
    return after,result,reason


def batch_text(clicks,found,delta,count,late=False):
    total=sum(k in STARRED for _,_,k in clicks)
    placed=sum(k in STARRED for k in found.values())
    label="1 estrella" if count==1 else f"{count} estrellas"
    n=len(clicks)
    message=(f"{n} {'etiqueta' if n==1 else 'etiquetas'} · "
             f"{total} con ★ · {placed} {'ubicada' if placed==1 else 'ubicadas'}")
    if late:
        return message+'\nAún faltan casillas. Pulsa Ctrl + F8 sin mover objetos.'
    if not delta and total:
        return message+f'\nSin casillas nuevas · {label} en la mochila.'
    if total>placed:
        return message+'\nPosición dudosa. Señala la pieza y pulsa Ctrl + F8.'
    if any(k=='?' for _,_,k in clicks):
        return message+'\nPropiedad dudosa. Señala la pieza y pulsa Ctrl + F8.'
    if sum(map(len,found))<len(delta) and not any(k=='pila' for _,_,k in clicks):
        return message+f'\nHay casillas sin identificar · {label} en la mochila.'
    return message+f'\n{label} en la mochila.'


def quality_lines(pixels, width, height, cell):
    """Busca «Calidad: +…%» en una ficha española ya visible, en BGRX.
    No lee la pantalla ni identifica el objeto sin la ficha. Ante la duda, False.
    """
    if not 16 <= cell <= 300 or len(pixels) != 4*width*height:
        return
    s = cell/(632/12)
    if width < 142*s or height < 20*s:
        return
    # El trazo horizontal de + es corto y azul, con fondo oscuro a los lados.
    blue = pixels[::4]
    if not isinstance(blue, (bytes, bytearray)):
        blue = bytes(blue)
    mask = blue.translate(bytes([0])*103 + bytes([1])*153)
    needle = b'\x00' + b'\x01'*max(3,round(5.8*s))
    maximum = round(13*s)
    v = max(2,round(3*s))*width
    h = max(2,round(3*s))
    # Trazos interiores y espacios entre letras de C-A-L-I-D-A-D y los dos puntos.
    strokes = ((-104,-1),(-99,-9),(-97,6),(-87,-2),(-85,1),(-75,-2),(-75,3),
               (-65,-2),(-65,4),(-58,-3),(-58,3),(-49,-1),(-40,1),(-38,-2),
               (-30,-2),(-30,3),(-21,-1),(-15,-2),(-15,5))
    spaces = ((-98,0),(-94,-1),(-83,-9),(-79,0),(-70,-2),(-62,0),
              (-53,-1),(-46,5),(-40,5),(-34,-3),(-26,0),(-15,2),(-9,0))
    def word(center, scale):
        good = 0
        for dx,dy in strokes:
            p = center + round(dy*s)*width + round(dx*scale)
            # Aproximar el eje de cada trazo pese al redondeo de la fuente.
            for k in (p, p-1, p+1):
                g = pixels[4*k+1]
                if g >= 65 and abs(g-blue[k]) <= 43 and abs(g-pixels[4*k+2]) <= 32:
                    good += 1
                    break
        if good < 15:
            return
        return sum(pixels[(center+round(dy*s)*width+round(dx*scale))*4+1] < 59
                   for dx,dy in spaces) >= 10
    def percent(center, column):
        # Diagonal de % entre dos aros. El número puede tener una o dos cifras.
        radius = max(1, round(1.7*s))
        hits = 0
        for dx,dy in ((5,-9),(3,-5),(0,0),(-2,3),(-5,6),(-5,-9),(5,6)):
            off = center + round(dy*s)*width + column + round(dx*s)
            if any(blue[k] >= 100 and blue[k]-pixels[4*k+2] >= 24
                   for k in range(off-radius,off+radius+1)):
                hits += 1
        return hits >= 6
    end = 0
    while True:
        start = mask.find(needle, end) + 1
        if not start:
            return
        end = mask.find(b'\x00',start)
        if end < 0:
            return
        if end-start > maximum:
            continue
        p = (start+end-1)//2
        if blue[p] - pixels[p*4+2] < 26:
            continue
        y,x = divmod(p,width)
        if not (110*s <= x < width-40*s and 12*s <= y < height-10*s):
            continue
        if max(blue[p-v-h],blue[p-v+h],blue[p+v-h],blue[p+v+h]) > 104:
            continue
        if not all(max(blue[q-1:q+2]) > 95 for q in (p-v,p+v)):
            continue
        if not any(word(p,s*f) for f in (1,.985,1.015,.97,1.03)):
            continue
        for col in range(round(24*s),round(51*s)+1):
            if x+col+round(8*s) >= width:
                break
            if percent(p,col):
                yield x,y
                break


def selected_item(grid,w,h,cursor):
    """El verde delimita una sola selección. No aporta información de calidad."""
    green=set()
    for i in range(COLS):
        for j in range(ROWS):
            votes=0
            for u in range(1,11):
                x=int((i+u/11)*w/COLS)
                for v in range(1,11):
                    y=int((j+v/11)*h/ROWS)
                    p=4*(y*w+x)
                    b,g,r=grid[p:p+3]
                    votes+=20<=g<=75 and g-max(r,b)>=14
            if votes>=12:
                green.add((i,j))
    if cursor not in green:
        return None
    size=len({i for i,j in green}),len({j for i,j in green})
    if green in TODAS_POSICIONES.get(size,()):
        return frozenset(green)


def tooltip_quality(raw,w,h,cell,center,top,bottom):
    """Ficha única, centrada sobre la selección y adyacente a ella."""
    lines=list(quality_lines(raw,w,h,cell))
    if not lines:
        return False
    x,y=lines[0]
    if any(abs(a-x)>3 or abs(b-y)>3 for a,b in lines):
        return False
    # El signo + está a la derecha del centro de «Calidad +…%».
    if abs(x-center-.63*cell)>.32*cell:
        return False
    if not (.4*cell<top-y<10*cell or 1.2*cell<y-bottom<4*cell):
        return False
    edge=round(top if y<top else bottom)
    # El panel oscuro ha de llegar hasta el objeto sin franjas de escenario.
    bad=0
    for row in range(min(y,edge)+2,max(y,edge)-2,max(1,round(cell/8))):
        cols=[round(center+i*cell/6) for i in range(-20,21)]
        samples=[raw[4*(row*w+i)+1] for i in cols if 0<=i<w]
        if len(samples)<30 or sum(v<64 for v in samples)<.55*len(samples):
            bad+=1
            if bad>=3:
                return False
    return True


def profile_path():
    root=os.environ.get('LOCALAPPDATA') or str(Path.home()/'AppData'/'Local')
    return Path(root)/'MarcClic'/'calibracion.json'


def valid_profile(profile):
    if not isinstance(profile,dict) or profile.get('v')!=2:
        return False
    def ints(seq,n):
        return isinstance(seq,(tuple,list)) and len(seq)==n and all(type(v) is int for v in seq)
    rect=profile.get('box')
    win=profile.get('window')
    size=profile.get('screen')
    sig=profile.get('frame')
    if not (ints(rect,4) and ints(win,4) and ints(size,2) and area_valid(rect)):
        return False
    x,y,r,b=rect
    l,t,right,bottom=win
    m=margin(rect)
    if not (0<=l<=x<r<=right<=size[0] and 0<=t<=y-m<b+m<=bottom<=size[1]):
        return False
    return (isinstance(sig,(tuple,list)) and len(sig)==48
            and all(ints(line,m) and all(0<=a<=255 for a in line) for line in sig))


def save_profile(path,screen,window,box,frame):
    """Escritura atómica. Sin imágenes, inventario, historial ni identificadores."""
    data=dict(v=2,screen=screen,window=window,box=box,frame=frame)
    if not valid_profile(data):
        raise ValueError('Cuadrícula fuera de la ventana.')
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,
                                         delete=False,prefix='calib-',suffix='.tmp') as out:
            tmp=Path(out.name)
            json.dump(data,out,separators=(',',':'))
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return data


def load_profile(path,screen):
    try:
        with path.open('rb') as f:
            raw=f.read(16385)
        if len(raw)>16384:
            return None
        data=json.loads(raw)
        if valid_profile(data) and tuple(data['screen'])==tuple(screen):
            return data
    except (ValueError,TypeError,OSError,RecursionError,OverflowError):
        pass
    return None


def restore_profile(profile,screen,window):
    if (valid_profile(profile) and tuple(profile['screen'])==tuple(screen)
            and tuple(profile['window'])==tuple(window)):
        return tuple(profile['box']),tuple(tuple(v) for v in profile['frame'])
    return None


class Trigger:
    """Una sola activación por pulsación física. Al volver al juego exige soltar."""
    def __init__(self):
        self.locked=True

    def pressed(self,focused,down):
        if not focused:
            self.locked=True
            return False
        run=down and not self.locked
        self.locked=down
        return run


def windows_main():
    from marcador import avisos, ornamentos
    from marcador.ventana import Ventana
    import tkinter as tk
    from tkinter import messagebox
    u = C.WinDLL("user32", use_last_error=True)
    g = C.WinDLL("gdi32", use_last_error=True)
    dwm = C.WinDLL("dwmapi", use_last_error=True)
    try:
        if not u.SetProcessDpiAwarenessContext(C.c_void_p(-4)):
            u.SetProcessDPIAware()
    except AttributeError:
        u.SetProcessDPIAware()

    H = W.HANDLE
    I = C.c_int
    P = C.c_void_p
    def api(lib, name, result, *args):
        f = getattr(lib, name)
        f.argtypes, f.restype = args, result
        return f

    get_dc = api(u, "GetDC", H, H)
    free_dc = api(u, "ReleaseDC", I, H, H)
    memory_dc = api(g, "CreateCompatibleDC", H, H)
    dib = api(g, "CreateDIBSection", H, H, P, W.UINT, C.POINTER(P), H, W.DWORD)
    select = api(g, "SelectObject", H, H, H)
    blit = api(g, "BitBlt", W.BOOL, H, I, I, I, I, H, I, I, W.DWORD)
    flush = api(g, "GdiFlush", W.BOOL)
    free_obj = api(g, "DeleteObject", W.BOOL, H)
    delete_dc = api(g, "DeleteDC", W.BOOL, H)
    foreground = api(u, "GetForegroundWindow", H)
    pointer = api(u, "GetCursorPos", W.BOOL, C.POINTER(W.POINT))
    ancestor = api(u, "GetAncestor", H, H, W.UINT)
    get_style = api(u, "GetWindowLongW", W.LONG, H, I)
    set_style = api(u, "SetWindowLongW", W.LONG, H, I, W.LONG)
    register = api(u, "RegisterHotKey", W.BOOL, H, I, W.UINT, W.UINT)
    unregister = api(u, "UnregisterHotKey", W.BOOL, H, I)
    receive = api(u, "GetMessageW", I, P, H, W.UINT, W.UINT)
    post = api(u, "PostThreadMessageW", W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)

    key_state = api(u, "GetAsyncKeyState", C.c_short, I)

    find_window=api(u,"FindWindowW",H,W.LPCWSTR,W.LPCWSTR)
    still_exists=api(u,"IsWindow",W.BOOL,H)
    get_title=api(u,"GetWindowTextW",I,H,W.LPWSTR,I)
    get_client=api(u,"GetClientRect",W.BOOL,H,C.POINTER(W.RECT))
    to_screen=api(u,"ClientToScreen",W.BOOL,H,C.POINTER(W.POINT))

    def is_game(hwnd):
        if not hwnd:
            return False
        title=C.create_unicode_buffer(256)
        get_title(hwnd,title,len(title))
        return title.value.strip().casefold() in ("path of exile", "path of exile 2")

    def game_rect(hwnd=None):
        hwnd=owner if hwnd is None else hwnd
        rect,pt=W.RECT(),W.POINT()
        if (not hwnd or foreground()!=hwnd or not is_game(hwnd)
            or not get_client(hwnd,C.byref(rect)) or not to_screen(hwnd,C.byref(pt))):
            raise ValueError("Vuelve a la ventana de Path of Exile.")
        return max(0,pt.x),max(0,pt.y),min(sw,pt.x+rect.right),min(sh,pt.y+rect.bottom)

    def capture_once(region):
        x,y,r,b=region
        left,top,right,bottom=game_rect()
        if not (left<=x<r<=right and top<=y<b<=bottom):
            raise ValueError("Usa el juego sin bordes en el monitor principal.")
        w,h=r-x,b-y
        screen = get_dc(None)
        if not screen:
            raise OSError("Windows no pudo acceder a la pantalla.")
        mem = bitmap = old = None
        try:
            mem = memory_dc(screen)
            if not mem:
                raise OSError("Windows no pudo preparar la lectura.")
            info = (W.DWORD*11)()
            info[0], info[1], info[2] = 40, w, (-h) & 0xffffffff
            info[3] = 1 | (32 << 16)
            ptr = P()
            bitmap = dib(screen, C.byref(info), 0, C.byref(ptr), None, 0)
            if not bitmap or not ptr.value:
                raise OSError("No se pudo preparar el recorte.")
            old = select(mem, bitmap)
            if not old or foreground()!=owner or not blit(mem, 0, 0, w, h, screen, x, y, 0x00CC0020):
                raise OSError("No se pudo leer el recorte. Prueba en ventana sin bordes.")
            flush()
            if foreground()!=owner:
                raise OSError("Lectura cancelada al cambiar de ventana.")
            buf = (C.c_ubyte*(w*h*4)).from_address(ptr.value)
            return bytes(buf)
        finally:
            if old:
                select(mem, old)
            if bitmap:
                free_obj(bitmap)
            if mem:
                delete_dc(mem)
            free_dc(None, screen)

    def recorte_con_nombre(region,point):
        """Si la mochila se cerró con el ratón, aprovechar la misma lectura."""
        if not point:
            return region,None
        x,y=point
        l,t,r,b=game_rect()
        hw,hh=label_margins((box[2]-box[0])/COLS)
        small=max(l,x-hw),max(t,y-hh),min(r,x+hw+1),min(b,y+hh+1)
        ext=tuple(op(u,v) for u,v,op in zip(region,small,(min,min,max,max)))
        return ext,small

    def leer_si_cerrado(point,small,region,raw):
        if point and foreground()==owner:
            hide()
            read_click(shot=(point,box,small,region,raw))

    def read_grid(box,frame,details=False,point=None,target=None):
        x,y,r,b=box
        if not area_valid(box):
            raise ValueError("Repite la calibración.")
        m=margin(box)
        region=equipo.zona_lectura(box,game_rect(),m) if details else (x,y-m,r,b+m)
        region,small=recorte_con_nombre(region,point)
        raw=capture_once(region)
        sample=(estado_panel(raw,region,box,frame,target) if details else
                capture_state(raw,r-x,b-y,m,frame))
        if sample is None and point is not None and foreground()==owner:
            # La mochila pudo cerrarse sin I. Comprobar el nombre en el
            # mismo recorte, sin otro acceso a pantalla por esa pulsación.
            leer_si_cerrado(point,small,region,raw)
        return sample

    def recheck(near):
        # Una sola lectura a petición expresa. Comparar primero la geometría
        # de las casillas, incluso si se ha guardado un marco desplazado.
        region=calibration_region(near,game_rect())
        a,c,right,bottom=region
        raw=capture_once(region)
        local=tuple(v-d for v,d in zip(near,(a,c,a,c)))
        corrected=locate_grid(raw,right-a,bottom-c,local)
        if corrected:
            target=tuple(v+d for v,d in zip(corrected,(a,c,a,c)))
            data=unpack_grid(raw,region,target)
            x,y,r,b=target
            return target,capture_state(data,r-x,b-y,margin(target),details=True)
        x,y,r,b=near
        data=unpack_grid(raw,region,near)
        return near,capture_state(data,r-x,b-y,margin(near),frame,True)

    def read_hover(px,py,point=None):
        x,y,r,b=box
        l,t,right,bottom=game_rect()
        cell=(r-x)/COLS
        region=(max(l,x-round(5*cell)),max(t,y-round(11*cell)),
                min(right,r+round(5*cell)),min(bottom,b+round(5*cell)))
        region,small=recorte_con_nombre(region,point)
        raw=capture_once(region)
        cursor=((px-x)*COLS//(r-x),(py-y)*ROWS//(b-y))
        sample=estado_panel(raw,region,box,frame,cursor)
        if not sample:
            leer_si_cerrado(point,small,region,raw)
            return None,None
        slot=equipo.en_hueco(box,(px,py))
        if slot and sample[6].get(slot):
            a,c,R,B=region
            i,j,d,f=equipo.HUECOS[slot].caja(box)
            calidad=tooltip_quality(raw,R-a,B-c,cell,(i+d)/2-a,j-c,f-c)
            return sample,(slot,'oro' if calidad else None)
        item=sample[5]
        if not item or not item<=sample[1]:
            return sample,None
        a,c,R,B=region
        center=x-a+(min(i for i,j in item)+max(i for i,j in item)+1)*cell/2
        top=y-c+min(j for i,j in item)*(b-y)/ROWS
        end=y-c+(1+max(j for i,j in item))*(b-y)/ROWS
        quality=tooltip_quality(raw,R-a,B-c,cell,center,top,end)
        socket=has_socket(item,sample[3])
        if quality or socket:
            kind='rosa' if quality and socket else 'azul' if socket else 'oro'
            return sample,(item,kind)
        # El verde por sí solo sirve para corregir los límites, nunca para
        # conceder automáticamente la propiedad.
        return sample,(item,None)

    touched=None
    waiting_release=False
    press_at=None
    lifted=False
    inventario=Inventario()
    ruta=mano.Ruta()
    # Proyecciones de las marcas para el dibujo y la compatibilidad con
    # la conciliación por lotes. La identidad vive en el tablero completo.
    categories={}
    icons={}
    transfers={}
    projected={}
    grip=gripped_area=None
    desde_equipo=hacia_equipo=None

    # Una segunda lectura solo se hará por otra pulsación del usuario.
    # No conservar imágenes de la mochila. Los plazos se comprueban al leer.
    late_batch=uncertain_batch=None
    in_transit={}
    resume_view=None

    def clear_items():
        nonlocal late_batch,uncertain_batch,resume_view,desde_equipo,hacia_equipo
        desde_equipo=hacia_equipo=None
        forget_input()
        mapa_suelo.reiniciar()
        inventario.reiniciar()
        ruta.borrar()
        marks.clear()
        categories.clear()
        icons.clear()
        transfers.clear()
        projected.clear()
        in_transit.clear()
        late_batch=uncertain_batch=resume_view=None

    def publicar(now):
        nonlocal before,desde_equipo,hacia_equipo
        inventario.en_revision=False
        hacia_equipo=None
        if desde_equipo not in inventario.por_colocar:
            desde_equipo=None
        inventario.hueco_en_mano=desde_equipo
        transfers.clear()
        projected.clear()
        categories.clear()
        icons.clear()
        for p in inventario.piezas.values():
            if p.marca:
                categories[p.zona]=p.tipo
                icons[p.zona]=p.firma
        marks[:]=list(categories)
        before=now
        guardar_mapa()

    def reconcile(now,features,readings,rescue=None,moving=False,
                  rescue_kind='oro',sockets=frozenset(),batch_start=None,
                  edges=None,selection=None,vistas=None,target=None,directa=None):
        nonlocal before,desde_equipo,hacia_equipo
        if before is None and restoring and not readings:
            recuperadas=archivo.recuperar(inventario,now,features,vistas or {})
            if recuperadas:
                before=inventario.ocupadas
        if not readings and not rescue and not in_transit and not ruta.original:
            ruta.retorno(inventario,now,features,vistas or {},inventario.tapadas)
            ruta.reconstruir(inventario,now,features,vistas,inventario.tapadas)
        if ruta.original or inventario.cursor:
            if (not readings and ruta.verificar(inventario,now,features,vistas,sockets,
                                                 inventario.tapadas)):
                inventario.enlaces=edges or {}
                publicar(now)
                return {},{}
            if (not readings and not rescue and
                    ruta.incompleta(inventario,now,features,vistas or {},inventario.tapadas)):
                ruta.pendiente=True
                inventario.ocultas.update(ruta.tocadas)
                inventario.ultimo='Intercambio pendiente · aparta el cursor y pulsa Ctrl + F8'
                return {},{}
            ruta.borrar()
            if (inventario.cursor and not readings and
                    ruta.verificar(inventario,now,features,vistas,sockets,inventario.tapadas)):
                inventario.enlaces=edges or {}
                publicar(now)
                return {},{}
            if readings or now!=inventario.ocupadas:
                # Ningún botín o gesto posterior hereda una pieza incierta.
                inventario.cursor=None
        # Una selección verde parcial no puede recortar una pieza conocida
        # que permanece en el mismo sitio con su dibujo completo.
        if selection and not readings and not transfers:
            limite=next((r for r,p in inventario.zonas.items() if selection<r<=now
                         and not p.estimada and distancia(p,item_signature(features,r))<=.17),None)
            if limite:
                selection=limite
                if rescue:
                    rescue=limite
        ampliadas=(reparar_contorno(inventario,now,edges or {},sockets)
                   if not readings and not transfers and not rescue and not selection else set())
        # Si las etiquetas ya explican la entrada completa, un cambio
        # aparente de equipo no puede quedarse con esas mismas casillas.
        botin=set()
        if readings and before is not None and before<=now and not transfers:
            lote=resolve_batch(before,now,readings,uniform=True,boundary=selection)
            if lote and set().union(*lote)==now-before:
                botin=now-before
        plan=equipo.Transferencias(inventario,vistas,now,features,transfers,target,
                    desde_equipo,hacia_equipo,lote=bool(readings),reinicio=inventario.en_revision,
                    completas=ampliadas,botin=botin)
        previous,patterns=inventario.previas(transfers)
        previous.update(categories)
        patterns.update(icons)
        descartadas=set(plan.salidas)|plan.sustituciones
        for r in ampliadas:
            descartadas.update(q for q in inventario.zonas if q<r)
        for r in descartadas:
            previous.pop(r,None)
            patterns.pop(r,None)
            in_transit.pop(r,None)
        variantes={r:p.muestras for r,p in inventario.zonas.items() if p.muestras}
        # Reservar las entradas del equipo para que nunca consuman una
        # etiqueta del suelo ni hereden otra estrella por semejanza.
        omitidas=set().union(*plan.entradas)
        traslados={r:t for r,t in transfers.items() if r not in descartadas}
        ubicaciones={}
        mapa_suelo.preparar(readings)
        kinds,signatures,moved,found=track_items(
            before,now-omitidas,previous,patterns,features,readings,
            rescue if rescue not in plan.entradas else None,transfers=traslados,
            moving=moving,rescue_kind=rescue_kind,sockets=sockets,batch_start=batch_start,
            projections=projected,selection=selection,variantes=variantes,
            ubicaciones=ubicaciones,enlaces=edges)
        automaticas={r for r,k in kinds.items() if k=='azul' and r!=rescue and
                     r not in previous and r not in moved.values() and r not in found
                     and has_socket(r,sockets)}
        for r in ampliadas:
            if r.isdisjoint(omitidas) and all(q<=r or r.isdisjoint(q) for q in kinds):
                for q in list(kinds):
                    if q<r:
                        kinds.pop(q)
                        signatures.pop(q,None)
                kinds[r]='azul'
                automaticas.add(r)
                signatures[r]=item_signature(features,r)
        for r,p in plan.entradas.items():
            tipo=equipo.con_engarce(p.tipo,has_socket(r,sockets) or
                        (r==rescue and rescue_kind in ('azul','rosa')))
            if r==rescue and rescue_kind in QUALITY:
                tipo='rosa' if tipo in ('rosa','azul') else 'oro'
            if r==rescue and rescue_kind=='manual' and tipo not in STARRED:
                tipo='manual'
            kinds[r]=tipo
            signatures[r]=p.firma or item_signature(features,r)
        # La primera apertura no tiene etiquetas anteriores. Un engarce
        # visible con límites respaldados por el dibujo es una prueba propia.
        if sockets and (not moving or moving in ('other','gear','direct')) and not moved and not transfers:
            nuevas=now if before is None else now-before
            for region in engarces_claros(nuevas,edges or {},sockets):
                if region.isdisjoint(set().union(*kinds)) and (not selection or
                         region==selection or selection.isdisjoint(region)):
                    kinds[region]='azul'
                    automaticas.add(region)
                    signatures[region]=item_signature(features,region)
        # Si una ficha o una imagen de transición oculta el dibujo, no
        # convertir la siguiente pieza en su sustituta. Las piezas ajenas
        # al gesto solo pueden reaparecer en su posición original.
        used=set().union(*kinds)
        added=now-before if before is not None else set()
        proposals={}
        for src,(kind,sig,aim) in list(in_transit.items()):
            if src in moved or (src in kinds and src not in automaticas):
                in_transit.pop(src)
                continue
            if readings:
                # El botín nuevo no puede resolver el traslado de una
                # estrella previa, ni cancelar una reserva ajena al lote.
                if aim in added or src & added:
                    in_transit.pop(src)
                continue
            # Una ficha puede confirmar la estrella y la identidad pendiente
            # en la misma lectura. Una pieza estimada también puede moverse
            # otra vez antes de que su dibujo quede despejado.
            candidatos={r for r in TODAS_POSICIONES[item_size(src)] if r<=now and r.isdisjoint(used)
                        and ((aim in r or r & added) if aim is not None else r==src)}
            # Un engarce puede delimitar la pieza en la misma lectura que
            # confirma el traslado. Comparar su firma antes de crear otro ID.
            candidatos.update(r for r in automaticas
                        if FORMA[r]==item_size(src) and (aim in r if aim is not None else r==src))
            if (rescue and rescue in TODAS_POSICIONES[item_size(src)]
                    and rescue not in plan.entradas and (aim in rescue if aim is not None else rescue==src)
                    and (rescue not in inventario.zonas or inventario.zonas[rescue].estimada)):
                candidatos.add(rescue)
            for anterior,dest in moved.items():
                vieja=inventario.zonas.get(anterior)
                if (vieja and vieja.estimada and aim in anterior and vieja.forma==item_size(src)
                        and dest not in plan.entradas and kinds.get(dest)=='?'):
                    candidatos.add(dest)
            reservada=inventario.reserva.get(src)
            # Si antes solo vimos el fondo o una ficha, el siguiente gesto
            # puede trasladar de nuevo la pieza antes de despejar el dibujo.
            if reservada:
                for parcial,p in inventario.pendientes.items():
                    if p.numero!=reservada.numero:
                        continue
                    nuevo=transfers.get(parcial)
                    if nuevo is None:
                        if parcial<=now and parcial.isdisjoint(used):
                            candidatos.add(parcial)
                        continue
                    if not (0<=nuevo[0]<COLS and 0<=nuevo[1]<ROWS):
                        in_transit.pop(src,None)
                        candidatos.clear()
                        break
                    if parcial not in moved and not parcial<=now:
                        in_transit[src]=(kind,sig,nuevo)
                        candidatos.update(q for q in TODAS_POSICIONES[reservada.forma]
                                          if nuevo in q and q<=now and q.isdisjoint(used))
            dst=locate_item(sig,features,candidatos,reservada.muestras if reservada else (),
                            in_transit[src][2] if src in in_transit else None)
            if dst:
                proposals[src]=dst
        for src,dst in proposals.items():
            if any(not dst.isdisjoint(q) for other,q in proposals.items() if src!=other):
                continue
            kind,sig,_=in_transit.pop(src)
            for anterior in [a for a,r in moved.items() if r==dst]:
                moved.pop(anterior)
            if dst==rescue:
                quality=kind in QUALITY or rescue_kind in QUALITY
                socket=kind in ('rosa','azul') or rescue_kind in ('rosa','azul')
                kind='rosa' if quality and socket else 'oro' if quality else 'azul' if socket else kind
            elif dst in automaticas:
                kind=equipo.con_engarce(kind,True)
            kinds[dst]=kind
            signatures[dst]=sig
            moved[src]=dst
        for src,kind in previous.items():
            if (src in moved or src in kinds or src in descartadas or not patterns.get(src) or readings
                    or (rescue and not rescue.isdisjoint(src))):
                continue
            pieza_previa=inventario.zonas.get(src)
            if ((src not in categories and src not in transfers) or
                    (pieza_previa and pieza_previa.numero<1)):
                continue
            aim=transfers.get(src)
            if aim is not None:
                if not (0<=aim[0]<COLS and 0<=aim[1]<ROWS):
                    continue
            elif not (moving or rescue) or not (src & now or transfers):
                continue
            in_transit[src]=(kind,patterns[src],aim)
        proyectadas=inventario.candidatos_pendientes(in_transit,now,added,
                    set().union(*kinds,*found),projected) if in_transit else {}
        inventario.actualizar(now,features,kinds,signatures,moved,readings,found,
                    seleccion=selection or rescue,prueba=rescue_kind if rescue else None,
                    enlaces=edges,centros=sockets,espera=in_transit,entradas=plan.entradas,
                    salidas=descartadas,directa=directa,pendientes=proyectadas)
        plan.aplicar(inventario)
        mapa_suelo.conciliar(readings,found,ubicaciones,inventario.zonas)
        publicar(now)
        return moved,found


    def capture_label(point,calibrated,include_grid=False):
        """Una sola lectura en el instante de pulsar. No interviene Tk."""
        px,py=point
        l,t,r,b=game_rect()
        if not (l<=px<r and t<=py<b):
            return None
        x,y,X,Y=calibrated
        cell=(X-x)/COLS
        hw,hh=label_margins(cell)
        a,c=max(l,px-hw),max(t,py-hh)
        right,bottom=min(r,px+hw+1),min(b,py+hh+1)
        small=a,c,right,bottom
        region=small
        if include_grid or x<=px<X and y<=py<Y:
            m=margin(calibrated)
            region=min(a,x),min(c,y-m),max(right,X),max(bottom,Y+m)
        return point,calibrated,small,region,capture_once(region)

    GESTO=object()

    def read_label(near=False,shot=None,instante=None):
        nonlocal touched,lifted,desde_equipo
        if shot is None:
            shot=capture_label(pos(),box)
        if not shot:
            return None
        (px,py),calibrated,small,region,full=shot
        if calibrated!=box:
            return None
        x,y,X,Y=box
        a,c,right,bottom=small
        inside=x<=px<X and y<=py<Y
        raw=full
        if inside or region!=small:
            m=margin(box)
            grid=unpack_grid(full,region,box)
            signature,pixels=extract_regions(grid,X-x,Y-y,m)
            if matches(frame,signature) or grid_present(grid,X-x,Y-y,m):
                entrega=bool(inventario.cursor or inventario.hueco_en_mano or desde_equipo or ruta.mano)
                if not near and (touched or entrega) and not inside:
                    now=occupied(pixels,X-x,Y-y)
                    if (entrega and not clicks and inventario.ocupadas<=now and
                            all(sombra_de_pieza(pixels,X-x,Y-y,q) for q in now-inventario.ocupadas)):
                        # Clic manual fuera de ambos paneles con el hueco
                        # aún libre. No retener esa pieza en el siguiente gesto.
                        k=inventario.hueco_en_mano
                        if k and k not in inventario.temporales:
                            inventario.por_colocar.pop(k,None)
                            desde_equipo=inventario.hueco_en_mano=None
                        inventario.cursor=None
                        ruta.borrar()
                        inventario.ultimo='Mano libre · entrega fuera de la mochila'
                        guardar_mapa()
                    if touched and not clicks and not touched<=now:
                        reconcile(now,grid_features(pixels,X-x,Y-y),[],
                                  edges=puentes(pixels,X-x,Y-y,now))
                    touched=None
                    lifted=False
                    paint()
                    return GESTO
                if inside:
                    return None if near else GESTO
            elif not near:
                touched=None
                lifted=False
            left,top,R,_=region
            stride=R-left
            raw=b''.join(full[4*(j*stride+a-left):4*(j*stride+right-left)]
                         for j in range(c-top,bottom-top))
        datos=raw,right-a,bottom-c,px-a,py-c,(X-x)/COLS
        directo=classify(*datos,near=near)
        return mapa_suelo.analizar(*datos,directo,PALETTE,decode_color,side_kind,label_body,
                    cerca=near,ocr=bool(desarrollar.get()),instante=instante,leer_objetivo=True)

    # El productor del ratón no toca widgets ni modifica el lote. El hilo de
    # Tk consume los recortes en orden, aunque tarde en dibujar los avisos.
    mouse_queue=queue.Queue(maxsize=16)
    mouse_epoch=object()
    mouse_drop=mouse_release=None
    mouse_worker=None

    def forget_input():
        nonlocal mouse_epoch
        mouse_epoch=object()
        while True:
            try:
                mouse_queue.get_nowait()
            except queue.Empty:
                break

    def sample_button():
        nonlocal mouse_release,mouse_drop
        token,hwnd,area=mouse_epoch,owner,box
        active=bool(working and watch_mouse and hwnd and area
                    and foreground()==hwnd)
        if not active:
            clicked.pressed(False,False)
            mouse_release=None
            return False
        down=key_state(1)<0
        edge=clicked.pressed(True,down)
        try:
            if edge:
                point=pos()
                instante=time.monotonic()
                mouse_release=None
                if before is None:
                    # Avisar una vez. No leer el mundo sin la referencia.
                    event='base',None
                elif shown and ((area[0]<=point[0]<area[2] and area[1]<=point[1]<area[3])
                              or equipo.en_hueco(area,point)):
                    # El equipo usa la misma lectura que la mochila al
                    # terminar el gesto. Conservar Ctrl aunque ya se soltó.
                    mouse_release=token
                    event='down',(point,key_state(0x11)<0)
                else:
                    if overflow:
                        return True
                    incluir=bool(touched or inventario.cursor or inventario.hueco_en_mano
                                 or desde_equipo or ruta.mano)
                    shot=capture_label(point,area,incluir)
                    if shot is None:
                        return True
                    event='label',(shot,instante)
            elif not down and mouse_release is token:
                mouse_release=None
                event='up',pos()
            else:
                return True
        except (OSError,ValueError) as err:
            event='error',str(err)
        if token is mouse_epoch and hwnd==owner and hwnd==foreground() and working:
            try:
                mouse_queue.put_nowait((token,event))
            except queue.Full:
                mouse_drop=token
        return True

    def watch_clicks():
        while working:
            # Solo el estado del botón. En reposo no se lee ningún píxel.
            try:
                active=sample_button()
            except OSError:
                clicked.pressed(False,False)
                active=False
            time.sleep(.0015 if active else .025)

    def consume_mouse():
        nonlocal mouse_drop,overflow,touched
        if mouse_drop is mouse_epoch:
            mouse_drop=None
            forget_input()
            cancel_pending()
            overflow=True
            clicks.clear()
            mapa_suelo.cancelar()
            notice("Lecturas pendientes desbordadas. Abre la mochila para revisar.")
            return
        for _ in range(16):
            try:
                token,(kind,data)=mouse_queue.get_nowait()
            except queue.Empty:
                return
            if token is not mouse_epoch or not owner or foreground()!=owner or not working:
                continue
            if kind=='base':
                if before is None and not inventario.lector.get('avisado'):
                    inventario.lector['avisado']=True
                    aviso_lector('Clic sin referencia',clic=True)
                    notice('Falta la lectura inicial. Abre la mochila y pulsa Ctrl + F8 con el cursor fuera.')
            elif kind=='down':
                start_move(*data)
            elif kind=='up':
                finish_move(data)
            elif kind=='label':
                if touched and pending is not None:
                    previous=touched
                    cancel_pending()
                    touched=previous
                read_click(shot=data[0],instante=data[1])
            elif kind=='error':
                aviso_lector('Error de lectura')
                notice(data)


    root = tk.Tk()
    root.title("Marcador 3.5   |   Inventario y botín")
    root.configure(bg=ornamentos.TINTA)
    root.resizable(False,False)
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    # En portátiles con escala de pantalla alta, mantener los controles a la vista.
    root.tk.call("tk","scaling",min(float(root.tk.call("tk","scaling")),max(0.90,(sh-70)/675)))
    events = queue.Queue()
    working = False
    worker = None
    marks = []
    clicks = []
    mapa_suelo=suelo.Mapa()
    ver_suelo=False
    clicked = Trigger()
    watch_mouse = False
    overflow = False
    check_next = False
    first = box = owner = before = frame = None
    last_window = None
    calibration_file = profile_path()
    archivo=memoria.Archivo(calibration_file.with_name('inventario.json'))
    prefs=archivo.datos['preferencias']
    saved = load_profile(calibration_file,(sw,sh))
    restoring = False
    trigger = Trigger()
    esc,espacio=Trigger(),Trigger()
    pending = None
    watch_key = None
    delivery = 0
    shown = False
    timer = None
    layer = canvas = None

    desarrollar=tk.BooleanVar(root,value=prefs['visor'])
    inspector=visor.Inspector(tk,root,inventario)
    inspector_suelo=visor_suelo.Inspector(tk,root,mapa_suelo)
    no_disponibles=set()

    def guardar_mapa(solo_opciones=False,borrar=False):
        ajustes=dict(tecla=choice.get(),raton=bool(mouse_choice.get()),visor=bool(desarrollar.get()))
        mapa=None if solo_opciones or transfers or touched or in_transit else inventario
        if not archivo.guardar(ajustes,mapa,borrar=borrar):
            status.set(archivo.aviso)
            return False
        return True

    def reiniciar_mapa():
        nonlocal before,restoring,overflow
        if not messagebox.askyesno('Reiniciar mapa',
              '¿Borrar la memoria del equipo, la mochila y sus estrellas?\nLa calibración se conserva.',
              parent=root):
            return
        if not guardar_mapa(borrar=True):
            return
        cancel_pending()
        clear_items()
        clicks.clear()
        before=None
        overflow=False
        restoring=True
        hide()
        status.set('Memoria reiniciada. Abre la mochila y pulsa Ctrl + F8.')

    mouse_choice=tk.BooleanVar(root,value=prefs['raton'])
    choice=tk.StringVar(root,value=prefs['tecla'])
    status = tk.StringVar(value=archivo.aviso or ("Mapa guardado · se comprobará al abrir la mochila."
                          if archivo.datos['piezas'] else "Activa la herramienta y vuelve a tu personaje."))
    arte=ornamentos.Arte(tk,root)
    inspector.arte=inspector_suelo.arte=arte
    aviso_visible=False

    def setup_overlay():
        nonlocal layer, canvas
        layer=tk.Toplevel(root)
        layer.withdraw()
        layer.overrideredirect(True)
        layer.configure(bg=TRANSPARENT)
        layer.geometry(f"{sw}x{sh}+0+0")
        layer.attributes("-transparentcolor",TRANSPARENT,"-topmost",True)
        canvas=tk.Canvas(layer,width=sw,height=sh,highlightthickness=0,bd=0,bg=TRANSPARENT)
        canvas.arte=arte
        canvas.pack(fill="both",expand=True)
        layer.deiconify()
        layer.update_idletasks()
        hwnd=ancestor(layer.winfo_id(),2)
        flags=0x80000|0x20|0x08000000|0x80  # layered, click-through, no activate, tool window
        if not hwnd:
            raise OSError("No se pudo preparar la capa de marcas.")
        set_style(hwnd,-20,get_style(hwnd,-20)|flags)
        if get_style(hwnd,-20)&flags != flags:
            raise OSError("Windows no permitió el paso de clics. La capa se ha cerrado.")

    def alternar_panel():
        if working and owner and foreground()==owner and box:
            if shown:
                paint()
            else:
                notice("Modo desarrollador activo · abre la mochila." if desarrollar.get()
                       else "Modo desarrollador oculto.")
        elif working:
            status.set("Vuelve a PoE 2 para ver el cambio en la mochila.")

    def aviso_lector(texto=None,clic=False):
        d=inventario.lector
        if clic:
            d['clics']=d.get('clics',0)+1
        if texto is not None:
            d['ultimo']=texto
        if before is not None:
            d.pop('avisado',None)
        d.update(modo='Ratón' if watch_mouse else 'Teclado',
                 estado=('Pausado' if not working else
                         'Sin calibrar' if not box else
                         'Falta referencia' if before is None else
                         'Revisa con F8' if overflow else 'Listo'),
                 pendientes=len(clicks))

    def refrescar_suelo():
        if canvas and box and shown and ver_suelo and desarrollar.get() and foreground()==owner:
            lugar=visor.encajar(box,sw,sh)
            if lugar:
                ornamentos.limpiar(canvas,'suelo')
                visor_suelo.dibujar(canvas,mapa_suelo,*lugar,atajo=1 not in no_disponibles)
                canvas.tag_raise('aviso')

    def paint():
        nonlocal aviso_visible
        aviso_visible=False
        aviso_lector()
        inventario.mostrar_gesto(touched if lifted else None,transfers)
        inspector.refrescar()
        inspector_suelo.refrescar()
        if not canvas:
            return
        ornamentos.limpiar(canvas)
        if not box or not shown or foreground()!=owner:
            return
        x,y,r,b=box
        cw,ch=(r-x)/COLS,(b-y)/ROWS
        if desarrollar.get():
            lugar=visor.encajar(box,sw,sh)
            if lugar:
                if ver_suelo:
                    refrescar_suelo()
                else:
                    visor.dibujar(canvas,inventario,*lugar,atajo=2 not in no_disponibles)
        for region in marks:
            p=inventario.zonas.get(region)
            if (not p or not p.marca or not region<=inventario.ocupadas
                    or p.numero in inventario.ocultas
                    or any(inventario.mapa[j][i]!=p.numero for i,j in region)
                    or region in transfers or (lifted and region==touched)):
                continue
            col,row=min(region)
            w,h=item_size(region)
            left,top=x+col*cw,y+row*ch
            right,bottom=left+w*cw,top+h*ch
            arte.pieza(canvas,(left,top,right,bottom),min(cw,ch),ui.tema.marco,oro=GOLD)

    def expire_notice():
        nonlocal timer,aviso_visible
        timer=None
        aviso_visible=False
        if canvas:
            ornamentos.limpiar(canvas,"aviso")

    def dibujar_botin():
        # La cola y los nombres pertenecen al lector. La vista solo consulta
        # lo que ya ha reconocido la 3.4, sin capturas ni peticiones de OCR.
        if not (aviso_visible and clicks and canvas and box and foreground()==owner):
            return
        ornamentos.limpiar(canvas,"aviso")
        datos=avisos.resumir(clicks,mapa_suelo.cola,LABELS)
        escala=min(1.7,max(.82,(box[2]-box[0])/(COLS*52)))
        avisos.dibujar(canvas,arte,datos,ui.tema,sw,sh,escala)

    def notice(msg, preview=False):
        nonlocal timer
        status.set(msg)
        paint()
        if timer is not None:
            root.after_cancel(timer)
            timer=None
        if canvas is None or (ui.inmersivo and box and not preview):
            return
        if preview and box:
            x,y,r,b=box
            for i in range(COLS+1):
                xx=x+(r-x)*i/COLS
                canvas.create_line(xx,y,xx,b,fill=TEAL,tags="aviso")
            for i in range(ROWS+1):
                yy=y+(b-y)*i/ROWS
                canvas.create_line(x,yy,r,yy,fill=TEAL,tags="aviso")
        cx=sw//2 if not box else max(225,min(sw-225,(box[0]+box[2])//2))
        cy=60 if not box else max(46,box[1]-45)
        avisos.mensaje(canvas,arte,msg,cx,cy,sw)
        timer=root.after(2600,expire_notice)

    def pos():
        p=W.POINT()
        if not pointer(C.byref(p)) or not(0<=p.x<sw and 0<=p.y<sh):
            raise ValueError("Usa el monitor principal.")
        return p.x,p.y

    def cancel_pending():
        nonlocal pending,delivery,touched,waiting_release,lifted
        touched=None
        waiting_release=lifted=False
        delivery+=1
        if pending is not None:
            root.after_cancel(pending)
            pending=None

    def hide():
        nonlocal shown
        shown=False
        paint()

    def try_restore(hwnd):
        nonlocal owner,box,first,frame,before,restoring,overflow
        if not saved or not hwnd or hwnd==owner:
            return
        if hwnd not in (find_window(None,"Path of Exile 2"),find_window(None,"Path of Exile")):
            return
        data=restore_profile(saved,(u.GetSystemMetrics(0),u.GetSystemMetrics(1)),game_rect(hwnd))
        if not data:
            notice("La ventana ha cambiado. Calibra de nuevo con Ctrl + F5 y Ctrl + F6.")
            return
        cancel_pending()
        hide()
        owner=hwnd
        box,frame=data
        first=box[:2]
        before=None
        clear_items()
        clicks.clear()
        overflow=False
        restoring=True
        trigger.locked=clicked.locked=True
        keyname=choice.get()
        hint="Abre la mochila y pulsa Ctrl + F8." if keyname=="Manual" else f"Abre la mochila con {keyname} antes de recoger."
        notice("Calibración recuperada. "+hint)

    def read_click(manual=False,probe=False,shot=None,instante=None):
        nonlocal overflow,timer,check_next,late_batch,uncertain_batch,aviso_visible
        if not (working and box and owner and foreground()==owner):
            return
        if before is None:
            if manual or probe:
                aviso_lector('Falta la lectura inicial')
                notice("Abre la mochila y pulsa Ctrl + F8 con el cursor fuera.")
            return
        if overflow:
            if manual or probe:
                notice("Abre la mochila y pulsa Ctrl + F8 para empezar otro lote.")
            return
        test=check_next
        code=read_label(near=manual or probe,shot=shot,instante=instante)
        if foreground()!=owner or code is GESTO:
            return
        check_next=probe
        if probe:
            mapa_suelo.registrar(code,prueba=True)
            aviso_lector('Prueba · '+(label_desc(code) if code else 'Sin etiqueta'))
            if code and code[2]=='?':
                notice("Sin confirmar. Prueba de nuevo sobre el nombre despejado.")
            elif code:
                w,h,kind=code
                notice(f"Prueba correcta · {label_desc(code)}. Haz clic sobre el nombre.")
            else:
                notice("Prueba a 5 píxeles por debajo del recuadro pequeño, sin la ficha encima.")
            return
        if not code:
            mapa_suelo.registrar(None)
            refrescar_suelo()
            aviso_lector('Clic sin borde legible' if not manual else 'Sin etiqueta',clic=not manual)
            if touched and not manual:
                return
            if manual:
                notice("Prueba justo debajo del recuadro pequeño. Comprueba Marc-Orden.filter.")
            elif test:
                notice("Clic recibido, sin borde legible. Prueba Ctrl + F7 sobre el nombre antes del clic.")
            return
        if len(clicks)>=100:
            overflow=True
            clicks.clear()
            mapa_suelo.cancelar()
            notice("Demasiadas etiquetas. Abre la mochila para reiniciar este lote.")
            return
        late_batch=uncertain_batch=None
        clicks.append(code)
        mapa_suelo.registrar(code)
        refrescar_suelo()
        aviso_lector(label_desc(code),clic=not manual)
        # Cada lectura tiene su número. Mantener las últimas cuatro a la
        # vista aunque la siguiente llegue antes del repintado de Windows.
        recent=clicks[-4:]
        msg="\n".join(f"{i:02d} · {'★ ' if item[2] in STARRED else ''}{label_desc(item)}"
                      for i,item in enumerate(recent,len(clicks)-len(recent)+1))
        msg=f"Lecturas pendientes · {len(clicks)}\n"+msg
        status.set(msg)
        if timer is not None:
            root.after_cancel(timer)
            timer=None
        aviso_visible=ui.tema.ver_aviso(desarrollar.get())
        if aviso_visible:
            dibujar_botin()
            timer=root.after(ui.tema.duracion,expire_notice)
        else:
            ornamentos.limpiar(canvas,"aviso")

    def compare(reset=False,quiet=False,moving=False,target=None,manual=False):
        nonlocal lifted,late_batch,uncertain_batch,gripped_area
        nonlocal before,shown,overflow,restoring,box,first,frame,saved,check_next,touched
        if owner is None or foreground()!=owner or box is None or frame is None:
            return
        # Retirar la tinta para medir sin publicar una falsa ocultación.
        # Si se pierde el foco durante F8 se podrá restaurar la última vista.
        ornamentos.limpiar(canvas)
        root.update_idletasks()
        dwm.DwmFlush()
        if foreground()!=owner:
            return
        candidate=box
        px,py=pos()
        hovering=box[0]<=px<box[2] and box[1]<=py<box[3]
        slot=equipo.en_hueco(box,(px,py)) if not moving and not quiet else None
        rescue=None
        if reset:
            candidate,sample=recheck(box)
        elif slot or hovering and (not moving or moving in ('gear','other','direct')):
            sample,rescue=read_hover(px,py,press_at) if moving else read_hover(px,py)
        else:
            sample=read_grid(box,frame,True,press_at if moving else None,
                            target if moving in ('place','drag','other') else None)
        if foreground()!=owner:
            return
        if sample is None:
            if moving:
                # La lectura de ese mismo gesto pudo recuperar una etiqueta
                # del suelo. No borrar su aviso al volver al comparador.
                if shown:
                    hide()
                touched=None
                lifted=False
                return
            hide()
            status.set("El borde no coincide. Se conserva la referencia anterior.")
            if reset:
                notice("No distingo las 12 × 5 casillas. Repite las esquinas con Ctrl + F5 y Ctrl + F6.")
            elif restoring or not quiet:
                notice("No se ve la cuadrícula completa. Abre la mochila y pulsa Ctrl + F8.")
            return
        if reset and hovering:
            raise ValueError("Aparta el cursor de la mochila y pulsa Ctrl + F11.")
        if not reset:
            inventario.tapadas=sample[7] if len(sample)>7 else frozenset()
            inventario.ocultas={p.numero for r,p in inventario.zonas.items()
                                if p.marca and not r<=sample[1] and r&inventario.tapadas}
            sample=proteger_lectura(inventario,sample,transfers,moving,target,clicks)
        signature,now=sample[:2]
        vistas=sample[6] if len(sample)>6 else {}
        if (not reset and restoring and before is None and archivo.datos['piezas']
                and len(sample)>7 and len(sample[7])>=3):
            # No sustituir el último mapa válido por una primera captura
            # tapada. La siguiente tecla manual permitirá comprobarlo.
            notice("Hay casillas tapadas. Se conserva el mapa guardado.\nAparta el cursor y pulsa Ctrl + F8.")
            return
        if reset:
            box=candidate
            first=box[:2]
            frame=signature
            before=now
            clear_items()
            inventario.actualizar(now,sample[2],{},{},{},(),{},enlaces=sample[4],centros=sample[3])
            guardar_mapa()
            clicks.clear()
            overflow=restoring=False
            shown=True
            check_next=watch_mouse
            try:
                saved=save_profile(calibration_file,(sw,sh),game_rect(),box,frame)
                mode="Ratón · prueba un clic" if watch_mouse else "Teclado · usa Ctrl + F7"
                notice(f"Mochila OK · {len(now)}/60 casillas ocupadas\n{mode}",True)
            except (ValueError,OSError) as exc:
                saved=None
                notice("Mochila ajustada solo para esta sesión. "+str(exc),True)
            return
        features=sample[2]
        shown=True
        if (moving=='pickup' and touched in inventario.zonas and not clicks
                and not transfers and before is not None and not touched<=now):
            # Solapar el destino con el origen puede dejar el cursor sobre
            # la misma casilla. La ocupación y el dibujo deciden si terminó.
            pieza=inventario.zonas[touched]
            final=now-(before-touched)
            if (before-touched<=now and final in FORMA and FORMA[final]==pieza.forma
                    and target in final and distancia(pieza,item_signature(features,final))<=.27):
                transfers[touched]=target
                projected[touched]=final
                moving='drag'
            elif any(v and distancia(pieza,v.firma(pieza.forma))<=.24
                     and (k not in inventario.equipo or
                          distancia(inventario.equipo[k],v.firma(inventario.equipo[k].forma))>.405)
                     for k,v in vistas.items()):
                moving='direct'
        if moving=="pickup" and (touched in categories or touched in inventario.zonas) and not clicks:
            # La pieza en la mano sigue siendo la misma aunque se hayan
            # movido otras. Nunca agotar su marca en una foto intermedia.
            # Si dos piezas parecían una, las casillas que se vacían al
            # levantar la primera dan sus límites reales. Mantener el ID de
            # las demás y no dividir una pieza confirmada.
            if (not transfers and before is not None and now<before and
                    inventario.ajustar_origen(before-now,grip)):
                touched=gripped_area=before-now
            lifted=not touched<=now
            paint()
            return
        if (not clicks and not rescue and not manual and not ruta.original and not inventario.cursor and
                not hacia_equipo and not desde_equipo and
                traslado_incompleto(before,now,transfers,projected)):
            # Aunque el cursor ya esté sobre un píxel válido, aún puede
            # faltar medio objeto. Mantener el ID y ocultar la tinta vieja.
            notice("Destino incompleto. Se conserva la pieza. Aparta el cursor y pulsa Ctrl + F8.")
            return
        if (moving in ('place','drag') and target not in now and not clicks
                and 0<=target[0]<COLS and 0<=target[1]<ROWS
                and any(aim==target and not src<=now for src,aim in transfers.items())):
            # Aún no se ve el resultado. Reservar la identidad hasta la
            # siguiente lectura permitida, sin programar capturas adicionales.
            notice("Aún no se ve el destino. Aparta el cursor y pulsa Ctrl + F8.")
            return
        base=before
        touched=None
        lifted=False
        observations=tuple(clicks) if not overflow else ()
        prior=late_batch
        batch_start=None
        late_batch=None
        clock=time.monotonic()
        # Una lectura de mochila demasiado temprana no demuestra un fallo
        # de recogida. Solo reconsiderar el mismo lote con nuevas casillas y
        # sin entradas, pérdidas o gestos que puedan pertenecer a otro lote.
        if (prior and not moving and not observations and not overflow and
                clock<=prior[0] and prior[2]==base and base<=now):
            if now>base:
                base=batch_start=prior[1]
                observations=prior[3]
            else:
                late_batch=prior
        prueba_equipo=None
        if slot and rescue and rescue[0]==slot:
            prueba_equipo=rescue[1] or ('manual' if manual else None)
            rescue=None
        selection,proof=rescue if rescue else (None,None)
        directa=None
        if moving in ('gear','other','direct'):
            nuevas=now-base if base is not None else frozenset()
            # La ficha de una pieza vecina puede aparecer al mover el
            # cursor antes de la lectura. No atribuirle estas propiedades.
            if selection and (not selection<=nuevas or
                              (target in now and target not in selection)):
                selection=proof=None
            if (nuevas in FORMA and base<=now and not observations and not overflow
                    and not transfers and (target in nuevas or moving in ('gear','direct'))
                    and (not selection or selection==nuevas)):
                directa=selection=nuevas
                if patron_centrado(nuevas,sample[3]):
                    proof='rosa' if proof in QUALITY else 'azul'
        if moving and len(sample)>5 and sample[5]:
            # Confirmar geometría al soltar. Una selección ajena o de otro
            # tamaño no sustituye la huella de la pieza en la mano.
            measured=sample[5]
            origins=[r for r,p in transfers.items() if p==target]
            if len(origins)==1 and item_size(origins[0])==item_size(measured):
                projected[origins[0]]=measured
                selection=measured
            elif (not origins and not selection and target in measured
                  and measured<=now and measured.isdisjoint(set().union(*categories))):
                selection=measured
        # La geometría puede resolver la posición de una lectura previa,
        # pero jamás inventar calidad. Solo se vuelve a considerar el mismo
        # lote intacto al señalar una pieza, sin otra captura ni otras altas.
        prev_doubt=uncertain_batch
        uncertain_batch=None
        if (prev_doubt and not observations and not overflow and not moving
                and not prior and clock<=prev_doubt[0] and base==now==prev_doubt[2]):
            cells=now-prev_doubt[1]
            pattern=item_signature(features,cells)
            old_pattern=prev_doubt[4]
            compatible=(pattern is None and old_pattern is None or
                        visual_distance(pattern,old_pattern)<=.28)
            if compatible:
                if (selection and selection<=cells and not quiet) or mapa_suelo.preparar(prev_doubt[3]):
                    base=batch_start=prev_doubt[1]
                    observations=prev_doubt[3]
                else:
                    uncertain_batch=prev_doubt
        if manual and selection and not proof:
            proof='manual'
        item=selection if proof else None
        rescue=bool(item)
        moved,found=reconcile(now,features,observations,item,moving,proof,sample[3],
                               batch_start=batch_start,edges=sample[4],selection=selection,
                               vistas=vistas,target=target,directa=directa)
        if observations and base is not None and not moving and not moved and base<=now:
            needed=sum((w*h or 1) for w,h,k in observations if k!='pila')
            wanted=sum(k in STARRED for _,_,k in observations)
            if needed>len(now-base) and wanted>sum(k in STARRED for k in found.values()):
                late_batch=(prior[0] if prior and batch_start is not None else clock+10,
                            base,now,observations,found)
            elif (base<now and wanted>sum(k in STARRED for k in found.values())
                    and not rescue and not any(k=='pila' for w,h,k in observations)):
                until=prev_doubt[0] if prev_doubt and batch_start is not None else clock+30
                uncertain_batch=(until,base,now,observations,item_signature(features,now-base))
        clicks.clear()
        if prueba_equipo and equipo.corregir(inventario,slot,prueba_equipo):
            guardar_mapa()
            notice('Equipo · '+equipo.HUECOS[slot].nombre+' · estrella guardada en el visor.')
        elif rescue:
            restoring=False
            message={'oro':'Calidad en ficha','azul':'Engarce visible','rosa':'Calidad y engarce',
                     'manual':'Marca manual'}[proof]
            notice(f"{message} · una estrella para {len(item)} casillas.")
        elif manual:
            notice("Para marcar, señala una sola pieza con el fondo verde visible.")
        elif base is None:
            check_next=watch_mouse
            restoring=False
            notice("Mochila reconocida. Ya puedes recoger."+
                   (f" Marcas en la mochila · {len(marks)}." if marks else ""))
        elif overflow:
            notice("Lote demasiado largo. Se conservan las marcas verificables.")
        elif late_batch:
            notice(batch_text(late_batch[3],late_batch[4],now-late_batch[1],len(marks),late=True))
        elif observations:
            notice(batch_text(observations,found,now-base-set().union(*moved.values()),len(marks)))
        elif ruta.pendiente:
            notice(inventario.ultimo)
        elif inventario.temporales:
            notice('Traslado por confirmar · aparta el cursor y pulsa Ctrl + F8.')
        elif inventario.cursor:
            p=inventario.cursor.pieza
            notice(f'En la mano · #{p.numero:02d} · {p.forma[0]}×{p.forma[1]}')
        elif inventario.ultimo.startswith('Intercambio'):
            notice(inventario.ultimo)
        elif directa and directa in inventario.zonas:
            p=inventario.zonas[directa]
            w,h=p.forma
            aviso='★ recuperada' if p.marca else 'sin confirmar · señala y pulsa Ctrl + F8'
            notice(f'Entrada #{p.numero:02d} · {w}×{h} · {aviso}')
        elif moved:
            notice("Marcas actualizadas en su nueva posición.")
        elif in_transit:
            notice("Traslado pendiente. Se conserva el número. Puedes revisar con Ctrl + F8.")
        elif inventario.ultima_revision and desarrollar.get():
            notice(inventario.ultima_revision)
        elif not moving and any(r<=now-base for r in marks):
            notice("Engarce localizado en la mochila · "+("1 estrella" if len(marks)==1 else f"{len(marks)} estrellas"))
        elif not quiet and hovering and ((px-box[0])*COLS//(box[2]-box[0]),
                                         (py-box[1])*ROWS//(box[3]-box[1])) in now:
            if selection in categories:
                notice("La pieza ya tiene una estrella. Ctrl + F10 para quitarla.")
            elif selection:
                w,h=item_size(selection)
                notice(f"Selección {w}×{h} · sin prueba de calidad o engarce.\nCtrl + Mayús + F8 para marcarla tú.")
            else:
                notice("No distingo la selección. Señala una pieza sin comparar.")
        elif not quiet:
            notice("Mochila revisada · "+("1 estrella" if len(marks)==1 else f"{len(marks)} estrellas"))
        elif now-base and not moving:
            notice("Hay casillas nuevas sin etiqueta. Señala la pieza y pulsa Ctrl + F8.")
        else:
            paint()
        overflow=False
        aviso_lector()

    def on_key(key):
        nonlocal ver_suelo
        nonlocal owner,first,box,before,shown,frame,overflow,saved,restoring,late_batch,uncertain_batch
        # No dejar que F8 adelante etiquetas que el hilo ya ha leído.
        if key==1:
            ver_suelo=not (desarrollar.get() and ver_suelo)
            desarrollar.set(True)
            alternar_panel()
            return
        if key==2:
            ver_suelo=False
            desarrollar.set(not desarrollar.get())
            alternar_panel()
            return
        if key in (8,108) and watch_mouse and owner and owner==foreground():
            consume_mouse()
        cancel_pending()
        if key==9 and shown:
            hide()
            status.set("Marcas ocultas.")
            return
        current=foreground()
        if not current:
            return
        if key==5:
            if not is_game(current):
                raise ValueError("Vuelve al juego antes de calibrar.")
            first=pos()
            restoring=False
            owner=current
            box=before=frame=None
            hide()
            clear_items()
            clicks.clear()
            overflow=False
            notice("Señala la esquina inferior derecha y pulsa Ctrl + F6.")
            return
        if not first or current!=owner:
            raise ValueError("Vuelve al juego o empieza con Ctrl + F5.")
        if key==6:
            candidate=first+pos()
            if not area_valid(candidate):
                raise ValueError("La proporción no es de 12 × 5. Repite la calibración.")
            hide()
            root.update_idletasks()
            dwm.DwmFlush()
            if foreground()!=owner:
                return
            initial=read_grid(candidate,None,True)
            signature,start_cells=initial[:2]
            box=candidate
            frame=signature
            before=start_cells
            clear_items()
            before=None
            reconcile(start_cells,initial[2],(),sockets=initial[3],edges=initial[4],vistas=initial[6])
            shown=True
            clicks.clear()
            overflow=False
            restoring=False
            try:
                saved=save_profile(calibration_file,(sw,sh),game_rect(),box,frame)
            except (ValueError,OSError) as exc:
                saved=None
                notice("Solo esta sesión. No se pudo guardar la calibración. "+str(exc),True)
            else:
                notice("Calibración guardada. Mochila lista. Pulsa Ctrl + F8 para revisarla.",True)
            return
        if not box:
            raise ValueError("Falta la esquina inferior derecha con Ctrl + F6.")
        if key==7:
            if watch_mouse:
                read_click(probe=True)
            else:
                read_click(True)
        elif key==9:
            shown=True
            paint()
        elif key==10:
            late_batch=uncertain_batch=None
            x,y,r,b=box
            px,py=pos()
            slot=equipo.en_hueco(box,(px,py))
            if slot and shown and equipo.corregir(inventario,slot,'quitada'):
                guardar_mapa()
                notice('Marca retirada en el equipo virtual.')
                return
            if not (x<=px<r and y<=py<b):
                raise ValueError("Coloca el cursor en la casilla que quieras corregir.")
            cell=((px-x)*COLS//(r-x),(py-y)*ROWS//(b-y))
            provisional=next((p for r,p in inventario.pendientes.items() if cell in r),None)
            if provisional and not provisional.marca:
                notice("La pieza pendiente no tiene estrella.")
                return
            for r0,(_,_,aim) in list(in_transit.items()):
                if ((provisional and r0==provisional.zona) or aim==cell
                        or (aim is None and cell in r0)):
                    in_transit.pop(r0)
                    inventario.reserva.pop(r0,None)
            inventario.retirar(cell)
            for rect in list(categories):
                if cell in rect:
                    categories.pop(rect)
                    icons.pop(rect,None)
                    transfers.pop(rect,None)
                    projected.pop(rect,None)
            marks[:]=[rect for rect in marks if cell not in rect]
            guardar_mapa()
            shown=True
            paint()
        elif key in (8,11,108):
            compare(reset=(key==11),manual=(key==108))

    def schedule_review(moving=False,target=None,comprobar_cierre=False):
        nonlocal pending
        serial=delivery
        def once():
            nonlocal pending
            if serial!=delivery:
                return
            pending=None
            if working and owner and owner==foreground():
                try:
                    # I puede vencer mientras Tk sigue procesando el lote.
                    # Vaciar solo eventos ya recibidos. Un gesto posterior
                    # invalida esta revisión por medio de su número de serie.
                    if watch_mouse:
                        consume_mouse()
                    if serial!=delivery or owner!=foreground():
                        return
                    if comprobar_cierre:
                        revisar_cierre()
                    else:
                        compare(quiet=True,moving=moving,target=target)
                except (OSError,ValueError) as err:
                    if owner==foreground():
                        notice(str(err))
        # Una sola lectura por pulsación, sin reintentos ni sondeo de píxeles.
        # Esperar al dibujo definitivo en bordes, intercambios y entregas
        # dudosas. El temporizador de cada gesto solo puede leer una vez.
        borde=target and (target[0] in (0,COLS-1) or target[1] in (0,ROWS-1))
        delicada=(moving in ('gear','direct','other') or
                  (moving in ('place','drag') and
                   (borde or in_transit or ruta.original or len(transfers)>1
                    or any(r in inventario.zonas and inventario.zonas[r].marca
                           for r in transfers))))
        espera=185 if comprobar_cierre else 220 if delicada else 110 if moving else 325
        pending=root.after(espera,once)

    def revisar_cierre():
        nonlocal shown
        # Si Espacio no cerró la mochila, volver a mostrar las marcas,
        # sin reconciliar un tablero tapado por menús ni perder el lote.
        if box and frame and owner==foreground():
            if before is None:
                # Esc/Espacio puede haber coincidido con la primera apertura.
                # Usar esa única lectura para inicializar si el panel sigue ahí.
                compare(quiet=True)
                return
            try:
                # Comprobar el marco sin interpretar los objetos: un menú
                # puede tapar solo una parte durante el cierre.
                x,y,r,b=box
                m=margin(box)
                raw=capture_once((x,y-m,r,b+m))
                sigue=(matches(frame,extract_regions(raw,r-x,b-y,m)[0]) or
                       grid_present(raw,r-x,b-y,m) or marco_parcial(raw,r-x,b-y,m,frame))
            except ValueError:
                sigue=None
            if sigue and owner==foreground():
                shown=True
                paint()

    def start_move(point,con_ctrl=False):
        nonlocal touched,waiting_release,lifted,press_at,late_batch,uncertain_batch,grip,gripped_area
        nonlocal desde_equipo,hacia_equipo
        late_batch=uncertain_batch=None
        px,py=point
        x,y,r,b=box
        cursor=(px-x)*COLS//(r-x),(py-y)*ROWS//(b-y)
        slot=equipo.en_hueco(box,point)
        hacia_equipo=None
        carrying=(touched in categories or touched in inventario.zonas)
        if carrying and not lifted and not transfers and cursor in before and cursor not in touched:
            # La pulsación previa no llegó a levantar la pieza. Un objeto
            # distinto que sigue ocupado inicia un gesto independiente.
            carrying=False
        intercambio=bool(inventario.cursor or ruta.mano)
        entrega=bool(desde_equipo and not slot and not carrying and not con_ctrl)
        if intercambio or entrega:
            carrying=False
            source=None
        elif carrying:
            source=touched
        else:
            if slot:
                desde_equipo=slot
            source=None if slot else move_source(cursor,set(inventario.zonas)|set(categories),transfers,projected)
            grip=cursor
            gripped_area=projected.get(source,source)
        cancel_pending()
        touched=source
        press_at=point
        # Revisar también los movimientos de objetos sin marca. Pueden
        # liberar el hueco que ocupará la siguiente pieza con estrella.
        waiting_release=("place" if carrying else "pickup") if source else "other"
        if intercambio:
            waiting_release='exchange'
        elif not carrying and slot:
            waiting_release="gear"
        elif source and con_ctrl and not carrying:
            waiting_release="direct"
        elif not source and desde_equipo:
            waiting_release="gear"
        lifted=source is not None
        if lifted:
            paint()

    def finish_move(point):
        nonlocal waiting_release,touched,lifted,hacia_equipo
        if not waiting_release:
            return
        action=waiting_release
        waiting_release=False
        # Al colocar con dos clics manda dónde se pulsó, aunque antes
        # de soltar el botón ya se haya apuntado a la pieza siguiente.
        px,py=press_at if action in ('place','exchange') else point
        x,y,r,b=box
        target=(px-x)*COLS//(r-x),(py-y)*ROWS//(b-y)
        if action=="pickup" and touched:
            dx,dy=abs(px-press_at[0]),abs(py-press_at[1])
            if max(dx*COLS/(r-x),dy*ROWS/(b-y))>.32 or target not in (gripped_area or touched):
                action="drag"
        if action in ('place','drag') and (touched in categories or touched in inventario.zonas):
            hacia_equipo=equipo.en_hueco(box,(px,py))
            transfers[touched]=target
            guess=project_inside(gripped_area,grip,target)
            if guess:
                projected[touched]=guess
            else:
                projected.pop(touched,None)
            ruta.proponer(inventario,touched,target,hacia_equipo,guess)
            touched=None
            lifted=False
        elif action in ('exchange','gear'):
            slot=equipo.en_hueco(box,(px,py))
            if action=='exchange' or slot!=desde_equipo:
                ruta.proponer(inventario,desde_equipo,target,slot)
            if action=='exchange':
                action='gear'
        if action=='direct':
            # Ctrl + clic completa el gesto. El siguiente clic nunca debe
            # arrastrar una pieza anterior, aunque el traslado haya fallado.
            touched=None
            lifted=False
        if action in ('place','drag') and desarrollar.get():
            paint()
        schedule_review(moving=action,target=target)

    def observe():
        nonlocal last_window,owner,box,first,frame,before,restoring,overflow,resume_view,shown
        if not working:
            return
        focused=foreground()
        cambios=mapa_suelo.recibir_nombres()
        if cambios and aviso_visible and focused==owner and ui.tema.aviso=='Completo':
            dibujar_botin()
        if inspector_suelo.window:
            inspector_suelo.refrescar()
        if cambios and shown and ver_suelo and desarrollar.get() and focused==owner:
            refrescar_suelo()
        if owner and focused!=owner and not still_exists(owner):
            owner=box=first=frame=before=None
            restoring=overflow=False
            clear_items()
            clicks.clear()
            last_window=None
            cancel_pending()
            hide()
        if focused!=last_window:
            if owner and last_window==owner and focused!=owner:
                # Ocultar al salir, sin olvidar si la capa estaba visible.
                resume_view=(owner,box) if shown and box and before is not None else None
                forget_input()
                mapa_suelo.descartar_vistas()
            elif owner and focused==owner and resume_view:
                # No leer la pantalla al volver. Solo redibujar el último
                # estado válido en la misma ventana con la misma geometría.
                try:
                    if resume_view==(owner,box) and (not saved or tuple(saved['window'])==game_rect()):
                        shown=True
                        if transfers:
                            notice("Hay un traslado pendiente. Aparta el cursor y pulsa Ctrl + F8.")
                        else:
                            paint()
                except (ValueError,OSError):
                    pass
                resume_view=None
            last_window=focused
            if saved and focused and focused!=owner:
                try:
                    try_restore(focused)
                except (OSError,ValueError):
                    pass
        active=bool(owner and box and focused==owner)
        if not active:
            if pending is not None or waiting_release or touched:
                cancel_pending()
            if shown or (owner and foreground()!=owner and canvas.find_all()):
                hide()
        inv=active and watch_key is not None
        mouse=active and watch_mouse
        opening=trigger.pressed(inv,inv and key_state(watch_key)<0)
        salir=esc.pressed(active,active and key_state(0x1B)<0)
        salir|=espacio.pressed(active,active and key_state(0x20)<0)
        root.after((4 if mouse else 12) if active else 60,observe)
        if mouse:
            try:
                consume_mouse()
            except (OSError,ValueError) as err:
                if owner==foreground():
                    notice(str(err))
        if salir and (shown or pending is not None):
            cancel_pending()
            hide()
            schedule_review(comprobar_cierre=True)
        elif opening:
            cancel_pending()
            hide()
            schedule_review()



    class HotkeyMessage(W.MSG):
        _fields_ = [("padding",W.DWORD)]

    def watch_shortcuts():
        # Hotkeys explícitas de Windows, sin capturar otras teclas.
        done=[]
        try:
            for n in (5,6,7,8,9,10,11):
                if not register(None,n,0x4002,0x70+n-1):
                    events.put(f"Ctrl + F{n} está ocupado. Cierra la aplicación que lo usa y reinicia esta herramienta.")
                    return
                done.append(n)
            # Combinaciones opcionales. Un conflicto con otra aplicación
            # no impide usar la calibración ni los atajos anteriores.
            for n,mod,vk in ((1,0x4002,0x70),(2,0x4002,0x71),(108,0x4006,0x77)):
                if register(None,n,mod,vk):
                    done.append(n)
                else:
                    no_disponibles.add(n)
            events.put(0)
            message=HotkeyMessage()
            while receive(C.byref(message),None,0,0)>0:
                if message.message==0x0312:
                    events.put(int(message.wParam))
        finally:
            for n in done:
                unregister(None,n)

    def dispatch():
        nonlocal working
        try:
            while True:
                item=events.get_nowait()
                if isinstance(item,str):
                    working=False
                    if layer:
                        layer.destroy()
                    messagebox.showwarning("Atajo ocupado",item,parent=root)
                    root.destroy()
                    return
                if item==0:
                    if no_disponibles:
                        faltan=', '.join(f'Ctrl + F{k}' if k in (1,2) else 'Ctrl + Mayús + F8'
                                        for k in sorted(no_disponibles))
                        messagebox.showwarning("Atajo opcional ocupado",
                            "No se pudo reservar "+faltan+". Los demás controles siguen activos.",
                            parent=root)
                    root.iconify()
                    observe()
                    if not saved:
                        notice("Abre la mochila. Ctrl + F5 en la esquina superior izquierda.")
                    elif not owner:
                        status.set("Calibración guardada. Vuelve al juego y abre la mochila.")
                elif working:
                    try:
                        if (item==5 and is_game(foreground())) or (owner and foreground()==owner):
                            on_key(item)
                    except (ValueError,OSError) as exc:
                        notice(str(exc))
        except queue.Empty:
            pass
        root.after(10,dispatch)

    def start():
        nonlocal worker,working,watch_key,watch_mouse,mouse_worker
        if working:
            return
        try:
            setup_overlay()
        except (OSError,tk.TclError) as err:
            if layer:
                layer.destroy()
            messagebox.showerror("No se pudo iniciar",str(err),parent=root)
            return
        watch_key={"I":0x49, "F3":0x72, "Manual":None}[choice.get()]
        watch_mouse=bool(mouse_choice.get())
        working=True
        ui.actualizar()
        worker=threading.Thread(target=watch_shortcuts,daemon=True)
        worker.start()
        if watch_mouse:
            mouse_worker=threading.Thread(target=watch_clicks,daemon=True,name="MarcClic-raton")
            mouse_worker.start()
        root.after(50,dispatch)

    def close():
        nonlocal working
        working=False
        guardar_mapa(solo_opciones=True)
        cancel_pending()
        forget_input()
        inspector.cerrar()
        inspector_suelo.cerrar()
        mapa_suelo.cerrar()
        if mouse_worker and mouse_worker.is_alive():
            mouse_worker.join(.35)
        if worker and worker.is_alive() and worker.native_id:
            post(worker.native_id,0x0012,0,0)
            worker.join(0.35)
        root.destroy()

    def aplicar_diseno():
        # El botón Aplicar no hace lecturas, ni llama a guardar_mapa().
        if canvas:
            paint()

    ui=Ventana(tk,root,arte,sw,sh,calibration_file.with_name('apariencia.json'),
               choice,mouse_choice,desarrollar,status,
               activo=lambda: working, calibrado=lambda: bool(saved),
               juego=lambda: bool(find_window(None,"Path of Exile 2") or
                                  find_window(None,"Path of Exile")),
               inicio=start, cerrar=close, alternar=alternar_panel,
               mapa=inspector.abrir, suelo=inspector_suelo.abrir,
               repintar=aplicar_diseno, reiniciar=reiniciar_mapa)
    root.protocol("WM_DELETE_WINDOW",ui.cerrar)
    root.mainloop()


if __name__=="__main__":
    if sys.platform=="win32":
        try:
            windows_main()
        except Exception as e:
            C.windll.user32.MessageBoxW(None, "No se pudo iniciar. Usa Python 3 con Tcl/Tk.\n"+str(e),"Marcador 3.5",0x10)
    else:
        print("Esta herramienta requiere Windows 10 u 11 y Python 3 con Tk.")

