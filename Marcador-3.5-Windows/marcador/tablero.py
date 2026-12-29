"""Lectura espacial 12 × 5 y memoria del inventario. No usa Tk, red ni reloj."""
from collections import defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache

from .catalogo import FORMA, AMPLIOS

TODAS=frozenset((i,j) for i in range(12) for j in range(5))
CON_MARCA=frozenset(('oro','rosa','azul','especial','manual'))
TIPOS={'oro':'Calidad','rosa':'Calidad y engarce','azul':'Engarce',
       'gris':'Sin indicios','pila':'Pila','especial':'Calidad o engarce',
       'manual':'Marca manual','?':'Propiedad desconocida','quitada':'Marca retirada'}


def coordenada(cell):
    return chr(65+cell[0])+str(cell[1]+1)


def rango(rect):
    a,b=min(rect),max(rect)
    return coordenada(a) if a==b else coordenada(a)+'–'+coordenada(b)


def puentes(datos,ancho,alto,ocupadas):
    """Fuerza del dibujo que atraviesa cada unión. La raya de la rejilla y
    el azul/verde oscuro del fondo no se consideran parte del dibujo."""
    cw,ch=ancho/12,alto/5
    paso=max(1,round(min(cw,ch)*.044))
    def luz(x,y):
        p=4*(y*ancho+x)
        return (datos[p]+2*datos[p+1]+datos[p+2])//4
    pesos={}
    for i,j in ocupadas:
        for dx,dy in ((1,0),(0,1)):
            vecino=i+dx,j+dy
            if vecino not in ocupadas:
                continue
            hits=0
            continuidad=0
            racha=0
            for n in range(24):
                t=.05+.9*(n+.5)/24
                x=round((i+(1 if dx else t))*cw)
                y=round((j+(1 if dy else t))*ch)
                a=luz(x-dx*paso,y-dy*paso)
                b=luz(x+dx*paso,y+dy*paso)
                centro=max(luz(x,y),luz(x-dx,y-dy),luz(x+dx,y+dy))
                if min(a,b)>=32 and max(a,b)>=49 and centro>=30:
                    hits+=1
                    racha+=1
                    continuidad=max(continuidad,racha)
                else:
                    racha=0
            pesos[(i,j),vecino]=min(12,hits+continuidad)
    return pesos


def bits(cells):
    return sum(1<<(x*5+y) for x,y in cells)


def uniones(r):
    return tuple((p,q) for p in r for q in ((p[0]+1,p[1]),(p[0],p[1]+1)) if q in r)


# Preparar una sola vez los moldes para cada casilla superior izquierda.
MOLDES=defaultdict(list)
for region,forma in FORMA.items():
    MOLDES[min(region)].append((region,bits(region),uniones(region),forma in AMPLIOS))


def divisiones(r,edges):
    # Dos mitades con dibujo propio y sin ningún trazo que cruce la
    # separación son indicio de dos objetos. Se estudian ambos ejes.
    a,b=min(r),max(r)
    for eje in (0,1):
        for linea in range(a[eje],b[eje]):
            cortan=tuple(e for e in edges if e[0][eje]<=linea<e[1][eje])
            antes=tuple(e for e in edges if e[1][eje]<=linea)
            despues=tuple(e for e in edges if e[0][eje]>linea)
            if antes and despues:
                yield cortan,antes,despues


DIVISIONES={r:tuple(divisiones(r,uniones(r))) for r in FORMA}


def estimar(celdas, enlaces=None, anteriores=(), centros=(), limite=4500):
    """Cubrir todas las casillas sin solapes. La partición es una hipótesis,
    nunca una fuente de calidad. La búsqueda tiene un coste acotado y una
    alternativa determinista para mochilas densas. Sin coordenadas de ejemplo."""
    if not celdas:
        return (),False
    enlaces=enlaces or {}
    anteriores=set(anteriores)
    mascara=bits(celdas)
    refuerzos=set()
    for u,v in centros:
        banda=frozenset((x,y) for x in {(u-1)//2,u//2} for y in {(v-1)//2,v//2})
        if banda<=celdas:
            refuerzos.update(uniones(banda))
    opciones={}
    for p in sorted(celdas):
        fila=[]
        for r,mask,edges,ancha in MOLDES[p]:
            if mask & mascara != mask:
                continue
            # Favorecer dibujos continuos y tamaños estables. Una silueta
            # ancha exige más evidencia que dos objetos normales contiguos.
            fuerza=sum(enlaces.get(e,0) for e in edges)
            valor=-24+fuerza*4+(9 if r in anteriores else 0)
            for borde,izq,der in DIVISIONES[r]:
                if (not any(enlaces.get(e) or e in refuerzos for e in borde)
                        and sum(enlaces.get(e,0) for e in izq)>=9
                        and sum(enlaces.get(e,0) for e in der)>=9):
                    valor-=37
            if ancha:
                valor-=38
            valor+=sum(100 for e in edges if e in refuerzos)
            fila.append((valor,mask,r))
        opciones[1<<(p[0]*5+p[1])]=sorted(fila,key=lambda x:(-x[0],-len(x[2]),x[1]))
    contador=0
    @lru_cache(maxsize=None)
    def resolver(espacio):
        nonlocal contador
        if not espacio:
            return 0,None
        contador+=1
        if contador>limite:
            raise OverflowError
        mejor=-10**9
        eleccion=None
        for puntos,m,r in opciones[espacio&-espacio]:
            if m&espacio==m:
                total=puntos+resolver(espacio^m)[0]
                if total>mejor:
                    mejor,eleccion=total,(m,r)
        return mejor,eleccion
    grupos=[]
    limitado=False
    try:
        try:
            resolver(mascara)
        except OverflowError:
            limitado=True
        while mascara:
            if limitado:
                _,m,r=max((v for v in opciones[mascara&-mascara] if v[1]&mascara==v[1]),
                          key=lambda v:((v[0]/len(v[2])),len(v[2]),-v[1]))
            else:
                m,r=resolver(mascara)[1]
            grupos.append(r)
            mascara^=m
    finally:
        resolver.cache_clear()
    return tuple(grupos),limitado


def patron_centrado(r,centros):
    """Un símbolo centrado o la media exacta de varios, en medias casillas."""
    x,y=min(r)
    w,h=FORMA[r]
    dentro=[(u,v) for u,v in centros if 2*x<u<2*x+2*w and 2*y<v<2*y+2*h]
    return bool(dentro and sum(u for u,v in dentro)==len(dentro)*(2*x+w)
                 and sum(v for u,v in dentro)==len(dentro)*(2*y+h))


@lru_cache(maxsize=600)
def cortes(r):
    """Un trazo que cruza una fila o columna respalda la silueta completa.
    No se exige que el dibujo rellene cada esquina del rectángulo."""
    return tuple(tuple((a,b) for a,b in uniones(r) if a[eje]<=paso<b[eje])
                 for eje in (0,1) for paso in range(min(r)[eje],max(r)[eje]))


def continuidad(r,enlaces):
    return tuple(max(enlaces.get(e,0) for e in corte) for corte in cortes(r))


def trazo_diagonal(corte,rasgos):
    """Un trazo fino puede cruzar la esquina de cuatro casillas sin
    atravesar la zona central de la raya que separa dos filas."""
    for (a,b),(c,d) in zip(corte,corte[1:]):
        puntos=sorted((a,b,c,d))
        if len(puntos)!=4 or any(p not in rasgos for p in puntos):
            continue
        # Orden por columna. Cada grupo de cuatro muestras mira hacia
        # el vértice común, con la esquina más alejada fuera de la prueba.
        bandas=((10,11,14,15),(2,3,6,7),(8,9,12,13),(0,1,4,5))
        intensidades=[sum(rasgos[p][i] for i in indices) for p,indices in zip(puntos,bandas)]
        for i,j in ((0,3),(1,2)):
            if (min(intensidades[i],intensidades[j])>=12 and
                    sum(sum(rasgos[p]) for k,p in enumerate(puntos) if k not in (i,j))<45):
                return True
    return False


def coherente(r,enlaces,rasgos,centros):
    """Exigir un dibujo, aunque una junta estrecha quede mal alineada."""
    if not item_signature(rasgos,r):
        return False
    fuerzas=continuidad(r,enlaces)
    if not fuerzas or min(fuerzas)>=3:
        return True
    if len(fuerzas)>=3 and sum(f>=5 for f in fuerzas)>=len(fuerzas)-1:
        # Si las dos partes contienen dibujos independientes, no unirlas.
        for corte,fuerza in zip(cortes(r),fuerzas):
            if fuerza>=3:
                continue
            a,b=corte[0]
            eje=int(a[1]!=b[1])
            mitad=frozenset(p for p in r if p[eje]<=a[eje])
            if trazo_diagonal(sorted(corte),rasgos):
                return True
            if all(sum(enlaces.get(e,0) for e in uniones(z))<9 for z in (mitad,r-mitad)):
                return True
    return patron_centrado(r,centros) and any(f>=4 for f in fuerzas)


def iconos_contiguos(libres,datos,enlaces,tapadas):
    """Separar iconos pequeños adyacentes con dibujo propio y borde vacío.
    No interpretar el extremo de un arma como una pila independiente."""
    if not datos or not enlaces:
        return set()
    compactos=set()
    for punto in libres-tapadas:
        luz=datos.get(punto)
        if not luz or len(luz)!=16:
            continue
        centro=sum(luz[k] for k in (5,6,9,10))
        if (centro>=85 and centro*2>=sum(luz)
                and max(luz[k] for k in (0,3,12,15))<20
                and not any(valor>0 and punto in borde for borde,valor in enlaces.items())):
            compactos.add(punto)
    return {p for e,v in enlaces.items() if not v and set(e)<=compactos for p in e}


def contornos_densos(libres,enlaces):
    """Localizar siluetas cerradas en tiempo lineal si la búsqueda global
    agotó su presupuesto. Un grupo irregular o demasiado grande se deja
    para la selección del usuario. La proximidad por sí sola no une nada."""
    adyacentes=defaultdict(set)
    for (a,b),fuerza in enlaces.items():
        if fuerza>=3 and a in libres and b in libres:
            adyacentes[a].add(b)
            adyacentes[b].add(a)
    vistas=set()
    for p in sorted(adyacentes):
        if p in vistas:
            continue
        grupo={p}
        pendientes=[p]
        while pendientes:
            nuevos=adyacentes[pendientes.pop()]-grupo
            pendientes.extend(nuevos)
            grupo.update(nuevos)
        vistas.update(grupo)
        r=frozenset(grupo)
        if r in FORMA:
            yield r


def revisar_formas(libres,previas,datos,enlaces,centros,tapadas):
    """Detectar las estimaciones que contradicen la lectura despejada.

    El tablero sin hipótesis y el tablero con memoria se comparan solo en
    los grupos en conflicto. Una pieza delimitada por gesto, selección,
    etiqueta o equipo está fuera de este espacio desde el principio.
    """
    if not previas or not datos or not enlaces:
        return {},set()
    propuesta,limitado=estimar(libres,enlaces,centros=centros)
    if limitado:
        propuesta=tuple(contornos_densos(libres,enlaces))
    distintas=set(previas).difference(propuesta)
    nuevas=set(propuesta).difference(previas)
    reemplazos={}
    retirar=set()
    # Cada grupo es conexo por solapamiento entre particiones, nunca por
    # simple vecindad. No sacrificar una frontera ajena para ganar casillas.
    while distintas:
        originales={min(distintas,key=min)}
        cambio=set()
        while True:
            celdas=set().union(*originales)
            cambio={r for r in nuevas if r&celdas}
            total=set().union(*cambio)
            ampliar={r for r in distintas if r&total}
            if ampliar<=originales:
                break
            originales.update(ampliar)
        distintas.difference_update(originales)
        if not cambio or tapadas & total or not celdas<=total:
            continue
        # Una hipótesis pequeña puede tener dos lados oscuros y formar
        # parte de una silueta mayor. Una que contenía un trazo continuo
        # no se corta para fabricar dos nuevos objetos.
        if any(enlaces.get((a,b),0)>=4 for q in originales for a,b in uniones(q)
               if not any(a in r and b in r for r in cambio)):
            continue
        if any(not coherente(r,enlaces,datos,centros) for r in cambio):
            continue
        if len(cambio)>len(originales):
            # Separar solo por una junta vacía con dibujos a ambos lados.
            if (total!=celdas or any(len(r)==1 for r in cambio) or
                    any(enlaces.get(e,0) for q in originales for e in uniones(q)
                        if not any(e[0] in r and e[1] in r for r in cambio))):
                continue
            motivo='Dibujos separados'
        else:
            motivo='Reagrupada por continuidad'
        retirar.update(originales)
        reemplazos.update(dict.fromkeys(cambio,motivo))
    return reemplazos,retirar


def engarces_claros(celdas,enlaces,centros):
    """Evidencia independiente al iniciar con botín ya en la mochila.
    Exigir un símbolo visible y continuidad a través de todas las divisiones
    interiores. No cruzar una unión fuerte con otra zona ni una casilla exterior."""
    if not centros or not celdas:
        return set()
    candidatos,limitado=estimar(celdas,enlaces,centros=centros)
    if limitado:
        return set()
    confirmados=set()
    for r in candidatos:
        x,y=min(r)
        w,h=FORMA[r]
        puntos=[(u,v) for u,v in centros if 2*x<u<2*(x+w) and 2*y<v<2*(y+h)]
        if not puntos:
            continue
        edges=uniones(r)
        if any(valor>=4 and ((a in r)!=(b in r)) for (a,b),valor in enlaces.items()):
            # Un contorno residual puede cruzar una raya al escalar Windows.
            # Solo admitir una silueta compacta si todas sus juntas tienen
            # dibujo y no existe otra forma centrada más grande que quepa.
            if (len(puntos)!=1 or len(edges)<4 or puntos[0]!=(2*x+w,2*y+h)
                    or any(enlaces.get(e,0)<6 for e in edges)
                    or any(r<q<=celdas and (2*min(q)[0]+u,2*min(q)[1]+v)==puntos[0]
                           for q,(u,v) in FORMA.items())):
                continue
        # Un par de engarces simétricos también fija el centro de una
        # armadura cuya parte inferior oscura apenas cruza el separador.
        patron=(len(puntos)>1 and sum(u for u,v in puntos)==len(puntos)*(2*x+w)
                and sum(v for u,v in puntos)==len(puntos)*(2*y+h))
        # Si la línea separa dos símbolos, sí debe cruzarla el dibujo.
        # Dos objetos contiguos con un engarce cada uno no se fusionan.
        if any(not any(enlaces.get((a,b),0)>=(2 if patron else 4) for a,b in edges
                       if a[eje]<=linea<b[eje])
               for eje in (0,1) for linea in range(min(r)[eje],max(r)[eje])
               if not patron or min(p[eje] for p in puntos)<2*(linea+1)<max(p[eje] for p in puntos)):
            continue
        # Un icono tiene que estar centrado o formar parte de un patrón
        # de varios engarces. Evita ampliar una sola señal a una pieza vecina.
        if len(puntos)==1 and puntos[0]!=(2*x+w,2*y+h):
            continue
        if len(r)==1 and any((a in r)!=(b in r) for a,b in enlaces):
            continue
        confirmados.add(r)
    return confirmados


def reparar_contorno(inv,celdas,enlaces,centros):
    """Reabrir solo un corte automático contradicho por los engarces.

    Nunca consumir una propiedad manual, una etiqueta o una segunda pieza
    confirmada. El resto de la mochila no se vuelve a distribuir.
    """
    candidatas=set()
    if not centros or not inv.revision:
        return candidatas
    parciales=[r for r,p in inv.zonas.items() if p.tipo in ('?','azul') and
               p.origen in ('Engarce','Entrada directa','Estimada') and r<=celdas
               and not patron_centrado(r,centros)]
    if not parciales:
        return candidatas
    for r in engarces_claros(celdas,enlaces,centros):
        if not patron_centrado(r,centros) or not any(q<r for q in parciales):
            continue
        cruzadas=[p for q,p in inv.zonas.items() if q&r]
        if (all(p.zona<r and (p.estimada or p.zona in parciales) for p in cruzadas)
                and sum(not p.estimada for p in cruzadas)<=1
                and not r.intersection(inv.tapadas)):
            candidatas.add(r)
    return candidatas


def item_signature(features,rect):
    """Ignora la esquina de la estrella y evita memorizar casillas sin rasgos."""
    if not rect or not features:
        return None
    corner=max(i for i,j in rect),min(j for i,j in rect)
    values=tuple(n for cell in sorted(rect)
                 for k,n in enumerate(features[cell])
                 if cell!=corner or k not in (2,3,6,7))
    return values if sum(values)>=70 and max(values)>=16 else None


def visual_distance(a,b):
    if not a or not b or len(a)!=len(b):
        return 1.
    return sum(abs(x-y) for x,y in zip(a,b))/(sum(a)+sum(b))


def diferencia_iluminada(a,b):
    """Comparar luz relativa solo para texturas con suficiente contraste.

    Se conserva parte del coste por luminosidad. Una superficie uniforme
    no aporta identidad aunque todos sus valores estén en proporción.
    """
    directa=visual_distance(a,b)
    if (directa<.10 or directa>.49 or not a or not b or len(a)!=len(b)
            or min(max(a)-min(a),max(b)-min(b))<18):
        return directa
    sa,sb=sum(a),sum(b)
    if min(sa,sb)<.39*max(sa,sb) or not min(sa,sb):
        return directa
    relativa=sum(abs(x*sb-y*sa) for x,y in zip(a,b))/(2*sa*sb)
    if relativa>.16:
        return directa
    return min(directa,relativa+.23*directa)


def distancia(pieza,firma,con_gesto=False):
    if not pieza:
        return 1.
    medir=diferencia_iluminada if con_gesto else visual_distance
    return min(medir(ref,firma) for ref in (pieza.firma,)+pieza.muestras)


def aprender(pieza,firma):
    """Hasta dos variantes comprobadas, sin sustituir el patrón original.
    El límite siempre se aplica frente al original para evitar la deriva."""
    if not pieza or not pieza.firma:
        return ()
    previas=pieza.muestras
    if (not firma or visual_distance(pieza.firma,firma)>.285 or
            min(visual_distance(ref,firma) for ref in (pieza.firma,)+previas)<.065):
        return previas
    # Guardar variantes complementarias. Dos lecturas casi iguales no deben
    # desplazar la única referencia útil con otra intensidad de luz.
    if len(previas)<2:
        return previas+(firma,)
    a,b=previas
    def diversidad(par):
        return min(visual_distance(pieza.firma,par[0]),
                   visual_distance(pieza.firma,par[1]),visual_distance(*par))
    return max((previas,(a,firma),(b,firma)),key=diversidad)


def coincidencias_recientes(recientes,firmas,libres,lecturas,actuales):
    """Una etiqueta y un dibujo únicos permiten recuperar el número.

    El tipo del botín procede de su etiqueta actual. Nunca usar el parecido
    para añadir una estrella. Dos dibujos iguales invalidan el emparejamiento
    en ambos sentidos, aunque se hayan recogido en el mismo orden.
    """
    if not recientes or not libres:
        return {}
    candidatos={}
    for r in libres:
        tipo=lecturas[r]
        firma=firmas[r]
        if not firma or tipo=='pila' or max(firma)-min(firma)<15:
            continue
        if any(q!=r and FORMA[q]==FORMA[r] and diferencia_iluminada(firma,f)<.24
               for q,f in firmas.items()):
            continue
        if any(q.forma==FORMA[r] and distancia(q,firma)<.24 for q in actuales):
            continue
        simil=[p for p,fecha in recientes.values() if p.forma==FORMA[r]
               and distancia(p,firma)<.24]
        if len(simil)!=1:
            continue
        p=simil[0]
        if (distancia(p,firma)<=.135 and p.tipo in ('?',tipo)
                and not (p.marca and tipo not in CON_MARCA)):
            candidatos[r]=p
    return {r:p for r,p in candidatos.items()
            if sum(q.numero==p.numero for q in candidatos.values())==1}



@dataclass(frozen=True)
class Pieza:
    numero: int
    zona: frozenset
    tipo: str
    origen: str
    firma: tuple = None
    muestras: tuple = ()

    @property
    def marca(self):
        return self.tipo in CON_MARCA

    @property
    def forma(self):
        return FORMA[self.zona]

    @property
    def estimada(self):
        return self.origen=='Estimada'


class Inventario:
    """Inventario lógico de una sesión. Los ID y las estrellas sobreviven
    al traslado. Cada casilla apunta a un solo ID o queda libre."""
    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.siguiente=1
        self.revision=0
        self.piezas={}
        self.zonas={}
        self.mapa=tuple((None,)*12 for _ in range(5))
        self.ocupadas=frozenset()
        self.reserva={}
        self.mano=None
        # La mano al levantar una pieza ya conocida se proyecta en el visor.
        # Tras un intercambio, la pieza desplazada sale del tablero y pasa
        # a cursor con sus propiedades completas hasta ver el destino.
        self.cursor=None
        self.hueco_en_mano=None
        self.temporales={}
        self.cambios_equipo={}
        self.tapadas=frozenset()
        self.ocultas=set()
        self.lector={}
        self.destinos={}
        self.ultimo='Abre la mochila para leer las casillas'
        self.lote=None
        self.dudas=()
        self.limite=False
        self.resumen=()
        self.rasgos=None
        self.enlaces={}
        self.equipo={}
        self.por_colocar={}
        self.leidos=set()
        self.historial=()
        self.en_revision=False
        self.ajustes={}
        self.ultima_revision=''
        self.recientes={}
        self.pendientes={}
        self.recuperados={}

    def registrar(self,texto):
        if texto and (not self.historial or texto!=self.historial[0]):
            self.historial=(texto,)+self.historial[:11]

    def reemplazar(self,zonas,equipo,cursor,celdas,rasgos):
        """Publicar un intercambio completo, sin estados intermedios."""
        filas=[[None]*12 for _ in range(5)]
        for r,p in zonas.items():
            if r!=p.zona or r not in FORMA or not r<=celdas:
                raise ValueError('Posición incompatible. Revisa la mochila con Ctrl + F8.')
            for i,j in r:
                if filas[j][i] is not None:
                    raise ValueError('Dos destinos se cruzan. Revisa la mochila con Ctrl + F8.')
                filas[j][i]=p.numero
        self.mapa=tuple(tuple(fila) for fila in filas)
        self.zonas=zonas
        self.piezas={p.numero:p for p in zonas.values()}
        self.equipo=equipo
        self.cursor=cursor
        self.mano=None
        self.destinos.clear()
        self.ocupadas=frozenset(celdas)
        self.rasgos=rasgos
        self.revision+=1
        self.ocultas.clear()
        self.cambios_equipo.clear()
        self.ajustes={}
        self.ultima_revision=''
        self.pendientes.clear()
        self.recuperados.clear()

    def pieza_en(self,celda):
        x,y=celda
        if 0<=x<12 and 0<=y<5:
            return self.piezas.get(self.mapa[y][x])

    def recordar(self,zona):
        self.mano=self.zonas[zona].numero if zona in self.zonas else None

    def mostrar_gesto(self,zona,destinos):
        self.recordar(zona)
        self.destinos={self.zonas[r].numero:p for r,p in destinos.items() if r in self.zonas}

    def en_mano(self,pieza):
        return pieza.numero==self.mano or pieza.numero in self.destinos

    def estado(self,pieza):
        if self.mano==pieza.numero:
            return 'En la mano'
        if (pieza.numero in self.destinos or pieza.zona in self.pendientes or
                pieza.numero in self.ocultas):
            return 'Pendiente'
        if pieza.estimada:
            return 'Estimada'
        return 'Colocada'

    def propuesta(self,pieza):
        """Pieza que el visor conserva durante una transferencia dudosa."""
        p=self.pendientes.get(pieza.zona)
        if p:
            return p
        for k,(uid,temporal) in self.temporales.items():
            if pieza.numero==temporal:
                anterior=self.por_colocar.get(k) or self.equipo.get(k)
                if anterior and anterior.numero==uid:
                    return anterior

    def diagnostico(self,pieza):
        if self.propuesta(pieza) or pieza.numero in self.ocultas:
            return 'Pendiente','Falta comprobar el dibujo'
        if not pieza.estimada:
            return 'Alta',pieza.origen
        if pieza.zona in self.ajustes:
            return 'Media',self.ajustes[pieza.zona]
        if self.tapadas & pieza.zona:
            return 'Baja','Parte del dibujo está tapada'
        if not pieza.firma:
            return 'Baja','Sin dibujo suficiente'
        fuerzas=continuidad(pieza.zona,self.enlaces)
        if fuerzas and min(fuerzas)>=3:
            return 'Media','Trazo continuo'
        if len(pieza.zona)==1 and not any(
                (a in pieza.zona)!=(b in pieza.zona) for a,b in self.enlaces):
            return 'Media','Casilla aislada'
        return 'Baja','Falta confirmar los límites'

    def candidatos_pendientes(self,espera,ocupadas,libres,bloqueadas,proyecciones):
        """Proyectar solo un rectángulo libre y compatible con el gesto.
        No fijar una ubicación basándose en el tamaño por sí solo."""
        propuestas={}
        for r,(_,_,destino) in espera.items():
            anterior=self.reserva.get(r) or self.zonas.get(r)
            if not anterior or anterior.numero<=0 or destino is None:
                continue
            anterior_propuesta=next((q for q,p in self.pendientes.items()
                                     if p.numero==anterior.numero),None)
            opciones=(anterior_propuesta,libres,proyecciones.get(r))
            for q in opciones:
                if (q and destino in q and FORMA.get(q)==anterior.forma
                        and q<=ocupadas and not q&bloqueadas and
                        (q==anterior_propuesta or q&libres)):
                    propuestas[r]=(q,anterior)
                    break
        return {q:p for r,(q,p) in propuestas.items()
                if all(r==k or not q&z for k,(z,_) in propuestas.items())}

    def previas(self,gestos):
        """Conservar las fronteras observadas. Las hipótesis se recalculan
        ante cambios de ocupación y no bloquean la entrada de otros objetos."""
        anteriores={r:p.tipo for r,p in self.zonas.items()
                    if not p.estimada or r in gestos}
        firmas={r:self.zonas[r].firma for r in anteriores}
        return anteriores,firmas

    def anotar_lote(self,lecturas,halladas):
        if not lecturas:
            return
        estrellas=[(w,h) for w,h,k in lecturas if k in CON_MARCA]
        acertadas=[r for r,k in halladas.items() if k in CON_MARCA]
        self.lote=len(lecturas),len(estrellas),len(acertadas)
        self.resumen=tuple(lecturas)
        for rect in acertadas:
            medida=FORMA[rect]
            if medida in estrellas:
                estrellas.remove(medida)
            elif (0,0) in estrellas:
                estrellas.remove((0,0))
            elif estrellas:
                estrellas.pop()
        self.dudas=tuple(estrellas)

    def ajustar_origen(self,hueco,agarre):
        """Un hueco observado revela la forma real de una pieza estimada.
        Si cambian otras casillas o se pisa una frontera ya verificada,
        no alterar la referencia. Esta operación no vuelve a mirar la pantalla."""
        if (hueco not in FORMA or agarre not in hueco or not hueco<=self.ocupadas
                or self.reserva or hueco in self.zonas):
            return False
        tocadas={self.mapa[y][x] for x,y in hueco}
        if any(not self.piezas[uid].estimada for uid in tocadas):
            return False
        antes={r:p.tipo for r,p in self.zonas.items() if p.numero not in tocadas}
        firmas={r:self.zonas[r].firma for r in antes}
        self.actualizar(self.ocupadas,self.rasgos,antes,firmas,{},(),{},
                        seleccion=hueco,enlaces=self.enlaces)
        self.ultimo=f'Forma al levantar · {rango(hueco)}'
        return True

    def retirar(self,celda):
        pieza=self.pieza_en(celda)
        anterior=self.propuesta(pieza) if pieza else None
        if anterior and anterior.marca and pieza.zona in self.pendientes:
            self.pendientes.pop(pieza.zona)
            self.reserva.pop(anterior.zona,None)
            self.piezas.pop(pieza.numero)
            pieza=replace(anterior,zona=pieza.zona)
            self.mapa=tuple(tuple(pieza.numero if n==-pieza.numero else n for n in fila)
                            for fila in self.mapa)
        if not pieza or not pieza.marca:
            return False
        nueva=replace(pieza,tipo='quitada',origen='Corrección')
        self.piezas[nueva.numero]=self.zonas[nueva.zona]=nueva
        self.ultimo=f'Marca retirada de #{pieza.numero:02d} · {rango(pieza.zona)}'
        self.registrar(self.ultimo)
        return True

    def actualizar(self,ocupadas,rasgos,conocidas,firmas,traslados,lecturas,halladas,
                   seleccion=None,prueba=None,enlaces=None,centros=(),espera=(),
                   entradas=None,salidas=(),directa=None,pendientes=None):
        """Construir primero el tablero completo y publicarlo de una vez.
        Solo una lectura, la selección o el seguimiento pueden fijar límites.
        El ajuste de formas por sí mismo nunca añade una estrella."""
        ocupadas=frozenset(ocupadas)
        if not ocupadas<=TODAS:
            raise ValueError('Casillas fuera del inventario.')
        entradas=entradas or {}
        pendientes=pendientes or {}
        antiguas={r:p for r,p in self.zonas.items() if r not in salidas}
        previstas={}
        usadas=set()
        def fijar(r,tipo,origen):
            if r not in FORMA or not r<=ocupadas or not r.isdisjoint(usadas):
                return False
            previstas[r]=(tipo,origen)
            usadas.update(r)
            return True

        for r in entradas:
            fijar(r,conocidas[r],'Equipo')
        # Mantener la huella de un traslado concreto sin confirmar una
        # estrella en el juego hasta que se vea el dibujo de destino.
        for r in pendientes:
            if (r not in conocidas and r not in halladas and
                    (not seleccion or seleccion.isdisjoint(r)) and
                    all(r.isdisjoint(q) for q in conocidas)):
                fijar(r,'?','Estimada')
        # Una selección sin prueba no puede partir una pieza marcada.
        if seleccion and any(k in CON_MARCA and r!=seleccion and not r.isdisjoint(seleccion)
                             for r,k in conocidas.items()):
            seleccion=None
        if seleccion:
            modo='Entrada directa' if seleccion==directa else 'Selección'
            if prueba:
                modo={'manual':'Manual','azul':'Engarce','rosa':'Ficha y engarce',
                      'oro':'Ficha'}.get(prueba,modo)
            fijar(seleccion,conocidas.get(seleccion,halladas.get(seleccion,'?')),modo)
        inversa={dst:src for src,dst in traslados.items()}
        for r,tipo in sorted(conocidas.items(),key=lambda z:z[1] not in CON_MARCA):
            anterior=antiguas.get(inversa.get(r,r))
            if r in halladas:
                modo='Etiqueta' if tipo==halladas[r] else 'Engarce'
            elif r in inversa:
                modo='Traslado'
            elif anterior:
                modo=anterior.origen
            else:
                modo='Engarce' if tipo=='azul' else 'Lectura'
            if modo=='Estimada' and tipo!='?':
                modo='Engarce' if tipo=='azul' else 'Lectura'
            fijar(r,tipo,modo)
        for r,tipo in halladas.items():
            fijar(r,tipo,'Etiqueta')

        # Una pila que aumenta sin ocupar otro hueco no crea ninguna pieza.
        sobrantes=ocupadas-self.ocupadas-usadas
        if (len(sobrantes)==1 and lecturas and all(k=='pila' for w,h,k in lecturas)
                and self.ocupadas<=ocupadas):
            fijar(sobrantes,'pila','Pila')
        individuales=iconos_contiguos(ocupadas-usadas,rasgos,enlaces,self.tapadas)
        for punto in sorted(individuales):
            fijar(frozenset({punto}),'?','Estimada')
        # Conservar una estimación como hipótesis, nunca como frontera fija
        # si el dibujo completo demuestra que era solo un fragmento.
        candidatas={}
        for r,p in antiguas.items():
            if (not p.estimada or r in traslados or r in espera
                    or not r<=ocupadas or not r.isdisjoint(usadas)):
                continue
            actual=item_signature(rasgos,r)
            if p.firma and actual and distancia(p,actual)>=.42:
                continue
            candidatas[r]=p
        ajustes,retirar=revisar_formas(ocupadas-usadas,candidatas,rasgos,
                                      enlaces or {},centros,self.tapadas)
        for q,p in antiguas.items():
            if p.estimada and len(q)>1 and q<=individuales:
                retirar.add(q)
                ajustes.update({frozenset({celda}):'Iconos separados' for celda in q})
        for r,p in candidatas.items():
            if r not in retirar:
                fijar(r,p.tipo,'Estimada')
        for r in sorted(ajustes,key=min):
            fijar(r,'?','Estimada')
        resto=ocupadas-usadas
        zonas,limite=estimar(resto,enlaces,antiguas,centros)
        for r in zonas:
            fijar(r,'?','Estimada')

        # Emparejamiento uno a uno. En primer lugar los gestos comprobados,
        # después los objetos quietos y finalmente los dibujos inconfundibles.
        origen={}
        reservadas={src:self.reserva.get(src) or antiguas.get(src) for src in espera}
        reservadas={r:p for r,p in reservadas.items() if p}
        asignadas={p.numero for p in reservadas.values()}
        firmas_nuevas={r:firmas.get(r) or item_signature(rasgos,r) for r in previstas}
        def asignar(destino,p):
            if (not p or p.numero<1 or destino in origen or destino not in previstas
                    or p.numero in asignadas or p.forma!=FORMA[destino]):
                return
            origen[destino]=p
            asignadas.add(p.numero)
        for r,p in entradas.items():
            asignar(r,p)
        for r,src in inversa.items():
            asignar(r,self.reserva.get(src) or antiguas.get(src))
        for r in previstas:
            p=antiguas.get(r)
            if not p or r in traslados or r in espera:
                continue
            if (r not in conocidas and p.firma and firmas_nuevas[r]
                    and distancia(p,firmas_nuevas[r])>=.48):
                continue
            asignar(r,p)
        # Una forma estimada también puede moverse al reabrir con I.
        # Nunca pasar una marca a un objeto nuevo solo porque se le parece.
        if not lecturas:
            candidatos=defaultdict(list)
            for p in antiguas.values():
                if p.numero in asignadas or p.marca or not p.firma or p.numero<1:
                    continue
                similares=sorted(((distancia(p,firmas_nuevas[r]),r)
                                  for r in previstas if r not in origen and p.forma==FORMA[r]
                                  and r not in espera and r not in inversa and r not in pendientes),
                                  key=lambda t:t[0])
                if (similares and similares[0][0]<=.24
                        and (len(similares)==1 or similares[1][0]-similares[0][0]>=.14)):
                    candidatos[similares[0][1]].append(p)
            for r,lista in candidatos.items():
                if len(lista)==1:
                    asignar(r,lista[0])

        recientes={n:par for n,par in self.recientes.items()
                   if self.revision-par[1]<10 and n not in asignadas}
        elegibles={r for r in halladas if r in previstas and r not in origen
                   and r.isdisjoint(self.ocupadas|self.tapadas)}
        retornos=coincidencias_recientes(recientes,firmas_nuevas,elegibles,
                   halladas,list(self.equipo.values())+list(reservadas.values()))
        for r,p in retornos.items():
            asignar(r,p)
        # Solo salidas completas, sin una orden de intercambio en curso.
        # La lista es local, breve y nunca forma parte del mapa guardado.
        if not lecturas:
            for r,p in antiguas.items():
                if (p.numero not in asignadas and p.firma and p.numero>0 and
                        p.tipo!='pila' and r.isdisjoint(ocupadas|self.tapadas)
                        and not any(q.numero!=p.numero and q.forma==p.forma
                                    and distancia(q,p.firma)<.24 for q in antiguas.values())):
                    recientes[p.numero]=(p,self.revision)
        nuevos={}
        filas=[[None]*12 for _ in range(5)]
        numero=self.siguiente
        cambios=[]
        for r in sorted(previstas,key=min):
            tipo,modo=previstas[r]
            viejo=origen.get(r)
            if viejo and viejo.numero>0:
                uid=viejo.numero
                if r in retornos:
                    modo='Recogida'
                    cambios.append(f'#{uid:02d}  recuperada en {rango(r)}')
                elif r in entradas:
                    # El historial del equipo añade el nombre del hueco
                    # al aplicar la transferencia. No duplicar el evento.
                    pass
                elif viejo.zona!=r:
                    cambios.append(f'#{uid:02d}  {coordenada(min(viejo.zona))} → {coordenada(min(r))}')
                elif viejo.tipo=='quitada' and not prueba and r not in halladas:
                    tipo='quitada'
            elif r in pendientes and tipo=='?':
                # El índice temporal nunca consume un número de usuario.
                # El ID positivo sigue reservado en una única ubicación.
                uid=-pendientes[r].numero
            else:
                uid=numero
                numero+=1
            firma=firmas.get(r) or (viejo.firma if viejo else None) or firmas_nuevas[r]
            variantes=(viejo.muestras if viejo and r&self.tapadas else
                       aprender(viejo,item_signature(rasgos,r)))
            item=Pieza(uid,r,tipo,modo,firma,variantes)
            nuevos[uid]=item
            for x,y in r:
                filas[y][x]=uid
        if usadas!=ocupadas or len(nuevos)!=len(previstas):
            raise ValueError('No se pudo conciliar la cuadrícula. Se conserva el estado anterior.')
        if prueba and seleccion in previstas:
            n=filas[min(seleccion)[1]][min(seleccion)[0]]
            texto=f'#{n:02d} · {TIPOS[nuevos[n].tipo]} · {rango(seleccion)}'
        elif cambios:
            texto=('' if retornos else 'Movido ')+cambios[0]+(f'   y {len(cambios)-1} más' if len(cambios)>1 else '')
        elif reservadas:
            texto='Traslado pendiente · revisa con Ctrl + F8'
        elif not self.revision:
            texto='Primera lectura de la mochila'
        elif lecturas:
            texto=f'Lote revisado · {len(ocupadas-self.ocupadas)} casillas nuevas'
        elif self.ocupadas!=ocupadas:
            texto=f'Casillas ocupadas  {len(self.ocupadas)} → {len(ocupadas)}'
        elif seleccion in previstas:
            texto='Medida de la selección · '+rango(seleccion)
        else:
            texto='Sin cambios de posición'
        confirmadas={r:origen[r].numero for r,src in inversa.items()
                     if src in self.reserva and r in origen}
        self.reserva=reservadas
        self.pendientes={r:p for r,p in pendientes.items()
                         if -p.numero in nuevos and nuevos[-p.numero].zona==r}
        self.recientes=dict([(n,par) for n,par in recientes.items() if n not in nuevos][-24:])
        self.recuperados={r:p.numero for r,p in retornos.items()}
        self.recuperados.update(confirmadas)
        self.ajustes=ajustes
        self.ultima_revision=''
        if ajustes:
            primera=min(ajustes,key=min)
            w,h=FORMA[primera]
            self.ultima_revision=f'{ajustes[primera]} · {rango(primera)} · {w}×{h}'
            if len(ajustes)>1:
                self.ultima_revision+=f' · {len(ajustes)} zonas revisadas'
            self.registrar(self.ultima_revision)
        elif seleccion and seleccion in previstas:
            tocadas=[q for q,p in antiguas.items() if q!=seleccion and p.estimada and q&seleccion]
            if tocadas:
                estado='Separada' if any(seleccion<q for q in tocadas) else 'Reagrupada'
                self.ultima_revision=f'{estado} por selección · {rango(seleccion)}'
                self.registrar(self.ultima_revision)
        self.mano=None
        self.destinos.clear()
        self.revision+=1
        self.limite=limite
        self.ultimo=texto
        self.ocupadas=ocupadas
        # Solo 16 medias de luz por casilla y el peso de sus uniones.
        self.rasgos=rasgos
        self.enlaces=enlaces or {}
        self.mapa=tuple(tuple(row) for row in filas)
        self.siguiente=numero
        self.piezas=nuevos
        self.zonas={p.zona:p for p in nuevos.values()}
        for cambio in cambios:
            self.registrar(cambio)
        for r,n in self.recuperados.items():
            self.registrar(f'#{n:02d} · Identidad recuperada en {rango(r)}')
        if prueba and seleccion in previstas and seleccion not in entradas:
            self.registrar(texto)
        elif self.revision>1:
            for uid,p in nuevos.items():
                if p.zona not in origen and not p.estimada:
                    self.registrar(f'#{uid:02d}  Entrada · {rango(p.zona)}')
        self.anotar_lote(lecturas,halladas)
        if (prueba in ('oro','azul','rosa','manual') and seleccion and self.dudas
                and halladas.get(seleccion) not in CON_MARCA and
                (seleccion not in antiguas or not antiguas[seleccion].marca)):
            tam=FORMA[seleccion]
            posibles=list(self.dudas)
            if tam in posibles:
                posibles.remove(tam)
            elif (0,0) in posibles:
                posibles.remove((0,0))
            self.dudas=tuple(posibles)
        return cambios


