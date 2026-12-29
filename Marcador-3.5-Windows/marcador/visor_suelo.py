"""Vista del botín en memoria. Nunca captura ni controla el juego."""
from .ornamentos import arte_de, limpiar, BRONCE
from .visor import (W,H,FONDO,LINEA,PAPEL,MUTED,VERDE,ORO,PENDIENTE,DUDOSO,
                    estrella)
from .suelo import medida
from .tablero import CON_MARCA

CLASE={'oro':'Calidad','rosa':'Calidad y engarce','azul':'Engarce',
       'gris':'Sin indicios','pila':'Pila','?':'Sin confirmar'}
FILAS=6
INICIO=303
ALTO=45

def titulo(ref):
    if not ref:
        return 'Etiqueta sin nombre'
    return ref.nombre or f'Etiqueta {ref.uid:02d}'

def info(mov):
    c=mov.lectura
    nombre=titulo(mov.referencia)
    donde=f' · {mov.lugar}' if mov.lugar else ''
    pieza=f' · Pieza #{mov.numero:02d}' if mov.numero>0 else ''
    alternativas=medida(mov.forma) if mov.forma else ' o '.join(f'{a}×{b}' for a,b in c.opciones)
    if mov.estado=='Nombre dudoso':
        return nombre+'\nLa estrella tiene posición, pero hay varias lecturas compatibles.'
    return (nombre+'\n'+f'Lote {mov.lote} · {CLASE[c[2]]} · {alternativas or medida(c)} · '
            f'{c.fuente} · {mov.estado}{donde}{pieza}')

def dibujar(canvas,mapa,ox=0,oy=0,escala=1,atajo=True,pagina=0,elegida=None):
    s=escala
    tag='suelo'
    def xy(x,y):
        return round(ox+x*s),round(oy+y*s)
    def rect(l,t,r,b,base,borde='',grosor=1):
        canvas.create_rectangle(*xy(l,t),*xy(r,b),fill=base,outline=borde,
                                width=max(1,round(grosor*s)),tags=tag)
    def texto(x,y,mensaje,col=PAPEL,tam=14,peso='normal',ancla='w',limite=None):
        elemento=canvas.create_text(*xy(x,y),text=mensaje,fill=col,anchor=ancla,
                           font=('Georgia' if tam==19 else 'Segoe UI',-max(8,round(tam*s)),peso),tags=tag)
        if limite and mensaje:
            def cabe():
                b=canvas.bbox(elemento)
                return not b or b[2]-b[0]<=limite*s
            if not cabe():
                i,j=0,len(mensaje)
                while j-i>1:
                    n=(i+j)//2
                    canvas.itemconfigure(elemento,text=mensaje[:n]+'…')
                    if cabe():
                        i=n
                    else:
                        j=n
                canvas.itemconfigure(elemento,text=mensaje[:i]+'…' if i else '')
    def punto(x,y,tipo):
        if tipo in CON_MARCA:
            estrella(canvas,*xy(x,y),8.5*s,tags=tag)
        elif tipo=='?':
            texto(x,y,'?',PENDIENTE,14,'bold','center')
    arte=arte_de(canvas)
    if arte and arte.real:
        arte.panel(canvas,(*xy(0,0),*xy(W,H)),max(10,round(20*s)),tag,3)
    else:
        rect(0,0,W,H,FONDO,BRONCE)
    rect(19,48,W-19,49,BRONCE)
    for i,anch in enumerate((18,10,15)):
        rect(19,15+8*i,19+anch,19+8*i,PAPEL if i!=1 else '#967747')
    texto(50,24,'Mapa del suelo',PAPEL,19,'bold')
    rect(239,13,297,36,'#392813',BRONCE)
    texto(268,24,'DEV',ORO,12,'bold','center')
    texto(607,24,'Ctrl + F1  ·  Inventario' if atajo else 'Últimas lecturas',
          MUTED,13,'bold','e')
    texto(19,70,'ÚLTIMA ZONA LEÍDA',ORO,12,'bold')
    texto(370,70,f'{len(mapa.ultimas)} visibles',MUTED,13,'normal','e')
    texto(394,70,'BAJO EL CURSOR',ORO,12,'bold')
    rect(19,88,370,223,'#101012',LINEA)
    for k in range(1,7):
        x=19+351*k/7
        rect(x,89,x+.4,222,'#26221d')
    for k in range(1,4):
        y=88+135*k/4
        rect(20,y,369,y+.4,'#26221d')
    seleccion=None
    if mapa.encuadre and mapa.ultimas:
        w,h,px,py=mapa.encuadre
        f=min(332/w,119/h)
        a,b=194.5-w*f/2,155.5-h*f/2
        for v in sorted(mapa.ultimas,key=lambda v:v.elegida):
            l,t,r,d=v.caja
            u,g,i,j=a+l*f,b+t*f,a+r*f,b+d*f
            dorado=v.codigo[2] in CON_MARCA
            color=ORO if dorado else VERDE if v.elegida else DUDOSO
            rect(u,g,i,j,'#46351d' if dorado else '#233138',color,2 if v.elegida else 1)
            if (j-g)*s>=11 and (i-u)*s>26:
                texto((u+i)/2,(g+j)/2,titulo(v.referencia),color,11,'bold','center',i-u-6)
            if v.elegida:
                seleccion=v
        x,y=a+px*f,b+py*f
        if seleccion:
            linea=b+seleccion.caja[3]*f
            canvas.create_polygon(*xy(x-4,linea+6),*xy(x+4,linea+6),*xy(x,linea+1),
                                  fill=PAPEL,tags=tag)
        else:
            rect(x-5,y-1,x+5,y+1,PAPEL)
            rect(x-1,y-5,x+1,y+5,PAPEL)
    else:
        texto(194,145,mapa.fallo or 'Sin esquema de etiquetas',MUTED,14,'bold','center',328)
        texto(194,168,'Apunta al centro del nombre del suelo.',MUTED,13,'normal','center',328)
    if seleccion:
        c=seleccion.codigo
        ref=seleccion.referencia
        texto(394,106,titulo(ref),PAPEL,15,'bold','w',216)
        punto(402,136,c[2])
        texto(417,136,CLASE[c[2]],ORO if c[2] in CON_MARCA else PAPEL,14,'bold','w',185)
        texto(394,164,('Medida  '+medida(c) if c[0] else 'Medida por confirmar'),MUTED)
        texto(394,191,f'Etiqueta {ref.uid:02d}',MUTED,13)
    else:
        texto(394,114,mapa.fallo or 'Sin selección en el mapa',PENDIENTE if mapa.fallo else MUTED,14,'bold','w',216)
        texto(394,146,'Solo cuenta la etiqueta',MUTED,13)
        texto(394,165,'que señalas al pulsar.',MUTED,13)
    texto(394,214,'OCR  ·  '+mapa.lector.estado,VERDE if mapa.lector.estado=='Activo' else MUTED,12,'bold')
    rect(19,240,W-19,241,BRONCE)
    texto(19,262,'LECTURAS RECIENTES',ORO,12,'bold')
    texto(607,262,f'En cola   {len(mapa.cola)}',PAPEL,14,'bold','e')
    for x,t in ((24,'Lote · n.º'),(94,'Etiqueta'),(331,'Medida'),(409,'Resultado')):
        texto(x,289,t,MUTED,12,'bold')
    texto(602,289,'Mochila',MUTED,12,'bold','e')
    lista=list(mapa.historial)[pagina*FILAS:(pagina+1)*FILAS]
    if not lista:
        texto(W/2,397,'Todavía no hay recogidas',PAPEL,17,'bold','center')
        texto(W/2,431,'Lee una etiqueta y recoge la pieza. Después abre la mochila.',MUTED,14,'normal','center',565)
        texto(W/2,456,'La prueba de Ctrl + F7 en modo Ratón no añade objetos a la cola.',MUTED,13,'normal','center',565)
    for j,m in enumerate(lista):
        t=INICIO+j*ALTO
        c=m.lectura
        rect(19,t,609,t+ALTO-2,'#392b19' if elegida is m else ('#191818' if not j%2 else FONDO))
        if elegida is m:
            rect(19,t,22,t+ALTO-2,VERDE)
        if j and lista[j-1].lote!=m.lote:
            rect(19,t-2,609,t-1,'#785c39')
        texto(25,t+21,f'{m.lote:02d} · {m.indice:02d}',VERDE if m.lote==mapa.num_lote else MUTED,13,'bold','w',65)
        texto(94,t+12,titulo(m.referencia),PAPEL,13,'bold','w',229)
        punto(102,t+30,c[2])
        texto(115,t+30,CLASE[c[2]]+'  ·  '+c.fuente,ORO if c[2] in CON_MARCA else MUTED,12,'normal','w',209)
        texto(334,t+21,medida(m.forma or c),PAPEL,14,'bold')
        color={'Ubicada':VERDE,'Por confirmar':PENDIENTE,'Nombre dudoso':PENDIENTE,'En cola':DUDOSO}.get(m.estado,MUTED)
        texto(409,t+21,m.estado,color,13,'bold','w',114)
        texto(602,t+21,m.lugar or '–',MUTED,13,'bold','e',80)
    rect(19,584,W-19,585,BRONCE)
    if mapa.resumen:
        n,especiales,ubicadas=mapa.resumen
        lote=mapa.lote[0].lote if mapa.lote else mapa.num_lote
        linea=(f'Lote {lote}   ·   {n} '+('etiqueta' if n==1 else 'etiquetas')+
               f'    {especiales} con ★    {ubicadas} '+('estrella ubicada' if ubicadas==1 else 'estrellas ubicadas'))
    else:
        linea='La posición se comprueba al abrir la mochila.'
    texto(19,605,linea,PAPEL,14,'bold','w',592)
    texto(19,635,f'Coincidencias visuales   {mapa.reconocidos}',MUTED,13)
    texto(609,635,f'Sin etiqueta   {mapa.sin_etiqueta}',MUTED,13,'normal','e')


class Inspector:
    """Ventana consultable sin el juego, con un historial temporal de 50 filas."""
    def __init__(self,tk,root,mapa):
        self.tk,self.root,self.mapa=tk,root,mapa
        self.window=None
        self.pagina=0
        self.elegida=None
        self.version=None

    def abrir(self):
        if self.window:
            self.window.deiconify()
            self.window.lift()
            self.refrescar()
            return
        tk=self.tk
        win=self.window=tk.Toplevel(self.root)
        win.title('Marcador 3.5   ·   Mapa del suelo')
        win.configure(bg=FONDO)
        win.resizable(False,False)
        self.escala=min(1.,max(.58,(win.winfo_screenheight()-194)/H))
        self.canvas=tk.Canvas(win,width=round(W*self.escala),height=round(H*self.escala),
                              highlightthickness=0,bd=0,bg=FONDO)
        self.canvas.arte=getattr(self,'arte',None)
        self.canvas.pack()
        self.canvas.bind('<Button-1>',self.ver)
        self.label=tk.Label(win,bg=FONDO,fg=PAPEL,font=('Segoe UI',-13,'bold'),justify='left',
                          anchor='w',padx=16,pady=8,wraplength=W*self.escala-32)
        self.label.pack(fill='x')
        barra=tk.Frame(win,bg='#191713')
        barra.pack(fill='x')
        self.botones=[]
        for paso,t in ((-1,'Más recientes'),(1,'Anteriores')):
            btn=tk.Button(barra,text=t,command=lambda n=paso:self.cambiar(n),bg='#382a18',fg=VERDE,
                          font=('Segoe UI',-13,'bold'),bd=0,pady=6,padx=12)
            btn.pack(side='left' if paso<0 else 'right',padx=8,pady=6)
            self.botones.append(btn)
        self.contador=tk.Label(barra,bg='#191713',fg=PAPEL,font=('Segoe UI',-13))
        self.contador.pack(expand=True)
        win.protocol('WM_DELETE_WINDOW',self.cerrar)
        self.refrescar()

    def ver(self,event):
        fila=int((event.y/self.escala-INICIO)//ALTO)
        posicion=self.pagina*FILAS+fila
        if 0<=fila<FILAS and posicion<len(self.mapa.historial):
            self.elegida=self.mapa.historial[posicion]
            self.refrescar()

    def cambiar(self,n):
        self.pagina=max(0,self.pagina+n)
        self.elegida=None
        self.refrescar()

    def refrescar(self):
        if not self.window:
            return
        estado=(self.mapa.revision,self.mapa.lector.estado,self.pagina,id(self.elegida))
        if estado==self.version:
            return
        self.version=estado
        paginas=max(1,(len(self.mapa.historial)+FILAS-1)//FILAS)
        self.pagina=min(self.pagina,paginas-1)
        if not any(self.elegida is a for a in self.mapa.historial):
            self.elegida=None
        limpiar(self.canvas)
        dibujar(self.canvas,self.mapa,escala=self.escala,atajo=False,pagina=self.pagina,elegida=self.elegida)
        self.label.configure(text=info(self.elegida) if self.elegida else
                      'Pulsa una fila para ver el nombre completo y su resultado.\nEl esquema muestra el último recorte reconocido.')
        self.contador.configure(text=f'{self.pagina+1} / {paginas}')
        for boton,activo in zip(self.botones,(self.pagina>0,self.pagina<paginas-1)):
            boton.configure(state='normal' if activo else 'disabled')

    def cerrar(self):
        if self.window:
            self.window.destroy()
        self.window=self.elegida=self.version=None
        self.pagina=0
