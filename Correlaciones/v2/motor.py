"""GeoCorr v2: registro de metodos, validacion y calculo puro. Version 2.0.0-beta."""
from dataclasses import dataclass
from math import sin, tan, radians, log10, sqrt, atan, degrees, isfinite, exp
from typing import Callable

VERSION='2.0.0-beta'
GROUPS=('Identificación y clasificación del terreno','Propiedades físicas y estado','Resistencia al corte','Deformabilidad y rigidez','Compresibilidad y consolidación','Propiedades hidráulicas','Estado tensional y empujes','Interacción terreno-estructura','Compactación y explanadas','Suelos no saturados','Rocas y macizos rocosos','Relaciones entre ensayos')
DMT='TC16 ISSMGE (2001), tabla 1; https://www.marchetti-dmt.it/sources/interpretation-results/interpretation-formulae/'
CPT='Robertson y Cabal, CPT Guide, 6a ed. (2015); https://cpt-robertson.com/PublicationsPDF/CPT%20Guide%206th%202015.pdf'
FHWA='FHWA-NHI-05-037 (2006), p. 4-38; https://highways.dot.gov/sites/fhwa.dot.gov/files/FHWA-NHI-05-037.pdf'
BOOK='Verbrugge y Schroeder (2018)'
class DomainError(ValueError): pass

def require(ok,msg):
    if not ok: raise DomainError(msg)

@dataclass(frozen=True)
class Field:
    label:str
    unit:str='—'
    low:float|None=None
    high:float|None=None
    options:tuple=()

def f(label,unit='—',lo=None,hi=None): return Field(label,unit,lo,hi)
def choice(label,*options): return Field(label,options=options)
FIELDS={
 'wl':f('Límite líquido','%',0,1000),'wp':f('Límite plástico','%',0,1000),'w':f('Humedad natural','%',0,1000),
 'ip':f('Índice de plasticidad','%',0,1000),'e':f('Índice de huecos','—',0),'gs':f('Densidad relativa de partículas','—',0),
 'sr':f('Grado de saturación (fracción)','—',0,1),'qt':f('Resistencia de punta corregida qt','kPa',0),'qc':f('Resistencia de punta medida qc','kPa',0),
 'fs':f('Rozamiento lateral fs','kPa',0),'sv':f('Tensión vertical total','kPa',0),'se':f('Tensión vertical efectiva','kPa',0),
 'u2':f('Presión intersticial u2','kPa'),'u0':f('Presión intersticial de equilibrio','kPa'),'a':f('Factor de área neta','—',0,1),
 'p0':f('DMT p0 corregida','kPa',0),'p1':f('DMT p1 corregida','kPa',0),
 'soil':choice('Terreno','Arcilla','Limo cohesivo','Arena limpia','Arena con finos','Grava','Roca','Otro / desconocido'),
 'history':choice('Estado de consolidación','NC','OC','Desconocido'),
 'structure':choice('Estructura del suelo','No cementado ni fisurado','Cementado / fisurado','Desconocido'),
 'saturation':choice('Estado de saturación','Saturado','No saturado','Desconocido'),
 'nraw':f('Golpeo N sin normalizar (SPT completo)','golpes/30 cm',0),
 'sptmatch':choice('Compatibilidad SPT y calibración local','Procedimiento y geología compatibles; contrastado con resistencia medida','No comprobado'),
 'gsi':f('GSI del macizo','—',0,100),'disturb':f('Factor de alteración D','—',0,1),'ei':f('Módulo de roca intacta Ei','MPa',0),'sigci':f('UCS de roca intacta','MPa',0),
 'isotropy':choice('Representatividad del macizo','Homogéneo e isótropo a escala de análisis','Discontinuidades dominantes / desconocido'),
 'n60':f('Golpeo N60 corregido por energía y equipo','golpes/30 cm',0),
 'vs':f('Velocidad de corte Vs','m/s',0),'vp':f('Velocidad longitudinal Vp','m/s',0),'gamma':f('Peso específico total','kN/m³',0),
 'phi':f('Ángulo de rozamiento efectivo','°',0,90),'ocr':f('OCR','—',1), 'pc':f('Presión de preconsolidación','kPa',0),
 'cc':f('Índice de compresión Cc','—',0),'cv':f('Coeficiente vertical cv','m²/s',0),'khkv':f('Anisotropía kh/kv','—',0),
 'ic':f('Ic SBTn Robertson (Qtn compatible)','—',0),'cbr':f('CBR','%',0), 'kfactor':f('Coeficiente calibrado K','MPa/%',0),
 'q':f('Incremento de presión aplicado','kPa',0),'settle':f('Asiento correspondiente','mm',0),'width':f('Ancho o diámetro cargado','m',0),
 'chi':f('Coeficiente de Bishop χ','—',0,1),'suction':f('Succión matricial','kPa',0),
 'is':f('Índice de carga puntual sin corregir','MPa',0),'de':f('Diámetro equivalente De','mm',0),'is50':f('Índice de carga puntual Is(50)','MPa',0),
 'factor':f('Factor UCS/Is(50) calibrado','—',0),'ed':f('Módulo dilatométrico ED','MPa',0),
 'em':f('Módulo Ménard EM','MPa',0),'pl':f('Presión límite total corregida','MPa',0),'ph':f('Presión horizontal total inicial','MPa',0), 'np':f('Factor presiométrico calibrado','—',0),
 'ev1':f('Ev1 interpretado','MPa',0),'ev2':f('Ev2 interpretado','MPa',0),
 'diam':f('Diámetro de veleta','m',0),'height':f('Altura de veleta','m',0),'torque':f('Par neto máximo','kN·m',0),
 'nk':f('Factor de cono Nkt calibrado','—',0), 'qtn':f('Resistencia normalizada Qtn (exponente compatible)','—',0),
 'fr':f('Razón de rozamiento normalizada Fr','%',0), 'conetest':choice('Calidad de ensayo','CPTu u2 saturado, calibrado y corregido','No confirmado'),
}

def pos(x,*keys):
    for k in keys: require(x[k]>0,f'{k} debe ser positivo')
def clay(x): require(x['soil']=='Arcilla' and x['structure']=='No cementado ni fisurado','Requiere arcilla no cementada ni fisurada')
def dmt(x):
    pos(x,'se'); require(x['p1']>x['p0']>x['u0'],'DMT requiere p1 > p0 > u0')
    return (x['p1']-x['p0'])/(x['p0']-x['u0']),(x['p0']-x['u0'])/x['se'],34.7*(x['p1']-x['p0'])/1000
DKEY='p0 p1 u0 se'

def dmt_clay(x,ocr=False):
    clay(x); i,k,e=dmt(x); require(0<i<1.2 and k>=2,'Dominio conservador: 0 < ID < 1.2 y KD >= 2')
    if ocr: require(i>=.2,'OCR: además ID >= 0.2 (libro)')
    return i,k,e

def mdmt(x):
    i,k,e=dmt(x); l=log10(k)
    if k>10: r=.32+2.18*l
    elif i<=.6: r=.14+2.36*l
    elif i>=3: r=.5+2*l
    else: r0=.14+.15*(i-.6); r=r0+(2.5-r0)*l
    return max(.85,r)*e

def cpt_i(x):
    pos(x,'se','fs'); require(x['qt']>x['sv']>=x['se'],'Requiere qt > σv >= σv efectiva > 0')
    return sqrt((3.47-log10((x['qt']-x['sv'])/x['se']))**2+(log10(100*x['fs']/(x['qt']-x['sv']))+1.22)**2)
def cpt_qtn(x):
    pos(x,'qtn','fr'); return sqrt((3.47-log10(x['qtn']))**2+(log10(x['fr'])+1.22)**2)
def k_cpt(x):
    i=x['ic']; require(1<i<=4,'Ic fuera del dominio (1,4]'); return 10**(.952-3.04*i if i<=3.27 else -4.52-1.37*i)
def skempton(x):
    require(x['soil']=='Arcilla' and x['history']=='NC' and x['saturation']=='Saturado','Requiere arcilla saturada NC'); pos(x,'se','ip');return x['se']*(.11+.0037*x['ip'])
def spt_su(x,power=False):
    require(x['soil']=='Arcilla' and x['saturation']=='Saturado','Requiere arcilla saturada')
    require(x['sptmatch']=='Procedimiento y geología compatibles; contrastado con resistencia medida','Sin contraste local, no aplicar SPT-su')
    require(0<x['nraw']<=30,'Rango operativo conservador: 0 < N <= 30, sin rechazo')
    return 101.325*(.29*x['nraw']**.72 if power else .06*x['nraw'])
def rock_mod(x,new=False):
    require(x['isotropy']=='Homogéneo e isótropo a escala de análisis','Requiere macizo homogéneo/isótropo a escala de análisis')
    g,d=x['gsi'],x['disturb']
    if new:
        pos(x,'ei');return x['ei']*(.02+(1-d/2)/(1+exp((60+15*d-g)/11)))
    pos(x,'sigci');return 1000*(1-d/2)*sqrt(min(x['sigci'],100)/100)*10**((g-10)/40)
def ch(x):
    require(x['soil']=='Arcilla','Requiere arcilla');pos(x,'cv','khkv');return x['cv']*x['khkv']
def spt_e(x):
    pos(x,'n60'); require(x['soil'] in ('Arena limpia','Arena con finos'),'Solo arenas');
    if x['soil']=='Arena con finos': b=5
    else: require(x['history'] in ('NC','OC'),'Indicar NC/OC'); b=10 if x['history']=='NC' else 15
    return b*x['n60']*.101325

def cc(x):
    require(x['soil']=='Arcilla' and x['history']=='NC','Requiere arcilla NC');require(x['wl']>10,'Cc debe ser positivo');return .009*(x['wl']-10)
def k0(x,oc=False):
    require(x['soil'] in ('Arena limpia','Arena con finos') and x['structure']=='No cementado ni fisurado','Alcance conservador: arenas no cementadas'); require(0<x['phi']<90,'Ángulo inválido');s=sin(radians(x['phi']))
    if oc: require(x['history']=='OC' and x['ocr']>1,'Requiere OC y OCR > 1'); return (1-s)*x['ocr']**s
    require(x['history']=='NC','Requiere NC');return 1-s

def cpt_su(x):
    require(x['soil']=='Arcilla' and x['saturation']=='Saturado','Requiere arcilla saturada');pos(x,'nk');require(x['qt']>x['sv'],'qt debe superar la tensión total');return (x['qt']-x['sv'])/x['nk']
def dmt_su(x):
    require(x['saturation']=='Saturado','Requiere suelo saturado');return .22*x['se']*(.5*dmt_clay(x)[1])**1.25
def pressure_su(x):
    require(x['soil'] in ('Arcilla','Limo cohesivo') and x['saturation']=='Saturado','Requiere suelo cohesivo saturado');pos(x,'np');require(x['pl']>x['ph'],'Presión límite neta debe ser positiva');return 1000*(x['pl']-x['ph'])/x['np']
def ip(x):
    require(x['wl']>=x['wp'],'wL debe ser >= wP');return x['wl']-x['wp']
def il(x):
    i=ip(x);require(i>0,'Requiere Ip > 0');return (x['w']-x['wp'])/i
def gamma(x):
    pos(x,'gs');return 9.80665*(x['gs']+x['sr']*x['e'])/(1+x['e'])
def ocr_ratio(x):
    pos(x,'se');require(x['pc']>=x['se'],'OCR < 1: comprobar estado o datos');return x['pc']/x['se']
def phi_cpt(x):
    require(x['soil']=='Arena limpia' and x['structure']=='No cementado ni fisurado','Requiere arena limpia no cementada');pos(x,'qt','se');return degrees(atan(.1+.38*log10(x['qt']/x['se'])))
def g0(x):
    pos(x,'gamma','vs');return (x['gamma']*1000/9.80665)*x['vs']**2/1e6

def positive_ratio(x,a,b,scale=1): pos(x,a,b);return scale*x[a]/x[b]
def capillary(x):
    require(x['saturation']=='No saturado','Requiere suelo no saturado');require(0<x['phi']<90,'Ángulo inválido');return x['chi']*x['suction']*tan(radians(x['phi']))
def qt_correct(x):
    require(x['conetest']=='CPTu u2 saturado, calibrado y corregido','Confirmar calidad del CPTu');pos(x,'qc','a');return x['qc']+(1-x['a'])*x['u2']
def phi_dmt(x):
    i,k,_=dmt(x);require(i>1.8 and x['soil'] in ('Arena limpia','Arena con finos'),'Requiere arena e ID > 1.8');l=log10(k);return 28+14.6*l-2.1*l*l

def cbr_e(x):
    pos(x,'cbr','kfactor');require(x['cbr']<10,'Alcance conservador: CBR < 10 %');return x['kfactor']*x['cbr']
def vane(x):
    from math import pi
    pos(x,'diam','height','torque');require(x['soil']=='Arcilla' and x['saturation']=='Saturado','Requiere arcilla saturada');d=x['diam'];h=x['height'];return x['torque']/(pi*d*d*h/2+pi*d**3/6)

@dataclass(frozen=True)
class Method:
    id:str; group:int; name:str; test:str; output:str; unit:str; fields:tuple; formula:str; ref:str; source:str; domain:str; fn:Callable; empirical:bool=True; lower:float|None=0; upper:float|None=None

METHODS={}
def add(id,g,name,test,out,unit,fields,formula,ref,source,domain,fn,emp=True,lo=0,hi=None):
    METHODS[id]=Method(id,g,name,test,out,unit,tuple(fields.split()),formula,ref,source,domain,fn,emp,lo,hi)
add('LAB-IP',1,'Plasticidad','Laboratorio','Ip','%','wl wp','wL − wP','Definición; libro §1.3','Relación definitoria','Límites de Atterberg medidos.',ip,False)
add('LAB-IL',1,'Liquidez','Laboratorio','IL','—','wl wp w','(w − wP)/Ip','Definición; libro §1.4','Relación definitoria','Ip > 0; IL puede ser negativo.',il,False,None)
add('CPT-IC-QT',1,'Índice Ic con Qt (n=1)','CPT/CPTu','Ic_Qt','—','qt fs sv se','√[(3.47−log10 Qt)²+(log10 Fr+1.22)²]','1.13–1.15, p. 3',CPT,'Qt=(qt−σv)/σ′v; Fr=100fs/(qt−σv). No equivale al Ic con Qtn.',cpt_i)
add('CPT-IC-QTN',1,'Índice Ic con Qtn suministrado','CPT/CPTu','Ic_Qtn','—','qtn fr','√[(3.47−log10 Qtn)²+(log10 Fr+1.22)²]','Adaptación, §1.2',CPT,'Qtn normalizado con exponente compatible; no se calcula iterativamente aquí.',cpt_qtn)
add('DMT-ID',1,'Índice de material','DMT','ID','—',DKEY,'(p1−p0)/(p0−u0)','§2.6, p. 18',DMT,'Lecturas corregidas; índice de comportamiento, no clasificación granulométrica.',lambda x:dmt(x)[0],False)
add('LAB-GAMMA',2,'Peso específico por fases','Laboratorio','γ','kN/m³','gs sr e','γw(Gs+Sr·e)/(1+e)','Relación de fases; complemento §1.1','Identidad física; γw=9.80665 kN/m³','Sr en fracción; Gs adimensional.',gamma,False)
add('LAB-OCR',2,'OCR a partir de tensiones','Edómetro','OCR','—','pc se','σ′p/σ′v','Definición; §6.2','Relación definitoria','σ′p y σ′v efectivas; OCR ≥ 1.',ocr_ratio,False,1)
add('DMT-OCR',2,'OCR Marchetti','DMT','OCR','—',DKEY+' soil structure','(0.5 KD)^1.56','6.37, p. 68',DMT,'Intersección libro/TC16: 0.2 ≤ ID < 1.2; KD ≥ 2; arcilla intacta no cementada.',lambda x:(.5*dmt_clay(x,True)[1])**1.56,True,1)
add('CPT-QT',2,'Corrección de punta','CPTu','qt','kPa','qc u2 a conetest','qc+(1−a)u2','Corrección CPTu, §11.1.1',CPT,'Transductor u2 y factor de área neta medido.',qt_correct,False)
add('LAB-SU-SK',3,'Skempton','Laboratorio','su','kPa','ip se soil history saturation','σ′v(0.11+0.0037 Ip)','4.1, p. 26',BOOK,'Arcilla saturada NC. Dispersión indicada ±20%; no es intervalo probabilístico.',skempton)
add('CPT-SU',3,'Resistencia no drenada con Nkt','CPT/CPTu','su','kPa','qt sv nk soil saturation','(qt−σv)/Nkt','4.7–4.8, p. 27',CPT,'Arcilla saturada; Nkt calibrado con ensayo de referencia, no valor universal.',cpt_su)
add('CPT-PHI',3,'Robertson–Campanella','CPT/CPTu','φ′','°','qt se soil structure','atan[0.1+0.38 log10(qt/σ′v)]','4.57, p. 35',BOOK,'Arena limpia de calibración; resultado convertido a grados.',phi_cpt,True,0,90)
add('DMT-SU',3,'Marchetti','DMT','su','kPa',DKEY+' soil structure saturation','0.22 σ′v (0.5 KD)^1.25','4.28, p. 30',DMT,'Arcilla no cementada/fisurada, 0<ID<1.2, KD≥2; confirmar saturación y ensayo de referencia.',dmt_su)
add('DMT-PHI',3,'Marchetti, límite inferior','DMT','φ′ límite inferior','°',DKEY+' soil','28+14.6 log10 KD−2.1(log10 KD)²','4.71, p. 38',DMT,'Arena e ID>1.8; no es un valor característico.',phi_dmt,True,0,90)
add('PMT-SU',3,'Factor presiométrico calibrado','Presiómetro','su','kPa','pl ph np soil saturation','1000(plM−p0h)/Np','Variante general; §4.1.4','Método de GeoCorr previo; factor a justificar','Presiones totales en MPa; no introducir presión neta como plM.',pressure_su)
add('VST-SU',3,'Molinete: resistencia de pico','Molinete','su pico','kPa','diam height torque soil saturation','T/[πD²H/2+πD³/6]','Relación geométrica; §4.1.8','Equilibrio de par, hipótesis uniforme','Par neto sin fricción de varillas; cilindro y dos caras, sin corrección por plasticidad.',vane,False)
add('SPT-E',4,'Kulhawy–Mayne / FHWA','SPT','Es','MPa','n60 soil history','Es=β N60 pa; pa=0.101325 MPa','5.58, p. 52',FHWA,'β=5 arena con finos; 10 arena limpia NC; 15 limpia OC. Estimación preliminar.',spt_e)
add('DMT-ED',4,'Módulo dilatométrico','DMT','ED','MPa',DKEY,'34.7(p1−p0)/1000','§5.2.2, p. 51',DMT,'Presiones en kPa; ED no es Young.',lambda x:dmt(x)[2],False)
add('DMT-M',4,'Módulo confinado drenado','DMT','MDMT','MPa',DKEY,'MDMT=RM ED; RM por ID y KD (TC16)','5.51–5.57, pp. 51–52',DMT,'RM mínimo 0.85; rama KD>10 prevalece. No es Young.',mdmt)
add('SEIS-G0',4,'Rigidez a pequeñas deformaciones','Sísmica','G0','MPa','vs gamma','ρ Vs²/10⁶; ρ=1000γ/g','Identidad dinámica; §5.3','Elasticidad de ondas de corte','Mediciones representativas; no módulo operativo.',g0,False)
add('LAB-CC',5,'Terzaghi–Peck','Laboratorio','Cc','—','wl soil history','0.009(wL−10)','5.1, p. 43',BOOK,'Arcilla NC; dispersión de la familia hasta 30%; validar localmente.',cc)
add('LAB-CH',5,'Consolidación horizontal','Edómetro / hidráulica','ch','m²/s','cv khkv soil','cv·kh/kv','7.2, p. 70',BOOK,'Arcillas; hipótesis de compresibilidad compatible en direcciones.',ch)
add('CPT-K',6,'Conductividad por Ic','CPT/CPTu','k','m/s','ic','10^(0.952−3.04 Ic) o 10^(−4.52−1.37 Ic)','3.7–3.8, p. 22 (coeficiente corregido)',CPT,'1<Ic≤4; Ic SBTn compatible, estimación de orden de magnitud. Guía: 3.04, no 3.03.',k_cpt)
add('K0-NC',7,'Jaky','Laboratorio','K0','—','phi soil history structure','1−sin φ′','8.1, p. 73',BOOK,'Arena NC no cementada; no empuje activo.',lambda x:k0(x))
add('K0-OC',7,'Mayne–Kulhawy','Laboratorio','K0','—','phi ocr soil history structure','(1−sin φ′) OCR^(sin φ′)','8.8, p. 74',BOOK,'Arena OC no cementada; OCR>1; K0 puede superar 1.',lambda x:k0(x,True))
add('DMT-K0',7,'K0 Marchetti','DMT','K0','—',DKEY+' soil structure','(KD/1.5)^0.47−0.6','8.15, p. 75',DMT,'Arcilla no cementada/fisurada; ID<1.2; KD≥2 (criterio conservador).',lambda x:(dmt_clay(x)[1]/1.5)**.47-.6)
add('PLATE-K',8,'Balasto secante para la geometría ensayada','Placa / cimentación','k secante','MN/m³','q settle width','Δq(kPa)/s(mm)','§5.5, pp. 59–60','Definición secante','No extrapolar a otra geometría o nivel de carga.',lambda x:(pos(x,'width') or positive_ratio(x,'q','settle')),False)
add('PLATE-RATIO',9,'Relación Ev2/Ev1','Placa de carga','Ev2/Ev1','—','ev1 ev2','Ev2/Ev1','GeoCorr previo','Relación definitoria','Módulos ya interpretados con mismo protocolo; sin umbral de aceptación.',lambda x:positive_ratio(x,'ev2','ev1'),False)
add('CBR-E',9,'Estimación de E con CBR','CBR','E CBR','MPa','cbr kfactor','K·CBR','5.59, p. 53',BOOK,'CBR<10; K calibrado por material y carga. No equivale a MR.',cbr_e)
add('UNSAT-CA',10,'Cohesión aparente por succión','Laboratorio','ca','kPa','chi suction phi saturation','χ·succión·tan φ′','10.32, p. 86',BOOK,'No usar como cohesión permanente: lluvia reduce succión.',capillary)
add('ROCK-IS50',11,'Corrección de tamaño de carga puntual','Carga puntual','Is(50)','MPa','is de','Is(De/50)^0.45','12.19, p. 115','ISRM (1985), citado en el libro','De equivalente medido según procedimiento; anisotropía y orientación a revisar.',lambda x:(pos(x,'is','de') or x['is']*(x['de']/50)**.45))
add('ROCK-UCS',11,'UCS desde carga puntual calibrada','Carga puntual','UCS roca intacta','MPa','is50 factor','f·Is(50)','12.18, p. 115',BOOK,'Factor calibrado por litología, orientación y humedad; no resistencia del macizo.',lambda x:(pos(x,'is50','factor') or x['is50']*x['factor']))
add('DMT-PMT',12,'Estimación cruzada EM desde ED','DMT → PMT','EM estimado','MPa','ed','0.4 ED','11.38, p. 98',BOOK,'Kalteziotis et al. (1991); alcance local no verificado; solo contraste exploratorio.',lambda x:(pos(x,'ed') or .4*x['ed']))

add('SPT-SU-LIN',3,'Terzaghi–Peck / Kulhawy–Mayne','SPT','su','kPa','nraw soil saturation sptmatch','0.06 N pa; pa=101.325 kPa','4.26, p. 29 (no reproducida literalmente)','Kulhawy y Mayne (1990), EL-6800, ec. 4-59, p. 4-53','N sin normalizar según original; correlación débil. Requiere contraste local; 0<N≤30 es filtro conservador propio.',lambda x:spt_su(x))
add('SPT-SU-POW',3,'Hara / Kulhawy–Mayne','SPT','su','kPa','nraw soil saturation sptmatch','0.29 N^0.72 pa','4.24, p. 29','Kulhawy y Mayne (1990), EL-6800, ec. 4-60, p. 4-55','N sin normalizar; regresión geológica específica, referencia UU; tiende a valores altos. No sustituir por N60. Filtro propio N≤30.',lambda x:spt_su(x,True))
add('ROCK-ERM-2002',11,'Hoek–Carranza-Torres–Corkum (2002)','Macizo rocoso','Erm','MPa','sigci gsi disturb isotropy','1000(1−D/2)√(min(UCS,100)/100)·10^((GSI−10)/40)','12.68–12.69, p. 133','Hoek et al. (2002), cotejo con libro y Rocscience','Modelo histórico; GSI y D justificados; isotropía a escala de análisis.',lambda x:rock_mod(x))
add('ROCK-ERM-2006',11,'Hoek–Diederichs (2006), detallada','Macizo rocoso','Erm','MPa','ei gsi disturb isotropy','Ei[0.02+(1−D/2)/(1+exp((60+15D−GSI)/11))]','Ampliación externa de §12.4.2.3','Hoek y Diederichs (2006), ec. 4, p. 209; DOI 10.1016/j.ijrmms.2005.06.005','Ei medido; D y GSI representativos; no usar para bloques controlados por discontinuidades dominantes.',lambda x:rock_mod(x,True))

# Entradas ausentes, NaN, tipos ambiguos y resultados no físicos se bloquean.
def evaluate(mid,raw,confirmed=False):
    m=METHODS[mid]; base={'id':mid,'grupo':GROUPS[m.group-1],'parametro':m.output,'unidad':m.unit,'ensayo':m.test,'formula':m.formula,'referencia':m.ref,'fuente':m.source,'dominio':m.domain,'version':VERSION,'entradas':dict(raw),'estado':'No aplicable','valor':None,'advertencias':[]}
    try:
        x={}
        for k in m.fields:
            spec=FIELDS[k]; v=raw.get(k)
            if spec.options:
                require(v in spec.options,f'{spec.label}: falta o no reconocido'); x[k]=v
            else:
                require(v is not None and not isinstance(v,bool) and str(v).strip()!='',f'Falta {spec.label}')
                v=float(v); require(isfinite(v),f'{spec.label}: valor no finito');require(spec.low is None or v>=spec.low,f'{spec.label}: inferior al límite físico');require(spec.high is None or v<=spec.high,f'{spec.label}: superior al límite físico');x[k]=v
        require(confirmed,'Debe confirmar calidad, unidades y dominio de las entradas')
        y=float(m.fn(x));require(isfinite(y),'Resultado no finito');require(m.lower is None or y>=m.lower,'Resultado fuera del límite físico');require(m.upper is None or y<m.upper,'Resultado fuera del límite físico')
        base.update(valor=y,estado='Condicionado' if m.empirical else 'Válido (algebraico)',entradas=x)
        if m.empirical: base['advertencias'].append('Estimación empírica; no es valor característico ni de cálculo. Validación local pendiente.')
    except (ValueError,TypeError,ArithmeticError) as e: base['advertencias'].append(str(e))
    return base
