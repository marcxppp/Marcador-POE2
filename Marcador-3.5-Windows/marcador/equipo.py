"""Análisis local del equipo en la misma lectura que la mochila.

El origen de cada posición es el centro superior de la mochila calibrada.
Todas las distancias se expresan en lados de casilla. Las miniaturas de
armas del conjunto inactivo no son posiciones nuevas en el conjunto visible.
"""
from dataclasses import dataclass, replace
from .catalogo import rectangulo, POSICIONES, FORMA
from .tablero import CON_MARCA, item_signature, rango, aprender, distancia, visual_distance


@dataclass(frozen=True)
class Hueco:
    nombre: str
    x: float
    y: float
    tam: tuple

    def caja(self, box, tam=None):
        x,y,r,_=box
        cw=(r-x)/12
        cx,cy=(x+r)/2+self.x*cw,y-self.y*cw
        w,h=tam or self.tam
        return (round(cx-w*cw/2),round(cy-h*cw/2),
                round(cx+w*cw/2),round(cy+h*cw/2))


HUECOS={
    'cabeza': Hueco('Casco',0,8.10,(2,2)),
    'torso': Hueco('Armadura',0,5.38,(2,3)),
    'manos': Hueco('Guantes',-2.46,3.62,(2,2)),
    'pies': Hueco('Botas',2.46,3.62,(2,2)),
    'cintura': Hueco('Cinturón',0,3.13,(2,1)),
    'izquierda': Hueco('Mano izq.',-3.92,6.88,(2,4)),
    'derecha': Hueco('Mano der.',3.92,6.88,(2,4)),
    'cuello': Hueco('Amuleto',1.97,6.63,(1,1)),
    'anillo1': Hueco('Anillo izq.',-1.97,5.38,(1,1)),
    'anillo2': Hueco('Anillo der.',1.97,5.38,(1,1)),
    'frasco1': Hueco('Frasco izq.',-2.46,1.42,(1,2)),
    'frasco2': Hueco('Frasco der.',2.46,1.42,(1,2)),
    'dije1': Hueco('Dije 1',-1,1.42,(1,1)),
    'dije2': Hueco('Dije 2',0,1.42,(1,1)),
    'dije3': Hueco('Dije 3',1,1.42,(1,1)),
}
MANOS=('izquierda','derecha')
TAMANOS_MANO=((2,4),(2,3),(1,4),(1,3),(2,2))


def tamanos(k):
    return TAMANOS_MANO if k in MANOS else (HUECOS[k].tam,)


def en_hueco(box,point):
    px,py=point
    for k,s in HUECOS.items():
        x,y,r,b=s.caja(box)
        if x<=px<r and y<=py<b:
            return k
    return None


@dataclass(frozen=True)
class Vista:
    firmas: dict
    engarce: bool

    def firma(self,forma):
        return self.firmas.get(forma)


@dataclass(frozen=True)
class Equipada:
    numero: int
    forma: tuple
    tipo: str
    firma: tuple
    muestras: tuple=()
    origen: str='Equipo'

    @property
    def marca(self):
        return self.tipo in CON_MARCA


def zona_lectura(box,ventana,margen):
    x,y,r,b=box
    return x,max(ventana[1],y-max(margen,round((r-x)*.804))),r,b+margen


def _recorte(raw,region,caja):
    a,c,d,f=region
    x,y,r,b=caja
    if not (a<=x<r<=d and c<=y<b<=f):
        return None
    stride=4*(d-a)
    return b''.join(raw[j*stride+4*(x-a):j*stride+4*(r-a)] for j in range(y-c,b-c))


def _marco(raw,region,caja,celda):
    """Una ficha superpuesta o un menú puede tapar solo parte del equipo."""
    a,c,d,f=region
    x,y,r,b=caja
    stride=d-a
    margen=max(3,round(celda*.104))
    def borde(eje,origen,longitud,punto):
        aciertos=0
        for i in range(13):
            v=origen+int((i+1)*longitud/14)
            for u in range(punto-margen,punto+margen+1):
                xx,yy=(u,v) if eje else (v,u)
                if a<=xx<d and c<=yy<f:
                    p=4*((yy-c)*stride+xx-a)
                    az,ve,ro=raw[p],raw[p+1],raw[p+2]
                    if ro>=34 and ro-ve>=4 and ve-az>=4:
                        aciertos+=1
                        break
        return aciertos>=6
    return sum((borde(True,y,b-y,x),borde(True,y,b-y,r),
                borde(False,x,r-x,y),borde(False,x,r-x,b)))


def _estado(data,w,h):
    """True ocupado, False silueta vacía, None tapado o demasiado tenue."""
    luminosos=cromas=oscuros=tenues=0
    for j in range(24):
        pos=w*int((.08+.84*(j+.5)/24)*h)
        for i in range(24):
            p=4*(pos+int((.08+.84*(i+.5)/24)*w))
            b,g,r=data[p],data[p+1],data[p+2]
            mayor=max(r,g,b)
            luminosos+=mayor>=44
            cromas+=mayor-min(r,g,b)>=15
            oscuros+=mayor<9
            tenues+=mayor>=30
    if oscuros>225:
        return None
    if luminosos>=22 or (cromas>=30 and tenues>=25):
        return True
    if luminosos<4 and cromas<5 and tenues<18 and oscuros<155:
        return False
    return None


def _silueta_verde(raw,region,caja):
    """Al llevar una pieza en la mano el juego tiñe destinos compatibles.
    Solo considerar vacío el fondo tenue sin dibujo, nunca un objeto verde.
    """
    a,c,d,_=region
    x,y,r,b=caja
    verdes=claros=0
    for j in range(12):
        fila=(y-c+int((.10+.80*(j+.5)/12)*(b-y)))*(d-a)
        for i in range(12):
            p=4*(fila+x-a+int((.10+.80*(i+.5)/12)*(r-x)))
            az,ve,ro=raw[p:p+3]
            verdes+=19<=ve<=48 and 13<=ve-max(ro,az)<=33 and abs(ro-az)<=5
            claros+=max(ro,ve,az)>=53
    return verdes>=136 and claros<=1


def escanear(raw,region,box,rasgos,simbolos,realzados=None):
    """Cada clave presente tiene una lectura válida, incluida la silueta
    vacía (None). Una clave ausente no demuestra que se haya quitado la pieza."""
    cw=(box[2]-box[0])/12
    if cw<24:
        return {}
    partes={}
    for k,hueco in HUECOS.items():
        caja=hueco.caja(box)
        x,y,r,b=caja
        # Un recorte del casco no debe invalidar el resto del equipo.
        if not (region[0]<=x<r<=region[2] and region[1]<=y<b<=region[3]):
            continue
        if _silueta_verde(raw,region,caja):
            partes[k]=None
            if realzados is not None:
                realzados.add(k)
            continue
        if _marco(raw,region,caja,cw)<(1 if k.startswith('dije') else 2):
            continue
        data=_recorte(raw,region,caja)
        if data is None:
            continue
        estado=_estado(data,r-x,b-y)
        if estado is None:
            continue
        if not estado:
            partes[k]=None
            continue
        firmas={}
        engarce=False
        for tam in tamanos(k):
            l,t,u,v=hueco.caja(box,tam)
            img=data if tam==hueco.tam else _recorte(raw,region,(l,t,u,v))
            rect=rectangulo(0,0,*tam)
            firmas[tam]=item_signature(rasgos(img,u-l,v-t,*tam),rect)
            if not engarce and tam==hueco.tam:
                engarce=bool(simbolos(img,u-l,v-t,rect,*tam))
        if any(firmas.values()) or engarce:
            partes[k]=Vista(firmas,engarce)
    # No aceptar como panel un único dibujo luminoso sobre el escenario.
    return partes if len(partes)>=4 else {}


def con_engarce(tipo,visible):
    if not visible or tipo=='quitada':
        return tipo
    return 'rosa' if tipo in ('oro','rosa') else 'azul'


def corregir(inv,k,prueba):
    p=inv.equipo.get(k)
    if not p or not prueba:
        return False
    if prueba=='quitada':
        tipo='quitada'
        if not p.marca:
            return False
    elif prueba=='oro':
        tipo='rosa' if p.tipo in ('azul','rosa') else 'oro'
    else:
        tipo=p.tipo if p.marca else 'manual'
    origen={'oro':'Ficha','manual':'Manual','quitada':'Corrección'}[prueba]
    inv.equipo[k]=replace(p,tipo=tipo)
    inv.ultimo=f'#{p.numero:02d}  {HUECOS[k].nombre} · {origen}'
    inv.registrar(inv.ultimo)
    return True


def _opcion(lista,umbral=.29,ventaja=.095):
    """Un único candidato visual. Dos copias idénticas exigen otra prueba."""
    lista.sort(key=lambda t:t[0])
    if (lista and lista[0][0]<=umbral
            and (len(lista)==1 or lista[1][0]-lista[0][0]>=ventaja)):
        return lista[0][1]


def _sin_conflictos(propuestas):
    return {k:r for k,r in propuestas.items()
            if all(s==k or r.isdisjoint(q) for s,q in propuestas.items())}


class Transferencias:
    """Relacionar las dos zonas antes de tocar los ID de la mochila.
    No se puede entregar una estrella a dos destinos en la misma revisión."""

    def __init__(self,inv,vistas,ahora,datos,gestos,objetivo=None,origen=None,destino=None,
                 lote=False,reinicio=False,completas=(),botin=()):
        self.vistas=vistas or {}
        self.activos=dict(inv.equipo)
        self.pendientes=dict(inv.por_colocar)
        self.salidas={}
        self.entradas={}
        self.desde={}
        self.nuevos={}
        antes=inv.ocupadas
        self.anteriores=set(inv.piezas)
        self.libres=ahora-antes
        self.puede_vincular=not (lote or reinicio or not inv.revision)
        self.origen=origen
        self.sustituciones=set()
        self.cambios={}
        # Si una ficha impide leer el hueco, se conserva su última lectura.
        retiradas={}
        for k,vista in self.vistas.items():
            p=inv.equipo.get(k)
            if p and vista:
                sig=vista.firma(p.forma)
                d=distancia(p,sig)
                if d<(.29 if reinicio else .405) or (not reinicio and (not sig or not p.firma)):
                    self.activos[k]=replace(p,tipo=con_engarce(p.tipo,vista.engarce),
                                            firma=p.firma or sig,muestras=aprender(p,sig))
                    continue
                # Un texto de ficha brillante puede cambiar temporalmente el
                # aspecto de otro hueco. Solo aceptar una sustitución ajena al
                # gesto tras verla otra vez o encontrar su origen en la bolsa.
                if (not reinicio and k not in (origen,destino)
                        and not any(q.forma in vista.firmas and
                            (not r<=ahora or r in gestos or distancia(q,item_signature(datos,r))>.36)
                            and distancia(q,vista.firma(q.forma))<=.305
                            for r,q in inv.zonas.items())
                        and visual_distance(sig,inv.cambios_equipo.get(k))>.21):
                    self.cambios[k]=sig
                    continue
            if p:
                self.activos.pop(k,None)
                retiradas[k]=p
            if vista:
                self.nuevos[k]=vista

        # A veces la ficha del objeto recién colocado tapa justo su hueco
        # de equipo. El gesto y un único dibujo idéntico son pruebas
        # independientes. Exigir ambas antes de usar un hueco no observado.
        if (origen in self.activos and origen not in self.vistas and ahora>antes
                and not lote and not reinicio):
            p=self.activos[origen]
            r=ahora-antes
            if (r in FORMA and FORMA[r]==p.forma and
                    (objetivo in r or (objetivo and objetivo[1]<0))
                    and distancia(p,item_signature(datos,r))<=.24):
                retiradas[origen]=self.activos.pop(origen)

        # Mochila → equipo. También se busca el objeto sustituido cuando
        # el número de casillas ocupadas no cambia (intercambio directo).
        candidatos={}
        for k,vista in self.nuevos.items():
            opciones=[]
            for r,p in inv.zonas.items():
                if p.numero<1:
                    continue
                if p.forma not in vista.firmas:
                    continue
                if r<=ahora:
                    actual=item_signature(datos,r)
                    if not actual or not p.firma or distancia(p,actual)<.36:
                        continue
                d=distancia(p,vista.firma(p.forma),con_gesto=r in gestos and destino==k)
                if r in gestos and destino==k and not reinicio:
                    if not p.firma:
                        d=.20
                    if d<=.365:
                        d-=.145
                opciones.append((d,r))
            r=_opcion(opciones,.245 if reinicio else .305)
            if r:
                candidatos[k]=r
        for k,r in _sin_conflictos(candidatos).items():
            p=inv.zonas[r]
            v=self.nuevos.pop(k)
            self.salidas[r]=k
            self.activos[k]=Equipada(p.numero,p.forma,con_engarce(p.tipo,v.engarce),
                p.firma or v.firma(p.forma),aprender(p,v.firma(p.forma)),'Mochila')

        # Una pieza que estaba en la mano puede haber vuelto a su hueco.
        for k,v in list(self.nuevos.items()):
            p=self.pendientes.get(k)
            if p and distancia(p,v.firma(p.forma))<.265:
                self.activos[k]=replace(p,tipo=con_engarce(p.tipo,v.engarce))
                self.nuevos.pop(k)
                self.pendientes.pop(k)
        self.pendientes.update(retiradas)
        # Equipo → mochila. Si hubo dos clics se conserva la identidad que
        # se observó en el primero. El segundo puede llegar mucho después.
        libres=ahora-antes
        cambiadas=set().union(*self.salidas)
        opciones_por_hueco={}
        for k,p in self.pendientes.items():
            if lote and k not in retiradas:
                continue
            opciones=[]
            temporal=inv.temporales.get(k)
            vinculada=inv.piezas.get(temporal[1]) if temporal and temporal[0]==p.numero else None
            for forma in (tamanos(k) if k in MANOS and p.origen=='Equipo' else (p.forma,)):
                for r in POSICIONES[forma]:
                    if not r<=ahora or (lote and not r.isdisjoint(botin)):
                        continue
                    # El cambio del equipo puede verse después de que ya
                    # apareciera la pieza en la bolsa, o tras otro movimiento.
                    # No utilizar como destino una copia que coexistía antes.
                    tardia=not r<=(libres|cambiadas)
                    if tardia:
                        if lote or reinicio:
                            continue
                        unida=bool(vinculada and vinculada.zona==r)
                        reparada=r in completas
                        restos=[(q,a) for q,a in inv.zonas.items() if q&r]
                        desplazada=bool(r&libres and len(restos)==1 and
                              not restos[0][0]<=ahora and restos[0][1].origen=='Entrada directa'
                              and restos[0][1].tipo=='?' and restos[0][1].forma==forma)
                        if not (unida or reparada or desplazada):
                            continue
                    sig=item_signature(datos,r)
                    d=distancia(p,sig,con_gesto=objetivo in r and k==origen) if forma==p.forma else 1.
                    if tardia and d>.25:
                        continue
                    exacta=(not lote and not reinicio and
                            (r==libres or r in self.salidas and self.salidas[r]==k)
                            and (k==origen or k in retiradas or objetivo in r))
                    # El dibujo del arma en el equipo puede tener un tamaño
                    # distinto. Solo fijar la talla al ver su hueco completo.
                    if exacta and (forma!=p.forma or not sig or not p.firma):
                        if k in MANOS or not sig or not p.firma:
                            d=.23
                    if objetivo in r and k==origen and not reinicio and d<.37:
                        d-=.12
                    opciones.append((d,r))
            r=_opcion(opciones,.24 if reinicio or lote else .305)
            if r:
                opciones_por_hueco[k]=r
        for k,r in _sin_conflictos(opciones_por_hueco).items():
            p=self.pendientes.pop(k)
            for q,a in inv.zonas.items():
                if q&r and q not in self.salidas:
                    self.sustituciones.add(q)
                    if q==r:
                        if a.tipo=='quitada' or (a.tipo=='manual' and not p.marca):
                            p=replace(p,tipo=a.tipo)
                        elif a.tipo in ('oro','rosa') and p.tipo!='quitada':
                            p=replace(p,tipo='rosa' if p.tipo in ('azul','rosa') or a.tipo=='rosa' else 'oro')
            temporal=inv.temporales.get(k)
            if temporal and temporal[0]==p.numero and temporal[1] in inv.piezas:
                anterior=inv.piezas[temporal[1]]
                if anterior.zona==r or not anterior.zona<=ahora:
                    self.sustituciones.add(anterior.zona)
                    if anterior.tipo=='quitada':
                        p=replace(p,tipo='quitada')
            if p.forma!=FORMA[r]:
                p=replace(p,forma=FORMA[r],firma=item_signature(datos,r),muestras=())
            self.entradas[r]=p
            self.desde[r]=k
        for k in list(self.pendientes):
            # Un cambio de equipo sin prueba de traslado no crea una
            # colección histórica de objetos que ya no están presentes.
            if (reinicio or lote or (k in self.nuevos and k not in self.salidas)
                    or (libres and k not in retiradas and k!=origen)):
                self.pendientes.pop(k)

    def aplicar(self,inv):
        for k,v in self.nuevos.items():
            forma=HUECOS[k].tam
            self.activos[k]=Equipada(inv.siguiente,forma,con_engarce('?',v.engarce),v.firma(forma))
            inv.siguiente+=1
        inv.equipo=self.activos
        inv.por_colocar=self.pendientes
        inv.cambios_equipo=self.cambios
        # La etiqueta de equipo puede llegar antes o después del dibujo de
        # la mochila. Guardar la relación entre ID, no una coordenada fija.
        # Si vuelve a verse el hueco ocupado sin gesto, hay dos copias.
        provisionales={}
        if self.puede_vincular:
            for k,p in {**self.activos,**self.pendientes}.items():
                if k in self.vistas and k!=self.origen and k not in self.pendientes:
                    continue
                anterior=inv.temporales.get(k)
                if anterior and anterior[0]==p.numero and anterior[1] in inv.piezas:
                    provisionales[k]=anterior
                    continue
                opciones=[(distancia(p,q.firma),q.numero) for r,q in inv.zonas.items()
                          if r<=self.libres and q.numero not in self.anteriores
                          and q.forma==p.forma and r not in self.entradas and q.origen!='Etiqueta']
                n=_opcion(opciones,.245)
                if (n is None and k==self.origen and k in self.pendientes and
                        len(opciones)==1 and self.libres in inv.zonas):
                    # Aún no se ve el icono. Solo es una propuesta para
                    # contrastar la firma en otra pulsación del usuario.
                    n=opciones[0][1]
                if n is not None:
                    provisionales[k]=(p.numero,n)
        inv.temporales={k:v for k,v in provisionales.items()
                        if sum(u[1]==v[1] for u in provisionales.values())==1}
        inv.leidos.update(self.vistas)
        for r,k in self.salidas.items():
            p=inv.equipo[k]
            texto=f'#{p.numero:02d}  {rango(r)} → {HUECOS[k].nombre}'
            inv.registrar(texto)
            inv.ultimo=texto
        for r,k in self.desde.items():
            p=inv.zonas.get(r)
            if p:
                texto=f'#{p.numero:02d}  {HUECOS[k].nombre} → {rango(r)}'
                inv.registrar(texto)
                inv.ultimo=texto
        if self.pendientes and not self.entradas:
            p=next(iter(self.pendientes.values()))
            inv.ultimo=f'#{p.numero:02d}  Equipo · pendiente de localizar'

