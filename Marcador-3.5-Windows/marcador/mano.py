"""Seguimiento de lo que queda bajo el cursor tras sustituir una pieza.

Una ruta propone posiciones a partir de gestos del usuario. Solo una imagen
compatible puede publicarla. Las claves de mochila son conjuntos de casillas,
las de equipo son nombres de huecos. Una pieza retirada no ocupa dos lugares.
"""
from dataclasses import dataclass
from .catalogo import FORMA
from .tablero import Pieza, rango, distancia, item_signature, aprender
from .equipo import HUECOS, Equipada, con_engarce, tamanos


@dataclass(frozen=True)
class EnMano:
    pieza: object
    origen: object
    libre: object

    @property
    def numero(self):
        return self.pieza.numero


def nombre(lugar):
    return HUECOS[lugar].nombre if isinstance(lugar,str) else rango(lugar)


def compatibles(p,lugar):
    if isinstance(lugar,str):
        return p.forma in tamanos(lugar)
    return FORMA.get(lugar)==p.forma


def zona(lugar):
    return frozenset() if isinstance(lugar,str) else lugar


def encaja(p,lugar,celdas,datos,vistas):
    if not compatibles(p,lugar):
        return None
    if isinstance(lugar,str):
        v=vistas.get(lugar)
        return v.firma(p.forma) if v else None
    return item_signature(datos,lugar) if lugar<=celdas else None


def cabe(lugar,distribucion):
    if isinstance(lugar,str):
        return lugar not in distribucion
    return all(not lugar.intersection(zona(r)) for r in distribucion)


class Ruta:
    """Propuesta acotada al intercambio actual. No modifica la lectura base."""
    def __init__(self):
        self.borrar()

    def borrar(self):
        self.original={}
        self.actual={}
        self.tocadas=set()
        self.mano=None
        self.libre=None
        self.objetivo=None
        self.pendiente=False

    def incompleta(self,inv,celdas,datos,vistas,tapadas):
        """Reservar el lote si la ficha tapa un participante. Nunca crear un
        ID de relleno sobre un destino que aún está cambiando de dibujo."""
        if not self.original and not inv.cursor:
            return False
        total=zona_mochila(self.actual) if self.original else inv.ocupadas
        afectadas=[k for k,p in self.actual.items() if p.numero in self.tocadas]
        oculto=any((k not in vistas if isinstance(k,str) else bool(k&tapadas))
                   for k in afectadas)
        if oculto and (total-celdas)<=tapadas:
            return True
        if inv.cursor:
            alta=celdas-inv.ocupadas
            if inv.ocupadas<celdas and FORMA.get(alta)==inv.cursor.pieza.forma:
                # Lectura intermedia entre el color de colocación y el icono.
                if self.objetivo is not None and self.objetivo not in alta:
                    return False
                return (not self.pendiente or bool(alta&tapadas) or
                        not item_signature(datos,alta))
        return False

    def proponer(self,inv,origen,celda,hueco=None,proyeccion=None):
        """Un clic sobre otro objeto puede dejarlo en la mano.

        Se admite que se sucedan varios intercambios sin lectura intermedia.
        También se reconoce la sustitución automática que termina en un gesto.
        """
        if inv.pendientes:
            return False
        if not self.original:
            tablero={**inv.zonas,**inv.equipo}
            if inv.cursor:
                tomada=inv.cursor
            else:
                p=tablero.pop(origen,None)
                if p is None and isinstance(origen,str):
                    p=inv.por_colocar.get(origen)
                if p is None:
                    return False
                tomada=EnMano(p,origen,origen)
            libre=tomada.libre
        else:
            if not self.mano:
                return False
            tablero=self.actual.copy()
            tomada=self.mano
            libre=self.libre
        p=tomada.pieza
        if hueco:
            destino=hueco
        else:
            q=next((r for r in tablero if celda in zona(r)),None)
            if q and compatibles(p,q):
                destino=q
            elif libre and celda in zona(libre) and compatibles(p,libre):
                destino=libre
            else:
                destino=proyeccion
        if (not destino or not compatibles(p,destino)) and (self.original or inv.cursor):
            # La casilla pulsada puede ser cualquiera de las cuatro esquinas.
            # Resolver el anclaje con los huecos nuevos en la próxima imagen.
            if not hueco and 0<=celda[0]<12 and 0<=celda[1]<5:
                self.objetivo=celda
            return False
        if not destino or not compatibles(p,destino):
            return False
        solapa=[r for r in tablero if r==destino or zona(destino)&zona(r)]
        if len(solapa)>1 or (not solapa and not self.original and not inv.cursor):
            return False
        desplazada=solapa[0] if solapa else None
        if not self.original:
            self.original={**inv.zonas,**inv.equipo}
            self.libre=libre
        self.objetivo=None
        self.mano=EnMano(tablero.pop(desplazada),desplazada,libre) if desplazada else None
        self.tocadas.add(p.numero)
        if self.mano:
            self.tocadas.add(self.mano.numero)
        tablero[destino]=p
        self.actual=tablero
        return True

    def reconstruir(self,inv,celdas,datos,vistas,tapadas):
        """Detectar permutaciones de igual tamaño tras una lectura omitida.

        Una pareja solo sirve si forma un ciclo cerrado de destinos únicos.
        No fabricar cambios cuando faltan dibujos, hay empates o la lectura
        anterior sigue siendo casi igual de buena en la misma posición.
        """
        if (self.original or inv.cursor or inv.por_colocar or inv.temporales or
                inv.en_revision or inv.reserva or inv.ocupadas!=celdas or not datos):
            return False
        vistas=vistas or {}
        base={**inv.zonas,**inv.equipo}
        dudosas={}
        for r,p in base.items():
            if not p.firma or zona(r).intersection(tapadas):
                continue
            sig=encaja(p,r,celdas,datos,vistas)
            if sig and distancia(p,sig)>.115:
                dudosas[r]=sig
        if len(dudosas)<2:
            return False
        propuestas={}
        for r,sig in dudosas.items():
            opciones=sorted(((distancia(base[q],sig),q) for q in dudosas
                             if base[q].forma==base[r].forma),key=lambda par:par[0])
            d,origen=opciones[0]
            if (origen!=r and d<=.225 and opciones[1][0]-d>=.085
                    and distancia(base[r],sig)-d>=.105):
                propuestas[r]=origen
        ciclos=set()
        for inicio in propuestas:
            ruta=set()
            paso=inicio
            while paso in propuestas and paso not in ruta:
                ruta.add(paso)
                paso=propuestas[paso]
            if (paso==inicio and any(not isinstance(q,str) for q in ruta)
                    and all(sum(v==q for v in propuestas.values())==1 for q in ruta)):
                ciclos.update(ruta)
        if not ciclos:
            return False
        self.original=base
        self.actual=base.copy()
        for destino in ciclos:
            p=base[propuestas[destino]]
            self.actual[destino]=p
            self.tocadas.add(p.numero)
        return True

    def retorno(self,inv,celdas,datos,vistas,tapadas):
        """Al cancelar, el juego puede deshacer la sustitución completa.
        No suponer cuál de las dos piezas regresó al hueco de origen."""
        if self.original or not inv.cursor:
            return False
        mano=inv.cursor
        a,b=mano.libre,mano.origen
        base={**inv.zonas,**inv.equipo}
        actual=base.get(b)
        if not actual or not cabe(a,base) or (zona(a)|zona(b)).intersection(tapadas):
            return False
        firma=encaja(mano.pieza,b,celdas,datos,vistas)
        d=distancia(mano.pieza,firma)
        if (d>.26 or d+.06>distancia(actual,firma)
                or distancia(actual,encaja(actual,a,celdas,datos,vistas))>.26):
            return False
        self.original=base
        self.actual=base.copy()
        self.actual[a],self.actual[b]=actual,mano.pieza
        self.tocadas.update((actual.numero,mano.numero))
        return True

    def verificar(self,inv,celdas,datos,vistas,centros,tapadas=()):
        """Dar una solución única o mantener pendiente la identidad.

        Un hueco libre con forma conocida, una firma observada y el gesto
        tienen más valor que la igualdad del número de casillas.
        """
        vistas=vistas or {}
        if not self.original and not inv.cursor:
            return False
        base=self.original or {**inv.zonas,**inv.equipo}
        tablero=self.actual if self.original else base
        en_mano=self.mano if self.original else inv.cursor
        tocadas=self.tocadas.copy()
        if en_mano:
            tocadas.add(en_mano.numero)
        ocupadas=zona_mochila(tablero)
        if not ocupadas<=celdas:
            return False
        dif=celdas-ocupadas
        fuera={r for r in base if isinstance(r,str) and r not in tablero and vistas.get(r)}
        if en_mano:
            p=en_mano.pieza
            # Buscar el destino tanto en la mochila como en el hueco de
            # equipo que quedó libre, incluso si ya no hay cambio de área.
            destinos=[]
            if dif and dif in FORMA and (not self.objetivo or self.objetivo in dif):
                destinos.append(dif)
            elif not dif:
                destinos.extend(k for k,v in vistas.items() if v and k not in tablero)
            candidatos=[]
            for dest in destinos:
                if not cabe(dest,tablero):
                    continue
                sig=encaja(p,dest,celdas,datos,vistas)
                d=distancia(p,sig)
                if d<=.305:
                    candidatos.append((d,dest))
            candidatos.sort(key=lambda t:t[0])
            if candidatos:
                if len(candidatos)>1 and candidatos[1][0]-candidatos[0][0]<.085:
                    return False
                tablero=tablero.copy()
                tablero[candidatos[0][1]]=p
                en_mano=None
            elif not self.original:
                return False
        if zona_mochila(tablero)!=celdas or fuera-set(tablero):
            return False
        # Validar la salida, los destinos y los cruces de identidad a la
        # vez. Una simple previsión nunca mueve dos dibujos idénticos.
        for r,q in base.items():
            if q.numero in tocadas and isinstance(r,str) and r not in tablero:
                if r not in vistas or vistas[r] is not None:
                    return False
        evidencia=False
        sustituidas=False
        for r,p in tablero.items():
            if p.numero not in tocadas:
                continue
            if zona(r).intersection(tapadas):
                return False
            sig=encaja(p,r,celdas,datos,vistas)
            d=distancia(p,sig)
            if d>.325:
                return False
            viejo=base.get(r)
            if viejo and viejo.numero!=p.numero:
                sustituidas=True
                ventaja=distancia(viejo,sig)-d
                if ventaja<-.035:
                    return False
                if ventaja>=.065:
                    evidencia=True
            elif not viejo:
                evidencia=True
        if sustituidas and not evidencia:
            return False
        return self.publicar(inv,tablero,tocadas,en_mano,celdas,datos,vistas,centros)

    def publicar(self,inv,tablero,tocadas,en_mano,celdas,datos,vistas,centros):
        # Preparar todos los cambios fuera del mapa visible. Las propiedades
        # manuales y las retiradas explícitas viajan con la pieza.
        zonas={}
        equipo={}
        for r,p in tablero.items():
            if p.numero not in tocadas:
                (equipo if isinstance(r,str) else zonas)[r]=p
                continue
            sig=encaja(p,r,celdas,datos,vistas)
            if isinstance(r,str):
                tipo=con_engarce(p.tipo,vistas[r].engarce)
                equipo[r]=Equipada(p.numero,p.forma,tipo,p.firma or sig,aprender(p,sig),'Mochila')
            else:
                x,y=min(r)
                w,h=p.forma
                engarce=any(2*x<u<2*x+2*w and 2*y<v<2*y+2*h for u,v in centros)
                tipo=con_engarce(p.tipo,engarce)
                zonas[r]=Pieza(p.numero,r,tipo,'Intercambio',p.firma or sig,aprender(p,sig))
        ids=[p.numero for p in list(zonas.values())+list(equipo.values())]
        if en_mano:
            ids.append(en_mano.numero)
        if len(ids)!=len(set(ids)) or sum(map(len,zonas))!=len(celdas):
            return False
        inv.reemplazar(zonas,equipo,en_mano,celdas,datos)
        inv.por_colocar={k:p for k,p in inv.por_colocar.items() if p.numero not in tocadas}
        inv.temporales={k:par for k,par in inv.temporales.items()
                        if not tocadas.intersection(par)}
        inv.leidos.update(vistas)
        textos=[f'#{p.numero:02d} → {nombre(r)}' for r,p in tablero.items() if p.numero in tocadas]
        inv.ultimo='Intercambio · '+'   '.join(textos[:2])
        inv.registrar(inv.ultimo)
        self.borrar()
        return True


def zona_mochila(tablero):
    return frozenset().union(*(zona(r) for r in tablero))

