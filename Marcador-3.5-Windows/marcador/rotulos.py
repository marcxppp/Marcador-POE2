"""Detección geométrica del suelo. Entrada BGRX de la pulsación existente.

Los descriptores de texto son máscaras de baja resolución, sin posición
absoluta. La copia para OCR dura solamente hasta la entrega al trabajador.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Dibujo:
    proporcion: float
    filas: int
    color: str
    bits: int
    cantidad: int
    muestras: tuple=()

@dataclass
class Cartel:
    caja: tuple
    codigo: tuple
    dibujo: Dibujo
    lectura: tuple
    completo: bool
    opciones: tuple=()
    metodo: str=''
    def contiene(self,x,y):
        a,b,c,d=self.caja
        return a<=x<=c and b<=y<=d

CONTAR=getattr(int,'bit_count',lambda i:bin(i).count('1'))
ANCHO=192
SALTO=ANCHO+6

def contraste(w,h,tipo):
    """Código redundante y opaco de Marc-Contraste.filter. En el filtro
    clásico el fondo no codifica medidas. Sus colores quedan reservados."""
    return {'gris':(18+13*(w-1),10+7*(h-1),41),
            'oro':(49+14*(w-1),14+9*(h-1),4),
            'azul':(3,18+8*(h-1),45+14*(w-1)),
            'rosa':(46+14*(w-1),6,20+10*(h-1))}[tipo]

FONDOS={contraste(w,h,k):(w,h,k) for k in ('gris','oro','azul','rosa')
        for w in (1,2) for h in (1,2,3,4)}

def fondo_opaco(raw,w,caja):
    """Mayoría absoluta del mismo código, lejos de las letras y del borde."""
    l,t,r,b=caja
    votos={}
    for i in range(1,16):
        j=t+(b-t)*i//16
        for n in range(1,22):
            p=4*(w*j+l+(r-l)*n//22)
            codigo=FONDOS.get((raw[p+2],raw[p+1],raw[p]))
            if codigo:
                votos[codigo]=votos.get(codigo,0)+1
    return next((k for k,v in votos.items() if v>=180),None)

def distancia(a,b):
    if (not a or not b or a.filas!=b.filas or a.color!=b.color or
            abs(a.proporcion-b.proporcion)>max(.07,.035*min(a.proporcion,b.proporcion))):
        return 1.
    # Dejar espacio entre filas para comparar letras desplazadas un píxel.
    inter=max(CONTAR((a.bits<<s if s>=0 else a.bits>>-s)&b.bits)
              for s in (-SALTO-1,-SALTO,-SALTO+1,-1,0,1,SALTO-1,SALTO,SALTO+1))
    return 1.-2*inter/(a.cantidad+b.cantidad)

_BLANCO=bytes(1 if i>=121 else 0 for i in range(256))
_TEXTO=bytes(255 if i==0 else 0 for i in range(256))

def _unir(canales):
    numero=0
    for canal in canales:
        numero |= int.from_bytes(canal.translate(_BLANCO),'little')
    return numero.to_bytes(len(canales[0]),'little')

def _recorte(raw,w,l,t,r,b):
    return b''.join(raw[4*(j*w+l):4*(j*w+r)] for j in range(t,b))

def _imagen(mascara,w,h):
    if w<10 or h<6 or w>1440 or h>450:
        return None
    blanco=b'\xff'
    filas=[mascara[i*w:(i+1)*w].translate(_TEXTO) for i in range(h)]
    # Ampliar caracteres muy pequeños para el motor local.
    if h<27:
        filas=[b''.join(bytes((v,v)) for v in f) for f in filas for _ in range(2)]
        w*=2
        h*=2
    margen=8
    relleno=blanco*margen
    banda=blanco*(w+2*margen)*margen
    return (w+2*margen,h+2*margen,banda+b''.join(relleno+f+relleno for f in filas)+banda)

def letras(raw,w,caja,cell,ocr):
    l,t,r,b=caja
    margen=max(2,round(.055*cell))
    ancho,alto=r-l+1-2*margen,b-t+1-2*margen
    if ancho<16 or alto<7:
        return None,None
    pixels=_recorte(raw,w,l+margen,t+margen,r-margen+1,b-margen+1)
    azul,verde,rojo=(pixels[k::4] for k in range(3))
    mask=_unir((azul,verde,rojo))
    cantidad=mask.count(1)
    if not .031*len(mask)<cantidad<.52*len(mask):
        return None,None
    filas=1 if (b-t)<cell*1.04 else 2
    for i in range(filas):
        parte=mask[ancho*(alto*i//filas):ancho*(alto*(i+1)//filas)]
        if parte.count(1)<len(parte)*.028:
            return None,None
    # El color de las letras solo desempata dibujos. Jamás da una estrella.
    total=[sum(c[::3].translate(_BLANCO)) for c in (azul,verde,rojo)]
    B,G,R=total
    color='blanco'
    if R>1.55*B:
        color='amarillo' if G>.67*R else 'naranja'
    elif B>1.28*R:
        color='azul'
    # Conservar márgenes iguales incluso con y sin ficha, sobre un fondo oscuro.
    alto_ref=18*filas
    xs=[min(ancho-1,int((x+.5)*ancho/ANCHO)) for x in range(ANCHO)]
    trozos=[]
    for y in range(alto_ref):
        offset=min(alto-1,int((y+.5)*alto/alto_ref))*ancho
        trozos.append(int(''.join('1' if mask[offset+x] else '0' for x in xs),2))
    bits=0
    for linea in trozos:
        bits=(bits<<SALTO)|linea
    if CONTAR(bits)<65:
        return None,None
    # Muestras separadas del texto para encontrarlo si falta el contorno.
    # Solo bits de las letras, nunca el fondo, el cursor ni la pantalla.
    muestras=[]
    largo=min(ancho,48)
    # Los extremos de las palabras distinguen dibujos con muchos trazos
    # repetidos. Buscar una fila con tinta a lo ancho y márgenes propios.
    for banda in range(filas):
        mejor=[]
        for j in range(alto*banda//filas,alto*(banda+1)//filas):
            fila=mask[j*ancho:(j+1)*ancho]
            i,f=fila.find(1),fila.rfind(1)
            if i>=0 and f-i>largo:
                mejor.append((f-i,j,i,f))
        if mejor:
            _,j,i,f=max(mejor,key=lambda a:(a[0],-a[1]))
            for x in (max(0,i-12),min(ancho-largo,f+13-largo)):
                trazo=mask[j*ancho+x:j*ancho+x+largo]
                if 5<=trazo.count(1)<largo-3:
                    muestras.append((x+margen,j+margen,trazo))
    for k in (1,2,3):
        x=(ancho-largo)*k//4
        y=alto*(1 if k!=2 else 3)//(4 if filas==2 else 2)
        if y>=alto:
            y=alto//2
        opciones=[]
        for j in range(max(y-4,0),min(y+5,alto)):
            fila=mask[j*ancho+x:j*ancho+x+largo]
            saltos=fila.count(b'\x00\x01')+fila.count(b'\x01\x00')
            opciones.append((saltos,j,fila))
        saltos,j,fila=max(opciones)
        if saltos>=4 and fila.count(1)>=5:
            muestras.append((x+margen,j+margen,fila))
    firma=Dibujo((r-l)/cell,filas,color,bits,CONTAR(bits),tuple(muestras))
    return firma,_imagen(mask,ancho,alto) if ocr else None

# El bit alto marca diferencias de unos 17 niveles respecto al interior.
# Los rangos 128..247 y 8..127 garantizan que ni siquiera 0 frente a 255
# provoca un préstamo entre bytes o una resta de signo negativo.
_MAS=bytes(128+(15*i)//32 for i in range(256))
_MENOS=bytes(8+(15*i)//32 for i in range(256))
_ALTO=bytes(int(i>=128) for i in range(256))

def lineas(verde,w,cell):
    minimo=max(18,round(.96*cell))
    patron=b'\x01'*minimo
    for sentido in (1,-1):
        a,b=(verde[:-w],verde[w:]) if sentido==1 else (verde[w:],verde[:-w])
        delta=int.from_bytes(a.translate(_MAS),'little')-int.from_bytes(b.translate(_MENOS),'little')
        valores=delta.to_bytes(len(a),'little').translate(_ALTO)
        hasta=0
        while True:
            inicio=valores.find(patron,hasta)
            if inicio<0:
                break
            hasta=valores.find(b'\x00',inicio+minimo)
            if hasta<0:
                break
            y,x=divmod(inicio,w)
            if sentido==-1:
                y+=1
            r=x+hasta-inicio
            if x>0 and r<w and verde[y*w+(x+r)//2]>=48:
                yield x-1,y,r,sentido

def _mediana(raw,indices):
    muestras=tuple(indices)
    return tuple(sorted(raw[4*p+k] for p in muestras)[len(muestras)//2] for k in (2,1,0))

def _opciones(color,tipo,paleta):
    if tipo not in ('azul','oro','rosa','gris'):
        return ()
    ranking=sorted((max(abs(u-v) for u,v in zip(color,rgb)),(w,h))
                   for (w,h,k),rgb in paleta.items() if k==tipo)
    if len(ranking)>=2 and ranking[1][0]<=16 and ranking[1][0]-ranking[0][0]<=7:
        return tuple(sorted((ranking[0][1],ranking[1][1])))
    return ()

def _examinar(raw,w,h,verde,cell,tramo,paleta,decodificar,familia,fondo,ocr):
    l,y,r,paso=tramo
    if r-l<1.12*cell:
        return None
    # Los dos costados tienen que empezar en los extremos del mismo trazo.
    lados=[]
    limite=min(round(1.95*cell),h-1-y if paso>0 else y)
    if limite<.54*cell:
        return None
    for x,dx in ((l,1),(r,-1)):
        indices=[]
        fin=0
        for n in range(1,limite+1):
            p=(y+paso*n)*w+x
            if verde[p]>=46 and verde[p]-verde[p+dx]>=14:
                indices.append(p)
                fin=n
            elif n-fin>=3:
                break
        if not fin or len(indices)<max(.5*cell,.88*fin):
            return None
        lados.append((fin,_mediana(raw,indices)))
    (izq,uno),(der,dos)=lados
    if abs(izq-der)>max(2,round(.065*cell)) or max(abs(a-b) for a,b in zip(uno,dos))>23:
        return None
    primero,segundo=decodificar(*uno),decodificar(*dos)
    tipo=primero[2] if primero else familia(*uno)
    otro=segundo[2] if segundo else familia(*dos)
    if not tipo or tipo!=otro or (primero and segundo and primero!=segundo):
        return None
    alto=min(izq,der)+1
    if alto>limite:
        return None
    otro_y=y+paso*alto
    t,b=sorted((y,otro_y))
    muestra=range(l+2,r-1,max(1,(r-l)//40))
    apoyos=sum(verde[otro_y*w+i]-verde[(otro_y-paso)*w+i]>=15 for i in muestra)
    completo=apoyos>=.74*len(muestra)
    # Si falta una horizontal, exigir una altura realista y tres lados
    # compatibles. Con los cuatro lados se acepta también texto comprimido.
    ratio=alto/cell
    if not (.54<=ratio<=.995 or 1.05<=ratio<=1.94):
        return None
    color=tuple((a+b)//2 for a,b in zip(uno,dos))
    # La capa dorada propia puede enmarcar un icono brillante en la
    # mochila. Su color difiere deliberadamente de los códigos del filtro.
    if max(abs(x-y) for x,y in zip(color,(255,219,108)))<=6:
        return None
    borde=_mediana(raw,(y*w+i for i in muestra))
    horizontal=decodificar(*borde)
    if completo:
        opuesto=_mediana(raw,(otro_y*w+i for i in muestra))
        if horizontal and decodificar(*opuesto) not in (None,horizontal):
            return None
        completo=max(abs(a-b) for a,b in zip(borde,opuesto))<=32
    if horizontal and any(k and k!=horizontal for k in (primero,segundo)):
        return None
    if not completo and (not (primero and primero==segundo==horizontal)
                         or not (.60<=ratio<=.97 or 1.08<=ratio<=1.86)):
        return None
    apoyo=fondo_opaco(raw,w,(l,t,r,b))
    discrepancia=False
    if apoyo:
        discrepancia=(tipo not in ('neutro',apoyo[2])
                       or any(k and k!=apoyo for k in (primero,segundo,horizontal)))
        tipo=apoyo[2]
    cuerpo=fondo(raw,w,l,t,r,b,cell,tipo)
    if not cuerpo:
        return None
    if tipo=='neutro':
        tipo=cuerpo
    exacto=primero and primero==segundo
    codigo=apoyo or (primero if exacto else (0,0,tipo))
    if tipo=='pila' and not exacto:
        return None
    dibujo,imagen=letras(raw,w,(l,t,r,b),cell,ocr)
    if not dibujo:
        return None
    if discrepancia:
        return Cartel((l,t,r,b),(0,0,'?'),dibujo,imagen,completo,(),'Señales distintas')
    medidas=() if codigo[0] else _opciones(color,tipo,paleta)
    metodo='Fondo y borde' if apoyo and not exacto else ''
    return Cartel((l,t,r,b),codigo,dibujo,imagen,completo,medidas,metodo)


def _laterales(raw,w,cell,arriba,abajo,decodificar,fondo,ocr):
    """Dos horizontales y al menos un costado. Si falta un lado
    no completar un título de ficha, un aviso ni unir dos nombres."""
    l,t,r,_=arriba
    b=abajo[1]
    ratio=(b-t)/cell
    if not (.60<=ratio<=.97 or 1.08<=ratio<=1.86) or r-l<1.12*cell:
        return None
    xs=range(l+2,r-1,max(1,(r-l)//40))
    lineas=[]
    for j in (t,b):
        tonos=[decodificar(*raw[4*(j*w+i):4*(j*w+i)+3][::-1]) for i in xs]
        codigo=next((k for k in set(tonos) if k and tonos.count(k)>=len(xs)*.88),None)
        if not codigo:
            return None
        lineas.append(codigo)
    if lineas[0]!=lineas[1]:
        return None
    respaldo=False
    for i in (l,r):
        colores=[decodificar(*raw[4*(j*w+i):4*(j*w+i)+3][::-1]) for j in range(t+1,b)]
        if any(c and c!=codigo and colores.count(c)>.25*len(colores) for c in set(colores)):
            return None
        respaldo|=colores.count(codigo)>=.78*len(colores)
    caja=(l,t,r,b)
    opaco=fondo_opaco(raw,w,caja)
    if not respaldo or (opaco and opaco!=codigo) or not fondo(raw,w,*caja,cell,codigo[2]):
        return None
    dibujo,imagen=letras(raw,w,caja,cell,ocr)
    return Cartel(caja,codigo,dibujo,imagen,False) if dibujo else None

def detectar(raw,w,h,cell,paleta,decodificar,familia,fondo,ocr=False):
    """Carteles completos o con una horizontal oculta. Coste acotado."""
    if len(raw)!=4*w*h or min(w,h)<12 or cell<12:
        return []
    verde=raw[1::4]
    vistas={}
    superiores={}
    for i,tramo in enumerate(lineas(verde,w,cell)):
        if i>=120 or len(vistas)>=16:
            break
        l,y,r,paso=tramo
        if paso>0:
            superiores.setdefault((l,r),[]).append(tramo)
        if paso<0 and any(l==a and r==c and y==d for a,b,c,d in vistas):
            continue
        c=_examinar(raw,w,h,verde,cell,tramo,paleta,decodificar,familia,fondo,ocr)
        if not c and paso<0:
            for arriba in superiores.get((l,r),())[-4:]:
                c=_laterales(raw,w,cell,arriba,tramo,decodificar,fondo,ocr)
                if c:
                    break
        if c and c.caja not in vistas:
            vistas[c.caja]=c
    return list(vistas.values())


def por_fondo(raw,w,h,x,y,cell,decodificar,fondo,ocr=False):
    """Redundancia exclusiva del filtro opcional, aun en la primera lectura.
    Dos franjas lisas iguales, ambos márgenes, texto y un fondo mayoritario.
    Un color suelto del escenario jamás basta para registrar una etiqueta.
    """
    if not (0<=x<w and 0<=y<h and len(raw)==4*w*h and cell>=12):
        return None
    muestras={}
    unidad=max(1,round(cell*.075))
    for j in range(y-3*unidad,y+3*unidad+1,unidad):
        if not 0<=j<h:
            continue
        for i in range(x-4*unidad,x+4*unidad+1,unidad):
            if not 0<=i<w:
                continue
            p=4*(j*w+i)
            if (raw[p+2],raw[p+1],raw[p]) in FONDOS:
                color=bytes(raw[p:p+4])
                muestras[color]=muestras.get(color,0)+1
    if not muestras:
        return None
    tonos=[tono for tono,n in muestras.items() if n>=8]
    if len(tonos)!=1:
        return None
    tono=tonos[0]
    codigo=FONDOS[tono[2],tono[1],tono[0]]
    limite=round(1.94*cell)
    ancho=max(12,round(1.10*cell))
    # Las franjas sirven para reconstruir los límites. Solo se buscan en
    # filas que realmente atraviesan la vertical del puntero.
    bandas={}
    for j in range(max(1,y-limite),min(h-1,y+limite+1)):
        if raw[4*(j*w+x):4*(j*w+x)+4]!=tono:
            continue
        fila=raw[4*j*w:4*(j+1)*w]
        k=fila.find(tono*ancho)
        if k<0 or k%4:
            continue
        l=k//4
        # Si hay otra etiqueta a la izquierda, pasar a la del puntero.
        while l<=x and fila[4*l:4*(x+1)]!=tono*(x+1-l):
            k=fila.find(tono*ancho,4*(l+ancho))
            if k<0 or k%4:
                l=w
                break
            l=k//4
        if l>x:
            continue
        r=x
        while r+1<w and fila[4*(r+1):4*(r+2)]==tono:
            r+=1
        if l>0 and r<w-1 and r-l+1>=ancho:
            bandas.setdefault((l-1,r+1),[]).append(j)
    posibles=[]
    for (l,r),filas in bandas.items():
        if len(filas)<2:
            continue
        t,b=min(filas)-1,max(filas)+1
        if not t<y<b or not (.56*cell<=b-t<=1.94*cell):
            continue
        # Dos etiquetas alineadas de un mismo color tienen una separación.
        # La continuidad de los flancos impide convertirlas en una sola.
        if any(all(raw[4*(j*w+i):4*(j*w+i)+4]!=tono for i in (l+1,r-1,l+2,r-2))
               for j in range(t+1,b)):
            continue
        caja=l,t,r,b
        if fondo_opaco(raw,w,caja)!=codigo or not fondo(raw,w,*caja,cell,codigo[2]):
            continue
        dibujo,imagen=letras(raw,w,caja,cell,ocr)
        if dibujo:
            if _bordes(raw,w,caja,decodificar)-{codigo}:
                posibles.append(Cartel(caja,(0,0,'?'),dibujo,imagen,False,(),'Señales distintas'))
            else:
                posibles.append(Cartel(caja,codigo,dibujo,imagen,False,(),'Fondo codificado'))
    return posibles[0] if len(posibles)==1 else None


def _bordes(raw,w,caja,decodificar):
    l,t,r,b=caja
    pruebas=set()
    for j in (t,b):
        xs=range(l+2,r-1,max(1,(r-l)//24))
        tintes=[decodificar(*raw[4*(j*w+i):4*(j*w+i)+3][::-1]) for i in xs]
        pruebas.update(k for k in set(tintes) if k and tintes.count(k)>=len(xs)*.66)
    for i in (l,r):
        ys=range(t+2,b-1,max(1,(b-t)//20))
        tintes=[decodificar(*raw[4*(j*w+i):4*(j*w+i)+3][::-1]) for j in ys]
        pruebas.update(k for k in set(tintes) if k and tintes.count(k)>=len(ys)*.66)
    return pruebas


def por_vecinos(raw,w,h,x,y,cell,anteriores,carteles,enlaces,turno,ahora,decodificar,fondo):
    """Probar una traslación SOLO si nombres próximos siguen en la escena.
    No se suma un clic por la simple desaparición de un cartel. Incluso una
    posición predicha exige letras coincidentes y color del recorte actual.
    """
    apoyos=[]
    usados=set()
    for i,ref in enlaces.items():
        if ref.turno!=turno-1 or not 0<=ahora-ref.instante<=1.2:
            continue
        l,t,r,b=carteles[i].caja
        a,c,d,f=ref.caja
        if abs((r-l)-(d-a))>2 or abs((b-t)-(f-c))>2:
            continue
        apoyos.append((l-a,t-c))
        usados.add(ref.uid)
    if not apoyos:
        return None
    xx,yy=zip(*apoyos)
    if max(xx)-min(xx)>2 or max(yy)-min(yy)>2:
        return None
    dx,dy=round(sum(xx)/len(xx)),round(sum(yy)/len(yy))
    candidatas=[]
    for v in anteriores:
        ref=v.referencia
        if (v.elegida or ref.uid in usados or ref.turno!=turno-1 or
                not 0<=ahora-ref.instante<=1.2 or v.codigo[2] in ('?','pila')):
            continue
        a,c,d,f=v.caja
        l,t,r,b=caja=a+dx,c+dy,d+dx,f+dy
        if not (0<=l<x<r<w and 0<=t<y<b<h):
            continue
        if any(not (r<p.caja[0] or l>p.caja[2] or b<p.caja[1] or t>p.caja[3]) for p in carteles):
            continue
        vista,_=letras(raw,w,caja,cell,False)
        anterior=ref.dibujo
        if not vista or distancia(vista,anterior)>.29:
            continue
        inter=CONTAR(vista.bits & anterior.bits)
        if inter<.86*vista.cantidad or inter<.55*anterior.cantidad:
            continue
        if any(otra is not v and distancia(otra.referencia.dibujo,anterior)<.22 for otra in anteriores):
            continue
        pruebas=_bordes(raw,w,caja,decodificar)
        opaco=fondo_opaco(raw,w,caja)
        if opaco:
            pruebas.add(opaco)
        if len(pruebas)>1:
            continue
        if pruebas:
            codigo=pruebas.pop()
            if codigo[2]!=v.codigo[2] or (v.codigo[0] and codigo!=v.codigo):
                continue
        elif len(apoyos)>=2 and fondo(raw,w,*caja,cell,'neutro')==v.codigo[2]:
            codigo=v.codigo
        else:
            continue
        if fondo(raw,w,*caja,cell,codigo[2]):
            candidatas.append((Cartel(caja,codigo,vista,None,False,(),'Texto y vecinos'),ref))
    return candidatas[0] if len(candidatas)==1 else None


def localizar_nombre(raw,w,h,x,y,cell,vistas,decodificar,fondo):
    """Recuperar en cualquier posición un nombre observado recientemente.

    El rectángulo reconstruido tiene que contener el clic y coincidir con
    el dibujo completo. La propiedad requiere una segunda señal actual.
    """
    if not vistas or len(raw)!=4*w*h:
        return None
    mascara=_unir((raw[0::4],raw[1::4],raw[2::4]))
    candidatas={}
    intentos=0
    consultadas=set()
    ensayadas=set()
    for previa in vistas:
        dibujo=previa.dibujo
        if not dibujo or not dibujo.muestras or dibujo in consultadas:
            continue
        consultadas.add(dibujo)
        a,c,d,f=previa.caja
        ancho,alto=d-a,f-c
        votos={}
        for dx,dy,trazo in dibujo.muestras:
            inicio=max(0,y-alto+dy)*w
            limite=min(h,y+dy+1)*w
            posiciones=[]
            for _ in range(20):
                p=mascara.find(trazo,inicio,limite)
                if p<0:
                    break
                inicio=p+1
                j,i=divmod(p,w)
                l,t=i-dx,j-dy
                r,b=l+ancho,t+alto
                if not (0<=l<=x<=r<w and 0<=t<=y<=b<h):
                    continue
                caja=l,t,r,b
                posiciones.append(caja)
            for caja in posiciones:
                # Un trazo que solo encaja en un sitio pesa más que uno
                # que aparece en varias letras a lo largo del nombre.
                votos[caja]=votos.get(caja,0)+1/len(posiciones)
        for caja in sorted(votos,key=votos.get,reverse=True)[:4]:
            if (caja,dibujo) in ensayadas:
                continue
            ensayadas.add((caja,dibujo))
            intentos+=1
            if intentos>12:
                return None
            actual,_=letras(raw,w,caja,cell,False)
            if distancia(dibujo,actual)>.105:
                continue
            candidatas[caja]=actual
            # El primer candidato ya se ha comprobado con el texto entero.
            # Una posición vecina de los mismos trazos no es otro cartel.
            break
    if len(candidatas)!=1:
        return None
    caja,actual=next(iter(candidatas.items()))
    pruebas=_bordes(raw,w,caja,decodificar)
    opaco=fondo_opaco(raw,w,caja)
    if opaco:
        pruebas.add(opaco)
    if len(pruebas)>1:
        return None
    if pruebas:
        codigo=pruebas.pop()
        if not fondo(raw,w,*caja,cell,codigo[2]):
            return None
    else:
        tipo=fondo(raw,w,*caja,cell,'neutro')
        if not tipo and not fondo(raw,w,*caja,cell,'?'):
            return None
        codigo=(0,0,tipo or '?')
    return Cartel(caja,codigo,actual,None,False)
