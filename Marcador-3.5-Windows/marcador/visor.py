"""Visor de diagnóstico de Marcador 3.5. Solo dibuja el inventario en memoria."""
import math
from .ornamentos import arte_de, limpiar, BRONCE
from .tablero import TIPOS,coordenada,rango
from .catalogo import EJEMPLOS
from .equipo import HUECOS

BANDA=166
W,H=628,494+BANDA
X,Y,LADO=47,110,46
ORDEN=('izquierda','anillo1','cabeza','anillo2','derecha',
       'manos','cuello','torso','cintura','pies',
       'frasco1','dije1','dije2','dije3','frasco2')
FONDO='#0e0e10'
LINEA='#504737'
PAPEL='#f3e7d4'
MUTED='#cdbfa9'
VERDE='#99deac'
ORO='#f4c975'
DUDOSO='#a9c9ee'
PENDIENTE='#efaa70'

# Variar el relleno ayuda a separar dos piezas pegadas con la misma forma.
COLORES=(('#162c2e','#8fc5ba'),('#1f2c42','#96b6dc'),
         ('#2d2939','#bcb0d6'),('#182c36','#a4c7d7'))


def encajar(caja,ancho,alto):
    """Buscar espacio sin tapar la mochila ni el equipo del personaje."""
    x,y,r,b=caja
    margen=12
    ideal=min(1.30,(r-x)/(12*LADO))
    opciones=[]
    for prioridad,(i,j,d,f) in enumerate((
        (margen,margen,x-margen,alto-margen),
        (r+margen,margen,ancho-margen,alto-margen),
        (margen,margen,ancho-margen,y-round((r-x)*.81)-margen),
        (margen,b+margen,ancho-margen,alto-margen))):
        s=min(ideal,(d-i)/W,(f-j)/H)
        if s<.54:
            continue
        top=min(f-H*s,max(j,y-(Y+BANDA)*s))
        left=(max(i,d-W*s-min(36,max(0,d-i-W*s)))) if prioridad==0 else i
        opciones.append((s-.07*prioridad,round(left),round(top),s))
    if opciones:
        return max(opciones)[1:]
    return None


def estrella(canvas,x,y,radio,**kw):
    arte=arte_de(canvas)
    if arte and arte.real:
        return arte.estrella(canvas,x,y,radio,kw.get('tags','visor'))
    pts=[]
    for n in range(10):
        d=radio*(1 if n%2==0 else .46)
        angulo=n*math.pi/5-math.pi/2
        pts.extend((x+math.cos(angulo)*d,y+math.sin(angulo)*d))
    return canvas.create_polygon(pts,fill=ORO,outline='#342715',width=1,**kw)


def dibujar(canvas,inv,ox=0,oy=0,escala=1,elegido=None,atajo=True):
    """El mismo dibujo sirve para la capa transparente y la ventana auxiliar."""
    s=escala
    tag='visor'
    def xy(x,y):
        return round(ox+x*s),round(oy+y*s)
    def rect(a,b,c,d,fill,outline='',grosor=1,guion=False):
        estilo={'dash':(4,3)} if guion else {}
        canvas.create_rectangle(*xy(a,b),*xy(c,d),outline=outline,fill=fill,
                                width=max(1,round(grosor*s)),tags=tag,**estilo)
    def text(x,y,msg,color=PAPEL,tam=14,peso='normal',anchor='w',fuente='Segoe UI'):
        # Tamaño negativo en Tk para mantener los textos en píxeles a otra escala de Windows.
        canvas.create_text(*xy(x,y),text=msg,fill=color,anchor=anchor,
                          font=(fuente,-max(8,round(tam*s)),peso),tags=tag)
    def star(x,y,r):
        estrella(canvas,*xy(x,y),r*s,tags=tag)
    arte=arte_de(canvas)
    if arte and arte.real:
        arte.panel(canvas,(*xy(0,0),*xy(W,H)),max(10,round(20*s)),tag,3)
    else:
        rect(0,0,W,H,FONDO,BRONCE)
    rect(19,48,W-19,49,BRONCE)
    for k in range(4):
        x,y=19+(k%2)*11,15+(k//2)*11
        rect(x,y,x+8,y+8,PAPEL if k!=1 else '#967747')
    text(50,24,'Inventario virtual',PAPEL,18,'bold','w','Georgia')
    rect(251,13,304,36,'#392813',BRONCE)
    text(277,24,'DEV',ORO,12,'bold','center')
    retenida=inv.cursor.pieza if inv.cursor else inv.por_colocar.get(inv.hueco_en_mano)
    if retenida and inv.hueco_en_mano in inv.temporales and not inv.cursor:
        retenida=None
    mano=retenida or inv.piezas.get(inv.mano)
    if mano and mano is not retenida:
        mano=inv.propuesta(mano) or mano
    if mano:
        rect(320,12,467,37,'#43341e' if mano.marca else '#262321')
        text(330,24,'MANO',ORO if mano.marca else PAPEL,12,'bold')
        if mano.marca:
            star(393,24,7)
        text(456,24,f'#{mano.numero:02d}',ORO if mano.marca else PAPEL,13,'bold','e')
    else:
        text(330,24,'Mano libre',MUTED,13)
    text(604,25,f'LECTURA   {inv.revision:03d}',MUTED,13,'bold','e')
    text(21,67,'EQUIPO',ORO,13,'bold')
    activos={k:p for k,p in inv.equipo.items() if k not in inv.temporales}
    cantidad=len(activos)
    if inv.leidos:
        text(102,67,f'{cantidad} en uso',PAPEL,14)
        if len(inv.leidos)<len(ORDEN):
            text(251,67,f'{len(ORDEN)-len(inv.leidos)} sin leer',MUTED,13)
    else:
        text(102,67,'Pendiente de lectura completa',MUTED,13)
    star(492,67,9)
    text(508,67,f'{sum(p.marca for p in activos.values())} en equipo',ORO,14,'bold')
    for i,k in enumerate(ORDEN):
        x,y=19+119*(i%5),84+40*(i//5)
        p=activos.get(k)
        marcado=p and p.marca
        fill='#3e2d18' if marcado else '#1d1b1b' if p else '#111114'
        borde='#d6a461' if marcado else '#695d50' if p else LINEA
        if p and p.numero==elegido:
            borde=PAPEL
        rect(x,y,x+114,y+35,fill,borde)
        idt=f'{p.numero:02d}' if p else '–' if k in inv.leidos and k not in inv.temporales else '?'
        nombre=HUECOS[k].nombre
        if len(idt)>=4:
            nombre={'Mano izq.':'M. izq.','Mano der.':'M. der.','Anillo izq.':'A. izq.',
                    'Anillo der.':'A. der.','Frasco izq.':'F. izq.','Frasco der.':'F. der.'}.get(nombre,nombre)
        text(x+6,y+17,nombre,ORO if marcado else PAPEL if p else MUTED,
             12 if len(idt)<4 else 10,'bold' if p else 'normal')
        text(x+108,y+18,idt,ORO if marcado else MUTED,13 if len(idt)<=3 else 10,'bold','e','Consolas')
        if marcado:
            star(x+76-max(0,len(idt)-2)*5,y+17,6)
    rect(19,209,609,210,BRONCE)
    oy+=BANDA*s
    visibles=[p for p in inv.piezas.values() if not inv.en_mano(p)]
    num=sum(len(p.zona) for p in visibles)
    num_piezas=len(visibles)
    provisionales={p.zona:inv.propuesta(p) for p in visibles
                   if inv.propuesta(p) or p.numero in inv.ocultas}
    num_est=sum(p.marca and p.zona not in provisionales for p in visibles)
    por_confirmar=sum((q or inv.zonas[r]).marca for r,q in provisionales.items())
    estimadas=sum(p.estimada and p.zona not in provisionales for p in visibles)
    if inv.revision:
        text(21,69,f'{num} / 60 ocupadas',PAPEL,15,'bold')
        text(191,69,f'{60-num} libres',MUTED,15)
        text(324,69,f"{num_piezas} {'pieza' if num_piezas==1 else 'piezas'}",PAPEL,15)
        star(492,69,10)
        if por_confirmar:
            text(508,69,f'{num_est} + {por_confirmar} pend.',ORO,13,'bold')
        else:
            text(508,69,f"{num_est} {'marca' if num_est==1 else 'marcas'}",ORO,15,'bold')
    else:
        text(21,69,'Esperando la primera lectura de la mochila',MUTED,15)
    for i in range(12):
        text(X+(i+.5)*LADO,Y-14,chr(i+65),MUTED,13,'bold','center')
    for j in range(5):
        text(25,Y+(j+.5)*LADO,str(j+1),MUTED,14,'bold','center')
    rect(X-1,Y-1,X+LADO*12+1,Y+LADO*5+1,'#101012',LINEA)
    for i in range(12):
        for j in range(5):
            a,b=X+i*LADO,Y+j*LADO
            rect(a,b,a+LADO,b+LADO,'#111114' if (i+j)%2==0 else '#0e0e11',LINEA)
    for pieza in visibles:
        i,j=min(pieza.zona)
        w,h=pieza.forma
        x,y=X+i*LADO,Y+j*LADO
        d,f=x+w*LADO,y+h*LADO
        propuesta=provisionales.get(pieza.zona)
        pendiente=pieza.zona in provisionales
        numero=(propuesta or pieza).numero
        fill,borde=COLORES[(numero-1)%len(COLORES)]
        marcado=(propuesta or pieza).marca
        if pendiente:
            fill,borde='#3a2a20',PENDIENTE
        elif marcado:
            fill,borde='#46341d',ORO
        elif pieza.estimada:
            borde=DUDOSO
        rect(x+2,y+2,d-2,f-2,fill,borde,2 if marcado else 1,
             guion=pieza.estimada or pendiente)
        linea='#614c2e' if marcado else '#45413d'
        # Indicadores en el borde para seguir contando las casillas internas.
        for u in range(1,w):
            k=x+u*LADO
            for q in (y+3,f-9):
                rect(k,q,k+1,q+6,linea)
        for v in range(1,h):
            k=y+v*LADO
            for q in (x+3,d-9):
                rect(q,k,q+6,k+1,linea)
        cx,cy=(x+d)/2,(y+f)/2
        color=PENDIENTE if pendiente else ORO if marcado else PAPEL
        ident=f'{numero:02d}'
        if h>=2:
            text(cx,cy-9,ident,color,17 if len(ident)<=3 else 13,'bold','center','Georgia')
            text(cx,cy+12,f'{w}×{h}',color if marcado else MUTED,13,'normal','center')
            if w>=2 and h>=3 and (pendiente or pieza.estimada):
                confianza='Pendiente' if pendiente else 'Conf. '+inv.diagnostico(pieza)[0].lower()
                text(cx,f-16,confianza,PENDIENTE if pendiente else DUDOSO,11,'bold','center')
        elif w>=2:
            text(cx-4,cy+2,ident+' '+f'{w}×{h}',color,13,'bold','center','Consolas')
        else:
            text(cx,cy+5 if marcado else cy,ident,color,15 if len(ident)<4 else 11,
                 'bold','center','Consolas')
        if marcado:
            star(d-11,y+11,8)
        if elegido==pieza.numero:
            rect(x+5,y+5,d-5,f-5,'','#ffffff',2)
    if not inv.revision:
        rect(134,191,493,259,'#221d17','#a48656')
        text(314,212,'Abre la mochila',PAPEL,17,'bold','center')
        text(314,237,'Si ya está abierta, pulsa Ctrl + F8',MUTED,14,'normal','center')
    rect(21,356,38,369,'#162c2e',VERDE)
    text(46,362,f'Ubicadas ({num_piezas-estimadas-len(provisionales)})',PAPEL,13)
    rect(153,356,170,369,'#1f2c42',DUDOSO,guion=True)
    text(178,362,'Estimadas ('+str(estimadas)+')',MUTED,13)
    pendientes=len(inv.reserva)+len(inv.destinos)+len(set(inv.por_colocar)|set(inv.temporales))
    pendientes=max(pendientes,len(provisionales))
    if pendientes:
        rect(363,356,380,369,'#3a2a20',PENDIENTE,guion=True)
        text(389,362,f'Traslados pendientes ({pendientes})',PENDIENTE,13,'bold')
    elif inv.dudas:
        text(605,362,f'Etiquetas ★ sin ubicar · {len(inv.dudas)}',ORO,13,'bold','e')
    elif inv.limite:
        text(605,362,'Distribución aproximada',MUTED,13,'normal','e')
    else:
        text(605,362,'Ctrl + F2  ·  Ocultar' if atajo else '12 columnas × 5 filas',MUTED,13,'normal','e')
    rect(19,381,W-19,382,BRONCE)
    estado=inv.ultima_revision or inv.ultimo
    if mano:
        p=mano
        w,h=p.forma
        estado=f'En la mano   #{p.numero:02d}   ·   {w}×{h}   ·   {TIPOS[p.tipo]}'
    elif inv.destinos:
        n,punto=next(iter(inv.destinos.items()))
        objetivo=coordenada(punto) if 0<=punto[0]<12 and 0<=punto[1]<5 else 'por confirmar'
        estado=f'Pendiente   #{abs(n):02d}   →   {objetivo}'
    elif provisionales:
        r,p=next(iter(provisionales.items()))
        p=p or inv.zonas[r]
        estado=f'Pendiente   #{p.numero:02d}  ·  {rango(r)}  ·  {TIPOS[p.tipo]}'
    elif inv.reserva:
        p=next(iter(inv.reserva.values()))
        estado=f'Pendiente   #{p.numero:02d}  ·  {TIPOS[p.tipo]}  ·  falta confirmar el destino'
    elif inv.recuperados:
        r,n=next(iter(inv.recuperados.items()))
        estado=f'Identidad recuperada   #{n:02d}   ·   {rango(r)}'
    if mano and mano.marca:
        star(27,397,8)
        text(44,397,estado,ORO,14,'bold')
    else:
        text(20,397,estado,ORO,14,'bold')
    if provisionales and not mano:
        texto='Se conserva el número hasta confirmar el destino con otra lectura.'
    elif inv.lote:
        n,est,puest=inv.lote
        texto=(f"Último lote    {n} {'etiqueta' if n==1 else 'etiquetas'}   ·   "
               f"{est} con ★   ·   {puest} {'ubicada' if puest==1 else 'ubicadas'}")
    elif inv.historial and estado!=inv.historial[0]:
        texto='Último cambio    '+inv.historial[0]
    elif len(inv.historial)>1:
        texto='Anterior    '+inv.historial[1]
    else:
        texto='El número identifica la pieza aunque cambie de sitio.'
    text(20,420,texto if len(texto)<=83 else texto[:80]+'…',MUTED,13)
    d=inv.lector
    rect(19,438,W-19,439,BRONCE)
    text(20,454,'LECTOR DE BOTÍN',ORO,12,'bold')
    text(165,454,d.get('modo','Sin activar'),PAPEL,13,'bold')
    estado=d.get('estado','Sin referencia')
    text(256,454,estado,VERDE if estado=='Listo' else ORO,13,'bold')
    text(605,454,f"En cola   {d.get('pendientes',0)}",MUTED,13,'bold','e')
    text(20,477,d.get('ultimo','Esperando una etiqueta del suelo'),PAPEL,13)
    if d.get('modo')=='Ratón':
        text(605,477,f"Clics recibidos   {d.get('clics',0)}",MUTED,13,'normal','e')


def detalles(inv,n):
    if inv.cursor and inv.cursor.numero==n:
        p=inv.cursor.pieza
        return f'#{n:02d}    En la mano    ·    {TIPOS[p.tipo]}'
    p=inv.piezas.get(n)
    if not p:
        for k,q in inv.equipo.items():
            if q.numero==n:
                w,h=q.forma
                tam='Tamaño por confirmar' if k in ('izquierda','derecha') and q.origen=='Equipo' else f'{w}×{h}'
                return f'#{n:02d}    {HUECOS[k].nombre}   ·   {tam}   ·   {TIPOS[q.tipo]}   ·   Equipada'
        return 'Pulsa una pieza del mapa para ver sus datos.'
    w,h=p.forma
    identidad=inv.propuesta(p) or p
    nivel,_=inv.diagnostico(p)
    estado='Pendiente' if nivel=='Pendiente' else inv.estado(p)
    return (f'#{identidad.numero:02d}    {rango(p.zona)}    {w}×{h}   ·   {TIPOS[identidad.tipo]}   ·   '
            f'{estado}')


class Inspector:
    """Ventana consultable al cambiar a Marcador. Sin capturas ni atajos."""
    def __init__(self,tk,root,inv):
        self.tk,self.root,self.inv=tk,root,inv
        self.window=None
        self.elegido=None
        self.mostrar_historial=False

    def abrir(self):
        if self.window:
            self.window.deiconify()
            self.window.lift()
            self.refrescar()
            return
        tk=self.tk
        win=self.window=tk.Toplevel(self.root)
        win.title('Marcador 3.5   ·   Última lectura del inventario')
        win.configure(bg=FONDO)
        win.resizable(False,False)
        self.escala=min(1.,max(.58,(win.winfo_screenheight()-274)/H))
        self.canvas=tk.Canvas(win,width=round(W*self.escala),height=round(H*self.escala),highlightthickness=0,bd=0,bg=FONDO)
        self.canvas.arte=getattr(self,'arte',None)
        self.canvas.pack()
        self.canvas.bind('<Button-1>',self.ver)
        self.label=tk.Label(win,bg=FONDO,fg=PAPEL,font=('Segoe UI',-14,'bold'),
                            anchor='w',padx=16,pady=12,wraplength=round(W*self.escala)-32)
        self.label.pack(fill='x')
        self.cambio=tk.Button(win,text='Ver historial',command=self.alternar,
                       bg='#382a18',fg=ORO,activebackground='#5b4123',activeforeground=PAPEL,font=('Segoe UI',-13,'bold'),bd=0,pady=5)
        self.cambio.pack(fill='x')
        self.pendientes=tk.Label(win,bg='#191713',fg=MUTED,font=('Segoe UI',-13),
                                 anchor='w',justify='left',padx=16,pady=9,wraplength=round(W*self.escala)-32)
        self.pendientes.pack(fill='x')
        win.protocol('WM_DELETE_WINDOW',self.cerrar)
        self.refrescar()

    def ver(self,event):
        u,v=event.x/self.escala,event.y/self.escala
        x,y=int((u-X)//LADO),int((v-Y-BANDA)//LADO)
        p=self.inv.pieza_en((x,y))
        if 19<=u<19+5*119 and 84<=v<204:
            k=ORDEN[int((v-84)//40)*5+int((u-19)//119)]
            p=self.inv.equipo.get(k)
        self.elegido=p.numero if p else None
        self.refrescar()

    def alternar(self):
        self.mostrar_historial=not self.mostrar_historial
        self.refrescar()

    def refrescar(self):
        if not self.window:
            return
        if (self.elegido and self.elegido<0 and self.elegido not in self.inv.piezas
                and -self.elegido in self.inv.piezas):
            self.elegido=-self.elegido
        limpiar(self.canvas)
        dibujar(self.canvas,self.inv,escala=self.escala,elegido=self.elegido,atajo=False)
        self.label.configure(text=detalles(self.inv,self.elegido))
        self.cambio.configure(text='Ver etiquetas' if self.mostrar_historial else 'Ver historial')
        if self.mostrar_historial:
            lista=self.inv.historial[:5]
            self.pendientes.configure(text='\n'.join(lista) or 'Todavía no hay movimientos confirmados.')
            return
        if self.inv.resumen:
            lecturas=self.inv.resumen
            linea=[]
            for n,(w,h,k) in enumerate(lecturas[-6:],len(lecturas)-len(lecturas[-6:])+1):
                tam=f'{w}×{h}' if w and h else '?'
                sigla={'azul':'E','oro':'C','rosa':'C+E','gris':'–','pila':'P','?':'?'}[k]
                linea.append(f'{n:02d} {tam} {sigla}')
            mensaje='Últimas etiquetas     '+'     '.join(linea)+'\nC calidad    E engarce    P pila    – sin indicios    ? medida pendiente'
        else:
            mensaje='Todavía no se ha comparado un lote de etiquetas.'
        if self.inv.dudas:
            medidas='   '.join(f'{w}×{h}' if w and h else '?' for w,h in self.inv.dudas[:8])
            if len(self.inv.dudas)>8:
                medidas+=' …'
            mensaje+=f'\nLecturas con estrella sin asignar · {medidas}'
        pieza=self.inv.piezas.get(self.elegido)
        if pieza:
            nivel,motivo=self.inv.diagnostico(pieza)
            encabezado='Traslado pendiente' if nivel=='Pendiente' else 'Confianza '+nivel.lower()
            mensaje+='\n'+encabezado+'  ·  '+motivo
            mensaje+='\nEjemplo del mismo tamaño · '+EJEMPLOS[pieza.forma]
        self.pendientes.configure(text=mensaje)

    def cerrar(self):
        if self.window:
            self.window.destroy()
        self.window=None
        self.elegido=None


