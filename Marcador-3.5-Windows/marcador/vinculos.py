"""Contrastar el orden de un lote con dibujos que ya se han comprobado.

Solo se conservan rasgos de luz en memoria. Una coincidencia nunca concede
calidad ni engarces. Las propiedades proceden de esta lectura del suelo.
"""
from collections import defaultdict,deque
from dataclasses import dataclass
import unicodedata
from .catalogo import CLASES,FILTRO,POSICIONES,FORMA
from .tablero import (CON_MARCA,patron_centrado,item_signature,visual_distance)
from .rotulos import distancia

@dataclass(frozen=True)
class Par:
    dibujo: object
    texto: str
    forma: tuple
    firma: tuple
    cuando: float

def _texto(nombre):
    # Evitar que una tilde o un espacio insertado por OCR separe dos lecturas.
    texto=unicodedata.normalize('NFD',nombre.upper())
    return ''.join(c for c in texto if c.isalnum())


# Solo sustantivos de la categoría, nunca nombres únicos ni afijos.
# Las medidas proceden del mismo catálogo que la mochila. Una palabra
# ambigua aporta todas las medidas compatibles o se deja sin interpretar.
_CLASES={
    'CASCO':('Helmet',),'GORRO':('Helmet',),'YELMO':('Helmet',),
    'GUANTES':('Gloves',),'BRAZALES':('Gloves',),'GUANTELETES':('Gloves',),
    'BOTAS':('Boots',),'BOTINES':('Boots',),'GREBAS':('Boots',),
    'ARMADURA':('Body Armour',),'CORAZA':('Body Armour',),'COTA':('Body Armour',),
    'CETRO':('Sceptre',),'FOCO':('Focus',),'CARCAJ':('Quiver',),
    'CINTURON':('Belt',),'AMULETO':('Amulet',),'ANILLO':('Ring',),
    'DAGA':('Dagger',),'LANZA':('Spear',),'ARCO':('Bow',),'BALLESTA':('Crossbow',),
    'FRASCO':('LifeFlask','ManaFlask'),'VARITA':('Wand',),
    'ESPADA':('One Hand Sword','Two Hand Sword'),'HACHA':('One Hand Axe','Two Hand Axe'),
    'MAZA':('One Hand Mace','Two Hand Mace'),'BASTON':('Staff','Warstaff'),
    'ESCUDO':('TowerShield','Targe','CrestShield','Buckler'),
}

def medidas_nombre(ref):
    if not ref or not ref.nombre or not ref.dibujo:
        return ()
    palabras=[_texto(p) for p in ref.nombre.split()]
    # En los objetos de dos líneas la base puede empezar después del
    # nombre propio. Rechazar «de ...» y varios candidatos distintos.
    claves={p for i,p in enumerate(palabras) if p in _CLASES and
            (i==0 or ref.dibujo.filas==2 and 1<=i<=6 and
             palabras[i-1] not in ('DE','DEL','LA','LAS','EL','LOS','CON','PARA'))}
    if len(claves)!=1:
        return ()
    formas={s for clase in _CLASES[claves.pop()] for s in CLASES[clase] if s in FILTRO}
    return tuple(sorted(formas))


def validar_reparto(previo,nuevo,ubicadas,nuevas,lecturas,enlaces):
    # Una hipótesis de OCR solo puede completar un lote entero. Una
    # etiqueta que falte o sobre invalida esta vía de recuperación.
    if (len(ubicadas)!=len(lecturas) or len(nuevo)!=len(lecturas) or
            set().union(*nuevo)!=nuevas or any(nuevo.get(r)!=k for r,k in previo.items())):
        return False
    if enlaces:
        zonas={p:r for r in nuevo for p in r}
        if any(fuerza>=6 and a in zonas and b in zonas and zonas[a]!=zonas[b]
               for (a,b),fuerza in enlaces.items()):
            return False
    return True

class Iconos:
    def __init__(self):
        self.pares=deque(maxlen=32)

    def recordar(self,datos):
        for mov,p in datos:
            c=mov.lectura
            ref=mov.referencia
            if (not ref or not p or not p.firma or not ref.dibujo or
                    c[2] in ('?','pila') or mov.estado!='Ubicada' or
                    (c[2] in CON_MARCA)!=p.marca or p.estimada or
                    (c[0] and c[:2]!=p.forma) or max(p.firma)-min(p.firma)<18):
                continue
            # Los nombres duplicados y las piezas iguales no enseñan una
            # relación nueva que luego pueda desempatar dos objetos.
            if any(m is not mov and ((m.referencia and
                       distancia(m.referencia.dibujo,ref.dibujo)<.18) or
                       (o and o.forma==p.forma and visual_distance(o.firma,p.firma)<.23))
                   for m,o in datos):
                continue
            self.pares.appendleft(Par(ref.dibujo,_texto(ref.nombre),p.forma,p.firma,ref.instante))

    def buscar(self,ref,c):
        if not ref or not ref.dibujo or c[2] in ('pila','?'):
            return None
        nombre=_texto(ref.nombre)
        posibles=[]
        for par in self.pares:
            if not (0<=ref.instante-par.cuando<=120):
                continue
            if c[0] and par.forma!=c[:2] or c.opciones and par.forma not in c.opciones:
                continue
            d=distancia(par.dibujo,ref.dibujo)
            if nombre and par.texto:
                if nombre!=par.texto:
                    continue
                limite=.175 if len(nombre)>=8 else .08
            else:
                limite=.085
            if d<=limite:
                posibles.append(par)
        if not posibles:
            return None
        primero=posibles[0]
        if any(p.forma!=primero.forma or visual_distance(p.firma,primero.firma)>.17 for p in posibles):
            return None
        return primero.forma,primero.firma


def localizar(lecturas,nuevas,rasgos):
    """Sugerir solo ante una coincidencia recíproca sin dibujos competidores."""
    if not nuevas or not rasgos:
        return {}
    candidatos={}
    cache={}
    for i,c in enumerate(lecturas):
        icono=getattr(c,'icono',None)
        if not icono:
            continue
        forma,firma=icono
        if forma not in POSICIONES or (c[0] and forma!=c[:2]) or c[2] in ('pila','?'):
            continue
        if forma not in cache:
            cache[forma]=[(r,item_signature(rasgos,r)) for r in POSICIONES[forma]
                          if r<=nuevas and r<=rasgos.keys()]
        compatibles=[(r,visual_distance(firma,f)) for r,f in cache[forma]
                     if f and max(f)-min(f)>=18]
        buenas=[r for r,d in compatibles if d<=.14]
        if len(buenas)==1 and sum(d<.255 for _,d in compatibles)==1:
            candidatos[i]=buenas[0]
    return {i:r for i,r in candidatos.items()
            if all(j==i or q.isdisjoint(r) for j,q in candidatos.items())}


def comprobar(lecturas,plan,ubicaciones,iconos,centros):
    """Verificar el orden en grupos de la misma medida. Solo corregir si
    el dibujo o los engarces permiten identificar el destino sin otro posible.
    Una pila y un lote incompleto no se usan para permutar el resultado."""
    if (not ubicaciones or len(ubicaciones)!=len(lecturas) or len(plan)!=len(lecturas)
            or set(ubicaciones.values())!=set(plan) or not (iconos or centros)):
        return
    grupos=defaultdict(list)
    for i,r in ubicaciones.items():
        grupos[FORMA[r]].append(i)
    for forma,indices in grupos.items():
        regiones={ubicaciones[i] for i in indices}
        pruebas={i:r for i,r in iconos.items() if i in indices and r in regiones}
        con_hueco={r for r in regiones if patron_centrado(r,centros)}
        azules={i for i in indices if lecturas[i][2] in ('azul','rosa')}
        # Un engarce visible puede aparecer en una lectura incompleta.
        # Solo utilizarlo para reordenar si cuadra todo el grupo.
        huecos=bool(con_hueco and len(con_hueco)==len(azules)
                    and all(lecturas[i][2]!='?' for i in indices))
        if not pruebas and not huecos:
            continue
        posibles={}
        for i in indices:
            opciones={pruebas[i]} if i in pruebas else set(regiones)
            if huecos:
                opciones&=con_hueco if i in azules else regiones-con_hueco
            posibles[i]=opciones
        if all(ubicaciones[i] in posibles[i] for i in indices):
            for i in pruebas:
                if hasattr(lecturas[i],'fuente'):
                    lecturas[i].fuente='Nombre e icono'
            continue
        # Primero las asociaciones únicas. No inventar el orden entre
        # las restantes si se ha demostrado que el lote cambió de orden.
        fijas={}
        while posibles:
            unicas={i:next(iter(rs)) for i,rs in posibles.items() if len(rs)==1}
            if not unicas or len(set(unicas.values()))!=len(unicas):
                break
            fijas.update(unicas)
            posibles={i:rs-set(unicas.values()) for i,rs in posibles.items() if i not in unicas}
        if any(not rs for rs in posibles.values()):
            # Evidencia contradictoria. Conservar las restricciones físicas
            # de tamaño, pero no asignar una estrella a un nombre dudoso.
            fijas={}
            posibles={i:regiones for i in indices}
        for i in indices:
            plan.pop(ubicaciones.pop(i),None)
        for i,r in fijas.items():
            ubicaciones[i]=r
            plan[r]=lecturas[i][2]
            if hasattr(lecturas[i],'fuente'):
                lecturas[i].fuente='Nombre e icono' if i in pruebas else 'Orden revisado'
        for r in regiones-set(fijas.values()):
            tipos={lecturas[i][2] for i,rs in posibles.items() if r in rs}
            if len(tipos)==1:
                plan[r]=next(iter(tipos))
            elif tipos and tipos<=CON_MARCA:
                plan[r]='especial'
