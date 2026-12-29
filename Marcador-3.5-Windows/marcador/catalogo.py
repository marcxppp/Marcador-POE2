"""Dimensiones agregadas del catálogo de bases PoE 2 de ExileData.
https://docs.exiledata.dev/downloads
Datos 1.0.1.2.2. Se incluyen clases históricas y casos especiales. La
presencia de una base en el catálogo no implica que caiga como botín.
El catálogo solo aporta geometría. El lector puede usar una categoría
del nombre para acotar un tamaño cuando se desconoce el código exacto.
"""
VERSION = '1.0.1.2.2'
# Clase de la fuente -> { (columnas, filas): número de registros }
CLASES = {
    'Active Skill Gem': {(1, 1): 697},
    'Amulet': {(1, 1): 28},
    'ArchnemesisMod': {(1, 1): 1},
    'AssassinCoin': {(1, 1): 2},
    'AtlasCurrency': {(1, 1): 2},
    'AtlasUpgradeItem': {(1, 1): 61},
    'Belt': {(2, 1): 21},
    'Body Armour': {(2, 3): 377},
    'Boots': {(2, 2): 198},
    'Bow': {(2, 4): 37},
    'Breachstone': {(1, 1): 26},
    'BrequelFruit': {(1, 1): 5},
    'Buckler': {(2, 2): 52},
    'Claw': {(2, 2): 13},
    'ConventionTreasure': {(2, 2): 39},
    'CrestShield': {(2, 3): 46},
    'Crossbow': {(2, 4): 39},
    'Currency': {(1, 1): 1, (2, 2): 3},
    'Dagger': {(1, 3): 27},
    'DelveSocketableCurrency': {(1, 1): 2, (1, 2): 2, (2, 2): 4},
    'DelveStackableSocketableCurrency': {(1, 1): 2, (1, 2): 2, (2, 2): 4},
    'DivinationCard': {(1, 1): 1},
    'Expedition2Logbooks': {(1, 1): 1},
    'ExpeditionLogbook': {(1, 1): 1},
    'FishingRod': {(1, 4): 1},
    'Flail': {(2, 3): 21},
    'Focus': {(2, 3): 51},
    'GiftBox': {(1, 1): 1, (1, 2): 1, (1, 3): 1, (1, 4): 1, (2, 1): 1, (2, 2): 1, (2, 3): 1, (2, 4): 1, (3, 1): 1, (3, 2): 1, (4, 1): 1},
    'Gloves': {(2, 2): 206},
    'HeistBlueprint': {(1, 1): 9},
    'HeistContract': {(1, 1): 15},
    'HeistEquipmentReward': {(1, 1): 5},
    'HeistEquipmentTool': {(2, 2): 37},
    'HeistEquipmentUtility': {(2, 2): 5},
    'HeistEquipmentWeapon': {(2, 2): 13},
    'HeistObjective': {(2, 2): 40, (2, 4): 7},
    'Helmet': {(2, 2): 266},
    'HiddenItem': {(1, 1): 5, (1, 2): 2, (1, 3): 4, (1, 4): 4, (2, 1): 3, (2, 2): 24, (2, 3): 17, (2, 4): 9, (3, 1): 2, (3, 2): 2, (4, 1): 2},
    'Incubator': {(1, 1): 30},
    'IncubatorStackable': {(1, 1): 32},
    'IncursionArm': {(1, 1): 7},
    'IncursionItem': {(1, 1): 2},
    'IncursionLeg': {(1, 1): 6},
    'InstanceLocalItem': {(1, 1): 23, (1, 2): 8, (2, 2): 9, (2, 3): 2},
    'ItemisedSanctum': {(1, 1): 5},
    'Jewel': {(1, 1): 9},
    'LifeFlask': {(1, 2): 9},
    'ManaFlask': {(1, 2): 10},
    'Map': {(1, 1): 16},
    'MapFragment': {(1, 1): 141, (1, 2): 1, (2, 1): 1, (2, 2): 6},
    'MemoryLine': {(1, 1): 4},
    'Meta Skill Gem': {(1, 1): 56},
    'Microtransaction': {(1, 1): 1, (1, 2): 1, (2, 1): 1, (2, 2): 9, (2, 3): 1},
    'MiscMapItem': {(1, 1): 21},
    'Omen': {(1, 1): 50},
    'One Hand Axe': {(2, 3): 21},
    'One Hand Mace': {(2, 3): 44},
    'One Hand Sword': {(2, 3): 30},
    'PantheonSoul': {(1, 1): 20},
    'PinnacleKeyStackable': {(1, 1): 11, (2, 2): 2},
    'PinnacleKey_OLD': {(1, 1): 6},
    'QuestItem': {(1, 1): 181, (1, 2): 22, (1, 3): 5, (2, 1): 23, (2, 2): 153, (2, 3): 2, (2, 4): 2, (3, 2): 3, (4, 2): 1},
    'Quiver': {(2, 3): 11},
    'Relic': {(1, 2): 1, (1, 3): 1, (1, 4): 1, (2, 1): 1, (2, 2): 1, (3, 1): 1, (4, 1): 1},
    'Ring': {(1, 1): 29},
    'SanctumSpecialRelic': {(1, 2): 3},
    'Sceptre': {(2, 3): 16},
    'SentinelDrone': {(2, 2): 1},
    'SkillGemToken': {(1, 1): 1},
    'SoulCore': {(1, 1): 319},
    'Spear': {(1, 4): 37},
    'StackableCurrency': {(1, 1): 885, (2, 2): 2, (2, 3): 1, (2, 4): 2},
    'Staff': {(1, 4): 19},
    'Support Skill Gem': {(1, 1): 741},
    'Talisman': {(2, 2): 31},
    'Targe': {(2, 3): 47},
    'TowerAugmentation': {(1, 1): 8},
    'TowerShield': {(2, 3): 1, (2, 4): 59},
    'TrapTool': {(2, 2): 22},
    'Two Hand Axe': {(2, 4): 21},
    'Two Hand Mace': {(2, 4): 43},
    'Two Hand Sword': {(2, 4): 38},
    'UltimatumKey': {(1, 1): 5},
    'UncutReservationGemStackable': {(1, 1): 17},
    'UncutReservationGem_OLD': {(1, 1): 1},
    'UncutSkillGemStackable': {(1, 1): 21},
    'UncutSkillGem_OLD': {(1, 1): 2},
    'UncutSupportGemStackable': {(1, 1): 5},
    'UncutSupportGem_OLD': {(1, 1): 1},
    'UniqueFragment': {(1, 1): 6, (1, 2): 11, (2, 1): 3, (2, 2): 1, (3, 1): 1},
    'UtilityFlask': {(1, 1): 13},
    'VaultKey': {(1, 1): 26},
    'Wand': {(1, 3): 15, (2, 3): 4},
    'Warstaff': {(2, 4): 39},
}

# Un mismo molde sirve para todas las piezas que ocupen ese espacio.
TAMANOS = tuple(sorted({s for sizes in CLASES.values() for s in sizes}))
FILTRO = tuple(s for s in TAMANOS if s[0]<=2 and s[1]<=4)
AMPLIOS = tuple(s for s in TAMANOS if s not in FILTRO)
EJEMPLOS = {
    (1,1): 'Anillo o moneda', (1,2): 'Frasco', (1,3): 'Daga o varita',
    (1,4): 'Lanza o bastón', (2,1): 'Cinturón', (2,2): 'Casco, botas o guantes',
    (2,3): 'Armadura o cetro', (2,4): 'Arco o espada a dos manos',
    (3,1): 'Reliquia', (3,2): 'Objeto de misión', (4,1): 'Reliquia',
    (4,2): 'Objeto de misión',
}

def rectangulo(x,y,w,h):
    return frozenset((i,j) for i in range(x,x+w) for j in range(y,y+h))


POSICIONES = {(w,h): tuple(rectangulo(i,j,w,h)
               for i in range(13-w) for j in range(6-h)) for w,h in TAMANOS}
FORMA = {r:s for s,rects in POSICIONES.items() for r in rects}
