"""Preferencias visuales exclusivamente. No importa ni serializa el inventario."""
import json
import os
import tempfile
from dataclasses import asdict, dataclass, replace
from typing import Optional


NOMBRE = 'Gótico imperial'
TAMANOS = ('Pequeña', 'Normal', 'Grande')
GROSORES = ('Fino', 'Medio', 'Grueso')
TONOS = ('Tenue', 'Antiguo', 'Brillante')
MARCAS = ('Marco y estrella', 'Solo estrella', 'Solo marco')
AVISOS = ('Desactivado', 'Minimalista', 'Completo')
POSICIONES = ('Arriba a la izquierda', 'Arriba a la derecha',
              'Abajo a la izquierda', 'Abajo a la derecha')
DURACIONES = (1200, 2100, 3500, 5000)
ESCALAS = tuple(range(60, 141, 5))


@dataclass(frozen=True)
class Marco:
    tamano: str = 'Normal'
    grosor: str = 'Fino'
    tono: str = 'Antiguo'
    adornos: bool = True
    mostrar: str = 'Marco y estrella'

    @property
    def con_marco(self):
        return self.mostrar != 'Solo estrella'

    @property
    def con_estrella(self):
        return self.mostrar != 'Solo marco'


FABRICA = Marco()


@dataclass(frozen=True)
class Apariencia:
    copia: Optional[Marco] = None
    personal: bool = False
    aviso: str = AVISOS[0]
    escala: int = 80
    posicion: str = POSICIONES[0]
    duracion: int = 2100
    inmersivo: bool = False

    @property
    def marco(self):
        return self.copia if self.personal and self.copia else FABRICA

    def editar(self, **cambios):
        return replace(self, copia=replace(self.marco, **cambios), personal=True)

    def restaurar(self):
        """Volver al aspecto inicial. Conservar la copia y el modo de juego."""
        return Apariencia(copia=self.copia, inmersivo=self.inmersivo)

    def ver_aviso(self, dev):
        return self.aviso != AVISOS[0] and (dev or not self.inmersivo)


def _opcion(datos, campo, opciones, defecto):
    valor = datos.get(campo)
    return valor if type(valor) is type(defecto) and valor in opciones else defecto


def leer(datos):
    if not isinstance(datos, dict) or datos.get('version') != 1:
        return Apariencia()
    m = datos.get('copia')
    copia = None
    if isinstance(m, dict):
        copia = Marco(_opcion(m, 'tamano', TAMANOS, FABRICA.tamano),
                      _opcion(m, 'grosor', GROSORES, FABRICA.grosor),
                      _opcion(m, 'tono', TONOS, FABRICA.tono),
                      m.get('adornos') is not False,
                      _opcion(m, 'mostrar', MARCAS, FABRICA.mostrar))
    return Apariencia(copia, copia is not None and datos.get('personal') is True,
                      _opcion(datos, 'aviso', AVISOS, AVISOS[0]),
                      _opcion(datos, 'escala', ESCALAS, 80),
                      _opcion(datos, 'posicion', POSICIONES, POSICIONES[0]),
                      _opcion(datos, 'duracion', DURACIONES, 2100),
                      datos.get('inmersivo') is True)


def cargar(ruta):
    try:
        if ruta.stat().st_size <= 8192:
            return leer(json.loads(ruta.read_text(encoding='utf-8-sig')))
    except (OSError, ValueError, RecursionError):
        pass
    return Apariencia()


def guardar(ruta, preferencias):
    """Sustitución atómica, incluso cuando se ejecuta desde una carpeta de solo lectura."""
    temporal = None
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=ruta.parent, mode='w', encoding='utf-8',
                                         prefix='apariencia_', suffix='.tmp', delete=False) as f:
            temporal = f.name
            json.dump(dict(version=1, **asdict(preferencias)), f, ensure_ascii=False, indent=2)
        os.replace(temporal, ruta)
        return True
    except OSError:
        if temporal:
            try:
                os.unlink(temporal)
            except OSError:
                pass
        return False
